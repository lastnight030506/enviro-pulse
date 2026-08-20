#!/usr/bin/env python3
"""
Automated Environmental Data ETL Pipeline
- Pulls hourly air quality and meteorological metrics from Open-Meteo API
- Computes US EPA standard AQI linear breakpoints
- Evaluates environmental thresholds and triggers Telegram alerts
- Executes idempotent batch upserts to TimescaleDB
"""

import os
import sys
import time
import signal
import logging
from datetime import datetime, timezone
import requests
import psycopg2
from psycopg2.extras import execute_values
import schedule

# Configure Structured Logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] (%(filename)s:%(lineno)d) - %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("EnviroETL")

# Environment Configurations
DB_HOST = os.getenv("DB_HOST", "db")
DB_PORT = int(os.getenv("DB_PORT", 5432))
DB_NAME = os.getenv("POSTGRES_DB", "enviro_db")
DB_USER = os.getenv("POSTGRES_USER", "enviro_user")
DB_PASS = os.getenv("POSTGRES_PASSWORD", "enviro_pass")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
ALERT_AQI_THRESHOLD = int(os.getenv("ALERT_AQI_THRESHOLD", "100"))
ALERT_PM25_THRESHOLD = float(os.getenv("ALERT_PM25_THRESHOLD", "35.4"))

# Graceful termination handling
RUNNING = True

def handle_shutdown(signum, frame):
    global RUNNING
    logger.info(f"Received termination signal ({signum}). Gracefully stopping worker...")
    RUNNING = False

signal.signal(signal.SIGINT, handle_shutdown)
signal.signal(signal.SIGTERM, handle_shutdown)


def get_db_connection():
    """Establish and return a robust PostgreSQL connection."""
    return psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        dbname=DB_NAME,
        user=DB_USER,
        password=DB_PASS,
        connect_timeout=10
    )


# ------------------------------------------------------------------------------
# 1. AQI Standard Linear Breakpoint Calculations (US EPA Standard)
# ------------------------------------------------------------------------------
# Breakpoint tables: (C_low, C_high, I_low, I_high)
PM25_BREAKPOINTS = [
    (0.0, 12.0, 0, 50),
    (12.1, 35.4, 51, 100),
    (35.5, 55.4, 101, 150),
    (55.5, 150.4, 151, 200),
    (150.5, 250.4, 201, 300),
    (250.5, 500.4, 301, 500),
]

PM10_BREAKPOINTS = [
    (0, 54, 0, 50),
    (55, 154, 51, 100),
    (155, 254, 101, 150),
    (255, 354, 151, 200),
    (355, 424, 201, 300),
    (425, 604, 301, 500),
]

def calculate_sub_aqi(concentration, breakpoints):
    """Linear interpolation formula for AQI sub-index."""
    if concentration is None or concentration < 0:
        return None
    
    for c_low, c_high, i_low, i_high in breakpoints:
        if c_low <= concentration <= c_high:
            aqi = ((i_high - i_low) / (c_high - c_low)) * (concentration - c_low) + i_low
            return round(aqi)
    
    # Cap at 500 if above highest benchmark
    if concentration > breakpoints[-1][1]:
        return 500
    return 0

def get_aqi_category(aqi_val):
    """Determine standardized health concern category and color alert."""
    if aqi_val is None:
        return "Unknown"
    if aqi_val <= 50:
        return "Good"
    elif aqi_val <= 100:
        return "Moderate"
    elif aqi_val <= 150:
        return "Unhealthy for Sensitive Groups"
    elif aqi_val <= 200:
        return "Unhealthy"
    elif aqi_val <= 300:
        return "Very Unhealthy"
    else:
        return "Hazardous"

def compute_overall_aqi(pm2_5, pm10):
    """Calculates overall composite AQI and identifies dominant pollutant."""
    sub_pm25 = calculate_sub_aqi(pm2_5, PM25_BREAKPOINTS)
    sub_pm10 = calculate_sub_aqi(pm10, PM10_BREAKPOINTS)

    candidates = []
    if sub_pm25 is not None:
        candidates.append(("PM2.5", sub_pm25))
    if sub_pm10 is not None:
        candidates.append(("PM10", sub_pm10))

    if not candidates:
        return None, "Unknown", None

    dominant_pollutant, max_aqi = max(candidates, key=lambda item: item[1])
    category = get_aqi_category(max_aqi)
    return max_aqi, category, dominant_pollutant


