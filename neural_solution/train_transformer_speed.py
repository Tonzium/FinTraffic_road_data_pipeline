#!/usr/bin/env python3
"""
Transformer-based Traffic Prediction Model

Features:
- Transformer architecture with multi-head attention for seasonal patterns
- Uses iterative prediction architecture (PRED_STEPS=5)
- Automatic model versioning
- Training history visualization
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
from tensorflow.keras.layers import (
    Input, Dense, Dropout, Embedding, Flatten, Concatenate,
    LayerNormalization, MultiHeadAttention, GlobalAveragePooling1D
)
from tensorflow.keras.callbacks import EarlyStopping, ReduceLROnPlateau, ModelCheckpoint, TensorBoard  # Added TensorBoard
from tensorflow.keras.regularizers import l2
from tensorflow.keras.optimizers import Adam

# Configure GPU memory growth and mixed precision
gpus = tf.config.list_physical_devices('GPU')
if gpus:
    try:
        for gpu in gpus:
            tf.config.experimental.set_memory_growth(gpu, True)
        print(f"Enabled memory growth for {len(gpus)} GPUs")

        # Enable mixed precision for better memory efficiency
        tf.keras.mixed_precision.set_global_policy('mixed_float16')
        print("Enabled mixed precision training (float16)")
    except RuntimeError as e:
        print(f"GPU configuration error: {e}")

# Import configuration and utilities
from config.model_config import (
    DB_PATH, TRANSFORMER_SEQ_LEN, PRED_STEPS, TRAIN_RATIO,
    EPOCHS, TRANSFORMER_BATCH_SIZE, VALIDATION_SPLIT,
    EMBEDDING_DIM, L2_REG, LEARNING_RATE, GRADIENT_CLIP_NORM,
    EARLY_STOP_PATIENCE, EARLY_STOP_MIN_DELTA,
    REDUCE_LR_PATIENCE, REDUCE_LR_FACTOR, REDUCE_LR_MIN,
    TRANSFORMER_BLOCKS, ATTENTION_HEADS, ATTENTION_KEY_DIM, FFN_UNITS, TRANSFORMER_DROPOUT
)
from src.model_utils import get_next_model_version, get_model_filename, save_model_metadata
from src.train_visualizer import plot_training_history, create_training_summary

# Constants for this specific model type
MODEL_PREFIX = "transformer_speed_model"
SCALER_PREFIX = "transformer_speed_scaler"
MAP_PREFIX = "transformer_speed_map"

# Directories for TensorBoard and metrics
LOGS_DIR = "logs"
METRICS_DIR = "metrics"
os.makedirs(LOGS_DIR, exist_ok=True)
os.makedirs(METRICS_DIR, exist_ok=True)


def create_tensorboard_callback(model_prefix, lane_num, version):
    """Create TensorBoard callback for training visualization."""
    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    log_dir = os.path.join(LOGS_DIR, f"{model_prefix}", f"lane{lane_num}", f"v{version:03d}_{timestamp}")
    tensorboard_callback = TensorBoard(
        log_dir=log_dir, histogram_freq=1, write_graph=True,
        write_images=False, update_freq='epoch', profile_batch='10,20'
    )
    print(f"\n{'='*60}")
    print(f"TensorBoard enabled: {log_dir}")
    print(f"View: tensorboard --logdir={LOGS_DIR}/{model_prefix}/lane{lane_num}")
    print(f"{'='*60}\n")
    return tensorboard_callback


def save_training_metrics(history, test_metrics, model_prefix, lane_num, version):
    """Save training metrics using joblib."""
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
            'model_prefix': model_prefix, 'lane': lane_num, 'version': version,
            'timestamp': datetime.now().isoformat(),
            'config': {
                'epochs': EPOCHS, 'batch_size': TRANSFORMER_BATCH_SIZE,
                'seq_len': TRANSFORMER_SEQ_LEN, 'pred_steps': PRED_STEPS,
                'learning_rate': LEARNING_RATE, 'transformer_blocks': TRANSFORMER_BLOCKS,
                'attention_heads': ATTENTION_HEADS, 'dropout_rate': TRANSFORMER_DROPOUT
            }
        }
    }
    metrics_path = os.path.join(METRICS_DIR, f"{model_prefix}_lane{lane_num}_v{version:03d}_metrics.joblib")
    joblib.dump(metrics_data, metrics_path, compress=3)
    print(f"\n{'='*60}")
    print(f"Metrics saved: {metrics_path}")
    print(f"  Test MAE: {test_metrics.get('mae', 'N/A'):.2f}")
    print(f"  Test RMSE: {test_metrics.get('rmse', 'N/A'):.2f}")
    print(f"{'='*60}\n")
    return metrics_path


def load_data_all_stations(lane_num):
    """
    Load traffic and weather data for all Highway 4 stations.
    """
    print(f"Loading data for Lane {lane_num} (Highway 4 stations only)...")
    
    if not os.path.exists(DB_PATH) and not DB_PATH.startswith(".."): 
         print(f"WARNING: Database not found at {DB_PATH}")

    con = duckdb.connect(DB_PATH)

    # Get Highway 4 stations
    stations_query = "SELECT tms_number FROM silver.dim_station WHERE station_name LIKE 'vt4_%'"
    stations_df = con.execute(stations_query).fetchdf()
    target_stations = tuple(stations_df['tms_number'].tolist())

    if not target_stations:
        print("No Highway 4 stations found.")
        con.close()
        return pd.DataFrame()

    # Load Traffic Data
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
    Create sequences for Transformer training.
    """
    all_X_seq = []
    all_X_stat = []
    all_y = []

    for tms, group in df.groupby('tms_number'):
        group = group.sort_values('ts_hour')
        data = group[feature_cols].values
        targets = group[target_col].values
        stat_idx = station_to_idx[tms]

        if len(data) < seq_len + pred_steps:
            continue

        num_seq = len(data) - seq_len - pred_steps + 1

        for i in range(num_seq):
            all_X_seq.append(data[i : i + seq_len])
            all_y.append(targets[i + seq_len : i + seq_len + pred_steps])
            all_X_stat.append(stat_idx)

    return np.array(all_X_seq), np.array(all_X_stat), np.array(all_y)


