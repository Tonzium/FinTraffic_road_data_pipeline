# Git-työskentelyohjeet tuotantovaiheessa

Tämä ohje kuvaa, miten tiimi työskentelee versionhallinnassa tuotantovaiheessa.  
Tavoitteena on:
- pitää koodi stabiilina ja julkaisukelpoisena
- varmistaa laatu ja testaus
- mahdollistaa hallittu kehitys

---

## Perusperiaatteet

- `main` on aina julkaisukelpoinen – ei suoria muutoksia
- Kaikki kehitys tapahtuu omissa haaroissa
- Pull Requestien (PR) kautta koodi tarkistetaan ennen yhdistämistä
- Käytä squash merge -toimintoa: commit-historia pysyy siistinä

---

## Työnkulku vaiheittain

### 1. Aloita uusi työ haarasta

```bash
git checkout main
git pull origin main
git checkout -b kuvaava_haaranimi
```

**Esimerkkejä haaran nimistä:**
- `fix_keskinopeus_bug`
- `feat_EDA_graafi`
- `christer-ui-parannus`

---

### 2. Tee muutokset ja commitoi selkeästi

```bash
git add .
git commit -m "Korjaa lomakkeen päivämääräkentän validointi"
```

Käytä kuvaavia commit-viestejä, jotka kertovat mitä tehtiin ja miksi.

---

### 3. Pushaa oma haara etärepoon

```bash
git push -u origin kuvaava_haaranimi
```

Tämä komento:
- luo haaran etärepositorioon (jos sitä ei vielä ole)
- asettaa haaralle seurannan (upstream), joten jatkossa riittää `git push`

---

### 4. Tee Pull Request (PR)

- Tee PR GitHubissa: **oma haara → main**
- Kirjoita PR:n kuvaukseen:
  - Mitä on tehty
  - Pitääkö testata jotain erikseen

**Älä yhdistä itse** – PR tarkastetaan aina kollegan toimesta.

---

### 5. Tarkistus ja yhdistäminen

- Tiimikaveri tarkistaa ja hyväksyy PR:n
- Käytä **Squash Merge** -toimintoa
- PR yhdistetään vain, jos:
  - Koodi toimii ja on tarkistettu
  - Tarvittavat testit on tehty

---

### 6. Pidä main ajantasalla

Ennen uutta työtä tai haaran luontia:

```bash
git checkout main
git pull origin main
```

---

### 7. Siivoa vanhat haarat

Kun PR on yhdistetty:

```bash
git branch -d kuvaava_haaranimi
git push origin --delete kuvaava_haaranimi
```

---

## Pikakooste: Tilannekohtaiset komennot

| Tilanne                   | Komento                                                                  |
|---------------------------|--------------------------------------------------------------------------|
| Luo uusi haara            | `git checkout -b uusi_ominaisuus`                                        |
| Päivitä main              | `git checkout main && git pull origin main`                              |
| Tee commit                | `git add . && git commit -m "..."`                                       |
| Pushaa haara etärepoon    | `git push -u origin oma_haara`                                           |
| Tee PR                    | GitHubissa: Pull Request → main                                          |
| Tarkistus ja merge        | Tiimikaveri tarkistaa ja squash merge mainiin                            |
| Poista haara              | `git branch -d oma_haara && git push origin --delete oma_haara`          |

---

## Yhteenveto

Laadukas Git-työskentely takaa:
- Tehokkaan tiimityön
- Siistin ja hallitun koodihistorian
- Vähemmän konflikteja ja virheitä
