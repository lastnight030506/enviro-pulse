# 🌍 EcoPulse: Automated Environmental IoT & Time-Series Data Platform

[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-336791?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![TimescaleDB](https://img.shields.io/badge/TimescaleDB-Hypertables-FDB515?logo=timescale&logoColor=black)](https://www.timescale.com/)
[![PostGIS](https://img.shields.io/badge/PostGIS-Spatial-006400?logo=postgis&logoColor=white)](https://postgis.net/)
[![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-Dashboard-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io/)
[![Architecture](https://img.shields.io/badge/Architecture-ARM64%20%2F%20x86__64-brightgreen)](#)
[![License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

An end-to-end automated environmental data pipeline, time-series storage, real-time alert system, and geospatial analytical dashboard designed for self-hosting on **Oracle Cloud Infrastructure (OCI) Always Free VM (Ubuntu ARM64 / Ampere A1)** or standard Linux x86_64 servers.

---

## 🏛 System Architecture

```mermaid
flowchart TD
    subgraph External["External Sources & Sinks"]
        OM["Open-Meteo Air Quality & Weather API"]
        TG["Telegram Bot API (Webhook Alerts)"]
    end

    subgraph Stack["Docker Compose Multi-Container Stack (ARM64)"]
        subgraph Ingress["Reverse Proxy (Port 80/443)"]
            NGINX["Nginx (SSL Termination + WebSockets)"]
        end

        subgraph Core["Services"]
            ETL["Python ETL Worker (Hourly Schedule)"]
            DASH["Streamlit Dashboard (Port 8501)"]
            DB[("TimescaleDB 16 + PostGIS
            • Hypertables (7-day Chunks)
            • Spatial GIST Index
            • Composite B-Tree Indexes
            • Continuous Aggregates")]
        end
    end

    OM -->|Hourly Poll (REST/JSON)| ETL
    ETL -->|AQI Calculation & Idempotent Upsert| DB
    ETL -->|Threshold Exceeded| TG
    DB <-->|Telemetry Query & Aggregations| DASH
    NGINX <-->|Proxy Pass + WS Stream| DASH
    Client(("Web Client / Browser")) <-->|HTTPS| NGINX
```

---

## 🚀 Key Features

1. **Automated ETL Pipeline (`etl/pipeline.py`)**:
   - Hourly telemetry extraction from Open-Meteo Air Quality & Weather APIs (PM2.5, PM10, NO2, SO2, CO, O3, Temperature, Relative Humidity).
   - Standard US EPA linear breakpoint calculation for individual and composite Air Quality Index (AQI).
   - Idempotent upserts (`ON CONFLICT (timestamp, station_id) DO UPDATE`) to prevent duplicate records and enable safe backfills.
   - Real-time Telegram alerting webhook upon safety threshold breaches.

2. **Time-Series & Spatial Database (`database/init.sql`)**:
   - **PostgreSQL 16 + TimescaleDB + PostGIS** (`timescale/timescaledb-ha:pg16` native multi-arch).
   - Hypertables partitioned into 7-day chunks for fast querying and compressed historical storage.
   - Spatial indexing (`GIST`) over `GEOMETRY(Point, 4326)` for station coordinates.
   - Composite B-tree indexing (`station_id, timestamp DESC`) for sub-millisecond queries.
   - Automated 365-day retention policy and continuous aggregate materialization for daily summaries.

3. **Interactive Analytical Dashboard (`dashboard/app.py`)**:
   - Live KPI cards for AQI, particulate concentrations, temperature, and humidity.
   - Interactive OpenStreetMap/Carto spatial map colored by AQI severity.
   - Dynamic time-series trend visualizer with station and pollutant selectors.
   - Raw telemetry inspector with pagination.

4. **Production Edge & Security (`nginx/`)**:
   - Nginx reverse proxy with native WebSocket forwarding (`Upgrade`/`Connection`) for Streamlit live sessions.
   - Ready-to-use Let's Encrypt / Certbot SSL certificate paths.

---

## 📂 Project Structure

```text
├── .env.example              # Sample environment configuration template
├── .gitignore                # Git exclusions (credentials, caches, certs)
├── docker-compose.yml        # Docker Compose configuration (ARM64-ready)
├── README.md                 # Project and operations documentation
├── certbot/                  # Volume mounts for Let's Encrypt certificates
│   ├── conf/
│   └── www/
├── database/
│   └── init.sql              # PostGIS, TimescaleDB schema, indexes, and seeds
├── etl/
│   ├── Dockerfile            # Multi-arch lightweight Python container
│   ├── requirements.txt      # ETL dependencies (psycopg2, requests, schedule)
│   └── pipeline.py           # Ingestion, AQI calculations, alerts, and upserts
├── dashboard/
│   ├── Dockerfile            # Streamlit dashboard container
│   ├── requirements.txt      # Dashboard dependencies (streamlit, plotly, pandas)
│   └── app.py                # Dashboard application source
└── nginx/
    ├── nginx.conf            # Main Nginx process configuration
    └── conf.d/
        └── default.conf      # HTTP/HTTPS reverse proxy configuration
```

---

## ⚙️ Environment Variables (`.env`)

Copy `.env.example` to `.env` and configure your credentials:

| Variable | Description | Default |
| :--- | :--- | :--- |
| `POSTGRES_DB` | Database name | `enviro_db` |
| `POSTGRES_USER` | Database superuser | `enviro_user` |
| `POSTGRES_PASSWORD` | Secure password for PostgreSQL | `enviro_pass` |
| `DB_HOST` | Database host (Docker service name) | `db` |
| `DB_PORT` | Database port | `5432` |
| `TELEGRAM_BOT_TOKEN` | Telegram Bot API token (from `@BotFather`) | `None` |
| `TELEGRAM_CHAT_ID` | Target Telegram Chat ID (from `@userinfobot`) | `None` |
| `ALERT_AQI_THRESHOLD`| AQI threshold triggering telegram alert | `100` |
| `ALERT_PM25_THRESHOLD`| PM2.5 threshold ($\mu\text{g/m}^3$) triggering alert | `35.4` |
| `DOMAIN_NAME` | Public domain for SSL termination | `enviro.example.com` |

---

## 🛠 Deployment Guide (OCI Always Free ARM64 Ubuntu VM)

### 1. Ingress & Firewall Configuration

In the **Oracle Cloud Console**:
1. Navigate to **Networking > Virtual Cloud Networks > [Your VCN] > Security Lists**.
2. Add Ingress Rules:
   - Source: `0.0.0.0/0` | Protocol: `TCP` | Destination Port: `80` (HTTP)
   - Source: `0.0.0.0/0` | Protocol: `TCP` | Destination Port: `443` (HTTPS)

On the **Ubuntu Server Terminal**:
```bash
# Allow HTTP/HTTPS traffic through local iptables
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT
sudo netfilter-persistent save
```

### 2. Install Docker & Compose (ARM64 Native)
```bash
# Install Docker and Compose plugin
sudo apt-get update && sudo apt-get install -y ca-certificates curl gnupg lsb-release
sudo mkdir -p /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu $(lsb_release -cs) stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

sudo apt-get update && sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
sudo usermod -aG docker $USER
# Apply group changes:
newgrp docker
```

### 3. Deploy Stack
```bash
# 1. Clone repository
git clone https://github.com/lastnight030506/enviro-pulse.git
cd enviro-pulse

# 2. Set up environment
cp .env.example .env
nano .env

# 3. Launch stack
docker compose up -d --build
```

### 4. Verification & Inspection
```bash
# Check container status
docker compose ps

# Inspect real-time ETL ingestion logs
docker compose logs -f etl

# Verify TimescaleDB hypertable data
docker compose exec db psql -U enviro_user -d enviro_db -c "SELECT COUNT(*) FROM environmental_metrics;"
```

### 5. Production SSL Certificate (Let's Encrypt)
```bash
# Issue SSL certificate
docker run --rm -it \
  -v $(pwd)/certbot/conf:/etc/letsencrypt \
  -v $(pwd)/certbot/www:/var/www/certbot \
  certbot/certbot certonly --webroot --webroot-path=/var/www/certbot \
  -d yourdomain.com

# Uncomment HTTPS block in nginx/conf.d/default.conf, then reload Nginx:
docker compose exec nginx nginx -s reload
```

---

## 📊 AQI Calculation Standard

Calculated using US EPA breakpoint linear interpolation:

$$I_p = \frac{I_{Hi} - I_{Lo}}{BP_{Hi} - BP_{Lo}} (C_p - BP_{Lo}) + I_{Lo}$$

| AQI Range | Air Quality Category | Color Code |
| :--- | :--- | :--- |
| **0 – 50** | Good | 🟢 Green |
| **51 – 100** | Moderate | 🟡 Yellow |
| **101 – 150** | Unhealthy for Sensitive Groups | 🟠 Orange |
| **151 – 200** | Unhealthy | 🔴 Red |
| **201 – 300** | Very Unhealthy | 🟣 Purple |
| **301 – 500** | Hazardous | 🟤 Maroon |

---

## 📄 License
This project is open-source under the [MIT License](LICENSE).
