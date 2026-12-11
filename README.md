# Weather Data Pipeline with Python and SQL Server

**Digital Egypt Pioneers Initiative (DEPI) — Data Engineering Track**

A team-based data engineering project that extracts historical hourly weather observations from the Open-Meteo Historical Archive API, transforms them into validated datasets, loads them into Microsoft SQL Server, and exposes daily weather indicators for SQL and notebook-based analytics.

## Architecture

```mermaid
flowchart LR
    A[Open-Meteo Archive API] --> B[Raw JSON files]
    B --> C[Pandas cleaning and deduplication]
    C --> D[weather_staging.csv]
    D --> E[SQL Server: staging_weather]
    E --> F[SQL Server: weather_clean]
    F --> G[SQL Server: daily_summary]
    G --> H[SQL views and Jupyter analytics]
    I[Apache Airflow] -. schedules ETL .-> B
    I -. orchestrates .-> C
    I -. orchestrates .-> E
    J[(PostgreSQL: Airflow metadata)] --- I
```

**SQL Server is the weather data warehouse. PostgreSQL is used only for Airflow metadata in the Docker Compose environment.** Analytics are downstream of ETL and are not a task in the current main DAG.

## Technology stack

| Component | Technology |
|---|---|
| Extraction | Python, Requests, Open-Meteo Historical Archive API |
| Transformation | Pandas |
| Weather warehouse | Microsoft SQL Server 2022 (Express in Compose), T-SQL |
| Database connectivity | SQLAlchemy, pyodbc, Microsoft ODBC Driver 18 |
| Analytics | SQL views, CTEs, window functions, Jupyter, Matplotlib, Seaborn |
| Orchestration | Apache Airflow 2.10.4, LocalExecutor |
| Airflow metadata | PostgreSQL 15 |
| Containerization | Docker Compose |
| Testing | pytest |

## Pipeline stages

### 1. Data extraction

- Retrieves hourly temperature, relative humidity, precipitation, wind speed and weather codes for Cairo, Alexandria, Mansoura, Aswan and Port Said.
- Uses a rolling 30-day historical window with a five-day availability buffer.
- Implements retries, exponential backoff, Retry-After handling, payload validation and independent city processing.
- Archives original API responses in JSON files using atomic writes. No API key is required by the configured extraction endpoint.

### 2. Data cleaning and transformation

- Loads raw JSON snapshots into Pandas and normalizes timestamps to UTC.
- Deduplicates by `(city_key, time)`, retaining the latest extraction snapshot as a whole record and reporting conflicting measurements.
- Flags missing and invalid measurements; optionally interpolates short interior gaps (up to three hours by default) for temperature, humidity and wind speed only.
- Preserves missing precipitation and weather codes rather than imputing them.
- Retains lineage and quality flags in `weather_clean.csv`; produces `weather_staging.csv` for database ingestion, `dedup_conflicts.csv` and `quality_report.json`. Invalid timestamps can produce `quarantined_rows.csv`.

### 3. Database design and ingestion

The database is `WeatherDataWarehouse`. Its schema is defined in `Member_3_Database/sql/01_create_database.sql`, with five cities seeded by `02_seed_cities.sql`. Both scripts are designed to be re-runnable without dropping existing tables.

| Table | Purpose | Key / relationship |
|---|---|---|
| `dbo.cities` | City reference data and coordinates | PK `city_id`; unique `city_key` |
| `dbo.staging_weather` | Incoming CSV snapshot | PK `staging_id`; logical city mapping through `city_key` |
| `dbo.weather_clean` | Historical hourly measurements | FK `city_id`; unique `(city_id, recorded_at)` |
| `dbo.daily_summary` | Daily UTC aggregates | FK `city_id`; unique `(city_id, summary_date)` |
| `dbo.raw_weather` | Schema provision for raw JSON payloads | FK `city_id`; JSON validity check |

The extraction code currently writes raw JSON to disk. The SQL `raw_weather` table exists in the DDL but is not populated by the reviewed main ETL path. Staging has no foreign key or business-key uniqueness constraint in the base schema; an optional hardening script is provided separately.

```mermaid
erDiagram
    cities ||--o{ weather_clean : city_id
    cities ||--o{ daily_summary : city_id
    cities ||--o{ raw_weather : city_id
    cities ||..o{ staging_weather : "logical city_key"
```

