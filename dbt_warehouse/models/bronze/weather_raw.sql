{{
    config(
        materialized='table',
        schema='bronze'
    )
}}

-- Bronze layer for weather data from Open-Meteo API
-- Source: JSON files in data/staging/weather_history/
-- Each row represents one hourly weather measurement at a TMS station location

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

FROM {{ source('bronze_sources', 'weather_raw_source') }}
