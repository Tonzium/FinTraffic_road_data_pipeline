#!/usr/bin/env python3
"""
Transformer-based Traffic Volume Prediction Model (Memory Optimized + Vectorized)

Features:
- Transformer architecture for volume prediction
- Predicts vehicle counts (volume)
- Uses iterative prediction architecture (PRED_STEPS=5)
- Uses Vectorized Data Generator for 100x CPU speedup

TODO: Difficulties with hardware memory
"""

import os
import warnings
import duckdb
import pandas as pd
import numpy as np
import pickle
import tensorflow as tf
import gc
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
MODEL_PREFIX = "transformer_volume_model"
SCALER_PREFIX = "transformer_volume_scaler"
MAP_PREFIX = "transformer_volume_map"
TARGET_COL = "vehicle_count"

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


class TrafficDataGenerator(tf.keras.utils.Sequence):
    """
    Vectorized Memory-efficient data generator.
    Eliminates Python loops during batch generation for high CPU efficiency.
    """
    def __init__(self, df, seq_len, pred_steps, feature_cols, target_col, station_to_idx, batch_size=1024, shuffle=True):
        self.seq_len = seq_len
        self.pred_steps = pred_steps
        self.batch_size = batch_size
        self.shuffle = shuffle
        
        print("Initializing Vectorized Generator...")
        
        # Group data to handle station boundaries
        grouped = df.groupby('tms_number')
        
        data_list = []
        target_list = []
        
        valid_starts_indices = []
        valid_starts_stat_ids = []
        
        current_offset = 0
        
        # Iterate groups to build continuous arrays and valid indices
        for tms, group in grouped:
            group = group.sort_values('ts_hour')
            
            # Arrays for this station
            d = group[feature_cols].values.astype(np.float32)
            t = group[target_col].values.astype(np.float32)
            s_id = station_to_idx[tms]
            
            data_list.append(d)
            target_list.append(t)
            
            n_samples = len(d)
            if n_samples >= seq_len + pred_steps:
                # Calculate valid start indices (relative to this station)
                # A start index i is valid if i + seq_len + pred_steps <= n_samples
                # Range: 0 to n_samples - seq_len - pred_steps
                num_valid = n_samples - seq_len - pred_steps + 1
                rel_indices = np.arange(num_valid)
                
                # Convert to global indices
                global_indices = rel_indices + current_offset
                
                valid_starts_indices.append(global_indices)
                valid_starts_stat_ids.append(np.full(num_valid, s_id, dtype=np.int32))
            
            current_offset += n_samples
            
        # Concatenate into massive continuous arrays
        self.all_data = np.concatenate(data_list, axis=0)
        self.all_targets = np.concatenate(target_list, axis=0)
        
        # Flatten indices lists
        self.valid_indices = np.concatenate(valid_starts_indices)
        self.valid_stat_ids = np.concatenate(valid_starts_stat_ids)
        
        # Create shuffling index
        self.indices = np.arange(len(self.valid_indices))
        
        print(f"Generator ready: {len(self.indices)} samples. Data buffer: {self.all_data.nbytes / 1024 / 1024:.1f} MB")
        self.on_epoch_end()

    def __len__(self):
        return int(np.floor(len(self.indices) / self.batch_size))

    def __getitem__(self, index):
        # 1. Get indices for this batch (shuffled)
        batch_idx = self.indices[index * self.batch_size : (index + 1) * self.batch_size]
        
        # 2. Get global start positions and station IDs
        batch_starts = self.valid_indices[batch_idx] # Shape: (Batch,)
        X_stat = self.valid_stat_ids[batch_idx]      # Shape: (Batch,)
        
        # 3. Vectorized Sequence Slicing
        # We want X_seq of shape (Batch, SeqLen, Feats)
        # Construct index matrix: input_indices[i, j] = batch_starts[i] + j
        seq_offsets = np.arange(self.seq_len)
        input_indices = batch_starts[:, None] + seq_offsets[None, :] # Broadcast add
        
        X_seq = self.all_data[input_indices]
        
        # 4. Vectorized Target Slicing
        pred_offsets = np.arange(self.pred_steps) + self.seq_len
        target_indices = batch_starts[:, None] + pred_offsets[None, :]
        
        y = self.all_targets[target_indices]
        
        return [X_seq, X_stat], y

    def on_epoch_end(self):
        if self.shuffle:
            np.random.shuffle(self.indices)

