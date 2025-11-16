#!/usr/bin/env python3
"""
Open-Meteo Historical Weather Ingestion (VT4 stations)
======================================================

Päivitykset:
- A-rakenne: data/staging/weather_history/<YYYY>/<MM>/<DD>/<tms>.json
- Rate limit (0.2s)
- Ei muita muutoksia

Käyttö:
    uv run src/ingestor/weather_history.py --start 2023-01-01 --end 2023-01-03
"""

import argparse
import json
import requests
import time
from datetime import datetime, timedelta
from pathlib import Path

# -------------------------
# Projektipolut
# -------------------------
PROJECT_DIR = Path(__file__).resolve().parents[2]

# A-rakenne: weather_history/YYYY/MM/DD/<tms>.json
STAGING_DIR  = PROJECT_DIR / "data" / "staging" / "weather_history"

STATIONS_DIR = PROJECT_DIR / "data" / "staging" / "stations"

# -------------------------
# Open-Meteo API
# -------------------------
OPEN_METEO_URL = "https://archive-api.open-meteo.com/v1/archive"

HOURLY_VARS = ",".join([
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
])

# -------------------------
# Ladataan VT4-asemat
# -------------------------
def load_vt4_stations():
    files = list(STATIONS_DIR.rglob("stations_raw*.json"))
    if not files:
        raise FileNotFoundError("Stations metadata not found.")

    latest = max(files)
    raw = json.loads(latest.read_text())

    features = raw.get("features", [])
    vt4 = []

    for f in features:
        props = f.get("properties", {})
        geom = f.get("geometry", {})
        coords = geom.get("coordinates", [])
        name = (props.get("name") or "").lower()

        if not coords or len(coords) < 2:
            continue

        if "vt4" not in name:
            continue

        vt4.append({
            "tmsNumber": props.get("tmsNumber"),
            "name": props.get("name"),
            "lat": coords[1],
            "lon": coords[0],
        })

    print(f"[INFO] Loaded {len(vt4)} VT4 stations.")
    return vt4

# -------------------------
# Fetch Open-Meteo JSON
# -------------------------
def fetch_weather(lat, lon, day_str):
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": day_str,
        "end_date": day_str,
        "hourly": HOURLY_VARS,
        "timezone": "UTC",
    }

    resp = requests.get(OPEN_METEO_URL, params=params, timeout=40)

    if resp.status_code == 400:
        return None   # No weather data for location/day

    resp.raise_for_status()
    return resp.json()

# -------------------------
# Tallennus
# -------------------------
def save_weather_json(payload, date_str, station):
    year = date_str[:4]
    month = date_str[5:7]
    day = date_str[8:10]

    outdir = STAGING_DIR / year / month / day
    outdir.mkdir(parents=True, exist_ok=True)

    outfile = outdir / f"{station['tmsNumber']}.json"

    data = {
        "tmsNumber": station["tmsNumber"],
        "name": station["name"],
        "latitude": station["lat"],
        "longitude": station["lon"],
        "date": date_str,
        "open_meteo": payload,
    }

    outfile.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    print(f"[OK] Weather saved → {outfile}")

# -------------------------
# Päivän prosessointi
# -------------------------
def ingest_day(date, stations):
    date_str = date.strftime("%Y-%m-%d")
    print(f"\n=== Weather ingest {date_str} ===")

    for i, st in enumerate(stations, 1):
        print(f"[{i}/{len(stations)}] {st['tmsNumber']} ({st['name']})")

        payload = fetch_weather(st["lat"], st["lon"], date_str)

        if not payload:
            print(f"[WARN] No weather data for station {st['tmsNumber']}")
            time.sleep(0.2)
            continue

        save_weather_json(payload, date_str, st)

        # --- RATE LIMIT ---
        time.sleep(0.2)

# -------------------------
# Hakeminen aikavälille
# -------------------------
def ingest_range(start, end):
    stations = load_vt4_stations()

    start_dt = datetime.fromisoformat(start)
    end_dt   = datetime.fromisoformat(end)

    curr = start_dt
    while curr <= end_dt:
        ingest_day(curr, stations)
        curr += timedelta(days=1)

    print("\n[OK] Open-Meteo VT4 weather history ingest DONE.")

# -------------------------
# CLI
# -------------------------
def main():
    parser = argparse.ArgumentParser(description="Open-Meteo history for VT4 LAM stations")
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    args = parser.parse_args()

    ingest_range(args.start, args.end)

if __name__ == "__main__":
    main()
