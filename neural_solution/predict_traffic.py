#!/usr/bin/env python3
"""
Run this file before evaluate_model.py

Traffic Speed Prediction using Weather Forecast (Chained Prediction)

This script:
1. Loads the latest 168 hours of actual traffic data.
    - Loads latest LSTM volume model + Transformer speed model
    - Makes predictions for future traffic
    - Creates prediction files
2. Loads 16-day weather forecast.
3. Loads TWO models:
   - Volume Model: Predicts vehicle_count.
   - Speed Model: Predicts avg_speed (using predicted vehicle_count).
4. Iteratively predicts future states:
   - Predict Volume(t+1)
   - Predict Speed(t+1)
   - Update history with predictions + forecast weather.
5. Saves predictions to parquet files:
    neural_solution/predictions/
    ├── current_state_vt4_lane1_YYYYMMDD_HHMMSS.parquet  ← Current traffic state
    ├── forecast_vt4_lane1_YYYYMMDD_HHMMSS.parquet       ← Future predictions
    ├── current_state_vt4_lane2_YYYYMMDD_HHMMSS.parquet
    └── forecast_vt4_lane2_YYYYMMDD_HHMMSS.parquet

Usage:
    # Use different model for speed and volume
    # transformer for speed, LSTM for volume (recommended)
    python predict_traffic.py --lane 1 --speed-model transformer --volume-model lstm

    # Use LSTM for both
    python predict_traffic.py --lane 1 --speed-model lstm --volume-model lstm

    # Use transformer for both
    python predict_traffic.py --lane 1 --speed-model transformer --volume-model transformer

    # Filter by road or station
    python predict_traffic.py --lane 1 --road vt4 --speed-model transformer --volume-model lstm
    python predict_traffic.py --lane 1 --station 101 --speed-model transformer --volume-model lstm
"""
import os
import argparse
import warnings
import duckdb
import pandas as pd
import numpy as np
import pickle
import tensorflow as tf
from datetime import datetime
from pathlib import Path

# Suppress sklearn warnings
warnings.filterwarnings('ignore', message='X does not have valid feature names')

# Configuration
from config.model_config import DB_PATH, SEQ_LEN, PRED_STEPS
from src.model_utils import get_latest_model, get_model_filename  # Modified utils

# Output directory
PREDICTIONS_DIR = 'predictions'
os.makedirs(PREDICTIONS_DIR, exist_ok=True)


def load_model_artifacts(lane_num, prefix="lstm_speed_model"):
    """Load model, scaler, and station mapping for a specific model type."""
    print(f"Loading {prefix} artifacts for Lane {lane_num}...")

    model_path = get_latest_model(lane_num, prefix=prefix)
    if not model_path:
        raise FileNotFoundError(f"No {prefix} found for lane {lane_num}")

    # Extract version from filename
    basename = os.path.basename(model_path)
    # format: {prefix}_v{version}_...
    try:
        version_part = basename.split(f"{prefix}_v")[1]
        version = int(version_part.split('_')[0])
    except:
        raise ValueError(f"Could not parse version from {model_path}")

    model = tf.keras.models.load_model(model_path, safe_mode=False)
    print(f"  Loaded model: {os.path.basename(model_path)}")

    model_dir = Path(f"models/lane{lane_num}")

    # Determine scaler/map prefixes based on model prefix
    # New naming convention: {architecture}_{task}_model → {architecture}_{task}_scaler/map
    if prefix.endswith("_model"):
        # Extract base (e.g., "lstm_speed_model" → "lstm_speed")
        base = prefix.replace("_model", "")
        scaler_prefix = f"{base}_scaler"
        map_prefix = f"{base}_map"
    else:
        # Fallback for legacy naming
        if "volume" in prefix:
            scaler_prefix = "volume_scaler"
            map_prefix = "volume_model_map"
        else:
            scaler_prefix = "scaler"
            map_prefix = "station_map"

    scaler_path = model_dir / f"{scaler_prefix}_v{version:03d}.pkl"
    with open(scaler_path, 'rb') as f:
        scaler = pickle.load(f)
    print(f"  Loaded scaler: {scaler_path.name}")

    mapping_path = model_dir / f"{map_prefix}_v{version:03d}.pkl"
    with open(mapping_path, 'rb') as f:
        station_to_idx = pickle.load(f)
    print(f"  Loaded station map: {mapping_path.name}")

    return model, scaler, station_to_idx