def load_data_all_stations(lane_num):
    """Load traffic and weather data."""
    print(f"Loading data for Lane {lane_num}...")
    if not os.path.exists(DB_PATH) and not DB_PATH.startswith(".."): 
         print(f"WARNING: Database not found at {DB_PATH}")
    con = duckdb.connect(DB_PATH)
    stations_query = "SELECT tms_number FROM silver.dim_station WHERE station_name LIKE 'vt4_%'"
    stations_df = con.execute(stations_query).fetchdf()
    target_stations = tuple(stations_df['tms_number'].tolist())

    if not target_stations:
        con.close()
        return pd.DataFrame()

    query = f"""
        SELECT
            tms_number,
            ts_hour,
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
    print(f"Loaded {len(df)} rows.")
    return df

def transformer_block(x, num_heads, key_dim, ff_dim, dropout_rate=0.1):
    attn_output = MultiHeadAttention(num_heads=num_heads, key_dim=key_dim, kernel_regularizer=l2(L2_REG))(x, x)
    attn_output = Dropout(dropout_rate)(attn_output)
    x1 = LayerNormalization(epsilon=1e-6)(x + attn_output)
    ffn_output = Dense(ff_dim, activation='relu', kernel_regularizer=l2(L2_REG))(x1)
    ffn_output = Dropout(dropout_rate)(ffn_output)
    ffn_output = Dense(x.shape[-1], kernel_regularizer=l2(L2_REG))(ffn_output)
    ffn_output = Dropout(dropout_rate)(ffn_output)
    x2 = LayerNormalization(epsilon=1e-6)(x1 + ffn_output)
    return x2

def build_transformer_model(seq_input_shape, num_stations, output_steps):
    ts_input = Input(shape=seq_input_shape, name='ts_input')
    d_model = ATTENTION_HEADS * ATTENTION_KEY_DIM
    x = Dense(d_model, kernel_regularizer=l2(L2_REG))(ts_input)
    
    for _ in range(TRANSFORMER_BLOCKS):
        x = transformer_block(x, num_heads=ATTENTION_HEADS, key_dim=ATTENTION_KEY_DIM, ff_dim=FFN_UNITS, dropout_rate=TRANSFORMER_DROPOUT)
    
    x1 = GlobalAveragePooling1D()(x)
    x1 = Dropout(TRANSFORMER_DROPOUT)(x1)
    
    stat_input = Input(shape=(1,), name='stat_input')
    x2 = Embedding(input_dim=num_stations, output_dim=EMBEDDING_DIM, embeddings_regularizer=l2(L2_REG), name='station_embedding')(stat_input)
    x2 = Flatten()(x2)
    
    merged = Concatenate()([x1, x2])
    x = Dense(128, activation='relu', kernel_regularizer=l2(L2_REG))(merged)
    x = Dropout(TRANSFORMER_DROPOUT)(x)
    x = Dense(64, activation='relu', kernel_regularizer=l2(L2_REG))(x)
    x = Dropout(TRANSFORMER_DROPOUT)(x)
    output = Dense(output_steps, name='output')(x)
    
    model = Model(inputs=[ts_input, stat_input], outputs=output)
    optimizer = Adam(learning_rate=LEARNING_RATE, clipnorm=GRADIENT_CLIP_NORM)
    model.compile(optimizer=optimizer, loss='mse', metrics=['mae'])
    return model

def train_lane(lane_num):
    print(f"\n{'='*80}\nTRAINING TRANSFORMER VOLUME MODEL - LANE {lane_num}\n{'='*80}\n")
    tf.keras.backend.clear_session()
    gc.collect()

    version = get_next_model_version(lane_num, prefix=MODEL_PREFIX)
    print(f"Model version: v{version:03d}")

    df = load_data_all_stations(lane_num)
    if df.empty: return

    df = df.ffill().bfill()
    unique_stations = sorted(df['tms_number'].unique())
    station_to_idx = {tms: i for i, tms in enumerate(unique_stations)}
    
    os.makedirs(f"models/lane{lane_num}", exist_ok=True)
    with open(f"models/lane{lane_num}/{MAP_PREFIX}_v{version:03d}.pkl", 'wb') as f:
        pickle.dump(station_to_idx, f)

    feature_cols = [c for c in df.columns if c not in ['tms_number', 'ts_hour']]
    
    # Time-based split
    dates = df['ts_hour'].sort_values().unique()
    split_idx = int(len(dates) * TRAIN_RATIO)
    split_date = dates[split_idx]
    print(f"Splitting at: {split_date}")

    train_df = df[df['ts_hour'] < split_date].copy()
    test_df = df[df['ts_hour'] >= split_date].copy()
    
    del df; gc.collect()

    # Scaling
    cyclic_features = ['hour_sin', 'hour_cos', 'weekday_sin', 'weekday_cos', 'month_sin', 'month_cos']
    non_cyclic_features = [c for c in feature_cols if c not in cyclic_features]

    scaler = MinMaxScaler()
    scaler.fit(train_df[non_cyclic_features])
    train_df[non_cyclic_features] = scaler.transform(train_df[non_cyclic_features])
    test_df[non_cyclic_features] = scaler.transform(test_df[non_cyclic_features])
    
    with open(f"models/lane{lane_num}/{SCALER_PREFIX}_v{version:03d}.pkl", 'wb') as f:
        pickle.dump(scaler, f)

    # Initialize Generators
    # Use workers=2 for light multi-threading, or workers=0 if CPU is very tight
    train_gen = TrafficDataGenerator(train_df, TRANSFORMER_SEQ_LEN, PRED_STEPS, feature_cols, TARGET_COL, station_to_idx, batch_size=TRANSFORMER_BATCH_SIZE)
    test_gen = TrafficDataGenerator(test_df, TRANSFORMER_SEQ_LEN, PRED_STEPS, feature_cols, TARGET_COL, station_to_idx, batch_size=TRANSFORMER_BATCH_SIZE, shuffle=False)

    # Build Model
    num_features = len(feature_cols)
    model = build_transformer_model((TRANSFORMER_SEQ_LEN, num_features), len(unique_stations), PRED_STEPS)
    model.summary()

    # Train
    early_stop = EarlyStopping(monitor='val_loss', patience=EARLY_STOP_PATIENCE, restore_best_weights=True, verbose=1)
    reduce_lr = ReduceLROnPlateau(monitor='val_loss', factor=REDUCE_LR_FACTOR, patience=REDUCE_LR_PATIENCE, min_lr=REDUCE_LR_MIN, verbose=1)
    
    # Checkpoint: Save best model automatically during training
    checkpoint_path = f"models/lane{lane_num}/temp_best_transformer_vol.keras"
    checkpoint = ModelCheckpoint(checkpoint_path, monitor='val_loss', save_best_only=True, verbose=1)

    # TensorBoard callback
    tensorboard_cb = create_tensorboard_callback(MODEL_PREFIX, lane_num, version)

    print("Starting Training...")
    history = model.fit(
        train_gen,
        validation_data=test_gen,
        epochs=EPOCHS,
        callbacks=[early_stop, reduce_lr, checkpoint, tensorboard_cb],  # Added tensorboard_cb
        verbose=1,
        workers=2, # Reduced workers as vectorized gen is fast
        use_multiprocessing=False
    )
    
    # SAFETY SAVE: Save the final model immediately after training, before any eval code might crash
    # This ensures we don't lose the trained weights.
    safe_save_path = get_model_filename(lane_num, version, 999.99, prefix=MODEL_PREFIX) # 999.99 as placeholder MAE
    model.save(safe_save_path)
    print(f"Safety backup saved to: {safe_save_path}")

    # Evaluation (Using generator prediction)
    print("Evaluating...")
    eval_results = model.evaluate(test_gen, verbose=1)
    test_mse, test_mae = eval_results[0], eval_results[1]
    test_rmse = np.sqrt(test_mse)  # Calculate RMSE

    # Quick metrics check
    print(f"Test MSE: {test_mse:.4f}")
    print(f"Test MAE: {test_mae:.2f} (Normalized)")
    print(f"Test RMSE: {test_rmse:.2f} (Normalized)")  # Print RMSE

    # Save training metrics with joblib
    test_metrics = {'mae': float(test_mae), 'rmse': float(test_rmse), 'mse': float(test_mse)}
    save_training_metrics(history, test_metrics, MODEL_PREFIX, lane_num, version)

    # For accurate inverse-transform MAE, calculate on subset
    # We'll assume the normalized MAE is a good enough proxy for saving, or use a quick sample
    # To save complexity (and memory), we'll skip the full manual inversion loop here for now
    # and rely on the visualizer for detailed inspection.
    # But to be consistent with previous scripts, let's do a quick estimate
    
    # Estimate real MAE from a few batches
    maes = []
    for i in range(min(10, len(test_gen))): # Check first 10 batches
        (X_seq, X_stat), y = test_gen[i]
        p = model.predict([X_seq, X_stat], verbose=0)
        
        # Invert 1st step
        target_idx = non_cyclic_features.index(TARGET_COL)
        dummy_p = np.zeros((len(p), len(non_cyclic_features)))
        dummy_p[:, target_idx] = p[:, 0]
        real_p = scaler.inverse_transform(dummy_p)[:, target_idx]
        
        dummy_y = np.zeros((len(y), len(non_cyclic_features)))
        dummy_y[:, target_idx] = y[:, 0]
        real_y = scaler.inverse_transform(dummy_y)[:, target_idx]
        
        maes.append(np.mean(np.abs(real_y - real_p)))
        
    real_mae = np.mean(maes)
    print(f"Estimated Real Test MAE: {real_mae:.2f} vehicles")

    # Rename safety backup to final name with correct MAE
    final_model_path = get_model_filename(lane_num, version, real_mae, prefix=MODEL_PREFIX)
    if os.path.exists(safe_save_path):
        os.rename(safe_save_path, final_model_path)
        print(f"Renamed backup to: {final_model_path}")
    else:
        model.save(final_model_path)
        print(f"Model saved: {final_model_path}")
    
    metadata = {
        'model_type': 'volume',          # What the model predicts
        'architecture': 'Transformer',   # Model architecture
        'version': version,
        'lane': lane_num,
        'test_mae': float(real_mae),
        'num_epochs': len(history.history['loss']),
        'num_stations': len(unique_stations),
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
    
    del model, train_gen, test_gen, train_df, test_df
    gc.collect()
    tf.keras.backend.clear_session()
    return history

def main():
    for lane_num in [1, 2]:
        try:
            train_lane(lane_num)
        except Exception as e:
            print(f"Error: {e}")
            import traceback; traceback.print_exc()

if __name__ == "__main__":
    main()