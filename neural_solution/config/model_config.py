"""
Model training configuration
"""

# Database
DB_PATH = '../data/warehouse/warehouse.duckdb'

# Data parameters
SEQ_LEN = 1      # Input: Past 168 hours (7 days) - captures weekly patterns
PRED_STEPS = 5     # Output: Next 5 hours
TRAIN_RATIO = 0.8  # Train/test split ratio

# Training parameters
EPOCHS = 20
BATCH_SIZE = 4096
VALIDATION_SPLIT = 0.2  # 20% of training data for validation

# Model architecture
LSTM_UNITS_LAYER1 = 32  # Reduced from 48 for better generalization
LSTM_UNITS_LAYER2 = 16  # Reduced from 24
DENSE_UNITS = 16        # Reduced from 24
EMBEDDING_DIM = 4       # Station embedding dimension

# Regularization
DROPOUT_RATE = 0.3          # Increased from 0.1
RECURRENT_DROPOUT = 0.2     # For LSTM layers
L2_REG = 0.001             # L2 regularization strength

# Optimizer
LEARNING_RATE = 0.001
GRADIENT_CLIP_NORM = 1.0

# Callbacks
EARLY_STOP_PATIENCE = 3     # Reduced from 5
EARLY_STOP_MIN_DELTA = 0.0001
REDUCE_LR_PATIENCE = 2
REDUCE_LR_FACTOR = 0.5
REDUCE_LR_MIN = 0.00001

# Paths (relative to neural_solution/)
MODEL_DIR = "models"
RESULTS_DIR = "results"
LOGS_DIR = "logs"
