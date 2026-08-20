-- ==============================================================================
-- Environmental Monitoring Platform - Database Initialization
-- Extensions: TimescaleDB (Time-Series) + PostGIS (Geospatial)
-- ==============================================================================

-- 1. Enable Core Extensions
CREATE EXTENSION IF NOT EXISTS timescaledb CASCADE;
CREATE EXTENSION IF NOT EXISTS postgis CASCADE;

-- 2. Monitoring Stations Metadata Table
CREATE TABLE IF NOT EXISTS monitoring_stations (
    station_id VARCHAR(64) PRIMARY KEY,
    name VARCHAR(128) NOT NULL,
    city VARCHAR(64) NOT NULL,
    country VARCHAR(64) NOT NULL,
    latitude DOUBLE PRECISION NOT NULL,
    longitude DOUBLE PRECISION NOT NULL,
    elevation DOUBLE PRECISION DEFAULT 0.0,
    location GEOMETRY(Point, 4326),
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- Trigger/Generated Column to keep PostGIS geometry synced with lat/lon
CREATE OR REPLACE FUNCTION update_station_location()
RETURNS TRIGGER AS $$
BEGIN
    NEW.location = ST_SetSRID(ST_MakePoint(NEW.longitude, NEW.latitude), 4326);
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE TRIGGER trg_station_location
BEFORE INSERT OR UPDATE OF latitude, longitude ON monitoring_stations
FOR EACH ROW
EXECUTE FUNCTION update_station_location();

-- Spatial Index on Station Locations
CREATE INDEX IF NOT EXISTS idx_stations_location 
ON monitoring_stations USING GIST (location);

-- 3. Environmental Time-Series Metrics Table
CREATE TABLE IF NOT EXISTS environmental_metrics (
    timestamp TIMESTAMPTZ NOT NULL,
    station_id VARCHAR(64) NOT NULL REFERENCES monitoring_stations(station_id) ON DELETE CASCADE,
    
    -- Pollutant Concentrations (µg/m³ or standard units)
    pm2_5 DOUBLE PRECISION,
    pm10 DOUBLE PRECISION,
    no2 DOUBLE PRECISION,
    so2 DOUBLE PRECISION,
    co DOUBLE PRECISION,
    o3 DOUBLE PRECISION,
    
    -- Meteorological Variables
    temperature DOUBLE PRECISION,
    relative_humidity DOUBLE PRECISION,
    
    -- Standardized Environmental Indexes
    aqi INT,
    aqi_category VARCHAR(32),
    dominant_pollutant VARCHAR(16),
    
    -- System metadata
    ingested_at TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP,
    
    -- Composite Primary Key required by TimescaleDB (must include partition time column)
    PRIMARY KEY (timestamp, station_id)
);

-- 4. Convert to TimescaleDB Hypertable (Partitioned by timestamp, chunk interval = 7 days)
SELECT create_hypertable(
    'environmental_metrics', 
    by_range('timestamp', INTERVAL '7 days'),
    if_not_exists => TRUE
);

-- 5. High-Frequency Query Indexes
-- Optimize lookup by station and descending timestamp (latest readings & time ranges)
CREATE INDEX IF NOT EXISTS idx_metrics_station_time 
ON environmental_metrics (station_id, timestamp DESC);

-- Optimize queries filtering by AQI severity across stations
CREATE INDEX IF NOT EXISTS idx_metrics_aqi 
ON environmental_metrics (timestamp DESC, aqi) 
WHERE aqi IS NOT NULL;

-- 6. TimescaleDB Data Retention Policy (Keep 1 year of raw data)
SELECT add_retention_policy('environmental_metrics', INTERVAL '365 days', if_not_exists => TRUE);

-- 7. TimescaleDB Continuous Aggregate: Daily Station Summaries
CREATE MATERIALIZED VIEW IF NOT EXISTS daily_station_summary
WITH (timescaledb.continuous) AS
SELECT 
    time_bucket('1 day', timestamp) AS bucket,
    station_id,
    AVG(pm2_5) AS avg_pm2_5,
    MAX(pm2_5) AS max_pm2_5,
    AVG(pm10) AS avg_pm10,
    MAX(pm10) AS max_pm10,
    AVG(temperature) AS avg_temperature,
    AVG(relative_humidity) AS avg_humidity,
    MAX(aqi) AS max_aqi,
    COUNT(*) AS total_measurements
FROM environmental_metrics
GROUP BY bucket, station_id
WITH NO DATA;

-- Continuous Aggregate Refresh Policy
SELECT add_continuous_aggregate_policy(
    'daily_station_summary',
    start_offset => INTERVAL '3 days',
    end_offset => INTERVAL '1 hour',
    schedule_interval => INTERVAL '1 hour',
    if_not_exists => TRUE
);

-- 8. Seed Baseline Monitoring Stations (Geospatial Distribution)
INSERT INTO monitoring_stations (station_id, name, city, country, latitude, longitude)
VALUES 
    ('ST_BKK_01', 'Bangkok Central Air Hub', 'Bangkok', 'Thailand', 13.7563, 100.5018),
    ('ST_TYO_01', 'Tokyo Shinjuku Station', 'Tokyo', 'Japan', 35.6895, 139.6917),
    ('ST_LON_01', 'London Westminster Center', 'London', 'United Kingdom', 51.5074, -0.1278),
    ('ST_NYC_01', 'New York Manhattan Hub', 'New York', 'United States', 40.7128, -74.0060),
    ('ST_PAR_01', 'Paris Centre Châtelet', 'Paris', 'France', 48.8566, 2.3522),
    ('ST_SIN_01', 'Singapore Marina Bay', 'Singapore', 'Singapore', 1.2838, 103.8591)
ON CONFLICT (station_id) DO NOTHING;
