# Projektiopinnot 2 - Nilviäiset

Tämän projektin tavoitteena on hyödyntää Fintrafficin avoimia rajapintoja liikenne- ja tiesäädatan analysointiin ja ennustamiseen. Projektin tarkoituksena on rakentaa koneoppimismalleja, jotka ennustavat liikennemääriä, ajonopeuksien laskua sekä tiepinnan liukkautta eri sääolosuhteiden vallitessa. Lisäksi tulokset esitetään interaktiivisesti Streamlit-käyttöliittymässä.

Projektin data-alustaratkaisu toteutetaan DuckDB:tä ja dbt:tä hyödyntäen medaljonkiarkkitehtuurin (Bronze → Silver → Gold) periaatteiden mukaisesti. Data haetaan Fintrafficin REST-rajapinnoista erillisellä ingestion-skriptillä, ja tietovarasto ylläpidetään uv-työkalun hallinnoimassa Python-projektissa.

Projekti toteutettiin **Scrum**-viitekehyksen mukaisesti.

## Tiimin jäsenet

[Christer Berg]() -	Product Owner / developer  
[Toni Kiuru](https://github.com/Tonzium) -	Scrum Master	/ developer  
[Heikki Untinen]() -	developer  
[Jaakko Kärsämä]() -	developer  

## Projektisuunnitelma

[Projektisuunnitelma](https://gitlab.dclabra.fi/wiki/N5ZYwOzaTMeDH_WedGqchw?view)
[Pages](https://pages.dclabra.fi/projektiopinnot-2-nilviaeiset-1bbdff/)

## Koonnos

Tässä projektissa hyödynnettiin Fintrafficin (Digitraffic) avoimia rajapintoja sekä Open-Meteon säädataa liikenne- ja tiesäädatan analysointiin ja ennustamiseen. Tavoitteena oli tuottaa ennusteita liikennemäärille ja ajonopeuksille (kaistakohtaisesti: Pohjoiseen = Lane 1, Etelään = Lane 2) sekä visualisoida tulokset Streamlit-käyttöliittymässä.

Data haettiin ingestion-skripteillä rajapinnoista ja jalostettiin DuckDB:ssä dbt:n avulla bronze–silver–gold -kerroksiin. Gold-kerroksessa muodostettiin mallinnusvalmiit featuret, kuten sykliset aikamuuttujat (tunti/viikonpäivä/kuukausi), pyhäpäivämuuttujat sekä säästä johdetut indikaattorit (esim. liukkaus/haastavat olosuhteet). Mallinnuksessa testattiin useita menetelmiä (Ridge, XGBoost + MLForecast, KNN sekä neuroverkkopohjaisia ratkaisuja), ja malleja vertailtiin MAE- ja RMSE-metriikoilla.

Keskeiseksi rajoitteeksi nousi liikennedatan noin 48 tunnin viive, mikä vaikeuttaa aikasarjamallien käyttöä reaaliaikaisissa ennusteissa: MLForecast-tyyppiset aikasarjamallit ennustavat viimeisimmän käytettävissä olevan havainnon ajankohdasta eteenpäin, jolloin ennuste voi kohdistua menneisyyteen suhteessa nykyhetkeen. Tämän vuoksi regressiopohjaiset mallit, jotka ennustavat suoraan halutuille aikaleimoille käyttäen realistisesti tiedossa olevia exogeenisia featureita, soveltuivat paremmin tuotantotyyppiseen ennustamiseen.

Projektin lopputuloksena syntyi toistettava data- ja malliputki (DuckDB + dbt + Python), useita mallivaihtoehtoja ja Streamlit-näkymä, joka esittää nykytilan sekä ennusteita valituille tieosuuksille.

  ## Käyttöohjeet

Aja alla olevat komennot järjestyksessä. Vaihtoehtoja on kaksi! Ohje hakee datan, rakentaa DuckDB/dbt-mallin, käynnistää Docker-ympäristön ja generoi dbt-dokumentaation.
ps. muista käynnistää docker desktop

Vaihtoehto 1:
```bash
git clone git@gitlab.dclabra.fi:ttm-projekti-2-ml-2025/nilviaiset/projektiopinnot-2-nilviaeiset.git
cd projektiopinnot-2-nilviaeiset
make pipeline
```

Vaihtoehto 2:
```bash
# 1) Kloonaa repositorio ja siirry projektikansioon
git clone git@gitlab.dclabra.fi:ttm-projekti-2-ml-2025/nilviaiset/projektiopinnot-2-nilviaeiset.git
cd projektiopinnot-2-nilviaeiset

# 2) Ingestoi data (Fintraffic/Digitraffic + Open-Meteo + kalenteri/pyhät)
#    - --segment vt4: rajaa datan Valtatie 4 -segmenttiin
#    - --start/--end: haun aikaväli (tuntitasoinen liikennedata + säädata)
#    - --types: mitä lähteitä haetaan ja/tai generoidaan
#    - --forecast-days: montako päivää säähavaintoja/ennusteita otetaan mukaan
#    - holiday-*: pyhäpäiväfeatureiden generoinnin aikaväli
uv run src/ingestor/main.py \
        --segment vt4 \
        --start 2025-12-01 \
        --end 2025-12-02 \
        --types lam weather forecast holidays \
        --forecast-days 5 \
        --holiday-start-year 2020 \
        --holiday-end-year 2025

# 3) Hae dbt:n riippuvuudet (paketit/macrot)
cd dbt_warehouse
uv run dbt deps
cd ..

# 4) Rakenna dbt-mallit (bronze -> silver -> gold) ja suorita testit
#    - --project-dir: dbt-projektin sijainti
#    - --profiles-dir: dbt-profiilit (yhteysasetukset DuckDB:hen)
uv run dbt build --project-dir dbt_warehouse --profiles-dir dbt_warehouse

# 5) Käynnistä Docker-ympäristö (Päivittää ennusteet koulutetuilla malleilla, avaa streamlitin)
docker compose up --build

### Tee nämä eri terminaalissa, jos haluat tutkia lisää ###
# 6) Generoi dbt-dokumentaatio (docs + lineage)
docker compose exec app uv run dbt docs generate --project-dir dbt_warehouse --profiles-dir dbt_warehouse

# 7) Käynnistä dbt docs -palvelin (oletuksena portti 8080)
docker compose exec app uv run dbt docs serve \
  --project-dir dbt_warehouse \
  --profiles-dir dbt_warehouse \
  --host 0.0.0.0 \
  --port 8080

## Projektin kansiorakenne

```text
.
├── __pycache__/
│   └── …                        # Pythonin välimuistitiedostot (ei merkitystä projektilogiikalle)
│
├── data/
│   ├── exports/                 # Valmiita parquet-exportteja (debug / analyysi)
│   ├── staging/                 # Ingestorin tuottama raakadata (JSON/CSV)
│   │   ├── lam/                 # Fintraffic LAM -liikennedata
│   │   ├── lam_history/         # Historiallinen liikennedata
│   │   ├── roadweather/         # Tiesäädata
│   │   ├── weather_history/     # Historiallinen säädata (Open-Meteo)
│   │   ├── holiday/             # Pyhäpäivät (kalenterifeaturet)
│   │   └── vt4/                 # Segmenttikohtainen staging-data (ennusteet, sää, liikenne)
│   └── warehouse/
│       └── warehouse.duckdb     # DuckDB-tietokanta (dbt:n hallinnoima)
│
├── dbt_warehouse/               # dbt-projekti (bronze → silver → gold)
│   ├── models/
│   │   ├── bronze/              # Raakadatan lataus DuckDB:hen
│   │   ├── silver/              # Puhdistus + yhdistely (liikenne + sää)
│   │   └── gold/                # Mallinnusvalmis data (featuret, lane1/lane2)
│   ├── analyses/
│   │   └── vt4/                 # Mallien ennusteet (parquetit Streamlitille)
│   ├── tests/                   # dbt-testit (SQL ja sarakevalidoinnit)
│   └── target/                  # dbt:n generoimat artefaktit ja docs
│
├── docs/                        # Projektidokumentaatio (raportit, kuvat, mkdocs)
│
├── models/
│   └── vt4/                     # Koulutetut mallit (.joblib)
│       ├── speed_model_*.joblib # Ridge / baseline-mallit (lane1/lane2)
│       ├── volume_model_*.joblib
│       ├── xgboost_*            # XGBoost / MLForecast -mallit
│       └── knn_lane*_*.joblib   # KNN-mallit (1h / 6h / 48h)
│
├── neural_solution/             # Neuroverkkomallit (LSTM, Transformer)
│   ├── train_*.py               # Mallien koulutus
│   ├── evaluate_*.py            # Evaluointi ja metriikat
│   ├── models/                  # Tallennetut NN-mallit
│   └── predictions/             # NN-ennusteet (parquet)
│
├── notebooks/                   # EDA, mallikokeilut ja kehitysskriptit
│
├── pages/                       # Streamlit multi-page -näkymät
│
├── src/
│   ├── ingestor/                # Datan haku rajapinnoista
│   │   ├── main.py              # Ingestion CLI-entrypoint
│   │   ├── fintraffichistory.py # LAM-liikenteen historiadata
│   │   ├── fintrafficstations.py# LAM-asemien metadata
│   │   ├── weather_history1.py  # Historiallinen säädata
│   │   ├── weather_forecast.py  # Sääennusteet
│   │   └── holidays.py          # Pyhäpäiväfeaturet
│   └── modeldriver/
│       ├── modeldriver.py       # Ennusteiden ajo valmiilla malleilla
│       └── scheduler.py         # Ajastettu ennustepipeline
│
├── streamlit_app.py             # Streamlit UI (lukee analyses/vt4/*.parquet)
├── docker-compose.yml           # Docker-palveluiden käynnistys
├── Dockerfile                   # Sovellusympäristön määrittely
├── pyproject.toml               # Python-projektin riippuvuudet
└── README.md                    # Projektin päädokumentaatio
