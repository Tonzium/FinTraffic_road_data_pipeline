{{
    config(
        materialized='table'
    )
}}

-- =============================================================================
-- BRONZE LAYER: Weather Raw Data
-- =============================================================================
--
-- PURPOSE:
--   Load raw weather data from Open-Meteo API for traffic station locations.
--   This is the first layer in our data pipeline (Bronze → Silver → Gold).
--
-- DATA SOURCE:
--   - JSON files from Open-Meteo Historical Weather API
--   - Location: data/staging/{{ var('road') }}/weather/**/*.json
--   - Each file contains hourly weather for one station/date
--   - Road: Configured via dbt_project.yml vars.road (default: vt4)
--
-- TRANSFORMATIONS APPLIED:
--   ✓ JSON parsing and flattening (UNNEST hourly arrays)
--   ✓ Column renaming (tmsNumber → tms_number, etc.)
--   ✗ NO data filtering (all raw data preserved)
--   ✗ NO outlier removal (happens in silver/gold layer)
--   ✗ NO derived features (happens in silver layer)
--
-- COLUMNS INCLUDED:
--   Station Info:
--     - tms_number: Traffic station ID (links to traffic data)
--     - station_name, station_latitude, station_longitude
--     - open_meteo_latitude/longitude: API's nearest grid point
--     - elevation, timezone
--
--   Temporal:
--     - measurement_date, measurement_time (hourly)
--
--   Temperature (°C):
--     - temperature_2m, dewpoint_2m, apparent_temperature
--
--   Precipitation (mm/cm):
--     - precipitation, rain, snowfall, snow_depth
--
--   Atmospheric:
--     - relative_humidity_2m (%)
--     - surface_pressure (hPa)
--     - cloud_cover (%), cloud_cover_low/mid/high (%)
--
--   Radiation (W/m²):
--     - shortwave_radiation, direct_radiation, diffuse_radiation
--
--   Wind:
--     - wind_speed_10m (km/h), wind_direction_10m (degrees)
--     - wind_gusts_10m (km/h)
--
-- COLUMNS REMOVED:
--   ✗ None - all API fields preserved
--
-- DATA QUALITY NOTES:
--   - Raw data from Open-Meteo (high quality, reanalysis-based)
--   - Temperature clamping happens in GOLD layer (-30 to +30°C)
--   - Derived features (is_raining, has_snow, etc.) added in SILVER layer
--
-- NEXT STEP:
--   → Silver layer (weather_hourly.sql) adds derived features and timezone conversion
--
-- =============================================================================

WITH raw_json AS (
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

        UNNEST(open_meteo.hourly.time) AS measurement_time,
        UNNEST(open_meteo.hourly.temperature_2m) AS temperature_2m,
        UNNEST(open_meteo.hourly.relative_humidity_2m) AS relative_humidity_2m,
        UNNEST(open_meteo.hourly.dewpoint_2m) AS dewpoint_2m,
        UNNEST(open_meteo.hourly.apparent_temperature) AS apparent_temperature,
        UNNEST(open_meteo.hourly.precipitation) AS precipitation,
        UNNEST(open_meteo.hourly.rain) AS rain,
        UNNEST(open_meteo.hourly.snowfall) AS snowfall,
        UNNEST(open_meteo.hourly.snow_depth) AS snow_depth,
        UNNEST(open_meteo.hourly.surface_pressure) AS surface_pressure,
        UNNEST(open_meteo.hourly.cloud_cover) AS cloud_cover,
        UNNEST(open_meteo.hourly.cloud_cover_low) AS cloud_cover_low,
        UNNEST(open_meteo.hourly.cloud_cover_mid) AS cloud_cover_mid,
        UNNEST(open_meteo.hourly.cloud_cover_high) AS cloud_cover_high,
        UNNEST(open_meteo.hourly.shortwave_radiation) AS shortwave_radiation,
        UNNEST(open_meteo.hourly.direct_radiation) AS direct_radiation,
        UNNEST(open_meteo.hourly.diffuse_radiation) AS diffuse_radiation,
        UNNEST(open_meteo.hourly.wind_speed_10m) AS wind_speed_10m,
        UNNEST(open_meteo.hourly.wind_direction_10m) AS wind_direction_10m,
        UNNEST(open_meteo.hourly.wind_gusts_10m) AS wind_gusts_10m
    FROM read_json_auto('data/staging/{{ var('road') }}/weather/*/*/*/*.json')
)

SELECT
    -- Station identifiers
    tmsNumber AS tms_number,
    station_name,
    station_latitude,
    station_longitude,

    -- Open-Meteo location (may differ slightly from station location)
    open_meteo_latitude,
    open_meteo_longitude,
    elevation,
    timezone,

    -- Temporal information
    measurement_date,
    measurement_time,

    -- Temperature variables (°C)
    temperature_2m,
    dewpoint_2m,
    apparent_temperature,

    -- Humidity (%)
    relative_humidity_2m,

    -- Precipitation (mm and cm)
    precipitation,
    rain,
    snowfall,
    snow_depth,

    -- Pressure (hPa)
    surface_pressure,

    -- Cloud cover (%)
    cloud_cover,
    cloud_cover_low,
    cloud_cover_mid,
    cloud_cover_high,

    -- Radiation (W/m²)
    shortwave_radiation,
    direct_radiation,
    diffuse_radiation,

    -- Wind (km/h for speed, degrees for direction)
    wind_speed_10m,
    wind_direction_10m,
    wind_gusts_10m

FROM raw_json
