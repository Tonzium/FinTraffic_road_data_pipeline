import duckdb
import polars as pl
import os

os.makedirs("data/exports", exist_ok=True)
con = duckdb.connect("data/warehouse/warehouse.duckdb")

traffic = con.execute("""
    select
        tms_number,
        -- vehicle_class, -- KOMMENTOITU POIS
        ts_hour,
        vehicle_count,
        avg_speed_lane_1,
        avg_speed_lane_2,
        median_speed_lane_1,
        p20_speed_lane_1,
        p85_speed_lane_1,
        median_speed_lane_2,
        p20_speed_lane_2,
        p85_speed_lane_2,
        faulty_count,
        share_faulty
    from silver.traffic_hourly
""").pl()

traffic.write_parquet("data/exports/traffic2.parquet")
print("Saved traffic.parquet", traffic.shape)
