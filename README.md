# Weather Data Pipeline with Python, SQL Server & Interactive Analytics Dashboard

**Digital Egypt Pioneers Initiative (DEPI) — Data Engineering Track**

An end-to-end automated data engineering project that extracts historical hourly weather observations from the Open-Meteo Historical Archive API for **10 international cities across 6 countries** (Egypt, Saudi Arabia, United Arab Emirates, Japan, United States, and Germany), transforms and validates them into clean datasets, loads them incrementally into Microsoft SQL Server, orchestrates daily execution with Apache Airflow, and serves an interactive **Global Weather Analytics Dashboard** powered by Streamlit and Plotly.

## Architecture

```mermaid
flowchart LR
    A[Open-Meteo Archive API] --> B[Raw JSON files]
    B --> C[Pandas cleaning & deduplication]
    C --> D[weather_staging.csv]
    D --> E[SQL Server: dbo.staging_weather]
    E --> F[SQL Server: dbo.weather_clean]
    F --> G[SQL Server: dbo.daily_summary]
    F --> K[Streamlit Dashboard :8501]
    G --> K
    G --> H[SQL views & Jupyter analytics]
    I[Apache Airflow :8080] -. schedules ETL .-> B
    I -. orchestrates .-> C
    I -. orchestrates .-> E
    I -. REST API status .-> K
    J[(PostgreSQL 15: Airflow metadata only)] --- I
```

