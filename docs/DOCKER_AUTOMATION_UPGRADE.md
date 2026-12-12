# Docker & automation upgrade — implementation report

## Scope

Based on the supplied `Weather-Data-Pipeline-with-Python-and-SQL-2-main_2.zip`. The original SQL Server schema, seed scripts, ETL Python modules, analytics views and sample JSON files are retained. The project is still an educational daily batch pipeline. No dashboard, real-time feed, cloud deployment, or CI/CD system is added.

## Changes implemented

| Area | Original issue | Implemented change |
|---|---|---|
| Runtime | Empty named volume at `/opt/project_venv`; no ODBC setup | Custom Airflow 2.10.4 / Python 3.11 image builds a separate ETL venv, installs Microsoft ODBC 18, verifies imports and driver at build time |
| Compose | Nested compose and incomplete startup dependency gates | Single root `compose.yaml`; SQL Server and PostgreSQL health checks; init completion gates; persistent named data/log volumes; loopback ports |
| SQL setup | SQL errors could be missed; views required separate application | `init_mssql.sh` runs create, seed and analytics scripts with `sqlcmd -b` and fail-fast shell behavior |
| Airflow setup | Repeated administrator creation | Metadata migration and idempotent administrator creation; encoded metadata connection URL |
| Automation | Shared raw input and staging file; risk of stale batches | Run-specific directories, new attempt directories, atomic success manifests, all-city extraction and transformation checks, fresh staging CSV |
| Scheduling | Existing daily DAG; runtime not provisioned | Retained eight tasks, daily UTC schedule, `catchup=False`, one active run, two retries; deterministic date window using Airflow data interval end |
| Config | Missing `.env.example`; incorrect transformation requirements syntax | Root env template, git/docker ignore files, valid transformation requirements, versioned ETL requirements |
| Docs | Old directory references and manual prerequisites | Root quick start, operations guide, updated paths and runtime acceptance checklist |

## Verification performed in the authoring sandbox

| Suite | Passed | Skipped | Notes |
|---|---:|---:|---|
| Extraction | 28 | 0 | Existing tests, mocked HTTP/storage |
| Transformation | 16 | 0 | Existing tests |
| Database | 55 | 19 | SQL Server integration tests skipped by default |
| New orchestration tests | 7 | 0 | URL encoding, batch isolation, failed and successful extraction, stale load rejection, incomplete transformation, repeated administrator init |
| **Total** | **106** | **19** | No failures |

All Python files parsed with `ast`; `bash -n` passed for SQL initialization; Compose YAML parsed with PyYAML and startup dependency/volume assertions passed. These checks are not equivalent to executing `docker compose config` or a Docker build. The new tests exercised transformation of all five included sample snapshots and asserted exactly 3,600 distinct city/hour rows (720 each), with zero duplicate business keys. Mock extraction verified repeated execution uses the same reference dates and selects only its newest successful attempt. No external API or SQL Server connection was made.

## Remaining acceptance checks

Docker CLI and daemon, a running SQL Server, and deployed Airflow were unavailable in the authoring sandbox. Run the steps in `orchestration/README.md` on a supported Docker host: validate Compose, build image, verify initializers, verify DAG import, execute a real API-backed run, verify all eight tasks, examine SQL row counts/views, rerun and confirm no duplicate keys, and observe a subsequent scheduled execution. Actual runtime behavior and SQL integration are not certified until these checks pass. No automatic claim of successful deployment is made.

## Decisions and limitations

- Root Compose replaces the old nested file; new project name `weather-pipeline` means old named volumes are not automatically reused. Back up or deliberately migrate existing data before switching. No original data was deleted from the source ZIP.
- SQL Server remains the weather warehouse; PostgreSQL is only Airflow metadata. Existing stage-level transactions/locks and incremental conflict policy are unchanged. Do not manually load staging concurrently with a DAG run.
- The first automatic run uses the latest eligible daily interval; existing paused DAGs must be unpaused. This is historical reanalysis with a five-day lag, not live weather. Longer outages may require a separate backfill.
- The new adapter checks successful city extraction and nonempty city coverage; existing validation and missing-value handling are preserved. This does not guarantee every meteorological measurement is present. Raw/processed archives are retained and need a retention policy for prolonged use.
- Local demo uses SQL Server `sa` and trusted local certificate, with loopback-only ports. The Airflow version is retained to avoid an unrequested major upgrade. Use maintained versions, a least-privilege ETL identity, secrets, certificates and backups before production deployment. Python top-level ETL packages are pinned; transitive packages and base image tags are not digest-locked.

## Technical references

- Airflow custom images: https://airflow.apache.org/docs/docker-stack/build.html
- Microsoft ODBC installation: https://learn.microsoft.com/en-us/sql/connect/odbc/linux/installing-the-microsoft-odbc-driver-for-sql-server-on-linux
