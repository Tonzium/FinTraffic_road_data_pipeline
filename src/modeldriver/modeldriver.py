#!/usr/bin/env python
"""
Model Driver: Generates fresh traffic predictions using trained models.

This script:
1. Loads trained models from disk
2. Fetches latest forecast features from database
3. Generates predictions for next 1-6 hours
4. Exports updated parquet files for Streamlit dashboard

Designed to be run on a schedule (e.g., hourly via scheduler.py)
"""

from pathlib import Path
import sys
import duckdb
import pandas as pd
import joblib
from datetime import datetime

# ============================================================
# PATHS - Adjust based on your project structure
# ============================================================
# If running from src/modeldriver/, go up two levels to project root
PROJECT_DIR = Path(__file__).resolve().parent.parent.parent

DB_PATH = PROJECT_DIR / "data" / "warehouse" / "warehouse.duckdb"
ANALYSES_ROOT = PROJECT_DIR / "dbt_warehouse" / "analyses"
MODELS_ROOT = PROJECT_DIR / "models"

SEGMENTS = ["vt4"]


# ============================================================
# UTILITY: Logging with timestamps
# ============================================================
def log(msg: str) -> None:
    """Print message with timestamp."""
    timestamp = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S UTC")
    print(f"[{timestamp}] {msg}")


# ============================================================
# LOAD MODELS
# ============================================================
def load_models(segment: str) -> dict:
    """Load all 4 trained models for a segment."""
    seg_model_dir = MODELS_ROOT / segment
    
    if not seg_model_dir.exists():
        raise RuntimeError(f"Model directory not found: {seg_model_dir}")
    
    models = {}
    for model_name in ["speed_model_lane1", "volume_model_lane1", 
                       "speed_model_lane2", "volume_model_lane2"]:
        model_path = seg_model_dir / f"{model_name}.joblib"
        if not model_path.exists():
            raise RuntimeError(f"Model not found: {model_path}")
        models[model_name] = joblib.load(model_path)
    
    log(f"✓ Loaded 4 models from {seg_model_dir}")
    return models


# ============================================================
# LOAD FORECAST FEATURES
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
    
    log(f"✓ Loaded {len(df)} forecast rows for {segment}")
    return df


# ============================================================
# UPDATE CURRENT STATE
# ============================================================
def update_current_state(segment: str) -> None:
    """Refresh current_state.parquet with latest observations."""
    con = duckdb.connect(str(DB_PATH), read_only=True)
    
    # Lane 1 - get most recent observation per station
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
    
    # Lane 2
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
    
    # Merge lanes
    last = last1.merge(last2, on="tms_number", how="outer")
    
    # Calculate aggregate metrics
    last["speed"] = last[["speed_lane1", "speed_lane2"]].mean(axis=1)
    last["volume"] = last[["volume_lane1", "volume_lane2"]].sum(axis=1)
    
    # Rename for output
    last = last.rename(columns={
        "tms_number": "tmsNumber",
        "ts_hour": "timestamp"
    })
    
    # Save
    out_dir = ANALYSES_ROOT / segment
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "current_state.parquet"
    last.to_parquet(out_path, index=False)
    
    log(f"✓ Updated current_state.parquet ({len(last)} stations)")


