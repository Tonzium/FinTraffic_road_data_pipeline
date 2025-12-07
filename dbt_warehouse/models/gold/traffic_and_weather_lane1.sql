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
--   - Nopeudet suodatettu välille 14–142 km/h (0.1-99.9 percentile) silver-tasolla outlierien poistamiseksi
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

WITH with_features AS (
SELECT
    ------------------------------
    -- Perusavain + aikafeaturet
    ------------------------------
    t.tms_number,
    t.ts_hour,
    -- w.day_of_week, -- Day of week kommentoitu pois. Sin cos-malli korvaa tämän. Voi ottaa käyttöön jos tarvitsee johonkin malliin. 
    -- w.hour_of_day, -- Hour of day kommentoitu pois. Sin cos-malli korvaa tämän. Voi ottaa käyttöön jos tarvitsee johonkin malliin. 

    -- -------------------------------------------------------------------
    -- SYKLISET AIKA-FEATURET
    -- 
    -- Muodostetaan vuorokauden tunti, viikonpäivä ja kuukausi jatkuvana
    -- syklinä (sin/cos). Tämä auttaa ML-mallia ymmärtämään toistuvaa
    -- rytmiä: esim. klo 23 ja klo 0 ovat lähellä toisiaan.
    -- -------------------------------------------------------------------
    -- Tunti (0–23)
    sin(2 * pi() * EXTRACT(HOUR FROM t.ts_hour) / 24.0)      AS hour_sin,
    cos(2 * pi() * EXTRACT(HOUR FROM t.ts_hour) / 24.0)      AS hour_cos,

    -- Viikonpäivä (0–6, DuckDB DOW) koodattuna syklisesti
    sin(2 * pi() * EXTRACT(DOW FROM t.ts_hour) / 7.0)        AS weekday_sin,
    cos(2 * pi() * EXTRACT(DOW FROM t.ts_hour) / 7.0)        AS weekday_cos,

    -- Kuukausi (1–12)
    sin(2 * pi() * EXTRACT(MONTH FROM t.ts_hour) / 12.0)     AS month_sin,
    cos(2 * pi() * EXTRACT(MONTH FROM t.ts_hour) / 12.0)     AS month_cos,

    -- -------------------------------------------------------------------
    -- RUUHKA-AIKA
    --
    -- is_rush_hour:
    --   1, jos arkipäivä (ma–pe, DOW 1–5) ja tunti kuuluu ruuhka-aikaan
    --      (7–9 tai 15–17), muuten 0.
    -- -------------------------------------------------------------------
    CASE
        WHEN EXTRACT(DOW FROM t.ts_hour) BETWEEN 1 AND 5
         AND EXTRACT(HOUR FROM t.ts_hour) IN (7, 8, 9, 15, 16, 17)
        THEN 1
        ELSE 0
    END AS is_rush_hour,

    -- -------------------------------------------------------------------
    -- VIIKONLOPPU
    --
    -- is_weekend:
    --   1, jos viikonpäivä on lauantai (DOW = 6) tai sunnuntai (DOW = 0),
    --      muuten 0.

    -- -------------------------------------------------------------------
    CASE
        WHEN EXTRACT(DOW FROM t.ts_hour) IN (0, 6)
        THEN 1
        ELSE 0
    END AS is_weekend,


    -- -------------------------------------------------------------------
    -- LIIKENNEFEATURET (VALITTU KAISTA)
    --
    -- Nopeus- ja määräfeaturet valitulta kaistalta (lane 1).
    -- Outlierit suodatettu silver-tasolla (14-142 km/h = 0.1-99.9 percentile).
    -- Näitä käytetään pääkohteena ML-mallin opetuksessa ja arvioinnissa.
    ---------------------------------------------------------------------
    t.vehicle_count,
    t.avg_speed_lane_1,
    t.median_speed_lane_1,
    t.p20_speed_lane_1,
    t.p85_speed_lane_1,

    -- -------------------------------------------------------------------
    -- LAG-FEATURET VALITULLE KAISTALLE (1h, 2h, 3h)
    --
    -- Viivelagit antavat mallille tietoa siitä, miten nopeus on kehittynyt
    -- edellisinä tunteina samalla asemalla. Tämä parantaa aikasarjan
    -- dynamiikan oppimista (trendit, hidas reagointi, piikit).
    -- -------------------------------------------------------------------
    LAG(t.avg_speed_lane_1, 1) OVER (
        PARTITION BY t.tms_number
        ORDER BY t.ts_hour
    ) AS lag_1h_avg_speed_lane1,

    LAG(t.avg_speed_lane_1, 2) OVER (
        PARTITION BY t.tms_number
        ORDER BY t.ts_hour
    ) AS lag_2h_avg_speed_lane1,

    LAG(t.avg_speed_lane_1, 3) OVER (
        PARTITION BY t.tms_number
        ORDER BY t.ts_hour
    ) AS lag_3h_avg_speed_lane1,

    -- -------------------------------------------------------------------
    -- LIUKUVAT KESKIARVOT (1h, 3h, 5h, 10h)
    --
    -- Liukuvat keskiarvot eri aikaikkunoille. Tasoittavat lyhytaikaista
    -- vaihtelua ja auttavat havaitsemaan trendejä.
    --
    -- ROWS BETWEEN N PRECEDING AND CURRENT ROW tarkoittaa N+1 havaintoa
    -- (esim. 2 PRECEDING = 3 tuntia: t-2, t-1, t)
    -- -------------------------------------------------------------------

    -- 1-hour MA (vain nykyhetki, sama kuin alkuperäinen arvo)
    AVG(t.avg_speed_lane_1) OVER (
        PARTITION BY t.tms_number
        ORDER BY t.ts_hour
        ROWS BETWEEN 0 PRECEDING AND CURRENT ROW
    ) AS ma_1h_avg_speed_lane1,

    AVG(t.vehicle_count) OVER (
        PARTITION BY t.tms_number
        ORDER BY t.ts_hour
        ROWS BETWEEN 0 PRECEDING AND CURRENT ROW
    ) AS ma_1h_vehicle_count,

    -- 3-hour MA
    AVG(t.avg_speed_lane_1) OVER (
        PARTITION BY t.tms_number
        ORDER BY t.ts_hour
        ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
    ) AS ma_3h_avg_speed_lane1,

    AVG(t.vehicle_count) OVER (
        PARTITION BY t.tms_number
        ORDER BY t.ts_hour
        ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
    ) AS ma_3h_vehicle_count,

    -- 5-hour MA
    AVG(t.avg_speed_lane_1) OVER (
        PARTITION BY t.tms_number
        ORDER BY t.ts_hour
        ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
    ) AS ma_5h_avg_speed_lane1,

    AVG(t.vehicle_count) OVER (
        PARTITION BY t.tms_number
        ORDER BY t.ts_hour
        ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
    ) AS ma_5h_vehicle_count,

    -- 10-hour MA
    AVG(t.avg_speed_lane_1) OVER (
        PARTITION BY t.tms_number
        ORDER BY t.ts_hour
        ROWS BETWEEN 9 PRECEDING AND CURRENT ROW
    ) AS ma_10h_avg_speed_lane1,

    AVG(t.vehicle_count) OVER (
        PARTITION BY t.tms_number
        ORDER BY t.ts_hour
        ROWS BETWEEN 9 PRECEDING AND CURRENT ROW
    ) AS ma_10h_vehicle_count,

    -- -------------------------------------------------------------------
    -- LIUKUVAT KESKIHAJONNAT (3h, 5h, 10h)
    --
    -- Mittaa vaihtelua liukuvissa ikkunoissa. Korkea keskihajonta
    -- kertoo epävakaasta liikenteestä (esim. ruuhkat, vaihteleva nopeus).
    -- HUOM: 1h std poistettu, koska yhdellä havainnolla ei voi laskea keskihajontaa
    -- -------------------------------------------------------------------

    -- 3-hour rolling std
    STDDEV(t.avg_speed_lane_1) OVER (
        PARTITION BY t.tms_number
        ORDER BY t.ts_hour
        ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
    ) AS rolling_std_3h_avg_speed_lane1,

    STDDEV(t.vehicle_count) OVER (
        PARTITION BY t.tms_number
        ORDER BY t.ts_hour
        ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
    ) AS rolling_std_3h_vehicle_count,

    -- 5-hour rolling std
    STDDEV(t.avg_speed_lane_1) OVER (
        PARTITION BY t.tms_number
        ORDER BY t.ts_hour
        ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
    ) AS rolling_std_5h_avg_speed_lane1,

    STDDEV(t.vehicle_count) OVER (
        PARTITION BY t.tms_number
        ORDER BY t.ts_hour
        ROWS BETWEEN 4 PRECEDING AND CURRENT ROW
    ) AS rolling_std_5h_vehicle_count,

    -- 10-hour rolling std
    STDDEV(t.avg_speed_lane_1) OVER (
        PARTITION BY t.tms_number
        ORDER BY t.ts_hour
        ROWS BETWEEN 9 PRECEDING AND CURRENT ROW
    ) AS rolling_std_10h_avg_speed_lane1,

    STDDEV(t.vehicle_count) OVER (
        PARTITION BY t.tms_number
        ORDER BY t.ts_hour
        ROWS BETWEEN 9 PRECEDING AND CURRENT ROW
    ) AS rolling_std_10h_vehicle_count,

    -- -------------------------------------------------------------------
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
    -- -------------------------------------------------------------------
    CASE WHEN h.holiday_date IS NOT NULL THEN 1 ELSE 0 END AS is_holiday,

    (
        SELECT MIN(date_diff('day', DATE(t.ts_hour), h2.holiday_date))
        FROM {{ ref('holidays_raw') }} AS h2
        WHERE h2.holiday_date >= DATE(t.ts_hour)
    ) AS days_to_holiday,

    (
        SELECT MIN(date_diff('day', h3.holiday_date, DATE(t.ts_hour)))
        FROM {{ ref('holidays_raw') }} AS h3
        WHERE h3.holiday_date <= DATE(t.ts_hour)
    ) AS days_from_holiday,

    -- -------------------------------------------------------------------
    -- SÄÄFEATURET
    --
    -- Liitetään säätiedot samaan tuntiin ja asemaan. Lämpötila rajataan
    -- välille [-30, 30] ääriarvojen ja mahdollisten virhehavaintojen
    -- vaikutuksen rajoittamiseksi. Mukaan otetaan numeeriset ja binääriset
    -- säämuuttujat (sade, lumi, pilvisyys, tuuli jne.), mutta
    -- kategorinen wind_category jätetään pois, koska havaittiin ettei se vaikuta juurikaan.
    -- -------------------------------------------------------------------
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
    --w.open_meteo_latitude,         -- kommentoitu pois
    --w.open_meteo_longitude,        -- kommentoitu pois
    -- w.elevation,                  -- kommentoitu pois
    -- w.timezone,                   -- kommentoitu pois

    -- -------------------------------------------------------------------
    -- JOHDETUT SÄÄFLAGIT
    --
    -- has_precipitation:
    --   1, jos sataa vettä TAI lunta (perustuu numeerisiin muuttujin
    --   precipitation ja snowfall), muuten 0.
    --
    -- is_freezing:
    --   1, jos lämpötila on ≤ 0 °C (pakkasraja), muuten 0.
    --
    -- slippery_conditions:
    --   1, jos lämpötila on nollakelialueella (-5 ... +2 °C) JA samaan
    --      aikaan sataa vettä TAI lunta → tyypillinen liukkausriski
    --      tieolosuhteissa, muuten 0.
    --
    -- Näillä tiivistetään useita säämuuttujia domain-logiikan mukaisiksi
    -- binäärisignaaleiksi, joita ML-mallin on helppo hyödyntää.
    -- -------------------------------------------------------------------
    CASE
        WHEN (w.precipitation > 0 OR w.snowfall > 0)
        THEN 1
        ELSE 0
    END AS has_precipitation,

    CASE
        WHEN w.temperature_2m <= 0
        THEN 1
        ELSE 0
    END AS is_freezing,

    CASE
        WHEN w.temperature_2m BETWEEN -5 AND 2
         AND (w.precipitation > 0 OR w.snowfall > 0)
        THEN 1
        ELSE 0
    END AS slippery_conditions,
    

    -- -------------------------------------------------------------------
    -- RISTIKKÄINEN MERKITYS
    --
    -- Yhdistetään useita muuttujia luomaan merkityksellisiä
    -- vuorovaikutusfeatureja, jotka kuvaavat haastavia ajo-olosuhteita
    -- -------------------------------------------------------------------

    -- Haastavat ajo-olosuhteet: pimeä JA (sateinen TAI luminen)
    CASE
        WHEN w.is_daylight = false
         AND (w.is_raining = true OR w.snowfall > 0)
        THEN 1
        ELSE 0
    END AS challenging_conditions,

    -- -------------------------------------------------------------------
    -- RIVINUMEROSUODATIN
    -- Käytetään suodattamaan pois ensimmäiset 10 havaintoa per asema,
    -- joissa liukuvat keskiarvot sisältävät NULL-arvoja
    -- -------------------------------------------------------------------
    ROW_NUMBER() OVER (PARTITION BY t.tms_number ORDER BY t.ts_hour) AS rn

FROM {{ ref('traffic_hourly') }} AS t

-- Liitetään säätiedot samaan asemaan ja tuntiin
LEFT JOIN {{ ref('weather_hourly') }} AS w
  ON t.tms_number = w.tms_number
 AND t.ts_hour    = w.ts_hour

-- Liitetään juhlapyhät pelkän päivämäärän perusteella
LEFT JOIN {{ ref('holidays_raw') }} AS h
  ON DATE(t.ts_hour) = h.holiday_date
)

-- -------------------------------------------------------------------
-- Lopuksi poistetaan ensimmäiset 10 havaintoa per asema
-- Tämä varmistaa, että 10-tunnin liukuva keskiarvo on täysi kaikilla riveillä
-- -------------------------------------------------------------------
SELECT * EXCLUDE (rn)
FROM with_features
WHERE rn > 10
    AND avg_speed_lane_1 IS NOT NULL
ORDER BY tms_number, ts_hour