# ------------------------------------------------------------------------------
# 2. Real-Time Alerting (Telegram Webhook)
# ------------------------------------------------------------------------------
def send_telegram_alert(station_name, city, aqi, category, pm2_5, dominant):
    """Send formatted alert to configured Telegram chat."""
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    
    url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
    message = (
        f"🚨 *ENVIRONMENTAL ALERT - HIGH POLLUTION DETECTED* 🚨\n\n"
        f"📍 *Station:* {station_name} ({city})\n"
        f"⚠️ *AQI Index:* `{aqi}` ({category})\n"
        f"🌫 *PM2.5:* `{pm2_5:.1f} µg/m³`\n"
        f"🔬 *Dominant Pollutant:* `{dominant}`\n"
        f"🕒 *Timestamp:* `{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S UTC')}`\n\n"
        f"_Please take necessary precautionary measures._"
    )
    
    try:
        payload = {
            "chat_id": TELEGRAM_CHAT_ID,
            "text": message,
            "parse_mode": "Markdown"
        }
        res = requests.post(url, json=payload, timeout=8)
        if res.status_code == 200:
            logger.info(f"Successfully dispatched alert to Telegram for {station_name}.")
        else:
            logger.warning(f"Telegram API returned status {res.status_code}: {res.text}")
    except Exception as e:
        logger.error(f"Failed to dispatch Telegram alert: {e}")


# ------------------------------------------------------------------------------
# 3. Data Extraction & Fetching from Open-Meteo
# ------------------------------------------------------------------------------
def fetch_station_data(station):
    """Fetch recent hourly air quality and weather data for a monitoring station."""
    station_id, name, city, lat, lon = station
    
    # 1. Fetch Air Quality Metrics
    aq_url = "https://air-quality-api.open-meteo.com/v1/air-quality"
    aq_params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "pm10,pm2_5,carbon_monoxide,nitrogen_dioxide,sulphur_dioxide,ozone",
        "past_days": 1,
        "forecast_days": 1,
        "timezone": "UTC"
    }
    
    # 2. Fetch Meteorological Metrics
    weather_url = "https://api.open-meteo.com/v1/forecast"
    weather_params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "temperature_2m,relative_humidity_2m",
        "past_days": 1,
        "forecast_days": 1,
        "timezone": "UTC"
    }
    
    try:
        aq_res = requests.get(aq_url, params=aq_params, timeout=12).json()
        wx_res = requests.get(weather_url, params=weather_params, timeout=12).json()
        
        aq_hourly = aq_res.get("hourly", {})
        wx_hourly = wx_res.get("hourly", {})
        
        time_series = aq_hourly.get("time", [])
        if not time_series:
            logger.warning(f"No time series data returned for station {station_id}")
            return []
        
        records = []
        latest_record_for_alert = None
        
        for i, time_str in enumerate(time_series):
            # Parse ISO UTC timestamp
            ts = datetime.fromisoformat(time_str).replace(tzinfo=timezone.utc)
            
            pm2_5 = aq_hourly.get("pm2_5", [None])[i]
            pm10 = aq_hourly.get("pm10", [None])[i]
            no2 = aq_hourly.get("nitrogen_dioxide", [None])[i]
            so2 = aq_hourly.get("sulphur_dioxide", [None])[i]
            co = aq_hourly.get("carbon_monoxide", [None])[i]
            o3 = aq_hourly.get("ozone", [None])[i]
            
            temp = wx_hourly.get("temperature_2m", [None])[i] if "temperature_2m" in wx_hourly else None
            humidity = wx_hourly.get("relative_humidity_2m", [None])[i] if "relative_humidity_2m" in wx_hourly else None
            
            aqi_val, aqi_cat, dominant = compute_overall_aqi(pm2_5, pm10)
            
            record = (
                ts,
                station_id,
                pm2_5,
                pm10,
                no2,
                so2,
                co,
                o3,
                temp,
                humidity,
                aqi_val,
                aqi_cat,
                dominant
            )
            records.append(record)
            
            # Save latest non-null record for threshold evaluation
            if aqi_val is not None:
                latest_record_for_alert = (name, city, aqi_val, aqi_cat, pm2_5 or 0.0, dominant)
        
        # Check threshold for real-time alert on latest data point
        if latest_record_for_alert:
            st_name, st_city, cur_aqi, cur_cat, cur_pm25, cur_dom = latest_record_for_alert
            if cur_aqi >= ALERT_AQI_THRESHOLD or cur_pm25 >= ALERT_PM25_THRESHOLD:
                logger.warning(f"Threshold exceeded for {st_name}! AQI: {cur_aqi}, PM2.5: {cur_pm25}")
                send_telegram_alert(st_name, st_city, cur_aqi, cur_cat, cur_pm25, cur_dom)
                
        return records
        
    except Exception as e:
        logger.error(f"Error fetching data for station {station_id} ({name}): {e}")
        return []


