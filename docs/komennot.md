# Hyödylliset komennot & työn kulku

## 1. KÄYNNISTYS

Jos ajat projektia ensimmäistä kertaa aja tämä komento (buildaa imagen):  
```bash
  docker compose up --build
```

Jos olet joskus jo ajanut tässä projektissa yllä olevan komennon voit käyttää tätä (nopeampi):  
```bash
  docker compose up -d
```

Tämä käynnistää konttipohjaisen ympäristön Jupyterilla ja CLI-työkaluilla.  

Jupyter Lab: ```http://localhost:8888```  
dbt docs:    ```http://localhost:8080```  

Voit ajaa komentoja kontin sisällä:  
```bash
  docker compose exec app #komento
```

Voit myös kokeilla interaktiivista bash-sessiota:  
```bash
  docker compose exec app bash
```

## 2. DATAN LATAUS

**HUOM:** Tämä työvaihe voi kestää useamman tunnin riippuen kuinka paljon dataa halutaan ladata. API rajapinnat estävät hakemasta dataa liian nopeasti.  

### 2.1 Datan latauskomennot

### Kaikki data
```bash
docker compose exec app uv run src/ingestor/main.py --segment vt4 --start 2025-08-09 --end 2025-12-02 --types lam weather
```
#### Fintraffic data (asemat)
```bash
docker compose exec app uv run src/ingestor/fintraffic.py
```

#### Open-Meteo säähistoria (määritä aikaväli)
```bash
docker compose exec app uv run src/ingestor/weather_history1.py --start 2023-01-01 --end 2023-12-31
```

#### LAM data (määritä aikaväli)
```bash
docker compose exec app uv run src/ingestor/fintraffichistory.py --start 2023-01-01 --end 2023-01-03
```

#### Juhlapyhät
Juhlapyhät haetaan vuosi kerrallaan seuraavalla komennolla.  
```bash
docker compose exec app uv run src/ingestor/holidays.py --start 2020 --end 2025
```

### 2.2 Tietokannan rakentaminen (dbt)

Kun raakadat on ladattu, rakennetaan DuckDB-tietokanta dbt:llä:  

Rakenna kaikki bronze-taulut (muuttaa CSV/JSON -> DuckDB-taulut)  
```bash
docker compose exec app uv run dbt run --project-dir dbt_warehouse --profiles-dir dbt_warehouse
```

Aja testit (tarkistaa datan laadun)  
```bash
docker compose exec app uv run dbt test --project-dir dbt_warehouse --profiles-dir dbt_warehouse
```

Generoi dokumentaatio  
```bash
docker compose exec app uv run dbt docs generate --project-dir dbt_warehouse --profiles-dir dbt_warehouse
```
Aja dokkari palvelin ylös konttiin. Huomioi host ja portti, että saat yhteyden kontin palvelimelle.  
```bash
docker compose exec app uv run dbt docs serve --project-dir dbt_warehouse --profiles-dir dbt_warehouse --host 0.0.0.0 --port 8080
```

### 2.3 Uuden tiimiläisen aloitusohje

Jos kloonasit repon ensimmäistä kertaa:  

1. Käynnistä Docker-kontit  
```bash
docker compose up -d
```

2. Rakenna tietokanta (ei tarvitse ladata raakadataa uudelleen, jos se on jo repossa)  
```bash
docker compose exec app uv run dbt run --project-dir dbt_warehouse --profiles-dir dbt_warehouse
```

3. Tarkista että kaikki sarakkeet pääsevät testeistä läpi  
```bash
docker compose exec app uv run dbt test --project-dir dbt_warehouse --profiles-dir dbt_warehouse
```

**Tietokannan koko:**
- `data/warehouse/warehouse.duckdb`: ~4-5 GB  
- Tämä tiedosto EI ole Gitissä (.gitignore), joten jokainen rakentaa sen itse!  

### 2.4 Tietokannan tilan tarkistus

```bash
# DuckDB CLI:llä (suora pääsy tietokantaan)
duckdb data/warehouse/warehouse.duckdb -readonly -c "
SELECT
    'holidays_raw' as taulu, COUNT(*) as riveja FROM bronze.holidays_raw
UNION ALL
SELECT 'stations_raw', COUNT(*) FROM bronze.stations_raw
UNION ALL
SELECT 'lam_raw', COUNT(*) FROM bronze.lam_raw
UNION ALL
SELECT 'weather_raw', COUNT(*) FROM bronze.weather_raw
ORDER BY riveja DESC
"
```

