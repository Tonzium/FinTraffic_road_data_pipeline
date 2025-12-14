#!/usr/bin/env python
"""
Model Driver: Generates fresh traffic predictions using trained models.

This script:
1. Loads trained models from disk
2. Fetches latest forecast features from database
3. Generates predictions for next 1-6 hours
4. Exports updated parquet files for Streamlit dashboard

Extended:
- Generates KNN forecasts from per-TMS bundle joblibs:
  models/<segment>/knn_lane1_{1h,6h,48h}.joblib
  models/<segment>/knn_lane2_{1h,6h,48h}.joblib

Designed to be run on a schedule (e.g., hourly via scheduler.py)
"""

from pathlib import Path
import sys
import duckdb
import pandas as pd
import joblib
from datetime import datetime, timezone


# ============================================================
# PATHS - Adjust based on your project structure
# ============================================================
# If running from src/modeldriver/, go up two levels to project root
PROJECT_DIR = Path(__file__).resolve().parent.parent.parent

DB_PATH = PROJECT_DIR / "data" / "warehouse" / "warehouse.duckdb"
ANALYSES_ROOT = PROJECT_DIR / "dbt_warehouse" / "analyses"
MODELS_ROOT = PROJECT_DIR / "models"


# ============================================================
# CONFIG
# ============================================================
SEGMENTS = ["vt4"]

# List of exog features used in training (must match train_xgboost_strict.py)
EXOG_COLS = [
    # Time + calendar (cyclical + flags)
    "hour_sin",
    "hour_cos",
    "weekday_sin",
    "weekday_cos",
    "month_sin",
    "month_cos",
    "is_rush_hour",
    "is_weekend",
    # Holidays
    "is_holiday",
    "days_to_holiday",
    "days_from_holiday",
    # Weather + derived flags
    "temperature",
    "precipitation",
    "rain",
    "snowfall",
    "has_precipitation",
    "is_freezing",
    "slippery_conditions",
    "challenging_conditions",
]

# ============================================================
# KNN CONFIG (bundle joblibs)
# ============================================================
KNN_HORIZONS = ["1h", "6h", "48h"]