- **SQL Server (`WeatherDataWarehouse`)** is the sole weather data warehouse and the exclusive data source for the Streamlit dashboard.
- **PostgreSQL 15** is used strictly for Apache Airflow metadata and is never queried by the dashboard.
- The dashboard displays the latest available **historical** weather observations loaded by the pipeline (Open-Meteo's archive API applies a 5-day ERA5 availability buffer), not live real-time weather.

## Technology stack

| Component | Technology |
|---|---|
| Extraction | Python 3.11, Requests, Open-Meteo Historical Archive API |
| Transformation | Pandas |
| Weather warehouse | Microsoft SQL Server 2022 (Express in Compose), T-SQL |
| Database connectivity | SQLAlchemy 2.x, pyodbc, Microsoft ODBC Driver 18 for SQL Server |
| Interactive dashboard | Streamlit, Plotly, Pandas (dedicated containerized service) |
| SQL & notebook analytics | SQL Server views, CTEs, window functions, Jupyter, Matplotlib, Seaborn |
| Orchestration | Apache Airflow 2.10.4, LocalExecutor |
| Airflow metadata | PostgreSQL 15 |
| Containerization | Docker and Docker Compose |
| Testing | pytest |

## Interactive Dashboard Features

The **Global Weather Analytics Dashboard** (`http://localhost:8501`) is organized into five interactive pages backed by parameterized SQL Server queries and configurable caching:

1. **Overview (`app.py`)**: Dynamic KPI cards (monitored cities, hourly record count, average/min/max temperature, average humidity, total precipitation, average wind speed), separate extraction vs. observation freshness badges, warehouse date coverage, interactive daily/hourly temperature trend, selectable city comparison bar chart, and an Egypt Weather Conditions Map using verified coordinates.
2. **City Analysis (`pages/1_City_Analysis.py`)**: Single-city meteorological deep dive with daily min/avg/max temperature bands + 7-day moving average, hourly temperature/humidity/wind speed trends, daily precipitation bars, Date × Hour-of-Day temperature heatmap, temperature distribution histogram with marginal box plot, and full descriptive statistics.
3. **City Comparison (`pages/2_City_Comparison.py`)**: Side-by-side multi-city benchmarking across average temperature, humidity, precipitation, and wind speed, interactive multi-city time-series tabs (Daily or Hourly), and a comparative statistics table.
4. **Data Pipeline Monitoring (`pages/3_Pipeline_Monitoring.py`)**: Live SQL Server connectivity & latency check, distinct **Extraction Freshness** (`MAX(extracted_at)`) vs. **Observation Freshness** (`MAX(recorded_at)`), records-per-city chart, per-city date coverage & daily summary counts, missing-value audit across all five weather columns, duplicate-key checks, verified Airflow REST API v1 DAG/task status (never fabricated when unreachable), and a direct link to the Airflow Web UI.
5. **Data Explorer (`pages/4_Data_Explorer.py`)**: Server-side SQL-paginated weather table (`OFFSET ... FETCH NEXT`), city/date filters, column selection, sort toggle, timezone display toggle (`UTC` / `Africa/Cairo`), and filtered CSV export.

### Global Sidebar Controls & Data Refresh Behavior

- **Cascading Country & City multi-selects** and **UTC date range picker** initialized dynamically from actual min/max dates in SQL Server.
- **Granularity toggle** (`Daily` / `Hourly`) and **Display Timezone** (`UTC`, `Africa/Cairo`, `Asia/Riyadh`, `Asia/Dubai`, `Asia/Tokyo`, `America/Chicago`, `Europe/Berlin`).
- **Minimalist Black Default + Light Mode Toggle** with persistent preference and WCAG 2.2 AA contrast.
- **Automatic & Manual Updates**: Airflow schedules `weather_pipeline_dag` `@daily`. After a DAG run commits new data to SQL Server, the dashboard picks it up automatically once the Streamlit cache expires (`DASHBOARD_CACHE_TTL_SECONDS`, default `300` seconds) or immediately when clicking **Refresh Data** in the sidebar. Streamlit never runs a duplicate extraction pipeline.

## Quick Start (One-Command Docker Deployment)

Requires Docker Engine/Desktop with Compose v2, Linux x86-64 container support, Internet access, and at least 8 GB allocated RAM recommended. No manual Python package installation is required on Windows.

1. Copy `.env.example` to `.env` in the repository root:
   ```bash
   # Bash / Linux / macOS
   cp .env.example .env

   # PowerShell (Windows)
   Copy-Item .env.example .env
   ```
2. Edit `.env` and set strong, unique passwords for:
   - `DB_PASSWORD` (SQL Server `sa` password: >= 8 chars, at least 3 character classes)
   - `POSTGRES_PASSWORD` (Airflow metadata DB)
   - `AIRFLOW_ADMIN_PASSWORD` (Airflow Web UI & REST API)
   - `DASHBOARD_DB_PASSWORD` *(recommended)*: enables the dedicated read-only `weather_dashboard_ro` (`db_datareader`) account created automatically by `mssql-init`. Leave empty to fall back to `DB_USER`/`DB_PASSWORD` locally.
3. Validate and start the entire stack:
   ```bash
   docker compose config --quiet
   docker compose up --build -d
   docker compose ps -a
   ```

### Service Access URLs

| Service | Address | Notes |
|---|---|---|
| **Global Weather Analytics Dashboard** | <http://localhost:8501> | Bound to `127.0.0.1` (`DASHBOARD_PORT`) |
| **Apache Airflow Web UI** | <http://localhost:8080> | Log in with `AIRFLOW_ADMIN_USERNAME` / `AIRFLOW_ADMIN_PASSWORD` |
| **SQL Server (from Windows/Host)** | `127.0.0.1,1434` | Internal container port is `1433` (`DB_SERVER=mssql`, `DB_PORT=1433`) |

`mssql-init` and `airflow-init` exit cleanly with code `0`; `postgres`, `mssql`, `airflow-webserver`, `airflow-scheduler`, and `dashboard` remain running and healthy.

## Repository Structure

```text
├── compose.yaml                         # Multi-service Docker Compose stack (Airflow, Postgres, MSSQL, Dashboard)
├── Dockerfile                           # Airflow 2.10.4 + isolated ETL venv + ODBC Driver 18
├── .env.example                         # Documented environment variable template (never commit .env)
├── dashboard/                           # Interactive Streamlit Weather Analytics Dashboard
│   ├── app.py                           # Page 1: Overview
│   ├── pages/
│   │   ├── 1_City_Analysis.py           # Page 2: Single-city deep dive
│   │   ├── 2_City_Comparison.py         # Page 3: Multi-city comparison
│   │   ├── 3_Pipeline_Monitoring.py     # Page 4: Freshness, data quality & Airflow API status
│   │   └── 4_Data_Explorer.py           # Page 5: Paginated explorer & CSV export
│   ├── components/
│   │   ├── filters.py                   # Global sidebar filters, reset & cache refresh
│   │   ├── charts.py                    # Plotly weather visualizations & Egypt map
│   │   └── metrics.py                   # KPI cards, freshness badges, WMO codes & timezone formatting
│   ├── services/
│   │   ├── database.py                  # Pooled SQLAlchemy + pyodbc connection & error sanitization
│   │   ├── queries.py                   # Parameterized SQL queries (no SELECT *) & TTL caching
│   │   └── airflow_client.py            # Verified Airflow REST API v1 client
│   ├── assets/styles.css                # Custom modern BI styling
│   ├── .streamlit/config.toml           # Theme & server configuration
│   ├── tests/test_dashboard.py          # Automated unit & SQLite-backed integration tests
│   ├── requirements.txt                 # Dashboard Python dependencies
│   └── Dockerfile                       # Dedicated python:3.11-slim-bookworm + ODBC Driver 18 image
├── extraction/                          # Open-Meteo API client, verified city coordinates & tests
├── transformation/                      # Cleaning, deduplication, staging CSV & tests
├── database/                            # SQL Server DDL, coordinate backfill, read-only user SQL, loader & tests
├── analytics/                           # 9 SQL Server analytical views & Jupyter notebook
├── orchestration/                       # Airflow DAG, batch adapter, metadata_url.py, init scripts & tests
├── data/raw/                            # Sample raw JSON snapshots
└── docs/                                # Data contract, ERD, audit & testing reports
```

## Pipeline Stages & Warehouse Schema

1. **Extraction (`extraction/`)**: Fetches hourly `temperature_2m`, `relative_humidity_2m`, `precipitation`, `wind_speed_10m`, and `weather_code` for **10 cities across 6 countries** — Cairo, Alexandria, Mansoura, Aswan, Port Said (Egypt), Makkah (Saudi Arabia), Dubai (United Arab Emirates), Tokyo (Japan), Houston, Texas (United States), and Berlin (Germany) — over a rolling 30-day archive window (~7,200 hourly rows) with a 5-day availability buffer. Raw JSON snapshots are saved under `data/raw/`.
2. **Transformation (`transformation/`)**: Normalizes timestamps to UTC, deduplicates by `(city_key, time)`, validates/interpolates short interior gaps (<= 3 hours) for temperature/humidity/wind speed, preserves missing precipitation/weather codes, and outputs `weather_staging.csv`.
3. **Warehouse (`database/`)**: `WeatherDataWarehouse` contains `dbo.cities`, `dbo.staging_weather`, `dbo.weather_clean`, `dbo.daily_summary`, and `dbo.raw_weather` (schema provision; raw JSON currently lives on disk in `data/raw/`).
   - `01_create_database.sql` and `02_seed_cities.sql` are non-destructive and idempotent.
   - `01_create_database.sql` also idempotently adds `country NVARCHAR(100) NULL` and index `IX_cities_country` to `dbo.cities` on existing databases without dropping or deleting data.
   - `03_backfill_city_coordinates.sql` safely populates `NULL` country, latitude, and longitude values in `dbo.cities` for all 10 cities using the verified values from `extraction/config.py`.
   - `04_create_dashboard_readonly_user.sql` idempotently provisions a `db_datareader`-only SQL login/user for the dashboard when `DASHBOARD_DB_PASSWORD` is configured.
4. **Analytics (`analytics/`)**: Defines 9 SQL Server views (`vw_daily_avg_temperature`, `vw_temperature_moving_avg_7d`, `vw_precipitation_statistics`, `vw_humidity_analysis`, etc.) and a Jupyter analysis notebook.
5. **Orchestration (`orchestration/`)**: `weather_pipeline_dag` runs 8 sequential tasks (`extract_weather_data` → `transform_and_clean_data` → `load_staging` → `validate_staging` → `incremental_load` → `validate_clean` → `daily_summary` → `validate_final`) daily in UTC.

## Environment Configuration

Key variables in `.env` (see `.env.example` for full documentation):

| Variable | Default | Purpose |
|---|---|---|
| `DB_PORT` / `MSSQL_PORT` | `1433` / `1434` | Internal Docker SQL Server port (`1433`) vs. Windows host port (`1434`) |
| `DB_NAME` | `WeatherDataWarehouse` | SQL Server data warehouse name |
| `DASHBOARD_PORT` | `8501` | Localhost port for Streamlit dashboard (`127.0.0.1:8501`) |
| `DASHBOARD_CACHE_TTL_SECONDS` | `300` | Streamlit query cache expiration in seconds |
| `DASHBOARD_DB_USER` / `DASHBOARD_DB_PASSWORD` | `weather_dashboard_ro` / *(empty)* | Optional dedicated `db_datareader` account for the dashboard |
| `AIRFLOW_PORT` | `8080` | Localhost port for Airflow Web UI (`127.0.0.1:8080`) |

## Security Considerations

- **Never commit `.env` files** or real credentials (`.gitignore` and `.dockerignore` exclude `.env` and `.env.*`).
- All published host ports (`8080`, `8501`, `1434`) are bound strictly to `127.0.0.1` for local development.
- The dashboard enforces **read-only intent** (`ApplicationIntent=ReadOnly`), uses parameterized SQLAlchemy queries with explicit column whitelists (zero `SELECT *`), sanitizes all error messages so passwords/connection strings are never displayed in the UI, and supports a dedicated `db_datareader` SQL Server login.
- All database setup scripts are strictly non-destructive (no `DROP`, `TRUNCATE`, or `DELETE`).

## Testing Instructions

Run each module's automated offline test suite using `pytest`:

```bash
# Extraction tests
(cd extraction && python -m pytest -v)

# Transformation tests
(cd transformation && python -m pytest -v)

# Database offline tests (ensure no live .env overrides defaults when testing config defaults)
(cd database && python -m pytest -v)

# Orchestration tests
(cd orchestration && python -m pytest -v)

# Dashboard tests (SQL static checks, KPI math, empty states, charts, Airflow client, Compose checks)
(cd dashboard && python -m pytest -v)
```

Live SQL Server integration tests require a running test warehouse and `RUN_DB_TESTS=1` (see `docs/TESTING.md`).

## Troubleshooting

- **Dashboard shows "Unable to connect to SQL Server"**: Check `docker compose ps` to verify `mssql` is `healthy` and `mssql-init` exited with `0`. Check logs with `docker compose logs dashboard mssql-init`.
- **Map says coordinates came from verified config fallback**: Run `docker compose up mssql-init` (or execute `database/sql/03_backfill_city_coordinates.sql`) to persist the verified coordinates into `dbo.cities`.
- **Airflow REST API status shows unavailable on Pipeline Monitoring**: Verify `airflow-webserver` is healthy (`docker compose ps`) and `AIRFLOW_ADMIN_USERNAME`/`AIRFLOW_ADMIN_PASSWORD` in `.env` match the initialized Airflow user.
- **Dashboard does not show data immediately after a manual DAG run**: Click **Refresh Data** in the dashboard sidebar to clear the cache immediately without waiting for `DASHBOARD_CACHE_TTL_SECONDS`.
- **Port conflict on 1434, 8080, or 8501**: Adjust `MSSQL_PORT`, `AIRFLOW_PORT`, or `DASHBOARD_PORT` in `.env` and re-run `docker compose up -d`.

## Team Responsibilities

| Workstream | Deliverables |
|---|---|
| Member 1 — Extraction | API client, configuration, JSON archives, tests |
| Member 2 — Transformation | Cleaning, deduplication, staging CSV, quality report |
| Member 3 — Database Engineering (Yousef Ali) | SQL Server schema, ERD, ingestion, validation, incremental loading & daily summaries |
| Member 4 — Analytics | SQL views, Jupyter analysis notebook & interactive dashboard |
| Member 5 — Orchestration | Airflow DAG, Docker Compose & containerization |
| Testing & Documentation | Integration verification, project documentation & presentation |
