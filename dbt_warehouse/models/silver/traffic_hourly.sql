{{ config(
    materialized = 'table'
) }}



with base as (
    select
        tms_point_id           as tms_number,
        direction              as direction,
        lane                   as lane,
        vehicle_class          as vehicle_class,
        speed_kmh              as speed,
        faulty,

        -- Build a proper timestamp from the time fields.
        -- year is given only last two digits so we add 2000
        (
            make_timestamp(2000 + year::INTEGER, 1, 1, hour, minute, second)
            + (ordinal_date - 1) * interval 1 day
        ) as ts

    from {{ ref('lam_raw') }}
),

bucketed as (
    select
        tms_number,
        direction,
        lane,
        vehicle_class,
        date_trunc('hour', ts) as ts_hour,
        date_trunc('day', ts)  as calendar_date,
        speed,
        faulty
    from base
),

summary as (
    select
        tms_number,
        vehicle_class,
        ts_hour,
        count(*)                                                    as vehicle_count,
        -- Lane / direction specific averages
        avg(speed) filter (where direction = 1)                    as avg_speed_lane_1,
        avg(speed) filter (where direction = 2)                    as avg_speed_lane_2,
        
        -- Lane / direction specific quantiles
        quantile_cont(speed, 0.50) filter (where direction = 1)    as median_speed_lane_1,
        quantile_cont(speed, 0.20) filter (where direction = 1)    as p20_speed_lane_1,
        quantile_cont(speed, 0.85) filter (where direction = 1)    as p85_speed_lane_1,

        quantile_cont(speed, 0.50) filter (where direction = 2)    as median_speed_lane_2,
        quantile_cont(speed, 0.20) filter (where direction = 2)    as p20_speed_lane_2,
        quantile_cont(speed, 0.85) filter (where direction = 2)    as p85_speed_lane_2,

        -- Faulty counts / share
        sum(case when faulty = 1 then 1 else 0 end)               as faulty_count,
        avg(case when faulty = 1 then 1.0 else 0.0 end)           as share_faulty
    from bucketed
    group by
        tms_number,
        vehicle_class,
        ts_hour
)

select * from summary
