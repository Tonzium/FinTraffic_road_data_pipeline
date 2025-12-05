#!/usr/bin/env python3
"""
Visualize Volume Predictions (Actual vs Predicted) - Supports LSTM and Transformer

Usage:
    python visualize_volume.py --lane 1 --type lstm_volume_model             # Visualize standard LSTM Volume
    python visualize_volume.py --lane 1 --type transformer_volume_model  # Visualize Transformer Volume
"""
import os
# This is optional
os.environ['TF_CPP_MIN_LOG_LEVEL'] = '2' # Suppress TensorFlow INFO/NUMA warnings

import argparse
import duckdb
import pandas as pd
import numpy as np
import pickle
import matplotlib.pyplot as plt
import tensorflow as tf
import math
import warnings
from src.model_utils import get_latest_model

# Configure GPU memory growth
gpus = tf.config.list_physical_devices('GPU')
if gpus:
    try:
        for gpu in gpus:
            tf.config.experimental.set_memory_growth(gpu, True)
    except RuntimeError as e:
        print(e)

# Suppress sklearn feature names warning
warnings.filterwarnings('ignore', message='X does not have valid feature names')

# Configuration
DB_PATH = '../data/warehouse/warehouse.duckdb'
SEQ_LEN = 168  # Should match training config
STATIONS_PER_IMAGE = 4

