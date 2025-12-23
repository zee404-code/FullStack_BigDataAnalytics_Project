import os, json
from datetime import datetime, timezone, timedelta

from pyspark.sql import SparkSession
from pyspark.sql.functions import (
    col, lit, sum as Fsum, avg as Favg, count as Fcount,
    date_trunc, desc, expr
)

# ---------------------------
# Environment (SAFE defaults)
# ---------------------------
MONGO_URI = os.environ.get(
    "MONGO_URI",
    "mongodb://root:rootpass@mongo:27017/flashsale?authSource=admin"
)
REDIS_HOST = os.environ.get("REDIS_HOST", "redis")

# ---------------------------
# Thresholds (demo-friendly)
# ---------------------------
STOCKOUT_ETA_THRESHOLD_MIN = 20.0
OVERLOAD_UTIL_THRESHOLD = 0.90

# ---------------------------
# Mongo reader (FIXED)
# ---------------------------
def read_mongo(spark, coll):
    return (
        spark.read
        .format("com.mongodb.spark.sql.DefaultSource")
        .option("uri", "mongodb://root:rootpass@mongo:27017/flashsale?authSource=admin")
        .option("database", "flashsale")
        .option("collection", coll)
        .load()
    )

def main():
    # ---------------------------
    # Spark session (CLEAN)
    # ---------------------------
    spark = (
        SparkSession.builder
        .appName("flashsale-control-room-kpis")
        .config("spark.sql.session.timeZone", "UTC")
        .getOrCreate()
    )

    now = datetime.now(timezone.utc)
    lookback_15 = now - timedelta(minutes=15)
    lookback_30 = now - timedelta(minutes=30)

    # ---------------------------
    # Facts
    # ---------------------------
    orders = read_mongo(spark, "orders_fact").where(col("order_ts") >= lit(lookback_30))
    inv = read_mongo(spark, "inventory_fact").where(col("inventory_ts") >= lit(lookback_30))

    # ---------------------------
    # Dimensions
    # ---------------------------
    products = read_mongo(spark, "products_dim")
    warehouses = read_mongo(spark, "warehouses_dim")
    cities = read_mongo(spark, "cities_dim")
    campaigns = read_mongo(spark, "campaigns_dim")

    # ---------------------------
    # Orders per minute
    # ---------------------------
    orders_15 = orders.where(col("order_ts") >= lit(lookback_15))

    orders_per_min_series = (
        orders_15
        .withColumn("minute_ts", date_trunc("minute", col("order_ts")))
        .groupBy("minute_ts")
        .agg(Fcount("*").alias("orders_count"))
        .orderBy("minute_ts")
    )

    last_min = orders_per_min_series.orderBy(desc("minute_ts")).limit(1).collect()
    orders_per_min = int(last_min[0]["orders_count"]) if last_min else 0

    # ---------------------------
    # Velocity (15 min)
    # ---------------------------
    units15 = (
        orders_15
        .groupBy("product_id", "warehouse_id")
        .agg(Fsum("order_qty").alias("units_15m"))
    )

    # ---------------------------
    # Inventory snapshot
    # ---------------------------
    inv_15 = inv.where(col("inventory_ts") >= lit(lookback_15))
    inv15 = (
        inv_15
        .groupBy("product_id", "warehouse_id")
        .agg(
            Favg("inventory_on_hand").alias("avg_stock"),
            Favg("reserved_stock").alias("avg_reserved"),
            Favg("fulfillment_delay").alias("avg_delay")
        )
    )

    # ---------------------------
    # Stockout ETA
    # ---------------------------
    stockout = (
        units15
        .join(inv15, ["product_id", "warehouse_id"], "left")
        .fillna({"units_15m": 0, "avg_stock": 0, "avg_delay": 0})
        .withColumn("velocity_upm", col("units_15m") / lit(15.0))
        .withColumn(
            "eta_min",
            expr("CASE WHEN velocity_upm <= 0 THEN 9999 ELSE avg_stock / velocity_upm END")
        )
    )

    enriched = (
        stockout
        .join(products, "product_id", "left")
        .join(warehouses, "warehouse_id", "left")
        .join(cities, "city_id", "left")
    )

    # ---------------------------
    # Alerts
    # ---------------------------
    alerts = (
        enriched
        .where(col("eta_min") < lit(STOCKOUT_ETA_THRESHOLD_MIN))
        .select(
            lit(now).alias("as_of_ts"),
            "product_id", "product_name", "category",
            "warehouse_id", "city_name",
            col("avg_stock").alias("stock_level"),
            col("velocity_upm").alias("sell_rate_upm"),
            "eta_min",
            col("avg_delay").alias("fulfillment_delay_min")
        )
        .withColumn(
            "action",
            expr(
                "CASE "
                "WHEN eta_min < 10 THEN 'RESTOCK / REROUTE' "
                "WHEN eta_min < 20 THEN 'PAUSE ADS / REDUCE DISCOUNT' "
                "ELSE 'MONITOR' END"
            )
        )
    )

    stockout_risk_count = alerts.count()

    # ---------------------------
    # Risk trend (proxy)
    # ---------------------------
    risk_trend = (
        orders_15
        .withColumn("minute_ts", date_trunc("minute", col("order_ts")))
        .groupBy("minute_ts")
        .agg((Fcount("*") / lit(50.0)).alias("risk_count_proxy"))
        .orderBy("minute_ts")
    )

    # ---------------------------
    # Warehouse overload
    # ---------------------------
    wh_orders = orders_15.groupBy("warehouse_id").agg(Fcount("*").alias("orders_15m"))
    wh_util = (
        wh_orders
        .join(
            warehouses.select("warehouse_id", col("capacity").alias("capacity_per_min")),
            "warehouse_id",
            "left"
        )
        .withColumn("orders_per_min", col("orders_15m") / lit(15.0))
        .withColumn("utilization", col("orders_per_min") / col("capacity_per_min"))
    )

    warehouse_overloads_count = wh_util.where(col("utilization") >= lit(OVERLOAD_UTIL_THRESHOLD)).count()

    # ---------------------------
    # Risk by city
    # ---------------------------
    risk_by_city = (
        alerts
        .groupBy("city_name")
        .agg(
            Fcount("*").alias("risk_items"),
            Favg("eta_min").alias("avg_eta_min")
        )
        .orderBy(desc("risk_items"))
    )

    # ---------------------------
    # Redis persist
    # ---------------------------
    import redis
    r = redis.Redis(host=REDIS_HOST, port=6379, decode_responses=True)

    r.set("control:last_refresh_utc", now.isoformat())
    r.set("control:orders_per_min", orders_per_min)
    r.set("control:stockout_risk_count", stockout_risk_count)
    r.set("control:warehouse_overloads_count", warehouse_overloads_count)

    r.set("control:risk_trend", json.dumps([r.asDict() for r in risk_trend.collect()], default=str))
    r.set("control:top_products", json.dumps([r.asDict() for r in alerts.orderBy("eta_min").limit(10).collect()], default=str))
    r.set("control:alerts_table", json.dumps([r.asDict() for r in alerts.orderBy("eta_min").limit(50).collect()], default=str))
    r.set("control:risk_by_city", json.dumps([r.asDict() for r in risk_by_city.collect()], default=str))

    spark.stop()

if __name__ == "__main__":
    main()
