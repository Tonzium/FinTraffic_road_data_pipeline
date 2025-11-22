#!/usr/bin/env python3
"""
Suomen lakisääteisten vapaapäivien (Public Holidays) ingestointi Nager.Date -rajapinnasta.

Tämä moduuli tarjoaa komentoriviltä ajettavan työkalun, jonka avulla voidaan
ladata Suomen yleiset juhlapäivät Nager.Date -rajapinnasta ja tallentaa ne
yhteen JSON-tiedostoon valituilta vuosilta.

Datalähde
---------
Data haetaan osoitteesta:
    https://date.nager.at/swagger/index.html

Käytetään rajapintaa:
    /api/v3/PublicHolidays/{year}/{countryCode}

Tässä työkalussa maatunnus on kiinteästi "FI" (Suomi).
Ei tarvita muita maita, koska kaikki muu data on myös vain suomessa.

Käyttö
------
Ajaminen `uv`:n kautta:

    uv run src/ingestor/holidays.py --start 2020 --end 2025

Komento:

1. Hakee kaikki pyhäpäivät vuosilta väliltä [start, end], esim. 2020 - 2025.
2. Yhdistää kaikki tulokset yhdeksi listaksi.
3. Tallentaa listan UTF-8-koodattuun JSON-tiedostoon:

    data/bronze/holidays/holidays_<start>_<end>.json

Esimerkkirivi JSON-tiedostossa
------------------------------
    {
      "date": "2025-01-01",
      "localName": "Uudenvuodenpäivä",
      "name": "New Year's Day",
      "countryCode": "FI",
      "fixed": false,
      "global": true,
      "counties": null,
      "launchYear": null,
      "types": [
        "Public"
      ]
    }

Tarkoitus
---------
Skripti on tarkoitettu käytettäväksi osana data-ingestointiputkea
(“bronze”-kerros). Tulostiedosto voidaan myöhemmin lukea DuckDB:hen,
dbt-malleihin tai muihin jatkokäsittelyvaiheisiin.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import List

import requests


#: Nager.Date -rajapinnan perus-URL.
BASE_URL = "https://date.nager.at/api/v3/PublicHolidays"

#: Kohdekansio, johon jokaisen vuoden tiedosto tallennetaan.
OUTPUT_DIR = Path("data/staging/holiday")


def fetch_holidays_for_year(year: int, country: str = "FI") -> List[dict]:
    """
    Hakee annetun vuoden lakisääteiset pyhäpäivät Nager.Date -rajapinnasta.

    Parametrit
    ----------
    year : int
        Kalenterivuosi, jolta pyhäpäivät haetaan (esim. 2025).
    country : str, oletus "FI"

    Palauttaa
    ---------
    list of dict
        Lista API:n palauttamia olioita. Jokainen olio sisältää tyypillisesti:
            - "date"
            - "localName"
            - "name"
            - "countryCode"
            - "fixed"
            - "global"
            - "counties"
            - "launchYear"
            - "types"

        Jos haku epäonnistuu, palautetaan tyhjä lista.

    """
    url = f"{BASE_URL}/{year}/{country}"
    print(f"[INFO] Haetaan vuoden {year} pyhäpäivät...")

    try:
        resp = requests.get(url, timeout=30)
        resp.raise_for_status()
    except Exception as e:
        print(f"[ERROR] Vuoden {year} pyhäpäivien haku epäonnistui: {e}")
        return []

    try:
        return resp.json()
    except ValueError:
        print(f"[ERROR] JSON-muunnos epäonnistui vuodelle {year}")
        return []


def save_year_to_json(year: int, data: List[dict]) -> None:
    """
    Tallentaa yhden vuoden pyhäpäivät omaan JSON-tiedostoonsa.

    Tiedosto: data/staging/holiday/<year>.json

    Parametrit
    ----------
    year : int
        Vuosi, jota tiedosto koskee.
    data : list of dict
        Pyhäpäivät JSON-muodossa.
    """
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    out_file = OUTPUT_DIR / f"{year}.json"

    with out_file.open("w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

    print(f"[INFO] Tallennettu {len(data)} pyhäpäivää tiedostoon {out_file}")


def main() -> None:
    """
    Komentorivityökalun pääfunktio.

    Tämä funktio:
    1. Parsii --start ja --end parametrit.
    2. Varmistaa, että start <= end.
    3. Iteroi vuosivälin yli.
    4. Hakee jokaisen vuoden pyhäpäivät.
    5. Tallentaa jokaisen vuoden omaan JSON-tiedostoon.
    """
    parser = argparse.ArgumentParser(
        description="Lataa Suomen yleiset pyhäpäivät vuosittain omiin tiedostoihin."
    )
    parser.add_argument("--start", required=True, type=int, help="Alkuvuosi")
    parser.add_argument("--end", required=True, type=int, help="Loppuvuosi")

    args = parser.parse_args()
    start, end = args.start, args.end

    if start > end:
        print("[ERROR] Alkuvuosi ei voi olla suurempi kuin loppuvuosi.")
        sys.exit(1)

    for year in range(start, end + 1):
        holidays = fetch_holidays_for_year(year)
        save_year_to_json(year, holidays)


if __name__ == "__main__":
    main()