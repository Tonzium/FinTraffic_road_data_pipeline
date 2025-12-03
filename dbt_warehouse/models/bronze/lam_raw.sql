{{ config(
    materialized='table'
) }}

-- =============================================================================
-- BRONZE LAYER: LAM Traffic Raw Data
-- =============================================================================
--
-- PURPOSE:
--   Load raw traffic measurement data from Fintraffic LAM (Liikenteen
--   Automaattinen Mittaus) stations with minimal transformations.
--   This is the first layer in our data pipeline (Bronze → Silver → Gold).
--
-- DATA SOURCE:
--   - CSV files from Fintraffic LAM stations
--   - Location: data/staging/{{ var('road') }}/lam/**/*.csv
--   - Total records: ~385 million individual vehicle measurements
--   - Time period: Historical traffic data
--   - Road: Configured via dbt_project.yml vars.road (default: vt4)
--
-- TRANSFORMATIONS APPLIED:
--   ✓ Column renaming (column00 → tms_point_id, column11 → speed_kmh, etc.)
--   ✗ NO data filtering (all raw data preserved)
--   ✗ NO outlier removal (happens in silver layer)
--   ✗ NO aggregation (happens in silver layer)
--
-- COLUMNS INCLUDED:
--   - tms_point_id: Traffic monitoring station ID
--   - year, ordinal_date, hour, minute, second, centisecond: Timestamp components
--   - length_m: Vehicle length in meters
--   - lane: Lane number
--   - direction: Traffic direction (1 or 2)
--   - vehicle_class: Vehicle classification code
--   - speed_kmh: Vehicle speed in km/h (RAW, unfiltered)
--   - faulty: Data quality flag (0=valid, 1=faulty)
--   - total_time: Time spent in measurement zone
--   - time_interval: Measurement interval
--   - queue_start: Queue detection flag
--
-- COLUMNS REMOVED:
--   ✗ None - all raw columns preserved
--
-- DATA QUALITY NOTES:
--   - Contains faulty measurements (faulty=1)
--   - Contains speed outliers (some >200 km/h, some <10 km/h)
--   - Filtering happens in SILVER layer (traffic_hourly.sql)
--
-- NEXT STEP:
--   → Silver layer (traffic_hourly.sql) aggregates to hourly level and filters outliers
--
-- =============================================================================

WITH raw_csv AS (
    SELECT
        column00, column01, column02, column03, column04, column05,
        column06, column07, column08, column09, column10, column11,
        column12, column13, column14, column15
    FROM read_csv_auto('data/staging/{{ var('road') }}/lam//*/*/*/*.csv',
                       delim=';',
                       header=false,
                       names=['column00', 'column01', 'column02', 'column03',
                              'column04', 'column05', 'column06', 'column07',
                              'column08', 'column09', 'column10', 'column11',
                              'column12', 'column13', 'column14', 'column15'])
)

SELECT
    column00 AS tms_point_id,
    column01 AS year,
    column02 AS ordinal_date,
    column03 AS hour,
    column04 AS minute,
    column05 AS second,
    column06 AS centisecond,
    column07 AS length_m,
    column08 AS lane,
    column09 AS direction,
    column10 AS vehicle_class,
    column11 AS speed_kmh,
    column12 AS faulty,
    column13 AS total_time,
    column14 AS time_interval,
    column15 AS queue_start
FROM raw_csv