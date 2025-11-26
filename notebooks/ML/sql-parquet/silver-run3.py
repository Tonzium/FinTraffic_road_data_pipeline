import duckdb
import polars as pl
import os

os.makedirs("data/exports", exist_ok=True)
con = duckdb.connect("data/warehouse/warehouse.duckdb")

weather = con.execute("""
    select
        tms_number,
        ts_hour,
        temperature_2m,
        relative_humidity_2m,
        precipitation,
        rain,
        snowfall,
        snow_depth,
        wind_speed_10m,
        wind_direction_10m,
        wind_category,
        is_precipitating,
        is_daylight
    from silver.weather_hourly
""").pl()

weather.write_parquet("data/exports/weather.parquet")
print("Saved weather.parquet", weather.shape)
