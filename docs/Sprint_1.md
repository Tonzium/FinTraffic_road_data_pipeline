# Sprint Review / Sprintti 1

### Sprintin tavoite
- Repo & uv: `pyproject.toml`, `uv init`, `uv sync` (**Toni**)  
- Projektirakenne & README-perusta (**Toni**)  
- Notebook REST-kokeilut + requests, API-hakujen testaus (**Heikki**)  
- Ingestion tool `fintraffic.py` (LAM + tiesää, raakakirjoitus JSON-bytes) (**Heikki**)  
- Ensimmäinen datasample (1–3 päivää) Bronze-lakeen (**Heikki**)  
- Data-EDA luonnos notebookissa (**Jaakko**)  
- **Definition of Done (S1)**: uv-projekti toimii, ingestion tuottaa raakadatan Bronze-kerrokseen, README sisältää käynnistyskomennot.

## Lisäksi:
- Luoda ensimmäinen versio datan keruu- ja esikäsittelyputkesta.
- Lukea LAM- ja säädata yhtenäiseen muotoon.
- Rakentaa pohja monen aseman vertailuun.

---

### Valmiit ominaisuudet (Inkrementti)

- Datan hakeminen tiedostojärjestelmästä polkujen perusteella.
- Päiväkohtaisen LAM–sää-datan yhdistäminen.
- Kuukauden tason yhdistetty analyysi.
- Aikaleimojen normalisointi (UTC → local).
- Monen aseman EDA-runko ja aggregointi.
- Corr-suhteiden tarkastelu (nopeus vs. sää).
- Ensimmäiset yhteenvedot asemien välisistä eroista.

### Mitä suunniteltiin vs. mitä toteutui

| Suunnitelma                                               | Toteuma                                      | Huomiot |
|----------------------------------------------------------|----------------------------------------------|---------|
| LAM- ja säädatan yhdistäminen                            | Toteutui                                     | Saatiin yksi kuukausi, pidemmänkin ajan nouto onnistuu |
| Yhden aseman EDA                                         | Ylitoteutui                                  | Laajennettiin koko kuukauden tasolle |
| Usean aseman analyysi                                    | Toteutui ja laajeni                           | 62 asemaa yhdistyi |
| Data pipeline rakenteen suunnittelu                      | Toteutui                                     | Hyvä pohja seuraaville sprinteille |
| Visualisoinnit                                           | Osittain                                     | Matplotlib puuttui → korvattu sanallisella analyysillä |

---


### Tuotteen nykytila ja vaikutukset roadmapiin

- Data pipeline kehitysversio on valmis.
- Kuukausianalytiikka laajennettavissa seuraaviin kuukausiin.
- Asema-analytiikan runko valmis → voidaan käyttää sääherkkien asemien tunnistukseen.
- Roadmapille lisättiin:  
  - visualisointien automatisointi  
  - EDA:n standardointi  
  - puhdistuslogiikoiden tarkempi validointi


---

## Sprint Retrospective

### Mikä toimi hyvin?
-  Heikki toimi hyvin, muilla haasteita henkilökohtaisessa elämässä.
-  Issuet oli jaettu hyvin kattamaan sprintin tarpeet
-  Päästiin tavoitteeseen

---

### Mikä ei toiminut?
-  Data oli oletettua haastavampi. Historiadatan saanti ei ollutkaan kovin helppoa, saatiin kuitenkin.

---

### Parannusehdotukset
-  Jos on näkymää, että jaetut tehtävät eivät ole toteutettavissa aikamääreeseen mennessä, niin ilmoitus aikaisemmin, jotta ne voi jakaa muille.

---

---

### Tiimin fiilis sprintin jälkeen
- Alun on epätoivo on taittunut toiveikkaampaan suuntaan.

---

### Yhteenveto
- Projektin tavoitetta piti hienosäätää ottaen huomioon datan rajoitteet.