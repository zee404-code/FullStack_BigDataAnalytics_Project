import os, time, uuid, math
from datetime import datetime, timezone
import numpy as np
from pymongo import MongoClient, ASCENDING
from config import CITIES, WAREHOUSES, PRODUCTS, SELLERS, CAMPAIGNS

MONGO_URI = os.environ["MONGO_URI"]
ORDERS_PER_MIN_BASE = int(os.getenv("ORDERS_PER_MIN_BASE", "6000"))
LIVE_WINDOW_MINUTES = int(os.getenv("LIVE_WINDOW_MINUTES", "60"))

rng = np.random.default_rng(42)

def now_ts():
    return datetime.now(timezone.utc)

def discount_multiplier(d):
    # 1 + a*log(1+d), realistic diminishing returns
    a = 0.55
    return 1 + a * math.log(1 + d)

def scarcity_multiplier(stock_ratio):
    if stock_ratio < 0.15: return 1.5
    if stock_ratio < 0.30: return 1.2
    return 1.0

def category_qty_lambda(cat):
    return {"Electronics": 1.1, "Fashion": 2.0, "Grocery": 3.5}.get(cat, 1.5)

def lognormal_value(base_price, discount_pct):
    # price ~ LogNormal centered around discounted price, with category-like spread
    discounted = base_price * (1 - discount_pct/100)
    mu = math.log(max(discounted, 1))  # log-mean
    sigma = 0.35                       # mild right tail
    return float(rng.lognormal(mu, sigma))

def ensure_indexes(db):
    db.orders_fact.create_index([("order_ts", ASCENDING)])
    db.orders_fact.create_index([("product_id", ASCENDING), ("warehouse_id", ASCENDING), ("order_ts", ASCENDING)])
    db.inventory_fact.create_index([("inventory_ts", ASCENDING)])
    db.inventory_fact.create_index([("product_id", ASCENDING), ("warehouse_id", ASCENDING), ("inventory_ts", ASCENDING)])

def seed_dimensions(db):
    db.products_dim.delete_many({})
    db.warehouses_dim.delete_many({})
    db.cities_dim.delete_many({})
    db.sellers_dim.delete_many({})
    db.campaigns_dim.delete_many({})
    db.products_dim.insert_many([{
        "product_id": p["product_id"], "product_name": p["name"],
        "category": p["category"], "base_price": p["base_price"], "base_lambda": p["base_lambda"]
    } for p in PRODUCTS])
    db.warehouses_dim.insert_many([{
        "warehouse_id": w["warehouse_id"], "city_id": w["city_id"],
        "capacity": w["capacity_per_min"], "fulfillment_zone": w["zone"]
    } for w in WAREHOUSES])
    db.cities_dim.insert_many(CITIES)
    db.sellers_dim.insert_many(SELLERS)
    db.campaigns_dim.insert_many(CAMPAIGNS)

def init_inventory_state(db):
    # inventory starting point per product x warehouse
    # enough to stock out under flash sale if demand surges
    db.inventory_state.delete_many({})
    docs = []
    for p in PRODUCTS:
        for w in WAREHOUSES:
            start_stock = int(rng.integers(1200, 3500))
            docs.append({
                "product_id": p["product_id"],
                "warehouse_id": w["warehouse_id"],
                "start_stock": start_stock,
                "inventory_on_hand": start_stock,
                "reserved_stock": 0,
                "updated_at": now_ts(),
            })
    db.inventory_state.insert_many(docs)
    db.inventory_state.create_index([("product_id", ASCENDING), ("warehouse_id", ASCENDING)], unique=True)

def choose_campaign():
    # For demo: always act like flash sale is running
    return CAMPAIGNS[0]  # C1111

