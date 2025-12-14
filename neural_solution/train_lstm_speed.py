#!/usr/bin/env python3
"""
Improved LSTM Traffic Prediction Training Pipeline

Features:
- Automatic model versioning
- Training history visualization
- Metadata tracking
- Better folder organization
- Improved regularization

This script handles the end-to-end training process:
1. Loading data from DuckDB.
2. Preprocessing (handling missing values, scaling).
3. sequence creation for time-series (sliding window).
4. Model building (LSTM + Embedding for Station ID).
5. Training with callbacks (EarlyStopping, ReduceLROnPlateau).
6. Evaluation on test set (unscaled metrics).
7. Saving artifacts (model, scaler, station map, metadata).
"""

import os
import warnings
import duckdb
import pandas as pd
import numpy as np
import pickle
import tensorflow as tf
import gc # Import garbage collector for explicit memory management
import joblib  # For saving training metrics
from datetime import datetime  # For timestamping
from sklearn.preprocessing import MinMaxScaler

# Suppress sklearn feature names warning
warnings.filterwarnings('ignore', message='X does not have valid feature names')

from tensorflow.keras.models import Model
from tensorflow.keras.layers import Input, LSTM, Dense, Dropout, Embedding, Flatten, Concatenate, BatchNormalization
from tensorflow.keras.callbacks import EarlyStopping, ReduceLROnPlateau, ModelCheckpoint, TensorBoard  # Added TensorBoard
from tensorflow.keras.regularizers import l2
from tensorflow.keras.optimizers import Adam

# Configure GPU memory growth to avoid pre-allocating all VRAM
gpus = tf.config.list_physical_devices('GPU')
if gpus:
    try:
        for gpu in gpus:
            tf.config.experimental.set_memory_growth(gpu, True)
        print(f"Enabled memory growth for {len(gpus)} GPUs")
    except RuntimeError as e:
        print(f"Memory growth error: {e}")

# Import configuration and utilities
from config.model_config import (
    DB_PATH, SEQ_LEN, PRED_STEPS, TRAIN_RATIO,
    EPOCHS, BATCH_SIZE, VALIDATION_SPLIT,
    LSTM_UNITS_LAYER1, LSTM_UNITS_LAYER2, DENSE_UNITS, EMBEDDING_DIM,
    DROPOUT_RATE, RECURRENT_DROPOUT, L2_REG,
    LEARNING_RATE, GRADIENT_CLIP_NORM,
    EARLY_STOP_PATIENCE, EARLY_STOP_MIN_DELTA,
    REDUCE_LR_PATIENCE, REDUCE_LR_FACTOR, REDUCE_LR_MIN
)
from src.model_utils import get_next_model_version, get_model_filename, save_model_metadata
from src.train_visualizer import plot_training_history, create_training_summary

# Constants for this specific model type
MODEL_PREFIX = "lstm_speed_model"
SCALER_PREFIX = "lstm_speed_scaler"
MAP_PREFIX = "lstm_speed_map"

# Directories for TensorBoard and metrics
LOGS_DIR = "logs"
METRICS_DIR = "metrics"
os.makedirs(LOGS_DIR, exist_ok=True)
os.makedirs(METRICS_DIR, exist_ok=True)


def load_data_all_stations(lane_num):
    """
    Load traffic and weather data for all Highway 4 stations.
    
    Args:
        lane_num (int): 1 or 2, indicating the direction/lane.
        
    Returns:
        pd.DataFrame: DataFrame containing sorted traffic and weather data.
    """
    print(f"Loading data for Lane {lane_num} (Highway 4 stations only)...")
    
    # Ensure the database path is correct relative to where the script is run
    if not os.path.exists(DB_PATH) and not DB_PATH.startswith(".."): 
         print(f"WARNING: Database not found at {DB_PATH}")

    con = duckdb.connect(DB_PATH)

    # Get Highway 4 stations
    # We filter for 'vt4_%' to ensure we only train on relevant highway data
    stations_query = "SELECT tms_number FROM silver.dim_station WHERE station_name LIKE 'vt4_%'"
    stations_df = con.execute(stations_query).fetchdf()
    target_stations = tuple(stations_df['tms_number'].tolist())

    if not target_stations:
        print("No Highway 4 stations found.")
        con.close()
        return pd.DataFrame()

    # Load Traffic Data
    # We select specific features including time-cyclic encodings (sin/cos)
    # and weather data which are crucial for accurate traffic prediction.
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
    print(f"Loaded {len(df)} rows from {len(target_stations)} stations.")
    return df


