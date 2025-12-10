#!/usr/bin/env python3
"""
Neuroverkkoennusteet - Liikennemäärien ja keskinopeuden ennustaminen
===========================================================

Tällä sivulla:
- Pidemmän aikavälin ennusteet käyttäen LSTM/Transformer malleja
- Mallin tehokkuusluvut ja visualisaatiot
- Ennusteen ja toteutuneen liikennedatan vertailu.
"""

from pathlib import Path
import pandas as pd
import streamlit as st
import plotly.graph_objects as go
from datetime import datetime
import glob

# Paths
PROJECT_DIR = Path(__file__).resolve().parent.parent
NEURAL_PREDICTIONS_DIR = PROJECT_DIR / "neural_solution" / "predictions"
NEURAL_RESULTS_DIR = PROJECT_DIR / "neural_solution" / "results"
TRAINING_HISTORY_DIR = NEURAL_RESULTS_DIR / "training_history"

st.set_page_config(
    page_title="Neuroverkkoennusteet - Liikenteen ennustaminen",
    layout="wide",
)

st.title("Neuroverkkoennusteet")
st.markdown("""
Tällä sivulla näytetään pitkän aikavälin liikenteen ennusteet LSTM- ja Transformer-malleilla,
sekä mallien suorituskykymetriikkaa testidatalla.
""")

# ============================================================
# Helper Functions
# ============================================================

@st.cache_data
def get_latest_predictions(road="vt4", lane=1):
    """Get the most recent prediction files for a given road and lane."""
    # Files are named: current_state_vt4_lane1_TIMESTAMP.parquet
    pattern = f"{road}_lane{lane}_*.parquet"

    current_files = sorted(NEURAL_PREDICTIONS_DIR.glob(f"current_state_{pattern}"))
    forecast_files = sorted(NEURAL_PREDICTIONS_DIR.glob(f"forecast_{pattern}"))

    if not current_files or not forecast_files:
        return None, None

    # Get most recent (files are sorted, so last one is newest)
    latest_current = current_files[-1]
    latest_forecast = forecast_files[-1]

    return latest_current, latest_forecast


@st.cache_data
def load_prediction_data(current_path, forecast_path):
    """Load current state and forecast data."""
    if not current_path or not forecast_path:
        return None, None

    current_df = pd.read_parquet(current_path)
    forecast_df = pd.read_parquet(forecast_path)

    # Convert timestamps
    if "timestamp" in current_df.columns:
        current_df["timestamp"] = pd.to_datetime(current_df["timestamp"])
    if "timestamp" in forecast_df.columns:
        forecast_df["timestamp"] = pd.to_datetime(forecast_df["timestamp"])

    return current_df, forecast_df


@st.cache_data
def get_training_history_images():
    """Get all training history plots."""
    if not TRAINING_HISTORY_DIR.exists():
        return []

    images = list(TRAINING_HISTORY_DIR.glob("*.png"))
    return sorted(images)


@st.cache_data
def get_model_performance_images(model_type="lstm_speed_model", lane=1):
    """Get model performance visualization images."""
    model_dir = NEURAL_RESULTS_DIR / model_type / f"lane{lane}"

    if not model_dir.exists():
        return []

    images = list(model_dir.glob("*.png"))
    return sorted(images)


def create_interactive_plot(df, station_id, station_name, metric="speed"):
    """Create an interactive plotly chart for predictions."""
    station_df = df[df["tmsNumber"] == station_id].copy()

    if station_df.empty:
        return None

    station_df = station_df.sort_values("timestamp")

    # Determine column names based on metric
    if metric == "speed":
        pred_col = "speed_pred" if "speed_pred" in station_df.columns else "speed"
        title_suffix = "Nopeus (km/h)"
        y_label = "Nopeus (km/h)"
        trace_name = "Ennustettu nopeus"
    else:
        pred_col = "volume_pred" if "volume_pred" in station_df.columns else "volume"
        title_suffix = "Määrä (ajoneuvoa/tunti)"
        y_label = "Ajoneuvoa/tunti"
        trace_name = "Ennustettu määrä"

    fig = go.Figure()

    fig.add_trace(go.Scatter(
        x=station_df["timestamp"],
        y=station_df[pred_col],
        mode='lines',
        name=trace_name,
        line=dict(color='#00ccff', width=2),
        hovertemplate='<b>%{x}</b><br>' + y_label + ': %{y:.1f}<extra></extra>'
    ))

    fig.update_layout(
        title=f"{station_name} - {title_suffix}",
        xaxis_title="Aika",
        yaxis_title=y_label,
        hovermode='x unified',
        height=400,
        template="plotly_white",
        showlegend=True
    )

    return fig


