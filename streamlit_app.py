#!/usr/bin/env python3
"""
Streamlit MVP – aseman tai tieosuuden valinta, nykytila + ennuste
=================================================================

Sovellus näyttää:
- valitun tieosuuden (segmentin, esim. "vt4") asemien nykytilan
  (viimeisin mittaustunti) sekä ennusteen seuraaville tunneille.
- Käyttäjä voi tarkastella joko
    * yksittäistä asemaa (TMS)
    * tai pidempää tieosuutta (valitsemalla alku- ja loppuaseman)

Datavirta:
- Nykytila ja ennuste luetaan Parquet-tiedostoista hakemistosta
  `dbt_warehouse/analyses/<segment>/`.
- Segmentit päätellään `analyses`-hakemiston alihakemistoista.
- Asemien järjestys ja metatiedot (lat/lon, nimi) luetaan DuckDB-tietokannasta
  taulusta `silver.dim_station` käyttäen samaa `warehouse.duckdb`-tiedostoa
  kuin ML-skriptissä.

Asemien järjestys:
- Asemat järjestetään ensisijaisesti etelä–pohjoinen -suuntaan
  leveysasteen (lat) perusteella.
- Jos koordinaatteja ei ole saatavilla, asemat järjestetään
  tmsNumber / station_name -järjestykseen.

Ennusteen latauslogiikka:
- Jos olemassa `forecast_6h.parquet` → käytetään sitä (enemmän pisteitä,
  selkeämpi käyrä).
- Muuten fallback `forecast_60min.parquetiin`.

Sarakenimien normalisointi:
- Jos ennusteessa ei ole `speed_pred` / `volume_pred`, mutta on
  `speed` / `volume`, sarakkeet nimetään automaattisesti uusiksi:
    * `speed`  → `speed_pred`
    * `volume` → `volume_pred`
"""

from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st


# ------------------------------------------------------------
# Peruspolut
# ------------------------------------------------------------
PROJECT_DIR = Path(__file__).resolve().parent
ANALYSIS_DIR = PROJECT_DIR / "dbt_warehouse" / "analyses"
# Sama DuckDB kuin ML-skriptissä
DB_PATH = PROJECT_DIR / "data" / "warehouse" / "warehouse.duckdb"


# ------------------------------------------------------------
# DuckDB: asema-metadata (lat/lon)
# ------------------------------------------------------------
@st.cache_data
def load_station_meta(segment: str) -> pd.DataFrame:
    """
    Lataa asema-metadata DuckDB:stä valitulle segmentille.

    Hakee `silver.dim_station` -taulusta asemat, joiden `station_name`-sarake
    alkaa annetulla segmenttiprefiksillä (esim. 'vt4_...') ja palauttaa:
        - tmsNumber
        - station_name
        - lat
        - lon

    Jos DuckDB-tiedosto tai taulu puuttuu, palauttaa tyhjän DataFramen.
    Tulos cachetaan Streamlitin `@st.cache_data` -mekanismilla.

    Args:
        segment:
            Segmentin nimi, esim. 'vt4'. Käytetään station_namen prefiksin
            filtteröintiin (lowercase).

    Returns:
        pd.DataFrame:
            DataFrame, jossa sarakkeet:
            ['tmsNumber', 'station_name', 'lat', 'lon'] tai tyhjä DataFrame,
            jos metadataa ei löydy.
    """
    if not DB_PATH.exists():
        return pd.DataFrame()

    con = duckdb.connect(str(DB_PATH), read_only=True)
    sql = """
        SELECT
            tms_number AS tmsNumber,
            station_name,
            latitude  AS lat,
            longitude AS lon
        FROM silver.dim_station
        WHERE LOWER(split_part(station_name, '_', 1)) = ?
    """
    try:
        df = con.execute(sql, [segment.lower()]).df()
    except duckdb.CatalogException:
        df = pd.DataFrame()
    finally:
        con.close()
    return df


# ------------------------------------------------------------
# Apufunktiot Parquet-polkujen selvittämiseen
# ------------------------------------------------------------
def get_available_segments() -> list[str]:
    """
    Listaa kaikki käytettävissä olevat segmentit.

    Segmentit tulkitaan `ANALYSIS_DIR`-hakemiston alihakemistoiksi,
    esim. `dbt_warehouse/analyses/vt4`.

    Returns:
        list[str]: Aakkosjärjestyksessä oleva lista segmenttien nimistä.
    """
    if not ANALYSIS_DIR.exists():
        return []
    return sorted(
        p.name
        for p in ANALYSIS_DIR.iterdir()
        if p.is_dir()
    )


