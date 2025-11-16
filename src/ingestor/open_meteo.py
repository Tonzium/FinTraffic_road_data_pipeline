#!/usr/bin/env python3
"""
Open-Meteo Historical Weather Ingestion (Sprint 1 – RAW JSON)

Tarkoitus:
----------
- Hakee säädataa Open-Meteo Archive API:sta annetulta aikaväliltä
- Ei tee mitään normalisointia tai Parquet-muunnosta
- Tallentaa koko raakavastauksen (payload) JSON-tiedostoksi
- Bronze-tason staging-hakemisto:
      data/lake/staging/open_meteo/ingestion_dt=YYYY-MM-DD/
- dbt Bronze lukee nämä JSON-tiedostot Sprintissä 2

Käyttö (uv):
-------------
uv run src/ingestor/open_meteo.py --start 2024-01-01 --end 2024-01-07
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
import requests

# -----------------------------
# Projektipolut
# -----------------------------
PROJECT_DIR = Path(__file__).resolve().parents[2]

STAGING_DIR = (
    PROJECT_DIR
    / "data"
    / "lake"
    / "staging"
    / "open_meteo"
)

# -----------------------------
# API-kokoonpano
# -----------------------------
BASE_URL = "https://archive-api.open-meteo.com/v1/archive"

HOURLY_VARS = [
    "temperature_2m",
    "relative_humidity_2m",
    "dewpoint_2m",
    "apparent_temperature",
    "precipitation",
    "rain",
    "snowfall",
    "snow_depth",
    "surface_pressure",
    "cloud_cover",
    "cloud_cover_low",
    "cloud_cover_mid",
    "cloud_cover_high",
    "shortwave_radiation",
    "direct_radiation",
    "diffuse_radiation",
    "wind_speed_10m",
    "wind_direction_10m",
    "wind_gusts_10m",
]

# -----------------------------
# Datan haku
# -----------------------------
def fetch_weather(start: str, end: str) -> dict:
    """
    Hakee historiallista säädataa Open-Meteo API:sta yhdelle pisteelle.
    Palauttaa API:n raakavastauksen sellaisenaan.
    """
    params = {
        "latitude": 60.1699,      # Helsinki
        "longitude": 24.9384,
        "start_date": start,
        "end_date": end,
        "hourly": ",".join(HOURLY_VARS),
        "timezone": "UTC",
    }

    resp = requests.get(BASE_URL, params=params, timeout=60)
    resp.raise_for_status()
    return resp.json()


# -----------------------------
# JSON tallennus
# -----------------------------
def save_raw_json(payload: dict, start: str, end: str):
    """
    Tallentaa raakavastauksen täysin muuttamattomana JSON-tiedostoksi.

    Ei muodosta dataframeja.
    Ei tee Parquet-muunnosta.
    Ei normalisointia.

    Täyttää Sprintti 1 DoD:n.
    """

    ingestion_dt = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    outdir = STAGING_DIR / f"ingestion_dt={ingestion_dt}"
    outdir.mkdir(parents=True, exist_ok=True)

    outfile = outdir / f"open_meteo_raw_{start}_{end}.json"

    # Tallennetaan ilman mitään muokkausta
    outfile.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    print(f"[OK] RAW JSON tallennettu → {outfile}")


# -----------------------------
# CLI
# -----------------------------
def main():
    parser = argparse.ArgumentParser(
        description="Open-Meteo historian raakadatain ingestointi (Sprint 1 RAW JSON)"
    )
    parser.add_argument("--start", required=True, help="Alkupäivä: YYYY-MM-DD")
    parser.add_argument("--end", required=True, help="Loppupäivä: YYYY-MM-DD")

    args = parser.parse_args()

    print(f"[INFO] Haetaan Open-Meteo data: {args.start} → {args.end}")
    payload = fetch_weather(args.start, args.end)

    save_raw_json(payload, args.start, args.end)


if __name__ == "__main__":
    main()
