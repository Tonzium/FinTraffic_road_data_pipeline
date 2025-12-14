#!/usr/bin/env python3
"""
Chained Prediction System Evaluation

Evaluates the ENTIRE chained prediction pipeline:
1. Volume Model predicts vehicle_count
2. Speed Model uses PREDICTED vehicle_count (not actual!)
3. Measures real-world error propagation

This shows TRUE production performance vs individual model evaluation.

By default its transformer for speed and lstm for volume

Usage:
    python evaluate_chained_prediction.py --lane 1 --volume-version 2 --speed-version 3
    python evaluate_chained_prediction.py --lane 2 --volume-version 2 --speed-version 1

Where you see .parquet (evaluation results):

  neural_solution/evaluations/
  ├── transformer_speed_model_lane1_v003_eval_*.parquet  ← Single eval
  ├── lstm_volume_model_lane1_v002_eval_*.parquet        ← Single eval
  └── chained/
      └── chained_eval_lane1_vol_v002_speed_v003_*.parquet  ← Chained eval

"""

import os
import argparse
import duckdb
import pandas as pd
import numpy as np
import pickle
import tensorflow as tf
from pathlib import Path
from datetime import datetime
import warnings

warnings.filterwarnings('ignore', message='X does not have valid feature names')

# Configuration
from config.model_config import DB_PATH, SEQ_LEN, PRED_STEPS, TRAIN_RATIO

# Output directory
CHAINED_EVAL_DIR = 'evaluations/chained'
os.makedirs(CHAINED_EVAL_DIR, exist_ok=True)


def load_model_artifacts(model_prefix, lane_num, version):
    """Load model, scaler, and station mapping."""
    model_dir = Path(f"models/lane{lane_num}")

    # Find model file
    model_pattern = f"{model_prefix}_v{version:03d}_*.keras"
    model_files = list(model_dir.glob(model_pattern))

    if not model_files:
        raise FileNotFoundError(f"No model found: {model_pattern} in {model_dir}")

    model_path = model_files[0]
    print(f"Loading {model_prefix}: {model_path.name}")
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

    return model, scaler, station_to_idx


