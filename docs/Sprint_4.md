# Sprint Review / Sprintti 4

### Sprintin tavoite
- Feature engineering: ajalliset piirteet, sääkomponentit, liukkausflagit (**Heikki**)  
- Baseline-mallit (Linear Regression, Logistic Regression) + metriikat (MAE/RMSE, F1/ROC-AUC) (**Heikki**)  
- Streamlit MVP: aseman/tieosuuden valinta, nykytila, 15–60 min ennuste (**Jaakko**)  
- PO hyväksyy UI:n rakenteen ja sisällön (**Christer**)  
- Datan jaottelu pätkille Helsinki - Lahti, Lahti - Jyväskylä, Jyväskylä - Oulu, Oulu - Rovaniemi ja Rovaniemi - Inari
- Ingestion toolin selkeyttäminen yhden main.py-skriptin alle, ja sen luomien tiedostojen kansiorakenne fiksuksi. Esim. VT4. stations, löytyy Stations-VT4 kansiosta yms.
- Ingestion toolin modulaarisuus eri tiepätkille.
- **DoD (S4)**: MVP-demo käytettävissä; baseline-metriikat dokumentoitu README:hen.

---

### Valmiit ominaisuudet (Inkrementti)
Kaikki tehtävät toteutuivat.
- Streamlit MVP-valmis
- Mallikokeiluja Ridge, KNN, XGboost ja Toni kokeili Neuroverkkoja(LSTM, Transformer)
- Ingestion tool saatiin yhden python-skriptin alle
--- 

### Tuotteen nykytila ja vaikutukset roadmapiin
- Mallit saatiin toimimaan ihan ok-tasolla, mutta huomattiin että määrittävin feature on 1-h-lag, joten itse sääennusteen rooli jäi toivottua pienempään.
- Pitäisi päättää millä mallilla/malleilla mennään eteenpäin ja tehdä toimiva pipeline datan noudosta mallin ennusteeseen, sekä viimeistellä UI
---

## Sprint Retrospective

### Mikä toimi hyvin?
- Saatiin hommat maaliin
- Kaikilla oli riittävästi tekemistä

---

### Mikä ei toiminut?
- ML-mallien kanssa oli haasteita, niistäkin tosin selvittiin.
---

### Parannusehdotukset
- Dokumentaatiota pitäisi kirjoittaa enemmän

---

### Tiimin fiilis sprintin jälkeen
- Henki hyvä, kunto kova
---

### Yhteenveto
- Pääsimme sprintin tavoitteeseen.
- Dokumentaation kirjoitus jää isoksi työksi viimeiselle sprintille.
- Lopputuote tuskin vastaa tavoitetta, mutta mallit kuitenkin toimivat.