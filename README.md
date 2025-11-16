# Projektiopinnot 2 - Nilviäiset

[Projektisuunnitelma](https://gitlab.dclabra.fi/wiki/N5ZYwOzaTMeDH_WedGqchw?view)

Tämän projektin tavoitteena on hyödyntää Fintrafficin avoimia rajapintoja liikenne- ja tiesäädatan analysointiin ja ennustamiseen. Projektin tarkoituksena on rakentaa koneoppimismalleja, jotka ennustavat liikennemääriä, ajonopeuksien laskua sekä tiepinnan liukkautta eri sääolosuhteiden vallitessa. Lisäksi tulokset esitetään interaktiivisesti Streamlit-käyttöliittymässä.

Projektin data-alustaratkaisu toteutetaan DuckDB:tä ja dbt:tä hyödyntäen medaljonkiarkkitehtuurin (Bronze → Silver → Gold) periaatteiden mukaisesti. Data haetaan Fintrafficin REST-rajapinnoista erillisellä ingestion-skriptillä, ja tietovarasto ylläpidetään uv-työkalun hallinnoimassa Python-projektissa.

Projekti toteutetaan ketterästi Scrum-mallin mukaisesti.

| Nimi             | Rooli           | Kommentit                                                                     |
|------------------|-----------------|--------------------------------------------------------------------------------|
| Christer Berg   | Product Owner   | Vastaa loppuraportista, hyväksyntäkriteereistä ja priorisoinnista             |
| Toni Kiuru  | Scrum Master    | Vastaa projektinhallinnasta ja sprinttisuunnittelusta                         |
| Heikki Untinen     | Developer       | ML-mallit, feature engineering, liikennemäärän ja liukkauden ennustaminen     |
| Jaakko Kärsämä   | Developer       | Data pipeline (ingestion), dbt + DuckDB -mallinnus, Streamlit-käyttöliittymä  |


Projektin katsotaan onnistuneen, kun seuraavat kriteerit täyttyvät:

1. **Tekniset kriteerit**
   - Data on onnistuneesti yhdistetty (LAM + tiesää).
   - DuckDB/dbt-tietomalli toimii ja on dokumentoitu.
   - Bronze, Silver ja Gold -kerrokset ovat valmiit ja dbt test -komennon testit läpäisevät.
   - dbt docs -dokumentaatio ja lineage voidaan generoida.
   - Vähintään yksi ennustemalli toimii (baseline).
   - Ennustemallien tulokset visualisoidaan Streamlitissä.

2. **Toiminnalliset kriteerit**
   - Streamlit-sovellus tarjoaa:
     - aseman/tieosuuden valinnan
     - ennusteen seuraavalle 60 minuutille

3. **Raportointikriteerit**
   - Kirjallinen loppuraportti toimitettu.
   - Projektisuunnitelma ja sprinttidokumentaatio ovat valmiit.

4. **Esityskriteerit**
   - Tiimi pystyy esittämään projektin toimivuuden ja demoamaan UI:n.


   # Käyttöohjeet:
   
   Ingestiontools
   
   'fintraffic.py': 
   ´´´
   - Aja ingestion:

    ´uv run src/ingestor/fintraffic.py´

   - Valmiin datan pitäisi näkyä:

    ´data/bronze/lam/2025-11-16/lam_raw.json´
    ´data/bronze/roadweather/2025-11-16/roadweather_raw.json´
    'data/bronze/stations/2025-11-16/stations_raw.json'
    ´´´

    'open_meteo.py':
    ''' 
    - Aja ingestion:

    'uv run src/ingestor/open_meteo.py --start 2024-01-01 --end 2024-01-07'

    - Valmiin datan pitäisi näkyä:

      'data/lake/staging/open_meteo/ingestion_dt=2025-11-16/open_meteo_raw_2024-01-01_2024-01-07.json'

   # Projektin kansiorakenne(päivittyy, luonnos):

project-root/  
│  
├── README.md  
├── .env  
├── .gitignore  
├── pyproject.toml  
├── uv.lock  
├── Dockerfile  
├── docker-compose.yml  
│  
├── data/  
│   ├── lake/  
│   │   └── staging/            # Bronze RAW -data (Parquet)  
│   └── warehouse/  
│       └── fintraffic.duckdb   # DuckDB varasto  
│  
├── dbt/  
│   ├── dbt_project.yml  
│   ├── profiles.yml (EI gitissä!)  
│   ├── models/  
│   │   ├── bronze/  
│   │   │   ├── lam_raw.sql  
│   │   │   ├── roadweather_raw.sql  
│   │   │   └── messages_raw.sql  
│   │   ├── silver/  
│   │   │   ├── lam_observations.sql  
│   │   │   ├── road_surface.sql  
│   │   │   └── dim_station.sql  
│   │   ├── gold/  
│   │   │   ├── features_regression.sql  
│   │   │   ├── features_classification.sql  
│   │   │   ├── traffic_weather_joined.sql  
│   │   │   └── trend_aggregates.sql  
│   │   └── schema.yml          # dokumentaatio & testit  
│   │  
│   └── macros/                 # (jos tarvitset dbt-makroja)  
│  
├── src/  
│   ├── ingestor/  
│   │   ├── client.py           # API-yhteydet  
│   │   ├── fetch_lam.py        # LAM-data  
│   │   ├── fetch_weather.py    # tiesää-data  
│   │   ├── fetch_messages.py   # häiriöt  
│   │   ├── writer.py           # polars/parquet kirjoitus  
│   │   └── fintraffic.py       # CLI (Typer)  
│   │  
│   ├── etl/  
│   │   ├── update_data.sh      # dbt run/test + UI refresh  
│   │   └── clean_staging.py    # TTL-siivous  
│   │  
│   ├── ml/  
│   │   ├── baseline_regression.py  
│   │   ├── baseline_classification.py  
│   │   ├── model_utils.py      # scalerit, tokenizerit, yms.  
│   │   └── evaluate.py  
│   │  
│   └── app/  
│       ├── streamlit_app.py  
│       └── components/         # custom UI-komponentit jos tarpeen  
│  
├── notebooks/  
│   ├── eda.ipynb  
│   ├── rest_tutuksi.ipynb  
│   └── model_dev.ipynb  
│  
└── scripts/  
    ├── run_ingestion.sh        # wrapper  
    ├── run_dbt.sh  
    ├── run_streamlit.sh  
    └── run_all.sh              # koko pipeline  