def transformer_block(x, num_heads, key_dim, ff_dim, dropout_rate=0.1):
    """
    Transformer encoder block with multi-head attention.
    """
    # Multi-Head Attention
    attn_output = MultiHeadAttention(
        num_heads=num_heads,
        key_dim=key_dim,
        kernel_regularizer=l2(L2_REG)
    )(x, x)
    attn_output = Dropout(dropout_rate)(attn_output)

    # Add & Norm
    x1 = LayerNormalization(epsilon=1e-6)(x + attn_output)

    # Feed Forward Network
    ffn_output = Dense(ff_dim, activation='relu', kernel_regularizer=l2(L2_REG))(x1)
    ffn_output = Dropout(dropout_rate)(ffn_output)
    ffn_output = Dense(x.shape[-1], kernel_regularizer=l2(L2_REG))(ffn_output)
    ffn_output = Dropout(dropout_rate)(ffn_output)

    # Add & Norm
    x2 = LayerNormalization(epsilon=1e-6)(x1 + ffn_output)

    return x2


def build_transformer_model(seq_input_shape, num_stations, output_steps):
    """
    Build Transformer model for traffic prediction.
    """
    # Input 1: Time Series
    ts_input = Input(shape=seq_input_shape, name='ts_input')

    # Project to embedding dimension for Transformer
    # (Usually transformers expect d_model dimension)
    d_model = ATTENTION_HEADS * ATTENTION_KEY_DIM
    x = Dense(d_model, kernel_regularizer=l2(L2_REG))(ts_input)

    # Stack Transformer blocks
    for _ in range(TRANSFORMER_BLOCKS):
        x = transformer_block(
            x,
            num_heads=ATTENTION_HEADS,
            key_dim=ATTENTION_KEY_DIM,
            ff_dim=FFN_UNITS,
            dropout_rate=TRANSFORMER_DROPOUT
        )

    # Global pooling to aggregate sequence
    # Alternatively, we could just take the last token: x = x[:, -1, :]
    x1 = GlobalAveragePooling1D()(x)
    x1 = Dropout(TRANSFORMER_DROPOUT)(x1)

    # Input 2: Station ID
    stat_input = Input(shape=(1,), name='stat_input')
    x2 = Embedding(
        input_dim=num_stations,
        output_dim=EMBEDDING_DIM,
        embeddings_regularizer=l2(L2_REG),
        name='station_embedding'
    )(stat_input)
    x2 = Flatten()(x2)

    # Concatenate Transformer output and Station Embedding
    merged = Concatenate()([x1, x2])

    # --- Add Residual Connection from Last Known Speed for Reactivity ---
    # In traffic forecasting, the most recent observation is often the strongest predictor.
    # By feeding the last known speed directly into the final prediction layers,
    # we force the model to be highly reactive to immediate changes.
    # Assuming 'target_speed' is the first feature in the input sequence (index 0).
    last_known_speed_input = tf.keras.layers.Lambda(
        lambda x: x[:, -1, 0], # Extract the last timestep, first feature (target_speed)
        name='last_speed_extractor'
    )(ts_input)
    
    # Reshape to (batch_size, 1) to concatenate with other features
    last_known_speed_input_reshaped = tf.keras.layers.Reshape((1,), name='last_speed_reshaper')(last_known_speed_input)

    # Concatenate with the merged features for direct influence on final prediction
    merged_reactive = Concatenate(name='merged_with_last_speed')([merged, last_known_speed_input_reshaped])

    # Dense layers for prediction
    x = Dense(128, activation='relu', kernel_regularizer=l2(L2_REG))(merged_reactive)
    x = Dropout(TRANSFORMER_DROPOUT)(x)
    x = Dense(64, activation='relu', kernel_regularizer=l2(L2_REG))(x)
    x = Dropout(TRANSFORMER_DROPOUT)(x)
    output = Dense(output_steps, name='output')(x)

    model = Model(inputs=[ts_input, stat_input], outputs=output)

    # Optimizer with gradient clipping
    optimizer = Adam(
        learning_rate=LEARNING_RATE,
        clipnorm=GRADIENT_CLIP_NORM
    )

    model.compile(optimizer=optimizer, loss='mse', metrics=['mae'])
    return model


