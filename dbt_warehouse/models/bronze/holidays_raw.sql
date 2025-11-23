{{
    config(
        materialized='table'
    )
}}

-- Bronze layer for Finnish public holidays from Nager.Date API
-- Source: JSON files in data/staging/holiday/
-- Each row represents one public holiday in Finland

WITH raw_json AS (
    SELECT
        date,
        localName AS local_name,
        name,
        countryCode AS country_code,
        fixed,
        global,
        counties,
        launchYear AS launch_year,
        types
    FROM read_json_auto('data/staging/holiday/*.json')
)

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

FROM raw_json
