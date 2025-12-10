#!/usr/bin/env python
"""
Train XGBoost + MLForecast models (4 per segment) from Gold-tason tauluista.

Per segment (esim. 'vt4') tämä skripti kouluttaa ja tallentaa neljä mallia:

    xgboost_speed_model_lane1.joblib   -> avg_speed_lane_1 (kaista 1)
    xgboost_volume_model_lane1.joblib  -> vehicle_count   (kaista 1)
    xgboost_speed_model_lane2.joblib   -> avg_speed_lane_2 (kaista 2)
    xgboost_volume_model_lane2.joblib  -> vehicle_count    (kaista 2)

STRICT-SETUP (sama periaate kuin notebookeissa):

- Target: y = nopeus TAI y = liikennemäärä (vehicle_count)
- Exog (strict setti, vain sellaisia featureja, jotka ovat realistisesti
  tiedettävissä myös ennustehorisontilla, esim. sääennuste + kalenteri):

    * hour_sin, hour_cos
    * weekday_sin, weekday_cos
    * month_sin, month_cos
    * is_rush_hour, is_weekend
    * is_holiday, days_to_holiday, days_from_holiday
    * temperature, precipitation, rain, snowfall
    * has_precipitation, is_freezing
    * slippery_conditions, challenging_conditions

- Emme käytä:
    * mitään Gold-taulun valmiita rolling- tai lag-sarakkeita
      (eli ei rolling_mean/std eikä lag_1h, lag_2h, ...)
    * vehicle_countia exogena silloin, kun target = vehicle_count
      (jotta malli ei “varasta” tulevaisuuden määrää itseltään)

- MLForecast huolehtii targetin menneistä arvoista sisäisesti:

    lags = [1, 2, 3, 6, 12, 24, 48]

  eli ainoat menneisyystiedot targetista tulevat näistä lags-askeleista.
  Tämä on sama idea kuin notebookien strict-versioissa.

Mallien myöhempi käyttö:

- Malleja käytetään myöhemmin esim. Streamlitissä, jossa segmenttivalinta
  (vt4, vt5, ...) valitsee oikean mallikansion.
- Ennustevaiheessa exog-data tulee Gold-tason forecast_features-taulusta,
  jonka sarakemääritys on pidetty linjassa tämän skriptin EXOG_COLS-listan
  kanssa.

Tallennuspolut:

    models/<segment>/xgboost_speed_model_lane1.joblib
    models/<segment>/xgboost_volume_model_lane1.joblib
    models/<segment>/xgboost_speed_model_lane2.joblib
    models/<segment>/xgboost_volume_model_lane2.joblib

Lisäys:

- Ennusteet tallennetaan myös Parquet-tiedostoina:

    dbt_warehouse/analyses/<segment>/xgboost_forecast_60min.parquet
    dbt_warehouse/analyses/<segment>/xgboost_forecast_6h.parquet
    dbt_warehouse/analyses/<segment>/xgboost_forecast_24h.parquet
"""

from pathlib import Path
from typing import List

import duckdb
import pandas as pd
import joblib
import xgboost as xgb
from mlforecast import MLForecast


# =============================================================================
# 1) PERUSASETUKSET JA GLOBAALIT KONSTANTIT
# =============================================================================

# Skripti sijaitsee notebooks/-hakemistossa, joten PROJECT_DIR = projektin juuri
PROJECT_DIR = Path(__file__).resolve().parent.parent

# DuckDB-warehouse, josta Gold-taulut luetaan
DB_PATH = PROJECT_DIR / "data" / "warehouse" / "warehouse.duckdb"

# Kansion juuri, jonne joblib-mallit tallennetaan
MODELS_ROOT = PROJECT_DIR / "models"

# Kansion juuri, jonne XGBoost-ennusteiden Parquetit tallennetaan
ANALYSES_ROOT = PROJECT_DIR / "dbt_warehouse" / "analyses"

# Segmentit, joille mallit koulutetaan – voidaan laajentaa vt5, vt6, ...
SEGMENTS = ["vt4"]

