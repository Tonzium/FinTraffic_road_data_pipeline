{{ config(
    materialized='table'
) }}

-- Silver layer: Clean hourly weather data
-- Source: bronze.weather_raw (Open-Meteo API)
-- Provides cleaned weather observations with derived features

-- Time handled by DuckDB
-- Winter UTC+2 hours
-- Summer UTC+3 hours
-- important that traffic_hourly.sql and weather_hourly.sql times match

with cleaned as (
    select
        -- Station identifiers
        tms_number,
        station_name,
        station_latitude,
        station_longitude,

        -- Convert UTC -> Europe/Helsinki by using duckDB
        -- Cast measurement_time to TIMESTAMP first
        (
            (measurement_time::TIMESTAMP AT TIME ZONE 'UTC')
            AT TIME ZONE 'Europe/Helsinki'
        ) as local_time,

        -- Temporal information (DST handled automatically)
        date_trunc('hour',
            (measurement_time::TIMESTAMP AT TIME ZONE 'UTC')
            AT TIME ZONE 'Europe/Helsinki'
        ) as ts_hour,

        date_trunc('day',
            (measurement_time::TIMESTAMP AT TIME ZONE 'UTC')
            AT TIME ZONE 'Europe/Helsinki'
        ) as measurement_date,

        extract(hour from
            (measurement_time::TIMESTAMP AT TIME ZONE 'UTC')
            AT TIME ZONE 'Europe/Helsinki'
        ) as hour_of_day,

        extract(dow from
            (measurement_time::TIMESTAMP AT TIME ZONE 'UTC')
            AT TIME ZONE 'Europe/Helsinki'
        ) as day_of_week,

        -- Temperature variables (°C)
        temperature_2m,
        dewpoint_2m,
        apparent_temperature,
        relative_humidity_2m,

        -- Precipitation (mm and cm)
        -- remove possible nulls -> 0
        coalesce(precipitation, 0) as precipitation,
        coalesce(rain, 0) as rain,
        coalesce(snowfall, 0) as snowfall,
        coalesce(snow_depth, 0) as snow_depth,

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
        wind_gusts_10m,

        -- Location info (from Open-Meteo, may differ slightly from station)
        open_meteo_latitude,
        open_meteo_longitude,
        elevation,
        timezone

    from {{ ref('weather_raw') }}
    where measurement_time is not null
)

select
    -- Station identifiers
    tms_number,
    station_name,
    station_latitude,
    station_longitude,

    -- Temporal information
    ts_hour,
    measurement_date,
    hour_of_day,
    day_of_week,

    -- Temperature variables
    temperature_2m,
    dewpoint_2m,
    apparent_temperature,
    relative_humidity_2m,

    -- Data transformation: Temperature-humidity index
    -- More commonly known "Feels like temperature"
    -- No nulls
    case
        when relative_humidity_2m is not null
        then temperature_2m
             - 0.55 * (1 - relative_humidity_2m / 100)
             * (temperature_2m - 14.5)
        else null
    end as heat_index,

    -- Precipitation
    precipitation,
    rain,
    snowfall,
    snow_depth,

    -- Data transformation: Precipitation flags
    case when precipitation > 0 then true else false end as is_precipitating,
    case when snowfall > 0 or snow_depth > 0 then true else false end as has_snow,
    case when rain > 0 then true else false end as is_raining,

    -- Pressure
    surface_pressure,

    -- Cloud cover
    cloud_cover,
    cloud_cover_low,
    cloud_cover_mid,
    cloud_cover_high,

    -- Radiation
    shortwave_radiation,
    direct_radiation,
    diffuse_radiation,

    -- Data transformation: Daylight indicator (based on radiation)
    case when shortwave_radiation > 10 then true else false end as is_daylight,

    -- Wind
    wind_speed_10m,
    wind_direction_10m,
    wind_gusts_10m,

    -- Data transformation: Wind categories
    case
        when wind_speed_10m < 5 then 'Calm'
        when wind_speed_10m < 15 then 'Light'
        when wind_speed_10m < 30 then 'Moderate'
        when wind_speed_10m < 50 then 'Strong'
        else 'Storm'
    end as wind_category,

    -- Location metadata
    open_meteo_latitude,
    open_meteo_longitude,
    elevation,
    timezone

from cleaned