def train_lane(lane_num):
    """Main training function for one lane."""
    print(f"\n{'='*80}")
    print(f"TRAINING TRANSFORMER MODEL - LANE {lane_num}")
    print(f"{'='*80}\n")

    # Clear TF session and collect garbage to free up memory before starting new training
    tf.keras.backend.clear_session()
    gc.collect()

    # 1. Versioning
    version = get_next_model_version(lane_num, prefix=MODEL_PREFIX)
    print(f"Model version: v{version:03d}")

    # 2. Load Data
    df = load_data_all_stations(lane_num)
    if df.empty:
        return

    # 3. Preprocessing
    df = df.ffill().bfill()

    unique_stations = sorted(df['tms_number'].unique())
    station_to_idx = {tms: i for i, tms in enumerate(unique_stations)}

    os.makedirs(f"models/lane{lane_num}", exist_ok=True)
    
    # Save station mapping with prefix
    mapping_file = f"models/lane{lane_num}/{MAP_PREFIX}_v{version:03d}.pkl"
    with open(mapping_file, 'wb') as f:
        pickle.dump(station_to_idx, f)

    feature_cols = [c for c in df.columns if c not in ['tms_number', 'ts_hour']]
    target_col = 'target_speed'

    # 4. Train/Test Split
    dates = df['ts_hour'].sort_values().unique()
    split_idx = int(len(dates) * TRAIN_RATIO)
    split_date = dates[split_idx]
    print(f"Splitting data at: {split_date}")

    train_df = df[df['ts_hour'] < split_date].copy()
    test_df = df[df['ts_hour'] >= split_date].copy()

    # Delete original df to free memory once train/test dfs are created
    del df
    gc.collect()

    # 5. Scaling
    cyclic_features = ['hour_sin', 'hour_cos', 'weekday_sin', 'weekday_cos', 'month_sin', 'month_cos']
    non_cyclic_features = [c for c in feature_cols if c not in cyclic_features]

    scaler = MinMaxScaler()
    scaler.fit(train_df[non_cyclic_features])
    train_df[non_cyclic_features] = scaler.transform(train_df[non_cyclic_features])
    test_df[non_cyclic_features] = scaler.transform(test_df[non_cyclic_features])

    # Save scaler with prefix
    scaler_file = f"models/lane{lane_num}/{SCALER_PREFIX}_v{version:03d}.pkl"
    with open(scaler_file, 'wb') as f:
        pickle.dump(scaler, f)

    # 6. Create Sequences
    print("Creating training sequences...")
    X_seq_train, X_stat_train, y_train = create_sequences(
        train_df, TRANSFORMER_SEQ_LEN, PRED_STEPS, feature_cols, target_col, station_to_idx
    )

    print("Creating testing sequences...")
    X_seq_test, X_stat_test, y_test = create_sequences(
        test_df, TRANSFORMER_SEQ_LEN, PRED_STEPS, feature_cols, target_col, station_to_idx
    )

    # Delete train_df and test_df to free memory once sequences are created
    del train_df, test_df
    gc.collect()

    print(f"Train: {len(X_seq_train)} samples")
    print(f"Test:  {len(X_seq_test)} samples")

    if len(X_seq_train) == 0:
        print("No training data generated.")
        # Ensure cleanup even if no data
        del X_seq_train, X_stat_train, y_train, X_seq_test, X_stat_test, y_test
        gc.collect()
        return

    # 7. Build Model
    num_features = len(feature_cols)
    num_stations = len(unique_stations)

    model = build_transformer_model(
        seq_input_shape=(TRANSFORMER_SEQ_LEN, num_features),
        num_stations=num_stations,
        output_steps=PRED_STEPS
    )

    print("\n" + "="*80)
    print("MODEL ARCHITECTURE")
    print("="*80)
    model.summary()

    # 8. Training
    early_stop = EarlyStopping(
        monitor='val_loss',
        patience=EARLY_STOP_PATIENCE,
        restore_best_weights=True,
        verbose=1,
        min_delta=EARLY_STOP_MIN_DELTA
    )

    reduce_lr = ReduceLROnPlateau(
        monitor='val_loss',
        factor=REDUCE_LR_FACTOR,
        patience=REDUCE_LR_PATIENCE,
        min_lr=REDUCE_LR_MIN,
        verbose=1
    )
    
    # Checkpoint
    checkpoint_path = f"models/lane{lane_num}/temp_best_transformer_speed.keras"
    checkpoint = ModelCheckpoint(checkpoint_path, monitor='val_loss', save_best_only=True, verbose=1)

    # TensorBoard callback
    tensorboard_cb = create_tensorboard_callback(MODEL_PREFIX, lane_num, version)

    print(f"\n{'='*80}")
    print("TRAINING")
    print(f"{'='*80}\n")

    history = model.fit(
        [X_seq_train, X_stat_train], y_train,
        validation_split=VALIDATION_SPLIT,
        epochs=EPOCHS,
        batch_size=TRANSFORMER_BATCH_SIZE,
        callbacks=[early_stop, reduce_lr, checkpoint, tensorboard_cb],  # Added tensorboard_cb
        verbose=1
    )
    
    # SAFETY SAVE
    safe_save_path = get_model_filename(lane_num, version, 999.99, prefix=MODEL_PREFIX)
    model.save(safe_save_path)
    print(f"Safety backup saved to: {safe_save_path}")

    # 9. Evaluation
    print(f"\n{'='*80}")
    print("EVALUATION")
    print(f"{'='*80}\n")

    y_pred_scaled = model.predict([X_seq_test, X_stat_test], verbose=0)

    # Inverse transform
    target_col_idx_in_non_cyclic = non_cyclic_features.index('target_speed')
    num_non_cyclic_features = len(non_cyclic_features)

    y_pred_real = np.zeros_like(y_pred_scaled)
    y_test_real = np.zeros_like(y_test)
    
    for i in range(PRED_STEPS):
        dummy_pred = np.zeros((len(y_pred_scaled), num_non_cyclic_features))
        dummy_pred[:, target_col_idx_in_non_cyclic] = y_pred_scaled[:, i]
        dummy_pred_inv = scaler.inverse_transform(dummy_pred)
        y_pred_real[:, i] = dummy_pred_inv[:, target_col_idx_in_non_cyclic]
        
        dummy_true = np.zeros((len(y_test), num_non_cyclic_features))
        dummy_true[:, target_col_idx_in_non_cyclic] = y_test[:, i]
        dummy_true_inv = scaler.inverse_transform(dummy_true)
        y_test_real[:, i] = dummy_true_inv[:, target_col_idx_in_non_cyclic]

    test_mse = np.mean((y_test_real - y_pred_real) ** 2)
    test_mae = np.mean(np.abs(y_test_real - y_pred_real))
    test_rmse = np.sqrt(test_mse)  # Calculate RMSE

    print(f"Test MSE: {test_mse:.4f} (km/h)²")
    print(f"Test MAE: {test_mae:.2f} km/h")
    print(f"Test RMSE: {test_rmse:.2f} km/h")  # Print RMSE

    # Save training metrics with joblib
    test_metrics = {'mae': float(test_mae), 'rmse': float(test_rmse), 'mse': float(test_mse)}
    save_training_metrics(history, test_metrics, MODEL_PREFIX, lane_num, version)

    # 10. Save Artifacts (Rename safety backup)
    final_model_path = get_model_filename(lane_num, version, test_mae, prefix=MODEL_PREFIX)
    
    if os.path.exists(safe_save_path):
        os.rename(safe_save_path, final_model_path)
        print(f"\nModel saved (renamed): {final_model_path}")
    else:
        model.save(final_model_path)
        print(f"\nModel saved: {final_model_path}")

    # Metadata
    metadata = {
        'model_type': 'speed',           # What the model predicts
        'architecture': 'Transformer',   # Model architecture
        'version': version,
        'lane': lane_num,
        'test_mse': float(test_mse),
        'test_mae': float(test_mae),
        'num_epochs': len(history.history['loss']),
        'num_stations': num_stations,
        'num_train_samples': len(X_seq_train),
        'num_test_samples': len(X_seq_test),
        'config': {
            'seq_len': TRANSFORMER_SEQ_LEN,
            'pred_steps': PRED_STEPS,
            'batch_size': TRANSFORMER_BATCH_SIZE,
            'learning_rate': LEARNING_RATE,
            'l2_reg': L2_REG
        },
        'architecture_params': {
            'transformer_blocks': TRANSFORMER_BLOCKS,
            'attention_heads': ATTENTION_HEADS,
            'attention_key_dim': ATTENTION_KEY_DIM,
            'ffn_units': FFN_UNITS,
            'transformer_dropout': TRANSFORMER_DROPOUT,
            'embedding_dim': EMBEDDING_DIM,
            'gradient_clip_norm': GRADIENT_CLIP_NORM
        }
    }
    save_model_metadata(lane_num, version, metadata, prefix=MODEL_PREFIX)

    # Explicitly delete large objects after use and clear session
    del model, X_seq_train, X_stat_train, y_train, X_seq_test, X_stat_test, y_test
    gc.collect()
    tf.keras.backend.clear_session() # Clear TF session again

    return history

def main():
    gpus = tf.config.list_physical_devices('GPU')
    if gpus:
        print(f"\nGPU available: {gpus}\n")
    else:
        print("\nRunning on CPU\n")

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
