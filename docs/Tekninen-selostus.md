# Projekti selostus

Lähdettiin toteuttamaan projektisuunnitelmaa, joka oli siis liikenteen määrän ja nopeuden ennustaminen. Meillä oli siis käytössä fintrafficin liikennemäärät, nopeudet ja suunnat tietyistä mittauspisteistä. Valitettavasti fintraffic:lta saatiin vain vuorokauden tiesäädata. Joten jouduttiin kaivamaan säädata open meteon kautta.

## 1. GitLab-projektin alustus

- Perustimme projektin GitLabiin ja loimme selkeän issue-rakenteen.
- Jaoimme tehtävät tiimin jäsenten kesken.
- Sovittiin backlog-käytännöt ja sprinttikohtainen tehtäväseuranta.
- Dokumentaatio ja deploy tehtiin GitLab Pages -palveluun.

## 2. Kehitysympäristön pystytys (Docker + JupyterLab)

- Loimme JupyterLab-ympäristön Dockerin sisälle, jotta kaikki tiimin jäsenet pystyivät kehittämään identtisessä ympäristössä.
- Ympäristö sisälsi tarvittavat kirjastot EDAa, mallinnusta ja API-kyselyitä varten.

## 3. Datan louhinta

Projektissa päätettiin, että keskitytään valtatie 4 tutkimukseen. Koodit ovat kuitenkin skaalautuvia, joten hakuja voi laajentaa halutessaan.

Datan louhinta sivustot:  
https://tie.digitraffic.fi/swagger/  
https://open-meteo.com/  
https://date.nager.at/

### 3.1. Ingestor-työkalun kehitys

Ingestor työkalu tallentaa datan automaattisesti **JSON- ja CSV-muotoihin** jatkokäyttöä varten.
Työkalu hakee dataa seuraavista paikoista:
- Fintrafficin rajapinnoista  
- Open-Meteon API:sta  
- Pyhäpäivät nager.date API:sta


#### 1) Fintrafficin data

Haimme valtatie 4 varrella olevat mittausasemat:  
- koordinaatit  
- nimet  

Lisäksi haimme mittausasemilta seuraavat tiedot:  
```bash
   1.  tms point id
   2.  year (last 2 digits)
   3.  ordinal date (1–366)
   4.  hour
   5.  minute
   6.  second
   7.  1/100 second
   8.  length (m)
   9.  lane
   10. direction
   11. vehicle class
   12. speed (km/h)
   13. faulty (0 = valid, 1 = faulty)
   14. total time (technical)
   15. time interval (technical)
   16. queue start (technical)
```

Huomasimme, että tiesään historiadataa ei saanut kuin yhden vuorokauden ajalta -> jouduttiin muuttamaan arkkitehtuuria ja datalähteitä uudelleen.

#### 2) Säädata Open-Meteosta

Käytimme Open-Meteo API:a keräämään seuraavat datapisteet:  
```bash
1. temperature_2m  
Ilman lämpötila 2 m korkeudella (°C)
2. relative_humidity_2m  
Suhteellinen kosteus 2 m korkeudella (%)
3. dewpoint_2m  
Kastepistelämpötila 2 m korkeudella (°C)
4. apparent_temperature  
Koettu lämpötila (°C), huomioi tuulen ja ilman kosteuden
5. precipitation  
Kokonaissadanta (mm), sisältää veden + lumen
6. rain  
Vesisadannan määrä (mm)
7. snowfall  
Lumisadannan määrä (cm tai mm, riippuu asetuksista)
8. snow_depth  
Lumensyvyys maassa (cm)
9. surface_pressure  
Pinnan ilmanpaine (hPa)
10. cloud_cover  
Pilvisyys kokonaisuudessaan (%)
11. cloud_cover_low  
Alapilvien määrä (%)
12. cloud_cover_mid  
Keskipilvien määrä (%)
13. cloud_cover_high  
Yläpilmien määrä (%)
14. shortwave_radiation  
Lyhytaaltoinen säteily maan pinnalla (W/m²)
15. direct_radiation  
Suora auringonsäteily (W/m²)
16. diffuse_radiation  
Hajasäteily (W/m²)
17. wind_speed_10m  
Tuulen nopeus 10 m korkeudelta (m/s)
18. wind_direction_10m  
Tuulen suunta (astetta, 0–360°)
19. wind_gusts_10m  
Puuskatuulen maksimiarvo 10 m korkeudelta (m/s) 
```
Data yhdistettiin liikennemittausdatan kanssa.  
Yhdistelyssä hyödynnettiin koordinaatteja.  

