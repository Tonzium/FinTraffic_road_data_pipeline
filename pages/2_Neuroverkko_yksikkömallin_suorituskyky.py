#!/usr/bin/env python3
"""
Mallin Suorituskyky - Interaktiivinen Testitulosten Visualisointi

Näyttää mallien suorituskyvyn testidatalla dynaamisesti.
Ei tarvetta staattisille kuvatiedostoille!
"""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from pathlib import Path
import numpy as np

st.set_page_config(
    page_title="Mallin Suorituskyky",
    page_icon="📊",
    layout="wide",
)

st.title("📊 Mallin Suorituskyky Testidatalla")
st.markdown("Interaktiivinen vertailu mallin ennusteiden ja todellisten arvojen välillä")

# Configuration
EVALUATIONS_DIR = Path("neural_solution/evaluations")

@st.cache_data
def get_available_evaluations():
    """Hae kaikki saatavilla olevat evaluointitiedostot."""
    if not EVALUATIONS_DIR.exists():
        return []

    eval_files = list(EVALUATIONS_DIR.glob("*.parquet"))

    evaluations = []
    for file_path in eval_files:
        # Parse filename: lstm_speed_model_lane1_v001_eval_TIMESTAMP.parquet
        parts = file_path.stem.split("_")

        # Find model type
        if "lstm" in parts:
            model_type = "LSTM"
            if "speed" in parts:
                target = "Nopeus"
                model_name = "lstm_speed_model"
            else:
                target = "Määrä"
                model_name = "lstm_volume_model"
        elif "transformer" in parts:
            model_type = "Transformer"
            if "speed" in parts:
                target = "Nopeus"
                model_name = "transformer_speed_model"
            else:
                target = "Määrä"
                model_name = "transformer_volume_model"
        else:
            continue

        # Find lane and version
        lane = None
        version = None
        for i, part in enumerate(parts):
            if part.startswith("lane"):
                lane = part.replace("lane", "")
            elif part.startswith("v") and len(part) == 4:  # v001
                version = part[1:]

        if lane and version:
            evaluations.append({
                'path': file_path,
                'model_type': model_type,
                'target': target,
                'lane': lane,
                'version': version,
                'display_name': f"{model_type} - {target} (Kaista {lane}, v{version})",
                'model_name': model_name
            })

    return evaluations

@st.cache_data
def load_evaluation(file_path):
    """Lataa evaluointitiedosto."""
    df = pd.read_parquet(file_path)
    df['timestamp'] = pd.to_datetime(df['timestamp'])
    return df

# Get available evaluations
evaluations = get_available_evaluations()

if not evaluations:
    st.warning(f"⚠️ Ei evaluointitiedostoja hakemistossa: {EVALUATIONS_DIR}")
    st.info("""
    **Luo evaluointitiedostoja ajamalla:**

    ```bash
    cd neural_solution
    python evaluate_model.py --model lstm_speed_model --lane 1 --version 1
    python evaluate_model.py --model lstm_volume_model --lane 1 --version 1
    ```
    """)
    st.stop()

# Sidebar controls
st.sidebar.header("⚙️ Asetukset")

# Model selection
selected_eval = st.sidebar.selectbox(
    "Valitse malli:",
    options=evaluations,
    format_func=lambda x: x['display_name']
)

# Load data
df = load_evaluation(selected_eval['path'])

# Get unique stations
stations = df['station_id'].unique()
station_names = df.groupby('station_id')['station_name'].first().to_dict()

# Station selection
selected_station = st.sidebar.selectbox(
    "Valitse asema:",
    options=['Kaikki'] + sorted(stations.tolist()),
    format_func=lambda x: f"{x} - {station_names.get(x, 'Kaikki asemat')}" if x != 'Kaikki' else 'Kaikki asemat'
)

# Filter data
if selected_station != 'Kaikki':
    df_filtered = df[df['station_id'] == selected_station].copy()
else:
    df_filtered = df.copy()

# Date range filter
#min_date = df_filtered['timestamp'].min() # this would be better but now there is different ranges of dates.
min_date = pd.Timestamp('2025-07-26')
max_date = df_filtered['timestamp'].max()

date_range = st.sidebar.date_input(
    "Aikaväli:",
    value=(min_date, max_date),
    min_value=min_date,
    max_value=max_date
)

if len(date_range) == 2:
    df_filtered = df_filtered[
        (df_filtered['timestamp'] >= pd.Timestamp(date_range[0])) &
        (df_filtered['timestamp'] <= pd.Timestamp(date_range[1]))
    ]

# Metrics summary
st.header("📈 Suorituskykymittarit")

col1, col2, col3, col4 = st.columns(4)

with col1:
    mae = df_filtered['mae'].iloc[0] if len(df_filtered) > 0 else 0
    unit = "km/h" if selected_eval['target'] == "Nopeus" else "ajoneuvoa"
    st.metric("Keskimääräinen virhe (MAE)", f"{mae:.2f} {unit}")

with col2:
    rmse = df_filtered['rmse'].iloc[0] if len(df_filtered) > 0 else 0
    st.metric("Neliöllinen keskivirhe (RMSE)", f"{rmse:.2f} {unit}")

with col3:
    st.metric("Datapisteitä", f"{len(df_filtered):,}")

with col4:
    if selected_station == 'Kaikki':
        st.metric("Asemia", f"{len(stations)}")
    else:
        st.metric("Asema", f"{selected_station}")

# Main visualization
st.header("🔍 Ennuste vs. Todellisuus")

if len(df_filtered) == 0:
    st.warning("Ei dataa valitulle aikavälille")