def load_historical_traffic(lane_num, station_id, hours=SEQ_LEN):
    """Load recent historical traffic data."""
    con = duckdb.connect(DB_PATH)

    query = f"""
        SELECT
            tms_number,
            ts_hour,
            avg_speed_lane_{lane_num} as target_speed,
            vehicle_count,
            hour_sin, hour_cos,
            weekday_sin, weekday_cos,
            month_sin, month_cos,
            is_rush_hour,
            is_weekend,
            temperature,
            precipitation,
            is_daylight,
            challenging_conditions
        FROM gold.traffic_and_weather_lane{lane_num}
        WHERE tms_number = {station_id}
        ORDER BY ts_hour DESC
        LIMIT {hours}
    """

    df = con.execute(query).fetchdf()
    con.close()

    if df.empty:
        raise ValueError(f"No historical data found for station {station_id}")

    # Sort chronologically
    df = df.sort_values('ts_hour').reset_index(drop=True)
    return df


def load_forecast_features(station_id, hours=None):
    """Load weather forecast features."""
    con = duckdb.connect(DB_PATH)
    limit_clause = f"LIMIT {hours}" if hours else ""

    query = f"""
        SELECT
            tms_number,
            ts_hour,
            hour_sin, hour_cos,
            weekday_sin, weekday_cos,
            month_sin, month_cos,
            is_rush_hour,
            is_weekend,
            temperature,
            precipitation,
            is_daylight,
            challenging_conditions
        FROM gold.forecast_features
        WHERE tms_number = {station_id}
          AND ts_hour > (SELECT MAX(ts_hour) FROM gold.traffic_and_weather_lane1 WHERE tms_number = {station_id})
        ORDER BY ts_hour
        {limit_clause}
    """
    df = con.execute(query).fetchdf()
    con.close()
    return df


