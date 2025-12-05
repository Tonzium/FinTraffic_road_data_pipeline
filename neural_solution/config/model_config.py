"""
Model training configuration

LSTM & TRANSFORMER
"""

# Database
DB_PATH = '../data/warehouse/warehouse.duckdb'

# Data parameters
SEQ_LEN = 168       # Input: Past 168 hours (7 days)
PRED_STEPS = 5   # Output: Next 5 hours
TRAIN_RATIO = 0.8  # Train/test split ratio

# Training parameters (both LSTM / transformer)
EPOCHS = 20
VALIDATION_SPLIT = 0.2  # 20% of training data for validation

# LSTM Model architecture
BATCH_SIZE = 1024  # This is just for LSTM, check TRANSFORMER_BATCH_SIZE below.
LSTM_UNITS_LAYER1 = 64  #  From 32
LSTM_UNITS_LAYER2 = 32  #  From 16
DENSE_UNITS = 32        #  From 16
EMBEDDING_DIM = 12       # From 4 , station embedding dimensions

# Regularization
DROPOUT_RATE = 0.3          # 0.3 ok
RECURRENT_DROPOUT = 0.2     # For LSTM layers
L2_REG = 0.001             # L2 regularization strength

# Optimizer
LEARNING_RATE = 0.001
GRADIENT_CLIP_NORM = 1.0

# Callbacks
EARLY_STOP_PATIENCE = 3     # quick stop if bad
EARLY_STOP_MIN_DELTA = 0.0001
REDUCE_LR_PATIENCE = 2
REDUCE_LR_FACTOR = 0.5
REDUCE_LR_MIN = 0.00001     # if stuck

# Paths (relative to neural_solution/)
MODEL_DIR = "models"
RESULTS_DIR = "results"
LOGS_DIR = "logs"

# Transformer Model Configuration
TRANSFORMER_BATCH_SIZE = 512  # Reduced from 4096 for transformer models
TRANSFORMER_SEQ_LEN = 168       # Input: Past 168 hours (7 days) - if this is mixed with lstm need to have similar seq len
TRANSFORMER_BLOCKS = 3
ATTENTION_HEADS = 4      # (4 heads * 16 key_dim = 64 dim)
ATTENTION_KEY_DIM = 16   # Dimension per head
FFN_UNITS = 64           # Reduced from 128 - Feed-forward network inner dimension
TRANSFORMER_DROPOUT = 0.1

