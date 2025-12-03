#!/usr/bin/env python3
"""
Open-Meteo Historical Weather Ingestion (segmentoidut TMS-asemat)
=================================================================

Tämä skripti hakee tuntitasoisen säädatan yhdelle segmentille
(esim. VT4:n varrella olevat TMS-asemat).

Muoto tallennukselle:

    data/staging/<segment>/weather/<YYYY>/<MM>/<DD>/<tms>.json

JSON sisältää:

    {
        "tmsNumber": ...,
        "name": ...,
        "latitude": ...,
        "longitude": ...,
        "date": "YYYY-MM-DD",
        "open_meteo": { ... Open-Meteo API:n vastauksen alijoukko tälle päivälle ... }
    }

Asemametadata:
- yhteinen stations-tiedosto: data/staging/stations/stations_raw*.json
- asemat filtteröidään nimen prefixin perusteella, esim. "vt4_"

Käyttö:
    uv run src/ingestor/weather_history1.py \
        --segment vt4 \
        --start 2023-01-01 \
        --end 2023-12-31

    # unified entry pointin kautta:
    uv run src/ingestion/main.py \
        --segment vt4 \
        --start 2023-01-01 \
        --end 2023-12-31 \
        --types weather
"""

import argparse
import json
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Optional

import requests

# -------------------------
# Projektipolut
# -------------------------
PROJECT_DIR = Path(__file__).resolve().parents[2]

# Yhteinen asemametadata:
# data/staging/stations/stations_raw*.json
STATIONS_DIR = PROJECT_DIR / "data" / "staging" / "stations"


def get_weather_root(segment: str) -> Path:
    """
    Palauttaa segmenttikohtaisen weather-juuren:
        data/staging/<segment>/weather
    """
    return PROJECT_DIR / "data" / "staging" / segment.lower() / "weather"


# -------------------------
# Open-Meteo API
# -------------------------
OPEN_METEO_URL = "https://archive-api.open-meteo.com/v1/archive"

HOURLY_VARS = ",".join(
    [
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
)

# -------------------------
# Station metadata
# -------------------------
def load_segment_stations(segment: str) -> List[Dict]:
    """
    Lataa yhteisestä stations-tiedostosta aseman, ja filtteröi annetulle segmentille.

    Oletus: aseman nimi on muotoa "<segment>_Oulu_Kaakkuri_LML"
    → esim. segment = "vt4" → prefix "vt4_"
    """
    files = list(STATIONS_DIR.rglob("stations_raw*.json"))
    if not files:
        raise FileNotFoundError(
            f"Stations metadata not found in {STATIONS_DIR}. "
            "Expected file like stations_raw*.json"
        )

    latest = max(files)
    raw = json.loads(latest.read_text(encoding="utf-8"))

    features = raw.get("features", [])
    stations: List[Dict] = []

    seg = segment.lower()
    prefix = f"{seg}_"

    for f in features:
        props = f.get("properties", {})
        geom = f.get("geometry", {})
        coords = geom.get("coordinates", [])
        name = (props.get("name") or "").lower()

        if not coords or len(coords) < 2:
            continue

        if not name.startswith(prefix):
            continue

        stations.append(
            {
                "tmsNumber": props.get("tmsNumber"),
                "name": props.get("name"),
                "lat": coords[1],
                "lon": coords[0],
            }
        )

    print(
        f"[INFO] Loaded {len(stations)} stations for segment '{segment}' "
        f"from {latest.name}."
    )
    return stations


# -------------------------
# Open-Meteo fetch (koko aikaväli kerralla)
# -------------------------
def fetch_weather_range(
    lat: float,
    lon: float,
    start_date: str,
    end_date: str,
    max_retries: int = 5,
) -> Optional[dict]:
    """
    Hakee Open-Meteon historiallisen sään yhdelle asemalle
    aikaväliltä [start_date, end_date].

    Palauttaa koko vastauksen JSONina (tai None jos 400 Bad Request
    tarkoittaa 'ei dataa').
    """
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": start_date,
        "end_date": end_date,
        "hourly": HOURLY_VARS,
        "timezone": "UTC",
    }

    backoff = 5  # sekuntia
    for attempt in range(1, max_retries + 1):
        resp = requests.get(OPEN_METEO_URL, params=params, timeout=60)

        # Ei-data -tilanne (esim. piste meressä tms.)
        if resp.status_code == 400:
            print(
                f"[WARN] 400 Bad Request for lat={lat}, lon={lon}, "
                f"{start_date}..{end_date} (no data)."
            )
            return None

        # Liikaa pyyntöjä
        if resp.status_code == 429:
            retry_after_hdr = resp.headers.get("Retry-After")
            try:
                retry_after = int(retry_after_hdr) if retry_after_hdr else backoff
            except ValueError:
                retry_after = backoff

            print(
                f"[WARN] 429 Too Many Requests lat={lat}, lon={lon}, "
                f"{start_date}..{end_date} → sleeping {retry_after}s "
                f"(attempt {attempt}/{max_retries})"
            )
            time.sleep(retry_after)
            backoff *= 2
            continue

        # Tilapäiset virheet (5xx) - yritetään uudelleen
        if 500 <= resp.status_code < 600:
            print(
                f"[WARN] {resp.status_code} server error from Open-Meteo "
                f"lat={lat}, lon={lon}, {start_date}..{end_date} "
                f"→ sleeping {backoff}s (attempt {attempt}/{max_retries})"
            )
            time.sleep(backoff)
            backoff *= 2
            continue

        # Muut virheet nostetaan
        resp.raise_for_status()
        return resp.json()

    print(
        f"[ERROR] Failed to fetch Open-Meteo data for lat={lat}, lon={lon}, "
        f"{start_date}..{end_date} after {max_retries} attempts."
    )
    return None