def predict_chained(speed_model_pack, vol_model_pack, station_id, historical_df, forecast_df, cyclic_features):
    """
    Perform chained prediction: Volume -> Speed (Iterative).
    """
    speed_model, speed_scaler, speed_map = speed_model_pack
    vol_model, vol_scaler, vol_map = vol_model_pack

    speed_stat_idx = speed_map.get(station_id)
    vol_stat_idx = vol_map.get(station_id)

    if speed_stat_idx is None or vol_stat_idx is None:
        raise ValueError(f"Station {station_id} not found in one of the models.")

    # Feature Definitions
    # Speed Model Features: target_speed, vehicle_count, ...
    speed_features = ['target_speed', 'vehicle_count', 'hour_sin', 'hour_cos',
                      'weekday_sin', 'weekday_cos', 'month_sin', 'month_cos',
                      'is_rush_hour', 'is_weekend',
                      'temperature', 'precipitation', 'is_daylight', 'challenging_conditions']

    # Volume Model Features: vehicle_count, ... (No target_speed)
    vol_features = ['vehicle_count', 'hour_sin', 'hour_cos',
                    'weekday_sin', 'weekday_cos', 'month_sin', 'month_cos',
                    'is_rush_hour', 'is_weekend',
                    'temperature', 'precipitation', 'is_daylight', 'challenging_conditions']

    non_cyclic_speed = [c for c in speed_features if c not in cyclic_features]
    non_cyclic_vol = [c for c in vol_features if c not in cyclic_features]

    # Initialize History
    # We need separate history DataFrames/Arrays because scaling is different!
    
    # 1. Prepare Speed Model History
    hist_speed = historical_df[speed_features].copy()
    hist_speed[non_cyclic_speed] = speed_scaler.transform(hist_speed[non_cyclic_speed])
    
    # 2. Prepare Volume Model History
    hist_vol = historical_df[vol_features].copy()
    hist_vol[non_cyclic_vol] = vol_scaler.transform(hist_vol[non_cyclic_vol])

    results = {
        'timestamps': [],
        'speed': [],
        'volume': []
    }

    forecast_idx = 0

    print(f"    Starting chained prediction loop for {len(forecast_df)} hours...", flush=True)

    # Safety check to prevent infinite loops
    max_iterations = len(forecast_df) + 10
    iteration_count = 0

    ## Here is the MAIN loop for chain prediction in the following order: Time/Weather --> Volume --> Speed

    while forecast_idx < len(forecast_df):
        iteration_count += 1
        if iteration_count > max_iterations:
            print(f"\n    WARNING: Exceeded max iterations ({max_iterations}), breaking loop!", flush=True)
            break
        # Predict one step (or chunk) at a time. 
        # Simplest is 1 step at a time to maintain strict chain dependency.
        # For efficiency, we can predict chunks, but we need to be careful about updating history.
        # Since our models output PRED_STEPS (5 hours), but we only strictly need the NEXT hour to continue
        # the chain for the hour after that, let's use the first output of the prediction.
        
        # Current Step Inputs
        if len(hist_speed) < SEQ_LEN:
            break

        # --- A. Predict Volume (t+1) ---
        input_seq_vol = hist_vol.iloc[-SEQ_LEN:][vol_features].values
        X_seq_vol = np.array([input_seq_vol])
        X_stat_vol = np.array([vol_stat_idx])
        
        # Predict (returns 5 steps)
        pred_vol_scaled = vol_model.predict([X_seq_vol, X_stat_vol], verbose=0)
        
        # Extract 1st step prediction
        pred_vol_val_scaled = pred_vol_scaled[0, 0]
        
        # Inverse transform volume
        # Create dummy array for inverse transform
        dummy_vol = np.zeros((1, len(non_cyclic_vol)))
        vol_target_idx = non_cyclic_vol.index('vehicle_count')
        dummy_vol[0, vol_target_idx] = pred_vol_val_scaled
        dummy_vol_inv = vol_scaler.inverse_transform(dummy_vol)
        pred_vol_real = dummy_vol_inv[0, vol_target_idx]
        
        # Ensure non-negative volume
        pred_vol_real = max(0, pred_vol_real)

        # --- B. Predict Speed (t+1) ---
        input_seq_speed = hist_speed.iloc[-SEQ_LEN:][speed_features].values
        X_seq_speed = np.array([input_seq_speed])
        X_stat_speed = np.array([speed_stat_idx])

        pred_speed_scaled = speed_model.predict([X_seq_speed, X_stat_speed], verbose=0)
        pred_speed_val_scaled = pred_speed_scaled[0, 0]

        # Inverse transform speed
        dummy_speed = np.zeros((1, len(non_cyclic_speed)))
        speed_target_idx = non_cyclic_speed.index('target_speed')
        dummy_speed[0, speed_target_idx] = pred_speed_val_scaled
        dummy_speed_inv = speed_scaler.inverse_transform(dummy_speed)
        pred_speed_real = dummy_speed_inv[0, speed_target_idx]

        # --- C. Update History ---
        # Get next weather data
        next_weather = forecast_df.iloc[forecast_idx]
        
        # timestamp
        results['timestamps'].append(next_weather['ts_hour'])
        results['speed'].append(pred_speed_real)
        results['volume'].append(pred_vol_real)

        # Create new row for Speed History
        new_row_speed = next_weather[speed_features[2:]].to_dict() # Time + Weather
        new_row_speed['target_speed'] = pred_speed_real
        new_row_speed['vehicle_count'] = pred_vol_real # Use predicted volume!
        
        # Scale and append to speed history
        df_new_speed = pd.DataFrame([new_row_speed])[speed_features]
        df_new_speed[non_cyclic_speed] = speed_scaler.transform(df_new_speed[non_cyclic_speed])
        hist_speed = pd.concat([hist_speed, df_new_speed], ignore_index=True)

        # Create new row for Volume History
        new_row_vol = next_weather[vol_features[1:]].to_dict() # Time + Weather
        new_row_vol['vehicle_count'] = pred_vol_real # Use predicted volume!
        
        # Scale and append to volume history
        df_new_vol = pd.DataFrame([new_row_vol])[vol_features]
        df_new_vol[non_cyclic_vol] = vol_scaler.transform(df_new_vol[non_cyclic_vol])
        hist_vol = pd.concat([hist_vol, df_new_vol], ignore_index=True)

        forecast_idx += 1
        if forecast_idx % 24 == 0:
             print(f"    Predicted {forecast_idx}/{len(forecast_df)} hours", flush=True)

    return results


def get_station_name(station_id):
    """Get station name from database."""
    con = duckdb.connect(DB_PATH)
    query = f"SELECT station_name FROM silver.dim_station WHERE tms_number = {station_id}"
    result = con.execute(query).fetchdf()
    con.close()
    return result['station_name'].iloc[0] if not result.empty else f"station_{station_id}"