# Strict exog -sarakkeet (sama logiikka kuin notebookeissa).
# TÄRKEÄÄ:
# - Näiden pitää vastata sekä Gold-lane-taulujen sarakkeita
#   että forecast_features-taulun sarakkeita, jotta train-serve
#   -alignment säilyy.
EXOG_COLS: List[str] = [
    # aika + kalenteri (sykliset + flagit)
    "hour_sin",
    "hour_cos",
    "weekday_sin",
    "weekday_cos",
    "month_sin",
    "month_cos",
    "is_rush_hour",
    "is_weekend",

    # pyhät
    "is_holiday",
    "days_to_holiday",
    "days_from_holiday",

    # sää + johdetut flagit
    "temperature",
    "precipitation",
    "rain",
    "snowfall",
    "has_precipitation",
    "is_freezing",
    "slippery_conditions",
    "challenging_conditions",
]


def make_xgb_model() -> xgb.XGBRegressor:
    """
    Palauta XGBoost-regressori, jonka hyperparametrit vastaavat
    notebookien strict-setupia.

    Tämä funktio pitää kaikki mallit yhtenäisinä:
      - sama max_depth, n_estimators jne.
      - jos hyperparametreja halutaan muuttaa, muutos tehdään
        keskitetysti tähän.
    """
    return xgb.XGBRegressor(
        n_estimators=400,
        max_depth=8,
        n_jobs=-1,
        tree_method="hist",
        random_state=42,
    )


# =============================================================================
# 2) DUCKDB-YHTEYS JA GOLD-DATAN LUKU
# =============================================================================

def get_con() -> duckdb.DuckDBPyConnection:
    """
    Avaa DuckDB-yhteyden warehouseen (read-only-tilassa).

    Palauttaa:
        DuckDBPyConnection-olion, jota käytetään Gold-taulujen lukemiseen.
    """
    return duckdb.connect(str(DB_PATH), read_only=True)


def load_lane_data(
    con: duckdb.DuckDBPyConnection,
    segment: str,
    lane: int,
) -> pd.DataFrame:
    """
    Lue gold.traffic_and_weather_lane{lane} -data yhdelle segmentille (esim. vt4).

    Sisältää:
        - t.tms_number
        - t.ts_hour
        - t.vehicle_count
        - t.avg_speed_lane_1 / t.avg_speed_lane_2 (kaistan mukaan)
        - STRICT-exog: EXOG_COLS

    Ei sisällä:
        - rollingeja (ma_*, rolling_std_*)
        - valmiita lag-sarakkeita (lag_1h_*, lag_2h_*)

    Parametrit:
        con     : DuckDB-yhteys
        segment : segmentin lyhenne, esim. 'vt4'
        lane    : 1 tai 2

    Palauttaa:
        Pandas DataFrame, jossa yksi rivi per (asema, ts_hour).
    """

    if lane == 1:
        speed_col = "avg_speed_lane_1"
        table_name = "gold.traffic_and_weather_lane1"
    elif lane == 2:
        speed_col = "avg_speed_lane_2"
        table_name = "gold.traffic_and_weather_lane2"
    else:
        raise ValueError("lane must be 1 or 2")

    # SELECT-lista kootaan EXOG_COLS-listan perusteella,
    # jotta train-serve alignment pysyy yhdenmukaisena.
    select_cols = [
        "t.tms_number",
        "t.ts_hour",
        "t.vehicle_count",
        f"t.{speed_col}",
    ] + [f"t.{col}" for col in EXOG_COLS]

    select_sql = ",\n        ".join(select_cols)

    sql = f"""
        SELECT
        {select_sql}
        FROM {table_name} AS t
        JOIN silver.dim_station s
          ON t.tms_number = s.tms_number
        WHERE LOWER(split_part(s.station_name, '_', 1)) = ?
        ORDER BY t.tms_number, t.ts_hour
    """

    df = con.execute(sql, [segment.lower()]).df()

    if df.empty:
        raise RuntimeError(f"No data for segment={segment}, lane={lane}")

    print(
        f"[Segment={segment} | Lane={lane}] "
        f"Loaded {len(df)} rows, {df['tms_number'].nunique()} stations."
    )

    return df


# =============================================================================
# 2B) FORECAST-FEATUREIDEN LUKU (24H ENNUSTEITA VARTEN)
# =============================================================================

