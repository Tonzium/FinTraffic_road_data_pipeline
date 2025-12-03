#!/usr/bin/env python3
"""
Unified ingestion entry point
=============================

Tämä skripti toimii keskitettynä orkestrointipisteenä kaikille ingestion-
prosesseille. Sen avulla käyttäjä voi:

    - valita, mitä datatyyppejä haetaan:
        * LAM-historia (lam)
        * sää-historia (weather)
        * sääennuste (forecast)
        * pyhäpäivät (holidays)
    - määrittää segmentin (esim. vt4, vt5, kt79)
    - antaa aikavälin (start–end) historiadatalle
    - määrittää ennusteen pituuden (forecast-days)
    - määrittää pyhäpäivien vuosivälin (holiday-start-year / holiday-end-year)
    - varmistaa automaattisesti, että asemadata (stations) on saatavilla

Skripti huolehtii seuraavasta:

    1. Varmistaa, että stations_raw.json on olemassa.
       Jos ei ole → se haetaan automaattisesti.

    2. Suorittaa halutut ingest-komponentit annettuun segmenttiin.

Käyttöesimerkkejä:

    # Kaikki historiadatat VT4:lle
    uv run src/ingestor/main.py \
        --segment vt4 \
        --start 2023-01-01 \
        --end 2023-01-03 \
        --types lam weather

    # Vain LAM-historia
    uv run src/ingestor/main.py \
        --segment vt4 \
        --start 2023-01-01 \
        --end 2023-01-03 \
        --types lam

    # Vain sää-historia
    uv run src/ingestorn/main.py \
        --segment vt4 \
        --start 2023-01-01 \
        --end 2023-01-03 \
        --types weather

    # Vain sääennuste (start/end ei käytetä forecastille)
    uv run src/ingestor/main.py \
        --segment vt4 \
        --types forecast \
        --forecast-days 7

    # Historiat + ennuste
    uv run src/ingestor/main.py \
        --segment vt4 \
        --start 2023-01-01 \
        --end 2023-12-31 \
        --types lam weather forecast \
        --forecast-days 5

    # Vain pyhäpäivät erillisellä vuosivälillä
    uv run src/ingestor/main.py \
        --segment vt4 \
        --types holidays \
        --holiday-start-year 2020 \
        --holiday-end-year 2025

    # Historiat + pyhäpäivät (pyhät käyttävät start/end-vuosia)
    uv run src/ingestor/main.py \
        --segment vt4 \
        --start 2023-01-01 \
        --end 2025-12-31 \
        --types lam weather holidays


    # Kaikki kerralla
    uv run src/ingestor/main.py \
        --segment vt4 \
        --start 2023-01-01 \
        --end 2023-12-31 \
        --types lam weather forecast holidays \
        --forecast-days 5 \
        --holiday-start-year 2020 \
        --holiday-end-year 2025

     
"""

import argparse
from pathlib import Path
from typing import List

from fintraffichistory import ingest_range as ingest_lam_history
from weather_history1 import ingest_range as ingest_weather_history
from fintrafficstations import main as ingest_stations
from weather_forecast import ingest_forecast
from holidays import ingest_holidays


SUPPORTED_TYPES = {"lam", "weather", "forecast", "holidays"}

PROJECT_DIR = Path(__file__).resolve().parents[2]
STATIONS_FILE = PROJECT_DIR / "data" / "staging" / "stations" / "stations_raw.json"


def ensure_stations_metadata() -> None:
    """
    Varmistaa, että stations_raw.json on saatavilla ennen ingestionia.

    Tämä funktio tarkistaa, onko asemien metadata jo tallennettuna staging-
    kerrokseen. Asemadataa tarvitaan, jotta segmenttipohjainen asemien
    suodatus (esim. vain vt4_-alkuiset asemat) voidaan suorittaa LAM- ja
    sääingestoreissa.

    Jos tiedosto puuttuu:
        → kutsutaan fintrafficstations.py -skriptin `main()`-funktiota
          hakemaan asemadata Digitrafficistä.

    Jos tiedosto on jo olemassa:
        → ingestion jatkuu ilman latausta.
    """
    if STATIONS_FILE.exists():
        print("[OK] stations_raw.json löytyi – ei tarvetta hakea.")
        return

    print("[INFO] stations_raw.json puuttuu – haetaan asemadata ensin…")
    ingest_stations()  # kutsuu fintrafficstations.py:n main-funktion
    print("[OK] Asemadata ladattu.\n")