The loading modules validate CSV structure, keys, timestamps and measurements before ingestion. The CLI replaces the staging snapshot and then processes it incrementally into the clean history using separate T-SQL UPDATE and INSERT statements (not PostgreSQL ON CONFLICT or SQL Server MERGE).

| Incoming row relative to existing city/hour | Action |
|---|---|
| New key | Insert |
| Identical measurements, including NULL-safe comparisons | Leave unchanged |
| Different measurements with newer extraction timestamp | Update |
| Different measurements with older extraction timestamp | Skip as stale |
| Different measurements with equal extraction timestamp | Report conflict and keep target by default; optional error policy |

Each writing stage uses a transaction and a transaction-scoped SQL Server application lock (`sp_getapplock`). The clean table has foreign keys, uniqueness and measurement CHECK constraints. Indexes support city/time and date lookups. Validation gates stop dependent processing when checks fail.

Daily summaries calculate average/minimum/maximum temperature, average humidity, total precipitation and average wind speed by city and UTC date. Only new or changed summary rows are written. The incremental clean and summary stages are designed to be idempotent; staging itself is a snapshot replacement, not a no-write operation.

See [database documentation](Member_3_Database/README.md), [ERD](Member_3_Database/docs/ERD.md) and [testing notes](Member_3_Database/docs/TESTING.md).

### 4. Analytics

`Member_4_Anallytics/analytics.sql` defines nine SQL Server views covering daily average/min/max temperature, seven-day moving averages, daily precipitation and precipitation statistics, humidity rankings, day-over-day changes, monthly trends and hottest/coldest days. The notebook `weather_analysis.ipynb` provides analysis and visualization using the warehouse. Run analytics separately after populating `daily_summary`.

### 5. Workflow orchestration

The main DAG is `weather_pipeline_dag`, scheduled `@daily`, with catchup disabled, one active run at a time, two retries, a five-minute initial retry delay and exponential backoff capped at 15 minutes. It uses BashOperator tasks and logging callbacks.

```text
extract_weather_data
  -> transform_and_clean_data
  -> load_staging
  -> validate_staging
  -> incremental_load
  -> validate_clean
  -> daily_summary
  -> validate_final
```

Docker Compose defines Airflow webserver, scheduler and initialization services, PostgreSQL for Airflow metadata, SQL Server for weather data and a SQL Server initialization service. A separate example DAG under Member 3 is a handoff artifact, not the main DAG.

## Repository structure

```text
Weather-Data-Pipeline-with-Python-and-SQL/
├── README.md
├── data_contract.md
├── Member 1 — Data Extraction/
│   ├── config.py
│   ├── extract_weather.py
│   ├── raw_data/
│   ├── requirements.txt
│   └── tests/
├── Member 2 — Data Cleaning & Transformation/
│   ├── loader.py, dedup.py, cleaner.py, pipeline.py
│   ├── output/
│   ├── requirements.txt
│   └── tests/
├── Member_3_Database/
│   ├── sql/
│   ├── src/
│   ├── docs/
│   ├── notebooks/
│   ├── airflow/
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   └── tests/
├── Member_4_Anallytics/
│   ├── analytics.sql
│   ├── weather_analysis.ipynb
│   └── requirements.txt
└── Member 5 — Workflow Orchestration/
    ├── DAGs/weather_pipeline_dag.py
    ├── docker-compose.yml
    └── plugins/
```

## Local setup and execution

Prerequisites: Python 3.10+, Git, a reachable SQL Server instance, Microsoft ODBC Driver 18 for SQL Server, and SSMS or sqlcmd. Docker is optional for local execution.

```bash
git clone https://github.com/usefx007/Weather-Data-Pipeline-with-Python-and-SQL.git
cd Weather-Data-Pipeline-with-Python-and-SQL
python -m venv .venv
```

Activate the environment (`.\.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` on Linux/macOS), then install dependencies:

```bash
pip install -r "Member 1 — Data Extraction/requirements.txt"
pip install -r "Member 2 — Data Cleaning & Transformation/requirements.txt"
pip install -r Member_3_Database/requirements.txt
pip install -r Member_4_Anallytics/requirements.txt
```

