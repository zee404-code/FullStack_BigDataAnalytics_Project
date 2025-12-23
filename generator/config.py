CITIES = [
    {"city_id": "KHI", "city_name": "Karachi", "province": "Sindh", "demand_factor": 1.5},
    {"city_id": "LHE", "city_name": "Lahore", "province": "Punjab", "demand_factor": 1.3},
    {"city_id": "ISB", "city_name": "Islamabad", "province": "ICT", "demand_factor": 0.9},
    {"city_id": "FSD", "city_name": "Faisalabad", "province": "Punjab", "demand_factor": 0.7},
]

WAREHOUSES = [
    {"warehouse_id": "W-KHI-1", "city_id": "KHI", "capacity_per_min": 4500, "zone": "South"},
    {"warehouse_id": "W-LHE-1", "city_id": "LHE", "capacity_per_min": 3800, "zone": "Central"},
    {"warehouse_id": "W-ISB-1", "city_id": "ISB", "capacity_per_min": 2200, "zone": "North"},
    {"warehouse_id": "W-FSD-1", "city_id": "FSD", "capacity_per_min": 1800, "zone": "Central"},
]

PRODUCTS = [
    {"product_id": "P001", "name": "Power Bank 20,000mAh", "category": "Electronics", "base_price": 3499, "base_lambda": 10},
    {"product_id": "P002", "name": "Wireless Earbuds", "category": "Electronics", "base_price": 4999, "base_lambda": 9},
    {"product_id": "P003", "name": "Hoodie", "category": "Fashion", "base_price": 2299, "base_lambda": 14},
    {"product_id": "P004", "name": "Sneakers", "category": "Fashion", "base_price": 5999, "base_lambda": 12},
    {"product_id": "P005", "name": "Cooking Oil 1L", "category": "Grocery", "base_price": 799, "base_lambda": 25},
    {"product_id": "P006", "name": "Tea Pack 900g", "category": "Grocery", "base_price": 1199, "base_lambda": 18},
]

SELLERS = [
    {"seller_id": "S001", "seller_type": "Local", "rating": 4.4},
    {"seller_id": "S002", "seller_type": "Local", "rating": 4.1},
    {"seller_id": "S003", "seller_type": "Imported", "rating": 4.6},
]

CAMPAIGNS = [
    {"campaign_id": "C1111", "name": "11.11 Flash Sale", "discount_percent": 40, "flash_sale_flag": True},
    {"campaign_id": "C1212", "name": "12.12 Flash Sale", "discount_percent": 35, "flash_sale_flag": True},
]