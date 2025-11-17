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

### Fintrafficin data

Haimme valtatie 4 varrella olevat mittausasemat:
- koordinaatit
- nimet

Haimme mittausasemilta:
- liikennemäärät  
- ajonopeudet  
- ajoneuvoluokat  
- suunnat  

Huomasimme, että tiesään historiadataa ei saanut kuin yhden vuorokauden ajalta -> jouduttiin muuttamaan arkkitehtuuria ja datalähteitä uudelleen.

### Säädata Open-Meteosta

Käytimme Open-Meteo API:a keräämään muun muassa seuraava:
- lämpötilat  
- sademäärät  
- säätilan muutokset  

Data yhdistettiin liikennemittausdatan kanssa myöhempää analyysiä ja mallinnusta varten.
Yhdistelyssä hyödynnettiin koordinaatteja.

---

## 4. Arkkitehtuuri

Projektiarkkitehtuurin ensimmäinen luonnos:
![Arkkitehtuuri](images/versio1.png)

## 5. EDA (Exploratory Data Analysis)

Tutkimme datan rakennetta, laatua ja jakaumia JupyterLabissa.  
Tässä kohtaa käytimme visualisointeja: ajoneuvovirtoja, nopeusjakaumia, tuntikohtaisia trendejä ja sääriippuvuuksia.

**Lisättävät kuvat (vaihda omiin tiedostoihisi myöhemmin):**

Nopeusjakauma
![Nopeusjakauma](images/Nopeusjakauma.png)

Ajomäärät-päivinä
![Ajomäärät-päivinä](images/Ajomäärät-päivinä.png)

Ajomäärät-tunteina
![Ajomäärät-tunteina](images/Ajomäärät-tunteina.png)

Ajonopeus-sää
![Ajonopeus-sää](images/Ajonopeus-sää.png)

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