# Docker and automated Airflow operations

The root `compose.yaml` defines SQL Server 2022 Express (weather warehouse), PostgreSQL 15 (Airflow metadata only), SQL Server initializer, Airflow initializer, webserver and scheduler (LocalExecutor). The custom image retains Airflow 2.10.4 and uses Python 3.11 for an isolated ETL virtual environment. This is a local educational stack, not a hardened production deployment.

## Start from repository root

Copy `.env.example` to `.env` and fill the three passwords as described in the [root README](../README.md). No host Python, SQL Server, Airflow or ODBC installation is required. Docker Compose v2 and an Internet-connected Linux x86-64 Docker host are required. On Apple Silicon / ARM, use a supported x86-64 host; SQL Server container execution under emulation is not a supported target. Default ports are bound to loopback; change `AIRFLOW_PORT` or `MSSQL_PORT` in `.env` if needed.

```bash
docker compose config --quiet
docker compose up -d --build
docker compose ps -a
docker compose logs mssql-init airflow-init
```

Both init services must exit with status 0. Check scheduler and webserver health; open http://localhost:8080 (or configured port). `weather_pipeline_dag` is created unpaused, with a daily UTC schedule, two retries per task and `max_active_runs=1`. For an existing paused DAG, toggle it on or use the unpause command below. Airflow initializes its metadata schema and creates the admin only when missing; it does not reset an existing admin's password. The SQL initializer uses `sqlcmd -b` and stops on SQL errors, creates the schema and cities and applies analytics views. Start dependencies gate the scheduler on successful initialization.

```bash
docker compose exec airflow-scheduler airflow dags list-import-errors
docker compose exec airflow-scheduler airflow dags unpause weather_pipeline_dag
docker compose exec airflow-scheduler airflow dags list-runs -d weather_pipeline_dag
```

### Manual demo / runtime acceptance

1. Check for an already active scheduled run. If none, trigger one in Airflow or run:

```bash
docker compose exec airflow-scheduler airflow dags trigger weather_pipeline_dag
```

2. Confirm all eight tasks are successful in the Airflow Grid. Inspect extraction logs for all five cities and the requested dates; inspect `incremental_load` and `validate_final` logs for counts and success.
3. Check database connectivity and counts (commands use environment credentials internally):

```bash
docker compose exec airflow-scheduler /opt/project_venv/bin/python -c "import sys; sys.path.insert(0,'/opt/project/database'); from src.database import test_connection; print(test_connection())"
docker compose exec airflow-scheduler /opt/project_venv/bin/python -c "import sys; sys.path.insert(0,'/opt/project/database'); from src.database import get_engine; from sqlalchemy import text; c=get_engine().connect(); print(c.execute(text('SELECT COUNT(*) AS n, MAX(recorded_at) AS latest FROM dbo.weather_clean')).one()); print(c.execute(text('SELECT COUNT(*) FROM dbo.daily_summary')).scalar()); c.close()"
```

On a successful complete first 30-day window, expect up to 3,600 distinct hourly city records and 150 daily summaries. These are expectations, not measured live counts. Re-trigger after completion; compare row counts, newest observation and inserted/updated/unchanged counts. No duplicate city/hour keys should appear. Validate that SQL analytics views exist and return rows. Check the next scheduled run in Airflow (UTC).

### Storage and reliability

- SQL Server and PostgreSQL use named volumes; Airflow logs persist in `airflow_logs`.
- `weather_data` contains `/opt/project/data/runs/<hash-of-run-id>/attempt-*/raw` and separate processed attempt directories. The original included sample snapshots are not automatically loaded by Docker. A failed attempt is archived but has no success manifest. Each transform reads only a selected successful current attempt; load-staging refuses missing or mismatched manifests.
- Extraction uses the Airflow data interval end as the date reference, so retries use the same dates. The existing rolling 30-day window and five-day availability buffer are unchanged. This is automated batch historical ingestion, not live weather streaming. Downtime beyond the rolling window may leave gaps; backfill missing historical periods separately. `catchup=False` does not recover all missed scheduled intervals.
- A single Airflow run at a time avoids competing staging writes. Do not run standalone database loaders concurrently with the DAG; its database locks are stage-scoped. Raw/processed archives grow over time; plan retention and backups before continuous deployment.

```bash
docker compose logs -f airflow-scheduler
docker compose exec airflow-scheduler ls /opt/project/data/runs
docker compose stop
docker compose up -d
docker compose down
```

`down` preserves named volumes. **Do not use `down -v` unless you intend to delete the warehouse, metadata, logs and archived batches.** Rebuild after code changes: `docker compose up -d --build`. Existing SQL Server / PostgreSQL passwords are not changed by editing `.env` once their volumes have initialized. Rotate credentials inside the database or use a fresh local stack. The new project name is `weather-pipeline`; older Compose volumes from `orchestration` are not automatically migrated. Back up or deliberately migrate existing data before switching. If Docker Desktop cannot bind the SQL setup files, check file-sharing permissions. If init fails, examine init logs, fix the cause, then rerun `docker compose up -d --build`.

For production, upgrade maintained component versions after testing, use a least-privilege ETL login, real certificates, secret management, network controls, backups, retention, alerting and monitoring. The local demo uses `sa`, local trust of SQL Server's certificate and an optional default webserver key.

## Verification status

Offline tests and static checks were executed; no Docker daemon/CLI, running SQL Server, or real Airflow deployment was available in the authoring sandbox. The image build, actual Compose interpolation, Airflow DAG import, external API and end-to-end live database execution still need to be tested on a Docker host. See [upgrade report](../docs/DOCKER_AUTOMATION_UPGRADE.md).