# ============================================================
# GENERATE PREDICTIONS
# ============================================================
def generate_forecasts(segment: str) -> None:
    """Generate fresh predictions and save to parquet files."""
    
    # Load models
    log(f"Loading models for {segment}...")
    models = load_models(segment)
    
    # Load forecast features
    log("Loading forecast features...")
    forecast_df = load_forecast_features(segment)
    
    # Identify feature columns (exclude IDs and targets)
    ignore_cols = {
        "tms_number", "tmsNumber", "ts_hour", "timestamp", "station_name",
        "vehicle_count", "avg_speed_lane_1", "avg_speed_lane_2",
        "median_speed_lane_1", "median_speed_lane_2",
        "p20_speed_lane_1", "p20_speed_lane_2",
        "p85_speed_lane_1", "p85_speed_lane_2",
    }
    feature_cols = sorted([c for c in forecast_df.columns if c not in ignore_cols])
    
    log(f"Using {len(feature_cols)} features: {', '.join(feature_cols[:5])}...")
    
    # Prepare feature matrix
    X = forecast_df[feature_cols]
    
    # Generate predictions for both lanes
    log("Generating predictions...")
    forecast_df["speed_pred_lane1"] = models["speed_model_lane1"].predict(X)
    forecast_df["volume_pred_lane1"] = models["volume_model_lane1"].predict(X)
    forecast_df["speed_pred_lane2"] = models["speed_model_lane2"].predict(X)
    forecast_df["volume_pred_lane2"] = models["volume_model_lane2"].predict(X)
    
    # Calculate aggregates
    forecast_df["speed_pred_mean"] = forecast_df[
        ["speed_pred_lane1", "speed_pred_lane2"]
    ].mean(axis=1)
    forecast_df["volume_pred_total"] = (
        forecast_df["volume_pred_lane1"].fillna(0) + 
        forecast_df["volume_pred_lane2"].fillna(0)
    )
    
    # Backwards compatible aliases
    forecast_df["speed_pred"] = forecast_df["speed_pred_mean"]
    forecast_df["volume_pred"] = forecast_df["volume_pred_total"]
    
    # Prepare output dataframe
    output = forecast_df.rename(columns={
        "tms_number": "tmsNumber",
        "ts_hour": "timestamp"
    })[[
        "tmsNumber", "station_name", "timestamp",
        "speed_pred", "volume_pred",
        "speed_pred_lane1", "volume_pred_lane1",
        "speed_pred_lane2", "volume_pred_lane2",
        "speed_pred_mean", "volume_pred_total"
    ]].copy()
    
    # Save 6-hour forecast
    out_dir = ANALYSES_ROOT / segment
    out_dir.mkdir(parents=True, exist_ok=True)
    
    path_6h = out_dir / "forecast_6h.parquet"
    output.to_parquet(path_6h, index=False)
    log(f"✓ Saved forecast_6h.parquet ({len(output)} rows)")
    
    # Save 60-minute forecast (first hour only)
    first_ts = output["timestamp"].min()
    next_hour = first_ts + pd.Timedelta(hours=1)
    output_60 = output[
        (output["timestamp"] >= first_ts) & 
        (output["timestamp"] < next_hour)
    ]
    
    path_60 = out_dir / "forecast_60min.parquet"
    output_60.to_parquet(path_60, index=False)
    log(f"✓ Saved forecast_60min.parquet ({len(output_60)} rows)")
    
    # Quick validation
    validate_predictions(output)


# ============================================================
# VALIDATION
# ============================================================
def validate_predictions(forecast_df: pd.DataFrame) -> None:
    """Quick sanity checks on predictions."""
    issues = []
    
    # Check for NaN
    if forecast_df["speed_pred"].isna().any():
        issues.append("Found NaN in speed predictions")
    if forecast_df["volume_pred"].isna().any():
        issues.append("Found NaN in volume predictions")
    
    # Check ranges
    min_speed = forecast_df["speed_pred"].min()
    max_speed = forecast_df["speed_pred"].max()
    if min_speed < 0 or max_speed > 150:
        issues.append(f"Speed out of range: {min_speed:.1f} - {max_speed:.1f} km/h")
    
    min_vol = forecast_df["volume_pred"].min()
    max_vol = forecast_df["volume_pred"].max()
    if min_vol < 0 or max_vol > 3000:
        issues.append(f"Volume out of range: {min_vol:.0f} - {max_vol:.0f} veh/h")
    
    if issues:
        log("⚠️  Validation warnings:")
        for issue in issues:
            log(f"  - {issue}")
    else:
        log("✓ Validation passed")


# ============================================================
# MAIN
# ============================================================
def main() -> int:
    """
    Run inference for all segments.
    
    Returns:
        0 on success, 1 on failure
    """
    log("="*70)
    log("MODEL DRIVER - Generating Fresh Predictions")
    log("="*70)
    log(f"Project root: {PROJECT_DIR}")
    log(f"Database: {DB_PATH}")
    log(f"Models: {MODELS_ROOT}")
    log(f"Output: {ANALYSES_ROOT}")
    
    try:
        for segment in SEGMENTS:
            log("")
            log(f"Processing segment: {segment.upper()}")
            log("-" * 70)
            
            # Update current state
            update_current_state(segment)
            
            # Generate forecasts
            generate_forecasts(segment)
        
        log("")
        log("="*70)
        log("✅ Inference complete!")
        log("="*70)
        return 0
        
    except Exception as e:
        log("")
        log("="*70)
        log(f"❌ ERROR: {e}")
        log("="*70)
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit_code = main()
    sys.exit(exit_code)