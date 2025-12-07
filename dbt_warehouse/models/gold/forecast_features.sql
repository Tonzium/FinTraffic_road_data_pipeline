{{ config(materialized='table') }}

-- =============================================================================
-- GOLD LAYER: Weather Forecast Features for Traffic Prediction
-- =============================================================================
--
-- PURPOSE
--   This model prepares HOURLY weather-based feature rows for each TMS station.
--   The features are used as input to traffic prediction models for FUTURE
--   timestamps (forecast horizon, not historical truth).
--
--   Output grain:
--     • One row per (tms_number, ts_hour) in the hourly weather forecast.
--
--   This table is intentionally shaped to match the ML training data
--   (gold.traffic_and_weather_lane1 / lane2), except for:
--     • No realized traffic targets (no avg_speed / vehicle_count for future)
--     • Lag features are approximated from latest known history snapshot
--
-- MAIN FEATURE GROUPS
--   • Time-of-day / cyclic calendar features
--   • Rush hour & weekend flags
--   • Core and derived weather features
--   • Holiday distance features (days to / from next / previous holiday)
--   • Traffic snapshot “lags” based on latest available history
--
-- IMPORTANT DESIGN NOTE (lags)
--   • `vehicle_count_lag_1h` and `avg_speed_lag_1h` here are NOT true 1h lags
--     for each forecast hour. They are:
--         “the latest known hourly traffic before inference time”
--     repeated for all future rows of that station.
--   • This is good enough for a simple baseline model, but it is not a
--     fully dynamic time series lag for each forecast hour.
-- =============================================================================

