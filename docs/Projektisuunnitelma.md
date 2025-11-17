# **Projektisuunnitelma – Fintraffic: Liikennemäärien, liukkauden ja ajonopeuksien ennustaminen** (v3.0)

Olemme integroineet **Data-alustat 2025** -kurssin teemoja meidän projektiin. Käytämme esimerkiksi seuraavia kirjastoja ja data-alustoja; dbt-duckdb, DuckDB UI. Emme kuitenkaan aio käyttää BI-analytiikassa **Evidenceä** vaan sisällytämme mahdolliset BI-visualisaatiot **Streamlit** käyttöliittymään.

---

## 1. Johdanto

Hyödynnämme Fintrafficin avoimia rajapintoja (LAM, tiesää, liikennetiedotteet) ennustamaan:
1) Liikennemäärät 60 min eteenpäin 
2) Ajonopeuden lasku huonolla säällä 
3) Jotain ekstraa
  
Tulokset esitetään **Streamlit**-sovelluksessa. Työssä hyödynnetään ketterän kehityksen viitekehystä **Scrumia** (4 hengen tiimi), projektin deadline **14.12.**. Roolit jaetaan aloituspalaverissa.

---

## 2. Data-aineisto

- **LAM (liikenne)**: volyymi, nopeus, ajoneuvoluokat, suunta
- **Tiesää**: ilman & tiepinnan lämpötila, sade, tuuli, kitka, märkyys/jää/lumi
- **Liikennetiedotteet**: tietyöt, häiriöt, onnettomuudet  
Ensivaiheessa otos 1–7 pv (MVP), sitten laajennus **VT4** + **Uusimaa**.

---

## 3. Tiimi

| Nimi  | Rooli | Kommentit |
|-------|------|-----------|
| **Christer Berg** | Product Owner | Vastaa loppuraportista, hyväksyntäkriteereistä ja priorisoinnista |
| **Toni Kiuru** | Scrum Master | Vastaa projektinhallinnasta ja sprinttisuunnittelusta |
| **Heikki Untinen** | Developer (Data/ML) | Data pipeline (ingestion), dbt + DuckDB -mallinnus, Streamlit-käyttöliittymä |
| **Jaakko Kärsämä** | Developer (Data/UI) | ML-mallit, feature engineering, liikennemäärien ja ajonopeuksien ennustaminen |

---

## 4. Aikataulu (sprintit, 1 viikko / sprintti)

**Deadline: 14.12.**  
Spritit ovat 1 viikon mittaisia (ma–su). Daily palaveri (15 min) toteutetaan discord chatin välityksellä, jossa jokainen kirjoittaa lyhyen selosteen omasta tekemisestään ja mahdollisista haasteistaan. Sprint Review + Retro palaveri pidetään sunnuntaisin klo 20.00-21.00.

| Sprintti | Päivämäärät | Teema | Päätoimitukset |
|---|---|---|---|
| **S1** | **10.–16.11.** | Perusta, ingestion & uv | Reporakenne, `pyproject.toml` (uv), Fintraffic API kokeilu, ensimmäinen raakadata `data/lake/` |
| **S2** | **17.–23.11.** | dbt + Bronze | `profiles.yml`, `dbt_project.yml`, Bronze-mallit (LAM, tiesää), DuckDB UI, dbt docs |
| **S3** | **24.–30.11.** | Silver & Gold | Silver: normalisoidut taulut, Fact/Dim; Gold: aggregaatiot mallinnusta varten |
| **S4** | **1.–7.12.** | ML & Streamlit MVP | Feature engineering, baseline-mallit (regressio & logistinen), Streamlit MVP (nykytila + 15–60 min ennuste) |
| **S5** | **8.–14.12.** | Viimeistely | Mallivertailu (RF/k-NN), UI viimeistely, `update_data`-ajot, dokumentaatio & demo |

---

## 5. Hyväksyntäkriteerit (DoD)

**Tekninen toteutus**  
- DuckDB/dbt pipeline: **Bronze -> Silver -> Gold** valmis ja dokumentoitu (dbt docs lineage näkyy).  
- Vähintään 2 mallia tuotannollisessa demokunnossa:  
  - **Liikennemäärä (regressio)**: MAE/RMSE raportoitu kahdella alueella (VT4 + Uusimaa).  
  - **Liukkaus / nopeuden lasku (luokittelu)**: F1 & ROC-AUC raportoitu.  
- **Streamlit**: aseman/tieosuuden valinta, reaaliaikaisen otoksen näyttö, seuraavan **tunnin ennuste**, mallivertailu.

**Toiminnallinen toteutus**  
- `update_data` (shell/py) päivittää varaston ja UI näyttää uudet luvut ilman manuaalista käsityötä.  
- Kaikki mallit & taulut versionoitu Gitissä; README kertoo käynnistyskomennot.

