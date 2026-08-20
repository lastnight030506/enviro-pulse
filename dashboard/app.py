import os
import streamlit as st
import pandas as pd
import psycopg2
import plotly.express as px
import plotly.graph_objects as go

# ------------------------------------------------------------------------------
# Streamlit Page Config
# ------------------------------------------------------------------------------
st.set_page_config(
    page_title="EcoPulse | Environmental Time-Series Platform",
    page_icon="🌍",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Database Connection Settings
DB_HOST = os.getenv("DB_HOST", "db")
DB_PORT = int(os.getenv("DB_PORT", 5432))
DB_NAME = os.getenv("POSTGRES_DB", "enviro_db")
DB_USER = os.getenv("POSTGRES_USER", "enviro_user")
DB_PASS = os.getenv("POSTGRES_PASSWORD", "enviro_pass")

@st.cache_resource
def get_db_connection():
    return psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASS
    )

def query_dataframe(query, params=None):
    try:
        conn = get_db_connection()
        return pd.read_sql_query(query, conn, params=params)
    except Exception as e:
        st.error(f"Database Query Error: {e}")
        return pd.DataFrame()

# ------------------------------------------------------------------------------
# Sidebar Controls
# ------------------------------------------------------------------------------
st.sidebar.title("🌿 EcoPulse Platform")
st.sidebar.caption("TimescaleDB + PostGIS Time-Series Pipeline")

# Time Range Filter
time_range_options = {
    "Last 24 Hours": "INTERVAL '24 hours'",
    "Last 3 Days": "INTERVAL '3 days'",
    "Last 7 Days": "INTERVAL '7 days'",
    "Last 30 Days": "INTERVAL '30 days'",
}
selected_time_label = st.sidebar.selectbox("Time Window", list(time_range_options.keys()), index=0)
selected_interval = time_range_options[selected_time_label]

# Stations Fetch
stations_df = query_dataframe("SELECT station_id, name, city, country, latitude, longitude FROM monitoring_stations WHERE is_active = TRUE ORDER BY city;")

if stations_df.empty:
    st.warning("⚠️ No monitoring stations found. Please wait for the ETL worker to finish seeding.")
    st.stop()

station_options = ["All Stations"] + list(stations_df["name"].tolist())
selected_station_name = st.sidebar.selectbox("Monitoring Station", station_options, index=0)

if st.sidebar.button("🔄 Refresh Data", use_container_width=True):
    st.cache_data.clear()
    st.rerun()

# ------------------------------------------------------------------------------
# Data Queries
# ------------------------------------------------------------------------------
if selected_station_name == "All Stations":
    station_filter_clause = ""
    station_param = []
else:
    target_station_id = stations_df[stations_df["name"] == selected_station_name]["station_id"].values[0]
    station_filter_clause = f"AND m.station_id = '{target_station_id}'"

metrics_query = f"""
SELECT 
    m.timestamp,
    m.station_id,
    s.name AS station_name,
    s.city,
    s.latitude,
    s.longitude,
    m.pm2_5,
    m.pm10,
    m.no2,
    m.so2,
    m.co,
    m.o3,
    m.temperature,
    m.relative_humidity,
    m.aqi,
    m.aqi_category,
    m.dominant_pollutant
FROM environmental_metrics m
JOIN monitoring_stations s ON m.station_id = s.station_id
WHERE m.timestamp >= NOW() - {selected_interval}
{station_filter_clause}
ORDER BY m.timestamp ASC;
"""
data_df = query_dataframe(metrics_query)

# ------------------------------------------------------------------------------
# Main Dashboard UI
# ------------------------------------------------------------------------------
st.title("🌍 Environmental IoT & Air Quality Analytics")
st.markdown(f"**Real-time time-series telemetry from TimescaleDB** • Viewing: *{selected_time_label}*")