WITH forecast_with_time_features AS (
    SELECT
        ------------------------------
        -- Station & time identifiers
        -- ---------------------------
        -- One row per station (tms_number) and forecast hour (ts_hour).
        ------------------------------
        w.tms_number,
        w.ts_hour,

        ---------------------------------------------------------------------
        -- CYCLIC TIME FEATURES
        ---------------------------------------------------------------------
        -- Encode hour, weekday and month on a circle using sin/cos, so that
        -- values close to each other in time are also close in feature space.
        -- Examples:
        --   • 23:00 and 00:00 are neighbours (hour)
        --   • Sunday and Monday are neighbours (weekday)
        --   • December and January are neighbours (month)
        ---------------------------------------------------------------------
        sin(2 * pi() * EXTRACT(HOUR FROM w.ts_hour) / 24.0) AS hour_sin,
        cos(2 * pi() * EXTRACT(HOUR FROM w.ts_hour) / 24.0) AS hour_cos,

        sin(2 * pi() * EXTRACT(DOW FROM w.ts_hour) / 7.0) AS weekday_sin,
        cos(2 * pi() * EXTRACT(DOW FROM w.ts_hour) / 7.0) AS weekday_cos,

        sin(2 * pi() * EXTRACT(MONTH FROM w.ts_hour) / 12.0) AS month_sin,
        cos(2 * pi() * EXTRACT(MONTH FROM w.ts_hour) / 12.0) AS month_cos,

        -- -------------------------------------------------------------------
        -- RUSH HOUR FLAG (is_rush_hour)
        -- -------------------------------------------------------------------
        -- 1 = weekday (Mon–Fri, DOW 1–5) AND hour in typical rush windows
        --     • morning:  07–09
        --     • afternoon: 15–17
        -- 0 otherwise.
        -- Used to capture commuting patterns not explained by weather alone.
        -- -------------------------------------------------------------------
        CASE
            WHEN EXTRACT(DOW FROM w.ts_hour) BETWEEN 1 AND 5
             AND EXTRACT(HOUR FROM w.ts_hour) IN (7, 8, 9, 15, 16, 17)
            THEN 1 ELSE 0
        END AS is_rush_hour,

        -- -------------------------------------------------------------------
        -- WEEKEND FLAG (is_weekend)
        -- -------------------------------------------------------------------
        -- 1 = Saturday or Sunday (DOW 6 or 0), 0 otherwise.
        -- Weekend traffic patterns differ from weekdays (shopping, leisure).
        -- -------------------------------------------------------------------
        CASE
            WHEN EXTRACT(DOW FROM w.ts_hour) IN (0, 6)
            THEN 1 ELSE 0
        END AS is_weekend,

        -- -------------------------------------------------------------------
        -- WEATHER FEATURES (RAW + LIGHTLY TRANSFORMED)
        -- -------------------------------------------------------------------
        -- Temperature is clamped to [-30, 30] °C to avoid extreme outliers
        -- that can distort linear models without adding useful information.
        -- Other fields are passed through from the forecast as-is.
        -- -------------------------------------------------------------------
        GREATEST(LEAST(w.temperature_2m, 30), -30) AS temperature,

        w.dewpoint_2m,
        w.apparent_temperature,
        w.relative_humidity_2m,
        w.heat_index,
        w.precipitation,
        w.rain,
        w.snowfall,
        w.snow_depth,
        w.is_precipitating,
        w.has_snow,
        w.is_raining,
        w.surface_pressure,
        w.cloud_cover,
        w.cloud_cover_low,
        w.cloud_cover_mid,
        w.cloud_cover_high,
        w.shortwave_radiation,
        w.direct_radiation,
        w.diffuse_radiation,
        w.is_daylight,
        w.wind_speed_10m,
        w.wind_direction_10m,
        w.wind_gusts_10m,

        -- -------------------------------------------------------------------
        -- DERIVED WEATHER FLAGS
        -- -------------------------------------------------------------------
        -- These condense several numeric weather signals into simple
        -- binary features that are easier for the model to use and
        -- often align better with domain concepts (e.g. “it is slippery”).
        -- -------------------------------------------------------------------
        -- has_precipitation:
        --   1 = either rain or snowfall amount > 0, 0 otherwise.
        ---------------------------------------------------------------------
        CASE
            WHEN (w.precipitation > 0 OR w.snowfall > 0)
            THEN 1 ELSE 0
        END AS has_precipitation,

        ---------------------------------------------------------------------
        -- is_freezing:
        --   1 = temperature at or below 0°C, 0 otherwise.
        --   Captures risk of ice and packed snow.
        ---------------------------------------------------------------------
        CASE
            WHEN w.temperature_2m <= 0
            THEN 1 ELSE 0
        END AS is_freezing,

        ---------------------------------------------------------------------
        -- slippery_conditions:
        --   1 = temperature in (-5 ... +2 °C) AND some form of precipitation.
        --   This is a hand-crafted proxy for typical “black ice” conditions.
        ---------------------------------------------------------------------
        CASE
            WHEN w.temperature_2m BETWEEN -5 AND 2
             AND (w.precipitation > 0 OR w.snowfall > 0)
            THEN 1 ELSE 0
        END AS slippery_conditions,

        -- -------------------------------------------------------------------
        -- INTERACTION FEATURE: CHALLENGING CONDITIONS
        -- -------------------------------------------------------------------
        -- challenging_conditions:
        --   1 = DARK (is_daylight = false) AND
        --       (raining OR snow on the ground)
        --   0 otherwise.
        --
        -- Idea: combined poor visibility + bad road surface often has a
        -- stronger effect on traffic than either alone.
        -- -------------------------------------------------------------------
        CASE
            WHEN w.is_daylight = false
             AND (w.is_raining = true OR w.snowfall > 0)
            THEN 1 ELSE 0
        END AS challenging_conditions,

        -- -------------------------------------------------------------------
        -- HOLIDAY FEATURES
        -- -------------------------------------------------------------------
        -- Public holidays can significantly change traffic volumes and
        -- patterns (commuting vs. leisure traffic).
        --
        -- Features:
        --   • is_holiday:
        --       1 if ts_hour date is a Finnish public holiday, 0 otherwise.
        --   • days_to_holiday:
        --       days until the next holiday (>= 0 on holiday itself).
        --   • days_from_holiday:
        --       days since the previous holiday (>= 0 on holiday itself).
        --
        -- These allow the model to learn “holiday eves”, “holiday weeks”
        -- etc. without hard-coding specific dates into the model.
        -- -------------------------------------------------------------------
        CASE WHEN h.holiday_date IS NOT NULL THEN 1 ELSE 0 END AS is_holiday,

        (
            SELECT MIN(date_diff('day', DATE(w.ts_hour), h2.holiday_date))
            FROM {{ ref('holidays_raw') }} AS h2
            WHERE h2.holiday_date >= DATE(w.ts_hour)
        ) AS days_to_holiday,

        (
            SELECT MIN(date_diff('day', h3.holiday_date, DATE(w.ts_hour)))
            FROM {{ ref('holidays_raw') }} AS h3
            WHERE h3.holiday_date <= DATE(w.ts_hour)
        ) AS days_from_holiday

    FROM {{ ref('weather_forecast_hourly') }} AS w

    -- Most timestamps are not holidays, so we use a left join
    LEFT JOIN {{ ref('holidays_raw') }} AS h
      ON DATE(w.ts_hour) = h.holiday_date
),