# ============================================================
# Sidebar Configuration
# ============================================================

with st.sidebar:
    st.header("Asetukset")

    road = st.selectbox("Tieosuus", ["vt4"], index=0)
    lane = st.radio("Kaista", [1, 2], index=0)

    st.divider()

    st.header("Näkymävalinnat")
    show_predictions = st.checkbox("Näytä ennusteet", value=True)
    show_performance = st.checkbox("Näytä mallin suorituskyky", value=True)
    show_training = st.checkbox("Näytä harjoitushistoria", value=False)


# ============================================================
# Main Content
# ============================================================

# Section 1: Predictions
if show_predictions:
    st.header("📈 Pitkän aikavälin ennusteet")

    current_path, forecast_path = get_latest_predictions(road, lane)

    if not current_path or not forecast_path:
        st.error(f"Ennustetiedostoja ei löytynyt: {road} Kaista {lane}")
        st.info(f"Haetaan hakemistosta: {NEURAL_PREDICTIONS_DIR}")
        st.stop()

    # Show file info
    with st.expander("ℹ️ Ennustetiedoston tiedot"):
        timestamp_str = current_path.stem.split('_')[-2] + '_' + current_path.stem.split('_')[-1]
        st.write(f"**Luotu:** {timestamp_str}")
        st.write(f"**Nykytila:** `{current_path.name}`")
        st.write(f"**Ennuste:** `{forecast_path.name}`")

    # Load data
    current_df, forecast_df = load_prediction_data(current_path, forecast_path)

    if current_df is None or forecast_df is None:
        st.error("Ennustedatan lataus epäonnistui")
        st.stop()

    # Show summary statistics
    col1, col2, col3 = st.columns(3)

    with col1:
        st.metric("Asemat yhteensä", len(current_df))

    with col2:
        if "timestamp" in forecast_df.columns:
            min_time = forecast_df["timestamp"].min()
            max_time = forecast_df["timestamp"].max()
            st.metric("Aikaväli", f"{(max_time - min_time).total_seconds() / 3600:.0f}h")
        else:
            st.metric("Aikaväli", "Ei saatavilla")

    with col3:
        if "speed_pred" in forecast_df.columns:
            st.metric("Keskim. nopeus", f"{forecast_df['speed_pred'].mean():.1f} km/h")
        else:
            st.metric("Keskim. nopeus", "Ei saatavilla")

    st.divider()

    # Station selector
    stations = current_df.sort_values("tmsNumber")[["tmsNumber", "station_name"]].drop_duplicates()
    station_labels = [f"{row.tmsNumber} - {row.station_name}" for _, row in stations.iterrows()]

    selected_label = st.selectbox("Valitse asema", station_labels)
    selected_tms = int(selected_label.split(" - ")[0])
    selected_name = " - ".join(selected_label.split(" - ")[1:])

    # Show current state
    st.subheader(f"Nykyinen tilanne: {selected_name}")

    current_station = current_df[current_df["tmsNumber"] == selected_tms]

    if not current_station.empty:
        latest = current_station.iloc[0]

        col1, col2, col3 = st.columns(3)

        with col1:
            if "timestamp" in latest:
                st.write(f"**Aika:** {latest['timestamp']}")

        with col2:
            if "speed" in latest:
                st.metric("Nykyinen nopeus", f"{latest['speed']:.1f} km/h")

        with col3:
            if "volume" in latest:
                st.metric("Nykyiset ajomäärät", f"{latest['volume']:.0f} veh/h")

    st.divider()

    # Interactive plots
    st.subheader(f"Ennuste: {selected_name}")

    tab1, tab2 = st.tabs(["Speed Prediction", "Volume Prediction"])

    with tab1:
        fig_speed = create_interactive_plot(forecast_df, selected_tms, selected_name, "speed")
        if fig_speed:
            st.plotly_chart(fig_speed, use_container_width=True)
        else:
            st.info("Ei ennustetta saatavilla")

    with tab2:
        fig_volume = create_interactive_plot(forecast_df, selected_tms, selected_name, "volume")
        if fig_volume:
            st.plotly_chart(fig_volume, use_container_width=True)
        else:
            st.info("Ei ennustetta saatavilla")

    # Data table
    with st.expander("Ennusteen datataulu"):
        forecast_station = forecast_df[forecast_df["tmsNumber"] == selected_tms].copy()
        if not forecast_station.empty:
            st.dataframe(
                forecast_station.sort_values("timestamp"),
                use_container_width=True,
                hide_index=True
            )
        else:
            st.info("Ei dataa saatavilla")


