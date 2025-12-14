#!/usr/bin/env python3
"""
Ketjutetun Ennustejärjestelmän Suorituskyky

Vertailee:
- Yksittäisen mallin suorituskyky (ideaaliskenaario)
- Ketjutetun järjestelmän suorituskyky (todellinen tuotanto)
- Virheen kasvaminen chained mallilla

Näyttää TODELLISEN suorituskyvyn
"""

import streamlit as st
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from pathlib import Path
import numpy as np

st.set_page_config(
    page_title="Ketjutetun Järjestelmän Suorituskyky",
    page_icon="🔗",
    layout="wide",
)

st.title("🔗 Ketjutetun Ennustejärjestelmän Suorituskyky")
st.markdown("""
**Kuinka hyvin järjestelmä toimii, kun nopeusennusteet laskentaan hyödyntäen volyymiennusteita?**
- Huonoimmillaan virhe alkaa kasvamaan kun käytetään ennustettuja volyymejä (reaalimaailman esimerkki).
""")

# Configuration
CHAINED_EVAL_DIR = Path("neural_solution/evaluations/chained")

@st.cache_data
def get_available_chained_evaluations():
    """Hae kaikki ketjutetut evaluointitiedostot."""
    if not CHAINED_EVAL_DIR.exists():
        return []

    eval_files = list(CHAINED_EVAL_DIR.glob("*.parquet"))

    evaluations = []
    for file_path in eval_files:
        # Jäsennä tiedostonimi: chained_eval_lane1_vol_v002_speed_v003_TIMESTAMP.parquet
        parts = file_path.stem.split("_")

        try:
            # Etsi osa, joka alkaa 'lane' (esim. 'lane1')
            lane_part = next((p for p in parts if p.startswith("lane")), None)
            
            if lane_part:
                lane = lane_part.replace("lane", "")
            else:
                # Fallback: yritä etsiä indeksi "lane" jos se olisi erikseen
                lane_idx = parts.index("lane") + 1
                lane = parts[lane_idx][0]

            vol_v_idx = parts.index("vol") + 1
            vol_version = parts[vol_v_idx].replace("v", "")

            speed_v_idx = parts.index("speed") + 1
            speed_version = parts[speed_v_idx].replace("v", "")

            evaluations.append({
                'path': file_path,
                'lane': lane,
                'volume_version': vol_version,
                'speed_version': speed_version,
                'display_name': f"Kaista {lane} (Määrä v{vol_version} → Nopeus v{speed_version})"
            })
        except (ValueError, IndexError):
            continue

    return evaluations


@st.cache_data
def load_chained_evaluation(file_path):
    """Lataa ketjutettu evaluointidata."""
    df = pd.read_parquet(file_path)
    df['timestamp'] = pd.to_datetime(df['timestamp'])
    return df


# Hae saatavilla olevat evaluoinnit
evaluations = get_available_chained_evaluations()

if not evaluations:
    st.warning(f"⚠️ Ketjutettuja evaluointitiedostoja ei löytynyt: {CHAINED_EVAL_DIR}")
    st.info("""
    **Luo ketjutetut evaluoinnit:**

    ```bash
    cd neural_solution
    python evaluate_chained_prediction.py --lane 1 --volume-version 2 --speed-version 3
    python evaluate_chained_prediction.py --lane 2 --volume-version 2 --speed-version 1
    ```
    """)
    st.stop()

# Sivupalkin asetukset
st.sidebar.header("⚙️ Asetukset")

selected_eval = st.sidebar.selectbox(
    "Valitse Evaluointi:",
    options=evaluations,
    format_func=lambda x: x['display_name']
)

# Lataa data
df = load_chained_evaluation(selected_eval['path'])

# Hae uniikit asemat
stations = sorted(df['station_id'].unique())
station_metrics = df.groupby('station_id').first()[['mae_individual', 'mae_chained', 'error_propagation', 'volume_mae']]

# Asemavalinta
selected_station = st.sidebar.selectbox(
    "Valitse Asema:",
    options=['Kaikki Asemat'] + stations,
    format_func=lambda x: f"{x} - {df[df['station_id']==x]['station_name'].iloc[0]}" if x != 'Kaikki Asemat' else 'Kaikki Asemat'
)

# Suodata data
if selected_station != 'Kaikki Asemat':
    df_filtered = df[df['station_id'] == selected_station].copy()
else:
    df_filtered = df.copy()

