#!/usr/bin/env python3
"""
Traffic Speed Prediction using Weather Forecast

This script:
1. Loads the latest 168 hours of actual traffic data (for context)
2. Loads 16-day weather forecast from gold.forecast_features
3. Uses trained LSTM model to predict traffic speeds
4. Iteratively predicts future speeds using previous predictions
5. Saves predictions to CSV (one file per station)

Usage:
    # Predict for BOTH lanes, ALL vt4 stations (default)
    python predict_traffic.py

    # Predict for only Lane 1, all vt4 stations
    python predict_traffic.py --lane 1

    # Predict for both lanes, all vt6 stations
    python predict_traffic.py --road vt6

    # Predict for a single station only (both lanes)
    python predict_traffic.py --station 7

    # Predict Lane 1 only, single station
    python predict_traffic.py --lane 1 --station 7

    # Limit prediction horizon to 48 hours
    python predict_traffic.py --hours 48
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

# Output directory for predictions
PREDICTIONS_DIR = 'predictions'
os.makedirs(PREDICTIONS_DIR, exist_ok=True)


def get_latest_model(lane_num):
    """Find the latest trained model for a lane."""
    model_dir = Path(f"models/lane{lane_num}")

    if not model_dir.exists():
        raise FileNotFoundError(f"No models found for lane {lane_num}")

    # Find all model files
    model_files = list(model_dir.glob("model_v*.keras"))

    if not model_files:
        raise FileNotFoundError(f"No trained models found in {model_dir}")

    # Sort by version number and get latest
    latest_model = sorted(model_files)[-1]
    version = int(latest_model.stem.split('_')[1][1:])

    return latest_model, version


def load_model_artifacts(lane_num, version):
    """Load model, scaler, and station mapping."""
    print(f"\nLoading model artifacts for Lane {lane_num} v{version:03d}...")

    model_dir = Path(f"models/lane{lane_num}")

    # Load model
    model_path = list(model_dir.glob(f"model_v{version:03d}_*.keras"))[0]
    model = tf.keras.models.load_model(model_path)
    print(f"Loaded model: {model_path.name}")

    # Load scaler
    scaler_path = model_dir / f"scaler_v{version:03d}.pkl"
    with open(scaler_path, 'rb') as f:
        scaler = pickle.load(f)
    print(f"Loaded scaler: {scaler_path.name}")

    # Load station mapping
    mapping_path = model_dir / f"station_map_v{version:03d}.pkl"
    with open(mapping_path, 'rb') as f:
        station_to_idx = pickle.load(f)
    print(f"Loaded station mapping: {mapping_path.name}")

    return model, scaler, station_to_idx


def load_historical_traffic(lane_num, station_id, hours=SEQ_LEN):
    """Load recent historical traffic data to initialize predictions."""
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

    # Sort chronologically (was DESC in query)
    df = df.sort_values('ts_hour').reset_index(drop=True)

    print(f"Loaded {len(df)} hours of historical traffic data")
    print(f"Period: {df['ts_hour'].min()} to {df['ts_hour'].max()}")

    return df


def load_forecast_features(station_id, hours=None):
    """Load weather forecast features from gold layer."""
    con = duckdb.connect(DB_PATH)

    limit_clause = f"LIMIT {hours}" if hours else ""

    query = f"""
        SELECT
            tms_number,
            ts_hour,
            hour_sin, hour_cos,
            weekday_sin, weekday_cos,
            month_sin, month_cos,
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

    if df.empty:
        raise ValueError(f"No forecast data found for station {station_id}")

    print(f"Loaded {len(df)} hours of forecast features")
    print(f"Period: {df['ts_hour'].min()} to {df['ts_hour'].max()}")

    return df


