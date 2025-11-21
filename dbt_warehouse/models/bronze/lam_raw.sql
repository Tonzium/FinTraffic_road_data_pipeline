{{ config(
    materialized='table'
) }}

SELECT
    column00 AS tms_point_id,
    column01 AS year,
    column02 AS ordinal_date,
    column03 AS hour,
    column04 AS minute,
    column05 AS second,
    column06 AS centisecond,
    column07 AS length_m,
    column08 AS lane,
    column09 AS direction,
    column10 AS vehicle_class,
    column11 AS speed_kmh,
    column12 AS faulty,
    column13 AS total_time,
    column14 AS time_interval,
    column15 AS queue_start
FROM {{ source('bronze_sources', 'lam_raw_source') }}