def get_current_state(station_id, lane_num):
    """
    Get the absolute latest (current) state from the database.
    This is the most recent actual measurement, not from historical sequence.
    """
    con = duckdb.connect(DB_PATH)
    query = f"""
        SELECT
            tms_number,
            ts_hour,
            avg_speed_lane_{lane_num} as target_speed,
            vehicle_count
        FROM gold.traffic_and_weather_lane{lane_num}
        WHERE tms_number = {station_id}
        ORDER BY ts_hour DESC
        LIMIT 1
    """
    result = con.execute(query).fetchdf()
    con.close()

    if result.empty:
        return None

    return result.iloc[0]


def prepare_station_data(station_id, lane_num, results, historical_df):
    """
    Prepare data for a single station.
    Returns current state and forecast dataframes.
    """
    station_name = get_station_name(station_id)

    # 1. Current State (absolute latest actual data point from database)
    latest_actual = get_current_state(station_id, lane_num)

    if latest_actual is None:
        # Fallback to historical_df if no current data found
        latest_actual = historical_df.iloc[-1]

    current_state = pd.DataFrame({
        'tmsNumber': [station_id],
        'station_name': [station_name],
        'timestamp': [latest_actual['ts_hour']],
        'speed': [latest_actual['target_speed']],
        'volume': [latest_actual['vehicle_count']]
    })

    # 2. Forecast (predictions)
    forecast = pd.DataFrame({
        'tmsNumber': station_id,
        'station_name': station_name,
        'timestamp': results['timestamps'],
        'speed_pred': results['speed'],
        'volume_pred': results['volume']
    })

    return current_state, forecast


def save_combined_predictions(all_current_states, all_forecasts, lane_num, road):
    """
    Save combined predictions for all stations to single parquet files.
    """
    if not all_current_states or not all_forecasts:
        print("No data to save.")
        return None, None

    # Combine all station data
    current_state_df = pd.concat(all_current_states, ignore_index=True)
    forecast_df = pd.concat(all_forecasts, ignore_index=True)

    # Sort by station and timestamp
    current_state_df = current_state_df.sort_values(['tmsNumber', 'timestamp']).reset_index(drop=True)
    forecast_df = forecast_df.sort_values(['tmsNumber', 'timestamp']).reset_index(drop=True)

    # Save as parquet files
    timestamp_str = datetime.now().strftime('%Y%m%d_%H%M%S')
    current_state_path = Path(PREDICTIONS_DIR) / f"current_state_{road}_lane{lane_num}_{timestamp_str}.parquet"
    forecast_path = Path(PREDICTIONS_DIR) / f"forecast_{road}_lane{lane_num}_{timestamp_str}.parquet"

    current_state_df.to_parquet(current_state_path, index=False)
    forecast_df.to_parquet(forecast_path, index=False)

    print(f"\nSaved combined predictions:")
    print(f"  Current state: {current_state_path} ({len(current_state_df)} rows)")
    print(f"  Forecast: {forecast_path} ({len(forecast_df)} rows)")

    return current_state_path, forecast_path


