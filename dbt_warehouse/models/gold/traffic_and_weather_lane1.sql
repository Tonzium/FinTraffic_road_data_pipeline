{{ config(materialized='table') }}

-- LANE 1
-- =============================================================================
-- MALLI: traffic_and_weather_lane1.sql
--
-- TARKOITUS:
--   Gold-tason taulu, joka sisältää tuntikohtaisen liikenteen, sään ja
--   kalenteriin liittyvät featuret valitulle kaistalle (lane 1).
--   Taulu on tarkoitettu erityisesti koneoppimismallien opetus- ja
--   ennustedatan lähteeksi.
--
-- KESKEISET OMINAISUUDET:
--   - nopeus- ja määräfeaturet valitulta kaistalta
--   - Nopeudet rajattu välille 0–300 outlierien poistamiseksi
--   - viivelagit (1h, 2h, 3h) nopeudelle
--   - sääfeaturet Open-Meteo-pohjaisesta weather_hourly-taulusta
--   - sykliset aika-featuret (tunti, viikonpäivä, kuukausi sin/cos-muodossa)
--   - juhlapäiväfeaturet (onko pyhä, etäisyys edelliseen / seuraavaan pyhään)
--
-- LÄHDETAULUT:
--   - silver.traffic_hourly
--   - silver.weather_hourly
--   - bronze.holidays_raw (vuosien 2024–2025 pyhäpäivät)
--
-- HUOM:
--   - lämpötila clampataan välille [-30, 30] ääriarvojen siivoamiseksi
--   - wind_category jätetään pois (kategorinen derivaatta tuulitiedoista)

-- =============================================================================

WITH traffic_clean AS (
    SELECT
        t.*,
        -- Lane 1 nopeudet rajattuna välille 0–300 outlierien poistamiseksi
        GREATEST(LEAST(t.avg_speed_lane_1,   300), 0) AS avg_speed_lane1_clamped,
        GREATEST(LEAST(t.median_speed_lane_1,300), 0) AS median_speed_lane1_clamped,
        GREATEST(LEAST(t.p20_speed_lane_1,   300), 0) AS p20_speed_lane1_clamped,
        GREATEST(LEAST(t.p85_speed_lane_1,   300), 0) AS p85_speed_lane1_clamped
    FROM {{ ref('traffic_hourly') }} AS t
)