### Extract and transform

```bash
python "Member 1 — Data Extraction/extract_weather.py"
python "Member 2 — Data Cleaning & Transformation/pipeline.py"
```

### Initialize SQL Server

Run `Member_3_Database/sql/01_create_database.sql` followed by `02_seed_cities.sql` in SSMS, using a login with the necessary setup permissions.

Create `Member_3_Database/.env` locally (the referenced `.env.example` is not included in this snapshot). Example for local Windows authentication:

```dotenv
DB_SERVER=localhost
DB_PORT=1433
DB_NAME=WeatherDataWarehouse
DB_AUTH=windows
DB_DRIVER=ODBC Driver 18 for SQL Server
DB_ENCRYPT=yes
DB_TRUST_SERVER_CERTIFICATE=yes
```

For SQL authentication, use `DB_AUTH=sql` and supply `DB_USER` and `DB_PASSWORD` securely. Do not commit credentials. For shared or production servers, configure a trusted certificate and set `DB_TRUST_SERVER_CERTIFICATE=no`.

### Load and validate

```bash
cd Member_3_Database
python -m src.run_pipeline --stage load-staging --csv "../Member 2 — Data Cleaning & Transformation/output/weather_staging.csv"
python -m src.run_pipeline
cd ..
```

The second command validates staging, loads clean history, validates clean data, builds daily summaries and performs final validation. Individual stages are available through `python -m src.run_pipeline --help`.

### Analyze

Run `Member_4_Anallytics/analytics.sql` against the populated warehouse using SSMS, then launch the notebook:

```bash
cd Member_4_Anallytics
jupyter notebook weather_analysis.ipynb
```

### Airflow and Docker Compose

From `Member 5 — Workflow Orchestration`, review `docker-compose.yml` and run `docker compose up -d` after completing the prerequisites below. The Airflow UI is exposed at `http://localhost:8080`.

**Deployment prerequisites and limitations:** the DAG expects `/opt/project_venv/bin/python`, but the Compose file only mounts the virtual environment volume; it does not provision that environment or install the project dependencies and Microsoft ODBC driver. Prepare these in the Airflow runtime before triggering the DAG. Verify that SQL Server initialization has completed successfully before ETL starts. Replace the bundled development credentials and review startup dependencies before using this setup outside a local demo. The current Compose configuration is not evidence of a verified one-command deployment.

## Data quality and testing

The committed `quality_report.json` records a sample transformation run with 11 JSON files loaded, 7,920 input rows, 4,560 deduplicated rows (912 per city), no conflicting keys and no remaining null measurements. These are sample output statistics, not live database row counts.

Run test suites separately from their respective member folders:

```bash
# Member 1 and Member 2 (run separately in each folder)
python -m pytest -v

# Member_3_Database
pip install -r requirements-dev.txt
python -m pytest -v
```

Member 3's committed testing report records **55 offline tests passed and 19 database integration tests skipped** in a sandbox without SQL Server. Live database integration tests require a configured test warehouse and `RUN_DB_TESTS=1`; follow `Member_3_Database/docs/TESTING.md`. This README review does not certify live SQL Server or Airflow execution.

## Team responsibilities

| Workstream | Deliverables |
|---|---|
| Member 1 — Extraction | API client, configuration, JSON archives, tests |
| Member 2 — Transformation | Cleaning, deduplication, staging CSV, quality report |
| Member 3 — Database Engineering (Yousef Ali) | SQL Server schema, ERD, ingestion, validation, incremental loading and daily summaries |
| Member 4 — Analytics | SQL views and analysis notebook |
| Member 5 — Orchestration | Airflow DAG and Docker Compose |
| Testing and documentation | Integration support, project documentation and presentation |

## Documentation and scope

- `data_contract.md` describes the upstream JSON contract. Its PostgreSQL references and proposed staging DDL are historical and must be reconciled with the implemented SQL Server schema.
- Member 2's README also contains outdated PostgreSQL terminology; the staging CSV is consumed by SQL Server.
- No CI/CD workflow, external SLA alerting, OpenWeatherMap integration or standalone interactive dashboard is established by the reviewed repository files.
- This project is educational work for the DEPI Data Engineering track. No explicit software license file is included in the reviewed snapshot.
