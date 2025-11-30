# Sprint Review / Sprintti 3

### Sprintin tavoite
- Silver normalisointi + dim-taulut (`dim_station`, `dim_direction`) (**Toni**)  
- Gold-tason feature-taulut (joinit, lagit, rullat) (**Heikki**)  
- dbt testit (unique, not null) Silver/Gold-kerroksille (**Jaakko**)
- Puumalli testinä silver-datasta  (**Toni**)
- Muita ML-malleja testinä silver-datasta notebookkina nimellä Silver-ML-mallin nimi-omanimi (**Kaikki**)
- Kansiorakenteen muokkaus Docker-yhteensopivaksi (**Christer**)
- PO hyväksyy yhdistelylogiikan ja ajallisen granulaation (**Christer**)  
- **DoD (S3)**: Gold-tauluista saatavilla mallitukseen sopivat yhtenäiset näkymät; dbt lineage näkyy dokumentaatiossa.

---

### Valmiit ominaisuudet (Inkrementti)
- Kaikki toteutui; silver/gold jne
--- 

### Mitä suunniteltiin vs. mitä toteutui
| Suunnitelma                                               | Toteuma                                      | Huomiot |
|----------------------------------------------------------|----------------------------------------------|---------|
| Silver normalisointi + dim-taulut (`dim_station`, `dim_direction`)                            |                   Toteutui                   | Silver taulu ok |
| Gold-tason feature-taulut (joinit, lagit, rullat)                                         | Toteutui                                  | Joinit traffic + weather tauluista, lag-piirteet (1-24h), liukuvat keskiarvot ja keskihajonnat |
| dbt testit (unique, not null) Silver/Gold-kerroksille                                    | Toteutui                           | Testit lisätty silver ja gold tasoille, mittausasemat yhdistetty onnistuneesti |
| Puumalli testinä silver-datasta                      | Toteutui                                     | Decision tree -malli toteutettu, saatu lisä-ajatusta siitä, että meidän kannattaisi oikeastaan yrittää ennustaa pidemmälle kun vain seuraava tunti, koska muuten suurin painoarvo on vain edellisellä tunnilla |
| Muita ML-malleja kehitys-ympäristössä notebookkina                                           | Toteutui                                     | Useita malleja testattu notebookeissa (XGBoost, lineaarinen regressio, ym.) |
| Kansiorakenteen muokkaus Docker-yhteensopivaksi | Toteutui | Kansiorakenne muokattu, Docker-ongelmat korjattu ja testattu toimivaksi |
---

### Tuotteen nykytila ja vaikutukset roadmapiin
- **Data-putki valmis**: Bronze → Silver → Gold -arkkitehtuuri toimii koko kuukauden datalle
- **Datan laatu parantunut merkittävästi**:
  - Nopeussuodatus toteutettu oikein silver-kerroksella (14-142 km/h, 99.9 persentiilit)
  - Null-arvot hallinnassa (kesäajan vaihdos tunnistettu ja dokumentoitu)
  - 62 mittausasemaa yhdistetty onnistuneesti
- **Feature engineering valmis**: Lagit, liukuvat keskiarvot ja muut aikasarjapiirteet käytettävissä
- **Mallinnustyö voi alkaa täydellä teholla**: Seuraavassa sprintissä fokus siirtyy ML-mallien kehittämiseen ja optimointiin
- **Roadmap pysyy aikataulussa**: Kriittiset tekniset velat (suodatus, null-arvot, kansiorakenne) korjattu ennen syvempää mallinnusta

---

## Sprint Retrospective

### Mikä toimi hyvin?
- Saatiin kaikki suunnitellut hommat tehtyä
- Saatiin korjattua joitakin suuriakin ongelmia, jotka olisivat voineet hidastaa projektia myöhemmin.
- Sprinttijako toiminut hyvin - realistiset tavoitteet
---

### Mitä ongelmia kohdattiin?
- Edeltävässä sprintissä huomattiin, että yksi kansio on turha ja aiheuttaa ongelmia jos systeemiä skaalaa isommaksi.
    - Kansiorakenteen muutos aiheutti ongelmaa dockerin kanssa, joka korjattiin
- .sql tiedostoissa ei saa olla lopussa ";" merkkiä, joidenkin kohdalla tämä tarkoitti oppimistä pidemmän kaavan kautta.
- Hankaluuksia saada yhdistettyä tauluja, ilman että tulee null arvoja.
- Lisättiin liukuvia-keskiarvoja. Aiheutti ylimääräisiä null arvoja.
- Mysteeriset null arvot päivämäärällä 30.3 aiheutuivat kesäajan muutoksesta. Tämä ilmeni myös taulujen yhdistelyssä.
- Huomattiin, että nopeuksien filtteröinti puuttui. Lisättiin gold taululle, tajuttiin että se pitää olla silverillä, koska muuten myrkyttää keskiarvot.
- Erityyppisiä ongelmia havaittu, ingestorin läpi on ajettu vähän eri aikajaksoa.

---

### Parannusehdotukset
- Mallien suunnitteluun, arviointiin ja dokumentointiin tarvitaan enemmän aikaa mitä tässä sprintissä oli käytettävissä.
- Meidän pitää parantaa dokumentaatiota viimeistään tässä vaiheessa. Parannusehdotus -> "Mikä ei toiminut" -nimi muutetaan -> "Mitä ongelmia kohdattiin". Saadaan paremmin pieniä asioita ilmi, joiden kanssa on viikon aikana painittu ja sitä kautta saadaan tuotua ilmi oppimista.
---

### Tiimin fiilis sprintin jälkeen
- Osalla kiireinen aikataulu alkuviikosta, jolloin ei kerkee perehtymään asioihin niin hyvin kun haluaisi. Jonka takia työn laatu voi myös kärsiä.
---

### Yhteenveto
Sprint 3 oli kriittinen vaihe projektin kannalta, koska tehtiin datan viimeistely kulta-taululle. Tavoitteisiin päästiin, vaikka sprintin aikana paljastui useita merkittäviä korjausta vaativiä toimia:
- Nopeussuodatuksen siirto silver-kerrokselle esti keskiarvojen "myrkytyksen" - tämä olisi aiheuttanut vakavia ongelmia malleissa
- Kesäajan vaihdoksen aiheuttamat null-arvot tunnistettiin ja dokumentoitiin
- dbt-testit varmistavat datan laadun

**Tärkeimmät opit:**
- EDA analyysissä pitää selvitä tilastollisesta näkökulmasta miten voidaan filtteröidä.
- Tilastollisten suodatusten on tapahduttava silver taululla ennen kun aggrekoidaan.
- Aikavyöhykkeiden käsittely (kesäaika/talviaika) vaatii huomiota.
- Kansiorakenteen muutokset datapoluissa (data ei gitissä), vaatii kaikkien tiimiläisten kanssa kommunikointia

**Vaikutus seuraaviin sprintteihin:**
Nyt kun data-pohja on kunnossa, seuraavassa sprintissä voidaan keskittyä mallien kehittämiseen.