Odotettu tulos:  
```
┌──────────────┬───────────┐
│     taulu    │   riveja  │
├──────────────┼───────────┤
│ lam_raw      │ 385371977 │
│ weather_raw  │    623664 │
│ stations_raw │       521 │
│ holidays_raw │        30 │
└──────────────┴───────────┘
```

## 3. KONEOPPIMINEN

Testaamiskäytössä voit ajaa datan duckDB-kannasta parquet tiedostoihin ja testailla jupyterlabissa mallin rakentamista.

Näin voit ajaa kultatason datat testaamista varten parquet tiedostoon

```bash
docker compose exec app uv run notebooks/ML/sql-parquet/gold-full-parquet.py
```


## 4. KOMENNOT ILMAN DOCKERIA

### DBT komennot

#### Debug ja yhteyden testaus
```bash
uv run dbt debug --project-dir dbt_warehouse --profiles-dir dbt_warehouse
```
#### Listaa mallit ja lähteet
```bash
uv run dbt list --project-dir dbt_warehouse --profiles-dir dbt_warehouse  
uv run dbt list --project-dir dbt_warehouse --profiles-dir dbt_warehouse --resource-type source  
```
#### Aja kaikki pronssimallit
```bash
uv run dbt run --project-dir dbt_warehouse --profiles-dir dbt_warehouse  
```
#### Aja tietty pronssi malli
```bash
uv run dbt run --project-dir dbt_warehouse --profiles-dir dbt_warehouse --select lam_raw  
uv run dbt run --project-dir dbt_warehouse --profiles-dir dbt_warehouse --select weather_raw  
uv run dbt run --project-dir dbt_warehouse --profiles-dir dbt_warehouse --select stations_raw  
uv run dbt run --project-dir dbt_warehouse --profiles-dir dbt_warehouse --select holidays_raw  
```
#### Aja testejä
```bash
uv run dbt test --project-dir dbt_warehouse --profiles-dir dbt_warehouse  
uv run dbt test --project-dir dbt_warehouse --profiles-dir dbt_warehouse --select lam_raw  
uv run dbt test --project-dir dbt_warehouse --profiles-dir dbt_warehouse --select weather_raw  
uv run dbt test --project-dir dbt_warehouse --profiles-dir dbt_warehouse --select stations_raw  
uv run dbt test --project-dir dbt_warehouse --profiles-dir dbt_warehouse --select holidays_raw  
```
#### Aja kustomoituja hakuja databaseen
```bash
uv run python dbt_warehouse/tests/test_queries.py  
uv run python dbt_warehouse/tests/test_columns.py  
```
#### Generoi ja houstaa dbt ui (lineage)
```bash
uv run dbt docs generate --project-dir dbt_warehouse --profiles-dir dbt_warehouse  
uv run dbt docs serve --project-dir dbt_warehouse --profiles-dir dbt_warehouse  
```
- Linkki serverille ```http://localhost:8080```

#### Rakenna malli (hyödyllinen debuggaukseen)  
```bash
uv run dbt compile --project-dir dbt_warehouse --profiles-dir dbt_warehouse --select lam_raw  
```
## 6. DUCKDB

### Aloita interaktiivinen mode
```bash
duckdb data/warehouse/warehouse.duckdb -readonly
```

Tämä avaa mahdollisuuden ajaa SQL komentoja:  

#### Näytä taulut
```sql
SHOW ALL TABLES;
```

#### Näytä schemat
```sql
DESCRIBE bronze.holidays_raw;
```

#### Esimerkki data
```sql
SELECT * FROM bronze.holidays_raw;
```

#### Valtatie 4 asemat
```sql
SELECT * FROM bronze.stations_raw WHERE is_highway_4 = TRUE;
```

#### Exit
```sql
.quit
```

## 7. PYSÄYTYS JA SIIVOUS

Pysäytä:

```bash
  docker compose down
```
Poista kontti + image:
```bash
 docker compose down --rmi all
```

Poista myös volume (.venv):
```bash
  docker compose down -v
```

