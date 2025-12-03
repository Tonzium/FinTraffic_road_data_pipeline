#!/usr/bin/env python3
"""
Open-Meteo Weather Forecast Ingestion (segmentoidut TMS-asemat)
==============================================================

Tämä skripti hakee tuntitasoisen SÄÄENNUSTEEN yhdelle segmentille
(esim. VT4:n varrella olevat LAM-asemat) Open-Meteo-rajapinnan
forecast-endpointista.

Muoto tallennukselle:

    data/staging/<segment>/forecast/<YYYY>/<MM>/<DD>/<tms>.json

Missä YYYY-MM-DD on ennustepäivä (esim. huomiselle ennustetut
tuntiarvot menevät YYYY-MM-DD = huomisen päivämäärä).

JSON sisältää:

    {
        "tmsNumber": ...,
        "name": ...,
        "latitude": ...,
        "longitude": ...,
        "date": "YYYY-MM-DD",   # ennustepäivä
        "open_meteo": { ... Open-Meteo API:n vastauksen alijoukko tälle päivälle ... }
    }

Asemametadata:
- yhteinen stations-tiedosto: data/staging/stations/stations_raw*.json
- asemat filtteröidään nimen prefixin perusteella, esim. "vt4_"

Käyttö:
    # 7 vrk ennuste VT4-asemille
    uv run src/ingestor/weather_forecast.py --segment vt4 --days 7

    # 3 vrk ennuste VT5-asemille
    uv run src/ingestor/weather_forecast.py --segment vt5 --days 3
"""

import argparse
import json
import time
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


def get_forecast_root(segment: str) -> Path:
    """
    Palauttaa segmenttikohtaisen forecast-juuren:
        data/staging/<segment>/forecast
    """
    return PROJECT_DIR / "data" / "staging" / segment.lower() / "forecast"


# -------------------------
# Open-Meteo API (FORECAST)
# -------------------------
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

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
    Lataa yhteisestä stations-tiedostosta asemat ja filtteröi annetulle segmentille.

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
# Open-Meteo forecast fetch
# -------------------------
def fetch_weather_forecast(
    lat: float,
    lon: float,
    days: int,
    max_retries: int = 5,
) -> Optional[dict]:
    """
    Hakee Open-Meteon SÄÄENNUSTEEN yhdelle asemalle.

    Käyttää forecast-endpointia ja parametriä `forecast_days=days`.
    Palauttaa koko vastauksen JSONina (tai None, jos 400 Bad Request
    kertoo ettei dataa ole tällaiselle pisteelle).
    """
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": HOURLY_VARS,
        "forecast_days": days,
        "timezone": "UTC",
    }

    backoff = 5  # sekuntia
    for attempt in range(1, max_retries + 1):
        resp = requests.get(OPEN_METEO_URL, params=params, timeout=60)

        # Ei-data -tilanne tms.
        if resp.status_code == 400:
            print(
                f"[WARN] 400 Bad Request for lat={lat}, lon={lon}, "
                f"forecast_days={days} (no data)."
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
                f"forecast_days={days} → sleeping {retry_after}s "
                f"(attempt {attempt}/{max_retries})"
            )
            time.sleep(retry_after)
            backoff *= 2
            continue

        # Tilapäiset virheet (5xx) - yritetään uudelleen
        if 500 <= resp.status_code < 600:
            print(
                f"[WARN] {resp.status_code} server error from Open-Meteo "
                f"lat={lat}, lon={lon}, forecast_days={days} "
                f"→ sleeping {backoff}s (attempt {attempt}/{max_retries})"
            )
            time.sleep(backoff)
            backoff *= 2
            continue

        # Muut virheet nostetaan
        resp.raise_for_status()
        return resp.json()

    print(
        f"[ERROR] Failed to fetch Open-Meteo forecast for lat={lat}, lon={lon}, "
        f"forecast_days={days} after {max_retries} attempts."
    )
    return None


