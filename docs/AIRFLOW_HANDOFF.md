# Airflow handoff (Member 3 -> Member 5)

**Status: designed, NOT tested.** No Airflow execution has happened. The orchestration DAG compiles (`py_compile`) but has not been parsed or run by Airflow.

## Recommended interface: one command per task

```
cd /opt/project/database && python -m src.run_pipeline --stage <stage> [options]
```

| Task order | `--stage` | Needs | Retry-safe? |
|---|---|---|---|
| 1 | `load-staging --csv <path>` | CSV from upstream | Yes - replaces the staging snapshot in one transaction |
| 2 | `validate-staging` | staging filled | Yes (read-only) |
| 3 | `incremental-load` | validate-staging OK | Yes - re-run inserts/updates/rewrites nothing |
| 4 | `validate-clean` | incremental-load OK | Yes (read-only) |
| 5 | `daily-summary` | validate-clean OK | Yes - writes only changed days |
| 6 | `validate` | daily-summary OK | Yes (read-only) |

`--stage all` runs 2-6 in one task. Options: `--conflict-policy skip|error`, `--since-date YYYY-MM-DD` (daily-summary/all), `--assume-utc` and `--keep-staging` (load-staging).

**Output contract:** exactly one JSON object on the last stdout line (`status: success|failed`, per-stage counts); logs go to stderr. With `BashOperator(do_xcom_push=True)` the last line becomes the XCom.

**Exit codes:** `0` success - `1` unexpected error (retry) - `2` data/validation error (retrying will not help; fix data) - `3` another run holds the pipeline lock (retry later).

The orchestration DAG is `orchestration/dags/weather_pipeline_dag.py` (`max_active_runs=1`, `retries=2`). The obsolete duplicate DAG formerly under the database component has been removed; no runtime module depended on it.

## Python API alternative

`src.run_pipeline` exposes `task_load_staging`, `task_validate_staging`, `task_incremental_load`, `task_validate_clean`, `task_daily_summary`, `task_validate`, `run_pipeline`. All return JSON-serialisable dicts and raise on failure. Use them only from an interpreter that has this project's requirements (SQLAlchemy 2.x, pandas) - e.g. `PythonVirtualenvOperator` / `ExternalPythonOperator` - because Airflow 2.x pins SQLAlchemy 1.4 and importing these modules into the Airflow environment can conflict.

## Environment and database access

* **Windows Authentication does not work from Linux/Docker.** Use `DB_AUTH=sql` with SQL Server credentials (`DB_USER`, `DB_PASSWORD`) supplied through the repository-root `.env` for local Compose use or a secrets mechanism in deployment - never in the DAG or committed files.
* The Airflow worker image needs **ODBC Driver 18 for SQL Server** (`msodbcsql18`, `unixodbc`) and the project requirements from `database/requirements.txt`.
* From a container, point `DB_SERVER` at the host (e.g. `host.docker.internal`), enable TCP/IP on SQL Server Express, open port 1433, and use `DB_PORT=1433`. `DB_TRUST_SERVER_CERTIFICATE=yes` is acceptable for a lab; install a trusted certificate otherwise.
* Grant the login `SELECT, INSERT, UPDATE` on `weather_clean`, `daily_summary`; `SELECT, INSERT, DELETE` on `staging_weather`; `SELECT` on `cities`.
* Put the project root on `PYTHONPATH`, or run the command with the project root as working directory (as the orchestration DAG does).

## Concurrency and idempotency

* Stages that write acquire the transaction-scoped lock `weather_pipeline`; a second concurrent run waits `PIPELINE_LOCK_TIMEOUT_MS` (default 30 s) and then exits with code 3. Keep `max_active_runs=1` anyway.
* Every stage is one transaction: a failed attempt leaves no partial data, so Airflow retries are safe.
* The pipeline processes whatever is in `staging_weather`. The transformation output CSV (`data/processed/weather_staging.csv`) must be passed to `load-staging` first; staging ingestion is intentionally not part of `--stage all`.

## What Member 5 should verify

1. Confirm `orchestration/dags/weather_pipeline_dag.py` parses in the target Airflow version (it uses Airflow 2.x import paths and `schedule=`).
2. Connectivity/permissions from the worker container with `--stage validate-staging` (read-only).
3. Exit-code behaviour (`2` should fail without useless retries - set `retries` accordingly or use `retry_exponential_backoff`).
