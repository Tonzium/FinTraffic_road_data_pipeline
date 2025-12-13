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
from datetime import datetime, timezone

# ============================================================
# PATHS - Adjust based on your project structure
# ============================================================
# If running from src/modeldriver/, go up two levels to project root
PROJECT_DIR = Path(__file__).resolve().parent.parent.parent

DB_PATH = PROJECT_DIR / "data" / "warehouse" / "warehouse.duckdb"
ANALYSES_ROOT = PROJECT_DIR / "dbt_warehouse" / "analyses"
MODELS_ROOT = PROJECT_DIR / "models"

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

SEGMENTS = ["vt4"]


# ============================================================
# UTILITY: Logging with timestamps
# ============================================================
def log(msg: str) -> None:
    """Print message with timestamp."""
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    print(f"[{timestamp}] {msg}")


# ============================================================
# LOAD MODELS
# ============================================================
def load_models(segment: str) -> dict:
    """Load all 10 trained models for a segment."""
    seg_model_dir = MODELS_ROOT / segment
    
    if not seg_model_dir.exists():
        raise RuntimeError(f"Model directory not found: {seg_model_dir}")
    
    # List of all 10 model files that exist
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
    
    log(f"✓ Loaded {len(models)} models from {seg_model_dir}")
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
    
    if last1.empty or last2.empty:
        log("⚠️  Warning: No recent observations found for current state")
        return
    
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
# HELPER: Detect model type and predict accordingly
# ============================================================
def predict_with_model(model, X: pd.DataFrame, forecast_df: pd.DataFrame = None) -> pd.Series:
    """
    Universal prediction function that handles both sklearn and MLForecast models.
    
    Args:
        model: Trained model (sklearn Pipeline or MLForecast)
        X: Feature dataframe (all 41 features)
        forecast_df: Original dataframe with tms_number and ts_hour (needed for MLForecast)
        
    Returns:
        Predictions as pandas Series
    """
    # Check if it's an MLForecast model wrapper
    if hasattr(model, 'ts') and hasattr(model, 'models_'):
        # This is an MLForecast model - needs special handling
        
        # Step 1: Determine horizon (number of future periods)
        horizon = forecast_df['ts_hour'].nunique()
        
        # Step 2: Generate the future dataframe structure that MLForecast expects
        # This creates the proper (unique_id, ds) grid based on training data
        future_idx = model.make_future_dataframe(h=horizon)
        
        # Step 3: Prepare exog features in MLForecast format
        # Extract only EXOG_COLS from forecast_df
        available_exog = [col for col in EXOG_COLS if col in forecast_df.columns]
        
        if len(available_exog) != len(EXOG_COLS):
            missing = set(EXOG_COLS) - set(available_exog)
            log(f"⚠️  Warning: Missing EXOG_COLS: {missing}")
        
        # Build exog dataframe with unique_id and ds
        future_exog = forecast_df[['tms_number', 'ts_hour'] + available_exog].copy()
        future_exog = future_exog.rename(columns={
            'tms_number': 'unique_id',
            'ts_hour': 'ds'
        })
        future_exog['ds'] = pd.to_datetime(future_exog['ds'])
        
        # Step 4: Merge the MLForecast-generated structure with our exog features
        X_ml = future_idx.merge(
            future_exog,
            on=['unique_id', 'ds'],
            how='left'
        )
        
        # Fill missing exog values with 0 (or you could use forward fill)
        for col in available_exog:
            if col in X_ml.columns:
                X_ml[col] = X_ml[col].fillna(0)
        
        # Ensure columns are in correct order: unique_id, ds, then exog
        cols = ['unique_id', 'ds'] + available_exog
        missing_cols = [c for c in cols if c not in X_ml.columns]
        if missing_cols:
            raise RuntimeError(f"Missing columns after merge: {missing_cols}")
        
        X_ml = X_ml[cols]
        
        # Step 5: Call predict with the properly structured X_df
        predictions = model.predict(
            h=horizon,
            X_df=X_ml,
            level=None
        )
        
        # Step 6: Extract predictions and align them back to forecast_df order
        # Create a mapping key to match predictions back to original forecast_df rows
        forecast_df_temp = forecast_df.copy()
        forecast_df_temp['_merge_key'] = (
            forecast_df_temp['tms_number'].astype(str) + '_' + 
            pd.to_datetime(forecast_df_temp['ts_hour']).astype(str)
        )
        
        predictions_temp = predictions.copy()
        predictions_temp['_merge_key'] = (
            predictions_temp['unique_id'].astype(str) + '_' + 
            pd.to_datetime(predictions_temp['ds']).astype(str)
        )
        
        # Get the prediction column name (should be the column that's not unique_id or ds)
        pred_cols = [c for c in predictions.columns if c not in ('unique_id', 'ds')]
        if len(pred_cols) != 1:
            raise RuntimeError(f"Unexpected prediction columns: {pred_cols}")
        pred_col = pred_cols[0]
        
        # Merge predictions back in the original order
        result = forecast_df_temp[['_merge_key']].merge(
            predictions_temp[['_merge_key', pred_col]],
            on='_merge_key',
            how='left'
        )
        
        return result[pred_col].values
    else:
        # This is a standard sklearn model - use normal predict
        return model.predict(X)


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
    
    # Validate features match what models expect
    first_model = models["speed_model_lane1"]
    if hasattr(first_model, 'feature_names_in_'):
        expected_features = list(first_model.feature_names_in_)
        if set(feature_cols) != set(expected_features):
            missing = set(expected_features) - set(feature_cols)
            extra = set(feature_cols) - set(expected_features)
            if missing:
                log(f"⚠️  Warning: Missing features: {missing}")
            if extra:
                log(f"⚠️  Warning: Extra features: {extra}")
            # Reorder to match training
            X = X[expected_features]
            log(f"✓ Reordered features to match training")
    
    # Generate predictions for both lanes
    log("Generating predictions...")
    forecast_df["speed_pred_lane1"] = predict_with_model(models["speed_model_lane1"], X, forecast_df)
    forecast_df["volume_pred_lane1"] = predict_with_model(models["volume_model_lane1"], X, forecast_df)
    forecast_df["speed_pred_lane2"] = predict_with_model(models["speed_model_lane2"], X, forecast_df)
    forecast_df["volume_pred_lane2"] = predict_with_model(models["volume_model_lane2"], X, forecast_df)
    
    # Aggregate model predictions
    forecast_df["speed_pred_agg"] = predict_with_model(models["speed_model"], X, forecast_df)
    forecast_df["volume_pred_agg"] = predict_with_model(models["volume_model"], X, forecast_df)
    
    # XGBoost predictions (MLForecast models)
    forecast_df["xgb_speed_pred_lane1"] = predict_with_model(models["xgboost_speed_model_lane1"], X, forecast_df)
    forecast_df["xgb_speed_pred_lane2"] = predict_with_model(models["xgboost_speed_model_lane2"], X, forecast_df)
    forecast_df["xgb_volume_pred_lane1"] = predict_with_model(models["xgboost_volume_model_lane1"], X, forecast_df)
    forecast_df["xgb_volume_pred_lane2"] = predict_with_model(models["xgboost_volume_model_lane2"], X, forecast_df)
    
    # Calculate averages from lane-specific predictions
    forecast_df["speed_pred_mean"] = forecast_df[
        ["speed_pred_lane1", "speed_pred_lane2"]
    ].mean(axis=1)
    forecast_df["volume_pred_total"] = (
        forecast_df["volume_pred_lane1"].fillna(0) + 
        forecast_df["volume_pred_lane2"].fillna(0)
    )
    
    # XGBoost aggregates
    forecast_df["xgb_speed_pred_mean"] = forecast_df[
        ["xgb_speed_pred_lane1", "xgb_speed_pred_lane2"]
    ].mean(axis=1)
    forecast_df["xgb_volume_pred_total"] = (
        forecast_df["xgb_volume_pred_lane1"].fillna(0) + 
        forecast_df["xgb_volume_pred_lane2"].fillna(0)
    )
    
    # Clip aggregate predictions too
    forecast_df["speed_pred_mean"] = forecast_df["speed_pred_mean"].clip(lower=0, upper=150)
    forecast_df["volume_pred_total"] = forecast_df["volume_pred_total"].clip(lower=0)
    forecast_df["xgb_speed_pred_mean"] = forecast_df["xgb_speed_pred_mean"].clip(lower=0, upper=150)
    forecast_df["xgb_volume_pred_total"] = forecast_df["xgb_volume_pred_total"].clip(lower=0)
    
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
        "speed_pred_mean", "volume_pred_total",
        "speed_pred_agg", "volume_pred_agg",
        "xgb_speed_pred_lane1", "xgb_volume_pred_lane1",
        "xgb_speed_pred_lane2", "xgb_volume_pred_lane2",
        "xgb_speed_pred_mean", "xgb_volume_pred_total"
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