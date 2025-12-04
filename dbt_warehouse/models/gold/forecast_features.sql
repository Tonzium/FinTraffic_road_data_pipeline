{{ config(materialized='table') }}

-- =============================================================================
-- GOLD LAYER: Weather Forecast Features for Traffic Prediction
-- =============================================================================
--
-- PURPOSE:
--   Prepare weather forecast data with all necessary features for ML inference.
--   This table has the SAME feature structure as training data (traffic_and_weather_lane*)
--   but for FUTURE timepoints, enabling traffic speed predictions.
--
-- DATA FLOW:
--   silver.weather_forecast_hourly → forecast_features (gold) → ML models → traffic predictions
--
-- KEY FEATURES INCLUDED:
--   ✓ Cyclic time features (hour_sin/cos, weekday_sin/cos, month_sin/cos)
--   ✓ Calendar flags (is_rush_hour, is_weekend)
--   ✓ Holiday features (is_holiday, days_to_holiday, days_from_holiday)
--   ✓ Weather features (temperature, precipitation, wind, cloud, radiation)
--   ✓ Derived weather flags (is_daylight, has_precipitation, is_freezing,
--                            slippery_conditions, challenging_conditions)
--
-- FEATURES NOT INCLUDED (because they depend on past traffic):
--   ✗ target_speed (this is what we're predicting!)
--   ✗ vehicle_count (no future traffic data available)
--   ✗ lag features (lag_1h, lag_2h, lag_3h)
--   ✗ moving averages (ma_1h, ma_3h, ma_5h, ma_10h)
--   ✗ rolling statistics (rolling_std)
--
-- COMPATIBILITY:
--   Feature names and transformations MATCH training data exactly
--   Models trained on traffic_and_weather_lane* can directly use these features
--
-- =============================================================================

WITH forecast_with_time_features AS (
    SELECT
        ------------------------------
        -- Station & Time identifiers
        ------------------------------
        w.tms_number,
        w.ts_hour,

        ---------------------------------------------------------------------
        -- CYCLIC TIME FEATURES
        --
        -- Encode hour, weekday, and month as continuous cycles using sin/cos.
        -- This helps ML models understand periodic patterns:
        -- - Hour: 23:00 and 00:00 are close together
        -- - Weekday: Sunday and Monday are adjacent
        -- - Month: December and January are near each other
        ---------------------------------------------------------------------
        -- Hour (0–23)
        sin(2 * pi() * EXTRACT(HOUR FROM w.ts_hour) / 24.0) AS hour_sin,
        cos(2 * pi() * EXTRACT(HOUR FROM w.ts_hour) / 24.0) AS hour_cos,

        -- Weekday (0–6, DuckDB DOW)
        sin(2 * pi() * EXTRACT(DOW FROM w.ts_hour) / 7.0) AS weekday_sin,
        cos(2 * pi() * EXTRACT(DOW FROM w.ts_hour) / 7.0) AS weekday_cos,

        -- Month (1–12)
        sin(2 * pi() * EXTRACT(MONTH FROM w.ts_hour) / 12.0) AS month_sin,
        cos(2 * pi() * EXTRACT(MONTH FROM w.ts_hour) / 12.0) AS month_cos,

        -- -------------------------------------------------------------------
        -- RUUHKA-AIKA
        --
        -- is_rush_hour:
        --   1, jos arkipäivä (ma–pe, DOW 1–5) ja tunti kuuluu ruuhka-aikaan
        --      (7–9 tai 15–17), muuten 0.
        -- -------------------------------------------------------------------
        CASE
            WHEN EXTRACT(DOW FROM w.ts_hour) BETWEEN 1 AND 5
            AND EXTRACT(HOUR FROM w.ts_hour) IN (7, 8, 9, 15, 16, 17)
            THEN 1
            ELSE 0
        END AS is_rush_hour,

        -- -------------------------------------------------------------------
        -- WEEKEND
        --
        -- is_weekend:
        --   1 if the day of week is Saturday (DOW = 6) or Sunday (DOW = 0),
        --   otherwise 0.
        -- -------------------------------------------------------------------
        CASE
            WHEN EXTRACT(DOW FROM w.ts_hour) IN (0, 6)
            THEN 1
            ELSE 0
        END AS is_weekend,

        -- -------------------------------------------------------------------
        -- WEATHER FEATURES
        --
        -- Core weather conditions that affect traffic patterns.
        -- Temperature clamped to [-30, 30]°C to handle extremes.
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
        --
        -- has_precipitation:
        --   1 if it is raining OR snowing (based on the numeric variables
        --   precipitation and snowfall), otherwise 0.
        --
        -- is_freezing:
        --   1 if the temperature is ≤ 0 °C (freezing point), otherwise 0.
        --
        -- slippery_conditions:
        --   1 if the temperature is in the near-freezing range (-5 ... +2 °C)
        --      AND it is raining OR snowing at the same time → typical
        --      slipping risk in road conditions, otherwise 0.
        --
        -- These flags condense several weather variables into domain-specific
        -- binary signals that are easy for the ML model to utilize.
        -- -------------------------------------------------------------------
        CASE
            WHEN (w.precipitation > 0 OR w.snowfall > 0)
            THEN 1
            ELSE 0
        END AS has_precipitation,

        CASE
            WHEN w.temperature_2m <= 0
            THEN 1
            ELSE 0
        END AS is_freezing,

        CASE
            WHEN w.temperature_2m BETWEEN -5 AND 2
            AND (w.precipitation > 0 OR w.snowfall > 0)
            THEN 1
            ELSE 0
        END AS slippery_conditions,


        -- -------------------------------------------------------------------
        -- INTERACTION FEATURES
        --
        -- Combined conditions that create challenging driving situations
        -- -------------------------------------------------------------------
        -- Challenging conditions: dark AND (rainy OR snowy)
        CASE
            WHEN w.is_daylight = false
             AND (w.is_raining = true OR w.snowfall > 0)
            THEN 1
            ELSE 0
        END AS challenging_conditions,

        -- -------------------------------------------------------------------
        -- HOLIDAY FEATURES
        --
        -- Finnish public holidays affect traffic patterns significantly.
        -- Calculate distance to nearest holidays (before and after).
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

    -- Left join holidays (most days are not holidays)
    LEFT JOIN {{ ref('holidays_raw') }} AS h
      ON DATE(w.ts_hour) = h.holiday_date
)

-- -------------------------------------------------------------------
-- Final Selection
--
-- Select all features in the same order as training data
-- for consistency with ML models
-- -------------------------------------------------------------------
SELECT
    tms_number,
    ts_hour,

    -- Cyclic time features (critical for capturing patterns)
    hour_sin,
    hour_cos,
    weekday_sin,
    weekday_cos,
    month_sin,
    month_cos,

    -- Calendar flags
    is_rush_hour,
    is_weekend,  

    -- Weather features
    temperature,
    dewpoint_2m,
    apparent_temperature,
    relative_humidity_2m,
    heat_index,
    precipitation,
    rain,
    snowfall,
    snow_depth,
    is_precipitating,
    has_snow,
    is_raining,
    surface_pressure,
    cloud_cover,
    cloud_cover_low,
    cloud_cover_mid,
    cloud_cover_high,
    shortwave_radiation,
    direct_radiation,
    diffuse_radiation,
    is_daylight,
    wind_speed_10m,
    wind_direction_10m,
    wind_gusts_10m,

    -- Derived weather flags
    has_precipitation,
    is_freezing,
    slippery_conditions,

    -- Interaction features
    challenging_conditions,

    -- Holiday features
    is_holiday,
    days_to_holiday,
    days_from_holiday

FROM forecast_with_time_features
ORDER BY tms_number, ts_hour