def process_lane(lane_num, road, station_filter, hours, speed_model_type="transformer", volume_model_type="lstm"):
    print(f"\n{'='*80}")
    print(f"Processing Lane {lane_num}")
    print(f"{'='*80}")
    print(f"Speed model:  {speed_model_type.upper()}")
    print(f"Volume model: {volume_model_type.upper()}\n")

    # Determine prefix for speed model
    if speed_model_type == "lstm":
        speed_prefix = "lstm_speed_model"
    elif speed_model_type == "transformer":
        speed_prefix = "transformer_speed_model"
    else:
        raise ValueError(f"Unknown speed_model_type: {speed_model_type}. Choose 'lstm' or 'transformer'.")

    # Determine prefix for volume model
    if volume_model_type == "lstm":
        volume_prefix = "lstm_volume_model"
    elif volume_model_type == "transformer":
        volume_prefix = "transformer_volume_model"
    else:
        raise ValueError(f"Unknown volume_model_type: {volume_model_type}. Choose 'lstm' or 'transformer'.")

    try:
        # Load Speed Model
        speed_pack = load_model_artifacts(lane_num, prefix=speed_prefix)

        # Load Volume Model
        vol_pack = load_model_artifacts(lane_num, prefix=volume_prefix)
    except Exception as e:
        print(f"Error loading models: {e}")
        return False
    # Get stations from Speed Model Map (assuming volume model has same stations)
    station_to_idx = speed_pack[2]
    # Determine stations
    con = duckdb.connect(DB_PATH)
    if station_filter:
        stations = [station_filter]
    else:
        stations_df = con.execute(f"SELECT tms_number FROM silver.dim_station WHERE station_name LIKE '{road}_%'").fetchdf()
        stations = stations_df['tms_number'].tolist()
    con.close()
    stations = [s for s in stations if s in station_to_idx]
    print(f"Predicting for {len(stations)} stations.")
    cyclic_features = ['hour_sin', 'hour_cos', 'weekday_sin', 'weekday_cos', 'month_sin', 'month_cos']

    # Collect all predictions
    all_current_states = []
    all_forecasts = []
    success_count = 0

    for idx, station_id in enumerate(stations, 1):
        print(f"\n[{idx}/{len(stations)}] Processing Station {station_id}...", flush=True)
        try:
            print(f"  Loading historical data...", flush=True)
            hist_df = load_historical_traffic(lane_num, station_id)

            print(f"  Loading forecast data...", flush=True)
            fore_df = load_forecast_features(station_id, hours)
            if fore_df.empty:
                print(f"  ⚠ No forecast data available, skipping.")
                continue

            print(f"  Running predictions for {len(fore_df)} hours...", flush=True)
            results = predict_chained(
                speed_pack, vol_pack, station_id, hist_df, fore_df, cyclic_features
            )

            print(f"  Preparing output data...", flush=True)
            current_state, forecast = prepare_station_data(station_id, lane_num, results, hist_df)
            all_current_states.append(current_state)
            all_forecasts.append(forecast)
            success_count += 1
            print(f"  ✓ Success ({len(forecast)} forecast hours)", flush=True)
        except Exception as e:
            print(f"  ✗ Error: {e}", flush=True)

    # Save combined predictions
    if all_current_states and all_forecasts:
        save_combined_predictions(all_current_states, all_forecasts, lane_num, road)

    print(f"\nLane {lane_num} Complete: {success_count}/{len(stations)} success.")
    return True

def main():
    parser = argparse.ArgumentParser(
        description='Traffic prediction using chained speed and volume models',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Transformer for speed, LSTM for volume (recommended combination)
  python predict_traffic.py --lane 1 --speed-model transformer --volume-model lstm

  # LSTM for both models
  python predict_traffic.py --lane 1 --speed-model lstm --volume-model lstm

  # Predict for specific station
  python predict_traffic.py --lane 1 --station 101 --speed-model transformer --volume-model lstm
        """
    )
    parser.add_argument('--lane', type=int, choices=[1, 2],
                        help='Lane number to predict (default: both lanes)')
    parser.add_argument('--road', type=str, default='vt4',
                        help='Road filter (default: vt4)')
    parser.add_argument('--station', type=int,
                        help='Specific station ID to predict (optional)')
    parser.add_argument('--hours', type=int,
                        help='Number of forecast hours (default: all available)')
    parser.add_argument('--speed-model', type=str, choices=['lstm', 'transformer'],
                        default='transformer',
                        help="Model type for SPEED prediction (default: transformer)")
    parser.add_argument('--volume-model', type=str, choices=['lstm', 'transformer'],
                        default='lstm',
                        help="Model type for VOLUME prediction (default: lstm)")

    args = parser.parse_args()

    # Show configuration
    print("\n" + "="*80)
    print("TRAFFIC PREDICTION CONFIGURATION")
    print("="*80)
    print(f"Lane(s):       {args.lane if args.lane else 'Both (1, 2)'}")
    print(f"Road:          {args.road}")
    print(f"Station:       {args.station if args.station else 'All stations'}")
    print(f"Hours:         {args.hours if args.hours else 'All available forecast'}")
    print(f"Speed Model:   {args.speed_model.upper()}")
    print(f"Volume Model:  {args.volume_model.upper()}")
    print("="*80 + "\n")

    lanes = [args.lane] if args.lane else [1, 2]
    for lane in lanes:
        process_lane(lane, args.road, args.station, args.hours,
                    speed_model_type=args.speed_model,
                    volume_model_type=args.volume_model)

if __name__ == "__main__":
    main()