KNN_FEATURE_COLS = [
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

WEIGHTS_BY_H = {
    "1h": {
        "lag_1h_avg_speed": 16.0,
        "lag_2h_avg_speed": 16.0,
        "lag_3h_avg_speed": 14.0,
        "ma_1h_vehicle_count": 1.0,
        "ma_3h_vehicle_count": 3.0,
        "ma_5h_vehicle_count": 5.0,
    },
    "6h": {
        "lag_1h_avg_speed": 12.0,
        "lag_2h_avg_speed": 10.0,
        "lag_3h_avg_speed": 8.0,
        "ma_1h_vehicle_count": 1.0,
        "ma_3h_vehicle_count": 1.0,
        "ma_5h_vehicle_count": 2.5,
    },
    "48h": {
        "lag_1h_avg_speed": 5.0,
        "lag_2h_avg_speed": 9.0,
        "lag_3h_avg_speed": 0.5,
        "ma_1h_vehicle_count": 0.5,
        "ma_3h_vehicle_count": 7.0,
        "ma_5h_vehicle_count": 7.0,
    },
}


# ============================================================
# UTILITY: Logging with timestamps
# ============================================================
def log(msg: str) -> None:
    """Print message with timestamp."""
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    print(f"[{timestamp}] {msg}")


# ============================================================
# LOAD MODELS (existing: linear + MLForecast/XGB)
# ============================================================
def load_models(segment: str) -> dict:
    """Load all 10 trained models for a segment."""
    seg_model_dir = MODELS_ROOT / segment

    if not seg_model_dir.exists():
        raise RuntimeError(f"Model directory not found: {seg_model_dir}")

    model_names = [
        "speed_model_lane1",
        "speed_model_lane2",
        "speed_model",
        "volume_model_lane1",
        "volume_model_lane2",
        "volume_model",
        "xgboost_speed_model_lane1",
        "xgboost_speed_model_lane2",
        "xgboost_volume_model_lane1",
        "xgboost_volume_model_lane2"
    ]

    models = {}
    for model_name in model_names:
        model_path = seg_model_dir / f"{model_name}.joblib"
        if not model_path.exists():
            raise RuntimeError(f"Model not found: {model_path}")
        models[model_name] = joblib.load(model_path)

    log(f"Loaded {len(models)} models from {seg_model_dir}")
    return models


# ============================================================
# LOAD KNN BUNDLES
# ============================================================
def load_knn_bundles(segment: str) -> dict:
    """
    Load KNN per-TMS bundles.
    Each bundle is expected to be a dict:
      tmsNumber -> (speed_model, volume_model)
    """
    seg_model_dir = MODELS_ROOT / segment
    bundles = {}
    for lane in ["lane1", "lane2"]:
        for h in KNN_HORIZONS:
            p = seg_model_dir / f"knn_{lane}_{h}.joblib"
            if not p.exists():
                raise RuntimeError(f"KNN bundle not found: {p}")
            obj = joblib.load(p)
            if not isinstance(obj, dict):
                raise RuntimeError(f"KNN bundle is not a dict: {p}")
            bundles[(lane, h)] = obj

    log(f"Loaded {len(bundles)} KNN bundles from {seg_model_dir}")
    return bundles


# ============================================================
# LOAD FORECAST FEATURES (existing 1-6h window)
# ============================================================
def load_forecast_features(segment: str) -> pd.DataFrame:
    """Load fresh forecast features from database."""
    con = duckdb.connect(str(DB_PATH), read_only=True)

    sql = """
        SELECT
            f.*,
            s.station_name
        FROM gold.forecast_features f
        JOIN silver.dim_station s
          ON f.tms_number = s.tms_number
        WHERE LOWER(split_part(s.station_name, '_', 1)) = ?
          AND f.ts_hour >  now()
          AND f.ts_hour <= now() + INTERVAL '6 hours'
        ORDER BY f.tms_number, f.ts_hour
    """

    try:
        df = con.execute(sql, [segment.lower()]).df()
    finally:
        con.close()

    if df.empty:
        raise RuntimeError(
            f"No forecast rows for segment {segment}. "
            f"Check that forecast_features table is populated."
        )

    log(f"Loaded {len(df)} forecast rows for {segment}")
    return df


# ============================================================
# LOAD LATEST KNN FEATURES (last row per TMS, lane1+lane2)
# ============================================================
def load_latest_knn_features(segment: str) -> pd.DataFrame:
    """
    Fetch latest available (ts_hour) per tms_number from lane1 and join lane2 on same ts_hour.
    This produces the feature row used for KNN inference.
    """
    con = duckdb.connect(str(DB_PATH), read_only=True)

    sql = """
    WITH l1 AS (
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
            s.station_name,
            ROW_NUMBER() OVER (PARTITION BY t.tms_number ORDER BY t.ts_hour DESC) AS rn
        FROM gold.traffic_and_weather_lane1 t
        JOIN silver.dim_station s ON t.tms_number = s.tms_number
        WHERE LOWER(split_part(s.station_name, '_', 1)) = ?
    ),
    l2 AS (
        SELECT
            t.tms_number,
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
    )
    SELECT
        l1.tms_number,
        l1.station_name,
        l1.ts_hour,
        l1.volume_lane1,
        l1.speed_lane1,
        l1.lag_1h_avg_speed,
        l1.lag_2h_avg_speed,
        l1.lag_3h_avg_speed,
        l1.ma_1h_vehicle_count,
        l1.ma_3h_vehicle_count,
        l1.ma_5h_vehicle_count,
        l1.hour_sin, l1.hour_cos,
        l1.weekday_sin, l1.weekday_cos,
        l1.month_sin, l1.month_cos,
        l1.temperature,
        l1.precipitation,
        l1.wind_speed_10m,
        l2.volume_lane2,
        l2.speed_lane2,
        l2.lag_1h_avg_speed_lane2,
        l2.lag_2h_avg_speed_lane2,
        l2.lag_3h_avg_speed_lane2,
        l2.ma_1h_vehicle_count_l2,
        l2.ma_3h_vehicle_count_l2,
        l2.ma_5h_vehicle_count_l2
    FROM l1
    LEFT JOIN l2
      ON l1.tms_number = l2.tms_number AND l1.ts_hour = l2.ts_hour
    WHERE l1.rn = 1
    ORDER BY l1.tms_number
    """
    try:
        df = con.execute(sql, [segment.lower()]).df()
    finally:
        con.close()

    if df.empty:
        raise RuntimeError(f"No latest KNN feature rows for segment {segment}")

    log(f"Loaded {len(df)} latest KNN rows for {segment}")
    return df


# ============================================================
# UPDATE CURRENT STATE (existing)
# ============================================================
def update_current_state(segment: str) -> None:
    """Refresh current_state.parquet with latest observations."""
    con = duckdb.connect(str(DB_PATH), read_only=True)

    sql1 = """
        SELECT
            t.tms_number,
            s.station_name,
            t.ts_hour,
            t.avg_speed_lane_1 as speed_lane1,
            t.vehicle_count as volume_lane1
        FROM gold.traffic_and_weather_lane1 t
        JOIN silver.dim_station s ON t.tms_number = s.tms_number
        WHERE LOWER(split_part(s.station_name, '_', 1)) = ?
        QUALIFY ROW_NUMBER() OVER (PARTITION BY t.tms_number ORDER BY t.ts_hour DESC) = 1
    """
    last1 = con.execute(sql1, [segment.lower()]).df()

    sql2 = """
        SELECT
            t.tms_number,
            t.avg_speed_lane_2 as speed_lane2,
            t.vehicle_count as volume_lane2
        FROM gold.traffic_and_weather_lane2 t
        JOIN silver.dim_station s ON t.tms_number = s.tms_number
        WHERE LOWER(split_part(s.station_name, '_', 1)) = ?
        QUALIFY ROW_NUMBER() OVER (PARTITION BY t.tms_number ORDER BY t.ts_hour DESC) = 1
    """
    last2 = con.execute(sql2, [segment.lower()]).df()
    con.close()

    if last1.empty or last2.empty:
        log("Warning: No recent observations found for current state")
        return

    last = last1.merge(last2, on="tms_number", how="outer")

    last["speed"] = last[["speed_lane1", "speed_lane2"]].mean(axis=1)
    last["volume"] = last[["volume_lane1", "volume_lane2"]].sum(axis=1)

    last = last.rename(columns={
        "tms_number": "tmsNumber",
        "ts_hour": "timestamp"
    })

    out_dir = ANALYSES_ROOT / segment
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "current_state.parquet"
    last.to_parquet(out_path, index=False)

    log(f"Updated current_state.parquet ({len(last)} stations)")


# ============================================================
# HELPER: Detect model type and predict accordingly (existing)
# ============================================================
def predict_with_model(model, X: pd.DataFrame, forecast_df: pd.DataFrame = None):
    """
    Universal prediction function that handles both sklearn and MLForecast models.
    """
    # MLForecast-like wrapper
    if hasattr(model, 'ts') and hasattr(model, 'models_'):
        horizon = forecast_df['ts_hour'].nunique()

        future_idx = model.make_future_dataframe(h=horizon)

        available_exog = [col for col in EXOG_COLS if col in forecast_df.columns]
        if len(available_exog) != len(EXOG_COLS):
            missing = set(EXOG_COLS) - set(available_exog)
            log(f"Warning: Missing EXOG_COLS: {missing}")

        future_exog = forecast_df[['tms_number', 'ts_hour'] + available_exog].copy()
        future_exog = future_exog.rename(columns={'tms_number': 'unique_id', 'ts_hour': 'ds'})
        future_exog['ds'] = pd.to_datetime(future_exog['ds'])

        X_ml = future_idx.merge(future_exog, on=['unique_id', 'ds'], how='left')

        for col in available_exog:
            if col in X_ml.columns:
                X_ml[col] = X_ml[col].fillna(0)

        cols = ['unique_id', 'ds'] + available_exog
        missing_cols = [c for c in cols if c not in X_ml.columns]
        if missing_cols:
            raise RuntimeError(f"Missing columns after merge: {missing_cols}")

        X_ml = X_ml[cols]

        predictions = model.predict(h=horizon, X_df=X_ml, level=None)

        # Merge predictions back to forecast_df order using datetime columns (safer than string keys)
        pred_cols = [c for c in predictions.columns if c not in ('unique_id', 'ds')]
        if len(pred_cols) != 1:
            raise RuntimeError(f"Unexpected prediction columns: {pred_cols}")
        pred_col = pred_cols[0]

        left = forecast_df[['tms_number', 'ts_hour']].copy()
        left = left.rename(columns={'tms_number': 'unique_id', 'ts_hour': 'ds'})
        left['ds'] = pd.to_datetime(left['ds'])

        right = predictions[['unique_id', 'ds', pred_col]].copy()
        right['ds'] = pd.to_datetime(right['ds'])

        merged = left.merge(right, on=['unique_id', 'ds'], how='left')
        return merged[pred_col].values

    # Standard sklearn
    return model.predict(X)


# ============================================================
# GENERATE PREDICTIONS (existing 1-6h)
# ============================================================
def generate_forecasts(segment: str) -> None:
    """Generate fresh predictions and save to parquet files."""

    log(f"Loading models for {segment}...")
    models = load_models(segment)

    log("Loading forecast features...")
    forecast_df = load_forecast_features(segment)

    ignore_cols = {
        "tms_number", "tmsNumber", "ts_hour", "timestamp", "station_name",
        "vehicle_count", "avg_speed_lane_1", "avg_speed_lane_2",
        "median_speed_lane_1", "median_speed_lane_2",
        "p20_speed_lane_1", "p20_speed_lane_2",
        "p85_speed_lane_1", "p85_speed_lane_2",
    }
    feature_cols = sorted([c for c in forecast_df.columns if c not in ignore_cols])

    log(f"Using {len(feature_cols)} features: {', '.join(feature_cols[:5])}...")

    X = forecast_df[feature_cols]

    first_model = models["speed_model_lane1"]
    if hasattr(first_model, 'feature_names_in_'):
        expected_features = list(first_model.feature_names_in_)
        if set(feature_cols) != set(expected_features):
            missing = set(expected_features) - set(feature_cols)
            extra = set(feature_cols) - set(expected_features)
            if missing:
                log(f"Warning: Missing features: {missing}")
            if extra:
                log(f"Warning: Extra features: {extra}")
            X = X[expected_features]
            log("Reordered features to match training")

    log("Generating predictions...")
    forecast_df["speed_pred_lane1"] = predict_with_model(models["speed_model_lane1"], X, forecast_df)
    forecast_df["volume_pred_lane1"] = predict_with_model(models["volume_model_lane1"], X, forecast_df)
    forecast_df["speed_pred_lane2"] = predict_with_model(models["speed_model_lane2"], X, forecast_df)
    forecast_df["volume_pred_lane2"] = predict_with_model(models["volume_model_lane2"], X, forecast_df)

    forecast_df["speed_pred_agg"] = predict_with_model(models["speed_model"], X, forecast_df)
    forecast_df["volume_pred_agg"] = predict_with_model(models["volume_model"], X, forecast_df)

    forecast_df["xgb_speed_pred_lane1"] = predict_with_model(models["xgboost_speed_model_lane1"], X, forecast_df)
    forecast_df["xgb_speed_pred_lane2"] = predict_with_model(models["xgboost_speed_model_lane2"], X, forecast_df)
    forecast_df["xgb_volume_pred_lane1"] = predict_with_model(models["xgboost_volume_model_lane1"], X, forecast_df)
    forecast_df["xgb_volume_pred_lane2"] = predict_with_model(models["xgboost_volume_model_lane2"], X, forecast_df)

    forecast_df["speed_pred_mean"] = forecast_df[["speed_pred_lane1", "speed_pred_lane2"]].mean(axis=1)
    forecast_df["volume_pred_total"] = (
        forecast_df["volume_pred_lane1"].fillna(0) +
        forecast_df["volume_pred_lane2"].fillna(0)
    )

    forecast_df["xgb_speed_pred_mean"] = forecast_df[["xgb_speed_pred_lane1", "xgb_speed_pred_lane2"]].mean(axis=1)
    forecast_df["xgb_volume_pred_total"] = (
        forecast_df["xgb_volume_pred_lane1"].fillna(0) +
        forecast_df["xgb_volume_pred_lane2"].fillna(0)
    )

    forecast_df["speed_pred_mean"] = forecast_df["speed_pred_mean"].clip(lower=0, upper=150)
    forecast_df["volume_pred_total"] = forecast_df["volume_pred_total"].clip(lower=0)
    forecast_df["xgb_speed_pred_mean"] = forecast_df["xgb_speed_pred_mean"].clip(lower=0, upper=150)
    forecast_df["xgb_volume_pred_total"] = forecast_df["xgb_volume_pred_total"].clip(lower=0)

    forecast_df["speed_pred"] = forecast_df["speed_pred_mean"]
    forecast_df["volume_pred"] = forecast_df["volume_pred_total"]

    output = forecast_df.rename(columns={"tms_number": "tmsNumber", "ts_hour": "timestamp"})[[
        "tmsNumber", "station_name", "timestamp",
        "speed_pred", "volume_pred",
        "speed_pred_lane1", "volume_pred_lane1",
        "speed_pred_lane2", "volume_pred_lane2",
        "speed_pred_mean", "volume_pred_total",
        "speed_pred_agg", "volume_pred_agg",
        "xgb_speed_pred_lane1", "xgb_volume_pred_lane1",
        "xgb_speed_pred_lane2", "xgb_volume_pred_lane2",
        "xgb_speed_pred_mean", "xgb_volume_pred_total"
    ]].copy()

    out_dir = ANALYSES_ROOT / segment
    out_dir.mkdir(parents=True, exist_ok=True)

    path_6h = out_dir / "forecast_6h.parquet"
    output.to_parquet(path_6h, index=False)
    log(f"Saved forecast_6h.parquet ({len(output)} rows)")

    first_ts = output["timestamp"].min()
    next_hour = first_ts + pd.Timedelta(hours=1)
    output_60 = output[(output["timestamp"] >= first_ts) & (output["timestamp"] < next_hour)]

    path_60 = out_dir / "forecast_60min.parquet"
    output_60.to_parquet(path_60, index=False)
    log(f"Saved forecast_60min.parquet ({len(output_60)} rows)")

    validate_predictions(output)


# ============================================================
# KNN INFERENCE
# ============================================================
def apply_weights_row(X: pd.DataFrame, weights: dict) -> pd.DataFrame:
    Xw = X.copy()
    for col, w in weights.items():
        if col in Xw.columns:
            Xw[col] = Xw[col] * w
    return Xw


def generate_knn_forecasts(segment: str) -> None:
    """
    Generate KNN forecasts (1h, 6h, 48h) using per-TMS bundled joblibs.

    Writes:
      analyses/<segment>/knn_forecast_1h.parquet
      analyses/<segment>/knn_forecast_6h.parquet
      analyses/<segment>/knn_forecast_48h.parquet
    """
    log(f"Loading KNN bundles for {segment}...")
    bundles = load_knn_bundles(segment)

    log("Loading latest KNN feature rows...")
    latest = load_latest_knn_features(segment)

    rows = []
    for _, r in latest.iterrows():
        tms = int(r["tms_number"])
        base_ts = pd.to_datetime(r["ts_hour"])

        # Build one-row feature frame
        X = pd.DataFrame([{c: r.get(c) for c in KNN_FEATURE_COLS}])

        # Require all features present
        if X.isna().any(axis=None):
            continue

        for h in KNN_HORIZONS:
            lane1_bundle = bundles[("lane1", h)]
            lane2_bundle = bundles[("lane2", h)]
            if tms not in lane1_bundle or tms not in lane2_bundle:
                continue

            m1s, m1v = lane1_bundle[tms]
            m2s, m2v = lane2_bundle[tms]

            Xw = apply_weights_row(X, WEIGHTS_BY_H[h])

            try:
                s1 = float(m1s.predict(Xw)[0])
                v1 = float(m1v.predict(Xw)[0])
                s2 = float(m2s.predict(Xw)[0])
                v2 = float(m2v.predict(Xw)[0])
            except Exception:
                continue

            # Aggregate as in your KNN script
            if pd.isna(s2) or pd.isna(v2):
                s_total, v_total = s1, v1
            else:
                if (v1 + v2) > 0:
                    s_total = (s1 * v1 + s2 * v2) / (v1 + v2)
                else:
                    s_total = (s1 + s2) / 2
                v_total = v1 + v2

            horizon_hours = int(h.replace("h", ""))

            rows.append({
                "tmsNumber": tms,
                "station_name": r.get("station_name"),
                "timestamp": base_ts + pd.Timedelta(hours=horizon_hours),
                "horizon_hours": horizon_hours,
                "model_type": "knn_lane1_lane2",
                "speed_lane1": s1,
                "volume_lane1": v1,
                "speed_lane2": s2,
                "volume_lane2": v2,
                "speed": s_total,
                "volume": v_total,
            })

    out = pd.DataFrame(rows)
    if out.empty:
        raise RuntimeError("KNN forecast output empty. Check bundles and feature availability.")

    out_dir = ANALYSES_ROOT / segment
    out_dir.mkdir(parents=True, exist_ok=True)

    for hh in [1, 6, 48]:
        f = out[out["horizon_hours"] == hh].copy()
        p = out_dir / f"knn_forecast_{hh}h.parquet"
        f.to_parquet(p, index=False)
        log(f"Saved {p.name} ({len(f)} rows)")


# ============================================================
# VALIDATION (existing)
# ============================================================
def validate_predictions(forecast_df: pd.DataFrame) -> None:
    """Quick sanity checks on predictions."""
    issues = []

    if forecast_df["speed_pred"].isna().any():
        issues.append("Found NaN in speed predictions")
    if forecast_df["volume_pred"].isna().any():
        issues.append("Found NaN in volume predictions")

    min_speed = forecast_df["speed_pred"].min()
    max_speed = forecast_df["speed_pred"].max()
    if min_speed < 0 or max_speed > 150:
        issues.append(f"Speed out of range: {min_speed:.1f} - {max_speed:.1f} km/h")

    min_vol = forecast_df["volume_pred"].min()
    max_vol = forecast_df["volume_pred"].max()
    if min_vol < 0 or max_vol > 3000:
        issues.append(f"Volume out of range: {min_vol:.0f} - {max_vol:.0f} veh/h")

    if issues:
        log("Validation warnings:")
        for issue in issues:
            log(f"  - {issue}")
    else:
        log("Validation passed")


# ============================================================
# MAIN
# ============================================================
def main() -> int:
    """
    Run inference for all segments.
    Returns 0 on success, 1 on failure.
    """
    log("=" * 70)
    log("MODEL DRIVER - Generating Fresh Predictions")
    log("=" * 70)
    log(f"Project root: {PROJECT_DIR}")
    log(f"Database: {DB_PATH}")
    log(f"Models: {MODELS_ROOT}")
    log(f"Output: {ANALYSES_ROOT}")

    try:
        for segment in SEGMENTS:
            log("")
            log(f"Processing segment: {segment.upper()}")
            log("-" * 70)

            # Update current state (latest obs)
            update_current_state(segment)

            # Existing 1-6h forecasts (regression + MLForecast)
            generate_forecasts(segment)

            # KNN forecasts (1h/6h/48h from latest available row per TMS)
            generate_knn_forecasts(segment)

        log("")
        log("=" * 70)
        log("Inference complete")
        log("=" * 70)
        return 0

    except Exception as e:
        log("")
        log("=" * 70)
        log(f"ERROR: {e}")
        log("=" * 70)
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)