#### 3) Pyhäpäivät Nager-date:sta

Seuraava json kuvastaa yhtä pyhäpäivää vuodessa.

```json
{
"date": "2024-01-01",
"localName": "Uudenvuodenpäivä",
"name": "New Year's Day",
"countryCode": "FI",
"fixed": false,
"global": true,
"counties": null,
"launchYear": null,
"types": [
"Public"
}
```

---

## 4. EDA (Exploratory Data Analysis)

Tutkimme datan rakennetta, laatua ja jakaumia JupyterLabissa.  
Tässä kohtaa käytimme visualisointeja: ajoneuvovirtoja, nopeusjakaumia, tuntikohtaisia trendejä ja sääriippuvuuksia.  

**Lisättävät kuvat (vaihda omiin tiedostoihisi myöhemmin):**

Nopeusjakauma
![Nopeusjakauma](images/Nopeusjakauma.png)

Aseman keskinopeus
![Aseman-keskinopeus](images/Aseman-keskinopeus.png)

Ajomäärät päivinä
![Ajomäärät-päivinä](images/Ajomäärät-päivinä.png)

Ajomäärät tunteina
![Ajomäärät-tunteina](images/Ajomäärät-tunteina.png)

Ajonopeus sää
![Ajonopeus-sää](images/Ajonopeus-sää.png)

Asemien liikennemäärä ja keskinopeus korrelaatio heatmap
![Aseman-keskinopeus](images/Asemien-liikennemäärä-ja-keskinopeus-heatmap.png)

---

## 5. Arkkitehtuuri

Projektiarkkitehtuurin luonnos:
![Arkkitehtuuri](images/versio3.png)

Projekti käyttää **medallion-arkkitehtuuria** (Pronssi → Hopea → Kulta), joka on yleinen tietovarastoarkkitehtuuri datan käsittelyyn ja koneoppimiseen. Tietokantana käytetään **DuckDB:tä** ja tietovaraston hallintaan **dbt (data build tool)** -työkalua.

### 5.1 Alustus

**Teknologiat:**
- **DuckDB**: Kevyt, nopea SQL-tietokanta (~4 GB warehouse.duckdb-tiedosto)
- **dbt-duckdb**: Data transformation -työkalu, joka luo ja hallinnoi tietovaraston malleja
- **uv**: Python-paketinhallinta (korvaa pip/poetry)
- **Docker**: Kehitysympäristön yhtenäisyys eri käyttöjärjestelmissä

**Tietovaraston rakenne:**
```
data/warehouse/warehouse.duckdb
├── staging (näkymät CSV/JSON-tiedostoihin)
├── bronze (raakadata)
├── silver (puhdistettu data)
└── gold (ML-valmiit featuret)
```

**Aikavyöhykkeen käsittely:**
- Kaikki data tallennetaan UTC-ajassa
- DuckDB muuntaa aikaleimoja automaattisesti: `UTC → Europe/Helsinki`
- Kesäajan siirtymät (DST) käsitellään automaattisesti
- Molemmat datalähteet (liikenne ja sää) käyttävät samaa aikavyöhykemuunnosta välttäen NULL-arvoja kesäajan siirtymissä

### 5.2 Pronssi (Bronze Layer)

**Tarkoitus:** Raakadatan lataus JSON/CSV-tiedostoista tietokantaan ilman muunnoksia.

**Mallit:**

**1. bronze.lam_raw** (~385M riviä)
- Liikennemittausdata LAM-asemilta
- Lähde: CSV-tiedostot (`data/staging/lam_history/**/*.csv`)
- Sisältö: Ajoneuvon nopeus, suunta, kaista, ajoneuvotyyppi, vikatiedot
- Aikajakso: Marraskuu 2024 – Elokuu 2025 (282 päivää)