def create_sequences(df, seq_len, pred_steps, feature_cols, target_col, station_to_idx):
    """
    Create sequences for LSTM training using a sliding window approach.
    
    Args:
        df (pd.DataFrame): Input data containing all stations.
        seq_len (int): Lookback period (number of past time steps).
        pred_steps (int): Forecast horizon (number of future time steps).
        feature_cols (list): List of feature column names to use as input.
        target_col (str): Name of the target column (e.g., 'target_speed').
        station_to_idx (dict): Mapping from station ID to integer index for embedding.
        
    Returns:
        tuple: (X_seq, X_stat, y)
            X_seq: 3D array of time series data [samples, seq_len, features]
            X_stat: 1D array of station indices [samples]
            y: 2D array of targets [samples, pred_steps]
    """
    all_X_seq = []
    all_X_stat = []
    all_y = []

    # Process each station separately to avoid mixing data across stations
    for tms, group in df.groupby('tms_number'):
        group = group.sort_values('ts_hour')
        
        # NOTE: This assumes data is continuous (no missing hours). 
        # If there are gaps, the model might learn incorrect temporal transitions.
        # Ideally, we should reindex to a complete time range or check for gaps.
        
        data = group[feature_cols].values
        targets = group[target_col].values
        stat_idx = station_to_idx[tms]

        # Ensure we have enough data points to form at least one sequence
        if len(data) < seq_len + pred_steps:
            continue

        # Calculate number of valid sequences we can generate
        num_seq = len(data) - seq_len - pred_steps + 1

        for i in range(num_seq):
            # Input sequence: from index i to i + seq_len
            all_X_seq.append(data[i : i + seq_len])
            
            # Target sequence: from end of input sequence to 'pred_steps' into the future
            all_y.append(targets[i + seq_len : i + seq_len + pred_steps])
            
            # Station index (static for this sequence)
            all_X_stat.append(stat_idx)

    return np.array(all_X_seq), np.array(all_X_stat), np.array(all_y)


def create_tensorboard_callback(model_prefix, lane_num, version):
    """
    Create TensorBoard callback for training visualization.
    This works ALONGSIDE existing metadata saving.
    """
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    log_dir = os.path.join(LOGS_DIR, f"{model_prefix}", f"lane{lane_num}", f"v{version:03d}_{timestamp}")

    tensorboard_callback = TensorBoard(
        log_dir=log_dir,
        histogram_freq=1,
        write_graph=True,
        write_images=False,
        update_freq='epoch',
        profile_batch='10,20',
        embeddings_freq=1
    )

    print(f"\n{'='*60}")
    print(f"TensorBoard enabled:")
    print(f"  Logs: {log_dir}")
    print(f"  View: tensorboard --logdir={LOGS_DIR}/{model_prefix}/lane{lane_num}")
    print(f"  URL: http://localhost:6006")
    print(f"{'='*60}\n")

    return tensorboard_callback