def load_forecast_features(
    con: duckdb.DuckDBPyConnection,
    segment: str,
) -> pd.DataFrame:
    """
    Lue forecast_features-data seuraaville 24 tunnille yhdelle segmentille.

    Lähde:
        gold.forecast_features + silver.dim_station

    Palauttaa:
        DataFrame, jossa:
            - tms_number
            - ts_hour (tulevat tunnit, > now() ja <= now() + 24h)
            - station_name
            - kaikki EXOG_COLS (sama schema kuin koulutuksessa)
    """
    sql = """
        SELECT
            f.*,
            s.station_name
        FROM gold.forecast_features AS f
        JOIN silver.dim_station AS s
          ON f.tms_number = s.tms_number
        WHERE LOWER(split_part(s.station_name, '_', 1)) = ?
          AND f.ts_hour > now()
          AND f.ts_hour <= now() + INTERVAL '24 hours'
        ORDER BY f.tms_number, f.ts_hour
    """
    df = con.execute(sql, [segment.lower()]).df()

    if df.empty:
        raise RuntimeError(f"No forecast_features rows for segment={segment}")

    print(
        f"[Segment={segment}] Loaded forecast_features: "
        f"{len(df)} rows, {df['tms_number'].nunique()} stations, "
        f"{df['ts_hour'].nunique()} future hours."
    )

    return df


# =============================================================================
# 3) MLFORECAST-DATAN VALMISTELU (ID, AIKA, TARGET, EXOG)
# =============================================================================

def prepare_mlforecast_df(
    df: pd.DataFrame,
    lane: int,
    target_col: str,
) -> pd.DataFrame:
    """
    Muokkaa DuckDB:stä luetun DataFramen MLForecast-yhteensopivaksi.

    Odottaa sarakkeet:
        - tms_number
        - ts_hour
        - target_col (avg_speed_lane_{lane} TAI vehicle_count)
        - kaikki EXOG_COLS

    Muuntaa:
        - unique_id  = tms_number
        - ds         = ts_hour
        - y          = target_col

    Lisäksi:
        - varmistaa, että ds on datetime
        - muuntaa targetin ja exogit numeerisiksi (errors='coerce')
        - pudottaa rivit, joissa y TAI jokin exog on NaN

    Palauttaa:
        DataFrame, jossa sarakkeet:
            'unique_id', 'ds', 'y' + EXOG_COLS
        Rivit on sortattu (unique_id, ds) mukaan.
    """

    if target_col not in df.columns:
        raise ValueError(f"Target column {target_col} not found for lane={lane}")

    df = df.copy()

    # Nimetään sarakkeet MLForecast-formaattiin
    df = df.rename(columns={
        "tms_number": "unique_id",
        "ts_hour": "ds",
        target_col: "y",
    })

    # Aikaleima oikeaan tyyppiin
    df["ds"] = pd.to_datetime(df["ds"])

    # Varmistetaan, että target ja kaikki exogit ovat numeerisia
    for col in ["y"] + EXOG_COLS:
        if col not in df.columns:
            raise ValueError(f"Expected exog column {col} missing for lane={lane}")
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # Pudotetaan rivit, joissa target tai jokin exog on NaN
    before = len(df)
    df = df.dropna(subset=["y"] + EXOG_COLS)
    after = len(df)

    print(
        f"[Lane={lane} | target={target_col}] "
        f"Dropped {before - after} rows with NaNs, "
        f"{after} rows remain, {df['unique_id'].nunique()} stations."
    )

    df = df.sort_values(["unique_id", "ds"]).reset_index(drop=True)
    return df


# =============================================================================
# 4) MLFORECAST + XGBOOST -KOULUTUS (GLOBAALI MALLI) JA TALLENNUS
# =============================================================================