**2. bronze.weather_raw** (~623K riviä)
- Säähistoriadata Open-Meteo API:sta
- Lähde: JSON-tiedostot (`data/lake/staging/open_meteo/**/*.json`)
- Sisältö: 19 sääparametria (lämpötila, kosteus, sadanta, tuuli, säteily, pilvisyys)
- Aikajakso: Marraskuu 2024 – Marraskuu 2025 (366 päivää)

**3. bronze.stations_raw** (521 riviä)
- TMS-mittausasemien metatiedot
- Lähde: GeoJSON-tiedosto Fintraffic API:sta
- Sisältö: Aseman nimi, koordinaatit, tien numero, keräystila

**4. bronze.holidays_raw** (~20 riviä/vuosi)
- Suomen juhlapyhät (2024–2025)
- Lähde: Nager.Date API
- Sisältö: Pyhäpäivän päivämäärä, nimi (suomi/englanti), tyyppi

**Datavirta:**
```
Ingestor-skriptit → JSON/CSV-tiedostot → DuckDB-näkymät (staging) → Bronze-taulut
```

### 5.3 Hopea (Silver Layer)

**Tarkoitus:** Puhdistettu, normalisoitu data analytiikkaa ja koneoppimista varten. Virheelliset arvot poistettu, featureja johdettu.

**Mallit:**

**1. silver.dim_station** (505 aktiivista asemaa, 70 valtatie 4:llä)
- **Dimensiotaulu** mittausasemille
- Suodatus: Vain aktiiviset asemat (`collection_status = 'GATHERING'`)
- Johdetut kentät:
  - `is_highway_4`: Onko asema valtatie 4:llä
  - `road_category`: Pääväylä/Alue/Paikallinen
  - Tien numero parsittu aseman nimestä
- Käyttö: Liitetään liikenne- ja säädataan spatiaalista analyysiä varten

**2. silver.traffic_hourly** (~7.6M riviä)
- **Tuntikohtaiset liikenneaggregaatit**
- Ryhmittely: `tms_number`, `ts_hour` (tunti)
- Metrikat per kaista/suunta:
  - Ajoneuvomäärät (`vehicle_count_lane_1/2`)
  - Keskinopeudet (`avg_speed_lane_1/2`)
  - Mediaani- ja persentiilinopeudet (p20, p50, p85)
  - Virhemittausten osuus
- **Aikavyöhyke:** UTC → Europe/Helsinki (DuckDB-muunnos)
- Käyttö: Liikennemäärien ja nopeuden ennustaminen

**3. silver.weather_hourly** (~623K riviä)
- **Tuntikohtainen säädata** johdetuilla featureilla
- Perusparametrit: Lämpötila, kosteus, sadanta, tuuli, säteily
- **Johdetut featuret:**
  - `heat_index`: Lämpötila-kosteus-indeksi ("tuntuu kuin")
  - `is_precipitating`: Sataako (boolean)
  - `has_snow`: Onko lunta maassa
  - `is_raining`: Sataako vettä
  - `is_daylight`: Päivänvalo (auringonsäteilyn perusteella)
  - `wind_category`: Tuulen voimakkuusluokka (Tyyntä/Heikko/Kohtalainen/Voimakas/Myrsky)
- **Aikavyöhyke:** UTC → Europe/Helsinki (DuckDB-muunnos)
- Käyttö: Sään vaikutus liikenteeseen

**Datavirta:**
```
Bronze-taulut → Puhdistus + Aggregointi + Featurejohdanto → Silver-taulut
```

### 5.4 Kulta (Gold Layer)

**Tarkoitus:** ML-valmiit feature-taulut aikasarja-ennustuksiin. Kattava feature engineering, sää-liikenne-yhdistely, datan laadunvarmistus.

**Mallit:**

**1. gold.traffic_and_weather_lane1** (~7.6M riviä)
**2. gold.traffic_and_weather_lane2** (~7.6M riviä)

Kaistakohtaiset taulut nopeuden ja liikennemäärän ennustamiseen.

**Feature-kategoriat:**

**A) Ajalliset featuret:**
- **Sykliset enkoodaukset:** `hour_sin/cos`, `weekday_sin/cos`, `month_sin/cos`
  - Auttaa mallia ymmärtämään toistuvat rytmit (esim. klo 23 ja 00 ovat lähellä toisiaan)
