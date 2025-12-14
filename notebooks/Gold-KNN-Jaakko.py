#!/usr/bin/env python3
"""
KNN-mallit vt4:n TMS-asemille (lane 1 + lane 2)
===============================================

Laajennettu versio:
- Lataa lane1 ja lane2 datan omista tauluistaan
- Lisää targetit lane1:lle ja lane2:lle (1h, 6h, 48h)
- Treenaa KNN-mallit lane1 ja lane2 ennusteille
- Exporttaa ennusteet ja current_state sisältäen lane1 + lane2
- Laskee yhteisnopeuden painotettuna keskinopeutena:
      speed = (v1*s1 + v2*s2) / (v1 + v2)
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, Tuple

import duckdb
import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.neighbors import KNeighborsRegressor

# ============================================================
# KONFIGURAATIO
# ============================================================
DEBUG_TMS_EXPORT = False
SEGMENT = "vt4"

PROJECT_DIR = Path(__file__).resolve().parent.parent

DB_PATH = PROJECT_DIR / "data" / "warehouse" / "warehouse.duckdb"
ANALYSES_ROOT = PROJECT_DIR / "dbt_warehouse" / "analyses"
MODELS_ROOT = PROJECT_DIR / "models"

KNN_MODELS_ROOT = MODELS_ROOT / "knn"


# ============================================================
# HYPERPARAMETRIT (SAMAT MOLEMMILLE KAISTOILLE)
# ============================================================

WEIGHTS_1H = {
    "lag_1h_avg_speed": 16.0,
    "lag_2h_avg_speed": 16.0,
    "lag_3h_avg_speed": 14.0,
    "ma_1h_vehicle_count": 1.0,
    "ma_3h_vehicle_count": 3.0,
    "ma_5h_vehicle_count": 5.0,
}
K_1H = 9

WEIGHTS_6H = {
    "lag_1h_avg_speed": 12.0,
    "lag_2h_avg_speed": 10.0,
    "lag_3h_avg_speed": 8.0,
    "ma_1h_vehicle_count": 1.0,
    "ma_3h_vehicle_count": 1.0,
    "ma_5h_vehicle_count": 2.5,
}
K_6H = 23

WEIGHTS_48H = {
    "lag_1h_avg_speed": 5.0,
    "lag_2h_avg_speed": 9.0,
    "lag_3h_avg_speed": 0.5,
    "ma_1h_vehicle_count": 0.5,
    "ma_3h_vehicle_count": 7.0,
    "ma_5h_vehicle_count": 7.0,
}
K_48H = 43


# ============================================================
# DUCKDB-YHTEYS
# ============================================================

def get_connection():
    if not DB_PATH.exists():
        raise FileNotFoundError(f"DuckDB ei löytynyt: {DB_PATH}")
    return duckdb.connect(DB_PATH.as_posix(), read_only=True)


# ============================================================
# HISTORIAN LATAUS (LANE1 + LANE2)
# ============================================================

def load_history_for_tms(con, tms_number: int) -> pd.DataFrame:
    """
    Ladataan lane1 ja lane2 taulut ja yhdistetään ne timestampin mukaan.
    """

    sql_lane1 = """
        SELECT
            t.tms_number,
            t.ts_hour,
            t.vehicle_count AS volume_lane1,
            t.avg_speed_lane_1 AS speed_lane1,
            t.lag_1h_avg_speed_lane1 AS lag_1h_avg_speed,
            t.lag_2h_avg_speed_lane1 AS lag_2h_avg_speed,
            t.lag_3h_avg_speed_lane1 AS lag_3h_avg_speed,
            t.ma_1h_vehicle_count,
            t.ma_3h_vehicle_count,
            t.ma_5h_vehicle_count,
            t.hour_sin, t.hour_cos,
            t.weekday_sin, t.weekday_cos,
            t.month_sin, t.month_cos,
            t.temperature,
            t.precipitation,
            t.wind_speed_10m,
            s.station_name
        FROM gold.traffic_and_weather_lane1 t
        LEFT JOIN silver.dim_station s
          ON t.tms_number = s.tms_number
        WHERE t.tms_number = ?
    """

    sql_lane2 = """
        SELECT
            t.ts_hour,
            t.vehicle_count AS volume_lane2,
            t.avg_speed_lane_2 AS speed_lane2,
            t.lag_1h_avg_speed_lane2,
            t.lag_2h_avg_speed_lane2,
            t.lag_3h_avg_speed_lane2,
            t.ma_1h_vehicle_count AS ma_1h_vehicle_count_l2,
            t.ma_3h_vehicle_count AS ma_3h_vehicle_count_l2,
            t.ma_5h_vehicle_count AS ma_5h_vehicle_count_l2
        FROM gold.traffic_and_weather_lane2 t
        WHERE t.tms_number = ?
    """

    df1 = con.execute(sql_lane1, [tms_number]).df()
    df2 = con.execute(sql_lane2, [tms_number]).df()

    if df1.empty:
        raise RuntimeError("Lane1 data puuttuu.")
    if df2.empty:
        raise RuntimeError("Lane2 data puuttuu.")

    df = df1.merge(df2, on="ts_hour", how="left")

    # Yhteisvolyymi
    df["volume_total"] = df["volume_lane1"] + df["volume_lane2"]

    return df.sort_values("ts_hour")


# ============================================================
# FEATURET & TARGETIT
# ============================================================

FEATURE_COLS = [
    # Lane1
    "lag_1h_avg_speed",
    "lag_2h_avg_speed",
    "lag_3h_avg_speed",
    "ma_1h_vehicle_count",
    "ma_3h_vehicle_count",
    "ma_5h_vehicle_count",
    "speed_lane1",
    "volume_lane1",

    # Lane2
    "lag_1h_avg_speed_lane2",
    "lag_2h_avg_speed_lane2",
    "lag_3h_avg_speed_lane2",
    "ma_1h_vehicle_count_l2",
    "ma_3h_vehicle_count_l2",
    "ma_5h_vehicle_count_l2",
    "speed_lane2",
    "volume_lane2",

    # Common
    "hour_sin", "hour_cos",
    "weekday_sin", "weekday_cos",
    "month_sin", "month_cos",
    "temperature",
    "precipitation",
    "wind_speed_10m",
]


def add_targets(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    # Lane1
    df["target_speed_1h_l1"] = df["speed_lane1"].shift(-1)
    df["target_volume_1h_l1"] = df["volume_lane1"].shift(-1)

    df["target_speed_6h_l1"] = df["speed_lane1"].shift(-6)
    df["target_volume_6h_l1"] = df["volume_lane1"].shift(-6)

    df["target_speed_48h_l1"] = df["speed_lane1"].shift(-48)
    df["target_volume_48h_l1"] = df["volume_lane1"].shift(-48)

    # Lane2
    df["target_speed_1h_l2"] = df["speed_lane2"].shift(-1)
    df["target_volume_1h_l2"] = df["volume_lane2"].shift(-1)

    df["target_speed_6h_l2"] = df["speed_lane2"].shift(-6)
    df["target_volume_6h_l2"] = df["volume_lane2"].shift(-6)

    df["target_speed_48h_l2"] = df["speed_lane2"].shift(-48)
    df["target_volume_48h_l2"] = df["volume_lane2"].shift(-48)

    return df


# ============================================================
# KNN-MALLIT
# ============================================================

def apply_weights(X: pd.DataFrame, weights: Dict[str, float]):
    Xw = X.copy()
    for col, w in weights.items():
        if col in Xw.columns:
            Xw[col] = Xw[col] * w
    return Xw


def train_knn(df, target_speed, target_volume, weights, k, label):
    """
    Treenaa KNN-mallin annetulle horisontille (speed ja volume).
    Korjattu versio:
    - käyttää parametria 'k'
    - pienentää k = min(k, treenidatan koko)
    - ei kaadu pienten datamäärien kanssa
    """

    # Puhdistetaan data: featuret + targetit eivät saa olla NaN
    dfm = df.dropna(subset=FEATURE_COLS + [target_speed, target_volume])
    if dfm.empty:
        raise RuntimeError(f"Ei dataa mallille {label}")

    # Featuret ja targetit
    X = dfm[FEATURE_COLS]
    y_s = dfm[target_speed].values
    y_v = dfm[target_volume].values

    # Ajallinen 80/20 splitti
    split = int(len(dfm) * 0.8)
    Xtr, Xte = X.iloc[:split], X.iloc[split:]
    ystr, yste = y_s[:split], y_s[split:]
    yvtr, yvte = y_v[:split], y_v[split:]

    # --- Estä tilanne: KNN k > treenidatan koko ---
    k = min(k, len(Xtr))

    # Painotetut featuret
    Xtrw = apply_weights(Xtr, weights)
    Xtew = apply_weights(Xte, weights)

    # --- Testimallit (metriikat) ---
    model_s_tmp = KNeighborsRegressor(n_neighbors=k, weights="distance")
    model_s_tmp.fit(Xtrw, ystr)
    pred_s = model_s_tmp.predict(Xtew)

    model_v_tmp = KNeighborsRegressor(n_neighbors=k, weights="distance")
    model_v_tmp.fit(Xtrw, yvtr)
    pred_v = model_v_tmp.predict(Xtew)

    # Tulosta metriikat
    print(f"\n== {label} ==")
    print("Speed   MAE:", mean_absolute_error(yste, pred_s))
    print("Volume  MAE:", mean_absolute_error(yvte, pred_v))

    # --- Lopulliset mallit koko datasetillä ---
    Xw = apply_weights(X, weights)

    model_s = KNeighborsRegressor(n_neighbors=k, weights="distance")
    model_s.fit(Xw, y_s)

    model_v = KNeighborsRegressor(n_neighbors=k, weights="distance")
    model_v.fit(Xw, y_v)

    return model_s, model_v



# ============================================================
# ENNUSTEEN TEKO
# ============================================================

def make_forecast_row_multi(
    df,
    model_l1_speed,
    model_l1_vol,
    model_l2_speed,
    model_l2_vol,
    weights,
    horizon_hours,
):
    """
    Tekee yhden ennusterivin lane1 + lane2 -malleilla.
    Palauttaa DataFrame-rivin (yksi rivi).
    """
    df2 = df.dropna(subset=FEATURE_COLS).copy()
    last = df2.tail(1).iloc[0]

    ts_pred = pd.to_datetime(last["ts_hour"]) + pd.Timedelta(hours=horizon_hours)

    X = pd.DataFrame([last[FEATURE_COLS].to_dict()])
    Xw = apply_weights(X, weights)

    # Ennusteet kaistoille
    s1 = float(model_l1_speed.predict(Xw)[0])
    v1 = float(model_l1_vol.predict(Xw)[0])

    s2 = float(model_l2_speed.predict(Xw)[0])
    v2 = float(model_l2_vol.predict(Xw)[0])

    # --- Fallback 1: jos lane2 puuttuu ---
    # Jos jompikumpi lane2 ennusteista on NaN → käytetään lane1 ennusteita
    if pd.isna(s2) or pd.isna(v2):
        s_total = s1
        v_total = v1

    else:
        # --- Molemmat kaistat löytyvät ---
        if (v1 + v2) > 0:
            s_total = (s1 * v1 + s2 * v2) / (v1 + v2)
        else:
        # jos volyymit ovat 0 → käytetään keskiarvoa
            s_total = (s1 + s2) / 2

        v_total = v1 + v2


    row = {
        "tmsNumber": int(last["tms_number"]),
        "station_name": last.get("station_name"),

        "timestamp": ts_pred,
        "horizon_hours": horizon_hours,
        "model_type": "knn_lane1_lane2",

        # lane1 ennusteet
        "speed_lane1": s1,
        "volume_lane1": v1,

        # lane2 ennusteet
        "speed_lane2": s2,
        "volume_lane2": v2,

        # aggregoidut
        "speed": s_total,
        "volume": v_total,
    }

    return pd.DataFrame([row])

def export_knn_forecast(
    segment: str,
    horizon_label: str,   # "1h", "6h", "48h"
    row_df: pd.DataFrame
):
    """
    Upserttaa lane1 + lane2 + yhteisarvot segmenttitason Parquetiin.
    Tiedostot:
        dbt_warehouse/analyses/<segment>/knn_forecast_1h.parquet
        dbt_warehouse/analyses/<segment>/knn_forecast_6h.parquet
        dbt_warehouse/analyses/<segment>/knn_forecast_48h.parquet
    """
    base_dir = ANALYSES_ROOT / segment
    base_dir.mkdir(parents=True, exist_ok=True)

    fpath = base_dir / f"knn_forecast_{horizon_label}.parquet"

    if fpath.exists():
        old = pd.read_parquet(fpath)
        tms = int(row_df["tmsNumber"].iloc[0])
        old = old[old["tmsNumber"] != tms]  # poistetaan vanha rivi samalle asemalle
        new = pd.concat([old, row_df], ignore_index=True)
    else:
        new = row_df.copy()

    new.to_parquet(fpath, index=False)
    print("  Wrote forecast ->", fpath)




# ============================================================
# EXPORT JA CURRENT_STATE
# ============================================================

def export_current_state(df, tms_number, out_dir):
    last = df.dropna(subset=["speed_lane1", "volume_lane1"]).tail(1).copy()

    # Painotettu keskinopeus
    v1 = last["volume_lane1"].iloc[0]
    v2 = last["volume_lane2"].iloc[0]
    s1 = last["speed_lane1"].iloc[0]
    s2 = last["speed_lane2"].iloc[0]

    if (v1 + v2) > 0:
        speed = (s1 * v1 + s2 * v2) / (v1 + v2)
    else:
        speed = (s1 + s2) / 2

    last["speed"] = speed
    last["volume"] = v1 + v2

    last = last.rename(columns={
        "tms_number": "tmsNumber",
        "ts_hour": "timestamp",
    })

    cols = [
        "tmsNumber",
        "station_name",
        "timestamp",
        "speed",
        "volume",
        "speed_lane1",
        "volume_lane1",
        "speed_lane2",
        "volume_lane2",
    ]

    out_dir.mkdir(parents=True, exist_ok=True)
    last[cols].to_parquet(out_dir / "current_state.parquet", index=False)


# ============================================================
# PIPELINE
# ============================================================

# ============================================================
# KNN JOBLIB BUNDLES (6 tiedostoa, suoraan models/<segment>/)
# ============================================================

SAVE_KNN_JOBLIB_BUNDLES = True

KNN_BUNDLE_DIR = MODELS_ROOT / SEGMENT  # esim models/vt4/


def _bundle_path(lane: str, horizon: str) -> Path:
    # lane: "lane1" / "lane2", horizon: "1h" / "6h" / "48h"
    return KNN_BUNDLE_DIR / f"knn_{lane}_{horizon}.joblib"


def _load_bundle(path: Path) -> dict:
    if path.exists():
        obj = joblib.load(path)
        if isinstance(obj, dict):
            return obj
    return {}


def update_knn_bundles_for_tms(tms: int, models_by_horizon: dict):
    """
    Päivittää 6 bundle-joblibia tälle TMS:lle.

    Jokainen bundle on dict:
      tmsNumber -> (speed_model, volume_model)
    """
    KNN_BUNDLE_DIR.mkdir(parents=True, exist_ok=True)

    for horizon in ["1h", "6h", "48h"]:
        m = models_by_horizon[horizon]

        # lane1 bundle
        p1 = _bundle_path("lane1", horizon)
        b1 = _load_bundle(p1)
        b1[int(tms)] = (m["l1_speed"], m["l1_vol"])
        joblib.dump(b1, p1)

        # lane2 bundle
        p2 = _bundle_path("lane2", horizon)
        b2 = _load_bundle(p2)
        b2[int(tms)] = (m["l2_speed"], m["l2_vol"])
        joblib.dump(b2, p2)


def get_all_tms_ids() -> list[int]:
    """
    Hakee kaikki TMS-asemat DuckDB:stä.
    Käytetään kun ajetaan koko KNN-pipeline kaikille asemille.
    """
    con = get_connection()
    try:
        rows = con.execute("""
            SELECT DISTINCT tms_number
            FROM gold.traffic_and_weather_lane1
            ORDER BY tms_number
        """).fetchall()
        return [int(r[0]) for r in rows]
    finally:
        con.close()


def run_for_all_tms():
    """
    Ajaa KNN-malliputken kaikille TMS-asemille.
    Tämä on 'batch runner', joka kutsuu run_for_tms(tms).
    """
    tms_list = get_all_tms_ids()
    print(f"Found {len(tms_list)} TMS stations.")

    for tms in tms_list:
        print(f"\n=== Ajetaan KNN TMS {tms} ===")
        try:
            run_for_tms(tms)
        except Exception as e:
            print(f"[WARN] TMS {tms} failed: {e}")


def run_for_tms(tms_number):
    print(f"KNN lane1 + lane2 TMS {tms_number}")

    con = get_connection()
    df = load_history_for_tms(con, tms_number)
    df = add_targets(df)

    # === Mallit lane1 + lane2 ===
    models = {}

    for horizon, weights, k in [
        ("1h", WEIGHTS_1H, K_1H),
        ("6h", WEIGHTS_6H, K_6H),
        ("48h", WEIGHTS_48H, K_48H),
    ]:
        # lane1
        ms1, mv1 = train_knn(
            df, f"target_speed_{horizon}_l1", f"target_volume_{horizon}_l1",
            weights, k, f"Lane1 {horizon}"
        )
        # lane2
        ms2, mv2 = train_knn(
            df, f"target_speed_{horizon}_l2", f"target_volume_{horizon}_l2",
            weights, k, f"Lane2 {horizon}"
        )

        models[horizon] = dict(
            l1_speed=ms1, l1_vol=mv1,
            l2_speed=ms2, l2_vol=mv2
        )
            # --- Tallenna KNN-mallit bundle-joblibeihin (6 tiedostoa) ---
    if SAVE_KNN_JOBLIB_BUNDLES:
        update_knn_bundles_for_tms(tms_number, models)
        print("  Updated KNN bundles ->", KNN_BUNDLE_DIR)


    # Export current_state debug
    if DEBUG_TMS_EXPORT:
        out_dir = ANALYSES_ROOT / SEGMENT / f"knn_tms_{tms_number}"
        export_current_state(df, tms_number, out_dir)

    # === Ennusteet Parquet-muodossa ===
    for horizon, weights in [
        (1, WEIGHTS_1H),
        (6, WEIGHTS_6H),
        (48, WEIGHTS_48H),
    ]:
        label = f"{horizon}h"
        row = make_forecast_row_multi(
            df,
            model_l1_speed=models[label]["l1_speed"],
            model_l1_vol=models[label]["l1_vol"],
            model_l2_speed=models[label]["l2_speed"],
            model_l2_vol=models[label]["l2_vol"],
            weights=weights,
            horizon_hours=horizon,
        )
        export_knn_forecast(SEGMENT, label, row)


    print("DONE.")


# ============================================================
# Entrypoint
# ============================================================

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    # legacy: python Gold-KNN-Jaakko.py 12345
    parser.add_argument("tms", nargs="?", type=int, help="(legacy) TMS numero")
    # uusi: python Gold-KNN-Jaakko.py --tms 12345
    parser.add_argument("--tms", dest="tms_flag", type=int, help="Aja vain yksi TMS-asema")
    # uusi: python Gold-KNN-Jaakko.py --all
    parser.add_argument("--all", action="store_true", help="Aja kaikki TMS-asemat")
    args = parser.parse_args()

    if args.all:
        run_for_all_tms()
    else:
        tms = args.tms_flag if args.tms_flag is not None else args.tms
        if tms is None:
            print(
                "Usage:\n"
                "  python Gold-KNN-Jaakko.py 12345\n"
                "  python Gold-KNN-Jaakko.py --tms 12345\n"
                "  python Gold-KNN-Jaakko.py --all"
            )
            sys.exit(1)
        run_for_tms(int(tms))

