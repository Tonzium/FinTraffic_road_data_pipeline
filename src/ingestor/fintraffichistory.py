#!/usr/bin/env python3
"""
Fintraffic LAM History Ingest (VT4-filtered)
============================================

Päivitykset:
- A-rakenne: data/staging/lam_history/<YYYY>/<MM>/<DD>/
- Rate limit: sleep(0.2) jokaisen aseman noudon välissä
- Ei muita muutoksia

Käyttö:
    uv run src/ingestor/fintraffichistory.py --start 2023-01-01 --end 2023-01-03
"""

import argparse
import json
import requests
import time
from datetime import datetime, timedelta
from pathlib import Path


# --------------------------------------------------------------------
# Polut
# --------------------------------------------------------------------
PROJECT_DIR = Path(__file__).resolve().parents[2]

# Rakenne A:
# lam_history/YYYY/MM/DD/lamraw_<tms>.csv
STAGING_DIR = PROJECT_DIR / "data" / "staging" / "lam_history"

STATIONS_DIR = PROJECT_DIR / "data" / "staging" / "stations"


# --------------------------------------------------------------------
# Fintraffic API
# --------------------------------------------------------------------
HEADERS = {
    "Digitraffic-User": "TTM24SAI-Nilviaeiset",
    "User-Agent": "nilviaeiset-history-ingestor/0.1",
}
BASE = "https://tie.digitraffic.fi/api/tms/v1/history/raw"


# --------------------------------------------------------------------
# Load stations + VT4 filter
# --------------------------------------------------------------------
def load_stations():
    json_files = list(STATIONS_DIR.rglob("stations_raw*.json"))
    if not json_files:
        raise FileNotFoundError("Stations JSON not found in data/staging/stations")

    latest = max(json_files)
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

    print(f"[INFO] Loaded {len(vt4)} VT4 stations from metadata.")
    return vt4


# --------------------------------------------------------------------
# Fetch LAM CSV
# --------------------------------------------------------------------
def fetch_lam_csv(tms: int, year_short: int, day_num: int) -> str | None:
    url = f"{BASE}/lamraw_{tms}_{year_short}_{day_num}.csv"
    resp = requests.get(url, headers=HEADERS, timeout=30)

    if resp.status_code == 404:
        return None

    resp.raise_for_status()
    return resp.text


# --------------------------------------------------------------------
# Päivän ingestointi
# --------------------------------------------------------------------
def ingest_day(date: datetime, stations: list[dict]):
    date_str = date.strftime("%Y-%m-%d")
    year = date.strftime("%Y")
    month = date.strftime("%m")
    day = date.strftime("%d")

    # A-rakenne: YYYY/MM/DD/
    outdir = STAGING_DIR / year / month / day
    outdir.mkdir(parents=True, exist_ok=True)

    year_short = int(date.strftime("%y"))
    day_num = int(date.strftime("%j"))

    print(f"\n=== Ingesting {date_str} ===")

    for i, st in enumerate(stations, 1):
        tms = st["tmsNumber"]
        print(f"[{i}/{len(stations)}] Fetching LAM {tms} (VT4)…")

        csv_data = fetch_lam_csv(tms, year_short, day_num)
        if not csv_data:
            print(f"[WARN] No data for {tms} on {date_str}")
            time.sleep(0.2)
            continue

        outfile = outdir / f"lamraw_{tms}.csv"
        outfile.write_text(csv_data, encoding="utf-8")

        print(f"[OK] Saved → {outfile}")

        # --- RATE LIMIT PROTECTION ---
        time.sleep(0.2)


# --------------------------------------------------------------------
# Ajanjakson ingestointi
# --------------------------------------------------------------------
def ingest_range(start: str, end: str):
    start_dt = datetime.fromisoformat(start)
    end_dt   = datetime.fromisoformat(end)

    stations = load_stations()

    curr = start_dt
    while curr <= end_dt:
        ingest_day(curr, stations)
        curr += timedelta(days=1)

    print("\n[OK] All VT4 LAM history ingested.")


# --------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------
def main():
    parser = argparse.ArgumentParser(description="Fintraffic VT4 LAM history ingestion")
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    args = parser.parse_args()

    ingest_range(args.start, args.end)


# --------------------------------------------------------------------
if __name__ == "__main__":
    main()
