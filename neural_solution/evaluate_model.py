#!/usr/bin/env python3
"""
Run this file AFTER prediction_traffic.py

Dynamic Model Evaluation - Generate Interactive Test Set Predictions

What it does:
  - Loads trained model
  - Tests on historical data
  - Calculates MAE, RMSE metrics
  - Creates evaluation files for interactive visualization
  - updates streamlit page 2

Instead of saving static images, this script:
1. Loads a trained model
2. Gets test data from database
3. Makes predictions
4. Saves results to parquet for Streamlit
    neural_solution/evaluations/
    ├── transformer_speed_model_lane1_v003_eval_YYYYMMDD_HHMMSS.parquet
    ├── lstm_volume_model_lane1_v002_eval_YYYYMMDD_HHMMSS.parquet
    ├── transformer_speed_model_lane2_v001_eval_YYYYMMDD_HHMMSS.parquet
    └── lstm_volume_model_lane2_v002_eval_YYYYMMDD_HHMMSS.parquet

Usage:
    python evaluate_model.py --model lstm_speed_model --lane 1 --version 1
    python evaluate_model.py --model transformer_volume_model --lane 2 --version 3

    # Evaluate Transformer Speed models
    python evaluate_model.py --model transformer_speed_model --lane 1 --version 3
    python evaluate_model.py --model transformer_speed_model --lane 2 --version 1

    # Evaluate LSTM Volume models
    python evaluate_model.py --model lstm_volume_model --lane 1 --version 2
    python evaluate_model.py --model lstm_volume_model --lane 2 --version 2
"""

import os
import argparse
import duckdb
import pandas as pd
import numpy as np
import pickle
import tensorflow as tf
import joblib
from pathlib import Path
from datetime import datetime

# Configuration
from config.model_config import DB_PATH, SEQ_LEN, PRED_STEPS

# Output directory
EVALUATIONS_DIR = 'evaluations'
os.makedirs(EVALUATIONS_DIR, exist_ok=True)


def load_model_artifacts(model_prefix, lane_num, version):
    """Load model, scaler, and station mapping."""
    model_dir = Path(f"models/lane{lane_num}")

    # Find model file
    model_pattern = f"{model_prefix}_v{version:03d}_*.keras"
    model_files = list(model_dir.glob(model_pattern))

    if not model_files:
        raise FileNotFoundError(f"No model found: {model_pattern} in {model_dir}")

    model_path = model_files[0]
    print(f"Loading model: {model_path}")
    model = tf.keras.models.load_model(model_path, safe_mode=False)

    # Determine scaler/map prefixes
    if model_prefix.endswith("_model"):
        base = model_prefix.replace("_model", "")
        scaler_prefix = f"{base}_scaler"
        map_prefix = f"{base}_map"
    else:
        raise ValueError(f"Unknown model prefix: {model_prefix}")

    scaler_path = model_dir / f"{scaler_prefix}_v{version:03d}.pkl"
    map_path = model_dir / f"{map_prefix}_v{version:03d}.pkl"

    with open(scaler_path, 'rb') as f:
        scaler = pickle.load(f)

    with open(map_path, 'rb') as f:
        station_to_idx = pickle.load(f)

    print(f"Loaded scaler: {scaler_path.name}")
    print(f"Loaded map: {map_path.name}")
    print(f"Stations in model: {len(station_to_idx)}")

    return model, scaler, station_to_idx


def load_test_data(lane_num, station_id, hours=500):
    """Load recent test data for a station."""
    con = duckdb.connect(DB_PATH)

    # Determine target column based on model type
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
        raise ValueError(f"No data found for station {station_id}")

    # Sort chronologically
    df = df.sort_values('ts_hour').reset_index(drop=True)
    return df


def evaluate_station(model, scaler, station_idx, df, target_col='target_speed', seq_len=SEQ_LEN, pred_steps=PRED_STEPS):
    """Make predictions on test data for visualization."""

    # Determine features
    if target_col == 'target_speed':
        feature_cols = ['target_speed', 'vehicle_count', 'hour_sin', 'hour_cos',
                       'weekday_sin', 'weekday_cos', 'month_sin', 'month_cos',
                       'is_rush_hour', 'is_weekend',
                       'temperature', 'precipitation', 'is_daylight', 'challenging_conditions']
    else:  # volume
        feature_cols = ['vehicle_count', 'hour_sin', 'hour_cos',
                       'weekday_sin', 'weekday_cos', 'month_sin', 'month_cos',
                       'is_rush_hour', 'is_weekend',
                       'temperature', 'precipitation', 'is_daylight', 'challenging_conditions']

    cyclic_features = ['hour_sin', 'hour_cos', 'weekday_sin', 'weekday_cos', 'month_sin', 'month_cos']
    non_cyclic_features = [c for c in feature_cols if c not in cyclic_features]

    # Scale data
    df_scaled = df.copy()
    df_scaled[non_cyclic_features] = scaler.transform(df[non_cyclic_features])

    data_scaled = df_scaled[feature_cols].values
    targets = df[target_col].values

    if len(data_scaled) <= seq_len:
        raise ValueError("Not enough data for evaluation")

    # Generate predictions (rolling window)
    predictions = []
    actuals = []
    timestamps = []

    # Predict from seq_len onwards
    for i in range(seq_len, len(data_scaled) - pred_steps + 1, pred_steps):
        seq = data_scaled[i - seq_len:i]

        # Predict
        X_seq = np.array([seq])
        X_stat = np.array([station_idx])

        pred_scaled = model.predict([X_seq, X_stat], verbose=0)

        # Inverse transform predictions
        for step in range(pred_steps):
            if i + step >= len(targets):
                break

            # Inverse transform prediction
            dummy = np.zeros((1, len(non_cyclic_features)))
            target_idx = non_cyclic_features.index(target_col)
            dummy[0, target_idx] = pred_scaled[0, step]
            dummy_inv = scaler.inverse_transform(dummy)
            pred_val = dummy_inv[0, target_idx]

            predictions.append(pred_val)
            actuals.append(targets[i + step])
            timestamps.append(df.iloc[i + step]['ts_hour'])

    return pd.DataFrame({
        'timestamp': timestamps,
        'actual': actuals,
        'predicted': predictions
    })


