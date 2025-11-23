{{ config(
    materialized='table'
) }}

-- Bronze layer: LAM traffic measurement data with properly named columns
-- Source: CSV files from Fintraffic LAM stations (385M+ rows)

WITH raw_csv AS (
    SELECT
        column00, column01, column02, column03, column04, column05,
        column06, column07, column08, column09, column10, column11,
        column12, column13, column14, column15
    FROM read_csv_auto('data/staging/lam_history/**/*.csv',
                       delim=';',
                       header=false,
                       names=['column00', 'column01', 'column02', 'column03',
                              'column04', 'column05', 'column06', 'column07',
                              'column08', 'column09', 'column10', 'column11',
                              'column12', 'column13', 'column14', 'column15'])
)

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
FROM raw_csv