# Aikavälin suodatus
min_date = df_filtered['timestamp'].min()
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

# =============================================================================
# SUORITUSKYKYYHTEENVETO
# =============================================================================
st.header("📊 Suorituskykyyhteenveto")

# Yleiset metriikat
overall_mae_individual = np.mean(np.abs(df_filtered['actual_speed'] - df_filtered['predicted_speed_individual']))
overall_mae_chained = np.mean(np.abs(df_filtered['actual_speed'] - df_filtered['predicted_speed_chained']))
overall_error_propagation = overall_mae_chained - overall_mae_individual
overall_volume_mae = np.mean(np.abs(df_filtered['actual_volume'] - df_filtered['predicted_volume']))

col1, col2, col3, col4 = st.columns(4)

with col1:
    st.metric(
        "Yksittäisen Mallin MAE",
        f"{overall_mae_individual:.2f} km/h",
        help="Nopeusmalli TODELLISILLA ajoneuvomäärillä"
    )

with col2:
    st.metric(
        "Ketjutetun Järjestelmän MAE",
        f"{overall_mae_chained:.2f} km/h",
        delta=f"+{overall_error_propagation:.2f} km/h",
        delta_color="inverse",
        help="Nopeusmalli ENNUSTETUILLA ajoneuvomäärillä"
    )

with col3:
    error_increase_pct = (overall_error_propagation / overall_mae_individual * 100) if overall_mae_individual > 0 else 0
    st.metric(
        "Virheen Leviäminen",
        f"+{overall_error_propagation:.2f} km/h",
        delta=f"+{error_increase_pct:.1f}%",
        delta_color="inverse",
        help="Suorituskyvyn heikkeneminen ketjutuksesta"
    )

with col4:
    st.metric(
        "Määrämallin MAE",
        f"{overall_volume_mae:.0f} ajon./h",
        help="Määräennusteen virhe joka leviää nopeuteen"
    )

# =============================================================================
# VERTAILUVISUALIOINTI
# =============================================================================
st.header("🔍 Yksittäinen vs Ketjutettu Vertailu")

if selected_station != 'Kaikki Asemat':
    # Aikasarjavertailu yksittäiselle asemalle
    fig = go.Figure()

    # Todellinen nopeus
    fig.add_trace(go.Scatter(
        x=df_filtered['timestamp'],
        y=df_filtered['actual_speed'],
        mode='lines',
        name='Todellinen Nopeus',
        line=dict(color='black', width=2),
        hovertemplate='%{y:.1f} km/h<br>%{x}<extra></extra>'
    ))

    # Yksittäisen mallin ennuste
    fig.add_trace(go.Scatter(
        x=df_filtered['timestamp'],
        y=df_filtered['predicted_speed_individual'],
        mode='lines',
        name='Yksittäinen Malli',
        line=dict(color='#00ccff', width=2, dash='dot'),
        hovertemplate='%{y:.1f} km/h<br>%{x}<extra></extra>'
    ))

    # Ketjutettu ennuste
    fig.add_trace(go.Scatter(
        x=df_filtered['timestamp'],
        y=df_filtered['predicted_speed_chained'],
        mode='lines',
        name='Ketjutettu Järjestelmä',
        line=dict(color='#ff7f0e', width=2, dash='dash'),
        hovertemplate='%{y:.1f} km/h<br>%{x}<extra></extra>'
    ))

    fig.update_layout(
        title=f"Nopeusennusteet: Yksittäinen vs Ketjutettu - Asema {selected_station}",
        xaxis_title="Aika",
        yaxis_title="Nopeus (km/h)",
        hovermode='x unified',
        height=500,
        template='plotly_white',
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1)
    )

    st.plotly_chart(fig, use_container_width=True)

else:
    st.info("Valitse tietty asema nähdäksesi aikasarjavertailun")

# =============================================================================
# VIRHEJAKAUMA-ANALYYSI
# =============================================================================
st.header("📉 Virhejakauma-analyysi")

col1, col2 = st.columns(2)

with col1:
    # Yksittäisen mallin virheet
    errors_individual = df_filtered['predicted_speed_individual'] - df_filtered['actual_speed']

    fig_hist_ind = go.Figure()
    fig_hist_ind.add_trace(go.Histogram(
        x=errors_individual,
        nbinsx=50,
        name='Yksittäinen Malli',
        marker_color='#00ccff'
    ))

    fig_hist_ind.update_layout(
        title="Virhejakauma - Yksittäinen Malli",
        xaxis_title="Virhe (km/h)",
        yaxis_title="Frekvenssi",
        height=400,
        template='plotly_white'
    )

    st.plotly_chart(fig_hist_ind, use_container_width=True)

