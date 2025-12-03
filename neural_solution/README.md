# Traffic Prediction with LSTM (Multi-Station)

This folder contains a Deep Learning solution for traffic speed prediction using TensorFlow.

## Setup

1.  Ensure you are running in the provided Dev Container.
2.  Install dependencies:
    ```bash
    pip install -r requirements.txt
    ```
3.  **Data Access**: Expects database at: `../data/warehouse/warehouse.duckdb`.
and table name: gold.traffic_and_weather_lane_{number}

## Running the Training

First build docker
```bash
docker build -t my-tf-duckdb:latest .
```

Run tensorflow in docker:
```bash
docker run --gpus all -it --rm -v ${PWD}:/workspace my-tf-duckdb:latest
```
If you have "access denied" problem. Open new powershell or cmd. If your container is empty ${PWD} leads to wrong project path.
Here you need to have ${PWD} which containing the whole project folder because access to `../data/warehouse/warehouse.duckdb` is important to be included.
You can replace ${PWD} with actual project folder.

Run docker, check surroundings (you should see folders). Navigate to neural_solution folder and run:
```bash
ls
cd neural_solution
python train_model.py
```

## Visualizations

to visualize training history

run:
```bash
python train_
```