def train_mlforecast_global(
    df: pd.DataFrame,
    label: str,
) -> MLForecast:
    """
    Kouluta globaali MLForecast + XGBoost -malli yhdelle targetille.

    Parametrit:
        df    : DataFrame, jossa sarakkeet ['unique_id', 'ds', 'y'] + EXOG_COLS.
                Sisältää kaikkien vt4-asemien aikasarjat peräkkäin.
        label : Tekstilabel logitusta varten (esim. 'vt4_lane2_speed').

    Malli:
        - MLForecast(models=[XGBRegressor], freq='h')
        - lags=[1, 2, 3, 6, 12, 24, 48]
        - ei lag_transforms (strict-versio, ei rolling std:ia y:lle)

    Palauttaa:
        MLForecast-olion, johon sisäinen XGBRegressor on istutettu.
    """

    print(f"[{label}] Training global MLForecast + XGBoost model...")

    model = MLForecast(
        models=[make_xgb_model()],
        freq="h",
        lags=[1, 2, 3, 6, 12, 24, 48],
        # Ei lag_transforms tässä strict-versiossa – vältetään
        # monimutkaisia target-rolling-window -featureja
        # tässä baseline-mallissa.
    )

    train_full = df[["unique_id", "ds", "y"] + EXOG_COLS]

    model.fit(
        train_full,
        static_features=[],   # ei station-metadataa mukana tässä versiossa
        as_numpy=True,       # nopeampi, mlforecast muuntaa NumPyksi
    )

    print(f"[{label}] Model trained.")
    return model


def save_model(
    model: MLForecast,
    segment: str,
    filename: str,
) -> None:
    """
    Tallenna MLForecast-malli joblib-muodossa segmentin omaan hakemistoon.

    Hakemistorakenne:
        models/<segment>/<filename>

    Esimerkkejä filename-arvoista:
        "xgboost_speed_model_lane1.joblib"
        "xgboost_volume_model_lane1.joblib"
        "xgboost_speed_model_lane2.joblib"
        "xgboost_volume_model_lane2.joblib"
    """

    seg_model_dir = MODELS_ROOT / segment
    seg_model_dir.mkdir(parents=True, exist_ok=True)

    path = seg_model_dir / filename
    joblib.dump(model, path)
    print(f"[{segment}] Saved model -> {path}")


# =============================================================================
# 4B) XGBOOST-ENNUSTEIDEN GENEROINTI JA TALLENNUS PARQUETTINA
# =============================================================================

