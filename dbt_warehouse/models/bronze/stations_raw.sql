{{
    config(
        materialized='table',
        schema='bronze'
    )
}}

-- Bronze layer for TMS station metadata
-- Source: JSON files in data/staging/stations/
-- Each row represents one traffic measurement station with its location and properties

SELECT
    CAST(station_id AS INTEGER) AS station_id,
    CAST(tms_number AS INTEGER) AS tms_number,
    station_name,

    -- Geographic coordinates
    CAST(longitude AS DOUBLE) AS longitude,
    CAST(latitude AS DOUBLE) AS latitude,
    CAST(elevation AS DOUBLE) AS elevation,

    -- Station properties
    CAST(bearing AS INTEGER) AS bearing,
    collection_status,
    state,
    CAST(data_updated_time AS TIMESTAMP) AS data_updated_time,

    -- Derived fields for filtering
    CASE
        WHEN station_name LIKE 'vt4%' THEN TRUE
        ELSE FALSE
    END AS is_highway_4,

    CASE
        WHEN station_name LIKE 'vt%' THEN SPLIT_PART(station_name, '_', 1)
        WHEN station_name LIKE 'kt%' THEN SPLIT_PART(station_name, '_', 1)
        WHEN station_name LIKE 'st%' THEN SPLIT_PART(station_name, '_', 1)
        ELSE NULL
    END AS road_type

FROM {{ source('bronze_sources', 'stations_raw_source') }}