def load_test_data(lane_num):
    """Load test data for all stations."""
    con = duckdb.connect(DB_PATH)

    # Get Highway 4 stations
    stations_query = "SELECT tms_number FROM silver.dim_station WHERE station_name LIKE 'vt4_%'"
    stations_df = con.execute(stations_query).fetchdf()
    target_stations = tuple(stations_df['tms_number'].tolist())

    if not target_stations:
        print("No Highway 4 stations found.")
        con.close()
        return pd.DataFrame()

    # Load test data (same structure as training)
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
        WHERE tms_number IN {target_stations}
        ORDER BY tms_number, ts_hour
    """
    df = con.execute(query).fetchdf()
    con.close()

    # Split to test data only (same as training)
    dates = df['ts_hour'].sort_values().unique()
    split_idx = int(len(dates) * TRAIN_RATIO)
    split_date = dates[split_idx]

    test_df = df[df['ts_hour'] >= split_date].copy()
    print(f"Loaded {len(test_df)} test rows from {len(target_stations)} stations.")

    return test_df


def evaluate_chained_system(lane_num, volume_version, speed_version, max_hours=500):
    """
    Evaluate chained prediction system:
    1. Predict volume with volume model
    2. Use predicted volume in speed model (not actual!)
    3. Compare to individual model performance
    """
    print(f"\n{'='*80}")
    print(f"CHAINED SYSTEM EVALUATION - Lane {lane_num}")
    print(f"Volume Model: lstm_volume_model v{volume_version:03d}")
    print(f"Speed Model: transformer_speed_model v{speed_version:03d}")
    print(f"{'='*80}\n")

    # Load both models
    volume_model, volume_scaler, volume_station_map = load_model_artifacts(
        "lstm_volume_model", lane_num, volume_version
    )
    speed_model, speed_scaler, speed_station_map = load_model_artifacts(
        "transformer_speed_model", lane_num, speed_version
    )

    # Ensure same stations
    common_stations = set(volume_station_map.keys()) & set(speed_station_map.keys())
    print(f"Common stations: {len(common_stations)}")

    if not common_stations:
        raise ValueError("No common stations between volume and speed models!")

    # Load test data
    test_df = load_test_data(lane_num)
    if test_df.empty:
        raise ValueError("No test data available")

    test_df = test_df.ffill().bfill()

    # Feature columns - SEPARATE for volume and speed models (like in training!)
    # Speed model features (14): includes target_speed
    speed_feature_cols = [c for c in test_df.columns if c not in ['tms_number', 'ts_hour']]

    # Volume model features (13): EXCLUDES target_speed
    volume_feature_cols = [c for c in speed_feature_cols if c != 'target_speed']

    cyclic_features = ['hour_sin', 'hour_cos', 'weekday_sin', 'weekday_cos', 'month_sin', 'month_cos']
    non_cyclic_features = [c for c in speed_feature_cols if c not in cyclic_features]

    # Results storage
    all_results = []

    # Process each station
    for station_id in sorted(common_stations):
        print(f"\nProcessing Station {station_id}...")

        station_df = test_df[test_df['tms_number'] == station_id].copy()
        station_df = station_df.sort_values('ts_hour').reset_index(drop=True)

        if len(station_df) < SEQ_LEN + 10:
            print(f"  Skipping - not enough data")
            continue

        # Limit to max_hours for speed
        station_df = station_df.tail(min(max_hours, len(station_df)))

        # Scale features using SPEED scaler (has all features including target_speed)
        # Volume scaler doesn't include target_speed, so would fail!
        station_df[non_cyclic_features] = speed_scaler.transform(station_df[non_cyclic_features])

        # Get station indices
        vol_idx = volume_station_map[station_id]
        speed_idx = speed_station_map[station_id]

        # Extract indices for target variables
        vehicle_count_idx = non_cyclic_features.index('vehicle_count')
        target_speed_idx = non_cyclic_features.index('target_speed')

        # Sliding window evaluation
        timestamps = []
        actual_speeds = []
        predicted_speeds_chained = []
        predicted_speeds_individual = []
        predicted_volumes = []
        actual_volumes = []

        num_predictions = len(station_df) - SEQ_LEN
        print(f"  Making {num_predictions} predictions...")

        for i in range(SEQ_LEN, len(station_df)):
            timestamp = station_df.iloc[i]['ts_hour']

            # Get sequences - DIFFERENT for volume and speed models!
            seq_data_speed = station_df.iloc[i-SEQ_LEN:i][speed_feature_cols].values  # 14 features
            seq_data_volume = station_df.iloc[i-SEQ_LEN:i][volume_feature_cols].values  # 13 features

            # Actual values
            actual_speed_scaled = station_df.iloc[i]['target_speed']
            actual_volume_scaled = station_df.iloc[i]['vehicle_count']

            # === CHAINED PREDICTION ===
            # Step 1: Predict volume (use 13-feature sequence)
            X_seq_vol = np.array([seq_data_volume])
            X_stat_vol = np.array([vol_idx])
            pred_volume_scaled = volume_model.predict([X_seq_vol, X_stat_vol], verbose=0)[0, 0]

            # Step 2: Replace vehicle_count in SPEED features with PREDICTED value
            seq_data_speed_with_pred_volume = seq_data_speed.copy()
            seq_data_speed_with_pred_volume[-1, vehicle_count_idx] = pred_volume_scaled

            # Step 3: Predict speed using PREDICTED volume (use 14-feature sequence)
            X_seq_speed = np.array([seq_data_speed_with_pred_volume])
            X_stat_speed = np.array([speed_idx])
            pred_speed_chained_scaled = speed_model.predict([X_seq_speed, X_stat_speed], verbose=0)[0, 0]

            # === INDIVIDUAL PREDICTION (for comparison) ===
            # Speed model with ACTUAL volume (use 14-feature sequence)
            X_seq_speed_actual = np.array([seq_data_speed])
            pred_speed_individual_scaled = speed_model.predict([X_seq_speed_actual, X_stat_speed], verbose=0)[0, 0]

            # Inverse transform to real values
            # Speed
            dummy_speed = np.zeros((1, len(non_cyclic_features)))
            dummy_speed[0, target_speed_idx] = pred_speed_chained_scaled
            pred_speed_chained = speed_scaler.inverse_transform(dummy_speed)[0, target_speed_idx]

            dummy_speed[0, target_speed_idx] = pred_speed_individual_scaled
            pred_speed_individual = speed_scaler.inverse_transform(dummy_speed)[0, target_speed_idx]

            dummy_speed[0, target_speed_idx] = actual_speed_scaled
            actual_speed = speed_scaler.inverse_transform(dummy_speed)[0, target_speed_idx]

            # Volume (use speed_scaler since we scaled everything with it)
            dummy_vol = np.zeros((1, len(non_cyclic_features)))
            dummy_vol[0, vehicle_count_idx] = pred_volume_scaled
            pred_volume = speed_scaler.inverse_transform(dummy_vol)[0, vehicle_count_idx]

            dummy_vol[0, vehicle_count_idx] = actual_volume_scaled
            actual_volume = speed_scaler.inverse_transform(dummy_vol)[0, vehicle_count_idx]

            # Store results
            timestamps.append(timestamp)
            actual_speeds.append(actual_speed)
            predicted_speeds_chained.append(pred_speed_chained)
            predicted_speeds_individual.append(pred_speed_individual)
            predicted_volumes.append(pred_volume)
            actual_volumes.append(actual_volume)

        # Calculate metrics for this station
        actual_speeds = np.array(actual_speeds)
        predicted_speeds_chained = np.array(predicted_speeds_chained)
        predicted_speeds_individual = np.array(predicted_speeds_individual)

        mae_chained = np.mean(np.abs(actual_speeds - predicted_speeds_chained))
        mae_individual = np.mean(np.abs(actual_speeds - predicted_speeds_individual))
        error_propagation = mae_chained - mae_individual

        volume_mae = np.mean(np.abs(np.array(actual_volumes) - np.array(predicted_volumes)))

        print(f"  Speed MAE (Individual): {mae_individual:.2f} km/h")
        print(f"  Speed MAE (Chained):    {mae_chained:.2f} km/h")
        print(f"  Error Propagation:      +{error_propagation:.2f} km/h")
        print(f"  Volume MAE:             {volume_mae:.2f} veh/h")

        # Store detailed results
        for j in range(len(timestamps)):
            all_results.append({
                'station_id': station_id,
                'station_name': f"vt4_{station_id}",
                'timestamp': timestamps[j],
                'actual_speed': actual_speeds[j],
                'predicted_speed_chained': predicted_speeds_chained[j],
                'predicted_speed_individual': predicted_speeds_individual[j],
                'actual_volume': actual_volumes[j],
                'predicted_volume': predicted_volumes[j],
                'mae_chained': mae_chained,
                'mae_individual': mae_individual,
                'error_propagation': error_propagation,
                'volume_mae': volume_mae
            })

    # Create results DataFrame
    results_df = pd.DataFrame(all_results)

    # Overall metrics
    overall_mae_chained = np.mean(np.abs(results_df['actual_speed'] - results_df['predicted_speed_chained']))
    overall_mae_individual = np.mean(np.abs(results_df['actual_speed'] - results_df['predicted_speed_individual']))
    overall_error_propagation = overall_mae_chained - overall_mae_individual
    overall_volume_mae = np.mean(np.abs(results_df['actual_volume'] - results_df['predicted_volume']))

    print(f"\n{'='*80}")
    print("OVERALL RESULTS")
    print(f"{'='*80}")
    print(f"Speed MAE (Individual Model):  {overall_mae_individual:.2f} km/h")
    print(f"Speed MAE (Chained System):    {overall_mae_chained:.2f} km/h")
    print(f"Error Propagation:             +{overall_error_propagation:.2f} km/h ({overall_error_propagation/overall_mae_individual*100:.1f}%)")
    print(f"Volume MAE:                    {overall_volume_mae:.2f} veh/h")
    print(f"Total Predictions:             {len(results_df):,}")
    print(f"Stations Evaluated:            {len(common_stations)}")

    # Save results
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_file = os.path.join(
        CHAINED_EVAL_DIR,
        f"chained_eval_lane{lane_num}_vol_v{volume_version:03d}_speed_v{speed_version:03d}_{timestamp}.parquet"
    )
    results_df.to_parquet(output_file, index=False)
    print(f"\nResults saved: {output_file}")

    return results_df


def main():
    parser = argparse.ArgumentParser(description="Evaluate Chained Prediction System")
    parser.add_argument('--lane', type=int, required=True, choices=[1, 2], help='Lane number')
    parser.add_argument('--volume-version', type=int, required=True, help='LSTM volume model version')
    parser.add_argument('--speed-version', type=int, required=True, help='Transformer speed model version')
    parser.add_argument('--max-hours', type=int, default=500, help='Max hours to evaluate per station')

    args = parser.parse_args()

    evaluate_chained_system(
        lane_num=args.lane,
        volume_version=args.volume_version,
        speed_version=args.speed_version,
        max_hours=args.max_hours
    )


if __name__ == "__main__":
    main()
