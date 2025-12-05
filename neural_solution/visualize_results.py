#!/usr/bin/env python3
"""
Visualize Traffic Predictions (Speed) - Supports LSTM and Transformer

Usage:
    python visualize_results.py --lane 1 --type lstm_speed_model             # Visualize standard LSTM
    python visualize_results.py --lane 1 --type transformer_model            # Visualize Transformer
    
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
STATIONS_PER_IMAGE = 4
SEQ_LEN = 168  # Default, but we should try to read from metadata if possible, or assume 168

def visualize_lane(lane_num, model_prefix):
    print(f"\n--- Visualizing {model_prefix} - Lane {lane_num} ---")
    
    # 1. Locate Model
    model_path = get_latest_model(lane_num, prefix=model_prefix)
    if not model_path:
        print(f"Error: No model found with prefix '{model_prefix}' for Lane {lane_num}")
        return

    print(f"Loading model: {os.path.basename(model_path)}")
    
    # 2. Setup Output Directory
    # Structure: results/<model_prefix>/lane<N>/
    output_dir = os.path.join('results', model_prefix, f'lane{lane_num}')
    os.makedirs(output_dir, exist_ok=True)
    print(f"Saving plots to: {output_dir}")

    # 3. Load Artifacts
    try:
        model = tf.keras.models.load_model(model_path, safe_mode=False)
        
        # Parse version
        basename = os.path.basename(model_path)
        # Expected: {prefix}_v{version}_...
        version_part = basename.split(f"{model_prefix}_v")[1]
        version = int(version_part.split('_')[0])
        
        model_dir = os.path.dirname(model_path)
        
        # Determine scaler/map names based on prefix convention
        # Convention: {prefix}_v{version} where prefix is like "model", "transformer_model", "volume_model"
        # Scaler convention: "scaler" (for "model"), "transformer_scaler" (for "transformer_model"), "volume_scaler" (for "volume_model")

        if model_prefix == "model":
            scaler_prefix = "scaler"
            map_prefix = "station_map"
        elif model_prefix == "lstm_speed_model":
            scaler_prefix = "lstm_speed_scaler"
            map_prefix = "lstm_speed_map"
        elif model_prefix == "transformer_model":
            scaler_prefix = "transformer_scaler"
            map_prefix = "transformer_model_map"
        elif model_prefix == "volume_model":
            scaler_prefix = "volume_scaler"
            map_prefix = "volume_model_map"
        elif model_prefix == "transformer_volume_model":
            scaler_prefix = "transformer_volume_scaler"
            map_prefix = "transformer_volume_model_map"
        else:
            # Generic fallback
            scaler_prefix = f"{model_prefix}_scaler"
            map_prefix = f"{model_prefix}_map"

        scaler_name = f"{scaler_prefix}_v{version:03d}.pkl"
        map_name = f"{map_prefix}_v{version:03d}.pkl"

        scaler_path = os.path.join(model_dir, scaler_name)
        map_path = os.path.join(model_dir, map_name)
        
        # Check if specific map exists, if not try generic station_map (common fallback for shared station IDs)
        if not os.path.exists(map_path):
             print(f"Map {map_name} not found, checking fallback...")
             fallback_map_path = os.path.join(model_dir, f"station_map_v{version:03d}.pkl")
             if os.path.exists(fallback_map_path):
                 map_path = fallback_map_path
                 print(f"Using fallback map: {os.path.basename(map_path)}")

        print(f"Loading scaler: {os.path.basename(scaler_path)}")
        with open(scaler_path, 'rb') as f:
            scaler = pickle.load(f)
            
        print(f"Loading map: {os.path.basename(map_path)}")
        with open(map_path, 'rb') as f:
            station_map = pickle.load(f)
            
    except Exception as e:
        print(f"Error loading artifacts: {e}")
        return

    # 4. Prepare Data
    all_stations = sorted(list(station_map.keys()))
    print(f"Found {len(all_stations)} stations.")
    
    num_batches = math.ceil(len(all_stations) / STATIONS_PER_IMAGE)
    
    for batch_idx in range(num_batches):
        start_idx = batch_idx * STATIONS_PER_IMAGE
        end_idx = min(start_idx + STATIONS_PER_IMAGE, len(all_stations))
        batch_stations = all_stations[start_idx:end_idx]
        
        print(f"Processing Batch {batch_idx + 1}/{num_batches}...")
        
        fig, axes = plt.subplots(2, 2, figsize=(16, 10))
        axes = axes.flatten()
        
        for i, station_id in enumerate(batch_stations):
            ax = axes[i]
            station_idx = station_map[station_id]
            
            # A. Fetch Data
            con = duckdb.connect(DB_PATH)
            # Get enough data for plotting (e.g. 2 weeks)
            query = f"""
                SELECT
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
                LIMIT 336 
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
            target_col = 'target_speed'
            
            # Identify Non-Cyclic Features (Scaling)
            # This list must match training exactly
            cyclic_features = ['hour_sin', 'hour_cos', 'weekday_sin', 'weekday_cos', 'month_sin', 'month_cos']
            non_cyclic_features = [c for c in feature_cols if c not in cyclic_features]
            
            # Scale
            df_scaled = df.copy()
            df_scaled[non_cyclic_features] = scaler.transform(df[non_cyclic_features])
            data_scaled = df_scaled[feature_cols].values
            
            if len(data_scaled) <= SEQ_LEN:
                ax.text(0.5, 0.5, "Not enough data", ha='center')
                continue

            # C. Predict (One-Step Lookahead for Visualization)
            # We iterate through the history and predict t+1 for each step
            y_true = []
            y_pred = []
            timestamps = []
            
            # Limit plotting range to last ~1 week to be readable
            plot_len = min(168, len(data_scaled) - SEQ_LEN)
            start_plot_idx = len(data_scaled) - plot_len
            
            target_idx_non_cyclic = non_cyclic_features.index(target_col)

            # Optimization: Prepare batch for prediction instead of loop
            # Construct batch of sequences
            X_seq_batch = []
            X_stat_batch = []
            
            indices_to_pred = range(start_plot_idx - 1, len(data_scaled) - 1)
            
            for j in indices_to_pred:
                seq = data_scaled[j - SEQ_LEN + 1 : j + 1]
                X_seq_batch.append(seq)
                X_stat_batch.append(station_idx)
                
                # True value at t+1
                y_true.append(df.iloc[j + 1][target_col])
                timestamps.append(df.iloc[j + 1]['ts_hour'])
            
            X_seq_batch = np.array(X_seq_batch)
            X_stat_batch = np.array(X_stat_batch)
            
            # Predict Batch
            # Output shape: (batch_size, pred_steps)
            preds_scaled = model.predict([X_seq_batch, X_stat_batch], verbose=0)
            
            # Extract 1st hour prediction for each sequence
            pred_values_scaled = preds_scaled[:, 0]
            
            # Inverse Transform
            # Create dummy matrix matching scaler input
            dummy_mat = np.zeros((len(pred_values_scaled), len(non_cyclic_features)))
            dummy_mat[:, target_idx_non_cyclic] = pred_values_scaled
            
            dummy_inv = scaler.inverse_transform(dummy_mat)
            y_pred = dummy_inv[:, target_idx_non_cyclic]
            
            # D. Plot
            mae = np.mean(np.abs(np.array(y_true) - y_pred))
            
            ax.plot(timestamps, y_true, label='Actual', color='black', alpha=0.6, linewidth=1.5)
            ax.plot(timestamps, y_pred, label='Predicted (t+1)', color='#00ccff', linestyle='--', linewidth=1.5)
            ax.set_title(f"Station {station_id} - MAE: {mae:.2f} km/h", fontsize=10)
            ax.legend(loc='lower left', fontsize='small')
            ax.grid(True, alpha=0.3)
            ax.tick_params(axis='x', rotation=30, labelsize=8)

        # Clean up empty subplots
        for j in range(len(batch_stations), 4):
            fig.delaxes(axes[j])
            
        plt.tight_layout()
        out_file = os.path.join(output_dir, f'batch_{batch_idx + 1}.png')
        plt.savefig(out_file)
        plt.close(fig)
        print(f"Saved {out_file}")

    print(f"\nVisualization Complete for {model_prefix} - Lane {lane_num}")


def main():
    parser = argparse.ArgumentParser(description="Visualize Traffic Model Results")
    parser.add_argument('--lane', type=int, default=1, choices=[1, 2], help='Lane number')
    parser.add_argument('--type', type=str, default='model', 
                        help='Model prefix (e.g., "model" for LSTM, "transformer_model" for Transformer)')
    
    args = parser.parse_args()
    
    visualize_lane(args.lane, args.type)

if __name__ == "__main__":
    main()
