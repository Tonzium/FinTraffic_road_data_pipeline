
# Projektiopinnot 2: Koneoppiminen (2025) Team Nilviäiset (TTM24SAI) - Loppuraportti

[TOC]

---
## Linkit

[Ryhmäblogi](https://gitlab.dclabra.fi/wiki/0ycXuCyxQoW7alIlXTf9Pg?view)

[Clockify](https://app.clockify.me/dashboard)

[Linkkejä sivu](https://gitlab.dclabra.fi/wiki/FWWuz3EFQSqpz7uk7VzKlw?both)

[Projektisuunnitelma](https://gitlab.dclabra.fi/wiki/N5ZYwOzaTMeDH_WedGqchw?view)

[Gitlab](https://gitlab.dclabra.fi/ttm-projekti-2-ml-2025/nilviaiset)

[Pages](https://pages.dclabra.fi/projektiopinnot-2-nilviaeiset-1bbdff/)

[Loppuraportti](https://gitlab.dclabra.fi/wiki/0PP7DelxS-arQA_PAqCkYQ)

---

## 1. Johdanto 

- Tämän projektin tavoitteena oli hyödyntää Fintrafficin avoimia rajapintoja liikenne- ja tiesäädatan analysointiin ja ennustamiseen. Tarkoituksena oli rakentaa koneoppimismalleja, jotka ennustavat liikennemääriä, ajonopeuksien laskua sekä tiepinnan liukkautta eri sääolosuhteiden vallitessa. Tuloksia havainnollistetaan Streamlit UI:lla. 
 

    - Projektisuunnitelmassamme oli tällainen ajatus: 

    " *Käytettävissä oleva data-aineisto koostuu Fintrafficin avoimista rajapinnoista:*

    - **LAM-liikenneasemat**
      - liikennemäärät (ajoneuvoja / h)
      - ajonopeudet
      - ajoneuvoluokat
      - suunnat

    - **Tiesääasemat**
      - tienpinnan lämpötila
      - ilman lämpötila
      - kitka
      - sade (laatu ja määrä)
      - tiepinnan olosuhteet (märkä, jää, lumi)

    - **Liikennetiedotteet**
      - tietyöt
      - onnettomuudet
      - häiriöt

    *Data haetaan REST-rajapinnoista ingestion-skriptillä ja tallennetaan ensin raakamuodossa. Ensimmäisessä vaiheessa käytetään pientä otosta (1–7 päivää) MVP:n rakentamiseen, jonka jälkeen dataa laajennetaan kattamaan Valtatie 4 ja Uudenmaan alue..* "



## 2. Vaatimukset

  ***Projektisuunnitelman hyväksyntäkriteerit:***
 
 
 Projektin katsotaan onnistuneen, kun seuraavat kriteerit täyttyvät:

1. **Tekniset kriteerit**
      - [ ] Data on onnistuneesti yhdistetty (LAM + tiesää).
      -  [ ] DuckDB/dbt-tietomalli toimii ja on dokumentoitu.
      -  [ ] Bronze, Silver ja Gold -kerrokset ovat valmiit ja dbt test -komennon testit läpäisevät.
   -  [ ] dbt docs -dokumentaatio ja lineage voidaan generoida.
    -  [ ] Vähintään yksi ennustemalli toimii (baseline).
      -  [ ] Ennustemallien tulokset visualisoidaan Streamlitissä.

2. **Toiminnalliset kriteerit**
      - Streamlit-sovellus tarjoaa:
         -  [ ] aseman/tieosuuden valinnan
         -  [ ] ennusteen seuraavalle 60 minuutille

3. **Raportointikriteerit**
      -  [ ] Kirjallinen loppuraportti toimitettu. (Loppudemon jälkeen)
      -  [ ] Projektisuunnitelma ja sprinttidokumentaatio ovat valmiit.

  4. **Esityskriteerit**
      -  [ ] Tiimi pystyy esittämään projektin toimivuuden ja demoamaan UI:n.



>*Projektin tavoitteena oli saada toimiva ML-malli ennustamaan liikennemääriä, ajonopeuksien laskua sekä tiepinnan liukkautta eri sääolosuhteiden vallitessa. Lisäksi tulosten visualisointi Streamlitiin.*
- **Onnistumiset:**
    - Projekti oli alusta loppuun hallittua tekemistä. Sprinttisuunnitelmissa pysyttiin, ja työt jakautuivat tasaisesti.
    - Dbt/DuckDB:n käytössä onnistuttiin, vaikka se olikin aikaa vievää, tehdessä opettelua. 
    - Löysimme ratkaisuja aina sitä mukaa kun kohtasimme uusia ongelmia. Esimerkiksi havaittiin, että asemien säädatan historiaa ei ollut saatavilla. Löysimme kuitenkin Open-Meteon säähistoria- ja sääennustedataa.
    - Projektin myötä saimme monipuolista kokemusta aikasarjadatan käsittelystä eri näkökulmista, ja olemme nyt valmiimpia hyödyntämään oppimaamme tulevissa projekteissa.
    - Opimme ML-mallien rajoitteista. Feature importance oli yksi isoimmista opeista, ja se miten vältetään data leakagea.
    - Onnistuimme kirjoittamaan paljon dokumentaatiota esimerkiksi ajettavista komennoista jne. Onnistuimme tekemään myös repo:sta helppokäyttöisen, niin että muutamalla komennolla data ja kontit ovat valmiina käyttöön.
#### **Haasteet:**

- **Sprint_1:ssa**
    - Alun perin tavoitteena oli käyttää projektissa ainoastaan Fintrafficin tarjoamaa dataa. Käytännössä tämä ei kuitenkaan ollut mahdollista, sillä Fintrafficin rajapinnoista ei ollut saatavilla historiallista säädataa pidemmältä aikaväliltä. Ratkaisuksi valitsimme Open-Meteon, josta on saatavilla usean vuoden ajalta mallinnettua säädataa. On kuitenkin huomioitava, että tämä säädata perustuu numeeriseen mallinnukseen eikä kyseisessä paikassa mitattuihin havaintoihin.
    - Toinen dataan liittyvä haaste koski tuoreimman liikennetiedon saatavuutta. LAM RAW -liikennedataa ei ollut saatavilla kahdelta viimeiseltä päivältä. Tämä vaikutti suunnitelmaan visualisoida seuraavien tuntien ennuste Streamlitissä. Vaikka Streamlit-pipeline saatiin teknisesti toimimaan, visualisoinnissa esitettävä ennuste perustuu tällä hetkellä vain säädataan eikä ajantasaiseen liikennetietoon.
- **Sprint_2:ssa**
    - Ensimmäiset esimerkkimallit my_frist_dbt_model.sql ja my_second_dbt_model.sql aiheutti vähän ongelmaa kun ne varasivat bronzen nimenä ja piti tapella virheiden kanssa ja lopulta nimetä bronze_bronze ja vielä lopuksi tajusin mikä oli ongelma ja nimetä uudelleen. Samalla sain nimettyä staging kuten halusin.
    - Edeltävässä sprintissä huomattiin, että yksi kansio on turha ja aiheuttaa ongelmia jos systeemiä skaalaa isommaksi.
    - Kansiorakenteen muutos aiheutti ongelmaa dockerin kanssa, joka korjattiin
- **Sprint_3:ssa**
    - .sql tiedostoissa ei saa olla lopussa ";" merkkiä, joidenkin kohdalla tämä tarkoitti oppimista pidemmän kaavan kautta.
    - Hankaluuksia saada yhdistettyä tauluja, ilman että tulee null arvoja.
    - Lisättiin liukuvia-keskiarvoja. Aiheutti ylimääräisiä null arvoja.
    - Mysteeriset null arvot päivämäärällä 30.3 aiheutuivat kesäajan muutoksesta. Tämä ilmeni myös taulujen yhdistelyssä.
    - Huomattiin, että nopeuksien filtteröinti puuttui. Lisättiin gold taululle, tajuttiin että se pitää olla silverillä, koska muuten myrkyttää keskiarvot.
    - Erityyppisiä ongelmia havaittu, ingestorin läpi on ajettu vähän eri aikajaksoa.
    - Poikkeukset kansiorakenteissa, toisen tekemä koodi ei pathien puolesta välttämättä toiminut toisella. Poikkeukset korjattiin dockerin ylösajolla.
- **Sprint_4 & 5:ssa**
    - Mallien suorituskykyä arvioitaessa oli huomioitava mahdollinen data leakage -riski. Aikasarjamallinnuksessa tulevaisuuden tieto voi helposti vuotaa mallille koulutusvaiheessa, mikä johtaa liian optimistisiin tuloksiin. Tämä riski pyrittiin minimoimaan mallikohtaisesti. Esimerkiksi MLForecast käsittelee lag-featuret sisäisesti siten, että tulevaisuuden havaintoja ei käytetä ennustettavan ajanhetken selittämiseen.
    - Featureiden suunnittelu osoittautui myös haastavaksi. Oli yllättävän vaikeaa arvioida, mitkä tekijät vaikuttavat eniten liikenteen nopeuteen ja liikennemääriin. Feature importance -analyysi osoitti, että edellisen tunnin arvo (lag 1) dominoi selvästi muita featureita. Tämä teki muiden muuttujien vaikutuksen arvioinnista haastavaa.
    - Aika ei lopulta riittänyt kaikkien ideoiden tutkimiseen.



## 3. Data-aineisto

https://www.digitraffic.fi/tieliikenne/lam/

https://open-meteo.com/en/docs


### Datasetit
**LAM-asemien metadata**
Tämä datasetti sisältää liikenteen automaattisten mittausasemien perustiedot, kuten aseman tunnisteen (TMS-numero), sijainnin, tienumeron ja suunnan. Metadataa käytetään liikennedatan rikastamiseen ja ennusteiden kohdistamiseen oikeille tieosuuksille, erityisesti Valtatie 4:lle.
**Historiallinen LAM-liikennedata**
Tämä on projektin keskeisin aineisto. Datasetti sisältää tuntitasolle aggregoidut liikennemäärät ja keskimääräiset ajonopeudet kaistoittain. Tätä aineistoa käytettiin kaikkien koneoppimismallien (Ridge, XGBoost + MLForecast ja KNN) koulutukseen ja arviointiin.
**Säädata (Open-Meteo)**
Historiallinen säädata ja sääennuste sisältää muun muassa lämpötilan, sateen ja lumisateen määrän. Data liitettiin liikennedataan aikaleiman ja sijainnin perusteella, ja sitä käytettiin exogeenisina muuttujina ennustemalleissa kuvaamaan sääolosuhteiden vaikutusta liikenteeseen.
**Kalenteri- ja pyhäpäivädata**
Kalenteridata sisältää tiedot viikonpäivistä, viikonlopuista ja Suomen virallisista pyhäpäivistä. Näistä muodostettiin mallinnuksessa käytettyjä aikaperusteisia featureita, joilla kuvattiin liikenteen säännöllistä vuorokausi- ja viikkorytmiä.
Nämä neljä datasettiä yhdistettiin dbt:n avulla DuckDB-tietokannassa bronze–silver–gold -kerroksissa. Gold-kerroksessa syntyi mallinnukseen valmis aineisto, jota hyödynnettiin ennustemallien koulutuksessa ja Streamlit-käyttöliittymän visualisoinneissa.

### Exploratory Data Analysis (EDA)
Ennen ennustemallien koulutusta aineistolle tehtiin tutkiva data-analyysi (Exploratory Data Analysis, EDA), jonka tavoitteena oli muodostaa yleiskuva liikennedatan rakenteesta ja käyttäytymisestä sekä tunnistaa ennustemallien kannalta olennaisia ilmiöitä. EDA toteutettiin Jupyter Notebook -ympäristössä ja sitä hyödynnettiin myöhemmässä feature-suunnittelussa ja mallien tulkinnassa.
Analyysissä liikennedata tarkasteltiin Valtatie 4:n LAM-asemien tasolla. Asemat järjestettiin maantieteellisesti etelästä pohjoiseen koordinaattien perusteella, jotta liikennekäyttäytymistä voitiin tarkastella tieosuuden suuntaisesti ja tulokset vastaisivat todellista ajosuuntaa.
EDA:ssa tarkasteltiin asemien välisiä etäisyyksiä, mikä auttoi hahmottamaan mittausasemien epätasaista sijoittumista tieverkolla sekä tulkitsemaan asemakohtaisten tulosten eroja. Erityisesti pitkät ja lyhyet asemavälit selittivät osaltaan havaittuja vaihteluita liikenteen käyttäytymisessä eri kohdissa VT4:ää.
Liikenteen ajallista käyttäytymistä tarkasteltiin tuntitasolla. Visualisoinneista havaittiin selkeä vuorokausirytmi, jossa keskinopeudet laskevat ja liikennemäärät kasvavat erityisesti aamu- ja iltaruuhkien aikana. Lisäksi viikonpäivien ja viikonloppujen välillä havaittiin systemaattisia eroja liikennekäyttäytymisessä.
Asemakohtaiset vertailut osoittivat, että liikennekäyttäytyminen vaihtelee merkittävästi eri tieosuuksilla. Osa asemista oli selvästi ruuhkaherkempiä kuin toiset, mikä viittaa paikallisten olosuhteiden vaikutukseen liikenteen sujuvuuteen.
Lisäksi tarkasteltiin liikennemäärän ja keskinopeuden välistä suhdetta asemittain. Tulokset osoittivat odotetun negatiivisen riippuvuuden, jossa liikennemäärän kasvu liittyy keskimääräisen ajonopeuden laskuun. Tämä havainto tuki liikennemäärän käyttöä keskeisenä selittävänä muuttujana ennustemalleissa.
EDA:n perusteella aineisto tarjosi selkeää ja tulkittavaa tietoa liikenteen ajallisesta ja paikallisesta käyttäytymisestä. Näitä havaintoja hyödynnettiin gold-aineiston muodostamisessa sekä ennustemallien suunnittelussa ja tulosten tulkinnassa.

### Datan käsittely järjestyksessä rajapinnasta gold-aineistoksi
**Raakadata (rajapinnat)**
Data haettiin Fintrafficin ja Open-Meteon rajapinnoista ingestioskriptien avulla. Rajapinnoista saatu data vastasi lähteiden alkuperäistä rakennetta eikä sitä muokattu tässä vaiheessa. Raakadata sisälsi liikenteen automaattisten mittausasemien (LAM) mittauksia, asemien metadataa sekä historiallista säädataa.
**Staging**
Rajapinnoista haettu raakadata tallennettiin ensin staging-vaiheeseen JSON-muodossa. Staging-vaiheen tarkoituksena oli säilyttää alkuperäinen data sellaisenaan ja mahdollistaa datan uudelleenkäsittely ilman tarvetta hakea sitä uudelleen rajapinnoista.
**Bronze**
Bronze-kerroksessa staging-vaiheessa tallennettu data vietiin DuckDB-tietokantaan mahdollisimman muuttumattomana. Tässä vaiheessa data toimi raakadatana tietovarastoympäristössä, ja sen tarkoituksena oli säilyttää alkuperäinen sisältö tarkasteltavissa ja jäljitettävissä koko jatkokäsittelyn ajan.
**Silver**
Silver-kerroksessa data puhdistettiin ja yhtenäistettiin analyysiä varten. LAM-Raakadatan sarakkeet nimettiin digitrafficin dokumentaatiosta löytyvillä sarakenimillä. Aikaleimat muunnettiin yhtenäiselle tuntitasolle, epäkelvot tai puutteelliset havainnot suodatettiin pois ja liikennedatan rakenne vakioitiin kaistakohtaiseksi. Tässä vaiheessa liikennedata ja säädata yhdistettiin toisiinsa aikaleiman ja sijainnin perusteella. Silver-kerroksen data muodostaa yleiskäyttöisen, luotettavan näkymän liikenteen ja sääolosuhteiden kehityksestä.
**Gold**
Gold-kerroksessa silver-datasta jalostettiin suoraan koneoppimismalleja varten tarkoitettu aineisto. Tässä vaiheessa muodostettiin mallinnuksessa käytetyt featuret, kuten vuorokausi-, viikko- ja vuosirytmiä kuvaavat sin- ja cos-muuttujat, ruuhka-aikoja ja viikonloppuja kuvaavat indikaattorit sekä säästä johdetut binääriset muuttujat. Lisäksi osalle malleista luotiin viivästettyjä muuttujia (lagit) ja liukuvia keskiarvoja kuvaamaan liikenteen viimeaikaista kehitystä. Gold-kerros toimi lopullisena lähteenä mallien koulutukselle ja ennusteiden laskennalle. Tässä vaiheessa data eriytettiin kahteen eri tauluun ajamis suunnan mukaan.

## 4. Arkkitehtuuri

![](https://gitlab.dclabra.fi/wiki/uploads/d3ea0203-1106-4c4b-8ca5-235eccfc3896.png)

**Datalähteet:** Liikennedata (LAM-asemat) haetaan Fintrafficin rajapinnoista ja historiallinen säädata Open-Meteosta.
**Staging:** Raakadata tallennetaan JSON ja CSV muodoissa välivaiheeseen jatkokäsittelyä varten.
**Datavarasto:** Data jalostetaan DuckDB:ssä dbt:n avulla bronze–silver–gold -kerroksiin, joissa data siistitään, yhdistetään ja valmistellaan mallinnusta varten kaistakohtaisesti tauluihin (Lane1 = Pohjoiseen, Lane2 = Etelään)
**Koneoppiminen:** Gold-datasta koulutetaan ja arvioidaan useita ennustemalleja (Ridge, XGBoost + MLforecast, KNN, Neuroverkko).
**Käyttöliittymä:** Streamlit-sovellus hyödyntää valmiita ennusteita ja visualisoi liikennetilanteen käyttäjälle.
**Ympäristö ja dokumentaatio:** Projekti on toistettavissa Docker-ympäristössä, ja koodi sekä dokumentaatio hallitaan GitLabissa.


## 5. Testatut koneoppimismenetelmät


## **Ridge**:
| Aspekti | Kuvaus |
|---------|--------|
| **Menetelmä** | Ridge-regressio (L2-regularisoitu lineaarinen regressio) |
| **Hyperparametrit** | Regularisointi α (optimoitu ristivalidoinnilla) |
| **Muuttujaryhmät** | 1) Aikamuuttujat: `hour_sin/cos`, `weekday_sin/cos`, `month_sin/cos`, `is_rush_hour`, `is_weekend`, `is_holiday`<br>2) Säämuuttujat: `temperature`, `apparent_temperature`, `precipitation`, `rain`, `snowfall`, `snow_depth`, `wind_speed_10m`, `wind_gusts_10m`, `dewpoint_2m`<br>3) Lag-muuttujat: `avg_speed_lag_1h`, `vehicle_count_lag_1h` |
| **Valintaperusteet** | • Yksinkertainen ja tulkittava<br>• Toimii hyvin korreloivien muuttujien kanssa<br>• Nopea koulutus ja ennustaminen<br>• Hyvä vertailukohta monimutkaisemmille malleille |
| **Erityispiirteet** | Staattiset lag-muuttujat: käytetään viimeisintä tunnettua liikennetilannetta kaikille tuleville tunneille, mikä vastaa todellista käyttötilannetta |
| **Vaihtoehdot testattu** | Malli ilman lag-muuttujia (vain aika ja sää) → R² putosi 0.25-0.40 tasolle |

## XGBoost + MLforecast
### Perustelu XGBoostille
- Ei-lineaarinen mallinnus: Ajatuksena oli, että liikennekäyttäytyminen riippuu useiden tekijöiden yhteisvaikutuksesta. Esimerkiksi sääolosuhteista, vuorokaudenajasta, viikonpäivästä ja historiallisesta liikennetilanteesta. XGBoost kykenee mallintamaan tällaisia ei-lineaarisia ja ehdollisia riippuvuuksia hyvin.

- Hyvä suorituskyky tabulaarisessa (taulukkomuotoisessa) datassa
- Selitettävä malli: Feature importance -arvot mahdollistivat tulosten tulkinnan
- XGBoost integroituu suoraan MLForecastin rajapintaan


### Perustelu MLForecastille
- Automatisoi lag-featureiden (1, 2, 3, 6, 12, 24, 48 h) muodostamisen
- Tukee pitkän horisontin multi-step-ennustetta
- Mahdollistaa monisarjaisen (multi-series) mallinnuksen
- vähentää virheriskiä, koska ennustehorisontin aikaruudukko, lag-rakenteet ja ennusteen askelluslogiikka ovat kirjastossa valmiina

Ilman MLForecastia vastaava logiikka olisi pitänyt toteuttaa käsin.
Jälkikäteen arvioiden skforecast olisi voinut olla riittävä tähän projektiin, koska ennusteet laskettiin asema kerrallaan, eikä globaalia mallia vielä hyödynnetty. MLForecastin suuri etu on tilanteissa, joissa halutaan kouluttaa yksi yhteinen malli suurelle määrälle eri aikasarjoja ja hyödyntää havaintoja sarjojen välillä. Hyöty jäi käyttämättä ajan puutteen vuoksi. Nopeutta ennustaessa yksi malli ei olisi ollut välttämättä edes järkevä, koska featurien tärkeys vaihteli asemien välillä. 

### Kehitetyt muuttujat ennustemalleissa



### Aikaan ja kalenteriin liittyvät muuttujat

Vuorokauden, viikon ja vuoden syklinen rakenne mallinnettiin seuraavilla muuttujilla:

- `hour_sin`, `hour_cos`
- `weekday_sin`, `weekday_cos`
- `month_sin`, `month_cos`
- `is_rush_hour`
- `is_weekend`

### Pyhäpäiviin liittyvät muuttujat

Pyhäpäivien vaikutusta liikenteeseen mallinnettiin seuraavilla muuttujilla:

- `is_holiday`
- `days_to_holiday`
- `days_from_holiday`

### Säämuuttujat ja johdetut sääindikaattorit

Sääolosuhteiden vaikutusta ajonopeuksiin ja liikennemääriin kuvattiin seuraavilla muuttujilla:

- `temperature`
- `precipitation`
- `rain`
- `snowfall`

Ristiin johdetut muuttujat: 
- `has_precipitation`
- `is_freezing`
- `slippery_conditions`
- `challenging_conditions`

### Naive baseline-vertailu malli
XGBoost-mallin onnistumista arvioitiin naive baseline-mallia. Naive baseline muodostettiin edellisen tunnin toteuman perusteella (1h lag). Sillä tehtiin "ennuste" viimeisille 48 tunnille, jolloin baseline tuotti 48 ennustetta: jokaiselle testitunnille ennuste oli sitä edeltävän tunnin toteuma. Tämä baseline on hyvä, koska nopeus ja liikennemäärä ovat tuntitasolla usein jatkuvia ja edellisen tunnin arvo selittää seuraavaa tuntia erittäin hyvin. Sillä tosin oli vähän epäreilu etulyöntiasema, koska sen ei tarvinnut ennustaa seuraavaa 48h kerralla. Tämä pitää ottaa huomioon mallia arvioitaessa. 

### Mlforecastin haaste tässä projektissa


Tässä projektissa liikennedatan (target-muuttujat: nopeus ja volyymi) saapuminen on noin **48 tunnin viiveellä**. Tämä aiheuttaa rakenteellisen haasteen **aikasarjamallien** käytölle tuotantoennusteissa.

### Mitä tarkoitetaan aikasarjamalleilla?

Aikasarjamallit ennustavat tulevia arvoja perustuen aiempiin havaintoihin samasta muuttujasta ajan yli.  
Tyypillinen oletus aikasarjamallissa on:

> Viimeisin tunnettu havainto vastaa lähes nykyhetkeä, ja ennuste tehdään siitä eteenpäin.

Esimerkkejä aikasarjamalleista:
- ARIMA / SARIMA
- Autoregressiiviset mallit
- MLForecast (kun käytössä on lagit, esim. `y(t-1)`, `y(t-24)`)
- XGBoost tai LightGBM aikasarjamallina (lag-featurien kanssa)

Näissä malleissa ennuste riippuu siitä, milloin viimeinen target-havainto on saatavilla.

---

### Miksi MLForecast on ongelmallinen tässä projektissa?

MLForecast on aikasarjamallikehikko, joka olettaa, että mallilla on käytössään tuorein mahdollinen target-havainto. Ennusteet generoidaan aina mallin viimeisestä tunnetusta ajanhetkestä eteenpäin.

Koska liikennedata saapuu noin 48 tunnin viiveellä:
- mallin viimeisin tunnettu ajanhetki on `now() - 48h`
- MLForecast ennustaa tästä pisteestä eteenpäin
- ennusteet kohdistuvat menneisyyteen suhteessa todelliseen nykyhetkeen

Tämän vuoksi MLForecastin tuottamia ennusteita ei voida suoraan kohdistaa nykyhetkeen tai tuleville tunneille (`now() → now()+6h`) ilman keinotekoista datan täyttöä.

---

### Miten tämä eroaa regressiomalleista?

Regressiomallit:
- eivät käytä aiempia target-arvoja
- ennustavat suoraan annetuille aikaleimoille
- toimivat oikein myös silloin, kun target-data on viiveellistä

Tässä projektissa ennustaminen on siksi toteutettu regressio-ongelmana, ei aikasarjaongelmana.

---

### Yhteenveto

| Mallityyppi | Soveltuvuus 48 h viiveellä |
|------------|---------------------------|
| Lineaarinen regressio | Kyllä |
| XGBoost (regressio) | Kyllä |
| Aikasarjamallit (MLForecast, ARIMA) | Ei |

>Keskeinen havainto:  
Kun target-data on merkittävästi viiveellistä, aikasarjamallit ennustavat väärälle aikajanalle. Regressiopohjaiset mallit ovat tällöin oikea valinta reaaliaikaiseen ennustamiseen.

## KNN-malli

### Datan rajaus ja validointiasetelma

KNN-malli koulutettiin ja arvioitiin yhden kuukauden mittaisella aikasarjalla. 
Data jaettiin ajallisesti siten, että 80 % havainnoista käytettiin mallin koulutukseen ja 20 % testaukseen. Ajallinen jako varmistaa, ettei mallin arvioinnissa hyödynnetä tulevaisuuden tietoa ja että testijakso vastaa realistista ennustetilannetta.
Mallia työstettiin aluksi notebookkina KNN.ipynb tiedostossa ja sen valmistuttua tehtiin python tiedostoksi Gold-KNN-Jaakko.py, tiedosto tallentaa mallit joblib tiedostoiksi ja data tallentuu parquet fileksi.

### Miksi KNN valittiin

- Selitettävä ja intuitiivinen malli: KNN pohjautuu ajatukseen, että historiassa on hetkiä, jotka muistuttavat nykytilannetta, ja näiden keskiarvo antaa järkevän ennusteen.
- Hyvä baseline: KNN sopii täydentämään XGBoostin ja lineaarisen regression malliperhettä tuottamalla läpinäkyvän vertailuarvon.
- Ei-lineaarinen käyttäytyminen: KNN pystyy mallintamaan epälineaarisia riippuvuuksia ilman monimutkaista mallirakennetta.
- Ei oletuksia jakaumasta tai funktiomuodosta: Tämä tekee mallista joustavan tilanteisiin, joissa liikennekäyttäytyminen ei ole lineaarista eikä noudata klassisia regressio-oletuksia.
- Tulkittavuus: KNN:n käyttäytyminen on helppo selittää (“ennuste perustuu 43 lähimpään samanlaiseen historialliseen hetkeen”).
- Vakaus: Suurehko k (43) tekee mallista robustin ja tasaisen, mikä sopii pitkän 48h ennustehorisontin tarpeisiin.



### Muuttuja-painotukset
Alustavasti tärkeimpiä featureita tutkittiin puu-mallilla ja tärkeimmäksi osottautui lag_1h eli edellisen tunnin nopeus, KNN-mallia oli tarkoitus painottaa käyttämään ennustukseen enemmän tärkeimpiä arvoja.
KNN ei opi piirteiden välisten suhteiden tärkeyttä itsenäisesti, joten tärkeimille featureille lisättiin käsin painotuksia (kertoimia). Tämä paransi mallin tarkkuutta ja ohjasi sen huomioimaan tärkeimmät historialliset signaalit. Painotusten lisääminen paransi merkittävästi ennusteen laatua.

**Painotetut muuttujat:**
- Lyhyen aikavälin keskinopeus lagit (1h, 2h, 3h)
- Pidemmän aikavälin volyymin liukuvat keskiarvot (1h, 3h, 5h)
- Nyky hetken volyymi ja keskinopeus

**Muuttujat ilman painokertoimia**
- säätekijät, tuuli, sade, lämpötila.
- sykliset aikamuuttujat (tunti, viikonpäivä, kuukausi)

![](https://gitlab.dclabra.fi/wiki/uploads/71b77264-7919-455f-97ab-60404fb3be32.png)

Jokaiselle ennustettavalle aikavälille laskettiin paras kombinaatio painotetuille sarakkeille ja mallin käyttämälle k-arvolle (k-arvo = kuinka monta lähintä naapuria)
![](https://gitlab.dclabra.fi/wiki/uploads/30a97c63-0a5e-4eb5-9984-f903c77ffd14.png)

![](https://gitlab.dclabra.fi/wiki/uploads/cec7c28b-331a-49b6-84ae-7e39c43228bb.png)

**Painokertoimien vertailu eri ennustehorisonteilla**
KNN-mallin optimaaliset painokertoimet poikkesivat selvästi ennustehorisontin mukaan, mikä kuvastaa liikenteen dynamiikan muutosta lyhyeltä aikaväliltä pitkälle aikavälille.
**1 tunnin ennusteessa (1h)** korostuvat voimakkaasti lyhyen aikavälin nopeuslagit. Erityisesti 1h ja 2h viiveet saivat suurimmat painot (16.0), mikä kertoo siitä, että aivan viimeisimmät havainnot selittävät parhaiten hyvin lyhyen aikavälin liikenteen kehitystä. Liikennemäärän liukuvat keskiarvot vaikuttavat vain vähäisesti.
**6 tunnin ennusteessa (6h)** nopeuslagien merkitys on yhä suuri, mutta painot ovat jo selvästi pienempiä kuin 1h-horisontilla. Tämä viittaa siihen, että lyhyen aikavälin satunnaisvaihtelu alkaa tasoittua, ja yksittäisten tuntien merkitys heikkenee ennustehorisontin kasvaessa.
**48 tunnin ennusteessa (48h)** painotus siirtyy selvästi pidemmän aikavälin rakenteisiin. Kahden tunnin viive (lag_2h) säilyy tärkeimpänä yksittäisenä nopeusfeature­na, mutta sen paino on huomattavasti pienempi (9.0). Sen sijaan liikennemäärän pidemmät liukuvat keskiarvot (3h ja 5h) nousevat keskeisiksi, molemmat painolla 7.0. Tämä kertoo siitä, että pitkällä aikavälillä liikenteen yleinen taso ja trendi ovat tärkeämpiä kuin yksittäiset nopeat muutokset.
Lisäksi optimaalinen naapureiden määrä (k) kasvaa ennustehorisontin pidentyessä (1h: 9 → 6h: 23 → 48h: 43), mikä tekee ennusteesta tasaisemman ja robustimman pitkän aikavälin ennusteissa.

**Yhteenvetona painotuksista** voidaan todeta, että lyhyillä horisonteilla KNN-malli hyödyntää voimakkaasti viimeisimpiä havaintoja, kun taas pitkällä horisontilla ennuste perustuu enemmän liikenteen keskimääräiseen tasoon ja laajempaan historialliseen kontekstiin.



### KNN-mallin tulokset eri ennustehorisonteilla

![](https://gitlab.dclabra.fi/wiki/uploads/d056255f-5926-4d42-ab15-913a401f8e27.png)


**1 h ennuste**
Nopeus: RMSE 3.17 km/h, MAE 2.28 km/h
Liikennemäärä: RMSE ~287 ajoneuvoa, MAE ~151 ajoneuvoa

**6 h ennuste**
Nopeus: RMSE 3.68 km/h, MAE 2.84 km/h
Liikennemäärä: RMSE ~768 ajoneuvoa, MAE ~490 ajoneuvoa

**48 h ennuste**
Nopeus: RMSE 4.05 km/h, MAE 2.96 km/h
Liikennemäärä: RMSE ~743 ajoneuvoa, MAE ~463 ajoneuvoa


![](https://gitlab.dclabra.fi/wiki/uploads/d46dd425-1c72-4240-9917-7388283612a2.png)
![](https://gitlab.dclabra.fi/wiki/uploads/23691c1b-e54c-455e-bd97-11a824cc2bca.png)
![](https://gitlab.dclabra.fi/wiki/uploads/15de45af-e3be-42b4-a0db-c5e2a5ed1676.png)
![](https://gitlab.dclabra.fi/wiki/uploads/c5b9b6fc-afbe-46e6-9447-0f6c48957284.png)
![](https://gitlab.dclabra.fi/wiki/uploads/bfd8de40-6e00-47ce-bf12-400927b1d0a4.png)
![](https://gitlab.dclabra.fi/wiki/uploads/d7ac881a-03d4-4d19-b1dd-b7e88ebe72a4.png)

### KNN-mallin yhteenveto
Nopeuden ennustetarkkuus heikkenee ennustehorisontin kasvaessa, mutta muutos on maltillinen ja malli säilyttää hyvän suorituskyvyn myös 48 tunnin ennusteessa.
Liikennemäärän ennustaminen on selvästi haastavampaa, ja virhe kasvaa nopeasti horisontin pidentyessä, mikä kertoo liikennemäärän suuremmasta vaihtelusta ja äkillisistä muutoksista.
KNN tuottaa tasaisia ja seurattavia 48h nopeusennusteita. Malli ei reagoi voimakkaasti yksittäisiin piikkeihin, mikä on tarkoituksenmukaista pitkissä ennusteissa.
Volyymin vaihtelut ovat nopeutta epäjatkuvampia, joten KNN toimii paremmin tasaisissa tilanteissa. Suuri k-arvo tekee mallista hieman varovaisen ruuhkapiikkien osalta.


## 6. Tulokset


### **Ridge:**

| Kaista | Kohdemuuttuja | R² | MAE | RMSE | Koulutusaineisto | Validointiaineisto |
|--------|---------------|-----|-----|------|------------------|-------------------|
| Lane 1 | Speed | 0.927 | 2.15 km/h | 3.24 km/h | 38,206 | 9,579 |
| Lane 1 | Volume | 0.913 | 163.55 ajoneuvoa | 279.19 ajoneuvoa | 38,206 | 9,579 |
| Lane 2 | Speed | 0.894 | 2.40 km/h | 4.21 km/h | 36,737 | 9,214 |
| Lane 2 | Volume | 0.912 | 166.94 ajoneuvoa | 283.07 ajoneuvoa | 36,737 | 9,214 |

**Huomiot:**
- Train/Val split: 80/20 aikaperusteinen jako, raja-aika 2025-01-25
- Molemmilla kaistoilla johdonmukaiset tulokset
- Lag-muuttujien lisääminen paransi R²:ta 0.25-0.40 → 0.89-0.93
- Tärkeimmät muuttujat: `vehicle_count_lag_1h` (määrä) ja `avg_speed_lag_1h` (nopeus)


### XGBoost + MLforecast
#### **Nopeuden ennustus:**
Mallin tulos
```shell
MAE: 2.03804
MSE: 8.60503
```
Naive baseline
```shell
MAE: 1.64909
MSE: 6.53290
```
MAE kuvaa ennusteen keskimääräistä poikkeamaa todellisesta nopeudesta kilometreinä tunnissa. Tulosten perusteella keskinopeuden ennuste poikkeaa todellisesta arvosta keskimäärin noin 2 km/h.
Naive baseline suoriutui tässä tehtävässä hieman XGBoost + MLForecast-mallia paremmin.


#### **Liikennemäärä**
Mallin tulos
```
MAE: 154.53807
MSE: 87084.74707
```
Naive baseline
```
MAE: 122.46941
MSE: 35808.74609
```
MSE ero on aika iso (35 806 → 87 085)
Tämä kertoo että:
MLForecast-mallilla esiintyi ajoittain selvästi suurempia yksittäisiä virheitä

Ruuhkahuippujen ja äkillisten muutosten ennustaminen oikein on mallille haastavaa.

Baseline seuraa toteutunutta määrää “perässä” ja siksi välttää suuria yksittäisiä virheitä.

### KNN

![](https://gitlab.dclabra.fi/wiki/uploads/d056255f-5926-4d42-ab15-913a401f8e27.png)


**1 h ennuste**
Nopeus: RMSE 3.17 km/h, MAE 2.28 km/h
Liikennemäärä: RMSE ~287 ajoneuvoa, MAE ~151 ajoneuvoa

**6 h ennuste**
Nopeus: RMSE 3.68 km/h, MAE 2.84 km/h
Liikennemäärä: RMSE ~768 ajoneuvoa, MAE ~490 ajoneuvoa

**48 h ennuste**
Nopeus: RMSE 4.05 km/h, MAE 2.96 km/h
Liikennemäärä: RMSE ~743 ajoneuvoa, MAE ~463 ajoneuvoa

### Neuroverkkomallien tulokset

Neuroverkkomalleja käytettiin yhteensä seuraavan 16 päivän ennustamiseen.

| Malli    | MAE Pohjoiseen (L1) ajon./h | RMSE Pohjoiseen (L1) ajon./h | MAE Etelään (L2) ajon./h | RMSE Etelään (L2) ajon./h |
|----------|------------------------------|-------------------------------|---------------------------|----------------------------|
| LSTM (16d) | 199.75 | 258.50 | 229.75 | 295.96 |

Ajoneuvomäärien keskimääräinen heitto oli ~200 ajoneuvoa tunnissa. Pienemmillä asemilla heittoa oli tietenkin vähemmän ja suuremmilla enemmän. Pienillä muokkauksilla sain parannettua mallia alkuperäisestä. Koulutusaika oli kuitenkin pullonkaulana tässä. Hyvänä oppina on se, että mallia kouluttaessa on hyvä tehdä asiat kerralla mahdollisimman hyvin.

| Malli    | MAE Pohjoiseen (L1) km/h | RMSE Pohjoiseen (L1) km/h | MAE Etelään (L2) km/h | RMSE Etelään (L2) km/h |
|----------|---------------------------|----------------------------|------------------------|-------------------------|
| Transformer (16d) | 2.79 | 4.03 | 3.57 | 4.94 |

Keskimääräinen heitto noin ~3km/h. Tämän tutkimiseen ei meinannut oikeen enää riittää aika, mutta täytyy olla tyytyväinen tuohon.


## 7. Tulosten pohdinta

### Ridge:
| Arviointikohta | Analyysi |
|----------------|----------|
| **Luotettavuus** | • Korkeat R²-arvot (0.89-0.93) eivät ole keinotekoisia vaan heijastavat liikenteen voimakasta autoregressiivisyyttä<br>• Malli ei käytä tulevaa tietoa, vaan vain viimeisintä saatavilla olevaa tilannetietoa<br>• Johdonmukaiset tulokset eri kaistoilla vahvistavat luotettavuutta<br>• Staattiset lag-muuttujat eliminoivat data leakagen riskin |
| **Toistettavuus** | • Aikaperusteinen train/val-split varmistaa realistisen arvioinnin<br>• Ridge-regression yksinkertaisuus helpottaa uudelleentoteutusta<br>• Selkeästi määritellyt muuttujat ja esikäsittely<br>• Nopea koulutus mahdollistaa helpon uudelleenkoulutuksen |
| **Yleistettävyys** | • Malli toimii molemmilla kaistoilla samankaltaisesti<br>• Riippuvuus lag-muuttujista rajoittaa yleistettävyyttä: malli toimii vain kun liikenteen nykytila on tiedossa<br>• Ilman lag-muuttujia (vain sää + kalenteri) suorituskyky heikko (R² 0.25-0.40)<br>• Soveltuvin lyhyen aikavälin (1-3h) ennusteisiin |
| **Tavoitteiden saavuttaminen** | • **Vahvuudet:** Erinomainen suorituskyky lyhyen aikavälin ennusteissa, yksinkertainen ja tulkittava, nopea tuotantokäyttöön<br>• **Rajoitukset:** Riippuvuus ajantasaisesta tilannetiedosta, heikko suorituskyky pidemmissä ennusteissa ilman lagia<br>• **Päätelmä:** Malli saavutti tavoitteensa lyhyen aikavälin ennustemallina ja toimi erinomaisena vertailukohtana monimutkaisemmille menetelmille |
| **Keskeiset opit** | • Liikenne-ennusteessa tilannetieto > monimutkainen malli<br>• Sää yksinään ei riitä selittämään liikenteen vaihtelua<br>• Ridge-regressio tarjoaa vahvan ja läpinäkyvän perusmallin<br>• Monimutkaisemmat mallit tuovat lisäarvoa vain jos hyödyntävät kontekstia paremmin |


### XGBoost + MLforecast

#### **Nopeusennuste (48h)**

##### Feature importance -analyysi

Feature importance -tarkastelu tehtiin MLForecast (XGBoost) -mallista neljällä eri asemalla, jotka edustavat erilaisia liikenneympäristöjä. Tulokset osoittavat, että mallin tärkeimmät selittäjät vaihtelevat hieman alueittain.

Kaikilla asemilla selvästi tärkein yksittäinen feature oli edellisen tunnin nopeus (lag1). Tämä osoittaa, että keskinopeus muuttuu tuntitasolla yleensä vain vähän ja että peräkkäisten tuntien nopeudet ovat vahvasti korreloituneita. Tämän vuoksi edellisen tunnin havainto sisältää valtaosan informaatiosta, joka tarvitaan seuraavan tunnin nopeuden ennustamiseen.

Tämä selittää myös miksi naive baseline (edellisen tunnin arvo) suoriutui hyvin nopeuden ennustamisessa.

##### Helsinki, Viikinmäki
![](https://gitlab.dclabra.fi/wiki/uploads/4d0f3316-f68b-4ce2-be72-3e4d047c678b.png)


![](https://gitlab.dclabra.fi/wiki/uploads/65f93240-cc23-41a8-a7fd-81f09cf70a2e.png)
>Tämä viittaa siihen, että kaupunkiympäristössä:
>- Nopeus säilyy usein lähes samana peräkkäisillä tunneilla.
>- Sade, vaikuttaa ajonopeuksiin
>- Vuorokausirytmi (sama tunti edellisenä päivänä) tuo lisäinformaatiota.

##### Oulu, Kello
![](https://gitlab.dclabra.fi/wiki/uploads/ebd1d31b-4c9b-4ff4-a0b0-7668fae5531e.png)

![](https://gitlab.dclabra.fi/wiki/uploads/e380f18c-75a0-42c4-b463-d2dbf3d9c061.png)

Tämä kertoo:
- Sama kuin Helsingin kohdalla eli nopeus on vahvasti sidoksissa viimeisimpiin havaintoihin
- Talviolosuhteet vaikuttavat ajonopeuksiin
- Liikennekäyttäytyminen eroaa arkipäivien ja viikonloppujen välillä

#### Ii
![](https://gitlab.dclabra.fi/wiki/uploads/1577dd95-12f6-4148-9d6a-2d5a74efdf75.png)

![](https://gitlab.dclabra.fi/wiki/uploads/e02fe73f-929c-433e-95be-93f2bbb48ddf.png)

>Iin asemalla feature importance -analyysi korostaa erityisesti vuorokausisyklisiä aikamuuttujia (hour_sin, hour_cos) suhteessa sää- ja kalenterifeatureihin. 
Tämä viittaa siihen, että liikenne Iin alueella noudattaa melko säännöllistä päivittäistä rytmiä, jolloin ajonopeuden vaihtelu selittyy pitkälti vuorokauden ajalla. Lumisateen merkitys näkyy kuitenkin selvästi, mikä kertoo sääolosuhteiden suhteellisesti suuremmasta vaikutuksesta.


#### Rovaniemi
![](https://gitlab.dclabra.fi/wiki/uploads/481e94f4-4c0b-426c-9d33-f29a018ab932.png)

![](https://gitlab.dclabra.fi/wiki/uploads/caf613e3-e375-4cc9-a024-443b33a18b51.png)
>Rovaniemen asemalla feature importance -analyysi osoittaa, että edellisen tunnin nopeus (lag1) on selvästi tärkein yksittäinen selittäjä. Tämän jälkeen korostuvat ajankohtaan liittyvät muuttujat. Is_rush_hour ja vuorokausisyklinen aikamuuttuja (hour_sin) saivat suuremman painon kuin esimerkiksi sateeseen tai lumisateeseen liittyvät featuret.


#### Nopeusennusteen arviointi

Keskinopeuden ennustamisessa XGBoost + MLForecast -malli saavutti keskimäärin noin 2 km/h MAE-arvon, mikä on liikennedatan mittakaavassa pieni virhe. Tämä tarkoittaa, että mallin ennustus on tarkkaa. 

Naive baseline -malli (edellisen tunnin arvo) suoriutui kuitenkin hieman paremmin kuin XGBoost-malli. Tämä tulos ei välttämättä tarkoita, että XGBoost-malli olisi epäonnistunut. Keskinopeus on vain tuntitasolla erittäin hidasliikkeinen muuttuja, jolloin yksinkertainen autoregressiivinen oletus toimii hyvin.

Tulosten luotettavuutta tukee se että feature importancen tärkeysjärjestys on uskottava ja toistuu asemilla. Edellisen tunnin nopeus on aina tärkein selittäjä. Voidaan siis ajatella että mallin käyttäytyminen on linjassa ilmiön kanssa eikä syynä ole ylisovittaminen. 
Tulokset ovat hyvin toistettavissa, koska käytetty data, featuret ja mallirakenne on määritelty. Mallia ei välttämättä pysty yleistämään sillä featurien tärkeys vaihteli eri asemien välillä. 
Projektin kannalta onnistuimme tuottamaan realistisia ennusteita nopeudesta. 


#### **Liikennemääräennuste 48h**
#### **Feature importance -analyysi**
Liikennemäärää ennustaessa Feature-importancessa ei ollut samalla tavalla eroja kuin nopeutta ennustaessa. Selvästi suurimpana tärkein feature on kuitenkin edelleen lag1. Tämän jälkeen pienemmillä painoilla tulivat lag24, is_rush_hour, is_weekend ja hour_cos. 
Kuvaajissa on visualisoitu 6.12 ja 7.12. 
6. päivä on lauantai ja kuvaajista näkyy, kuinka mallilla on vaikeuksia ennnustaa ruuhkahuippuja viikonlopun alkaessa. 



#### Helsinki Viikinmäki
![](https://gitlab.dclabra.fi/wiki/uploads/2daeed4f-b09d-4a92-9152-e01e46eccfbf.png)

![](https://gitlab.dclabra.fi/wiki/uploads/e6ada876-27de-4f98-9452-d6066dab7624.png)

#### Oulu Kello
![](https://gitlab.dclabra.fi/wiki/uploads/298002d4-b24e-4da3-bd5d-880d460b3c5c.png)

![](https://gitlab.dclabra.fi/wiki/uploads/847256d7-245f-499b-aaa3-031812c3cac4.png)

#### Ii
![](https://gitlab.dclabra.fi/wiki/uploads/ec820743-84d4-4743-a7a1-6982f30ce811.png)

![](https://gitlab.dclabra.fi/wiki/uploads/29857171-7115-43ac-b735-75c24d5a3cd5.png)

#### Rovaniemi
![](https://gitlab.dclabra.fi/wiki/uploads/a5519e0e-367e-4a54-8c7e-530bb4adfa25.png)

![](https://gitlab.dclabra.fi/wiki/uploads/03656375-1eac-4860-9cb0-537ae54c39d9.png)


#### Liikennemääräennusteen arviointi

Liikennemäärän ennustaminen osoittautui haastavammaksi kuin nopeuden ennustaminen. XGBoost + MLForecast -malli saavutti kohtuullisen MAE-arvon, mutta MSE-arvo oli selvästi naive baseline -mallia suurempi. Mallissa esiintyy siis ajoittain isoja ennustevirheitä, erityisesti ruuhkahuippujen ja äkillisten muutosten yhteydessä.

Tulokset ovat toistettavissa käytetyn datan ja mallirakenteen ansiosta, mutta yleistettävyys on rajallinen erityisesti ruuhkahuippujen ennustamisen osalta. Projektin tavoitteisiin nähden liikennemäärämalli tuotti hyödyllistä tietoa keskimääräisestä liikennetilanteesta. Äkillisiä muutoksia ei tämän mallin avulla pystytä kuitenkaan luotettavasti ennustamaan. 

### KNN-malli

![](https://gitlab.dclabra.fi/wiki/uploads/d46dd425-1c72-4240-9917-7388283612a2.png)
![](https://gitlab.dclabra.fi/wiki/uploads/23691c1b-e54c-455e-bd97-11a824cc2bca.png)
![](https://gitlab.dclabra.fi/wiki/uploads/15de45af-e3be-42b4-a0db-c5e2a5ed1676.png)
![](https://gitlab.dclabra.fi/wiki/uploads/c5b9b6fc-afbe-46e6-9447-0f6c48957284.png)
![](https://gitlab.dclabra.fi/wiki/uploads/bfd8de40-6e00-47ce-bf12-400927b1d0a4.png)
![](https://gitlab.dclabra.fi/wiki/uploads/d7ac881a-03d4-4d19-b1dd-b7e88ebe72a4.png)

**KNN-mallin Yhteenveto**
Nopeuden ennustetarkkuus heikkenee ennustehorisontin kasvaessa, mutta muutos on maltillinen ja malli säilyttää hyvän suorituskyvyn myös 48 tunnin ennusteessa.
Liikennemäärän ennustaminen on selvästi haastavampaa, ja virhe kasvaa nopeasti horisontin pidentyessä, mikä kertoo liikennemäärän suuremmasta vaihtelusta ja äkillisistä muutoksista.
KNN tuottaa tasaisia ja seurattavia 48h nopeusennusteita. Malli ei reagoi voimakkaasti yksittäisiin piikkeihin, mikä on tarkoituksenmukaista pitkissä ennusteissa.
Volyymin vaihtelut ovat nopeutta epäjatkuvampia, joten KNN toimii paremmin tasaisissa tilanteissa. Suuri k-arvo tekee mallista hieman varovaisen ruuhkapiikkien osalta.


### Neuroverkot LSTM + Transformer

Ajomäärien ennustaminen osoittautui merkittävästi helpommaksi kuin ajonopeuskäyttäytymisen, sillä ajomäärät noudattavat selkeää kausiluonteisuutta. Esimerkiksi ruuhka maximit kahdesti päivässä arkipäivinä ja yksi huippu viikonloppuisin. Nopeuksiin sen sijaan vaikuttavat meille tuntemattomat spontaanit tekijät. Esimerkkeinä mainittakoon; tietyöt, onnettomuudet ja hitaat ajoneuvot, joita pelkkä säädata ei onnistu kuvaamaan.

Eri mallien koulutuksen perusteella LSTM-malli osoittautui sopivimmaksi ajomäärien kausiluonteisuuden ennustamiseen. Nopeuksien ennustamisessa hyödynnettiin kokeilumielessä transformer-arkkitehtuuria, joka mahdollisti laskennan rinnakkaisen ajamisen ja nopeamman mallien koulutuksen.

LSTM-mallien sarjaluonteisen laskennan vuoksi koulutus oli hitaampaa, mutta sen tuottamat tulokset olivat johdonmukaisia pitkän aikavälin trendeissä. Lopulta rakennettiin ketjutettu järjestelmä, joka soveltuu tilanteisiin, joissa tulevaa ajomäärädataa ei ole saatavilla. Ennuste perustui sääennustetietoihin ja havaittuun kausiluonteisuuteen. Malli on luotu niin, että sen sisään ajetaan viikko historia dataa ja säädataa. Näiden tulosten perusteella ennustettiin ensin viiden tunnin ajomäärät ja näiden avulla ennustettiin ajonopeudet. Mallia sovellettiin lopulta 16 päivän ennusteeseen, joka vastasi käytettävissä ollutta säätiedon aikajännettä.

Neuroverkkojen ketjutettu arkkitehtuuria:

![](https://gitlab.dclabra.fi/wiki/uploads/6bcd0e6e-11c6-42cd-8a0e-338f57f9a304.png)



## 8. Mahdolliset jatkokehityskohteet

> :warning: :warning: :warning: **Jotta projektia voisi jatkojalostaa, tarvitsisimme Digitrafficilta ajantasaisempaa dataa, kuin mitä avoimen API:n kautta saa.** 
- Visuaalinen kartta joka näyttää valitun tieosuuden käyttöliittymässä.
- Laajennus muihin valtateihin/tieverkostoihin.
- ML-mallien laajennus, aikavälettäin laajempi ennuste valikoima esim. 1h välein slaiderilla valinta.
- ML-mallien optimointi featureiden ja hyperparametrien suhteen.
- Lisäfeaturet liikennetilanteesta, kuten tietyöt, onnettomuudet ja häiriöt, jotka voisivat parantaa erityisesti liikennemäärän ennustamista.


## 9. Viiteluettelo
- [Fintraffic Avoimet Rajapinnat](https://www.digitraffic.fi/tieliikenne/)
- [Fintraffic Open Data Dokumentaatio](https://www.digitraffic.fi/tuki/ohjeita/)
- Python ML-kirjastot:
  - [scikit-learn](https://scikit-learn.org/stable/)
  - [Polars](https://pola.rs/)
  - [DuckDB](https://duckdb.org/docs/)
- [dbt Dokumentaatio](https://docs.getdbt.com/)
- [dbt-duckdb adapterin dokumentaatio](https://github.com/duckdb/dbt-duckdb)
- [Streamlit-ohjeistus](https://docs.streamlit.io/)

## 10. Liitteet

### 1. Data lineage:![](https://gitlab.dclabra.fi/wiki/uploads/63ead847-6dbe-4b21-b6fc-6b7d386a439f.png)
### 2. Mallien metriikkataulukot
#### Speed – mallivertailu


| Malli    | MAE Pohjoiseen (L1) km/h | RMSE Pohjoiseen (L1) km/h | MAE Etelään (L2) km/h | RMSE Etelään (L2) km/h |
|----------|---------------------------|----------------------------|------------------------|-------------------------|
| Ridge    | 2.15                      | 3.24                       |     2.40               |   4.21                  |
| XGBoost (48h) | 2.05                          |   2.76                         |     2.03               |  2.75              |
| KNN 1h   | 2.28                      | 3.17                      |                        |                         |
| KNN 6h   | 2.84                      | 3.68                      |                        |                         |
| KNN 48h  | 2.96                      | 4.05                      |                        |                         |
| Transformer (16d) | 2.79 | 4.03 | 3.57 | 4.94 |


#### Volume – mallivertailu

| Malli    | MAE Pohjoiseen (L1) ajon./h | RMSE Pohjoiseen (L1) ajon./h | MAE Etelään (L2) ajon./h | RMSE Etelään (L2) ajon./h |
|----------|------------------------------|-------------------------------|---------------------------|----------------------------|
| Ridge    | 163.55                       | 279.19                        |      166.94               |   283.07          |
| XGBoost (48h) |  156.15                            |  218.70                             |  154.53                         | 215.96         |
| KNN 1h   | 151                          |       287                        |                           |                            |
| KNN 6h   | 490                          |     768                          |                           |                            |
| KNN 48h  | 463                          |        743                       |                           |                            |
| LSTM (16d) | 199.75 | 258.50 | 229.75 | 295.96 |




### 3. UI-näkymien snapshotit
**Ridge** ![](https://gitlab.dclabra.fi/wiki/uploads/095649e1-962d-4f81-94ed-d81597c39efa.png)
**XGBoost** ![](https://gitlab.dclabra.fi/wiki/uploads/c007ce9f-ec4d-4187-8105-5731ce226c78.png)
**KNN** ![](https://gitlab.dclabra.fi/wiki/uploads/b5e50e1e-71b3-493b-8e45-0f667688f49c.png)


### 4. Projektiin käytetyt tunnit
**Tilanne 17.12.2026** 
![](https://gitlab.dclabra.fi/wiki/uploads/d930d4f9-af43-42d9-b177-8be3816b769d.png)







----