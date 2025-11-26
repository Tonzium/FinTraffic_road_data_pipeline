{{ config(
    materialized='table'
) }}

-- Silver layer: Clean dimension table for TMS stations
-- Source: bronze.stations_raw
-- Provides clean, analytics-ready station metadata

select
    station_id,
    tms_number,
    station_name,

    longitude,
    latitude,
    elevation,
    bearing,

    collection_status,
    state,
    data_updated_time

from {{ ref('stations_raw') }}
order by tms_number
