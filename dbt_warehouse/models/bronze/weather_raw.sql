{{
    config(
        materialized='table'
    )
}}

-- Bronze layer for weather data from Open-Meteo API
-- Source: JSON files in data/staging/weather_history/
-- Each row represents one hourly weather measurement at a TMS station location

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
    FROM read_json_auto('data/staging/weather_history/*/*/*/*.json')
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