# ------------------------------------------------------------------------------
# 4. Storage: Idempotent Batch Upserts
# ------------------------------------------------------------------------------
def store_metrics(conn, records):
    """Performs idempotent bulk upsert into TimescaleDB hypertable."""
    if not records:
        return 0
    
    upsert_query = """
    INSERT INTO environmental_metrics (
        timestamp,
        station_id,
        pm2_5,
        pm10,
        no2,
        so2,
        co,
        o3,
        temperature,
        relative_humidity,
        aqi,
        aqi_category,
        dominant_pollutant
    ) VALUES %s
    ON CONFLICT (timestamp, station_id) 
    DO UPDATE SET
        pm2_5 = EXCLUDED.pm2_5,
        pm10 = EXCLUDED.pm10,
        no2 = EXCLUDED.no2,
        so2 = EXCLUDED.so2,
        co = EXCLUDED.co,
        o3 = EXCLUDED.o3,
        temperature = EXCLUDED.temperature,
        relative_humidity = EXCLUDED.relative_humidity,
        aqi = EXCLUDED.aqi,
        aqi_category = EXCLUDED.aqi_category,
        dominant_pollutant = EXCLUDED.dominant_pollutant,
        ingested_at = CURRENT_TIMESTAMP;
    """
    
    with conn.cursor() as cur:
        execute_values(cur, upsert_query, records, page_size=500)
    conn.commit()
    return len(records)


# ------------------------------------------------------------------------------
# 5. Pipeline Orchestration
# ------------------------------------------------------------------------------
def run_etl_job():
    """Main ETL workflow cycle."""
    logger.info("Starting automated ETL ingestion cycle...")
    start_time = time.time()
    
    try:
        with get_db_connection() as conn:
            # Query active stations from PostGIS metadata table
            with conn.cursor() as cur:
                cur.execute("SELECT station_id, name, city, latitude, longitude FROM monitoring_stations WHERE is_active = TRUE;")
                stations = cur.fetchall()
            
            if not stations:
                logger.warning("No active monitoring stations found in database.")
                return

            total_upserted = 0
            for station in stations:
                logger.info(f"Extracting & processing data for station: {station[1]} ({station[2]})")
                records = fetch_station_data(station)
                count = store_metrics(conn, records)
                total_upserted += count
            
            elapsed = time.time() - start_time
            logger.info(f"ETL Cycle completed successfully. Upserted {total_upserted} records across {len(stations)} stations in {elapsed:.2f}s.")
            
    except Exception as e:
        logger.error(f"ETL Cycle encountered an unexpected error: {e}", exc_info=True)


def main():
    logger.info("Initializing Environmental Data Pipeline Worker...")
    
    # Wait for database readiness
    connected = False
    for attempt in range(1, 11):
        try:
            with get_db_connection() as conn:
                with conn.cursor() as cur:
                    cur.execute("SELECT 1;")
                    connected = True
                    logger.info("Connected to TimescaleDB successfully.")
                    break
        except Exception as err:
            logger.warning(f"Database not ready (attempt {attempt}/10): {err}. Retrying in 5s...")
            time.sleep(5)
            
    if not connected:
        logger.error("Could not connect to database. Exiting.")
        sys.exit(1)

    # Run immediate ingestion on startup
    run_etl_job()

    # Schedule recurring hourly job at minute :05
    schedule.every().hour.at(":05").do(run_etl_job)
    logger.info("Worker scheduled. Running hourly at MM:05. Waiting for next trigger...")

    while RUNNING:
        schedule.run_pending()
        time.sleep(5)

    logger.info("Worker has cleanly exited.")

if __name__ == "__main__":
    main()