else:
    # Time series plot
    fig = go.Figure()

    # Actual values
    fig.add_trace(go.Scatter(
        x=df_filtered['timestamp'],
        y=df_filtered['actual'],
        mode='lines',
        name='Todellinen',
        line=dict(color='#1f77b4', width=2),
        hovertemplate='%{y:.1f} ' + unit + '<br>%{x}<extra></extra>'
    ))

    # Predicted values
    fig.add_trace(go.Scatter(
        x=df_filtered['timestamp'],
        y=df_filtered['predicted'],
        mode='lines',
        name='Ennuste',
        line=dict(color='#ff7f0e', width=2, dash='dot'),
        hovertemplate='%{y:.1f} ' + unit + '<br>%{x}<extra></extra>'
    ))

    fig.update_layout(
        title=f"{selected_eval['display_name']} - Aikasarja",
        xaxis_title="Aika",
        yaxis_title=f"{selected_eval['target']} ({unit})",
        hovermode='x unified',
        height=500,
        template='plotly_white'
    )

    st.plotly_chart(fig, use_container_width=True)

# Error analysis
st.header("📉 Virheanalyysi")

col1, col2 = st.columns(2)

with col1:
    # Error distribution
    errors = df_filtered['predicted'] - df_filtered['actual']

    fig_hist = go.Figure()
    fig_hist.add_trace(go.Histogram(
        x=errors,
        nbinsx=50,
        name='Virhe',
        marker_color='#2ca02c'
    ))

    fig_hist.update_layout(
        title="Virheiden jakauma",
        xaxis_title=f"Virhe ({unit})",
        yaxis_title="Frekvenssi",
        height=400,
        template='plotly_white'
    )

    st.plotly_chart(fig_hist, use_container_width=True)

with col2:
    # Scatter plot: Predicted vs Actual
    fig_scatter = go.Figure()

    fig_scatter.add_trace(go.Scatter(
        x=df_filtered['actual'],
        y=df_filtered['predicted'],
        mode='markers',
        name='Ennusteet',
        marker=dict(
            size=4,
            color=abs(errors),
            colorscale='Viridis',
            showscale=True,
            colorbar=dict(title="Absoluuttinen<br>virhe")
        ),
        hovertemplate='Todellinen: %{x:.1f}<br>Ennuste: %{y:.1f}<extra></extra>'
    ))

    # Perfect prediction line
    min_val = min(df_filtered['actual'].min(), df_filtered['predicted'].min())
    max_val = max(df_filtered['actual'].max(), df_filtered['predicted'].max())

    fig_scatter.add_trace(go.Scatter(
        x=[min_val, max_val],
        y=[min_val, max_val],
        mode='lines',
        name='Täydellinen ennuste',
        line=dict(color='red', width=2, dash='dash')
    ))

    fig_scatter.update_layout(
        title="Ennuste vs. Todellinen",
        xaxis_title=f"Todellinen ({unit})",
        yaxis_title=f"Ennuste ({unit})",
        height=400,
        template='plotly_white'
    )

    st.plotly_chart(fig_scatter, use_container_width=True)

# Station-wise performance (if viewing all stations)
if selected_station == 'Kaikki' and len(stations) > 1:
    st.header("🗺️ Asemakohtainen suorituskyky")

    # Calculate per-station metrics
    station_metrics = df.groupby(['station_id', 'station_name']).agg({
        'mae': 'first',
        'rmse': 'first',
        'actual': 'count'
    }).reset_index()
    station_metrics.columns = ['station_id', 'station_name', 'MAE', 'RMSE', 'Datapisteitä']

    # Sort by MAE
    station_metrics = station_metrics.sort_values('MAE')

    # Bar chart
    fig_stations = go.Figure()

    fig_stations.add_trace(go.Bar(
        x=station_metrics['station_id'],
        y=station_metrics['MAE'],
        text=station_metrics['MAE'].round(2),
        textposition='outside',
        name='MAE',
        marker_color='#17becf',
        hovertemplate='<b>%{x}</b><br>MAE: %{y:.2f} ' + unit + '<extra></extra>'
    ))

    fig_stations.update_layout(
        title=f"MAE asemittain (parempi = pienempi)",
        xaxis_title="Asema ID",
        yaxis_title=f"MAE ({unit})",
        height=400,
        template='plotly_white',
        showlegend=False
    )

    st.plotly_chart(fig_stations, use_container_width=True)

    # Table
    st.subheader("Yksityiskohtaiset mittarit")
    st.dataframe(
        station_metrics.style.format({
            'MAE': '{:.2f}',
            'RMSE': '{:.2f}',
            'Datapisteitä': '{:,.0f}'
        }).background_gradient(subset=['MAE', 'RMSE'], cmap='RdYlGn_r'),
        use_container_width=True,
        height=400
    )

# Download data
st.header("💾 Lataa data")

csv = df_filtered.to_csv(index=False)
st.download_button(
    label="⬇️ Lataa suodatettu data (CSV)",
    data=csv,
    file_name=f"evaluation_{selected_eval['model_name']}_lane{selected_eval['lane']}.csv",
    mime="text/csv"
)

# Info footer
st.divider()
st.info(f"""
**ℹ️ Tietoa:**
- Malli: {selected_eval['display_name']}
- Evaluointitiedosto: `{selected_eval['path'].name}`
- Yhteensä {len(df):,} ennustetta {len(stations)} asemalle
- MAE (Mean Absolute Error) = Keskimääräinen absoluuttinen virhe
- RMSE (Root Mean Square Error) = Neliöllinen keskivirhe
""")
