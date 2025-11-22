"""
Create DuckDB source view for weather data.

This script creates a view that reads JSON files from weather_history staging area
and unnests the hourly weather measurements into individual rows.
"""

import duckdb

# Connect to warehouse
conn = duckdb.connect('data/warehouse/warehouse.duckdb')

# Ensure schema exists
conn.execute('CREATE SCHEMA IF NOT EXISTS bronze_sources')

# Drop view if exists (for recreation)
conn.execute('DROP VIEW IF EXISTS bronze_sources.weather_raw_source')

# Create view that reads and unnests JSON files
# Each JSON file contains 24 hourly measurements that need to be unnested
query = """
CREATE VIEW bronze_sources.weather_raw_source AS
WITH json_data AS (
    SELECT
        tmsNumber,
        name AS station_name,
        latitude AS station_latitude,
        longitude AS station_longitude,
        date AS measurement_date,
        open_meteo.latitude AS open_meteo_latitude,
        open_meteo.longitude AS open_meteo_longitude,
        open_meteo.elevation AS elevation,
        open_meteo.timezone AS timezone,
        unnest(open_meteo.hourly.time) AS measurement_time,
        unnest(open_meteo.hourly.temperature_2m) AS temperature_2m,
        unnest(open_meteo.hourly.relative_humidity_2m) AS relative_humidity_2m,
        unnest(open_meteo.hourly.dewpoint_2m) AS dewpoint_2m,
        unnest(open_meteo.hourly.apparent_temperature) AS apparent_temperature,
        unnest(open_meteo.hourly.precipitation) AS precipitation,
        unnest(open_meteo.hourly.rain) AS rain,
        unnest(open_meteo.hourly.snowfall) AS snowfall,
        unnest(open_meteo.hourly.snow_depth) AS snow_depth,
        unnest(open_meteo.hourly.surface_pressure) AS surface_pressure,
        unnest(open_meteo.hourly.cloud_cover) AS cloud_cover,
        unnest(open_meteo.hourly.cloud_cover_low) AS cloud_cover_low,
        unnest(open_meteo.hourly.cloud_cover_mid) AS cloud_cover_mid,
        unnest(open_meteo.hourly.cloud_cover_high) AS cloud_cover_high,
        unnest(open_meteo.hourly.shortwave_radiation) AS shortwave_radiation,
        unnest(open_meteo.hourly.direct_radiation) AS direct_radiation,
        unnest(open_meteo.hourly.diffuse_radiation) AS diffuse_radiation,
        unnest(open_meteo.hourly.wind_speed_10m) AS wind_speed_10m,
        unnest(open_meteo.hourly.wind_direction_10m) AS wind_direction_10m,
        unnest(open_meteo.hourly.wind_gusts_10m) AS wind_gusts_10m
    FROM read_json_auto('data/staging/weather_history/*/*/*/*.json')
)
SELECT * FROM json_data
"""

conn.execute(query)

# Verify view creation
result = conn.execute("SELECT COUNT(*) as row_count FROM bronze_sources.weather_raw_source").fetchone()
print(f"[OK] Source view created successfully")
print(f"[OK] Total rows in view: {result[0]:,}")

# Show sample data
print("\n[OK] Sample data (first 3 rows):")
sample = conn.execute("""
    SELECT
        tmsNumber,
        station_name,
        measurement_time,
        temperature_2m,
        precipitation,
        wind_speed_10m
    FROM bronze_sources.weather_raw_source
    LIMIT 3
""").fetchdf()
print(sample)

# Show schema
print("\n[OK] View schema:")
schema = conn.execute("DESCRIBE bronze_sources.weather_raw_source").fetchdf()
print(schema)

conn.close()
print("\n[OK] Weather source view setup complete!")
