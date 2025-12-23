import os, json
from datetime import datetime, timezone, timedelta
from pyspark.sql import SparkSession
from pyspark.sql.functions import col, lit

ARCHIVE_AFTER_MINUTES = int(os.environ.get("ARCHIVE_AFTER_MINUTES", "60"))
MONGO_URI = os.environ.get("MONGO_URI", "mongodb://mongo:27017/flashsale")

def main():
    spark = (
        SparkSession.builder
        .appName("flashsale-archive-to-hdfs")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.mongodb.read.connection.uri", MONGO_URI)
        .getOrCreate()
    )
    now = datetime.now(timezone.utc)
    cutoff = now - timedelta(minutes=ARCHIVE_AFTER_MINUTES)
    def read_mongo(coll):
        return (
            spark.read
            .format("mongodb")
            .option(
            "connection.uri",
            "mongodb://root:rootpass@mongo:27017/flashsale?authSource=admin"
            )
            .option("database", "flashsale")
            .option("collection", coll)
            .load()
        )
    for coll, tscol in [
        ("orders_fact", "order_ts"),
        ("inventory_fact", "inventory_ts")
    ]:
        df = read_mongo(coll).where(col(tscol) < lit(cutoff))
        if df.count() == 0:
            continue
        date_str = now.strftime("%Y-%m-%d")
        hour_str = now.strftime("%H")
        out_path = f"hdfs://namenode:8020/daraz_flashsale_archive/{coll}/event_date={date_str}/hour={hour_str}"
        df.write.mode("append").parquet(out_path)
    spark.stop()

if __name__ == "__main__":
    main()
