"""
Kultatason taulujen vienti DuckDB-tietokannasta Parquet-tiedostoiksi.

Tämä skripti lukee ennalta määritetyt kultatason (gold) taulut projektin
DuckDB-varastosta ja tallentaa ne Parquet-muotoon hakemistoon `data/exports`.

Skriptin käyttötarkoitus:
- Mahdollistaa dataputken kultatason datan tutkimisen ja validoinnin
  kevyissä tiedostoissa (Parquet).

Skriptin toiminta:
1. Avaa DuckDB-yhteyden ja tekee export-kansion (jos sitä ei ole).
2. Suorittaa SQL-kyselyt kultatason tauluihin.
3. Muuntaa tulokset Polars DataFrameiksi.
4. Kirjoittaa jokaisen DataFramen Parquet-tiedostoksi selkeällä
   nimeämiskäytännöllä (gold_*.parquet).
5. Tulostaa suorituksen jälkeen tiedostoihin tallennettujen rivien ja
   sarakkeiden määrät.
"""

import os
import duckdb
import polars as pl

# DuckDB-tietokannan polku
# Tämä tietokanta sisältää valmiiksi rakennetut kultatason taulut (gold.*).
DB_PATH = "data/warehouse/warehouse.duckdb"

# Export-kansio. Parquet-tiedostot kirjoitetaan tänne.
# Jos kansiota ei ole, se luodaan (exist_ok=True estää virheen jos kansio on jo olemassa).
EXPORT_DIR = "data/exports"
os.makedirs(EXPORT_DIR, exist_ok=True)

# Avaa yhteyden DuckDB-tietokantaan. Yhteyttä käytetään SQL-kyselyiden ajamiseen.
con = duckdb.connect(DB_PATH)

# Määritellään ajettavat exportit:
#   avain  = tiedoston nimi
#   arvo   = SQL-kysely
exports = {
    "gold_traffic_and_weather_lane1.parquet": """
        SELECT *
        FROM gold.traffic_and_weather_lane1
    """,
    "gold_traffic_and_weather_lane2.parquet": """
        SELECT *
        FROM gold.traffic_and_weather_lane2
    """,
}

# Käydään läpi jokainen määritelty export-kohde.
for filename, sql in exports.items():
    print(f"[INFO] Luetaan dataa SQL-kyselyllä tiedostoon: {filename}")

    # Suoritetaan SQL ja muunnetaan tulos Polars DataFrameksi.
    df = con.execute(sql).pl()

    # Rakennetaan tiedostopolku, johon Parquet tallennetaan.
    out_path = os.path.join(EXPORT_DIR, filename)

    # Kirjoitetaan DataFrame Parquet-muotoon.
    df.write_parquet(out_path)

    # Ilmoitetaan käyttäjälle onnistunut vienti sekä rivien ja sarakkeiden määrä.
    print(f"[OK] Tallennettu → {out_path}  "
          f"({df.shape[0]} riviä, {df.shape[1]} saraketta)")

print("\nValmis. Kultatason liikenne + sää -taulut viety Parquet-muotoon.")