def get_parquet_paths_for_segment(segment: str) -> tuple[Path, Path]:
    """
    Palauttaa nykytilan ja ennusteen Parquet-polut valitulle segmentille.

    Olettaa, että segmentille on hakemisto:
        dbt_warehouse/analyses/<segment>/

    Odotetut tiedostonimet:
        - current_state.parquet
        - forecast_6h.parquet      (ensisijainen ennuste)
        - forecast_60min.parquet   (fallback, jos 6h-versiota ei ole)

    Ennuste:
        - jos `forecast_6h.parquet` on olemassa → käytetään sitä
        - muuten `forecast_60min.parquet`

    Args:
        segment:
            Segmentin nimi, esim. 'vt4'. Käytetään hakemistopolun
            muodostamiseen (lowercase).

    Returns:
        tuple[Path, Path]:
            (polku current_state.parquet -tiedostoon,
             polku valittuun forecast_*.parquet -tiedostoon).
            Polkujen olemassaoloa ei tarkisteta tässä funktiossa.
    """
    seg = segment.lower()
    base = ANALYSIS_DIR / seg

    current_path = base / "current_state.parquet"
    forecast_6h_path = base / "forecast_6h.parquet"
    forecast_60_path = base / "forecast_60min.parquet"

    if forecast_6h_path.exists():
        forecast_path = forecast_6h_path
    else:
        forecast_path = forecast_60_path

    return current_path, forecast_path


# ------------------------------------------------------------
# Datan lataus (cachet Streamlitin kautta)
# ------------------------------------------------------------
@st.cache_data
def load_current_state(segment: str) -> pd.DataFrame:
    """
    Lataa nykytilan Parquet-datan valitulle segmentille.

    Tiedosto luetaan polusta, jonka `get_parquet_paths_for_segment()`
    palauttaa. Jos tiedostoa ei löydy, nostetaan FileNotFoundError.

    Jos sarake 'timestamp' löytyy, se muunnetaan pandas-datetimeksi.

    Args:
        segment:
            Segmentin nimi, esim. 'vt4'.

    Returns:
        pd.DataFrame:
            Nykytilan data. Odotettuja sarakkeita:
            ['tmsNumber', 'station_name', 'timestamp',
             'speed', 'volume', 'speed_lane1', 'volume_lane1',
             'speed_lane2', 'volume_lane2'].
    """
    current_path, _ = get_parquet_paths_for_segment(segment)
    if not current_path.exists():
        raise FileNotFoundError(f"Nykytilan Parquet puuttuu: {current_path}")
    df = pd.read_parquet(current_path)
    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"])
    return df


def normalize_forecast_columns(df: pd.DataFrame) -> pd.DataFrame:
    """
    Normalisoi ennusteen sarakenimet yhteiseen muotoon.

    Jos ennustedatassa ei ole suoraan sarakkeita:
        - 'speed_pred'
        - 'volume_pred'
    mutta löytyy:
        - 'speed'
        - 'volume'
    niin nämä nimetään ennusteen oletussarakkeiksi.

    Args:
        df:
            Ennusteen DataFrame (sellaisena kuin Parquetista luetaan).

    Returns:
        pd.DataFrame:
            Kopio alkuperäisestä DataFramesta, jossa sarakkeet
            mahdollisesti uudelleennimetty:
                'speed'  -> 'speed_pred'
                'volume' -> 'volume_pred'
    """
    df = df.copy()
    if "speed_pred" not in df.columns and "speed" in df.columns:
        df = df.rename(columns={"speed": "speed_pred"})
    if "volume_pred" not in df.columns and "volume" in df.columns:
        df = df.rename(columns={"volume": "volume_pred"})
    return df