with col2:
    # Ketjutetun järjestelmän virheet
    errors_chained = df_filtered['predicted_speed_chained'] - df_filtered['actual_speed']

    fig_hist_chained = go.Figure()
    fig_hist_chained.add_trace(go.Histogram(
        x=errors_chained,
        nbinsx=50,
        name='Ketjutettu Järjestelmä',
        marker_color='#ff7f0e'
    ))

    fig_hist_chained.update_layout(
        title="Virhejakauma - Ketjutettu Järjestelmä",
        xaxis_title="Virhe (km/h)",
        yaxis_title="Frekvenssi",
        height=400,
        template='plotly_white'
    )

    st.plotly_chart(fig_hist_chained, use_container_width=True)

# =============================================================================
# HAJONTAKUVIOT
# =============================================================================
st.header("🎯 Ennustetarkkuuden Hajontakuviot")

col1, col2 = st.columns(2)

with col1:
    # Yksittäisen mallin hajontakuvio
    fig_scatter_ind = go.Figure()

    fig_scatter_ind.add_trace(go.Scatter(
        x=df_filtered['actual_speed'],
        y=df_filtered['predicted_speed_individual'],
        mode='markers',
        name='Ennusteet',
        marker=dict(
            size=4,
            color=abs(errors_individual),
            colorscale='Viridis',
            showscale=True,
            colorbar=dict(title="Absoluuttinen<br>Virhe")
        ),
        hovertemplate='Todellinen: %{x:.1f}<br>Ennustettu: %{y:.1f}<extra></extra>'
    ))

    # Täydellisen ennusteen viiva
    min_val = min(df_filtered['actual_speed'].min(), df_filtered['predicted_speed_individual'].min())
    max_val = max(df_filtered['actual_speed'].max(), df_filtered['predicted_speed_individual'].max())

    fig_scatter_ind.add_trace(go.Scatter(
        x=[min_val, max_val],
        y=[min_val, max_val],
        mode='lines',
        name='Täydellinen Ennuste',
        line=dict(color='red', width=2, dash='dash')
    ))

    fig_scatter_ind.update_layout(
        title="Yksittäinen Malli - Todellinen vs Ennustettu",
        xaxis_title="Todellinen Nopeus (km/h)",
        yaxis_title="Ennustettu Nopeus (km/h)",
        height=500,
        template='plotly_white'
    )

    st.plotly_chart(fig_scatter_ind, use_container_width=True)

with col2:
    # Ketjutetun järjestelmän hajontakuvio
    fig_scatter_chained = go.Figure()

    fig_scatter_chained.add_trace(go.Scatter(
        x=df_filtered['actual_speed'],
        y=df_filtered['predicted_speed_chained'],
        mode='markers',
        name='Ennusteet',
        marker=dict(
            size=4,
            color=abs(errors_chained),
            colorscale='Viridis',
            showscale=True,
            colorbar=dict(title="Absoluuttinen<br>Virhe")
        ),
        hovertemplate='Todellinen: %{x:.1f}<br>Ennustettu: %{y:.1f}<extra></extra>'
    ))

    fig_scatter_chained.add_trace(go.Scatter(
        x=[min_val, max_val],
        y=[min_val, max_val],
        mode='lines',
        name='Täydellinen Ennuste',
        line=dict(color='red', width=2, dash='dash')
    ))

    fig_scatter_chained.update_layout(
        title="Ketjutettu Järjestelmä - Todellinen vs Ennustettu",
        xaxis_title="Todellinen Nopeus (km/h)",
        yaxis_title="Ennustettu Nopeus (km/h)",
        height=500,
        template='plotly_white'
    )

    st.plotly_chart(fig_scatter_chained, use_container_width=True)

# =============================================================================
# MÄÄRÄENNUSTEET (Virheen Lähde)
# =============================================================================
st.header("🚗 Määräennusteanalyysi")
st.markdown("Määräennusteen virheet voivat kasvaa nopeusennusteisiin:")

col1, col2 = st.columns(2)