def main():
    client = MongoClient(MONGO_URI)
    db = client.get_default_database()

    ensure_indexes(db)
    if db.products_dim.count_documents({}) == 0:
        seed_dimensions(db)
    if db.inventory_state.count_documents({}) == 0:
        init_inventory_state(db)

    print("Generator running... writing to MongoDB")

    while True:
        t0 = time.time()
        ts = now_ts()
        campaign = choose_campaign()
        d_pct = campaign["discount_percent"]
        camp_mult = 4.2  # flash-sale multiplier baseline (tunable)

        # Precompute city factors
        city_factor = {c["city_id"]: c["demand_factor"] for c in CITIES}
        wh_city = {w["warehouse_id"]: w["city_id"] for w in WAREHOUSES}
        wh_capacity = {w["warehouse_id"]: w["capacity_per_min"] for w in WAREHOUSES}

        # Load current inventory state to drive scarcity correlation
        inv_state = list(db.inventory_state.find({}, {"_id": 0}))
        inv_map = {(x["product_id"], x["warehouse_id"]): x for x in inv_state}

        order_docs = []
        inv_event_docs = []

        # We spread ORDERS_PER_MIN_BASE across products/warehouses proportionally by lambda
        total_base_lambda = sum(p["base_lambda"] for p in PRODUCTS)

        for p in PRODUCTS:
            p_share = p["base_lambda"] / total_base_lambda
            p_orders_budget = int(ORDERS_PER_MIN_BASE * p_share)

            for w in WAREHOUSES:
                cid = wh_city[w["warehouse_id"]]
                c_mult = city_factor[cid]
                inv = inv_map[(p["product_id"], w["warehouse_id"])]

                stock_ratio = inv["inventory_on_hand"] / max(inv["start_stock"], 1)
                s_mult = scarcity_multiplier(stock_ratio)
                d_mult = discount_multiplier(d_pct)

                # Context-aware Poisson rate λ
                lam = max(1.0, p_orders_budget / len(WAREHOUSES) * camp_mult * c_mult * d_mult * s_mult / 8.0)

                # Orders/min ~ Poisson(λ)
                n_orders = int(rng.poisson(lam))

                # Warehouse pressure affects delay
                utilization = min(2.0, (n_orders / max(wh_capacity[w["warehouse_id"]], 1)) * 10.0)
                base_delay = 6.0
                delay_mu = base_delay + 8.0 * utilization
                delay = float(max(1.0, rng.normal(delay_mu, 2.0)))

                sold_units = 0
                for _ in range(n_orders):
                    qty_lam = category_qty_lambda(p["category"])
                    qty = int(max(1, rng.poisson(qty_lam)))
                    sold_units += qty

                    order_value = lognormal_value(p["base_price"] * qty, d_pct)

                    order_docs.append({
                        "order_id": str(uuid.uuid4()),
                        "product_id": p["product_id"],
                        "seller_id": rng.choice(SELLERS)["seller_id"],
                        "warehouse_id": w["warehouse_id"],
                        "city_id": cid,
                        "campaign_id": campaign["campaign_id"],
                        "order_qty": qty,
                        "order_value": order_value,
                        "order_ts": ts,
                    })

                # Update inventory state (stateful time-series)
                new_on_hand = max(0, inv["inventory_on_hand"] - sold_units)
                reserved = int(min(new_on_hand, rng.integers(0, 15)))  # tiny reserved component
                db.inventory_state.update_one(
                    {"product_id": p["product_id"], "warehouse_id": w["warehouse_id"]},
                    {"$set": {"inventory_on_hand": new_on_hand, "reserved_stock": reserved, "updated_at": ts}}
                )

                inv_event_docs.append({
                    "inventory_event_id": str(uuid.uuid4()),
                    "product_id": p["product_id"],
                    "warehouse_id": w["warehouse_id"],
                    "inventory_on_hand": new_on_hand,
                    "reserved_stock": reserved,
                    "fulfillment_delay": delay,
                    "inventory_ts": ts,
                })

        if order_docs:
            db.orders_fact.insert_many(order_docs, ordered=False)
        if inv_event_docs:
            db.inventory_fact.insert_many(inv_event_docs, ordered=False)

        # Run each minute
        elapsed = time.time() - t0
        sleep_for = max(0, 60 - elapsed)
        time.sleep(sleep_for)

if __name__ == "__main__":
    main()