def export_xgboost_forecasts(
    segment: str,
    forecast_df: pd.DataFrame,
    model_l1_speed: MLForecast,
    model_l1_volume: MLForecast,
    model_l2_speed: MLForecast,
    model_l2_volume: MLForecast,
) -> None:
    """
    Luo XGBoost + MLForecast -ennusteet seuraaville 24 tunnille ja tallenna
    ne Parquet-tiedostoihin:

        dbt_warehouse/analyses/<segment>/xgboost_forecast_24h.parquet
        dbt_warehouse/analyses/<segment>/xgboost_forecast_6h.parquet
        dbt_warehouse/analyses/<segment>/xgboost_forecast_60min.parquet

    Sarakerakenne (sama kuin Ridge-versiossa):

        - tmsNumber
        - station_name
        - timestamp
        - speed_pred          (speed_pred_mean)
        - volume_pred         (volume_pred_total)
        - speed_pred_lane1
        - volume_pred_lane1
        - speed_pred_lane2
        - volume_pred_lane2
        - speed_pred_mean
        - volume_pred_total

    Tärkeä muutos aiempaan:

    - Emme enää rakenna X_df:ää itse id × time -ruudukon perusteella.
    - Sen sijaan annamme MLForecastin generoida tulevan ruudukon
      `make_future_dataframe(h)`-kutsulla ja mergeämme exogit siihen.
    - Näin MLForecast saa täsmälleen sen rakenteen, jota se odottaa
      → ei enää "Found missing inputs in X_df" -virhettä.
    """

    df = forecast_df.copy()
    df["ts_hour"] = pd.to_datetime(df["ts_hour"])

    # Kuinka monta tulevaa tuntia forecast_features taulu sisältää (esim. 24)
    horizon = df["ts_hour"].nunique()
    print(f"[{segment}] XGBoost forecast horizon (hours) = {horizon}")

    # Exog-future: ennustevaiheessa käytettävä sää + kalenteri
    # (struct: unique_id, ds, EXOG_COLS)
    future_exog = df[["tms_number", "ts_hour"] + EXOG_COLS].copy()
    future_exog = future_exog.rename(
        columns={"tms_number": "unique_id", "ts_hour": "ds"}
    )
    future_exog["ds"] = pd.to_datetime(future_exog["ds"])

    # Pieni apufunktio: noutaa MLForecast.predictin tuottamasta DataFramesta
    # ainoan "arvosarakkeen" (ei 'unique_id' eikä 'ds') ja nimeää sen halutuksi.
    def _rename_pred_col(pred_df: pd.DataFrame, new_name: str) -> pd.DataFrame:
        value_cols = [
            c for c in pred_df.columns
            if c not in ("unique_id", "ds")
        ]
        if len(value_cols) != 1:
            raise RuntimeError(
                f"Unexpected prediction columns {value_cols} for {new_name}. "
                "Expected exactly one prediction column."
            )
        return pred_df.rename(columns={value_cols[0]: new_name})

    # ---------------------------------------------------------------------
    # 1) Generoidaan tulevien aikaleimojen ruudukko jokaiselle mallille
    #    MLForecast.make_future_dataframe(h) käyttää treenissä nähtyjä:
    #      - unique_id:it
    #      - viimeistä havaintoa (ds) per id
    #      - freq='h'
    #
    #    Lopputulos: jokaiselle treenissä olleelle id:lle h riviä tulevaisuuteen.
    #    Tämä on täsmälleen se rakenne, jota predict(h, X_df=...) edellyttää.
    # ---------------------------------------------------------------------

    def make_X_for_model(model: MLForecast) -> pd.DataFrame:
        """
        Luo X_df mallille:
          - future_idx: MLForecastin generoima (unique_id, ds)-ruudukko
          - merged: liitetään forecast_features-exogit future_idx:ään
        """
        future_idx = model.make_future_dataframe(h=horizon)
        merged = future_idx.merge(
            future_exog,
            on=["unique_id", "ds"],
            how="left",
        )
        # Varmistetaan sarakkeet oikeassa järjestyksessä
        cols = ["unique_id", "ds"] + EXOG_COLS
        missing = [c for c in cols if c not in merged.columns]
        if missing:
            raise RuntimeError(
                f"Missing exog columns for XGBoost forecast: {missing}"
            )
        return merged[cols]

    # Lane 1 – SPEED
    X_l1_speed = make_X_for_model(model_l1_speed)
    preds_l1_speed = model_l1_speed.predict(
        h=horizon,
        X_df=X_l1_speed,
    )
    preds_l1_speed = _rename_pred_col(preds_l1_speed, "speed_pred_lane1")

    # Lane 1 – VOLUME
    X_l1_volume = make_X_for_model(model_l1_volume)
    preds_l1_volume = model_l1_volume.predict(
        h=horizon,
        X_df=X_l1_volume,
    )
    preds_l1_volume = _rename_pred_col(preds_l1_volume, "volume_pred_lane1")

    # Lane 2 – SPEED
    X_l2_speed = make_X_for_model(model_l2_speed)
    preds_l2_speed = model_l2_speed.predict(
        h=horizon,
        X_df=X_l2_speed,
    )
    preds_l2_speed = _rename_pred_col(preds_l2_speed, "speed_pred_lane2")

    # Lane 2 – VOLUME
    X_l2_volume = make_X_for_model(model_l2_volume)
    preds_l2_volume = model_l2_volume.predict(
        h=horizon,
        X_df=X_l2_volume,
    )
    preds_l2_volume = _rename_pred_col(preds_l2_volume, "volume_pred_lane2")

    # ---------------------------------------------------------------------
    # 2) Yhdistetään ennusteet yhteen DataFrameen
    #
    #    Perusruudukko:
    #      - käytetään esim. lane1_speed-prediktioiden (unique_id, ds) pohjana
    #      - mergeämme muut ennusteet ja station_name + tmsNumber & timestamp
    # ---------------------------------------------------------------------
    base = preds_l1_speed[["unique_id", "ds"]].copy()

    def merge_preds(df_base, preds, col_name: str) -> pd.DataFrame:
        """
        Yhdistä yhden targetin ennusteet (preds) perusdataan (df_base).

        Oletus:
            preds sisältää sarakkeet:
                - unique_id
                - ds
                - <col_name>
        """
        tmp = preds[["unique_id", "ds", col_name]].copy()
        return df_base.merge(
            tmp,
            on=["unique_id", "ds"],
            how="left",
        )

    base = merge_preds(base, preds_l1_speed, "speed_pred_lane1")
    base = merge_preds(base, preds_l1_volume, "volume_pred_lane1")
    base = merge_preds(base, preds_l2_speed, "speed_pred_lane2")
    base = merge_preds(base, preds_l2_volume, "volume_pred_lane2")

    # Liitetään station_name ja varsinainen timestamp forecast_featuresistä.
    # HUOM:
    #  - future_idx:n ds voi olla eri kuin forecast_features.ts_hour, jos
    #    treenidatan viimeinen havainto ei ole täsmälleen "nyt".
    #  - Tämän MVP-version osalta oletamme, että erot ovat pienet, ja
    #    yhdistämme lähimmän/ensimmäisen osuman per (unique_id, ds)-pari.
    ff_for_join = forecast_df.rename(
        columns={"tms_number": "unique_id", "ts_hour": "ds"}
    )[["unique_id", "ds", "station_name"]].drop_duplicates()

    base = base.merge(
        ff_for_join,
        on=["unique_id", "ds"],
        how="left",
    )

    # Aggregoidut ennusteet:
    #  - nopeus = lane1 ja lane2 keskiarvo
    #  - määrä  = lane1 + lane2 summa
    base["speed_pred_mean"] = base[
        ["speed_pred_lane1", "speed_pred_lane2"]
    ].mean(axis=1)

    base["volume_pred_total"] = (
        base["volume_pred_lane1"].fillna(0.0)
        + base["volume_pred_lane2"].fillna(0.0)
    )

    # Taaksepäin yhteensopivat sarakkeet
    base["speed_pred"] = base["speed_pred_mean"]
    base["volume_pred"] = base["volume_pred_total"]

    # Uudelleennimeä sarakkeet Streamlit-käyttöä varten
    out_df = base.rename(
        columns={
            "unique_id": "tmsNumber",
            "ds": "timestamp",
        }
    )[
        [
            "tmsNumber",
            "station_name",
            "timestamp",
            "speed_pred",
            "volume_pred",
            "speed_pred_lane1",
            "volume_pred_lane1",
            "speed_pred_lane2",
            "volume_pred_lane2",
            "speed_pred_mean",
            "volume_pred_total",
        ]
    ].copy()

    out_df["timestamp"] = pd.to_datetime(out_df["timestamp"])

    # ---------------------------------------------------------------------
    # 3) Tallennus Parquetiksi (24h, 6h, 60min)
    # ---------------------------------------------------------------------
    out_dir = ANALYSES_ROOT / segment
    out_dir.mkdir(parents=True, exist_ok=True)

    # 24h – koko horisontti
    path_24 = out_dir / "xgboost_forecast_24h.parquet"
    out_df.to_parquet(path_24, index=False)
    print(f"[{segment}] Wrote {path_24}")

    # 6h – ensimmäiset 6 tuntia
    first_ts = out_df["timestamp"].min()
    ts_6h = first_ts + pd.Timedelta(hours=6)
    df_6h = out_df[
        (out_df["timestamp"] >= first_ts)
        & (out_df["timestamp"] < ts_6h)
    ]
    path_6h = out_dir / "xgboost_forecast_6h.parquet"
    df_6h.to_parquet(path_6h, index=False)
    print(f"[{segment}] Wrote {path_6h}")

    # 60min – ensimmäinen tunti
    ts_1h = first_ts + pd.Timedelta(hours=1)
    df_60 = out_df[
        (out_df["timestamp"] >= first_ts)
        & (out_df["timestamp"] < ts_1h)
    ]
    path_60 = out_dir / "xgboost_forecast_60min.parquet"
    df_60.to_parquet(path_60, index=False)
    print(f"[{segment}] Wrote {path_60}")


