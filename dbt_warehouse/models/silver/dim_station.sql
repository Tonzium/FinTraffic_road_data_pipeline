{{ config(
    materialized='table'
) }}

-- Silver layer: Clean dimension table for TMS stations
-- Source: bronze.stations_raw
-- Provides clean, analytics-ready station metadata

with cleaned as (
    select
        station_id,
        tms_number,
        station_name,

        -- Geographic coordinates
        longitude,
        latitude,
        elevation,

        -- Station properties
        bearing,
        collection_status,
        state,
        data_updated_time,

        -- Classification flags
        road_type,

        -- Extract road number
        case
            when station_name like 'vt4%' then 4
            when station_name ~ '^vt([0-9]+)' then cast(regexp_extract(station_name, 'vt([0-9]+)', 1) as integer)
            else null
        end as road_number

    from {{ ref('stations_raw') }}

    -- Filter for active stations with valid coordinates
    where collection_status = 'GATHERING'
      and latitude is not null
      and longitude is not null
)

select
    station_id,
    tms_number,
    station_name,

    -- Geographic information
    longitude,
    latitude,
    elevation,
    bearing,

    -- Operational status
    collection_status,
    state,
    data_updated_time,

    -- Road classification
    road_number,
    road_type,


from cleaned
order by tms_number