# Section 2: Model Performance
if show_performance:
    st.header("Mallin testidatan suorituskyky")

    col1, col2 = st.columns(2)

    with col1:
        model_type_speed = st.selectbox(
            "Speed Model",
            ["lstm_speed_model", "transformer_speed_model"],
            index=0
        )

    with col2:
        model_type_volume = st.selectbox(
            "Volume Model",
            ["lstm_volume_model", "transformer_volume_model"],
            index=0
        )

    # Speed Model Performance
    st.subheader(f"Nopeusmallin suorituskyky ({model_type_speed})")

    speed_images = get_model_performance_images(model_type_speed, lane)

    if speed_images:
        selected_speed_batch = st.select_slider(
            "Valitse asema joukko",
            options=range(1, len(speed_images) + 1),
            value=1,
            key="speed_batch"
        )

        img_path = speed_images[selected_speed_batch - 1]
        st.image(str(img_path), caption=f"Ennuste vs toteutunut - {img_path.stem}")

        st.caption(f"Näytetään asemat: {selected_speed_batch} / {len(speed_images)}")
    else:
        st.info(f"Ei löydetty: {model_type_speed} Lane {lane}")
        st.write(f"Odotettu lokaatio: `{NEURAL_RESULTS_DIR / model_type_speed / f'lane{lane}'}`")

    st.divider()

    # Volume Model Performance
    st.subheader(f"Nopeusmallin suorituskyky ({model_type_volume})")

    volume_images = get_model_performance_images(model_type_volume, lane)

    if volume_images:
        selected_volume_batch = st.select_slider(
            "Valitse asema joukko",
            options=range(1, len(volume_images) + 1),
            value=1,
            key="volume_batch"
        )

        img_path = volume_images[selected_volume_batch - 1]
        st.image(str(img_path), caption=f"Ennuste vs toteutunut - {img_path.stem}")

        st.caption(f"Näytetään asemat {selected_volume_batch} / {len(volume_images)}")
    else:
        st.info(f"Ei löydetty: {model_type_volume} Lane {lane}")
        st.write(f"Odotettu lokaatio: `{NEURAL_RESULTS_DIR / model_type_volume / f'lane{lane}'}`")


# Section 3: Training History
if show_training:
    st.header("Opetushistoria")

    training_images = get_training_history_images()

    if training_images:
        st.write(f"Löydetty {len(training_images)} treenihistorian kuvaajaa")

        # Group by lane and model type
        lane1_images = [img for img in training_images if 'lane1' in img.stem.lower()]
        lane2_images = [img for img in training_images if 'lane2' in img.stem.lower()]

        tab1, tab2 = st.tabs(["Lane 1", "Lane 2"])

        with tab1:
            if lane1_images:
                for img_path in lane1_images:
                    # Extract MAE from filename
                    mae = img_path.stem.split('mae_')[-1].replace('.png', '')
                    st.image(str(img_path), caption=f"{img_path.stem} - MAE: {mae}")
            else:
                st.info("Ei treenihistoriaa Lane 1")

        with tab2:
            if lane2_images:
                for img_path in lane2_images:
                    mae = img_path.stem.split('mae_')[-1].replace('.png', '')
                    st.image(str(img_path), caption=f"{img_path.stem} - MAE: {mae}")
            else:
                st.info("Ei treenihistoriaa Lane 2")
    else:
        st.info(f"Ei treenihistoriaa löydetty")
        st.write(f"Expected location: `{TRAINING_HISTORY_DIR}`")


# Footer
st.divider()
st.caption("Ennusteet tuotetaan LSTM- ja Transformer-malleilla, jotka on koulutettu historiallisilla liikennetiedoilla ja säätiedoilla.")