@st.cache_data(ttl=3600)
def load_forecast(segment: str) -> pd.DataFrame:
    """
    Lataa ennusteen Parquet-datan valitulle segmentille.

    Valitsee ensin sopivan ennustetiedoston:
        - `forecast_6h.parquet`, jos olemassa
        - muuten `forecast_60min.parquet`

    Jos tiedostoa ei löydy, nostetaan FileNotFoundError.

    Lisäksi:
        - muunnetaan 'timestamp' datetime-muotoon, jos sarake löytyy
        - kutsutaan `normalize_forecast_columns()` varmistamaan, että
          ennusteessa on sarakkeet 'speed_pred' ja 'volume_pred' ainakin
          aggregoituna.

    Args:
        segment:
            Segmentin nimi, esim. 'vt4'.

    Returns:
        pd.DataFrame:
            Ennusteen data. Tyypillisesti sisältää sarakkeet:
            ['tmsNumber', 'station_name', 'timestamp',
             'speed_pred', 'volume_pred',
             'speed_pred_lane1', 'volume_pred_lane1',
             'speed_pred_lane2', 'volume_pred_lane2',
             'speed_pred_mean', 'volume_pred_total'].
    """
    _, forecast_path = get_parquet_paths_for_segment(segment)
    if not forecast_path.exists():
        raise FileNotFoundError(f"Ennusteen Parquet puuttuu: {forecast_path}")
    df = pd.read_parquet(forecast_path)
    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"])
    df = normalize_forecast_columns(df)
    return df


@st.cache_data
def build_station_index(
    current_df: pd.DataFrame, forecast_df: pd.DataFrame, segment: str
) -> pd.DataFrame:
    """
    Rakentaa asemaindeksin UI:n valikoita varten.

    Toiminnot:
        1. Yhdistää current_state- ja forecast-datan TMS-tunnisteet
           (tmsNumber, station_name) ja deduplikoi.
        2. Liittää mukaan aseman koordinaatit (lat/lon) kutsumalla
           `load_station_meta(segment)`.
        3. Järjestää asemat:
            - ensisijaisesti etelä → pohjoinen (lat nouseva)
            - toissijaisesti lon ja tmsNumber
          Jos koordinaatteja ei ole, järjestetään tmsNumber / station_name
          perusteella.

    Args:
        current_df:
            Nykytilan DataFrame (current_state.parquet).
        forecast_df:
            Ennusteen DataFrame (forecast_*.parquet).
        segment:
            Segmentin nimi, jota käytetään asema-metadatahaussa.

    Returns:
        pd.DataFrame:
            Asemaindeksi, jossa vähintään sarakkeet:
            ['tmsNumber', 'station_name'] ja mahdollisesti
            ['lat', 'lon'], jos metadata löytyi.
            Palauttaa tyhjän DataFramen, jos tarvittavia sarakkeita
            ei löydy kummastakaan datasetistä.
    """
    cols: list[str] = []
    if "tmsNumber" in current_df.columns and "station_name" in current_df.columns:
        cols = ["tmsNumber", "station_name"]
    elif "tmsNumber" in forecast_df.columns and "station_name" in forecast_df.columns:
        cols = ["tmsNumber", "station_name"]
    else:
        return pd.DataFrame()

    cur = current_df[cols].dropna().drop_duplicates()
    fut = forecast_df[cols].dropna().drop_duplicates()
    stations = pd.concat([cur, fut], ignore_index=True).drop_duplicates()

    meta = load_station_meta(segment)
    if not meta.empty and {"lat", "lon"}.issubset(meta.columns):
        stations = stations.merge(
            meta[["tmsNumber", "lat", "lon"]],
            on="tmsNumber",
            how="left",
        )
        stations = stations.sort_values(
            ["lat", "lon", "tmsNumber"], ascending=[True, True, True]
        ).reset_index(drop=True)
    else:
        stations = stations.sort_values(["tmsNumber", "station_name"]).reset_index(
            drop=True
        )

    return stations