- **Juhlapyhäfeaturet:**
  - `is_holiday`: Onko pyhäpäivä (0/1)
  - `days_to_holiday`: Päivää seuraavaan pyhään
  - `days_from_holiday`: Päivää edellisestä pyhästä

**B) Viive-featuret (lag features, 1h, 2h, 3h):**
- `lag_1h_avg_speed_lane1/2`: Nopeus 1h sitten
- `lag_2h_avg_speed_lane1/2`: Nopeus 2h sitten
- `lag_3h_avg_speed_lane1/2`: Nopeus 3h sitten
- **Tärkeä:** Estää data leakagen - käytetään vain menneisyydestä!

**C) Liukuvat keskiarvot (moving averages, 1h, 3h, 5h, 10h):**
- `ma_1h_avg_speed_lane1/2`: 1h liukuva keskiarvo (= nykyhetki)
- `ma_3h_avg_speed_lane1/2`: 3h liukuva keskiarvo (tasoittaa lyhytaikaista vaihtelua)
- `ma_5h_avg_speed_lane1/2`: 5h liukuva keskiarvo
- `ma_10h_avg_speed_lane1/2`: 10h liukuva keskiarvo (pitkät trendit)
- Vastaavat `vehicle_count`:lle: `ma_1h/3h/5h/10h_vehicle_count`

**D) Liukuvat keskihajonnat (rolling std, 3h, 5h, 10h):**
- `rolling_std_3h_avg_speed_lane1/2`: 3h keskihajonta (liikenteen volatiliteetti)
- `rolling_std_5h_avg_speed_lane1/2`: 5h keskihajonta
- `rolling_std_10h_avg_speed_lane1/2`: 10h keskihajonta
- Vastaavat `vehicle_count`:lle
- **Huom:** 1h std poistettu (vaatii vähintään 2 havaintoa)
- **Käyttö:** Korkea keskihajonta = ruuhkat, epävakaa liikenne

**E) Vuorovaikutusfeaturet (interaction features):**
- `challenging_conditions`: Haastava ajo-olosuhde
  - Arvo: 1 kun pimeä JA (sataa vettä TAI lunta)
  - Arvo: 0 muulloin
  - **Logiikka:** `is_daylight = false AND (is_raining = true OR snowfall > 0)`

**F) Sääfeaturet (silver.weather_hourly:sta):**
- **Lämpötila:** `temperature` (rajattu -30...+30°C), `dewpoint_2m`, `apparent_temperature`, `heat_index`
- **Kosteus:** `relative_humidity_2m`, `surface_pressure`
- **Sadanta:** `precipitation`, `rain`, `snowfall`, `snow_depth`, `is_precipitating`, `has_snow`, `is_raining`
- **Pilvisyys:** `cloud_cover`, `cloud_cover_low/mid/high`
- **Säteily:** `shortwave_radiation`, `direct_radiation`, `diffuse_radiation`, `is_daylight`
- **Tuuli:** `wind_speed_10m`, `wind_direction_10m`, `wind_gusts_10m`

**G) Liikennefeaturet (kaistakohtaiset, rajattu 0–300 km/h):**
- `avg_speed_lane_1/2`: Keskinopeus (outlierit poistettu)
- `median_speed_lane_1/2`: Mediaani nopeus
- `p20_speed_lane_1/2`: 20. persentiilinopeus
- `p85_speed_lane_1/2`: 85. persentiilinopeus
- `vehicle_count`: Ajoneuvojen määrä tunnissa

**Datan laadunvarmistus:**
- **10 ensimmäistä aikapistettä poistettu** per asema
  - Syy: 10h liukuva keskiarvo tarvitsee 10 edellistä havaintoa
  - Varmistaa, ettei NULL-arvoja featureissa
- **Nopeusrajaus:** 0–300 km/h (outlierit poistettu)
- **Lämpötilarajaus:** -30...+30°C (ääriarvojen hallinta)

**Poistetut sarakkeet:**
- `timezone`: Aina Europe/Helsinki (turha)
- `elevation`: Aseman metatietoa, vähän ennustearvoa
- `open_meteo_latitude/longitude`: Kommentoitu pois (sijainti = tms_number)

