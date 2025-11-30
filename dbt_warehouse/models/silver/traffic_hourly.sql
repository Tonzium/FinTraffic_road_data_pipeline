{{ config(
    materialized = 'table'
) }}

-- =============================================================================
-- SILVER LAYER: Hourly Traffic Data (Cleaned & Aggregated)
-- =============================================================================
--
-- PURPOSE:
--   Transform raw vehicle-level measurements into clean hourly aggregated
--   traffic statistics with outlier filtering applied BEFORE aggregation.
--   This is the second layer in our data pipeline (Bronze → Silver → Gold).
--
-- DATA SOURCE:
--   - bronze.lam_raw (385M+ individual vehicle measurements)
--
-- KEY TRANSFORMATIONS:
--   ✓ Timezone conversion: UTC → Europe/Helsinki (handles DST automatically)
--      - Winter: UTC+2 hours
--      - Summer: UTC+3 hours
--   ✓ Time aggregation: Individual measurements → Hourly buckets
--   ✓ OUTLIER FILTERING (CRITICAL): Speed filtered to 14-142 km/h BEFORE aggregation
--      - Lower bound: 14 km/h (0.1 percentile)
--      - Upper bound: 142 km/h (99.9 percentile)
--      - WHY: Filtering AFTER aggregation contaminates averages with outliers
--   ✓ Lane separation: Statistics calculated per direction (lane 1 & 2)
--   ✓ Statistical aggregation: avg, median, p20, p85 for speeds
--
-- FILTERS APPLIED:
--   ✓ Speed outlier removal: ONLY speeds between 14-142 km/h included
--   ✓ Applied to: avg_speed, median_speed, p20_speed, p85_speed
--   ✗ Faulty measurements NOT filtered (tracked via faulty_count column)
--   ✗ Vehicle counts NOT filtered (all vehicles counted regardless of speed)
--
-- COLUMNS CREATED:
--   - tms_number: Station ID
--   - ts_hour: Timestamp rounded to hour (Europe/Helsinki timezone)
--   - vehicle_count: Total vehicles (all directions)
--   - vehicle_count_lane_1/2: Vehicles per direction
--   - avg_speed_lane_1/2: Average speed (14-142 km/h only)
--   - median_speed_lane_1/2: Median speed (14-142 km/h only)
--   - p20_speed_lane_1/2: 20th percentile speed (14-142 km/h only)
--   - p85_speed_lane_1/2: 85th percentile speed (14-142 km/h only)
--   - faulty_count: Number of faulty measurements
--   - share_faulty: Percentage of faulty measurements
--
-- COLUMNS REMOVED (from bronze):
--   ✗ centisecond: Not needed for hourly aggregation
--   ✗ length_m: Not used in current analysis
--   ✗ vehicle_class: Not used in current analysis
--   ✗ total_time: Not used in current analysis
--   ✗ time_interval: Not used in current analysis
--   ✗ queue_start: Not used in current analysis
--
-- DATA QUALITY:
--   - Outlier filtering removes 0.2% of measurements (top 0.1% + bottom 0.1%)
--   - Ensures clean averages not contaminated by measurement errors
--   - Preserves realistic traffic patterns (14-142 km/h covers normal driving)
--
-- NEXT STEP:
--   → Gold layer (traffic_and_weather_lane2.sql) adds weather, time features, lags
--
-- =============================================================================

with base as (
    select
        tms_point_id           as tms_number,
        direction              as direction,
        lane                   as lane,
        vehicle_class          as vehicle_class,
        speed_kmh              as speed,
        faulty,

        -- Build a proper timestamp from the time fields and convert timezone
        -- year is given only last two digits so we add 2000 years
        -- Traffic data is in UTC, convert to Europe/Helsinki (handles DST)
        -- important that traffic_hourly.sql and weather_hourly.sql times match
        (
            (
                make_timestamp(2000 + year::INTEGER, 1, 1, hour, minute, second)
                + (ordinal_date - 1) * interval 1 day
            )::TIMESTAMP AT TIME ZONE 'UTC'
        ) AT TIME ZONE 'Europe/Helsinki' as ts

    from {{ ref('lam_raw') }}
),

bucketed as (
    select
        tms_number,
        direction,
        lane,
        vehicle_class,
        date_trunc('hour', ts) as ts_hour,
        date_trunc('day', ts)  as calendar_date,
        speed,
        faulty
    from base
),

summary as (
    select
        tms_number,
        ts_hour,
        count(*)                                                    as vehicle_count,
        -- Lane / direction specific counts
        count(*) filter (where direction = 1)                       as vehicle_count_lane_1,
        count(*) filter (where direction = 2)                       as vehicle_count_lane_2,

        -- Lane / direction specific averages
        -- Filtered to 14-142 km/h (0.1-99.9 percentile) to remove outliers
        avg(speed) filter (where direction = 1 AND speed BETWEEN 14 AND 142)    as avg_speed_lane_1,
        avg(speed) filter (where direction = 2 AND speed BETWEEN 14 AND 142)    as avg_speed_lane_2,

        -- Lane / direction specific quantiles
        -- Filtered to 14-142 km/h (0.1-99.9 percentile) to remove outliers
        quantile_cont(speed, 0.50) filter (where direction = 1 AND speed BETWEEN 14 AND 142)    as median_speed_lane_1,
        quantile_cont(speed, 0.20) filter (where direction = 1 AND speed BETWEEN 14 AND 142)    as p20_speed_lane_1,
        quantile_cont(speed, 0.85) filter (where direction = 1 AND speed BETWEEN 14 AND 142)    as p85_speed_lane_1,

        quantile_cont(speed, 0.50) filter (where direction = 2 AND speed BETWEEN 14 AND 142)    as median_speed_lane_2,
        quantile_cont(speed, 0.20) filter (where direction = 2 AND speed BETWEEN 14 AND 142)    as p20_speed_lane_2,
        quantile_cont(speed, 0.85) filter (where direction = 2 AND speed BETWEEN 14 AND 142)    as p85_speed_lane_2,

        -- Faulty counts / share
        sum(case when faulty = 1 then 1 else 0 end)               as faulty_count,
        avg(case when faulty = 1 then 1.0 else 0.0 end)           as share_faulty
    from bucketed
    group by
        tms_number,
        ts_hour
)

select * from summary
