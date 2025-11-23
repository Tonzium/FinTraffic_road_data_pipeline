# Sprint Review / Sprintti 2

### Sprintin tavoite
- `profiles.yml`, `dbt_project.yml` konfigurointi   
- Bronze-mallit LAM/roadweather (as-raw-as-possible)  
- `dbt run/test`, DuckDB UI tarkistukset (**Jaakko**)  
- PO hyväksyy Bronze-skeeman ja taulujen rakenteen   
- **DoD (S2)**: Bronze-taulut valmiit, `dbt run/test` läpäisee perusvalidoinnit.

---

### Valmiit ominaisuudet (Inkrementti)

- dbt-konfiguraatio: `profiles.yml` ja `dbt_project.yml` toiminnassa. Lisäksi luotu extrana `schema.yml`.
- Extrana: lisättiin `holidays_raw`, joka sisältää datan Suomen juhlapyhistä.
- Staging-skeema: source-viewit `staging.lam_raw_source`, `staging.weather_raw_source`, `staging.stations_raw_source`, `staging.holidays_raw_source`
- Yhteensä haettiin vuoden verran dataa (2024-11-01 - 2025-11-01):
    - Bronze-taulut: `lam_raw` (385M riviä), `weather_raw` (623k riviä), `stations_raw` (521 asemaa), `holidays_raw` (30 pyhäpäivää)
- Datan laadunvarmistus: 27 testiä läpäisty (not_null, unique, accepted_values)
- Dokumentaation päivitystä: dbt docs lineage-kaavioilla kaikille malleille

---

### Mitä suunniteltiin vs. mitä toteutui

**Suunniteltu:** dbt:n konfiguraatio, LAM- ja roadweather-bronze-mallit, EDA:n täydennys.

**Toteutunut:** dbt:n konfiguraatio, LAM, weather, stations JA holidays bronze-mallit + puhdas skeemarakenne + kattava dokumentaatio. Tehtiin enemmän kuin suunniteltu - lisättiin asemametadata ja pyhäpäivädata feature engineeringiä varten. EDA:ta täydennetty mm. asemien välisien välimatkojen visualisointi.

---

### Tuotteen nykytila ja vaikutukset roadmapiin

Bronze-kerros valmis ja laajempi kuin suunniteltu. Seuraava sprintti voi keskittyä Silver-kerrokseen (puhdistus, normalisointi, liitostaulu) ja ensimmäisiin ML-featureisiin. Holidays-data mahdollistaa pyhäpäivävaikutusten analysoinnin liikennemäärissä.

---

## Sprint Retrospective

### Mikä toimi hyvin?
- Toni toimitti tällä viikolla enemmän kuin pyydettiin.
- Tehtävien jako, ja ajoituksen miettiminen.
---

### Mikä ei toiminut?
- Ensimmäiset esimerkkimallit my_frist_dbt_model.sql ja my_second_dbt_model.sql aiheutti vähän ongelmaa kun ne varasivat bronzen nimenä ja piti tapella virheiden kanssa ja lopulta nimetä bronze_bronze ja vielä lopuksi tajusin mikä oli ongelma ja nimetä uudelleen. Samalla sain nimettyä staging.
- lam_raw datan ajaminen kestää hetken koska 385 miljoonaa riviä. Kuitenki alle 10min.
- Poikkeukset kansiorakenteissa, toisen tekemä koodi ei pathien puolesta välttämättä toiminut toisella.
---

### Parannusehdotukset
- Poikkeukset kansiorakenteissa, pitänee korjata kerralla toimivaksi dockerilla ja git push. Sitten git pull kaikille.

---

### Tiimin fiilis sprintin jälkeen
- Hyvä fiilis 
---

### Yhteenveto
- Pääsimme sprintin tavoitteisiin, ja kenties niistä yli. Muutamia havaintoja kehitettävistä asioista ja tulevan sprintin lisäissueista.