**SQL-rakenne:**
```sql
WITH traffic_clean AS (
  -- Nopeuden rajaus 0-300 km/h
  SELECT *,
    GREATEST(LEAST(avg_speed_lane_1, 300), 0) AS avg_speed_lane1_clamped
  FROM traffic_hourly
),
with_features AS (
  SELECT
    -- Kaikki featuret
    ...,
    ROW_NUMBER() OVER (PARTITION BY tms_number ORDER BY ts_hour) AS rn
  FROM traffic_clean
  LEFT JOIN weather_hourly USING (tms_number, ts_hour)
  LEFT JOIN holidays_raw ON DATE(ts_hour) = holiday_date
)
SELECT * EXCLUDE (rn)
FROM with_features
WHERE rn > 10  -- Poista 10 ensimmäistä riviä per asema
ORDER BY tms_number, ts_hour
```

**Käyttötarkoitukset:**
- Nopeuden ennustaminen (1h, 3h, 6h eteenpäin)
- Liikennemäärien ennustaminen
- Ruuhkien havaitseminen (rolling std)
- Sään vaikutus liikenteeseen
- Ruuhka-ajan vs. hiljaisen ajan mallinnus
- Pyhäpäivien/viikonloppujen käyttäytyminen



## 6. Koneoppiminen

Ennen aikasarja-mallin treenaamista on otettava huomioon monia asioita. Ensinnäkin aikajärjestyksen on oltava oikea. Tässä on hyvä huomioida, että tulevaisuudesta ei voida vuotaa dataa menneisyyteen tai nykyhetkeen. Dataa ei voida siis sekoittaa mitenkään. Aikasarjoille on omat menetelmät opetusvaihee jakamiseen. Lyhyesti voidaan sanoa, että jokainen nykyhetken havainto voi riippua vain menneestä.

Datassa olisi hyvä olla toistuvia tapahtumia, jotka helpottavat konetta oppimaan. Esimerkiksi meidän datassa on päivä-, viikko-, kausi- ja juhlasyklejä. Todellisuudessa on myös erikoistapauksia, joita on vaikea ennustaa, kuten onnettomuuksia tai äkillisiä tietöitä.

Datassa olisi hyvä olla datapisteitä, jotka antavat jotakin kontekstia maailmasta, kuten onko viikonloppu kun ihmiset liikkuvat eri tavalla eri syistä vai onko arkipäivä kun kaikilla on kiire töihin. Toisaalta on merkitsevää onko talvi vai kesä, pimeä vai valoisaa.

Muutamia pointteja, joita on hyvä ottaa huomioon aikasarja datan käsittelyssä. On hyvä valita tarkasteltava aikajakso. Mikäli miltä tahansa aikajaksolta puuttuu data, pitäisi se datapiste tallentaa. Datan täydentämiseen pitää valita tilanteeseen sopiva menetelmä. Aikaleimoissa ei sallita duplikaatteja.

#### 6.1 Neuroverkot

Liikenne-ennustusjärjestelmämme hyödyntää kahta toisiinsa kytkettyä neuroverkkomallia: LSTM-mallia liikennemäärän (volyymin) ennustamiseen ja Transformer-mallia keskinopeuden ennustamiseen. Tämä "ketjutettu ennustusmalli" kuvastaa todellisen maailman riippuvuuksia, joissa ajonopeus riippuu merkittävästi ajoneuvojen määrästä tiellä.

Järjestelmä toimii seuraavasti:
1.  LSTM-malli ennustaa ensin tulevan tunnin liikennemäärän perustuen menneeseen dataan ja sääennusteeseen.
2.  Tämä ennustettu liikennemäärä syötetään sitten Transformer-malliin yhdessä muiden syötteiden kanssa.
3.  Transformer-malli ennustaa seuraavan tunnin keskinopeuden, ottaen huomioon juuri ennustetun liikennemäärän.
4.  Tämä sykli toistetaan tunnilta toiselle, rakentaen näin ennusteen koko ennustushorisontille (esim. 16 päivää).

![Neural_solution_system](images/neural_solution_system.png)

---

## 7. Dokumentaatio ja sivuston julkaisu

- Kirjoitimme raportit, sprinttien muistiot ja projektin arkkitehtuurikaaviot.  
- Dokumentaatio julkaistiin automaattisesti **GitLab Pagesiin** CI/CD-putken avulla.

---