FROM python:3.11-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_SERVER_ADDRESS=0.0.0.0 \
    STREAMLIT_SERVER_PORT=8501 \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false

# Install Microsoft ODBC Driver 18 cleanly on Debian 12 (Bookworm) without duplicate repos.
RUN set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends \
        curl \
        gnupg \
        ca-certificates \
        unixodbc \
        libgssapi-krb5-2; \
    mkdir -p /usr/share/keyrings; \
    if [ ! -f /etc/apt/sources.list.d/microsoft-prod.list ] && ! grep -Rqs "packages.microsoft.com" /etc/apt/sources.list /etc/apt/sources.list.d/; then \
        curl -fsSL https://packages.microsoft.com/keys/microsoft.asc \
            | gpg --dearmor -o /usr/share/keyrings/microsoft-prod.gpg; \
        echo "deb [arch=amd64,arm64 signed-by=/usr/share/keyrings/microsoft-prod.gpg] https://packages.microsoft.com/debian/12/prod bookworm main" \
            > /etc/apt/sources.list.d/microsoft-prod.list; \
    fi; \
    apt-get update; \
    ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18; \
    apt-get purge -y --auto-remove gnupg; \
    rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --shell /bin/bash --uid 10001 dashboard

WORKDIR /app

COPY dashboard/requirements.txt /tmp/dashboard-requirements.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r /tmp/dashboard-requirements.txt && \
    pip check && \
    python -c "import streamlit, plotly, pandas, sqlalchemy, pyodbc; assert 'ODBC Driver 18 for SQL Server' in pyodbc.drivers(), pyodbc.drivers()" && \
    rm -f /tmp/dashboard-requirements.txt

COPY --chown=dashboard:dashboard dashboard/ /app/

USER dashboard

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=10s --start-period=25s --retries=5 \
    CMD curl --fail --silent http://localhost:8501/_stcore/health || exit 1

CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501"]
