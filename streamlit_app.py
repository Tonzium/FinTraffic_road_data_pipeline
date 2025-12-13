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
  `speed` / `volume`, sarakkeet nimetään uudelleen.
"""

from pathlib import Path

import duckdb
import pandas as pd
import numpy as np
import streamlit as st
import math


# ------------------------------------------------------------
# Peruspolut
# ------------------------------------------------------------
PROJECT_DIR = Path(__file__).resolve().parent
ANALYSIS_DIR = PROJECT_DIR / "dbt_warehouse" / "analyses"
# Sama DuckDB kuin ML-skriptissä
DB_PATH = PROJECT_DIR / "data" / "warehouse" / "warehouse.duckdb"


# ------------------------------------------------------------
# Apu: Parquet-polkuihin liittyvät funktiot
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

    Olettaa hakemistorakenteen:
        dbt_warehouse/analyses/<segment>/current_state.parquet
        dbt_warehouse/analyses/<segment>/forecast_6h.parquet
        tai fallback:
        dbt_warehouse/analyses/<segment>/forecast_60min.parquet

    Args:
        segment:
            Segmentin nimi, esim. 'vt4'.

    Returns:
        tuple[Path, Path]:
            (current_state_path, forecast_path)
    """
    base = ANALYSIS_DIR / segment.lower()
    current_path = base / "current_state.parquet"

    # Ennusteen polku valitaan niin, että 6h-versio on ensisijainen
    forecast_6h = base / "forecast_6h.parquet"
    forecast_60min = base / "forecast_60min.parquet"
    if forecast_6h.exists():
        forecast_path = forecast_6h
    else:
        forecast_path = forecast_60min

    return current_path, forecast_path


# ------------------------------------------------------------
# Station metadata DuckDB:stä
# ------------------------------------------------------------
@st.cache_data(ttl=3600)
def load_station_meta(segment: str) -> pd.DataFrame:
    """
    Lataa asemien metatiedot DuckDB:stä.

    Olettaa, että silver.dim_station sisältää vähintään:
        - tms_number
        - station_name
        - latitude
        - longitude

    Palauttaa:
        DataFrame, jossa sarakkeet:
        - tmsNumber
        - station_name
        - lat
        - lon
    """
    if not DB_PATH.exists():
        return pd.DataFrame(columns=["tmsNumber", "station_name", "lat", "lon"])

    con = duckdb.connect(str(DB_PATH), read_only=True)
    try:
        df = con.execute(
            """
            SELECT
                CAST(tms_number AS INTEGER) AS tmsNumber,
                station_name,
                latitude AS lat,
                longitude AS lon
            FROM silver.dim_station
            """
        ).df()
    finally:
        con.close()

    return df




