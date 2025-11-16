#!/usr/bin/env python3
"""
Fintraffic ingestion tool (Sprint 1 MVP)
=======================================

Tämä skripti hakee Fintrafficin tiepuolen avoimet datat:

    1) LAM-liikenneasemat (liikennemäärät, nopeudet, ajoneuvoluokat)
        endpoint: /tms/v1/stations/data

    2) Tiesääasemat (lämpötila, kitka, olosuhteet)
        endpoint: /weather/v1/stations

    3) LAM-asemien metadata (sijainti, tmsNumber, nimi)
        endpoint: /tms/v1/stations

Skripti tallentaa *kaikki vastaukset raakana* JSON-tiedostoiksi Staging-kerrokseen:

    data/staging/lam/<YYYY-MM-DD>/lam_raw.json
    data/staging/roadweather/<YYYY-MM-DD>/roadweather_raw.json
    data/staging/stations/<YYYY-MM-DD>/stations_raw.json

Sprint 1 DoD:
-------------
- ingestion tuottaa raakadata staging-kerrokseen
- uv-projekti toimii
- README sisältää käynnistyskomennot

Käyttö:
-------
uv run src/ingestor/fintraffic.py
"""

import json
import requests
from datetime import datetime, timezone
from pathlib import Path


# --------------------------------------------------------------------
# Polut ja projektirakenne
# --------------------------------------------------------------------
PROJECT_DIR = Path(__file__).resolve().parents[2]

# Staging-kerroksen polku
STAGING_DIR = PROJECT_DIR / "data" / "staging"


# --------------------------------------------------------------------
# HTTP-headerit Fintraffic API:n vaatimiin kenttiin
# --------------------------------------------------------------------
HEADERS = {
    "Digitraffic-User": "TTM24SAI-Nilviaeiset",   # pakollinen
    "User-Agent": "nilviaeiset-fintraffic-ingestor/0.1"
}

# Tiepuolen API-base
BASE_URL = "https://tie.digitraffic.fi/api"


# --------------------------------------------------------------------
# Utility: API-pyyntö wrapperina
# --------------------------------------------------------------------
def fetch_json(path: str):
    """
    Suorittaa GET-pyynnön Fintraffic API:iin ja palauttaa JSONin.
    Nostaa HTTPErrorin, jos status != 200.
    """
    url = BASE_URL.rstrip("/") + "/" + path.lstrip("/")
    resp = requests.get(url, headers=HEADERS, timeout=60)
    resp.raise_for_status()
    return resp.json()


# --------------------------------------------------------------------
# Utility: raakadatantallennus Stagingiin
# --------------------------------------------------------------------
def save_raw_json(data, resource: str, name: str):
    """
    Tallentaa JSON-datan staging-kerrokseen päiväkohtaisen hakemiston alle.

    Esim:
        save_raw_json(lam_data, "lam", "lam_raw")
        → data/staging/lam/2025-11-16/lam_raw.json
    """
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    outdir = STAGING_DIR / resource / today
    outdir.mkdir(parents=True, exist_ok=True)

    outfile = outdir / f"{name}.json"
    with outfile.open("w", encoding="utf-8") as f:
        json.dump(data, f)

    print(f"[OK] kirjoitettu → {outfile}")


# --------------------------------------------------------------------
# Päälogiikka (Sprint 1)
# --------------------------------------------------------------------
def main():
    """
    MVP: Hakee LAM-data, tiesäädata ja LAM-asemien metadata.
    Kaikki tallennetaan raakana stagingiin Sprint 1:n DoD:n mukaisesti.
    """

    # --- LAM-mittausdata ---
    print("Haetaan LAM-dataa…")
    lam = fetch_json("/tms/v1/stations/data")
    save_raw_json(lam, "lam", "lam_raw")

    # --- Tiesäädata ---
    print("Haetaan tiesäädataa…")
    roadweather = fetch_json("/weather/v1/stations")
    save_raw_json(roadweather, "roadweather", "roadweather_raw")

    # --- LAM-asemien metadata ---
    print("Haetaan LAM-asemien metadataa…")
    stations = fetch_json("/tms/v1/stations")
    save_raw_json(stations, "stations", "stations_raw")

    print("\n[OK] Fintraffic ingestion (Sprint 1) suoritettu onnistuneesti.")


# --------------------------------------------------------------------
# Entrypoint
# --------------------------------------------------------------------
if __name__ == "__main__":
    main()