# -------------------------
# Pilkotaan Open-Meteo-vastaus päivittäin
# -------------------------
def split_open_meteo_by_day(payload: dict) -> Dict[str, dict]:
    """
    Ottaa Open-Meteon JSONin, ja palauttaa dictin:
        { "YYYY-MM-DD": daily_payload, ... }

    daily_payload sisältää saman rakenteen kuin alkuperäinen,
    mutta hourly-taulukot rajattuna kyseisen päivän tunteihin.
    """
    hourly = payload.get("hourly")
    if not hourly:
        return {}

    times = hourly.get("time")
    if not times:
        return {}

    # Ryhmitellään indeksit päivittäin
    indices_per_day: Dict[str, List[int]] = {}
    for idx, t in enumerate(times):
        # Muoto on "YYYY-MM-DDTHH:MM"
        day_str = t[:10]
        indices_per_day.setdefault(day_str, []).append(idx)

    # Rakennetaan uusi payload per päivä
    daily_payloads: Dict[str, dict] = {}
    for day_str, idxs in indices_per_day.items():
        # Perustiedot (metadata) kopioidaan sellaisenaan
        base = {k: v for k, v in payload.items() if k != "hourly"}

        # Hourly-sarjat pilkotaan indeksilistan mukaan
        daily_hourly = {}
        for var_name, values in hourly.items():
            if not isinstance(values, list):
                # Varotoimenpide, jos joskus tulee muuta kuin lista
                daily_hourly[var_name] = values
            else:
                daily_hourly[var_name] = [values[i] for i in idxs]

        base["hourly"] = daily_hourly
        daily_payloads[day_str] = base

    return daily_payloads


