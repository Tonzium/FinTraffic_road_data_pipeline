import duckdb
import polars as pl
import os

os.makedirs("data/exports", exist_ok=True)
con = duckdb.connect("data/warehouse/warehouse.duckdb")

stations = con.execute("""
    select
        station_id,
        tms_number,
        station_name,
        longitude,
        latitude,
        elevation,
        road_category,
        road_number,
        is_highway_4,
        is_project_focus
    from silver.dim_station
""").pl()

stations.write_parquet("data/exports/stations.parquet")
print("Saved stations.parquet", stations.shape)
