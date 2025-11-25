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


### 1) Fintrafficin data

Haimme valtatie 4 varrella olevat mittausasemat:  
- koordinaatit  
- nimet  

Haimme mittausasemilta:  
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

### 2) Säädata Open-Meteosta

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

---

## 4. Arkkitehtuuri

Projektiarkkitehtuurin ensimmäinen luonnos:  
![Arkkitehtuuri](images/versio2.png)

## 5. EDA (Exploratory Data Analysis)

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

## 6. Ingestor-työkalun kehitys

Rakensimme Python-pohjaisen **ingestor-työkalun**, joka hakee datan:

- Fintrafficin rajapinnoista  
- Open-Meteon API:sta  

Työkalu tallentaa datan automaattisesti **JSON- ja CSV-muotoihin** jatkokäyttöä varten.

---

## 7. Dokumentaatio ja sivuston julkaisu

- Kirjoitimme raportit, sprinttien muistiot ja projektin arkkitehtuurikaaviot.  
- Dokumentaatio julkaistiin automaattisesti **GitLab Pagesiin** CI/CD-putken avulla.

---