with col1:
    # Määrän aikasarja (jos yksittäinen asema)
    if selected_station != 'Kaikki Asemat':
        fig_vol = go.Figure()

        fig_vol.add_trace(go.Scatter(
            x=df_filtered['timestamp'],
            y=df_filtered['actual_volume'],
            mode='lines',
            name='Todellinen Määrä',
            line=dict(color='black', width=2)
        ))

        fig_vol.add_trace(go.Scatter(
            x=df_filtered['timestamp'],
            y=df_filtered['predicted_volume'],
            mode='lines',
            name='Ennustettu Määrä',
            line=dict(color='#ff9900', width=2, dash='dot')
        ))

        fig_vol.update_layout(
            title=f"Määräennusteet - Asema {selected_station}",
            xaxis_title="Aika",
            yaxis_title="Ajoneuvomäärä (ajon./h)",
            height=400,
            template='plotly_white'
        )

        st.plotly_chart(fig_vol, use_container_width=True)
    else:
        st.info("Valitse tietty asema nähdäksesi määrän aikasarjan")

with col2:
    # Määrän virhejakauma
    volume_errors = df_filtered['predicted_volume'] - df_filtered['actual_volume']

    fig_vol_hist = go.Figure()
    fig_vol_hist.add_trace(go.Histogram(
        x=volume_errors,
        nbinsx=50,
        marker_color='#ff9900'
    ))

    fig_vol_hist.update_layout(
        title="Määrän Virhejakauma",
        xaxis_title="Virhe (ajon./h)",
        yaxis_title="Frekvenssi",
        height=400,
        template='plotly_white'
    )

    st.plotly_chart(fig_vol_hist, use_container_width=True)

# =============================================================================
# ASEMAKOHTAINEN SUORITUSKYKY
# =============================================================================
if selected_station == 'Kaikki Asemat' and len(stations) > 1:
    st.header("🗺️ Asemakohtainen virheen kasvu")

    # Pylväsdiagrammi yksittäisen vs ketjutetun vertailuun
    fig_stations = go.Figure()

    station_ids = station_metrics.index.tolist()

    fig_stations.add_trace(go.Bar(
        x=station_ids,
        y=station_metrics['mae_individual'],
        name='Yksittäinen Malli',
        marker_color='#00ccff'
    ))

    fig_stations.add_trace(go.Bar(
        x=station_ids,
        y=station_metrics['mae_chained'],
        name='Ketjutettu Järjestelmä',
        marker_color='#ff7f0e'
    ))

    fig_stations.update_layout(
        title="MAE-vertailu Asemittain",
        xaxis_title="Aseman ID",
        yaxis_title="MAE (km/h)",
        barmode='group',
        height=400,
        template='plotly_white'
    )

    st.plotly_chart(fig_stations, use_container_width=True)

    # Taulukko yksityiskohtaisilla metriikkailla
    st.subheader("Yksityiskohtaiset Asemametriikat")

    display_df = station_metrics.copy()
    display_df.columns = ['Yksittäinen MAE', 'Ketjutettu MAE', 'Virheen Kasvu', 'Määrän MAE']

    st.dataframe(
        display_df.style.format({
            'Yksittäinen MAE': '{:.2f}',
            'Ketjutettu MAE': '{:.2f}',
            'Virheen Kasvu': '{:+.2f}',
            'Määrän MAE': '{:.2f}'
        }).background_gradient(subset=['Virheen Kasvu'], cmap='Reds'),
        use_container_width=True
    )

# =============================================================================
# LATAA DATA
# =============================================================================
st.header("💾 Lataa Data")

csv = df_filtered.to_csv(index=False)
st.download_button(
    label="⬇️ Lataa Suodatettu Data (CSV)",
    data=csv,
    file_name=f"ketjutettu_eval_kaista{selected_eval['lane']}.csv",
    mime="text/csv"
)

# =============================================================================
# TIETOPALKKI
# =============================================================================
st.divider()
st.info(f"""
**ℹ️ Evaluointitiedot:**
- Kaista: {selected_eval['lane']}
- Määrämalli: LSTM v{selected_eval['volume_version']}
- Nopeusmalli: Transformer v{selected_eval['speed_version']}
- Ennusteita Yhteensä: {len(df):,}
- Asemat: {len(stations)}

**Keskeinen Havainto:**
Ketjutettu järjestelmä näyttää **+{overall_error_propagation:.2f} km/h** ({error_increase_pct:.1f}%) suuremman virheen kuin yksittäinen evaluointi.
Tämä on **todellinen tuotantosuorituskyky**, jota voit odottaa!
""")
