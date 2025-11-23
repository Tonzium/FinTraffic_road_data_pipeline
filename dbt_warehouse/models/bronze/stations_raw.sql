{{
    config(
        materialized='table'
    )
}}

-- Bronze layer for TMS station metadata
-- Source: GeoJSON file in data/staging/stations/
-- Each row represents one traffic measurement station with its location and properties

WITH raw_stations_json AS (
    SELECT
        (feature ->> '$.id') AS station_id,
        ((feature -> '$.properties') ->> '$.tmsNumber') AS tms_number,
        ((feature -> '$.properties') ->> '$.name') AS station_name,
        (((feature -> '$.geometry') -> '$.coordinates') ->> '$[0]') AS longitude,
        (((feature -> '$.geometry') -> '$.coordinates') ->> '$[1]') AS latitude,
        (((feature -> '$.geometry') -> '$.coordinates') ->> '$[2]') AS elevation,
        ((feature -> '$.properties') ->> '$.bearing') AS bearing,
        ((feature -> '$.properties') ->> '$.collectionStatus') AS collection_status,
        ((feature -> '$.properties') ->> '$.state') AS state,
        ((feature -> '$.properties') ->> '$.dataUpdatedTime') AS data_updated_time
    FROM (
        SELECT UNNEST(features) AS feature
        FROM read_json_auto('data/staging/stations/stations_raw.json')
    )
)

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

FROM raw_stations_json