**Dokumentaatio**  
- Tuoteomistajan loppuraportti, sprinttien muistiot (Review/Retro), arkkitehtuurikaavio, metriikkataulukot.

---

## 6. **Product Backlog** 

### 6.1 Dev-alusta & versiot (uv / Python 3.12)
- [x] `uv` asennus ja projektin init (`uv init`, `uv sync`)
- [x] `pyproject.toml` riippuvuudet: `dbt-duckdb`, `ipykernel`, `requests`, (ml: `scikit-learn`, `polars`, `pydantic`, tarvittaessa)
- [x] VS Code interpreter + Notebook-tuki (`ipykernel`)

### 6.2 Gitlab & rakenne
- [x] Gitlab repository alustettu; hakemistot:  
  - `data/lake/*/*` (raakadata), `data/warehouse/warehouse.duckdb`  
  - `src/` (ingestor, utilit), `notebooks/`, `scripts/`, `dbt/`  
- [ ] `.gitkeep` tyhjiin kansioihin, `data/lake/staging/` gitignoreen
- [x] README.md: arkkitehtuuri, käynnistys, vaatimukset

### 6.3 Ingestion 
- [x] Notebook: `notebooks/rest_tutuksi.ipynb` (requests, testi-haut)  
- [x] **Ingestion tool**: `src/ingestor/fintraffic.py` (argparse)  
  - [x] LAM-endpointit → raakajonot (kirjoita **bytes** sellaisenaan Bronzen raaka-periaatteella)  
  - [x] Tiesää-endpointit → raakajonot  
  - [ ] (Opt.) liikennetiedotteet  
- [ ] Headerit & rate limitit (Digitraffic-User), virheenkäsittely & retry  
- [ ] Ensimmäinen erä **1–7 pv** otos `data/lake/staging/...`

### 6.4 dbt + DuckDB 
- [ ] DuckDB CLI & `dbt-duckdb` asennus  
- [ ] `profiles.yml` (polku `../data/warehouse/warehouse.duckdb`, schema `main`)  
- [ ] `dbt_project.yml` + perusmallit  
- [ ] **Bronze**:  
  - [ ] LAM raaka → `bronze.lam_*` (as-raw-as-possible)  
  - [ ] Tiesää raaka → `bronze.roadweather_*`  
  - [ ] PK/SK suunnitelma (md5 concat id + timestamp + station)  
- [ ] `dbt run`, `dbt test`, `dbt docs generate/serve`  
- [ ] DuckDB UI tutuksi (paikallinen selailu)

### 6.5 Silver & Gold
- **Silver** (normalisointi & yhdenmukaiset rivitasot):  
  - [ ] `silver.lam_observations` (yksi rivi / asema-suunta-aika)  
  - [ ] `silver.road_surface` (yksi rivi / asema-aika)  
  - [ ] Dimensiot: `dim_station`, `dim_direction`  
- **Gold** (mallinnuksen & UI:n aggregaatiot):  
  - [ ] `gold.traffic_weather_joined` (yhdistetty per minuutti/5 min, lag-piirteet)  
  - [ ] `gold.features_regression` (liikennemäärä)  
  - [ ] `gold.features_classification` (liukkaus, nopeudenlasku)  
  - [ ] Valmiit aggregaatit (päivä/viikko) UI-trendeihin

### 6.6 ML (MVP → laajennus)
- [ ] Feature engineering: `hour`, `dow`, ruuhka-flagit, `lag_1/3/6`, rullaavat keskiarvot  
- [ ] Baseline:  
  - [ ] Linear Regression (liikennemäärä)  
  - [ ] Logistic Regression (liukkaus / nopeuslasku)  
- [ ] Vertailu: Random Forest, k-NN (tarvittaessa Decision Tree/Naive Bayes)  
- [ ] Metrikat: RMSE/MAE, F1/ROC-AUC (VT4 vs Uusimaa erikseen)

### 6.7 **Streamlit** 
- [ ] Projekti: `src/app/streamlit_app.py`  
- [ ] Datalähde: suora DuckDB-kysely tai `polars + duckdb`  
- [ ] Sivut:  
  - [ ] **Nykytila** (valitse asema/tieosuus)  
  - [ ] **Ennuste 15–60 min**, mallivertailu  
  - [ ] **Trendit** (Gold aggregaatit)  
  - [ ] **Uusimaa vs VT4** -vertailu  
- [ ] Komponentit: DataTable (polars), line-chartit, valitsimet  
- [ ] **`scripts/update_data.sh`**: ajaa `dbt run/test`, mahdollinen mallien päivitys ja käynnistää UI:n

