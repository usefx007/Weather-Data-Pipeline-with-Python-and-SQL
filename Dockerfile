FROM apache/airflow:2.10.4-python3.11
USER root
# Microsoft ODBC 18 on the Debian base image; use the detected Debian release.
RUN set -eux; \
    apt-get update; \
    ACCEPT_EULA=Y apt-get install -y --no-install-recommends \
    curl \
    ca-certificates \
    msodbcsql18 \
    unixodbc \
    libgssapi-krb5-2; \
    rm -rf /var/lib/apt/lists/*; \
    mkdir -p /opt/project_venv /opt/project/data; \
    chown -R airflow:0 /opt/project_venv /opt/project; \
    chmod -R g+rwX /opt/project_venv /opt/project
USER airflow
COPY --chown=airflow:0 orchestration/requirements.txt /tmp/weather-requirements.txt
# Separate ETL venv avoids Airflow 2.x's SQLAlchemy 1.4 dependency constraints.
RUN python -m venv /opt/project_venv && \
    /opt/project_venv/bin/pip install --no-cache-dir -r /tmp/weather-requirements.txt && \
    /opt/project_venv/bin/pip check && \
    /opt/project_venv/bin/python -c "import pyodbc, pandas, requests, sqlalchemy, dotenv; assert 'ODBC Driver 18 for SQL Server' in pyodbc.drivers()"
COPY --chown=airflow:0 extraction /opt/project/extraction
COPY --chown=airflow:0 transformation /opt/project/transformation
COPY --chown=airflow:0 database /opt/project/database
COPY --chown=airflow:0 orchestration /opt/project/orchestration
COPY --chown=airflow:0 orchestration/dags/ /opt/airflow/dags/