-- -------------------------------------------------------------------
-- LATEST KNOWN TRAFFIC PER STATION (APPROX “LAG FEATURES”)
-- -------------------------------------------------------------------
-- This block finds, for each station:
--   • the most recent hourly traffic observation (ts_hour)
--   • its vehicle_count and avg_speed_lane_1
--
-- We then reuse these as static “lag-like” features for ALL future
-- forecast hours of that station.
--
-- NOTE:
--   This is intentionally a simple snapshot:
--     “what did traffic look like most recently before inference?”
--   It does NOT compute a true 1-hour lag per forecast ts_hour.
-- -------------------------------------------------------------------
latest_traffic AS (
    SELECT
        tms_number,
        ts_hour,
        vehicle_count,
        avg_speed_lane_1,
        ROW_NUMBER() OVER (
            PARTITION BY tms_number
            ORDER BY ts_hour DESC
        ) AS rn
    FROM {{ ref('traffic_and_weather_lane1') }}
),

traffic_snapshot AS (
    SELECT
        tms_number,
        ts_hour AS snapshot_ts,          -- last observed traffic timestamp
        vehicle_count     AS vehicle_count_lag_1h,
        avg_speed_lane_1  AS avg_speed_lag_1h
    FROM latest_traffic
    WHERE rn = 1
)

-- -------------------------------------------------------------------
-- FINAL SELECTION
-- -------------------------------------------------------------------
-- Output:
--   One row per (tms_number, ts_hour) in the forecast horizon with:
--     • time / calendar features
--     • raw and derived weather features
--     • holiday features
--     • “lag-like” traffic snapshot features
--
-- The column order and names are aligned with the ML training datasets
-- used by the Python models (traffic_and_weather_lane*).
-- -------------------------------------------------------------------
SELECT
    f.tms_number,
    f.ts_hour,

    -- Cyclic time features
    f.hour_sin,
    f.hour_cos,
    f.weekday_sin,
    f.weekday_cos,
    f.month_sin,
    f.month_cos,

    -- Calendar flags
    f.is_rush_hour,
    f.is_weekend,

    -- Weather features
    f.temperature,
    f.dewpoint_2m,
    f.apparent_temperature,
    f.relative_humidity_2m,
    f.heat_index,
    f.precipitation,
    f.rain,
    f.snowfall,
    f.snow_depth,
    f.is_precipitating,
    f.has_snow,
    f.is_raining,
    f.surface_pressure,
    f.cloud_cover,
    f.cloud_cover_low,
    f.cloud_cover_mid,
    f.cloud_cover_high,
    f.shortwave_radiation,
    f.direct_radiation,
    f.diffuse_radiation,
    f.is_daylight,
    f.wind_speed_10m,
    f.wind_direction_10m,
    f.wind_gusts_10m,

    -- Derived weather flags
    f.has_precipitation,
    f.is_freezing,
    f.slippery_conditions,

    -- Interaction features
    f.challenging_conditions,

    -- Holiday features
    f.is_holiday,
    f.days_to_holiday,
    f.days_from_holiday,

    -- Traffic lag-like features
    -- NOTE: same snapshot value is reused for all future hours of station.
    ts.vehicle_count_lag_1h,
    ts.avg_speed_lag_1h

FROM forecast_with_time_features f
LEFT JOIN traffic_snapshot ts
  ON f.tms_number = ts.tms_number
ORDER BY f.tms_number, f.ts_hour
