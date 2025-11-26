import duckdb
import polars as pl
import os

# Create export folder
os.makedirs("data/exports", exist_ok=True)

# Connect to DuckDB
con = duckdb.connect("data/warehouse/warehouse.duckdb")

# Query into Polars LazyFrame (zero copy; fast)
lf = con.execute("""
    select
        -- Traffic data
        t.station_id,
        t.direction,
        t.lane,
        t.vehicle_class,
        t.ts_hour,
        t.vehicle_count,
        t.avg_speed,
        t.median_speed,
        t.p85_speed,
        t.min_speed,
        t.max_speed,
        t.faulty_count,
        t.share_faulty,

        -- Station metadata
        s.tms_number,
        s.station_name,
        s.longitude,
        s.latitude,
        s.elevation,
        s.road_category,
        s.road_number,
        s.is_highway_4,
        s.is_project_focus,

        -- Weather
        w.temperature_2m,
        w.relative_humidity_2m,
        w.precipitation,
        w.rain,
        w.snowfall,
        w.snow_depth,
        w.wind_speed_10m,
        w.wind_direction_10m,
        w.wind_category,
        w.is_precipitating,
        w.is_daylight,

        -- Holidays
        h.local_name_finnish,

    from silver.traffic_hourly t
    join silver.dim_station s
      on t.tms_number = s.tms_number

    left join silver.weather_hourly w
      on s.tms_number = w.tms_number
     and t.ts_hour    = w.ts_hour

    left join bronze.holidays_raw h
      on date_trunc('day', t.ts_hour) = h.holiday_date

    where s.is_project_focus = true
""").pl()

print(type(lf))  # should be <class 'polars.dataframe.frame.DataFrame'>

# Export to Parquet
output_path = "data/exports/full-silver-data.parquet"
lf.write_parquet(output_path)

print(f"Saved Parquet to: {output_path}")
print(lf.head())