def evaluate_all_stations(model_prefix, lane_num, version, max_stations=None):
    """Evaluate model on all stations and save results."""
    print(f"\n{'='*60}")
    print(f"Evaluating {model_prefix} Lane {lane_num} v{version:03d}")
    print(f"{'='*60}\n")

    # Load model
    model, scaler, station_to_idx = load_model_artifacts(model_prefix, lane_num, version)

    # Determine target column
    if 'speed' in model_prefix:
        target_col = 'target_speed'
        unit = 'km/h'
    else:
        target_col = 'vehicle_count'
        unit = 'vehicles'

    # Get stations
    stations = list(station_to_idx.keys())
    if max_stations:
        stations = stations[:max_stations]

    print(f"Evaluating {len(stations)} stations...")

    all_results = []
    errors = []

    for idx, station_id in enumerate(stations, 1):
        try:
            print(f"[{idx}/{len(stations)}] Station {station_id}...", end=' ')

            # Load test data
            df = load_test_data(lane_num, station_id, hours=500)

            # Get station name
            con = duckdb.connect(DB_PATH)
            name_query = f"SELECT station_name FROM silver.dim_station WHERE tms_number = {station_id}"
            station_name = con.execute(name_query).fetchdf()['station_name'].iloc[0]
            con.close()

            # Evaluate
            station_idx = station_to_idx[station_id]
            results = evaluate_station(model, scaler, station_idx, df, target_col)

            # Calculate metrics
            mae = np.mean(np.abs(results['actual'] - results['predicted']))
            rmse = np.sqrt(np.mean((results['actual'] - results['predicted']) ** 2))

            # Add metadata
            results['station_id'] = station_id
            results['station_name'] = station_name
            results['mae'] = mae
            results['rmse'] = rmse

            all_results.append(results)

            print(f"MAE: {mae:.2f} {unit}")

        except Exception as e:
            print(f"ERROR: {e}")
            errors.append((station_id, str(e)))

    if not all_results:
        print("\nNo successful evaluations!")
        return None

    # Combine all results
    combined = pd.concat(all_results, ignore_index=True)

    # Save to parquet
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    output_file = f"{model_prefix}_lane{lane_num}_v{version:03d}_eval_{timestamp}.parquet"
    output_path = Path(EVALUATIONS_DIR) / output_file

    combined.to_parquet(output_path, index=False)

    print(f"\n{'='*60}")
    print(f"Evaluation Complete!")
    print(f"  Successful: {len(all_results)}/{len(stations)} stations")
    print(f"  Errors: {len(errors)}")
    print(f"  Saved to: {output_path}")
    print(f"  Total predictions: {len(combined)} points")
    print(f"{'='*60}\n")

    # Overall metrics
    overall_mae = combined['mae'].mean()
    overall_rmse = combined['rmse'].mean()

    print(f"Overall Metrics:")
    print(f"  Average MAE: {overall_mae:.2f} {unit}")
    print(f"  Average RMSE: {overall_rmse:.2f} {unit}")

    return output_path


def main():
    parser = argparse.ArgumentParser(description='Evaluate trained model on test data')
    parser.add_argument('--model', required=True,
                       choices=['lstm_speed_model', 'lstm_volume_model',
                               'transformer_speed_model', 'transformer_volume_model'],
                       help='Model type to evaluate')
    parser.add_argument('--lane', type=int, required=True, choices=[1, 2],
                       help='Lane number')
    parser.add_argument('--version', type=int, required=True,
                       help='Model version number')
    parser.add_argument('--max-stations', type=int, default=None,
                       help='Limit number of stations (for testing)')

    args = parser.parse_args()

    evaluate_all_stations(
        model_prefix=args.model,
        lane_num=args.lane,
        version=args.version,
        max_stations=args.max_stations
    )


if __name__ == "__main__":
    main()