def save_training_metrics(history, test_metrics, model_prefix, lane_num, version):
    """
    Save training metrics using joblib.
    This is IN ADDITION to existing metadata saving.
    """
    metrics_data = {
        'history': {
            'loss': history.history.get('loss', []),
            'val_loss': history.history.get('val_loss', []),
            'mae': history.history.get('mae', []),
            'val_mae': history.history.get('val_mae', []),
            'epochs': len(history.history.get('loss', []))
        },
        'test_metrics': test_metrics,
        'metadata': {
            'model_prefix': model_prefix,
            'lane': lane_num,
            'version': version,
            'timestamp': datetime.now().isoformat(),
            'config': {
                'epochs': EPOCHS,
                'batch_size': BATCH_SIZE,
                'seq_len': SEQ_LEN,
                'pred_steps': PRED_STEPS,
                'learning_rate': LEARNING_RATE,
                'lstm_units_layer1': LSTM_UNITS_LAYER1,
                'lstm_units_layer2': LSTM_UNITS_LAYER2,
                'dropout_rate': DROPOUT_RATE
            }
        }
    }

    metrics_filename = f"{model_prefix}_lane{lane_num}_v{version:03d}_metrics.joblib"
    metrics_path = os.path.join(METRICS_DIR, metrics_filename)
    joblib.dump(metrics_data, metrics_path, compress=3)

    print(f"\n{'='*60}")
    print(f"Metrics saved: {metrics_path}")
    print(f"  Test MAE: {test_metrics.get('mae', 'N/A'):.2f}")
    print(f"  Test RMSE: {test_metrics.get('rmse', 'N/A'):.2f}")
    print(f"{'='*60}\n")

    return metrics_path


def build_multi_station_model(seq_input_shape, num_stations, output_steps):
    """
    Builds a hybrid LSTM + Embedding model.
    
    Architecture:
    - Branch A (Time Series): LSTM layers to process history.
    - Branch B (Station ID): Embedding layer to learn station-specific characteristics.
    - Combined: Concatenates outputs and passes through Dense layers.
    
    Args:
        seq_input_shape (tuple): Shape of one input sequence (seq_len, num_features).
        num_stations (int): Total number of unique stations (vocabulary size).
        output_steps (int): Number of time steps to predict.
        
    Returns:
        keras.Model: Compiled Keras model.
    """
    # --- Input 1: Time Series Data ---
    ts_input = Input(shape=seq_input_shape, name='ts_input')

    # LSTM Layer 1: Returns sequences to stack another LSTM layer
    x1 = LSTM(
        LSTM_UNITS_LAYER1,
        return_sequences=True,
        kernel_regularizer=l2(L2_REG),      # Regularization to prevent overfitting
        recurrent_regularizer=l2(L2_REG),
        recurrent_dropout=RECURRENT_DROPOUT,
        unroll=True  # optimization for small sequences
    )(ts_input)
    x1 = BatchNormalization()(x1) # Normalize activations
    x1 = Dropout(DROPOUT_RATE)(x1) # Randomly drop connections

    # LSTM Layer 2: Returns only the last state
    x1 = LSTM(
        LSTM_UNITS_LAYER2,
        return_sequences=False,
        kernel_regularizer=l2(L2_REG),
        recurrent_regularizer=l2(L2_REG),
        recurrent_dropout=RECURRENT_DROPOUT,
        unroll=True
    )(x1)
    x1 = BatchNormalization()(x1)
    x1 = Dropout(DROPOUT_RATE)(x1)

    # --- Input 2: Station Identification ---
    # This allows the model to learn different "baselines" or behaviors for each station
    stat_input = Input(shape=(1,), name='stat_input')
    x2 = Embedding(
        input_dim=num_stations,
        output_dim=EMBEDDING_DIM,
        embeddings_regularizer=l2(L2_REG),
        name='station_embedding'
    )(stat_input)
    x2 = Flatten()(x2)

    # --- Merge Branches ---
    merged = Concatenate()([x1, x2])

    # Dense Layers for final prediction
    x = Dense(DENSE_UNITS, activation='relu', kernel_regularizer=l2(L2_REG))(merged)
    x = Dropout(DROPOUT_RATE)(x)
    
    # Output Layer: Predicts 'output_steps' values (e.g., next 5 hours)
    output = Dense(output_steps, name='output')(x)

    model = Model(inputs=[ts_input, stat_input], outputs=output)

    # Optimizer with gradient clipping to prevent exploding gradients
    optimizer = Adam(
        learning_rate=LEARNING_RATE,
        clipnorm=GRADIENT_CLIP_NORM
    )

    model.compile(optimizer=optimizer, loss='mse', metrics=['mae'])
    return model


