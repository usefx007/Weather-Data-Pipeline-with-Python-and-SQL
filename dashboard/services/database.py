"""Reusable SQL Server connectivity and connection pooling for the dashboard.

All configuration is read from environment variables (never hardcoded).
Supports a dedicated read-only account via DASHBOARD_DB_USER / DASHBOARD_DB_PASSWORD
with automatic fallback to DB_USER / DB_PASSWORD when the read-only credentials
are not configured.
"""
from __future__ import annotations

import os
import re
import time
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Optional

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, URL

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

_SENSITIVE_PATTERN = re.compile(
    r"(PWD|Password|password|UID|User\s*Id|username)=([^;,\s\)\'\"]+)",
    re.IGNORECASE,
)


def _env(name: str, default: Optional[str] = None) -> Optional[str]:
    value = os.getenv(name)
    if value is None or value.strip() == "":
        return default
    return value.strip()


def _yes_no(name: str, default: str) -> str:
    value = (_env(name, default) or default).lower()
    if value in ("1", "true", "yes", "y"):
        return "yes"
    if value in ("0", "false", "no", "n"):
        return "no"
    raise ValueError(f"{name} must be yes/no, got {value!r}")


def get_cache_ttl_seconds() -> int:
    """Return configurable Streamlit cache TTL in seconds (default: 300)."""
    raw = _env("DASHBOARD_CACHE_TTL_SECONDS", "300")
    try:
        ttl = int(raw or "300")
        return max(10, ttl)
    except ValueError:
        return 300


def sanitize_error(exc: Exception) -> str:
    """Return a user-safe error summary with credentials and DSNs redacted."""
    msg = str(exc)
    msg = _SENSITIVE_PATTERN.sub(r"\1=***", msg)
    # Strip any embedded URL credentials like user:pass@host
    msg = re.sub(r"://[^/@\s]+@", "://***:***@", msg)
    if len(msg) > 280:
        msg = msg[:277] + "..."
    return f"{type(exc).__name__}: {msg}"


def resolve_db_credentials() -> tuple[Optional[str], Optional[str], str]:
    """Resolve SQL credentials, preferring the dedicated read-only dashboard account."""
    ro_user = _env("DASHBOARD_DB_USER")
    ro_pass = os.getenv("DASHBOARD_DB_PASSWORD")
    if ro_user and ro_pass and ro_pass.strip():
        return ro_user, ro_pass, "read-only"

    user = _env("DB_USER")
    password = os.getenv("DB_PASSWORD")
    if user and password and password.strip():
        return user, password, "standard"

    return None, None, "missing"


def build_connection_url() -> URL:
    """Build a SQLAlchemy mssql+pyodbc URL from environment variables (no I/O)."""
    server = _env("DB_SERVER", "mssql")
    port = _env("DB_PORT", "1433")
    database = _env("DB_NAME", "WeatherDataWarehouse")
    driver = _env("DB_DRIVER", "ODBC Driver 18 for SQL Server")
    auth = (_env("DB_AUTH", "sql") or "sql").lower()
    login_timeout = _env("DB_LOGIN_TIMEOUT", "10")

    query: Dict[str, str] = {
        "driver": driver,
        "Encrypt": _yes_no("DB_ENCRYPT", "yes"),
        "TrustServerCertificate": _yes_no("DB_TRUST_SERVER_CERTIFICATE", "yes"),
        "Timeout": str(login_timeout),
        "ApplicationIntent": "ReadOnly",
    }

    username = password = None
    if auth == "windows":
        query["trusted_connection"] = "yes"
    elif auth == "sql":
        username, password, _ = resolve_db_credentials()
        if not username or not password:
            raise ValueError(
                "SQL authentication requires DASHBOARD_DB_USER/DASHBOARD_DB_PASSWORD "
                "or DB_USER/DB_PASSWORD environment variables."
            )
    else:
        raise ValueError(f"DB_AUTH must be 'sql' or 'windows', got {auth!r}")

    use_port = None if (not port or "\\" in (server or "")) else int(port)

    return URL.create(
        "mssql+pyodbc",
        username=username,
        password=password,
        host=server,
        port=use_port,
        database=database,
        query=query,
    )


def create_db_engine(url: Optional[URL | str] = None) -> Engine:
    """Create a pooled SQLAlchemy engine for read-only dashboard queries."""
    target_url = url if url is not None else build_connection_url()
    is_sqlite = isinstance(target_url, str) and target_url.startswith("sqlite")
    if is_sqlite:
        return create_engine(target_url)

    return create_engine(
        target_url,
        pool_pre_ping=True,
        pool_size=int(_env("DB_POOL_SIZE", "5") or "5"),
        max_overflow=int(_env("DB_MAX_OVERFLOW", "10") or "10"),
        pool_recycle=1800,
        pool_timeout=15,
        fast_executemany=False,
    )


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    """Return a cached SQLAlchemy Engine instance."""
    return create_db_engine()


def reset_engine() -> None:
    """Dispose and clear the cached engine."""
    if get_engine.cache_info().currsize:
        get_engine().dispose()
    get_engine.cache_clear()


def check_connection(engine: Optional[Engine] = None) -> Dict[str, Any]:
    """Verify SQL Server connectivity and measure round-trip latency safely."""
    start = time.perf_counter()
    _, _, credential_mode = resolve_db_credentials()
    try:
        eng = engine or get_engine()
        with eng.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT @@SERVERNAME AS server_name, "
                    "DB_NAME() AS database_name, "
                    "SYSTEM_USER AS login_name"
                )
            ).mappings().one()
        latency_ms = round((time.perf_counter() - start) * 1000.0, 1)
        return {
            "connected": True,
            "server_name": str(row["server_name"]),
            "database_name": str(row["database_name"]),
            "login_name": str(row["login_name"]),
            "credential_mode": credential_mode,
            "latency_ms": latency_ms,
            "error": None,
        }
    except Exception as exc:  # noqa: BLE001
        latency_ms = round((time.perf_counter() - start) * 1000.0, 1)
        return {
            "connected": False,
            "server_name": _env("DB_SERVER", "mssql"),
            "database_name": _env("DB_NAME", "WeatherDataWarehouse"),
            "login_name": None,
            "credential_mode": credential_mode,
            "latency_ms": latency_ms,
            "error": sanitize_error(exc),
        }