# ------------------------------------------------------------
# UI
# ------------------------------------------------------------
def main() -> None:
    """
    Käynnistää Streamlit-sovelluksen ja rakentaa koko käyttöliittymän.

    Päälogiikka:
        1. Lukee käytettävissä olevat segmentit `ANALYSIS_DIR`-hakemistosta.
        2. Antaa käyttäjän valita sivupalkissa:
            - segmentin
            - näkymän: yksittäinen asema tai tieosuus (alku–loppu).
        3. Lataa nykytilan ja ennusteen valitulle segmentille.
        4. Rakentaa asemaindeksin (tmsNumber + station_name + lat/lon).
        5. Näyttää:
            - historiatilan (viimeisin mittaustunti)
            - ennusteen (1–6h) sekä
              * asemakohtaisesti
              * tai tieosuustasolla (aggregoituna useilta asemilta)
        6. Tarjoaa debug-paneelin raakadatasta ja sarakkeista, jotta
           Parquet-rakenteen ongelmat on helppo havaita.

    Funktio ei palauta mitään; Streamlit hoitaa renderöinnin selaimessa.
    """
    st.set_page_config(
        page_title="Traffic MVP – nykytila + ennuste",
        layout="wide",
    )

    st.title("Traffic MVP – nykytila + ennuste")

    st.info("💡 **Neural Predictions** -sivulta pidemmän aikavälin ennusteet")

    # --------------------------------------------------------
    # Segmenttien tarkastus
    # --------------------------------------------------------
    segments = get_available_segments()
    if not segments:
        st.error(
            f"Yhtään segmenttikansiota ei löytynyt polusta: {ANALYSIS_DIR}\n\n"
            "Odotettu rakenne esimerkiksi:\n"
            "  dbt_warehouse/analyses/vt4/current_state.parquet\n"
            "  dbt_warehouse/analyses/vt4/forecast_*.parquet"
        )
        st.stop()

    # Sivupalkki: segmentin ja näkymän valinta
    with st.sidebar:
        st.header("Valinnat")
        selected_segment = st.selectbox("Segmentti", segments)
        view_mode = st.radio("Näkymä", ["Asema", "Tieosuus"], index=0)

    # --------------------------------------------------------
    # Ladataan valitun segmentin data
    # --------------------------------------------------------
    try:
        current_df = load_current_state(selected_segment)
    except FileNotFoundError as e:
        st.error(str(e))
        st.stop()

    try:
        forecast_df = load_forecast(selected_segment)
    except FileNotFoundError as e:
        st.error(str(e))
        st.stop()

    stations = build_station_index(current_df, forecast_df, selected_segment)

    if stations.empty:
        st.warning(
            "Asemaindeksi on tyhjä – tarkista, että current_state/forecast_*.parquet "
            "sisältävät sarakkeet 'tmsNumber' ja 'station_name', "
            "ja että silver.dim_station on rakennettu data/warehouse/warehouse.duckdb -tietokantaan."
        )
        st.stop()

    station_labels = [
        f"{row.tmsNumber} – {row.station_name}"
        for row in stations.itertuples()
    ]
    label_to_tms = {
        label: row.tmsNumber
        for label, row in zip(station_labels, stations.itertuples())
    }

    # --------------------------------------------------------
    # Asemamoodi vs tieosuusmoodi
    # --------------------------------------------------------
    if view_mode == "Asema":
        # Sivupalkki: aseman + kaistan valinta
        with st.sidebar:
            selected_label = st.selectbox("Asema (TMS)", station_labels)
            selected_tms = label_to_tms[selected_label]

            lane_mode = st.radio(
                "Kaista",
                ["Kaista 1", "Kaista 2", "Yhteensä"],
                index=2,
            )

        # Filtteröity data valitulle asemalle
        cur_station = current_df[current_df.get("tmsNumber") == selected_tms].copy()
        fut_station = forecast_df[forecast_df.get("tmsNumber") == selected_tms].copy()

        # Nykytila = uusin rivi timestampin mukaan
        latest_row = None
        if not cur_station.empty and "timestamp" in cur_station.columns:
            latest_row = cur_station.sort_values("timestamp").iloc[-1]

        col_current, col_chart = st.columns([1, 2])

        # NYKYTILA
        with col_current:
            st.subheader("Viimeisin mittaustunti – asema (historia)")

            if latest_row is None:
                st.info("Historiadataa ei löytynyt tälle asemalle.")
            else:
                st.write(
                    f"**Asema:** {latest_row.get('station_name', selected_label)}  \n"
                    f"**TMS:** {latest_row.get('tmsNumber', selected_tms)}"
                )
                if "timestamp" in latest_row:
                    st.write(f"**Aikaleima:** {latest_row['timestamp']}")

                # aggregoidut metrikit (keskinopeus / kokonaismäärä)
                m1, m2 = st.columns(2)
                if "speed" in cur_station.columns:
                    try:
                        m1.metric("Keskinopeus (kaistat)", f"{latest_row['speed']:.1f} km/h")
                    except Exception:
                        m1.metric("Keskinopeus (kaistat)", str(latest_row.get("speed")))
                if "volume" in cur_station.columns:
                    try:
                        m2.metric("Määrä (kaistat yhteensä)", f"{latest_row['volume']:.0f}")
                    except Exception:
                        m2.metric("Määrä (kaistat yhteensä)", str(latest_row.get("volume")))

                # kaistakohtaiset arvot debug-mielessä
                with st.expander("Kaistakohtaiset arvot (historia)"):
                    st.write(latest_row.to_dict())

        # ENNUSTE – asema
        with col_chart:
            st.subheader("Ennuste 1–6 h – asema")

            if fut_station.empty:
                st.info("Ennustedataa ei löytynyt tälle asemalle.")
            else:
                fut_sorted = fut_station.sort_values("timestamp").reset_index(drop=True)

                # Valitaan sarakkeet kaistavalinnan mukaan
                if lane_mode == "Kaista 1":
                    speed_col = "speed_pred_lane1"
                    vol_col = "volume_pred_lane1"
                elif lane_mode == "Kaista 2":
                    speed_col = "speed_pred_lane2"
                    vol_col = "volume_pred_lane2"
                else:  # Yhteensä / aggregoitu
                    speed_col = (
                        "speed_pred_mean"
                        if "speed_pred_mean" in fut_sorted.columns
                        else "speed_pred"
                    )
                    vol_col = (
                        "volume_pred_total"
                        if "volume_pred_total" in fut_sorted.columns
                        else "volume_pred"
                    )

                # 1h / 3h / 6h mittarit
                ts_unique = sorted(fut_sorted["timestamp"].unique())
                horizon_indices = {1: 0, 3: 2, 6: 5}
                cols = st.columns(3)

                for (h, idx), col in zip(horizon_indices.items(), cols):
                    with col:
                        st.markdown(f"**+{h} h ennuste**")
                        if idx < len(ts_unique):
                            ts_val = ts_unique[idx]
                            row = (
                                fut_sorted[fut_sorted["timestamp"] == ts_val]
                                .iloc[0]
                            )
                            if speed_col in row:
                                st.metric(
                                    "Nopeus",
                                    f"{row[speed_col]:.1f} km/h",
                                )
                            if vol_col in row:
                                st.metric(
                                    "Määrä",
                                    f"{row[vol_col]:.0f}",
                                )
                        else:
                            st.write("ei dataa")

                # koko käyrä
                plot_df = fut_sorted.copy()
                chart_cols: list[str] = []
                if speed_col in plot_df.columns:
                    chart_cols.append(speed_col)
                if vol_col in plot_df.columns and vol_col != speed_col:
                    chart_cols.append(vol_col)

                if not chart_cols:
                    st.info(
                        "Ennustedatassa ei löytynyt valitun kaistan sarakkeita. "
                        "Tarkista forecast_*.parquet -sarakkeet."
                    )
                else:
                    st.line_chart(
                        plot_df[["timestamp"] + chart_cols].set_index("timestamp")
                    )

        # Debug
        with st.expander("Debug / raakadata – asema"):
            st.write("Valittu segmentti:", selected_segment)
            st.write("Valittu TMS:", selected_tms)
            st.write("Kaistavalinta:", lane_mode)

            st.write("current_df.shape:", current_df.shape)
            st.write("forecast_df.shape:", forecast_df.shape)
            st.write("forecast_df.columns:", list(forecast_df.columns))

            st.write("Viimeisin historiarivi:")
            if latest_row is not None:
                st.json(latest_row.to_dict())

            st.write("Ensimmäiset ennusterivit (valittu asema):")
            st.dataframe(
                fut_station.sort_values("timestamp").head(20),
                use_container_width=True,
            )

    else:
        # ----------------------------------------------------
        # TIEOSUUS-NÄKYMÄ
        # ----------------------------------------------------
        with st.sidebar:
            st.markdown("**Tieosuus (alku–loppu-asemat)**")
            if len(station_labels) >= 2:
                default_start = station_labels[0]
                default_end = station_labels[min(4, len(station_labels) - 1)]
            else:
                default_start = station_labels[0]
                default_end = station_labels[0]

            start_label, end_label = st.select_slider(
                "Valitse tieosuuden alku- ja loppuasema:",
                options=station_labels,
                value=(default_start, default_end),
            )

        # varmista oikea järjestys
        idx_start = station_labels.index(start_label)
        idx_end = station_labels.index(end_label)
        if idx_start > idx_end:
            idx_start, idx_end = idx_end, idx_start
            start_label, end_label = end_label, start_label

        corridor_labels = station_labels[idx_start : idx_end + 1]
        corridor_tms = [label_to_tms[lbl] for lbl in corridor_labels]

        # Filtteröi data tieosuudelle
        cur_corr = current_df[current_df["tmsNumber"].isin(corridor_tms)].copy()
        fut_corr = forecast_df[forecast_df["tmsNumber"].isin(corridor_tms)].copy()

        col_current, col_chart = st.columns([1, 2])

        # NYKYTILA – tieosuus
        with col_current:
            st.subheader("Viimeisin mittaustunti – tieosuus (historia)")

            st.write(
                f"**Tieosuus:** {start_label} → {end_label}  \n"
                f"**Asemia:** {len(corridor_tms)} kpl"
            )

            if cur_corr.empty:
                st.info("Historiadataa ei löytynyt tälle tieosuudelle.")
            else:
                latest_per_station = (
                    cur_corr.sort_values("timestamp")
                    .groupby("tmsNumber")
                    .tail(1)
                    .copy()
                )

                m1, m2 = st.columns(2)
                if "speed" in latest_per_station.columns:
                    avg_speed = latest_per_station["speed"].mean()
                    m1.metric("Keskinopeus (tieosuus)", f"{avg_speed:.1f} km/h")
                if "volume" in latest_per_station.columns:
                    total_vol = latest_per_station["volume"].sum()
                    m2.metric("Kokonaismäärä (tieosuus)", f"{total_vol:.0f} ajon./h")

                with st.expander("Asemakohtaiset nykytilat"):
                    show_cols = [
                        c
                        for c in ["tmsNumber", "station_name", "timestamp", "speed", "volume"]
                        if c in latest_per_station.columns
                    ]
                    st.dataframe(
                        latest_per_station[show_cols].sort_values("tmsNumber"),
                        use_container_width=True,
                    )

        # ENNUSTE – tieosuus (aggregoitu)
        with col_chart:
            st.subheader("Ennuste 1–6 h – tieosuus")

            if fut_corr.empty:
                st.info("Ennustedataa ei löytynyt tälle tieosuudelle.")
            else:
                agg_dict: dict = {}

                # käytetään aggregoituja sarakkeita jos olemassa
                speed_col = (
                    "speed_pred_mean"
                    if "speed_pred_mean" in fut_corr.columns
                    else "speed_pred"
                )
                vol_col = (
                    "volume_pred_total"
                    if "volume_pred_total" in fut_corr.columns
                    else "volume_pred"
                )

                if speed_col in fut_corr.columns:
                    agg_dict[speed_col] = "mean"
                if vol_col in fut_corr.columns:
                    agg_dict[vol_col] = "sum"

                if not agg_dict:
                    st.info(
                        "Ennustedatassa ei löytynyt sarakkeita 'speed_pred*' tai 'volume_pred*'. "
                        "Tarkista forecast_*.parquet -sarakkeet."
                    )
                else:
                    agg = (
                        fut_corr.sort_values("timestamp")
                        .groupby("timestamp")
                        .agg(agg_dict)
                        .reset_index()
                    )

                    chart_cols = [c for c in agg.columns if c != "timestamp"]

                    if not chart_cols:
                        st.info("Aggregoidussa datassa ei ole piirrettäviä sarakkeita.")
                    else:
                        plot_df = agg.set_index("timestamp")[chart_cols]
                        st.line_chart(plot_df)

        # Debug
        with st.expander("Debug / raakadata – tieosuus"):
            st.write("Valittu segmentti:", selected_segment)
            st.write("Tieosuuden alku:", start_label)
            st.write("Tieosuuden loppu:", end_label)
            st.write("TMS-lista:", corridor_tms)

            st.write("forecast_df.shape:", forecast_df.shape)
            st.write("forecast_df.columns:", list(forecast_df.columns))

            st.write("Ensimmäiset ennusterivit (aggreoimaton):")
            st.dataframe(
                fut_corr.sort_values(["timestamp", "tmsNumber"]).head(30),
                use_container_width=True,
            )


if __name__ == "__main__":
    main()
