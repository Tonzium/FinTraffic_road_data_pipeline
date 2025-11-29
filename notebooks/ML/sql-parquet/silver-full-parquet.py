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
        t.tms_number,
        t.ts_hour,
        t.vehicle_count,
        t.vehicle_count_lane_1,
        t.vehicle_count_lane_2,
        t.avg_speed_lane_1,
        t.avg_speed_lane_2,
        t.median_speed_lane_1,
        t.median_speed_lane_2,
        t.p20_speed_lane_1,
        t.p20_speed_lane_2,
        t.p85_speed_lane_1,
        t.p85_speed_lane_2,
        t.faulty_count,
        t.share_faulty,

        -- Station metadata (only columns that exist in dim_station)
        s.station_name,
        s.longitude,
        s.latitude,
        s.elevation,
        s.bearing,
        s.collection_status,
        s.state,

        -- Weather
        w.temperature_2m,
        w.relative_humidity_2m,
        w.dewpoint_2m,
        w.apparent_temperature,
        w.heat_index,
        w.precipitation,
        w.rain,
        w.snowfall,
        w.snow_depth,
        w.wind_speed_10m,
        w.wind_direction_10m,
        w.wind_category,
        w.is_precipitating,
        w.has_snow,
        w.is_raining,
        w.is_daylight,
        w.cloud_cover,
        w.surface_pressure,

        -- Holidays
        h.local_name_finnish as holiday_name_finnish

    from silver.traffic_hourly t
    join silver.dim_station s
      on t.tms_number = s.tms_number

    left join silver.weather_hourly w
      on s.tms_number = w.tms_number
     and t.ts_hour    = w.ts_hour

    left join bronze.holidays_raw h
      on date_trunc('day', t.ts_hour) = h.holiday_date

    -- Filter for Highway 4 stations (vt4) based on station name
    where s.station_name like 'vt4%'
""").pl()

print(type(lf))  # should be <class 'polars.dataframe.frame.DataFrame'>

# Export to Parquet
output_path = "data/exports/silver-data-full.parquet"
lf.write_parquet(output_path)

print(f"Saved Parquet to: {output_path}")
print(lf.head())