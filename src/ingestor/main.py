#!/usr/bin/env python3
"""
Unified ingestion entry point
=============================

Tämä skripti toimii keskitettynä orkestrointipisteenä kaikille ingestion-
prosesseille. Sen avulla käyttäjä voi:

    - valita, mitä datatyyppejä haetaan (LAM, sää)
    - määrittää segmentin (esim. vt4, vt5, kt79)
    - antaa aikavälin (start–end)
    - varmistaa automaattisesti, että asemadata (stations) on saatavilla

Skripti huolehtii seuraavasta:

    1. Varmistaa, että stations_raw.json on olemassa.
       Jos ei ole → se haetaan automaattisesti.

    2. Suorittaa halutut ingest-komponentit annettuun segmenttiin ja aikaväliin.

Käyttöesimerkkejä:

    # Kaikki datatyypit VT4:lle
    uv run src/ingestion/main.py \
        --segment vt4 \
        --start 2023-01-01 \
        --end 2023-01-03 \
        --types lam weather

    # Vain LAM-data
    uv run src/ingestion/main.py \
        --segment vt4 \
        --start 2023-01-01 \
        --end 2023-01-03 \
        --types lam

    # Vain säädata
    uv run src/ingestion/main.py \
        --segment vt4 \
        --start 2023-01-01 \
        --end 2023-01-03 \
        --types weather
"""

import argparse
from pathlib import Path
from typing import List

from fintraffichistory import ingest_range as ingest_lam_history
from weather_history1 import ingest_range as ingest_weather_history
from fintrafficstations import main as ingest_stations


SUPPORTED_TYPES = {"lam", "weather"}

PROJECT_DIR = Path(__file__).resolve().parents[2]
STATIONS_FILE = PROJECT_DIR / "data" / "staging" / "stations" / "stations_raw.json"


def ensure_stations_metadata():
    """
    Varmistaa, että stations_raw.json on saatavilla ennen ingestionia.

    Tämä funktio tarkistaa, onko asemien metadata jo tallennettuna staging-
    kerrokseen. Asemadataa tarvitaan, jotta segmenttipohjainen asemien
    suodatus (esim. vain vt4_ -alkuiset asemat) voidaan suorittaa LAM- ja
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

        start : str
            Alkupäivä muodossa YYYY-MM-DD.

        end : str
            Loppupäivä muodossa YYYY-MM-DD.

        types : list[str]
            Lista valituista ingestoreista (lam, weather).

    Käyttäjä voi antaa yhden tai useamman datatyypin.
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
        required=True,
        help="Alkupäivä (YYYY-MM-DD)",
    )
    parser.add_argument(
        "--end",
        required=True,
        help="Loppupäivä (YYYY-MM-DD)",
    )
    parser.add_argument(
        "--types",
        nargs="+",
        choices=sorted(SUPPORTED_TYPES),
        required=True,
        help="Mitkä datatyypit ajetaan: yksi tai useampi: "
             + ", ".join(sorted(SUPPORTED_TYPES)),
    )
    return parser.parse_args()


def run_ingestion(segment: str, start: str, end: str, types: List[str]) -> None:
    """
    Suorittaa ingestion-prosessin käyttäjän valintojen mukaan.

    Vaiheet:

        1. Varmistetaan, että asemadata (stations_raw.json) on saatavilla.
        2. Lokitetaan käynnistyksen parametrit.
        3. Suoritetaan pyydetyt ingest-komponentit järjestyksessä:

            - LAM-historia (Digitraffic)
            - Sää-historia (Open-Meteo)

    Parametrit:
        segment : str
            Segmentti, jota ingestion koskee (esim. "vt4").

        start, end : str
            Aikavälin rajat muodossa YYYY-MM-DD.

        types : list[str]
            Lista siitä, mitkä ingest-komponentit suoritetaan.
    """
    seg = segment.lower()

    # 1. Asemadata varmistetaan ennen kaikkea
    ensure_stations_metadata()

    print(
        f"[INFO] Ingestion start → segment={seg}, "
        f"start={start}, end={end}, types={types}"
    )

    if "lam" in types:
        print("\n[STEP] Ingesting LAM history (Fintraffic)…")
        ingest_lam_history(start, end, segment=seg)

    if "weather" in types:
        print("\n[STEP] Ingesting weather history (Open-Meteo)…")
        ingest_weather_history(start, end, segment=seg)

    print("\n[OK] Ingestion pipeline completed.")


def main() -> None:
    """
    Pääfunktio, joka:

        1. Parsii käyttäjän antamat komentoriviparametrit.
        2. Kutsuu ingestion-prosessia näillä arvoilla.

    Tätä funktiota kutsutaan automaattisesti, kun skriptiä ajetaan:

        uv run src/ingestion/main.py --segment ... --start ... --end ... --types ...
    """
    args = parse_args()
    run_ingestion(
        segment=args.segment,
        start=args.start,
        end=args.end,
        types=args.types,
    )


if __name__ == "__main__":
    main()
