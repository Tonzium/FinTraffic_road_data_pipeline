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

1.  Ensure you are running in the provided Dev Container.
2.  Install dependencies:
    ```bash
    pip install -r requirements.txt
    ```
3.  **Data Access**: Expects database at: `../data/warehouse/warehouse.duckdb`.
and table name: gold.traffic_and_weather_lane_{number}

## Running the docker environment

First start running in the provided Dev Container and install environment and libraries manually

OR build docker with the following instructions:

First build docker
```bash
docker build -t my-tf-duckdb:latest .
```

Run tensorflow in docker
PowerShell:
```bash
docker run --gpus all --cpus="8" -it --rm -v ${PWD}:/workspace my-tf-duckdb:latest
```
OR (command line):
```bash
docker run --gpus all --cpus="12" -it --rm -v %cd%:/workspace my-tf-duckdb:latest
```
If you have "access denied" problem. Open new powershell or cmd. If your container is empty ${PWD} or %cd% leads to wrong project path.
Here you need to have volume which containing the whole project folder because access to `../data/warehouse/warehouse.duckdb` is important to be included.
You can optionally replace ${PWD} or %cd% with actual project folder.

## Training the car speed predictor

Run docker, check surroundings (you should see folders). Navigate to neural_solution folder and run:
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

## Visualizations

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