SELECT
    ------------------------------
    -- Perusavain + aikafeaturet
    ------------------------------
    c.tms_number,
    c.ts_hour,
    -- w.day_of_week, -- Day of week kommentoitu pois. Sin cos-malli korvaa tämän. Voi ottaa käyttöön jos tarvitsee johonkin malliin. 
    -- w.hour_of_day, -- Hour of day kommentoitu pois. Sin cos-malli korvaa tämän. Voi ottaa käyttöön jos tarvitsee johonkin malliin. 

    ---------------------------------------------------------------------
    -- SYKLISET AIKA-FEATURET
    -- 
    -- Muodostetaan vuorokauden tunti, viikonpäivä ja kuukausi jatkuvana
    -- syklinä (sin/cos). Tämä auttaa ML-mallia ymmärtämään toistuvaa
    -- rytmiä: esim. klo 23 ja klo 0 ovat lähellä toisiaan.
    ---------------------------------------------------------------------
    -- Tunti (0–23)
    sin(2 * pi() * EXTRACT(HOUR FROM c.ts_hour) / 24.0)      AS hour_sin,
    cos(2 * pi() * EXTRACT(HOUR FROM c.ts_hour) / 24.0)      AS hour_cos,

    -- Viikonpäivä (0–6, DuckDB DOW) koodattuna syklisesti
    sin(2 * pi() * EXTRACT(DOW FROM c.ts_hour) / 7.0)        AS weekday_sin,
    cos(2 * pi() * EXTRACT(DOW FROM c.ts_hour) / 7.0)        AS weekday_cos,

    -- Kuukausi (1–12)
    sin(2 * pi() * EXTRACT(MONTH FROM c.ts_hour) / 12.0)     AS month_sin,
    cos(2 * pi() * EXTRACT(MONTH FROM c.ts_hour) / 12.0)     AS month_cos,

    ---------------------------------------------------------------------
    -- LIIKENNEFEATURET (VALITTU KAISTA)
    --
    -- Käytetään 0-300km/h välille rajattuja arvoja. 
    -- Nopeus- ja määräfeaturet valitulta kaistalta (lane 1).
    -- Näitä käytetään pääkohteena ML-mallin opetuksessa ja arvioinnissa.
    ---------------------------------------------------------------------
    c.vehicle_count,
    c.avg_speed_lane1_clamped    AS avg_speed_lane_1,
    c.median_speed_lane1_clamped AS median_speed_lane_1,
    c.p20_speed_lane1_clamped    AS p20_speed_lane_1,
    c.p85_speed_lane1_clamped    AS p85_speed_lane_1,

    ---------------------------------------------------------------------
    -- LAG-FEATURET VALITULLE KAISTALLE (1h, 2h, 3h)
    --
    -- Rajattuna välille 0–300 outlierien poistamiseksi
    -- Viivelagit antavat mallille tietoa siitä, miten nopeus on kehittynyt
    -- edellisinä tunteina samalla asemalla. Tämä parantaa aikasarjan
    -- dynamiikan oppimista (trendit, hidas reagointi, piikit).
    ---------------------------------------------------------------------
    LAG(c.avg_speed_lane1_clamped, 1) OVER (
        PARTITION BY c.tms_number
        ORDER BY c.ts_hour
    ) AS lag_1h_avg_speed_lane1,

    LAG(c.avg_speed_lane1_clamped, 2) OVER (
        PARTITION BY c.tms_number
        ORDER BY c.ts_hour
    ) AS lag_2h_avg_speed_lane1,

    LAG(c.avg_speed_lane1_clamped, 3) OVER (
        PARTITION BY c.tms_number
        ORDER BY c.ts_hour
    ) AS lag_3h_avg_speed_lane1,

    ---------------------------------------------------------------------
    -- JUHLAPÄIVÄFEATURET
    --
    -- is_holiday:
    --   1, jos kyseinen päivä on pyhäpäivä (löytyy holidays_raw-taulusta),
    --   0 muutoin.
    --
    -- days_to_holiday:
    --   Päivien määrä seuraavaan pyhäpäivään nykyhetkestä lukien.
    --
    -- days_from_holiday:
    --   Päivien määrä edellisestä pyhäpäivästä nykyhetkeen.
    --
    -- Näiden avulla mallille välitetään tietoa poikkeusjaksoista, jolloin
    -- liikenne käyttäytyy eri tavalla kuin tavallisina arkipäivinä.
    ---------------------------------------------------------------------
    CASE WHEN h.holiday_date IS NOT NULL THEN 1 ELSE 0 END AS is_holiday,

    (
        SELECT MIN(date_diff('day', DATE(c.ts_hour), h2.holiday_date))
        FROM {{ ref('holidays_raw') }} AS h2
        WHERE h2.holiday_date >= DATE(c.ts_hour)
    ) AS days_to_holiday,

    (
        SELECT MIN(date_diff('day', h3.holiday_date, DATE(c.ts_hour)))
        FROM {{ ref('holidays_raw') }} AS h3
        WHERE h3.holiday_date <= DATE(c.ts_hour)
    ) AS days_from_holiday,

    ---------------------------------------------------------------------
    -- SÄÄFEATURET
    --
    -- Liitetään säätiedot samaan tuntiin ja asemaan. Lämpötila rajataan
    -- välille [-30, 30] ääriarvojen ja mahdollisten virhehavaintojen
    -- vaikutuksen rajoittamiseksi. Mukaan otetaan numeeriset ja binääriset
    -- säämuuttujat (sade, lumi, pilvisyys, tuuli jne.), mutta
    -- kategorinen wind_category jätetään pois, koska havaittiin ettei se vaikuta juurikaan.
    ---------------------------------------------------------------------
    GREATEST(LEAST(w.temperature_2m, 30), -30) AS temperature,

    w.dewpoint_2m,
    w.apparent_temperature,
    w.relative_humidity_2m,
    w.heat_index,
    w.precipitation,
    w.rain,
    w.snowfall,
    w.snow_depth,
    w.is_precipitating,
    w.has_snow,
    w.is_raining,
    w.surface_pressure,
    w.cloud_cover,
    w.cloud_cover_low,
    w.cloud_cover_mid,
    w.cloud_cover_high,
    w.shortwave_radiation,
    w.direct_radiation,
    w.diffuse_radiation,
    w.is_daylight,
    w.wind_speed_10m,
    w.wind_direction_10m,
    w.wind_gusts_10m,
    w.open_meteo_latitude,
    w.open_meteo_longitude,
    w.elevation,
    w.timezone

FROM traffic_clean c


LEFT JOIN {{ ref('weather_hourly') }} AS w -- Liitetään säätiedot samaan asemaan ja tuntiin
  ON c.tms_number = w.tms_number
 AND c.ts_hour    = w.ts_hour


LEFT JOIN {{ ref('holidays_raw') }} AS h -- Liitetään juhlapyhät pelkän päivämäärän perusteella
  ON DATE(c.ts_hour) = h.holiday_date

ORDER BY c.tms_number, c.ts_hour
