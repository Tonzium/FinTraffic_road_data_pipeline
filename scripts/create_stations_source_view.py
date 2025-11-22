"""
Create DuckDB source view for TMS station metadata.

This script creates a view that reads station metadata from JSON files
and extracts station information for filtering and joining with traffic/weather data.
"""

import duckdb

# Connect to warehouse
conn = duckdb.connect('data/warehouse/warehouse.duckdb')

# Ensure schema exists
conn.execute('CREATE SCHEMA IF NOT EXISTS bronze_sources')

# Drop view if exists (for recreation)
conn.execute('DROP VIEW IF EXISTS bronze_sources.stations_raw_source')

# Create view that reads and unnests GeoJSON station data
query = """
CREATE VIEW bronze_sources.stations_raw_source AS
SELECT
    feature ->> '$.id' AS station_id,
    feature -> '$.properties' ->> '$.tmsNumber' AS tms_number,
    feature -> '$.properties' ->> '$.name' AS station_name,
    feature -> '$.geometry' -> '$.coordinates' ->> '$[0]' AS longitude,
    feature -> '$.geometry' -> '$.coordinates' ->> '$[1]' AS latitude,
    feature -> '$.geometry' -> '$.coordinates' ->> '$[2]' AS elevation,
    feature -> '$.properties' ->> '$.bearing' AS bearing,
    feature -> '$.properties' ->> '$.collectionStatus' AS collection_status,
    feature -> '$.properties' ->> '$.state' AS state,
    feature -> '$.properties' ->> '$.dataUpdatedTime' AS data_updated_time
FROM (
    SELECT unnest(features) AS feature
    FROM read_json_auto('data/staging/stations/stations_raw.json')
)
"""

conn.execute(query)

# Verify view creation
result = conn.execute("SELECT COUNT(*) as row_count FROM bronze_sources.stations_raw_source").fetchone()
print(f"[OK] Source view created successfully")
print(f"[OK] Total rows in view: {result[0]:,}")

# Show Highway 4 stations
print("\n[OK] Highway 4 (vt4) stations:")
vt4_stations = conn.execute("""
    SELECT tms_number, station_name, collection_status
    FROM bronze_sources.stations_raw_source
    WHERE station_name LIKE 'vt4%'
    ORDER BY tms_number
    LIMIT 10
""").fetchdf()
print(vt4_stations)

# Show schema
print("\n[OK] View schema:")
schema = conn.execute("DESCRIBE bronze_sources.stations_raw_source").fetchdf()
print(schema)

conn.close()
print("\n[OK] Stations source view setup complete!")