# ------------------------------------------------------------
# Nykytilan ja ennusteen lataus
# ------------------------------------------------------------
@st.cache_data(ttl=3600)
def load_current_state(segment: str) -> pd.DataFrame:
    """
    Lataa nykytilan Parquet-datan valitulle segmentille.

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


@st.cache_data(ttl=3600)
def load_knn_forecast(segment: str, horizon: str) -> pd.DataFrame:
    """
    Lataa KNN-ennusteen valitulle segmentille ja horisontille.

    Oletettu tiedostorakenne:

        dbt_warehouse/analyses/<segment>/knn_forecast_1h.parquet
        dbt_warehouse/analyses/<segment>/knn_forecast_6h.parquet
        dbt_warehouse/analyses/<segment>/knn_forecast_48h.parquet
    """
    seg = segment.lower()

    # HUOM: EI ENÄÄ "knn"-alikansiota tässä
    # ANALYSIS_DIR = <projekti>/dbt_warehouse/analyses
    base = ANALYSIS_DIR / seg

    file_map = {
        "1h": "knn_forecast_1h.parquet",
        "6h": "knn_forecast_6h.parquet",
        "48h": "knn_forecast_48h.parquet",
    }
    if horizon not in file_map:
        raise ValueError(f"Tuntematon horisontti: {horizon}")

    path = base / file_map[horizon]
    if not path.exists():
        raise FileNotFoundError(f"KNN-ennusteen Parquet puuttuu: {path}")

    df = pd.read_parquet(path)
    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"])

    return df


@st.cache_data(ttl=3600)
def load_xgboost_forecast(segment: str, horizon: str) -> pd.DataFrame:
    """
    Lataa XGBoost-ennusteen valitulle segmentille ja horisontille.

    Oletettu tiedostorakenne:
        dbt_warehouse/analyses/<segment>/xgboost_forecast_60min.parquet
        dbt_warehouse/analyses/<segment>/xgboost_forecast_6h.parquet
        dbt_warehouse/analyses/<segment>/xgboost_forecast_48h.parquet
    """
    seg = segment.lower()
    base = ANALYSIS_DIR / seg

    file_map = {
        "60min": "xgboost_forecast_60min.parquet",
        "6h": "xgboost_forecast_6h.parquet",
        "48h": "xgboost_forecast_48h.parquet",
    }
    if horizon not in file_map:
        raise ValueError(f"Tuntematon horisontti: {horizon}")

    path = base / file_map[horizon]
    if not path.exists():
        raise FileNotFoundError(f"XGBoost-ennusteen Parquet puuttuu: {path}")

    df = pd.read_parquet(path)
    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"])
    return df


# ------------------------------------------------------------
# Asemaindeksin rakentaminen (UI-valintoja varten)
# ------------------------------------------------------------
@st.cache_data(ttl=3600)
def build_station_index(
    current_df: pd.DataFrame, forecast_df: pd.DataFrame, segment: str
) -> pd.DataFrame:
    """
    Rakentaa asemaindeksin UI:n valikoita varten.

    Toiminnot:
        1. Yhdistää current_state- ja forecast_*-datan asema-/segmenttitasolla.
        2. Liittää mukaan asemametadatan (nimi, lat, lon) DuckDB:stä.
        3. Järjestää asemat sijainnin mukaan (lat) tai fallbackina nimen/tmsNumberin mukaan.

    Args:
        current_df:
            Nykytilan data.
        forecast_df:
            Ennustedata.
        segment:
            Segmentin nimi, esim. 'vt4'.

    Returns:
        pd.DataFrame:
            Asemaindeksi, jossa sarakkeita mm.:
            ['tmsNumber', 'station_name', 'lat', 'lon'].
    """
    # Otetaan asema- ja asemannimet current_state / forecast-datasta
    base_cols = ["tmsNumber", "station_name"]
    cur_stations = (
        current_df[base_cols].drop_duplicates()
        if set(base_cols).issubset(current_df.columns)
        else pd.DataFrame(columns=base_cols)
    )
    fut_stations = (
        forecast_df[base_cols].drop_duplicates()
        if set(base_cols).issubset(forecast_df.columns)
        else pd.DataFrame(columns=base_cols)
    )

    stations = pd.concat([cur_stations, fut_stations], ignore_index=True).drop_duplicates()

    # Ladataan mahdolliset metatiedot DuckDB:stä
    meta = load_station_meta(segment)
    if not meta.empty:
        stations = stations.merge(
            meta[["tmsNumber", "lat", "lon"]], on="tmsNumber", how="left"
        )
    else:
        stations["lat"] = pd.NA
        stations["lon"] = pd.NA

    # Järjestys: ensisijaisesti lat (pienimmästä suurimpaan = etelä -> pohjoinen).
    # Jos lat puuttuu, fallback tmsNumber / station_name -järjestykseen.
    def sort_key(row):
        lat = row.get("lat")
        if pd.notna(lat):
            return (0, float(lat))
        # fallback: ei koordinaattia
        return (1, str(row.get("station_name", "")), int(row.get("tmsNumber", 0)))

    stations = stations.sort_values(
        by=list(stations.columns),  # väliaikainen sort, jotta apply on deterministinen
        ignore_index=True,
    )
    stations = stations.assign(_sort_key=stations.apply(sort_key, axis=1)).sort_values(
        "_sort_key"
    )
    stations = stations.drop(columns=["_sort_key"]).reset_index(drop=True)

    return stations


# ============================================================
# Mallikohtaiset UI-funktiot
# ============================================================
def show_linear_regression_ui(
    selected_segment: str,
    view_mode: str,
    selected_tms: int | None,
    corridor_tms: list[int] | None,
    lane_mode: str,
    start_label: str | None,
    end_label: str | None,
    current_df: pd.DataFrame,
    forecast_df: pd.DataFrame,
) -> None:
    """
    Christerin lineaariregressiomallin UI.

    Käyttää current_state- ja forecast_*.parquet -tiedostoja.
    """
    # ---------------- Asema ----------------
    if view_mode == "Asema":
        if selected_tms is None:
            st.info("Valitse asema sivupalkista.")
            return

        cur_station = current_df[current_df.get("tmsNumber") == selected_tms].copy()
        fut_station = forecast_df[forecast_df.get("tmsNumber") == selected_tms].copy()

        if cur_station.empty:
            st.info("Historiadataa ei löytynyt tälle asemalle.")
        else:
            cur_station = cur_station.sort_values("timestamp")
            latest_row = cur_station.iloc[-1]

            col_current, col_chart = st.columns([1, 2])

            with col_current:
                st.subheader("Viimeisin mittaustunti – asema (historia)")
                st.write(
                    f"**Asema:** {latest_row.get('station_name', selected_tms)}  \n"
                    f"**TMS:** {latest_row.get('tmsNumber', selected_tms)}"
                )
                if "timestamp" in latest_row:
                    st.write(f"**Aikaleima:** {latest_row['timestamp']}")

                # Valitaan sarakkeet kaistavalinnan mukaan
                if lane_mode == "Pohjoiseen":
                    speed_col = "speed_lane1"
                    vol_col = "volume_lane1"
                elif lane_mode == "Etelään":
                    speed_col = "speed_lane2"
                    vol_col = "volume_lane2"
                else:
                    speed_col = "speed"
                    vol_col = "volume"

                m1, m2 = st.columns(2)
                if speed_col in latest_row:
                    try:
                        m1.metric("Nopeus", f"{latest_row[speed_col]:.1f} km/h")
                    except Exception:
                        m1.metric("Nopeus", str(latest_row.get(speed_col)))
                else:
                    m1.metric("Nopeus", "ei dataa")

                if vol_col in latest_row:
                    try:
                        m2.metric("Ajoneuvoa tunnissa", f"{latest_row[vol_col]:.0f}")
                    except Exception:
                        m2.metric("Määrä", str(latest_row.get(vol_col)))
                else:
                    m2.metric("Määrä", "ei dataa")

            with col_chart:
                st.subheader("Ennuste – asema")

                if fut_station.empty:
                    st.info("Ennustedataa ei löytynyt tälle asemalle.")
                else:
                    fut_station = fut_station.sort_values("timestamp")

                    if lane_mode == "Pohjoiseen":
                        speed_p = "speed_pred_lane1"
                        vol_p = "volume_pred_lane1"
                    elif lane_mode == "Etelään":
                        speed_p = "speed_pred_lane2"
                        vol_p = "volume_pred_lane2"
                    else:
                        speed_p = "speed_pred_mean"
                        vol_p = "volume_pred_total"

                    plot_cols = []
                    if speed_p in fut_station.columns:
                        plot_cols.append(speed_p)
                    if vol_p in fut_station.columns and vol_p != speed_p:
                        plot_cols.append(vol_p)

                    if not plot_cols:
                        st.info(
                            "Ennustedatassa ei löytynyt sarakkeita "
                            f"{speed_p!r} tai {vol_p!r}."
                        )
                    else:
                        st.line_chart(
                            fut_station[["timestamp"] + plot_cols].set_index("timestamp")
                        )

        with st.expander("Debug / raakadata – asema"):
            st.write("Segmentti:", selected_segment)
            st.write("TMS:", selected_tms)
            st.write("lane_mode:", lane_mode)
            st.write("current_df.shape:", current_df.shape)
            st.write("forecast_df.shape:", forecast_df.shape)
            st.dataframe(
                cur_station.tail(20),
                use_container_width=True,
            )

    # ---------------- Tieosuus ----------------
    else:
        if not corridor_tms:
            st.info("Valitse tieosuus sivupalkista.")
            return

        cur_corr = current_df[current_df["tmsNumber"].isin(corridor_tms)].copy()
        fut_corr = forecast_df[forecast_df["tmsNumber"].isin(corridor_tms)].copy()

        col_current, col_chart = st.columns([1, 2])

        with col_current:
            st.subheader("Viimeisin mittaustunti – tieosuus (historia)")
            st.write(
                f"**Tieosuus:** {start_label} → {end_label}  \n"
                f"**Asemia:** {len(corridor_tms)} kpl"
            )

            if cur_corr.empty:
                st.info("Historiadataa ei löytynyt tälle tieosuukselle.")
            else:
                # Viimeisin tunti per asema
                latest_per_station = (
                    cur_corr.sort_values("timestamp")
                    .groupby("tmsNumber")
                    .tail(1)
                )

                # Kaistavalinnan mukaiset sarakkeet
                if lane_mode == "Pohjoiseen":
                    speed_col = "speed_lane1"
                    vol_col = "volume_lane1"
                elif lane_mode == "Etelään":
                    speed_col = "speed_lane2"
                    vol_col = "volume_lane2"
                else:
                    speed_col = "speed"
                    vol_col = "volume"

                avg_speed = latest_per_station.get(
                    speed_col, pd.Series(dtype=float)
                ).mean()
                total_vol = latest_per_station.get(
                    vol_col, pd.Series(dtype=float)
                ).sum()

                m1, m2 = st.columns(2)
                if not pd.isna(avg_speed):
                    m1.metric("Keskinopeus", f"{avg_speed:.1f} km/h")
                else:
                    m1.metric("Keskinopeus", "ei dataa")

                m2.metric("Ajoneuvoa tunnissa", f"{total_vol:.0f}")

        with col_chart:
            st.subheader("Ennuste – tieosuus (aggregoitu)")

            if fut_corr.empty:
                st.info("Ennustedataa ei löytynyt tälle tieosuudelle.")
            else:
                if lane_mode == "Pohjoiseen":
                    speed_p = "speed_pred_lane1"
                    vol_p = "volume_pred_lane1"
                elif lane_mode == "Etelään":
                    speed_p = "speed_pred_lane2"
                    vol_p = "volume_pred_lane2"
                else:
                    speed_p = "speed_pred_mean"
                    vol_p = "volume_pred_total"

                agg_dict: dict[str, str] = {}
                if speed_p in fut_corr.columns:
                    agg_dict[speed_p] = "mean"
                if vol_p in fut_corr.columns:
                    agg_dict[vol_p] = "sum"

                if not agg_dict:
                    st.info(
                        "Ennustedatassa ei löytynyt sarakkeita 'speed_pred*' tai 'volume_pred*'."
                    )
                else:
                    agg = (
                        fut_corr.sort_values("timestamp")
                        .groupby("timestamp")
                        .agg(agg_dict)
                        .reset_index()
                    )
                    chart_cols = [c for c in agg.columns if c != "timestamp"]
                    if chart_cols:
                        st.line_chart(
                            agg.set_index("timestamp")[chart_cols]
                        )
                    else:
                        st.info("Aggregoidussa datassa ei ole piirrettäviä sarakkeita.")

        with st.expander("Debug / raakadata – tieosuus"):
            st.write("Segmentti:", selected_segment)
            st.write("start_label:", start_label)
            st.write("end_label:", end_label)
            st.write("corridor_tms:", corridor_tms)
            st.write("forecast_df.shape:", forecast_df.shape)
            st.write("forecast_df.columns:", list(forecast_df.columns))
            st.dataframe(
                fut_corr.sort_values(["timestamp", "tmsNumber"]).head(30),
                use_container_width=True,
            )


def show_knn_ui(
    selected_segment: str,
    view_mode: str,
    selected_tms: int | None,
    corridor_tms: list[int] | None,
    lane_mode: str,
) -> None:
    """
    Jaakon KNN-mallin UI.

    Käyttää analyses/<segment>/knn_forecast_*.parquet -tiedostoja.
    """
    st.header("KNN-ennusteet")

    knn_horizon = st.radio(
        "KNN-ennustehorisontti",
        ["1h", "6h", "48h"],
        index=0,
        horizontal=True,
    )

    try:
        knn_df = load_knn_forecast(selected_segment, knn_horizon)
    except FileNotFoundError as e:
        st.warning(str(e))
        return

    # Kaistavalinnan mukaiset sarakkeet (UUSI FORMAATTI)
    # Parquetissa on nyt: speed_lane1, speed_lane2, speed, volume_lane1, volume_lane2, volume
    if lane_mode == "Pohjoiseen":
        speed_col = "speed_lane1"
        vol_col = "volume_lane1"
    elif lane_mode == "Etelään":
        speed_col = "speed_lane2"
        vol_col = "volume_lane2"
    else:  # "Yhteensä" / oletus
        speed_col = "speed"    # painotettu keskinopeus (lane1+lane2)
        vol_col = "volume"     # kokonaisvolyymi

    # ---------------- Asema ----------------
    if view_mode == "Asema":
        if selected_tms is None:
            st.info("Valitse asema sivupalkista.")
            return

        df_station = knn_df[knn_df["tmsNumber"] == selected_tms].copy()
        if df_station.empty:
            st.info("Tälle asemalle ei ole KNN-ennustetta.")
            return

        row = df_station.iloc[0]

        col1, col2, col3 = st.columns(3)
        with col1:
            st.write(
                f"**Asema:** {row.get('station_name', selected_tms)}  \n"
                f"**TMS:** {row.get('tmsNumber', selected_tms)}"
            )
            st.write(f"**Aikaleima:** {row.get('timestamp')}")

        with col2:
            if speed_col in row and not pd.isna(row[speed_col]):
                st.metric("Nopeus", f"{row[speed_col]:.1f} km/h")
            else:
                st.metric("Nopeus", "ei dataa")

        with col3:
            if vol_col in row and not pd.isna(row[vol_col]):
                st.metric("Ajoneuvoa tunnissa", f"{row[vol_col]:.0f}")
            else:
                st.metric("Määrä", "ei dataa")

        with st.expander("KNN-raakadata (asema)"):
            st.dataframe(df_station, use_container_width=True)

        # ---------------- Tieosuus ----------------
    else:
        if not corridor_tms:
            st.info("Valitse tieosuus sivupalkista.")
            return

        # Haetaan tälle tieosuudelle kuuluvat asemat KNN-parquetista
        df_corr = knn_df[knn_df["tmsNumber"].isin(corridor_tms)].copy()
        df_corr = df_corr.dropna(subset=[speed_col, vol_col])

        if df_corr.empty:
            st.info("Tälle tieosuudelle ei ole KNN-ennustetta.")
            return

        # Lasketaan aggregoitu nopeus ja määrä
        total_vol = df_corr[vol_col].sum()
        if total_vol > 0:
            weighted_speed = (df_corr[vol_col] * df_corr[speed_col]).sum() / total_vol
        else:
            weighted_speed = df_corr[speed_col].mean()

        # -------- Tieosuuden pituus km (valitun alku–loppuaseman mukaan) --------
        # Ladataan asemien koordinaatit DuckDB:stä
        meta = load_station_meta(selected_segment)
        distance_km = None

        if not meta.empty:
            meta_corr = meta[meta["tmsNumber"].isin(corridor_tms)].copy()
            if not meta_corr.empty:
                # Järjestetään samaan järjestykseen kuin corridor_tms-lista
                order_map = {t: i for i, t in enumerate(corridor_tms)}
                meta_corr["order"] = meta_corr["tmsNumber"].map(order_map)
                meta_corr = meta_corr.sort_values("order").dropna(subset=["lat", "lon"])

                if len(meta_corr) >= 2:
                    def _haversine_km(lat1, lon1, lat2, lon2) -> float:
                        R = 6371.0  # Maan säde km
                        phi1, phi2 = math.radians(lat1), math.radians(lat2)
                        dphi = math.radians(lat2 - lat1)
                        dlambda = math.radians(lon2 - lon1)
                        a = (
                            math.sin(dphi / 2) ** 2
                            + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2) ** 2
                        )
                        c = 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))
                        return R * c

                    distance_km = 0.0
                    lats = meta_corr["lat"].to_list()
                    lons = meta_corr["lon"].to_list()
                    for i in range(len(meta_corr) - 1):
                        distance_km += _haversine_km(
                            lats[i], lons[i], lats[i + 1], lons[i + 1]
                        )

        # Matka-aika ennustetulla keskinopeudella
        if (
            weighted_speed
            and weighted_speed > 0
            and distance_km is not None
        ):
            travel_time_min = distance_km / weighted_speed * 60.0
        else:
            travel_time_min = float("nan")

        # Näytetään metriikat
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Keskinopeus (KNN)", f"{weighted_speed:.1f} km/h")
        with col2:
            if distance_km is not None:
                st.metric("Tieosuuden pituus", f"{distance_km:.1f} km")
            else:
                st.metric("Tieosuuden pituus", "ei saatavilla")
        with col3:
            if isinstance(travel_time_min, (int, float)) and not pd.isna(travel_time_min):
                st.metric("Matka-aika", f"{travel_time_min:.1f} min")
            else:
                st.metric("Matka-aika", "ei laskettavissa")

        with st.expander("Asemakohtaiset KNN-ennusteet (tieosuus)"):
            st.dataframe(
                df_corr.sort_values(["timestamp", "tmsNumber"]),
                use_container_width=True,
            )



def show_xgboost_ui(
    selected_segment: str,
    view_mode: str,
    selected_tms: int | None,
    corridor_tms: list[int] | None,
    lane_mode: str,
) -> None:
    """
    XGBoost-mallin UI.

    Käyttää analyses/<segment>/xgboost_forecast_60min.parquet
                      /xgboost_forecast_6h.parquet
                      /xgboost_forecast_48h.parquet
    """
    st.header("XGBoost-ennusteet")

    xgb_horizon = st.radio(
        "XGBoost-ennustehorisontti",
        [
        #"60min", 
        #"6h", 
        "48h",
        ],
        index=0,          
        horizontal=True,
    )

    try:
        xgb_df = load_xgboost_forecast(selected_segment, xgb_horizon)
    except FileNotFoundError as e:
        st.warning(str(e))
        return

    # --------------------------------------------------------
    # Valitse sarakkeet kaistavalinnan mukaan (ennustesarakkeet)
    # --------------------------------------------------------
    # Ensisijaiset nimet (suositus: sama kuin LR-ennusteissä)
    if lane_mode == "Pohjoiseen":
        speed_p = "speed_pred_lane1"
        vol_p = "volume_pred_lane1"
    elif lane_mode == "Etelään":
        speed_p = "speed_pred_lane2"
        vol_p = "volume_pred_lane2"
    else:
        speed_p = "speed_pred_mean"
        vol_p = "volume_pred_total"

    # Fallback: jos XGBoost-parquetissa onkin eri sarakenimet
    # (esim. speed_lane1/volume_lane1 tai speed/volume)
    def _pick_first_existing(candidates: list[str]) -> str | None:
        for c in candidates:
            if c in xgb_df.columns:
                return c
        return None

    if lane_mode == "Pohjoiseen":
        speed_col = _pick_first_existing([speed_p, "speed_lane1", "speed"])
        vol_col   = _pick_first_existing([vol_p,   "volume_lane1", "volume"])
    elif lane_mode == "Etelään":
        speed_col = _pick_first_existing([speed_p, "speed_lane2", "speed"])
        vol_col   = _pick_first_existing([vol_p,   "volume_lane2", "volume"])
    else:
        speed_col = _pick_first_existing([speed_p, "speed", "speed_lane1", "speed_lane2"])
        vol_col   = _pick_first_existing([vol_p,   "volume", "volume_lane1", "volume_lane2"])

    if speed_col is None and vol_col is None:
        st.warning(
            "XGBoost-ennustedatasta ei löytynyt nopeus-/määräsarakkeita. "
            "Tarkista Parquetin sarakenimet."
        )
        with st.expander("Debug: xgb_df.columns"):
            st.write(list(xgb_df.columns))
        return

    # ---------------- Asema ----------------
    if view_mode == "Asema":
        if selected_tms is None:
            st.info("Valitse asema sivupalkista.")
            return

        df_station = xgb_df[xgb_df["tmsNumber"] == selected_tms].copy()
        if df_station.empty:
            st.info("Tälle asemalle ei ole XGBoost-ennustetta.")
            return

        df_station = df_station.sort_values("timestamp")

        col_current, col_chart = st.columns([1, 2])
        with col_current:
            row0 = df_station.iloc[0]
            st.write(
                f"**Asema:** {row0.get('station_name', selected_tms)}  \n"
                f"**TMS:** {row0.get('tmsNumber', selected_tms)}"
            )
            st.write(f"**Horisontti:** {xgb_horizon}")

            r = df_station.iloc[0]
            c1, c2 = st.columns(2)

            if speed_col and speed_col in r and not pd.isna(r[speed_col]):
                c1.metric("Nopeus", f"{r[speed_col]:.1f} km/h")
            else:
                c1.metric("Nopeus", "ei dataa")

            if vol_col and vol_col in r and not pd.isna(r[vol_col]):
                c2.metric("Ajoneuvoa tunnissa", f"{r[vol_col]:.0f}")
            else:
                c2.metric("Määrä", "ei dataa")

        with col_chart:
            st.subheader("Ennuste – asema")
            plot_cols = [c for c in [speed_col, vol_col] if c and c in df_station.columns]
            if not plot_cols:
                st.info("Ennustedatassa ei ole piirrettäviä sarakkeita.")
            else:
                st.line_chart(df_station[["timestamp"] + plot_cols].set_index("timestamp"))

        with st.expander("XGBoost-raakadata (asema)"):
            st.dataframe(df_station, use_container_width=True)

    # ---------------- Tieosuus ----------------
    else:
        if not corridor_tms:
            st.info("Valitse tieosuus sivupalkista.")
            return

        df_corr = xgb_df[xgb_df["tmsNumber"].isin(corridor_tms)].copy()
        if df_corr.empty:
            st.info("Tälle tieosuudelle ei ole XGBoost-ennustetta.")
            return

        df_corr = df_corr.sort_values("timestamp")

        # Aggregointi: nopeus = mean, määrä = sum per timestamp
        agg_dict: dict[str, str] = {}
        if speed_col and speed_col in df_corr.columns:
            agg_dict[speed_col] = "mean"
        if vol_col and vol_col in df_corr.columns:
            agg_dict[vol_col] = "sum"

        if not agg_dict:
            st.info("Ennustedatassa ei ole aggregoitavia sarakkeita.")
            return

        agg = df_corr.groupby("timestamp").agg(agg_dict).reset_index()

        st.subheader("Ennuste – tieosuus (aggregoitu)")
        chart_cols = [c for c in agg.columns if c != "timestamp"]
        st.line_chart(agg.set_index("timestamp")[chart_cols])

        with st.expander("XGBoost-raakadata (tieosuus)"):
            st.dataframe(df_corr, use_container_width=True)





# ============================================================
# Pääfunktio
# ============================================================
def main() -> None:
    """
    Streamlit-sovelluksen pääfunktio.

    Sivupalkissa:
      - Valitaan ensin malli: lineaariregressio (Christer) tai KNN (Jaakko)
      - Sitten segmentti, näkymä (asema / tieosuus), asemat ja kaista.

    Keskialueella:
      - Näytetään valitun mallin näkymä.
    """
    st.set_page_config(page_title="Projekti 2 – liikenne-ennusteet", layout="wide")
    st.title("Projekti 2 – liikenne-ennusteet")
    st.info("💡 **Neural Predictions** -sivulta pidemmän aikavälin ennusteet")


    # --------------------------------------------------------
    # Segmentit
    # --------------------------------------------------------
    segments = get_available_segments()
    if not segments:
        st.error(
            "Yhtään segmenttiä ei löytynyt hakemistosta "
            f"{ANALYSIS_DIR}. Tarkista Parquet-tiedostot."
        )
        return

    # --------------------------------------------------------
    # Sivupalkki – malli ja perusvalinnat
    # --------------------------------------------------------
    with st.sidebar:
        st.header("Malli")
        model_choice = st.radio(
            "Valitse malli:",
            ["Lineaariregressio", "KNN", "XGBoost"],
            index=0,
        )

        st.header("Valinnat")
        selected_segment = st.selectbox("Segmentti", segments)
        view_mode = st.radio("Näkymä", ["Asema", "Tieosuus"], index=0)

    # --------------------------------------------------------
    # Ladataan nykytila ja ennuste valitulle segmentille
    # (lineaariregressiota varten)
    # --------------------------------------------------------
    try:
        current_df = load_current_state(selected_segment)
    except FileNotFoundError as e:
        st.error(str(e))
        return

    try:
        forecast_df = load_forecast(selected_segment)
    except FileNotFoundError as e:
        # KNN ei tarvitse tätä, mutta LR tarvitsee
        forecast_df = pd.DataFrame()
        if model_choice == "Lineaariregressio":
            st.error(str(e))
            return

    # --------------------------------------------------------
    # Rakennetaan asemaindeksi UI-valintoja varten
    # --------------------------------------------------------
    stations = build_station_index(current_df, forecast_df, selected_segment)
    if stations.empty:
        st.warning(
            "Asemaindeksi on tyhjä – tarkista, että current_state/forecast_*.parquet "
            "sisältävät sarakkeet 'tmsNumber' ja 'station_name', "
            "ja että silver.dim_station on rakennettu data/warehouse/warehouse.duckdb -tietokantaan."
        )
        return

    station_labels = [
        f"{row.tmsNumber} – {row.station_name}"
        for row in stations.itertuples()
    ]
    label_to_tms = {
        label: row.tmsNumber
        for label, row in zip(station_labels, stations.itertuples())
    }

    # --------------------------------------------------------
    # Sivupalkin jatko: asema / tieosuus + kaistavalinta
    # --------------------------------------------------------
    if view_mode == "Asema":
        with st.sidebar:
            selected_label = st.selectbox("Asema (TMS)", station_labels)
            selected_tms = label_to_tms[selected_label]

            lane_mode = st.radio(
                "Kaista",
                ["Pohjoiseen", "Etelään", "Yhteensä"],
                index=2,
            )
        corridor_tms = None
        start_label = end_label = None
    else:
        with st.sidebar:
            st.markdown("**Tieosuus (alku–loppu-asema):**")
            if len(station_labels) >= 2:
                default_start = station_labels[0]
                default_end = station_labels[-1]
            else:
                default_start = station_labels[0]
                default_end = station_labels[0]

            start_label, end_label = st.select_slider(
                "Valitse tieosuuden alku ja loppu",
                options=station_labels,
                value=(default_start, default_end),
            )

            lane_mode = st.radio(
                "Kaista",
                ["Pohjoiseen", "Etelään", "Yhteensä"],
                index=2,
            )

        idx_start = station_labels.index(start_label)
        idx_end = station_labels.index(end_label)
        if idx_start > idx_end:
            idx_start, idx_end = idx_end, idx_start

        corridor_labels = station_labels[idx_start : idx_end + 1]
        corridor_tms = [label_to_tms[lbl] for lbl in corridor_labels]
        selected_tms = None  # ei käytetä tieosuusmoodissa

    # --------------------------------------------------------
    # Mallikohtaiset näkymät
    # --------------------------------------------------------
    if model_choice == "Lineaariregressio":
        show_linear_regression_ui(
            selected_segment=selected_segment,
            view_mode=view_mode,
            selected_tms=selected_tms,
            corridor_tms=corridor_tms,
            lane_mode=lane_mode,
            start_label=start_label,
            end_label=end_label,
            current_df=current_df,
            forecast_df=forecast_df,
        )
    elif model_choice =="KNN":
            show_knn_ui(
            selected_segment=selected_segment,
            view_mode=view_mode,
            selected_tms=selected_tms,
            corridor_tms=corridor_tms,
            lane_mode=lane_mode,
        )

    else:  # XGBoost
        show_xgboost_ui(
            selected_segment=selected_segment,
            view_mode=view_mode,
            selected_tms=selected_tms,
            corridor_tms=corridor_tms,
            lane_mode=lane_mode,
    )    


if __name__ == "__main__":
    main()