def train_lane(lane_num):
    """
    Main training workflow for a specific lane.
    """
    print(f"\n{'='*80}")
    print(f"TRAINING LANE {lane_num}")
    print(f"{'='*80}\n")

    # Clear TF session and collect garbage to free up memory before starting new training
    tf.keras.backend.clear_session()
    gc.collect()

    # 1. Versioning
    version = get_next_model_version(lane_num, prefix=MODEL_PREFIX)
    print(f"Model version: v{version:03d}")

    # 2. Data Loading
    df = load_data_all_stations(lane_num)
    if df.empty:
        return

    # 3. Basic Preprocessing
    # Fill any small gaps with forward/backward fill
    df = df.ffill().bfill()

    # Create Station Mapping (ID -> Integer)
    unique_stations = sorted(df['tms_number'].unique())
    station_to_idx = {tms: i for i, tms in enumerate(unique_stations)}

    # Ensure model directory exists
    os.makedirs(f"models/lane{lane_num}", exist_ok=True)

    # Save station mapping (Critical for inference!)
    mapping_file = f"models/lane{lane_num}/{MAP_PREFIX}_v{version:03d}.pkl"
    with open(mapping_file, 'wb') as f:
        pickle.dump(station_to_idx, f)

    # Define Feature Columns
    # Exclude metadata columns
    feature_cols = [c for c in df.columns if c not in ['tms_number', 'ts_hour']]
    target_col = 'target_speed'

    # 4. Train/Test Split (Time-based)
    # We split by time to strictly evaluate on "future" data
    dates = df['ts_hour'].sort_values().unique()
    split_idx = int(len(dates) * TRAIN_RATIO)
    split_date = dates[split_idx]
    print(f"Splitting data at: {split_date}")

    train_df = df[df['ts_hour'] < split_date].copy()
    test_df = df[df['ts_hour'] >= split_date].copy()

    # Delete original df to free memory once train/test dfs are created
    del df
    gc.collect()

    # 5. Feature Scaling
    # IMPORTANT: We only scale continuous features. 
    # Cyclic features (sin/cos) are already normalized between -1 and 1.
    cyclic_features = ['hour_sin', 'hour_cos', 'weekday_sin', 'weekday_cos', 'month_sin', 'month_cos']
    non_cyclic_features = [c for c in feature_cols if c not in cyclic_features]

    scaler = MinMaxScaler()
    scaler.fit(train_df[non_cyclic_features])
    
    # Apply transform
    train_df[non_cyclic_features] = scaler.transform(train_df[non_cyclic_features])
    test_df[non_cyclic_features] = scaler.transform(test_df[non_cyclic_features])

    # Save scaler
    scaler_file = f"models/lane{lane_num}/{SCALER_PREFIX}_v{version:03d}.pkl"
    with open(scaler_file, 'wb') as f:
        pickle.dump(scaler, f)

    # 6. Sequence Creation
    print("Creating training sequences...")
    X_seq_train, X_stat_train, y_train = create_sequences(
        train_df, SEQ_LEN, PRED_STEPS, feature_cols, target_col, station_to_idx
    )

    print("Creating testing sequences...")
    X_seq_test, X_stat_test, y_test = create_sequences(
        test_df, SEQ_LEN, PRED_STEPS, feature_cols, target_col, station_to_idx
    )

    # Delete train_df and test_df to free memory once sequences are created
    del train_df, test_df
    gc.collect()

    print(f"Train samples: {len(X_seq_train)}")
    print(f"Test samples:  {len(X_seq_test)}")

    if len(X_seq_train) == 0:
        print("No training data generated. Check sequence length settings.")
        del X_seq_train, X_stat_train, y_train, X_seq_test, X_stat_test, y_test
        gc.collect()
        return

    # 7. Model Construction
    num_features = len(feature_cols)
    num_stations = len(unique_stations)

    model = build_multi_station_model(
        seq_input_shape=(SEQ_LEN, num_features),
        num_stations=num_stations,
        output_steps=PRED_STEPS
    )
    model.summary()

    # 8. Training
    # EarlyStopping: Stop if validation loss doesn't improve
    early_stop = EarlyStopping(
        monitor='val_loss',
        patience=EARLY_STOP_PATIENCE,
        restore_best_weights=True,
        verbose=1,
        min_delta=EARLY_STOP_MIN_DELTA
    )

    # ReduceLROnPlateau: Reduce learning rate when stuck
    reduce_lr = ReduceLROnPlateau(
        monitor='val_loss',
        factor=REDUCE_LR_FACTOR,
        patience=REDUCE_LR_PATIENCE,
        min_lr=REDUCE_LR_MIN,
        verbose=1
    )
    
    # Checkpoint
    checkpoint_path = f"models/lane{lane_num}/temp_best_lstm_speed.keras"
    checkpoint = ModelCheckpoint(checkpoint_path, monitor='val_loss', save_best_only=True, verbose=1)

    # TensorBoard callback
    tensorboard_cb = create_tensorboard_callback(MODEL_PREFIX, lane_num, version)

    print(f"\n{'='*80}")
    print("STARTING TRAINING")
    print(f"{'='*80}\n")

    history = model.fit(
        [X_seq_train, X_stat_train], y_train,
        validation_split=VALIDATION_SPLIT,
        epochs=EPOCHS,
        batch_size=BATCH_SIZE,
        callbacks=[early_stop, reduce_lr, checkpoint, tensorboard_cb],  # Added tensorboard_cb
        verbose=1
    )
    
    # SAFETY SAVE
    safe_save_path = get_model_filename(lane_num, version, 999.99, prefix=MODEL_PREFIX)
    model.save(safe_save_path)
    print(f"Safety backup saved to: {safe_save_path}")

    # 9. Evaluation (Unscaled)
    print("\n{'='*80}")
    print("EVALUATION ON TEST SET")
    print(f"{'='*80}\n")

    # Get model predictions (scaled 0-1)
    y_pred_scaled = model.predict([X_seq_test, X_stat_test], verbose=0)

    # To calculate real MAE/MSE, we need to inverse transform the predictions.
    # Since the scaler was trained on 'non_cyclic_features', we need to construct 
    # a dummy array that matches the scaler's expected input shape.
    
    target_col_idx_in_non_cyclic = non_cyclic_features.index('target_speed')
    num_non_cyclic_features = len(non_cyclic_features)

    # Inverse transform predictions
    y_pred_real = np.zeros_like(y_pred_scaled)
    for i in range(PRED_STEPS):
        # Create dummy row [samples, n_features]
        dummy_pred = np.zeros((len(y_pred_scaled), num_non_cyclic_features))
        # Fill the target column with our predictions for step i
        dummy_pred[:, target_col_idx_in_non_cyclic] = y_pred_scaled[:, i]
        # Inverse transform
        dummy_pred_inv = scaler.inverse_transform(dummy_pred)
        # Extract back the target column
        y_pred_real[:, i] = dummy_pred_inv[:, target_col_idx_in_non_cyclic]

    # Inverse transform ground truth (test set)
    y_test_real = np.zeros_like(y_test)
    for i in range(PRED_STEPS):
        dummy_true = np.zeros((len(y_test), num_non_cyclic_features))
        dummy_true[:, target_col_idx_in_non_cyclic] = y_test[:, i]
        dummy_true_inv = scaler.inverse_transform(dummy_true)
        y_test_real[:, i] = dummy_true_inv[:, target_col_idx_in_non_cyclic]

    # Calculate final metrics
    test_mse = np.mean((y_test_real - y_pred_real) ** 2)
    test_mae = np.mean(np.abs(y_test_real - y_pred_real))
    test_rmse = np.sqrt(test_mse)  # Calculate RMSE

    print(f"Test MSE: {test_mse:.4f} (km/h)²")
    print(f"Test MAE: {test_mae:.2f} km/h")
    print(f"Test RMSE: {test_rmse:.2f} km/h")  # Print RMSE

    # Save training metrics with joblib (IN ADDITION to existing metadata)
    test_metrics = {
        'mae': float(test_mae),
        'rmse': float(test_rmse),
        'mse': float(test_mse)
    }
    save_training_metrics(history, test_metrics, MODEL_PREFIX, lane_num, version)

    # 10. Save Artifacts (Rename)
    final_model_path = get_model_filename(lane_num, version, test_mae, prefix=MODEL_PREFIX)
    
    if os.path.exists(safe_save_path):
        os.rename(safe_save_path, final_model_path)
        print(f"Renamed backup to: {final_model_path}")
    else:
        model.save(final_model_path)
        print(f"\nModel saved: {final_model_path}")

    # 11. Visualization & Metadata
    print(f"\n{'='*80}")
    print("CREATING VISUALIZATIONS & METADATA")
    print(f"{'='*80}\n")

    plot_training_history(history, lane_num, version, test_mae, test_mse, model_type="lstm")

    metadata = {
        'model_type': 'speed',           # What the model predicts
        'architecture': 'LSTM',          # Model architecture
        'version': version,
        'lane': lane_num,
        'test_mse': float(test_mse),
        'test_mae': float(test_mae),
        'num_epochs': len(history.history['loss']),
        'num_stations': num_stations,
        'num_train_samples': len(X_seq_train),
        'num_test_samples': len(X_seq_test),
        'config': {
            'seq_len': SEQ_LEN,
            'pred_steps': PRED_STEPS,
            'batch_size': BATCH_SIZE,
            'learning_rate': LEARNING_RATE,
            'dropout_rate': DROPOUT_RATE,
            'l2_reg': L2_REG
        },
        'architecture_params': {
            'lstm_units_layer1': LSTM_UNITS_LAYER1,
            'lstm_units_layer2': LSTM_UNITS_LAYER2,
            'dense_units': DENSE_UNITS,
            'embedding_dim': EMBEDDING_DIM,
            'recurrent_dropout': RECURRENT_DROPOUT,
            'gradient_clip_norm': GRADIENT_CLIP_NORM
        }
    }
    save_model_metadata(lane_num, version, metadata, prefix=MODEL_PREFIX)

    test_results = {'mse': test_mse, 'mae': test_mae}
    create_training_summary(lane_num, version, history, test_results)

    print(f"\n{'='*80}")
    print(f"TRAINING COMPLETE - Lane {lane_num} v{version:03d}")
    print(f"Test MAE: {test_mae:.2f} km/h")
    print(f"{'='*80}\n")

    # Explicitly delete large objects after use and clear session
    del model, X_seq_train, X_stat_train, y_train, X_seq_test, X_stat_test, y_test
    gc.collect()
    tf.keras.backend.clear_session() # Clear TF session again

    return history # Only history needed for summary


def main():
    """
    Main entry point for the training script.
    """
    # Check for GPU availability
    gpus = tf.config.list_physical_devices('GPU')
    if gpus:
        print(f"\nGPU available: {gpus}\n")
    else:
        print("\nRunning on CPU\n")

    # Train models for both lanes
    for lane_num in [1, 2]:
        try:
            train_lane(lane_num)
            # Clear session and collect garbage between lane trainings
            tf.keras.backend.clear_session()
            gc.collect()
        except Exception as e:
            print(f"\nError training Lane {lane_num}: {e}")
            import traceback
            traceback.print_exc()

    print("\n" + "="*80)
    print("ALL TRAINING COMPLETE!")
    print("="*80)


if __name__ == "__main__":
    main()