def visualize_lane(lane_num, model_prefix):
    print(f"--- Visualizing Volume {model_prefix} - Lane {lane_num} ---")
    
    # 1. Setup Output Directory
    # Structure: results/<model_prefix>/lane<N>/
    output_dir = os.path.join('results', model_prefix, f'lane{lane_num}')
    os.makedirs(output_dir, exist_ok=True)
    print(f"Saving plots to: {output_dir}")

    # 2. Load Artifacts (Using the utils to find latest volume model)
    model_path = get_latest_model(lane_num, prefix=model_prefix)
    if not model_path:
        print(f"Error: No model found with prefix '{model_prefix}' for Lane {lane_num}")
        return

    print(f"Loading model: {os.path.basename(model_path)}")
    model = tf.keras.models.load_model(model_path, safe_mode=False)
    
    # Extract version to find matching scaler/map
    basename = os.path.basename(model_path)
    try:
        # Format: {prefix}_v{version}_...
        version_part = basename.split(f"{model_prefix}_v")[1]
        version = int(version_part.split('_')[0])
    except:
        print(f"Error: Could not parse version from {basename}")
        return

    model_dir = os.path.dirname(model_path)
    
    # Determine scaler/map filenames based on prefix
    if model_prefix == "volume_model":
        scaler_name = f"volume_scaler_v{version:03d}.pkl"
        map_name = f"volume_model_map_v{version:03d}.pkl"
    elif model_prefix == "lstm_volume_model":
        scaler_name = f"lstm_volume_scaler_v{version:03d}.pkl"
        map_name = f"lstm_volume_map_v{version:03d}.pkl"
    elif model_prefix == "transformer_volume_model":
        scaler_name = f"transformer_volume_scaler_v{version:03d}.pkl"
        map_name = f"transformer_volume_map_v{version:03d}.pkl"
    else:
        # Fallback
        scaler_name = f"{model_prefix}_scaler_v{version:03d}.pkl"
        map_name = f"{model_prefix}_map_v{version:03d}.pkl"

    scaler_path = os.path.join(model_dir, scaler_name)
    map_path = os.path.join(model_dir, map_name)

    print(f"Loading scaler: {scaler_name}")
    with open(scaler_path, 'rb') as f:
        scaler = pickle.load(f)
        
    print(f"Loading map: {map_name}")
    with open(map_path, 'rb') as f:
        station_map = pickle.load(f)

    all_stations = sorted(list(station_map.keys()))
    print(f"Found {len(all_stations)} stations in the map.")
    
    # 3. Process in batches
    num_batches = math.ceil(len(all_stations) / STATIONS_PER_IMAGE)
    
    for batch_idx in range(num_batches):
        start_idx = batch_idx * STATIONS_PER_IMAGE
        end_idx = min(start_idx + STATIONS_PER_IMAGE, len(all_stations))
        batch_stations = all_stations[start_idx:end_idx]
        
        print(f"Processing Batch {batch_idx + 1}/{num_batches}: Stations {batch_stations}")
        
        fig, axes = plt.subplots(2, 2, figsize=(16, 10))
        axes = axes.flatten()
        
        for i, station_id in enumerate(batch_stations):
            ax = axes[i]
            station_idx = station_map[station_id]
            
            # A. Load Data
            con = duckdb.connect(DB_PATH)
            query = f"""
                SELECT
                    ts_hour,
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
                LIMIT 336  -- 2 weeks of data
            """
            df = con.execute(query).fetchdf()
            con.close()
            
            if df.empty:
                ax.text(0.5, 0.5, "No Data", ha='center')
                continue
                
            df = df.sort_values('ts_hour').reset_index(drop=True)
            df = df.ffill().bfill()
            
            # B. Preprocess
            feature_cols = [c for c in df.columns if c != 'ts_hour']
            target_col = 'vehicle_count'
            
            # Identify feature columns for scaling (must match training)
            cyclic_features = ['hour_sin', 'hour_cos', 'weekday_sin', 'weekday_cos', 'month_sin', 'month_cos']
            non_cyclic_features = [c for c in feature_cols if c not in cyclic_features]
            
            # Scale features
            df_scaled = df.copy()
            df_scaled[non_cyclic_features] = scaler.transform(df[non_cyclic_features])
            data_scaled = df_scaled[feature_cols].values
            
            if len(data_scaled) <= SEQ_LEN:
                ax.text(0.5, 0.5, "Not enough data", ha='center')
                continue

            # C. Batch Prediction for Speed
            # We will predict the *next* step for every point where we have history
            plot_len = min(168, len(data_scaled) - SEQ_LEN)
            start_plot_idx = len(data_scaled) - plot_len
            
            target_col_idx_in_non_cyclic = non_cyclic_features.index(target_col)

            # Construct batches
            X_seq_batch = []
            X_stat_batch = []
            timestamps = []
            y_true = []
            
            indices_to_pred = range(start_plot_idx - 1, len(data_scaled) - 1)
            
            for j in indices_to_pred:
                seq = data_scaled[j - SEQ_LEN + 1 : j + 1]
                X_seq_batch.append(seq)
                X_stat_batch.append(station_idx)
                
                true_next_val = df.iloc[j + 1][target_col]
                y_true.append(true_next_val)
                timestamps.append(df.iloc[j + 1]['ts_hour'])
            
            X_seq_batch = np.array(X_seq_batch)
            X_stat_batch = np.array(X_stat_batch)
            
            # Predict
            # Output: (Batch, PredSteps)
            preds_scaled = model.predict([X_seq_batch, X_stat_batch], verbose=0)
            pred_next_vals_scaled = preds_scaled[:, 0] # 1st step
            
            # Inverse Transform
            dummy = np.zeros((len(pred_next_vals_scaled), len(non_cyclic_features)))
            dummy[:, target_col_idx_in_non_cyclic] = pred_next_vals_scaled
            pred_real = scaler.inverse_transform(dummy)[:, target_col_idx_in_non_cyclic]
            
            # Ensure non-negative
            y_pred = np.maximum(0, pred_real)

            # D. Plot
            mae = np.mean(np.abs(np.array(y_true) - y_pred))
            
            ax.plot(timestamps, y_true, label='Actual', color='black', alpha=0.6)
            ax.plot(timestamps, y_pred, label='Predicted (t+1)', color='#ff9900', linestyle='--')
            ax.set_title(f"Station {station_id} - Vol MAE: {mae:.1f} veh/h", fontsize=10)
            ax.legend(loc='upper left', fontsize='small')
            ax.grid(True, alpha=0.3)
            ax.tick_params(axis='x', rotation=30, labelsize=8)

        # Hide unused
        for j in range(len(batch_stations), 4):
            fig.delaxes(axes[j])
            
        plt.tight_layout()
        output_file = os.path.join(output_dir, f'vol_batch_{batch_idx + 1}.png')
        plt.savefig(output_file)
        plt.close(fig)
        print(f"Saved {output_file}")

    print(f"\nVisualization Complete for {model_prefix} - Lane {lane_num}")

def main():
    parser = argparse.ArgumentParser(description="Visualize Volume Predictions")
    parser.add_argument('--lane', type=int, default=1, choices=[1, 2], help='Lane number')
    parser.add_argument('--type', type=str, default='volume_model', 
                        help='Model prefix (e.g., "volume_model", "transformer_volume_model")')
    
    args = parser.parse_args()
    
    visualize_lane(args.lane, args.type)

if __name__ == "__main__":
    main()