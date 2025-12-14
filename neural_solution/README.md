## System Overview

The Neural Solution is a deep learning-based traffic prediction system that forecasts vehicle speeds and volumes on Highway 4 (vt4) in Finland. The system uses a **chained prediction architecture** combining two separate models:

1. **Volume Model**: Predicts vehicle counts (how many vehicles)
2. **Speed Model**: Predicts average vehicle speed (how fast vehicles are moving)

### Key Features
- Multi-station learning
- Multiple model architectures (LSTM and Transformer)
- Iterative forecasting up to 16 days ahead
- Weather-aware predictions (external weather prediction)
- Separate models per lane (Lane 1 and Lane 2)
- Automatic model versioning and metadata tracking

## Neural network system

This neural network system is running tensorflow which lacks native windows support:
- Linux (primary): Full GPU/CPU support via Docker with NVIDIA Container Toolkit.
- macOS: Apple Silicon (M-series) via Metal Performance Shaders; Intel via CPU-only. Docker works but GPU limited.


## Setup

Instructions for getting started with tensorflow Docker container

**Why isn't the deep learning Docker image included in `docker-compose.yml`?**
Including it would significantly increase the Docker setup size from a few gigabytes to tens of gigabytes.

### Running the docker environment

- Ensure requirements.txt includes all dependencies
- **Data Access**: Container expects database at: `../data/warehouse/warehouse.duckdb`.
and table name: gold.traffic_and_weather_lane_{number}

First start running in the provided Dev Container and install environment and libraries manually
OR build docker with the following instructions:

First time run build docker:
```bash
docker build -t my-tf-duckdb:latest .
```

Run tensorflow within project folder:
(PowerShell / Linux / macOS):
```bash
docker run --gpus all --cpus="8" -it --rm -v ${PWD}:/workspace my-tf-duckdb:latest
```
OR (command line / windows):
```bash
docker run --gpus all --cpus="12" -it --rm -v %cd%:/workspace my-tf-duckdb:latest
```

#### Problem resolution
1. "Access denied" error:
Open a new PowerShell or Command Prompt as Administrator and rerun the command.

2. Container starts with an empty project directory:
If ${PWD} (macOS/Linux) or %cd% (Windows) resolves to the wrong path, Docker mounts an empty directory.

The mounted volume must point to the root of the project, because the application needs access to:
```bash
../data/warehouse/warehouse.duckdb
```

3. Use an explicit path (optional but recommended)
Instead of ${PWD} or %cd%, you can explicitly specify the project directory(Linux/macOS):
```bash
-v /absolute/path/to/project:/workspace
```
OR (windows)
```bash
-v C:\path\to\project:/workspace
```


## Training the car speed predictor

Run docker, check surroundings inside container (you should be inside project folder).
Navigate to neural_solution folder and run:
```bash
ls
cd neural_solution
python train_lstm_speed.py # or train_transformer_speed.py
```

## Training the car volume predictor

Run docker, check surroundings (you should see folders). Navigate to neural_solution folder and run:
```bash
ls
cd neural_solution
python train_lstm_volume.py # or train_transformer_volume.py
```

## Streamlit data

**Page 1:**
Reads from:
  - Directory: neural_solution/predictions/
  - Files:
    - current_state_vt4_lane1_TIMESTAMP.parquet
    - forecast_vt4_lane1_TIMESTAMP.parquet

To update neuroverkko ennusteet run `neural_solutions/predict_traffic.py`

**MORE INFO FROM predict_traffic.py file**

**Page 2:**
Reads from:
  - Directory: neural_solution/evaluations/
  - Files: lstm_speed_model_lane1_v001_eval_TIMESTAMP.parquet

To update neuroverkko suorituskyky run `neural_solutions/evaluate_model.py`

**MORE INFO FROM evaluate_model.py file**

The pages will automatically pick up the latest files based on the timestamp in the filename!

## Visualizations for quick validation (during development)

**These scripts create STATIC images used for quick visual inspection during development**

1) to visalize actual `car volumes` vs predicted `car volumes`
run:
```bash
python visualize_volume.py
```
or alternatively with specific args:
```bash
python visualize_volume.py --lane 1 --type volume_model              # Visualize standard LSTM Volume
python visualize_volume.py --lane 1 --type transformer_volume_model  # Visualize Transformer Volume
```


2) to visualize actual `car speeds` recorded vs predicted `car speeds`

run:
```bash
python visualize_results.py
```
or alternatively with specific args:
```bash
python visualize_results.py --lane 1 --type lstm_speed_model             # Visualize standard LSTM
python visualize_results.py --lane 1 --type transformer_model            # Visualize Transformer
```

## Architecture

#### Step 1: Creating the base models
You train TWO separate models per lane:

  # Creates independent models:
  python train_lstm_volume.py      # → lstm_volume_model_v001.keras
  python train_transformer_speed.py # → transformer_speed_model_v001.keras

  These are NOT chained models - they're separate models stored as .keras files.

#### Step 2: Chained predictions
Script `predict_traffic.py` uses the existing models in a chained manner to make predictions

This is chained inference, not training a new model. It uses the existing .keras models.

Output: Prediction files (.parquet) for Streamlit Page 1

#### Step 3: Single Model Evaluation (NO chaining)
This script evaluates ONE model at a time on test data:

This is NOT chained. It evaluates a single model's performance.

Output: Evaluation files (.parquet) for Streamlit Page 2

#### Step 4: Chained Model Evaluation
This script evaluates system on a test data

Shows real production performance

### System Architecture

```
Data Warehouse (DuckDB)
    └── gold.traffic_and_weather_lane{1,2}  (Historical data)
    └── gold.forecast_features              (Weather forecast)
            ↓
    ┌────────────────────────────┐
    │  Training Pipeline         │
    │  - train_lstm_volume       │
    │  - train_lstm_speed        │
    │  - train_transformer_volume│
    │  - train_transformer_speed │
    └────────────────────────────┘
            ↓
    ┌─────────────────────────┐
    │  Trained Models         │
    │  models/lane{1,2}/      │
    │  - Volume models        │
    │  - Speed models         │
    │  - Scalers & mappings   │
    └─────────────────────────┘
            ↓
    ┌─────────────────────────┐
    │  Prediction Pipeline    │
    │  predict_traffic.py     │
    │  (Chained Prediction    │
    │  more about this below) │
    └─────────────────────────┘
            ↓
    ┌─────────────────────────┐
    │  Predictions, visual    │
    │  output                 │
    └─────────────────────────┘
```

### Chained Prediction Architecture

The system uses a unique "chained" approach where predictions feed into each other:

```
Historical Data (168 hours)
        ↓
[Weather Forecast] → [Volume Model] → Predicted Volume
        ↓                                    ↓
        ↓ ←──────────────────────────────────┘
        ↓
        └─────→ [Speed Model] → Predicted Speed
                      ↓
            Update History & Repeat
```

**Why Chained?**
- Volume (traffic density) affects speed
- Speed predictions need current volume information
- Captures traffic dynamics, more accurate than single-model approach (congestion effects)
---