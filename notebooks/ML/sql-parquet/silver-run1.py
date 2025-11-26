import duckdb
import polars as pl
import os

os.makedirs("data/exports", exist_ok=True)
con = duckdb.connect("data/warehouse/warehouse.duckdb")

traffic = con.execute("""
    select
        tms_number,
        direction,
        lane,
        vehicle_class,
        ts_hour,
        vehicle_count,
        avg_speed,
        median_speed,
        p85_speed,
        min_speed,
        max_speed,
        faulty_count,
        share_faulty
    from silver.traffic_hourly
""").pl()

traffic.write_parquet("data/exports/traffic.parquet")
print("Saved traffic.parquet", traffic.shape)
