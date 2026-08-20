# 🌍 EcoPulse: Automated Environmental IoT & Time-Series Data Platform

[![CI Tests](https://github.com/lastnight030506/enviro-pulse/actions/workflows/ci.yml/badge.svg)](https://github.com/lastnight030506/enviro-pulse/actions/workflows/ci.yml)
[![Version](https://img.shields.io/badge/version-1.0.0-informational.svg)](VERSION)
[![Docker](https://img.shields.io/badge/Docker-Compose-2496ED?logo=docker&logoColor=white)](https://www.docker.com/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-336791?logo=postgresql&logoColor=white)](https://www.postgresql.org/)
[![TimescaleDB](https://img.shields.io/badge/TimescaleDB-Hypertables-FDB515?logo=timescale&logoColor=black)](https://www.timescale.com/)
[![PostGIS](https://img.shields.io/badge/PostGIS-Spatial-006400?logo=postgis&logoColor=white)](https://postgis.net/)
[![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Streamlit](https://img.shields.io/badge/Streamlit-Dashboard-FF4B4B?logo=streamlit&logoColor=white)](https://streamlit.io/)
[![Architecture](https://img.shields.io/badge/Architecture-ARM64%20%2F%20x86__64-brightgreen)](#)
[![License](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

An end-to-end automated environmental data pipeline, time-series storage, real-time alert system, and geospatial analytical dashboard. Built with multi-architecture Docker images (`linux/arm64` & `linux/amd64`) for seamless deployment across **Oracle Cloud Infrastructure (OCI Always Free VM)**, **AWS**, **GCP**, **DigitalOcean**, **Hetzner**, **Bare Metal Linux**, or **Local Development**.

---

## 🏛 System Architecture

```mermaid
flowchart TD
    subgraph External["External Sources & Sinks"]
        OM["Open-Meteo Air Quality & Weather API"]
        TG["Telegram Bot API (Webhook Alerts)"]
    end

    subgraph Stack["Docker Compose Multi-Container Stack (ARM64 / x86_64)"]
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
├── docker-compose.yml        # Docker Compose configuration (ARM64 & x86_64)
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

```bash
cp .env.example .env
nano .env
```

| Variable | Description | Default | Required |
| :--- | :--- | :--- | :---: |
| `POSTGRES_DB` | Database name | `enviro_db` | Yes |
| `POSTGRES_USER` | Database superuser | `enviro_user` | Yes |
| `POSTGRES_PASSWORD` | Secure password for PostgreSQL | *(Change in production)* | Yes |
| `DB_HOST` | Database host (Docker service name) | `db` | Yes |
| `DB_PORT` | Database port | `5432` | Yes |
| `TELEGRAM_BOT_TOKEN` | Telegram Bot API token (from `@BotFather`) | `your_bot_token` | Optional (Alerts) |
| `TELEGRAM_CHAT_ID` | Target Telegram Chat ID (from `@userinfobot`) | `your_chat_id` | Optional (Alerts) |
| `ALERT_AQI_THRESHOLD`| AQI threshold triggering telegram alert | `100` | Yes |
| `ALERT_PM25_THRESHOLD`| PM2.5 threshold ($\mu\text{g/m}^3$) triggering alert | `35.4` | Yes |
| `DOMAIN_NAME` | Public domain for SSL termination | `enviro.example.com` | For SSL |

---

## 🛠 Deployment Guide

Choose your target hosting environment below:

### Option A: Generic Linux Server (Ubuntu, Debian, CentOS, Rocky Linux, AWS, DigitalOcean, Hetzner)

#### 1. Install Docker & Docker Compose (Official Convenience Script)
```bash
# Download and execute the official Docker installation script
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh

# Enable Docker service and add your user to docker group
sudo systemctl enable --now docker
sudo usermod -aG docker $USER
newgrp docker
```

#### 2. Open Firewall Ports (80 & 443)
- **UFW (Ubuntu/Debian)**:
  ```bash
  sudo ufw allow 80/tcp
  sudo ufw allow 443/tcp
  sudo ufw reload
  ```
- **Firewalld (RHEL/CentOS/Rocky/AlmaLinux)**:
  ```bash
  sudo firewall-cmd --permanent --add-service=http
  sudo firewall-cmd --permanent --add-service=https
  sudo firewall-cmd --reload
  ```

#### 3. Clone and Run
```bash
git clone https://github.com/lastnight030506/enviro-pulse.git
cd enviro-pulse
cp .env.example .env
# Edit .env with your desired DB credentials
docker compose up -d --build
```

---

### Option B: Oracle Cloud Infrastructure (OCI Always Free VM - ARM64 / Ampere A1 or AMD)

#### 1. Configure OCI VCN Ingress Rules (Web Console)
1. Log in to the **Oracle Cloud Console**.
2. Navigate to **Networking > Virtual Cloud Networks > [Your VCN] > Security Lists > Default Security List**.
3. Click **Add Ingress Rules**:
   - **Rule 1 (HTTP)**: Source CIDR `0.0.0.0/0` | IP Protocol `TCP` | Destination Port `80`
   - **Rule 2 (HTTPS)**: Source CIDR `0.0.0.0/0` | IP Protocol `TCP` | Destination Port `443`

#### 2. Open Local Host Firewall on OCI Ubuntu / Oracle Linux Instance
Oracle Cloud Linux images enforce strict OS-level `iptables` rules that block incoming traffic even when VCN ingress rules are set. Run:

```bash
# Allow HTTP/HTTPS traffic through local iptables
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 80 -j ACCEPT
sudo iptables -I INPUT 6 -m state --state NEW -p tcp --dport 443 -j ACCEPT

# Save iptables rules to persist across reboots
# For Ubuntu:
sudo netfilter-persistent save
# For Oracle Linux / RHEL:
# sudo service iptables save
```

#### 3. Install Docker on ARM64 Ubuntu
```bash
sudo apt-get update && sudo apt-get install -y ca-certificates curl gnupg lsb-release
sudo mkdir -p /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu $(lsb_release -cs) stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

sudo apt-get update && sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
sudo usermod -aG docker $USER
newgrp docker
```

#### 4. Launch Stack
```bash
git clone https://github.com/lastnight030506/enviro-pulse.git
cd enviro-pulse
cp .env.example .env
nano .env
docker compose up -d --build
```

---

### Option C: Local Development (Windows / macOS / Linux)

Prerequisites: Install **Docker Desktop** (or Docker Engine + Compose).

```bash
# 1. Clone repository
git clone https://github.com/lastnight030506/enviro-pulse.git
cd enviro-pulse

# 2. Setup environment
cp .env.example .env

# 3. Start stack
docker compose up --build
```
Access the dashboard in your browser at `http://localhost:8501` (or `http://localhost` through Nginx).

---

## 🔒 Production SSL Setup (Let's Encrypt / Certbot)

Once your DNS A/AAAA record points to your server's public IP:

```bash
# 1. Request SSL Certificate via HTTP-01 Webroot challenge
docker run --rm -it \
  -v $(pwd)/certbot/conf:/etc/letsencrypt \
  -v $(pwd)/certbot/www:/var/www/certbot \
  certbot/certbot certonly --webroot --webroot-path=/var/www/certbot \
  -d yourdomain.com

# 2. Uncomment the HTTPS server block in nginx/conf.d/default.conf with your domain name
# 3. Reload Nginx configuration without downtime
docker compose exec nginx nginx -s reload
```

---

## 📋 Operations & Maintenance

### Checking Health & Logs
```bash
# View running status of all containers
docker compose ps

# Tail live logs for the ETL worker
docker compose logs -f etl

# Tail live logs for the Streamlit dashboard
docker compose logs -f dashboard
```

### Inspecting TimescaleDB Data
```bash
# Open interactive PostgreSQL session
docker compose exec db psql -U enviro_user -d enviro_db

# Query total ingested records
SELECT COUNT(*) FROM environmental_metrics;

# Check TimescaleDB hypertable status
SELECT * FROM timescaledb_information.hypertables;
```

### Backing Up the Database
```bash
docker compose exec -T db pg_dump -U enviro_user -d enviro_db -F c > backup_$(date +%Y%m%d_%H%M%S).dump
```

---

## 📊 AQI Calculation Standard

Calculated using US EPA breakpoint linear interpolation:

$$I_p = \frac{I_{Hi} - I_{Lo}}{BP_{Hi} - BP_{Lo}} (C_p - BP_{Lo}) + I_{Lo}$$

| AQI Range | Air Quality Category | Health Concern | Color Code |
| :--- | :--- | :--- | :--- |
| **0 – 50** | Good | Air quality is satisfactory, poses little or no risk. | 🟢 Green |
| **51 – 100** | Moderate | Acceptable air quality; moderate health concern for a very small number of people. | 🟡 Yellow |
| **101 – 150** | Unhealthy for Sensitive Groups | Members of sensitive groups may experience health effects. | 🟠 Orange |
| **151 – 200** | Unhealthy | Everyone may begin to experience health effects. | 🔴 Red |
| **201 – 300** | Very Unhealthy | Health alert: The risk of health effects is increased for everyone. | 🟣 Purple |
| **301 – 500** | Hazardous | Health warning of emergency conditions: everyone is more likely to be affected. | 🟤 Maroon |

---

## 📄 License
This project is open-source under the [MIT License](LICENSE).