def predict_iteratively(model, scaler, station_idx, historical_df, forecast_df, cyclic_features):
    """
    Make iterative predictions using forecast weather.

    Uses the last 168 hours of actual data, then predicts forward iteratively.
    Each prediction becomes part of the history for the next prediction.
    """
    print(f"\nStarting iterative prediction...")
    print(f"  Historical data: {len(historical_df)} hours")
    print(f"  Forecast horizon: {len(forecast_df)} hours")

    # Feature columns (excluding ts_hour and tms_number)
    feature_cols = ['target_speed', 'vehicle_count', 'hour_sin', 'hour_cos',
                    'weekday_sin', 'weekday_cos', 'month_sin', 'month_cos',
                    'temperature', 'precipitation', 'is_daylight', 'challenging_conditions']

    non_cyclic_features = [c for c in feature_cols if c not in cyclic_features]

    # Initialize with historical data
    history = historical_df[feature_cols].copy()

    # Scale non-cyclic features in historical data
    history[non_cyclic_features] = scaler.transform(history[non_cyclic_features])

    all_predictions = []
    prediction_timestamps = []

    # Predict in chunks of PRED_STEPS hours
    forecast_idx = 0

    while forecast_idx < len(forecast_df):
        # Get next chunk of forecast weather (up to PRED_STEPS hours)
        chunk_size = min(PRED_STEPS, len(forecast_df) - forecast_idx)
        forecast_chunk = forecast_df.iloc[forecast_idx:forecast_idx + chunk_size]

        # Use last SEQ_LEN hours as input sequence
        if len(history) < SEQ_LEN:
            raise ValueError(f"Not enough historical data. Need {SEQ_LEN}, have {len(history)}")

        input_sequence = history.iloc[-SEQ_LEN:][feature_cols].values

        # Prepare input for model
        X_seq = np.array([input_sequence])  # Shape: (1, SEQ_LEN, num_features)
        X_stat = np.array([station_idx])    # Shape: (1,)

        # Make prediction (returns scaled values)
        y_pred_scaled = model.predict([X_seq, X_stat], verbose=0)  # Shape: (1, PRED_STEPS)

        # Inverse transform predictions
        target_speed_idx = non_cyclic_features.index('target_speed')
        y_pred_real = np.zeros(chunk_size)

        for i in range(chunk_size):
            dummy = np.zeros((1, len(non_cyclic_features)))
            dummy[0, target_speed_idx] = y_pred_scaled[0, i]
            dummy_inv = scaler.inverse_transform(dummy)
            y_pred_real[i] = dummy_inv[0, target_speed_idx]

        # Store predictions
        all_predictions.extend(y_pred_real)
        prediction_timestamps.extend(forecast_chunk['ts_hour'].tolist())

        # Update history with predictions and forecast weather
        for i in range(chunk_size):
            # Create new row with prediction and forecast weather
            new_row = forecast_chunk.iloc[i][feature_cols[2:]].copy()  # Weather + time features

            # Add predicted speed and estimated vehicle count
            new_row_dict = {
                'target_speed': y_pred_real[i],
                'vehicle_count': 0,  # No forecast available for vehicle count
            }
            new_row_dict.update(new_row.to_dict())

            # Scale non-cyclic features
            new_row_scaled = pd.Series(new_row_dict)[feature_cols].copy()
            new_row_scaled[non_cyclic_features] = scaler.transform(
                pd.DataFrame([new_row_scaled[non_cyclic_features].values], columns=non_cyclic_features)
            )[0]

            # Append to history
            history = pd.concat([history, pd.DataFrame([new_row_scaled])], ignore_index=True)

        forecast_idx += chunk_size

        if (forecast_idx % 24) == 0:
            print(f"  Predicted {forecast_idx}/{len(forecast_df)} hours...")

    print(f"Completed {len(all_predictions)} predictions")

    return prediction_timestamps, all_predictions


def save_predictions_csv(station_id, lane_num, timestamps, predictions, output_dir=PREDICTIONS_DIR):
    """Save predictions to CSV file."""
    # Create DataFrame
    results_df = pd.DataFrame({
        'station_id': station_id,
        'lane': lane_num,
        'timestamp': timestamps,
        'predicted_speed_kmh': predictions,
        'prediction_date': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    })

    # Generate filename
    timestamp_str = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"traffic_predictions_station{station_id}_lane{lane_num}_{timestamp_str}.csv"
    filepath = Path(output_dir) / filename

    # Save to CSV
    results_df.to_csv(filepath, index=False)
    print(f"\nPredictions saved to: {filepath}")
    print(f"  Rows: {len(results_df)}")
    print(f"  Time range: {results_df['timestamp'].min()} to {results_df['timestamp'].max()}")

    return filepath


def get_road_stations(road='vt4'):
    """Get all station IDs for a specific road from database."""
    con = duckdb.connect(DB_PATH)
    query = f"""
        SELECT DISTINCT tms_number
        FROM silver.dim_station
        WHERE station_name LIKE '{road}_%'
        ORDER BY tms_number
    """
    stations_df = con.execute(query).fetchdf()
    con.close()

    if stations_df.empty:
        raise ValueError(f"No stations found for road '{road}'. Check station names in dim_station.")

    return stations_df['tms_number'].tolist()


