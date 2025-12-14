# Sprint Review / Sprintti 5

### Sprintin tavoite
- Mallien viimeistely python-tiedostoksi (**Jaakko, Heikki**)
- Mallien ajo vuoden datalla, ja koulutettujen mallien tallennus (**Jaakko**)  
- Pipeline ennusteiden päivittämiseen, mahdollisesti docker-kontilla (**Christer**) 
- UI viimeistely, sivu per malli(ennuste) (**Heikki**)   
- Omat havainnot loppuraporttiin (**Kaikki**)
- Loppuraportin kirjoitus ja esitysmateriaalit (**Kaikki**)  
- Scrum Master organisoi demoharjoituksen ja lopputarkistuksen (**Toni**)
- Kansiorakenteen puhdistus, turhat pois (**Toni**)  
- **DoD (S5)**: valmis demo, dokumentaatio valmiina, loppuraportti palautettu ja esitys harjoiteltu.

---

### Valmiit ominaisuudet (Inkrementti)
- Projekti on valmis sen määrityksen mukaisesti, mikä suunnitelmassa oli. 

1. **Tekniset kriteerit**
       - [x] Data on onnistuneesti yhdistetty (LAM + tiesää).
       -  [x] DuckDB/dbt-tietomalli toimii ja on dokumentoitu.
       -  [x] Bronze, Silver ja Gold -kerrokset ovat valmiit ja dbt test -komennon testit läpäisevät.
       -  [x] dbt docs -dokumentaatio ja lineage voidaan generoida.
       -  [x] Vähintään yksi ennustemalli toimii (baseline).
       -  [x] Ennustemallien tulokset visualisoidaan Streamlitissä.

    2. **Toiminnalliset kriteerit**
       - Streamlit-sovellus tarjoaa:
         -  [x] aseman/tieosuuden valinnan
         -  [x] ennusteen seuraavalle 60 minuutille

    3. **Raportointikriteerit**
       -  [x] Kirjallinen loppuraportti toimitettu. (toimitetaan loppudemon jälkeen)
       -  [x] Projektisuunnitelma ja sprinttidokumentaatio ovat valmiit.

    4. **Esityskriteerit**
       -  [x] Tiimi pystyy esittämään projektin toimivuuden ja demoamaan UI:n.
--- 

### Mitä suunniteltiin vs. mitä toteutui
- Sprintin suunnitelmassa oli issuet ja toimenpiteet siten, että projekti saadaan saatettua maaliin. Näissä onnistuttiin.
---

### Tuotteen nykytila ja vaikutukset roadmapiin
- Projekti on esittelyvalmis, loppuraportti täydentyy vielä huomisen puolella. 
- Jos projektia jatkojalostettaisiin, niin tarvitsisimme digitrafficilta vielä ajantasaisempaa dataa, kuin mitä avoin API tarjoaa. 
---

## Sprint Retrospective

### Mikä toimi hyvin?
- Saimme hyviä tuloksia, ja projektin maaliin.
- Sprintissä oli riittävän vähän konkreettista tekemistä, että kerkesi kirjoittamaan dokumentaatiota.
---

### Mikä ei toiminut?
- Malleja korjailtiin vielä loppusuoralla
---

### Parannusehdotukset
- Dokumentaation kirjoittamisen voisi aloittaa aikaisemmin, tai vähintään tehdä johdetusti sprineittäin

---

### Tiimin fiilis sprintin jälkeen
- Hyvä fiilis, saimme paljon tehtyä viidessä sprintissä.
---

### Yhteenveto
- Kokonaisuutena hyvin suunniteltu = puoliksi tehty.