def parse_args() -> argparse.Namespace:
    """
    Parsii komentoriviparametrit ingestionia varten.

    Palauttaa argparse.Namespace-olion, joka sisältää:

        segment : str
            Tie-/segmenttitunnus, esim. 'vt4', 'vt5', 'kt79'.

        start : str | None
            Alkupäivä muodossa YYYY-MM-DD (historiadatalle).

        end : str | None
            Loppupäivä muodossa YYYY-MM-DD (historiadatalle).

        types : list[str]
            Lista valituista ingestoreista ('lam', 'weather', 'forecast', 'holidays').

        forecast_days : int
            Montako päivää ennustetta haetaan (1–16).

        holiday_start_year, holiday_end_year : int | None
            Vuosiväli pyhäpäivä-ingestille. Jos ei anneta, käytetään start/end-vuosia
            (jos ne ovat saatavilla).
    """
    parser = argparse.ArgumentParser(
        description="Unified ingestion entry point"
    )
    parser.add_argument(
        "--segment",
        required=True,
        help="Tie-/segmenttitunnus, esim. 'vt4', 'vt5', 'kt79'…",
    )
    parser.add_argument(
        "--start",
        required=False,
        help="Alkupäivä (YYYY-MM-DD) historiadatalle",
    )
    parser.add_argument(
        "--end",
        required=False,
        help="Loppupäivä (YYYY-MM-DD) historiadatalle",
    )
    parser.add_argument(
        "--types",
        nargs="+",
        choices=sorted(SUPPORTED_TYPES),
        required=True,
        help="Mitkä datatyypit ajetaan: yksi tai useampi: "
             + ", ".join(sorted(SUPPORTED_TYPES)),
    )
    parser.add_argument(
        "--forecast-days",
        type=int,
        default=7,
        help="Montako päivää ennustetta haetaan (1–16, default: 7). "
             "Käytetään vain, jos 'forecast' on mukana --types-parametrissa.",
    )
    parser.add_argument(
        "--holiday-start-year",
        type=int,
        help="Alkuvuosi pyhäpäivä-ingestille (esim. 2020). "
             "Jos ei anneta, käytetään --start-päivän vuotta (jos saatavilla).",
    )
    parser.add_argument(
        "--holiday-end-year",
        type=int,
        help="Loppuvuosi pyhäpäivä-ingestille (esim. 2025). "
             "Jos ei anneta, käytetään --end-päivän vuotta (jos saatavilla).",
    )
    return parser.parse_args()


def run_ingestion(
    segment: str,
    start: str | None,
    end: str | None,
    types: List[str],
    forecast_days: int,
    holiday_start_year: int | None,
    holiday_end_year: int | None,
) -> None:
    """
    Suorittaa ingestion-prosessin käyttäjän valintojen mukaan.

    Vaiheet:

        1. Varmistetaan, että asemadata (stations_raw.json) on saatavilla.
        2. Lokitetaan käynnistyksen parametrit.
        3. Suoritetaan pyydetyt ingest-komponentit järjestyksessä:

            - LAM-historia (Digitraffic)
            - Sää-historia (Open-Meteo)
            - Sää-ennuste (Open-Meteo)
            - Pyhäpäivät (Nager.Date; ei riipu segmentistä)
    """
    seg = segment.lower()

    # 1. Asemadata varmistetaan ennen kaikkea
    ensure_stations_metadata()

    print(
        f"[INFO] Ingestion start → segment={seg}, "
        f"start={start}, end={end}, types={types}, "
        f"forecast_days={forecast_days}, "
        f"holiday_start_year={holiday_start_year}, holiday_end_year={holiday_end_year}"
    )

    # ---- LAM-historia ----
    if "lam" in types:
        if not start or not end:
            raise ValueError("LAM-ingest vaatii --start ja --end parametrin.")
        print("\n[STEP] Ingesting LAM history (Fintraffic)…")
        ingest_lam_history(start, end, segment=seg)

    # ---- Sää-historia ----
    if "weather" in types:
        if not start or not end:
            raise ValueError("Weather history ingest vaatii --start ja --end parametrin.")
        print("\n[STEP] Ingesting weather history (Open-Meteo)…")
        ingest_weather_history(start, end, segment=seg)

    # ---- Sääennuste ----
    if "forecast" in types:
        if forecast_days < 1 or forecast_days > 16:
            raise ValueError("forecast-days must be between 1 and 16.")
        print("\n[STEP] Ingesting weather FORECAST (Open-Meteo)…")
        ingest_forecast(segment=seg, days=forecast_days)

    # ---- Pyhäpäivät ----
    if "holidays" in types:
        # Päätellään vuosiväli logiikalla:
        # 1) Jos käyttäjä antoi holiday-start/-end → käytetään niitä
        # 2) Muuten, jos start/end annettu → käytetään niiden vuosia
        # 3) Muuten → virhe
        if holiday_start_year is not None and holiday_end_year is not None:
            h_start = holiday_start_year
            h_end = holiday_end_year
        elif start and end:
            try:
                h_start = int(start[:4])
                h_end = int(end[:4])
            except ValueError as exc:
                raise ValueError(
                    "Ei voitu päätellä vuosia start/end-parametreista "
                    "pyhäpäivä-ingestille."
                ) from exc
        else:
            raise ValueError(
                "Holidays-ingest vaatii joko "
                "--holiday-start-year ja --holiday-end-year tai "
                "--start ja --end (joista otetaan vuosiluvut)."
            )

        if h_start > h_end:
            raise ValueError("holiday-start-year ei voi olla suurempi kuin holiday-end-year.")

        print(f"\n[STEP] Ingesting holidays {h_start}–{h_end} (Nager.Date)…")
        ingest_holidays(h_start, h_end)

    print("\n[OK] Ingestion pipeline completed.")


def main() -> None:
    """
    Pääfunktio, joka:

        1. Parsii käyttäjän antamat komentoriviparametrit.
        2. Kutsuu ingestion-prosessia näillä arvoilla.

    Tätä funktiota kutsutaan automaattisesti, kun skriptiä ajetaan:

        uv run src/ingestion/main.py --segment ... --types ...
    """
    args = parse_args()
    run_ingestion(
        segment=args.segment,
        start=args.start,
        end=args.end,
        types=args.types,
        forecast_days=args.forecast_days,
        holiday_start_year=args.holiday_start_year,
        holiday_end_year=args.holiday_end_year,
    )


if __name__ == "__main__":
    main()