# Top KPI Metric Cards
if not data_df.empty:
    latest_ts = data_df["timestamp"].max()
    latest_subset = data_df[data_df["timestamp"] == latest_ts]
    
    avg_aqi = round(latest_subset["aqi"].mean()) if not latest_subset["aqi"].isna().all() else 0
    avg_pm25 = round(latest_subset["pm2_5"].mean(), 1) if not latest_subset["pm2_5"].isna().all() else 0
    avg_temp = round(latest_subset["temperature"].mean(), 1) if not latest_subset["temperature"].isna().all() else 0
    avg_rh = round(latest_subset["relative_humidity"].mean(), 1) if not latest_subset["relative_humidity"].isna().all() else 0

    col1, col2, col3, col4, col5 = st.columns(5)
    with col1:
        st.metric("Avg AQI Index", f"{avg_aqi}")
    with col2:
        st.metric("Avg PM2.5", f"{avg_pm25} µg/m³")
    with col3:
        st.metric("Temperature", f"{avg_temp} °C")
    with col4:
        st.metric("Humidity", f"{avg_rh} %")
    with col5:
        st.metric("Active Stations", f"{len(stations_df)}")

st.divider()

# Geospatial Overview & Live Status
col_map, col_dist = st.columns([3, 2])

with col_map:
    st.subheader("📍 Station Locations & Air Quality Status")
    latest_readings_query = """
    SELECT DISTINCT ON (m.station_id)
        s.name, s.city, s.latitude, s.longitude,
        m.aqi, m.aqi_category, m.pm2_5, m.timestamp
    FROM monitoring_stations s
    LEFT JOIN environmental_metrics m ON s.station_id = m.station_id
    ORDER BY m.station_id, m.timestamp DESC;
    """
    map_df = query_dataframe(latest_readings_query)
    
    if not map_df.empty:
        fig_map = px.scatter_mapbox(
            map_df,
            lat="latitude",
            lon="longitude",
            hover_name="name",
            hover_data={"city": True, "aqi": True, "aqi_category": True, "pm2_5": True, "latitude": False, "longitude": False},
            color="aqi",
            color_continuous_scale="RdYlGn_r",
            range_color=[0, 200],
            size=[15]*len(map_df),
            zoom=1.2,
            height=380
        )
        fig_map.update_layout(mapbox_style="carto-positron", margin={"r":0,"t":0,"l":0,"b":0})
        st.plotly_chart(fig_map, use_container_width=True)

with col_dist:
    st.subheader("📊 AQI Category Distribution")
    if not data_df.empty and "aqi_category" in data_df.columns:
        cat_counts = data_df["aqi_category"].value_counts().reset_index()
        cat_counts.columns = ["Category", "Count"]
        fig_pie = px.pie(
            cat_counts,
            names="Category",
            values="Count",
            color="Category",
            color_discrete_map={
                "Good": "#00E400",
                "Moderate": "#FFFF00",
                "Unhealthy for Sensitive Groups": "#FF7E00",
                "Unhealthy": "#FF0000",
                "Very Unhealthy": "#8F3F97",
                "Hazardous": "#7E0023",
                "Unknown": "#CCCCCC"
            },
            hole=0.4
        )
        fig_pie.update_layout(margin={"r":0,"t":10,"l":0,"b":10}, height=380)
        st.plotly_chart(fig_pie, use_container_width=True)

# Time Series Trends
st.subheader("📈 Time-Series Trends & Hypertable Aggregations")
if not data_df.empty:
    pollutant_choice = st.selectbox("Select Metric for Trend Analysis", ["aqi", "pm2_5", "pm10", "no2", "so2", "o3", "temperature", "relative_humidity"])
    
    fig_line = px.line(
        data_df,
        x="timestamp",
        y=pollutant_choice,
        color="station_name",
        title=f"Historical {pollutant_choice.upper()} Telemetry over {selected_time_label}",
        labels={"timestamp": "Time (UTC)", pollutant_choice: pollutant_choice.upper()}
    )
    fig_line.update_layout(hovermode="x unified", legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1))
    st.plotly_chart(fig_line, use_container_width=True)
else:
    st.info("No data available for the selected filters yet. The ETL worker is collecting metrics.")

# Raw Data Table Explorer
with st.expander("🔍 Explore Raw Telemetry Data (Latest 100 Rows)"):
    if not data_df.empty:
        st.dataframe(data_df.tail(100), use_container_width=True)
    else:
        st.write("No raw records available.")