### 6.8 Laatu & DevEx
- [ ] Datalaadun tarkistukset dbt:ssä (testit: unique, not null, accepted values)  
- [ ] Perus CI (pre-commit / lint), lokitus ingestioniin  
- [ ] Dokumentaatio: arkkitehtuuri, lineage, käynnistys, rajoitukset

---

## 7. **Sprint Backlogit** (tehtävät + vastuuhenkilö)

### **Sprintti 1 (10.–17.11.) – Perusta & ingestion**
- Repo & uv: `pyproject.toml`, `uv init`, `uv sync` (**Toni**)  
- Projektirakenne & README-perusta (**Toni**)  
- Notebook REST-kokeilut + requests, API-hakujen testaus (**Heikki**)  
- Ingestion tool `fintraffic.py` (LAM + tiesää, raakakirjoitus JSON-bytes) (**Heikki**)  
- Ensimmäinen datasample (1–3 päivää) Bronze-lakeen (**Heikki**)  
- Data-EDA luonnos notebookissa (**Jaakko**)  
- **Definition of Done (S1)**: uv-projekti toimii, ingestion tuottaa raakadatan Bronze-kerrokseen, README sisältää käynnistyskomennot.

### **Sprintti 2 (18.–24.11.) – dbt & Bronze**
- `profiles.yml`, `dbt_project.yml` konfigurointi (**Jaakko**)  
- Bronze-mallit LAM/roadweather (as-raw-as-possible) (**Jaakko**)  
- `dbt run/test`, DuckDB UI tarkistukset (**Jaakko**)  
- PO hyväksyy Bronze-skeeman ja taulujen rakenteen (**Christer**)  
- **DoD (S2)**: Bronze-taulut valmiit, `dbt run/test` läpäisee perusvalidoinnit.

### **Sprintti 3 (25.11.–1.12.) – Silver & Gold**
- Silver normalisointi + dim-taulut (`dim_station`, `dim_direction`) (**Jaakko**)  
- Gold-tason feature-taulut (joinit, lagit, rullat) (**Heikki**)  
- dbt testit (unique, not null) Silver/Gold-kerroksille (**Toni**)  
- PO hyväksyy yhdistelylogiikan ja ajallisen granulaation (**Christer**)  
- **DoD (S3)**: Gold-tauluista saatavilla mallitukseen sopivat yhtenäiset näkymät; dbt lineage näkyy dokumentaatiossa.

### **Sprintti 4 (2.–8.12.) – ML & Streamlit MVP**
- Feature engineering: ajalliset piirteet, sääkomponentit, liukkausflagit (**Heikki**)  
- Baseline-mallit (Linear Regression, Logistic Regression) + metriikat (MAE/RMSE, F1/ROC-AUC) (**Heikki**)  
- Streamlit MVP: aseman/tieosuuden valinta, nykytila, 15–60 min ennuste (**Jaakko**)  
- PO hyväksyy UI:n rakenteen ja sisällön (**Christer**)  
- **DoD (S4)**: MVP-demo käytettävissä; baseline-metriikat dokumentoitu README:hen.

### **Sprintti 5 (9.–14.12.) – Viimeistely & julkaisu**
- Mallivertailu (Random Forest, k-NN), kevyt hyperparametrien haku (**Heikki**)  
- UI viimeistely: trendit, Uusimaa vs VT4 -vertailunäkymä, virheviestit (**Jaakko**)  
- `scripts/update_data.sh` (dbt run/test → Streamlit refresh) (**Jaakko**)  
- Loppuraportin kirjoitus ja esitysmateriaalit (**Christer**)  
- Scrum Master organisoi demoharjoituksen ja lopputarkistuksen (**Toni**)  
- **DoD (S5)**: valmis demo, dokumentaatio valmiina, loppuraportti palautettu ja esitys harjoiteltu.

---

## 8. Riskit & mitigointi

- **API-rajoitukset / katkoksellisuus** → Retry/backoff, välimuistit, data-snapshotit  
- **Datalaatu** → dbt testit (not null/unique), imputointi, metriikoiden valvonta  
- **Aikataulu** → 1 vkon sprintit, MVP ensin, RF/k-NN vain jos aikaa jää  
- **UI-suorituskyky** → kyselyt Gold-tasolta, aggregointi, rajoita näyttöintervallia

---

## 9. Viiteluettelo (tekninen)

- DuckDB docs, dbt-duckdb adapter, dbt Core docs & best practices  
- Fintraffic Digitraffic ohjeet (headerit, rate limit)  
- Streamlit docs, scikit-learn user guide

---

## 10. Liitteet (valmistellaan S5:ssa)

- Liite A: Arkkitehtuurikaavio (Bronze→Silver→Gold, ingestor, Streamlit)  
- Liite B: dbt lineage kuvakaappaus  
- Liite C: Metrikkataulukot (RMSE/MAE, F1/ROC-AUC)  
- Liite D: UI-näkymien snapshotit

---