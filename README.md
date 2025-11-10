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