# =============================================================================
# 5) PÄÄFUNKTIO – KÄY LÄPI SEGMENTIT JA LANET 1/2
# =============================================================================

def main() -> None:
    """
    Pääajologiikka:

    Jokaiselle SEGMENTS-listan segmentille (esim. 'vt4'):

        1) Lue Gold-lane1-data (traffic_and_weather_lane1)
        2) Valmistele MLForecast-data (target + exog) nopeudelle ja määrälle
        3) Kouluta globaalit mallit:
            - speed (avg_speed_lane_1)
            - volume (vehicle_count)
        4) Tallenna mallit models/<segment>/ -hakemistoon

        5) Toista sama lane2:lle (avg_speed_lane_2 + vehicle_count)

        6) Lue forecast_features (24h) ja generoi XGBoost-ennusteet
           -> tallenna Parquet-tiedostoiksi:

               dbt_warehouse/analyses/<segment>/xgboost_forecast_60min.parquet
               dbt_warehouse/analyses/<segment>/xgboost_forecast_6h.parquet
               dbt_warehouse/analyses/<segment>/xgboost_forecast_24h.parquet
    """

    print("=" * 72)
    print("XGBoost + MLForecast TRAINING PIPELINE (4 models per segment)")
    print("=" * 72)
    print("DB_PATH:       ", DB_PATH)
    print("MODELS_ROOT:   ", MODELS_ROOT)
    print("ANALYSES_ROOT: ", ANALYSES_ROOT)
    print("SEGMENTS:      ", SEGMENTS)
    print()

    con = get_con()

    for segment in SEGMENTS:
        print("\n" + "=" * 72)
        print(f"Segment: {segment}")
        print("=" * 72)

        # ------------------------------------------------------------
        # Lane 1: lataa data + kouluta SPEED ja VOLUME
        # ------------------------------------------------------------
        df_lane1 = load_lane_data(con, segment=segment, lane=1)

        # Lane 1 – SPEED (avg_speed_lane_1)
        df_l1_speed = prepare_mlforecast_df(
            df=df_lane1,
            lane=1,
            target_col="avg_speed_lane_1",
        )
        model_l1_speed = train_mlforecast_global(
            df=df_l1_speed,
            label=f"{segment}_lane1_speed",
        )
        save_model(
            model_l1_speed,
            segment=segment,
            filename="xgboost_speed_model_lane1.joblib",
        )

        # Lane 1 – VOLUME (vehicle_count)
        df_l1_volume = prepare_mlforecast_df(
            df=df_lane1,
            lane=1,
            target_col="vehicle_count",
        )
        model_l1_volume = train_mlforecast_global(
            df=df_l1_volume,
            label=f"{segment}_lane1_volume",
        )
        save_model(
            model_l1_volume,
            segment=segment,
            filename="xgboost_volume_model_lane1.joblib",
        )

        # ------------------------------------------------------------
        # Lane 2: lataa data + kouluta SPEED ja VOLUME
        # ------------------------------------------------------------
        df_lane2 = load_lane_data(con, segment=segment, lane=2)

        # Lane 2 – SPEED (avg_speed_lane_2)
        df_l2_speed = prepare_mlforecast_df(
            df=df_lane2,
            lane=2,
            target_col="avg_speed_lane_2",
        )
        model_l2_speed = train_mlforecast_global(
            df=df_l2_speed,
            label=f"{segment}_lane2_speed",
        )
        save_model(
            model_l2_speed,
            segment=segment,
            filename="xgboost_speed_model_lane2.joblib",
        )

        # Lane 2 – VOLUME (vehicle_count)
        df_l2_volume = prepare_mlforecast_df(
            df=df_lane2,
            lane=2,
            target_col="vehicle_count",
        )
        model_l2_volume = train_mlforecast_global(
            df=df_l2_volume,
            label=f"{segment}_lane2_volume",
        )
        save_model(
            model_l2_volume,
            segment=segment,
            filename="xgboost_volume_model_lane2.joblib",
        )

        # ------------------------------------------------------------
        # Ennusteen generointi forecast_features-taulusta ja tallennus Parquetiksi
        # ------------------------------------------------------------
        print("\n[Forecast] Loading forecast_features and exporting XGBoost forecasts...")
        forecast_df = load_forecast_features(con, segment=segment)

        export_xgboost_forecasts(
            segment=segment,
            forecast_df=forecast_df,
            model_l1_speed=model_l1_speed,
            model_l1_volume=model_l1_volume,
            model_l2_speed=model_l2_speed,
            model_l2_volume=model_l2_volume,
        )

    print("\n" + "=" * 72)
    print("All XGBoost + MLForecast models trained and saved.")
    print("XGBoost forecasts written to dbt_warehouse/analyses/<segment>/")
    print("=" * 72)


if __name__ == "__main__":
    main()