# -------------------------
# Tallennus
# -------------------------
def save_weather_json(
    daily_payload: dict,
    date_str: str,
    station: dict,
    segment: str,
) -> None:
    """Tallentaa yhden päivän säädatan tiedostoon segmenttikohtaisella rakenteella."""
    year = date_str[:4]
    month = date_str[5:7]
    day = date_str[8:10]

    outdir = get_weather_root(segment) / year / month / day
    outdir.mkdir(parents=True, exist_ok=True)

    outfile = outdir / f"{station['tmsNumber']}.json"

    wrapper = {
        "tmsNumber": station["tmsNumber"],
        "name": station["name"],
        "latitude": station["lat"],
        "longitude": station["lon"],
        "date": date_str,
        "open_meteo": daily_payload,
    }

    outfile.write_text(json.dumps(wrapper, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[OK] Weather saved → {outfile}")


# -------------------------
# Aikavälin prosessointi asema kerrallaan
# -------------------------
def ingest_range(start: str, end: str, segment: str = "vt4") -> None:
    """Hakee säädatan kaikille segmentin asemille aikaväliltä [start, end]."""
    seg = segment.lower()
    stations = load_segment_stations(seg)

    start_dt = datetime.fromisoformat(start).date()
    end_dt = datetime.fromisoformat(end).date()
    if end_dt < start_dt:
        raise ValueError("end must be >= start")

    print(
        f"[INFO] Ingesting Open-Meteo weather for segment '{seg}' "
        f"{start_dt}..{end_dt} ({len(stations)} stations)"
    )

    for idx, st in enumerate(stations, start=1):
        tms = st["tmsNumber"]
        print(
            f"\n=== Station {idx}/{len(stations)}: {tms} ({st['name']}) "
            f"lat={st['lat']}, lon={st['lon']} ==="
        )

        # Selvitetään, miltä päiviltä tiedosto puuttuu
        missing_dates: List[datetime] = []
        curr = start_dt
        while curr <= end_dt:
            date_str = curr.isoformat()
            year = date_str[:4]
            month = date_str[5:7]
            day = date_str[8:10]
            outfile = get_weather_root(seg) / year / month / day / f"{tms}.json"
            if not outfile.exists():
                missing_dates.append(curr)
            curr += timedelta(days=1)

        if not missing_dates:
            print("[SKIP] All days already present for this station.")
            continue

        # Voidaan rajoittaa hakua vain puuttuvien min/max-päivien väliin
        miss_start = min(missing_dates)
        miss_end = max(missing_dates)
        miss_start_str = miss_start.isoformat()
        miss_end_str = miss_end.isoformat()

        print(
            f"[INFO] Missing {len(missing_dates)} day(s) "
            f"between {miss_start_str} and {miss_end_str} → fetching..."
        )

        payload = fetch_weather_range(
            st["lat"],
            st["lon"],
            miss_start_str,
            miss_end_str,
        )
        if payload is None:
            print(
                f"[WARN] No payload from Open-Meteo for station {tms} "
                f"{miss_start_str}..{miss_end_str}"
            )
            # Ei dataa tälle asemalle tällä välillä
            continue

        daily_payloads = split_open_meteo_by_day(payload)
        if not daily_payloads:
            print(
                f"[WARN] No hourly data in Open-Meteo response for station {tms} "
                f"{miss_start_str}..{miss_end_str}"
            )
            continue

        # Tallennetaan vain puuttuvat päivät (jos palvelu palautti ne)
        for d in missing_dates:
            date_str = d.isoformat()
            if date_str not in daily_payloads:
                print(
                    f"[WARN] Open-Meteo response had no data for station {tms} "
                    f"on {date_str}"
                )
                continue
            save_weather_json(daily_payloads[date_str], date_str, st, seg)

        # Kevyt tauko asemien välillä
        time.sleep(0.3)

    print(f"\n[OK] Open-Meteo weather history ingest DONE for segment '{seg}'.")


# -------------------------
# CLI
# -------------------------
def main() -> None:
    parser = argparse.ArgumentParser(
        description="Open-Meteo historical weather for TMS stations by segment"
    )
    parser.add_argument("--start", required=True, help="YYYY-MM-DD")
    parser.add_argument("--end", required=True, help="YYYY-MM-DD")
    parser.add_argument(
        "--segment",
        default="vt4",
        help="Tie-/segmenttitunnus, esim. vt4, vt5, kt79… (default: vt4)",
    )
    args = parser.parse_args()

    ingest_range(args.start, args.end, segment=args.segment)


if __name__ == "__main__":
    main()
