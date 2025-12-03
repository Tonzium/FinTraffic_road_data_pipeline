#!/usr/bin/env python3
"""
Fintraffic stations ingestion tool
==================================

Hakee Fintrafficin LAM-asemien metadataa endpointista:

    /tms/v1/stations

Tallennus:
    data/staging/stations/stations_raw.json

Uudet ominaisuudet:
-------------------
- Asemadata haetaan vain, jos sitä ei jo ole tallennettuna.
- Jos tiedosto on olemassa, ingestori SKIPPAA automaattisesti.
- Säilyttää mahdollisuuden ajaa skripti suoraan (standalone mode).

Käyttö:
-------
uv run src/ingestor/fintraffic.py

"""

import json
import requests
from datetime import datetime, timezone
from pathlib import Path


# --------------------------------------------------------------------
# Projektipolut
# --------------------------------------------------------------------
PROJECT_DIR = Path(__file__).resolve().parents[2]
STAGING_DIR = PROJECT_DIR / "data" / "staging"

# stations-tiedoston polku
STATIONS_DIR = STAGING_DIR / "stations"
STATIONS_FILE = STATIONS_DIR / "stations_raw.json"


# --------------------------------------------------------------------
# Fintraffic API
# --------------------------------------------------------------------
HEADERS = {
    "Digitraffic-User": "TTM24SAI-Nilviaeiset",
    "User-Agent": "nilviaeiset-stations-ingestor/0.1"
}

BASE_URL = "https://tie.digitraffic.fi/api"


def fetch_json(path: str):
    """
    GET JSON Fintraffic API:sta.
    """
    url = BASE_URL.rstrip("/") + "/" + path.lstrip("/")
    resp = requests.get(url, headers=HEADERS, timeout=60)
    resp.raise_for_status()
    return resp.json()


# --------------------------------------------------------------------
# Tallennus
# --------------------------------------------------------------------
def save_stations_json(data):
    """
    Tallentaa asemadatan:
        data/staging/stations/stations_raw.json
    """
    STATIONS_DIR.mkdir(parents=True, exist_ok=True)

    with STATIONS_FILE.open("w", encoding="utf-8") as f:
        json.dump(data, f)

    print(f"[OK] Stations saved → {STATIONS_FILE}")


# --------------------------------------------------------------------
# Ingest-main
# --------------------------------------------------------------------
def main():
    """
    Hakee asemien metadataa vain jos sitä ei ole jo tallennettuna.
    """
    # --- UUSI: tarkistus etukäteen ---
    if STATIONS_FILE.exists():
        print(f"[SKIP] stations_raw.json on jo olemassa → {STATIONS_FILE}")
        return

    print("[INFO] Hakee Fintraffic LAM-asemien metadataa…")

    stations = fetch_json("/tms/v1/stations")

    save_stations_json(stations)

    print("\n[OK] Stations-ingest suoritettu.")


# --------------------------------------------------------------------
# Entrypoint
# --------------------------------------------------------------------
if __name__ == "__main__":
    main()
