{{
    config(
        materialized='table'
    )
}}

-- Bronze layer for Finnish public holidays from Nager.Date API
-- Source: JSON files in data/staging/holiday/
-- Each row represents one public holiday in Finland

SELECT
    -- Holiday date and names
    CAST(date AS DATE) AS holiday_date,
    local_name AS local_name_finnish,
    name AS name_english,

    -- Country information
    country_code,

    -- Holiday characteristics
    CAST(fixed AS BOOLEAN) AS is_fixed_date,
    CAST(global AS BOOLEAN) AS is_nationwide,

    -- Additional metadata
    counties,
    launch_year,

    -- Holiday type (array of strings, e.g., ['Public'])
    types AS holiday_types

FROM {{ source('staging', 'holidays_raw_source') }}
