#!/usr/bin/env python3
"""
Fintraffic LAM History Ingest (segmenttikohtainen, esim. VT4)
=============================================================

Päivitykset:
- A-rakenne: data/staging/<segment>/lam/<YYYY>/<MM>/<DD>/
- Rate limit: sleep(0.2) jokaisen aseman noudon välissä
- Asemametadata: data/staging/stations/stations_raw*.json
- Asemat filtteröidään nimen prefixin perusteella, esim. "vt4_"

Käyttö (esimerkkejä):
    uv run src/ingestor/fintraffichistory.py \
        --segment vt4 \
        --start 2023-01-01 \
        --end 2023-01-03

    # unified entry pointin kautta:
    uv run src/ingestion/main.py \
        --segment vt4 \
        --start 2023-01-01 \
        --end 2023-01-03 \
        --types lam
"""

import argparse
import json
import requests
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Dict

# --------------------------------------------------------------------
# Polut
# --------------------------------------------------------------------
PROJECT_DIR = Path(__file__).resolve().parents[2]

# Asema-metadata kaikille segmenteille:
# data/staging/stations/stations_raw*.json
STATIONS_DIR = PROJECT_DIR / "data" / "staging" / "stations"


def get_lam_root(segment: str) -> Path:
    """
    Palauttaa segmenttikohtaisen LAM-juuren:
        data/staging/<segment>/lam
    """
    return PROJECT_DIR / "data" / "staging" / segment.lower() / "lam"


# --------------------------------------------------------------------
# Fintraffic API
# --------------------------------------------------------------------
HEADERS = {
    "Digitraffic-User": "TTM24SAI-Nilviaeiset",
    "User-Agent": "nilviaeiset-history-ingestor/0.1",
}
BASE = "https://tie.digitraffic.fi/api/tms/v1/history/raw"


# --------------------------------------------------------------------
# Load stations + segment filter
# --------------------------------------------------------------------
def load_stations(segment: str) -> List[Dict]:
    """
    Lataa asemametadata-yhteistiedostosta, ja filtteröi annetulle segmentille.

    Oletus: aseman nimi on muotoa "<segment>_Oulu_Kaakkuri_LML"
    → esim. segment = "vt4" → prefix "vt4_"
    """
    json_files = list(STATIONS_DIR.rglob("stations_raw*.json"))
    if not json_files:
        raise FileNotFoundError(f"Stations JSON not found in {STATIONS_DIR}")

    latest = max(json_files)
    raw = json.loads(latest.read_text(encoding="utf-8"))

    features = raw.get("features", [])
    filtered: List[Dict] = []

    seg = segment.lower()
    prefix = f"{seg}_"

    for f in features:
        props = f.get("properties", {})
        geom = f.get("geometry", {})
        coords = geom.get("coordinates", [])
        name = (props.get("name") or "").lower()

        if not coords or len(coords) < 2:
            continue

        # Filtteröinti tiestön mukaan nimen perusteella
        if not name.startswith(prefix):
            continue

        filtered.append(
            {
                "tmsNumber": props.get("tmsNumber"),
                "name": props.get("name"),
                "lat": coords[1],
                "lon": coords[0],
            }
        )

    print(
        f"[INFO] Loaded {len(filtered)} stations for segment '{segment}' "
        f"from metadata {latest.name}."
    )
    return filtered


# --------------------------------------------------------------------
# Fetch LAM CSV
# --------------------------------------------------------------------
def fetch_lam_csv(tms: int, year_short: int, day_num: int) -> str | None:
    url = f"{BASE}/lamraw_{tms}_{year_short}_{day_num}.csv"
    
    try:
        resp = requests.get(url, headers=HEADERS, timeout=30)
        
        # Sekä 404 että 403 tarkoittavat Digitrafficissa: "tätä dataa ei ole"
        if resp.status_code in (403, 404):
            print(f"[SKIP] {resp.status_code} – ei dataa: lamraw_{tms}_{year_short}_{day_num}.csv")
            return None
            
        resp.raise_for_status()
        return resp.text
        
    except requests.RequestException as e:
        print(f"[ERROR] Verkko-ongelma asemalla {tms}: {e}")
        raise

# --------------------------------------------------------------------
# Päivän ingestointi
# --------------------------------------------------------------------
def ingest_day(date: datetime, stations: List[Dict], segment: str) -> None:
    date_str = date.strftime("%Y-%m-%d")
    year = date.strftime("%Y")
    month = date.strftime("%m")
    day = date.strftime("%d")

    outdir = get_lam_root(segment) / year / month / day
    outdir.mkdir(parents=True, exist_ok=True)

    year_short = int(date.strftime("%y"))
    day_num = int(date.strftime("%j"))

    print(f"\n=== Ingesting {date_str} for segment {segment} ===")

    for i, st in enumerate(stations, 1):
        tms = st["tmsNumber"]
        outfile = outdir / f"lamraw_{tms}.csv"

        # 👇 UUSI: skipataan jos tiedosto on jo olemassa
        if outfile.exists():
            print(f"[{i}/{len(stations)}] SKIP {tms} ({st['name']}) – file already exists.")
            continue

        print(f"[{i}/{len(stations)}] Fetching LAM {tms} ({st['name']})…")

        csv_data = fetch_lam_csv(tms, year_short, day_num)
        if not csv_data:
            print(f"[WARN] No data for {tms} on {date_str}")
            time.sleep(0.2)
            continue

        outfile.write_text(csv_data, encoding="utf-8")
        print(f"[OK] Saved → {outfile}")

        time.sleep(0.2)



# --------------------------------------------------------------------
# Ajanjakson ingestointi
# --------------------------------------------------------------------
def ingest_range(start: str, end: str, segment: str = "vt4") -> None:
    """
    Ingestoi LAM-historian annetulle segmentille aikavälillä [start, end].
    """
    start_dt = datetime.fromisoformat(start)
    end_dt = datetime.fromisoformat(end)

    if end_dt < start_dt:
        raise ValueError("end must be >= start")

    seg = segment.lower()
    stations = load_stations(seg)

    curr = start_dt
    while curr <= end_dt:
        ingest_day(curr, stations, seg)
        curr += timedelta(days=1)

    print(f"\n[OK] All LAM history ingested for segment {seg}.")


# --------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------
def main() -> None:
    parser = argparse.ArgumentParser(description="Fintraffic LAM history ingestion")
    parser.add_argument("--start", required=True, help="YYYY-MM-DD")
    parser.add_argument("--end", required=True, help="YYYY-MM-DD")
    parser.add_argument(
        "--segment",
        default="vt4",
        help="Tie-/segmenttitunnus, esim. vt4, vt5, kt79… (default: vt4)",
    )
    args = parser.parse_args()

    ingest_range(args.start, args.end, segment=args.segment)


# --------------------------------------------------------------------
if __name__ == "__main__":
    main()