def process_lane(lane_num, road, station_filter, hours, cyclic_features):
    """Process predictions for a single lane."""
    print("\n\n")
    print(f"LANE {lane_num} - {road.upper()}")
    print("\n\n")

    # Load model artifacts
    try:
        model_path, version = get_latest_model(lane_num)
        model, scaler, station_to_idx = load_model_artifacts(lane_num, version)
    except Exception as e:
        print(f"\nError loading model for Lane {lane_num}: {e}")
        return False

    # Determine which stations to process
    if station_filter:
        # Single station specified
        if station_filter not in station_to_idx:
            print(f"\nStation {station_filter} not found in Lane {lane_num} model training data")
            print(f"Available stations for {road}: {sorted(station_to_idx.keys())}")
            return False
        stations = [station_filter]
        print(f"\nProcessing single station: {station_filter}")
    else:
        # Default: all stations for the specified road
        try:
            all_road_stations = get_road_stations(road)
            # Filter to only stations the model was trained on
            stations = [s for s in all_road_stations if s in station_to_idx]

            if not stations:
                print(f"\nNo stations found for road '{road}' in Lane {lane_num} model training data")
                print(f"Model was trained on: {sorted(station_to_idx.keys())}")
                print(f"Available {road} stations in database: {sorted(all_road_stations)}")
                return False

            print(f"\n🚗 Predicting for {len(stations)} {road.upper()} stations")
            print(f"   Stations: {sorted(stations)}")
        except ValueError as e:
            print(f"\n {e}")
            return False

    # Process each station
    success_count = 0
    for station_id in stations:
        print("\n\n)
        print(f"Station {station_id} - Lane {lane_num}")
        print("\n\n")

        try:
            # Load data
            historical_df = load_historical_traffic(lane_num, station_id)
            forecast_df = load_forecast_features(station_id, hours=hours)

            # Get station index
            station_idx = station_to_idx[station_id]

            # Make predictions
            timestamps, predictions = predict_iteratively(
                model, scaler, station_idx, historical_df, forecast_df, cyclic_features
            )

            # Save to CSV
            save_predictions_csv(station_id, lane_num, timestamps, predictions)
            success_count += 1

        except Exception as e:
            print(f"\nError processing station {station_id}: {e}")
            import traceback
            traceback.print_exc()
            continue

    print(f"\nLane {lane_num}: Successfully predicted {success_count}/{len(stations)} stations")
    return True


def main():
    parser = argparse.ArgumentParser(description='Predict traffic speeds using weather forecast')
    parser.add_argument('--lane', type=int, choices=[1, 2], default=None,
                        help='Lane number (1 or 2). Default: predict both lanes')
    parser.add_argument('--road', type=str, default='vt4',
                        help='Road identifier (default: vt4). Examples: vt4, vt5, vt6, vt9')
    parser.add_argument('--station', type=int,
                        help='TMS station number to predict (default: all stations for the road)')
    parser.add_argument('--hours', type=int, default=None,
                        help='Number of hours to predict (default: all available forecast)')

    args = parser.parse_args()

    print("\n\n")
    print(f"TRAFFIC SPEED PREDICTION - 16-DAY FORECAST ({args.road.upper()})")
    print("\n\n")

    # Cyclic features that should not be scaled
    cyclic_features = ['hour_sin', 'hour_cos', 'weekday_sin', 'weekday_cos', 'month_sin', 'month_cos']

    # Determine which lanes to process
    if args.lane:
        lanes = [args.lane]
        print(f"\nProcessing Lane {args.lane} only")
    else:
        lanes = [1, 2]
        print(f"\nProcessing BOTH lanes (Lane 1 and Lane 2)")

    # Process each lane
    results = {}
    for lane_num in lanes:
        success = process_lane(lane_num, args.road, args.station, args.hours, cyclic_features)
        results[lane_num] = success

    # Final summary
    print("\n\n")
    print("PREDICTION COMPLETE!")
    print("\n\n")
    for lane_num, success in results.items():
        status = "Success" if success else "Failed"
        print(f"Lane {lane_num}: {status}")
    print("\n\n")


if __name__ == "__main__":
    main()