# -------------------------
# Pilkotaan Open-Meteo-vastaus päivittäin (uudelleenkäyttö)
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

    indices_per_day: Dict[str, List[int]] = {}
    for idx, t in enumerate(times):
        # Muoto on "YYYY-MM-DDTHH:MM"
        day_str = t[:10]
        indices_per_day.setdefault(day_str, []).append(idx)

    daily_payloads: Dict[str, dict] = {}
    for day_str, idxs in indices_per_day.items():
        base = {k: v for k, v in payload.items() if k != "hourly"}

        daily_hourly = {}
        for var_name, values in hourly.items():
            if not isinstance(values, list):
                daily_hourly[var_name] = values
            else:
                daily_hourly[var_name] = [values[i] for i in idxs]

        base["hourly"] = daily_hourly
        daily_payloads[day_str] = base

    return daily_payloads


# -------------------------
# Tallennus
# -------------------------
def save_forecast_json(
    daily_payload: dict,
    date_str: str,
    station: dict,
    segment: str,
) -> None:
    """
    Tallentaa yhden päivän ENNUSTEEN tiedostoon segmenttikohtaisella rakenteella.

    Rakenne:
        data/staging/<segment>/forecast/YYYY/MM/DD/<tms>.json
    """
    year = date_str[:4]
    month = date_str[5:7]
    day = date_str[8:10]

    outdir = get_forecast_root(segment) / year / month / day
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
    print(f"[OK] Forecast saved → {outfile}")


# -------------------------
# Prosessointi asema kerrallaan
# -------------------------
def ingest_forecast(segment: str = "vt4", days: int = 7) -> None:
    """
    Hakee sääennusteen kaikille segmentin asemille.

    Parametrit:
        segment : str
            Tiestösegmentti (esim. "vt4").
        days : int
            Montako päivää ennustetta haetaan (1–16, Open-Meteon rajoissa).
    """
    if days < 1 or days > 16:
        raise ValueError("days must be between 1 and 16")

    seg = segment.lower()
    stations = load_segment_stations(seg)

    print(
        f"[INFO] Ingesting Open-Meteo FORECAST for segment '{seg}' "
        f"(days={days}, {len(stations)} stations)"
    )

    for idx, st in enumerate(stations, start=1):
        tms = st["tmsNumber"]
        print(
            f"\n=== Station {idx}/{len(stations)}: {tms} ({st['name']}) "
            f"lat={st['lat']}, lon={st['lon']} ==="
        )

        payload = fetch_weather_forecast(
            st["lat"],
            st["lon"],
            days=days,
        )
        if payload is None:
            print(
                f"[WARN] No forecast payload from Open-Meteo for station {tms}"
            )
            continue

        daily_payloads = split_open_meteo_by_day(payload)
        if not daily_payloads:
            print(
                f"[WARN] No hourly data in Open-Meteo FORECAST response for station {tms}"
            )
            continue

        # Tallennetaan kaikki päivät, jotka Open-Meteo ennustaa
        for date_str, daily_payload in sorted(daily_payloads.items()):
            save_forecast_json(daily_payload, date_str, st, seg)

        # Kevyt tauko asemien välillä
        time.sleep(0.3)

    print(f"\n[OK] Open-Meteo weather FORECAST ingest DONE for segment '{seg}'.")


# -------------------------
# CLI
# -------------------------
def main() -> None:
    parser = argparse.ArgumentParser(
        description="Open-Meteo weather FORECAST for TMS stations by segment"
    )
    parser.add_argument(
        "--segment",
        default="vt4",
        help="Tie-/segmenttitunnus, esim. vt4, vt5, kt79… (default: vt4)",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=7,
        help="Päivien lukumäärä ennusteessa (1–16, default: 7)",
    )
    args = parser.parse_args()

    ingest_forecast(segment=args.segment, days=args.days)


if __name__ == "__main__":
    main()
