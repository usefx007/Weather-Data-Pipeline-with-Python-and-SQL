"""Parameterized SQL Server queries and cached data-access functions.

Design principles:
- Zero SELECT * statements: every query enumerates exact verified columns.
- Parameterized queries via SQLAlchemy text() and expanding bindparam().
- SQL-side aggregations for KPIs, comparisons, and monitoring checks.
- Verified fallback city coordinates and countries from extraction/config.py when
  dbo.cities columns are NULL or before a legacy database has been migrated.
- Configurable Streamlit cache TTL via DASHBOARD_CACHE_TTL_SECONDS.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, Sequence, Tuple

import pandas as pd
import streamlit as st
from sqlalchemy import bindparam, text
from sqlalchemy.engine import Connection, Engine

from services.database import get_cache_ttl_seconds, get_engine

# Verified city coordinates matching extraction/config.py verbatim.
# Used only when dbo.cities.latitude or dbo.cities.longitude is NULL.
VERIFIED_CITY_COORDINATES: Dict[str, Tuple[float, float]] = {
    "cairo": (30.0444, 31.2357),
    "alexandria": (31.2001, 29.9187),
    "mansoura": (31.0409, 31.3785),
    "aswan": (24.0889, 32.8998),
    "port_said": (31.2653, 32.3019),
    "makkah": (21.3891, 39.8579),
    "dubai": (25.2048, 55.2708),
    "tokyo": (35.6762, 139.6503),
    "houston": (29.7604, -95.3698),
    "berlin": (52.5200, 13.4050),
}

# Verified country mapping matching extraction/config.py verbatim.
# Used only when dbo.cities.country is NULL or not yet migrated.
VERIFIED_CITY_COUNTRIES: Dict[str, str] = {
    "cairo": "Egypt",
    "alexandria": "Egypt",
    "mansoura": "Egypt",
    "aswan": "Egypt",
    "port_said": "Egypt",
    "makkah": "Saudi Arabia",
    "dubai": "United Arab Emirates",
    "tokyo": "Japan",
    "houston": "United States",
    "berlin": "Germany",
}

# Verified selectable columns for Data Explorer (whitelist prevents SQL injection).
EXPLORER_COLUMNS: Dict[str, Tuple[str, str]] = {
    "recorded_at": ("w.recorded_at", "Observation Time (UTC)"),
    "city_name": ("c.city_name", "City"),
    "country": ("c.country", "Country"),
    "city_key": ("c.city_key", "City Key"),
    "temperature_celsius": ("w.temperature_celsius", "Temperature (°C)"),
    "relative_humidity_pct": ("w.relative_humidity_pct", "Relative Humidity (%)"),
    "precipitation_mm": ("w.precipitation_mm", "Precipitation (mm)"),
    "wind_speed_kmh": ("w.wind_speed_kmh", "Wind Speed (km/h)"),
    "weather_code": ("w.weather_code", "WMO Weather Code"),
    "extracted_at": ("w.extracted_at", "Extracted At (UTC)"),
}

_CACHE_TTL = get_cache_ttl_seconds()


def _utc_bounds_from_dates(start_date: date, end_date: date) -> Tuple[str, str]:
    """Convert inclusive UTC calendar dates to [start_ts, end_exclusive_ts) ISO strings."""
    start_ts = f"{start_date.isoformat()}T00:00:00+00:00"
    end_excl = (end_date + timedelta(days=1)).isoformat() + "T00:00:00+00:00"
    return start_ts, end_excl


def _has_country_column(conn: Connection) -> bool:
    """Return True if dbo.cities already has the country column (backward-compatible)."""
    try:
        conn.execute(text("SELECT country FROM dbo.cities WHERE 1 = 0"))
        return True
    except Exception:  # noqa: BLE001
        return False


def _apply_country_fallback(df: pd.DataFrame) -> pd.DataFrame:
    """Ensure a populated `country` column using dbo.cities.country or verified config."""
    if df.empty or "city_key" not in df.columns:
        return df
    out = df.copy()
    if "country" not in out.columns:
        out["country"] = None
    for idx, row in out.iterrows():
        val = row.get("country")
        if pd.isna(val) or not str(val).strip():
            out.at[idx, "country"] = VERIFIED_CITY_COUNTRIES.get(
                str(row["city_key"]).lower(), "Unknown"
            )
    return out


def _apply_coordinate_fallback(df: pd.DataFrame) -> pd.DataFrame:
    """Fill NULL latitude/longitude using verified coordinates from extraction/config.py."""
    if df.empty or "city_key" not in df.columns:
        return df
    out = df.copy()
    if "latitude" not in out.columns:
        out["latitude"] = None
    if "longitude" not in out.columns:
        out["longitude"] = None

    coords_from_db = out["latitude"].notna() & out["longitude"].notna()
    out["coord_source"] = coords_from_db.map(
        {True: "database", False: "verified_config"}
    )

    for idx, row in out.iterrows():
        if pd.isna(row["latitude"]) or pd.isna(row["longitude"]):
            coords = VERIFIED_CITY_COORDINATES.get(str(row["city_key"]).lower())
            if coords is not None:
                out.at[idx, "latitude"] = coords[0]
                out.at[idx, "longitude"] = coords[1]
            else:
                out.at[idx, "coord_source"] = "missing"
    out["latitude"] = pd.to_numeric(out["latitude"], errors="coerce")
    out["longitude"] = pd.to_numeric(out["longitude"], errors="coerce")
    return out


# ---------------------------------------------------------------------------
# Pure engine-accepting query functions (directly unit-testable without UI)
# ---------------------------------------------------------------------------

def query_cities(engine: Engine) -> pd.DataFrame:
    with engine.connect() as conn:
        has_country = _has_country_column(conn)
        country_expr = "country, " if has_country else ""
        sql = text(
            f"SELECT city_id, city_name, city_key, {country_expr}latitude, longitude "
            "FROM dbo.cities "
            "ORDER BY city_name ASC"
        )
        df = pd.read_sql_query(sql, conn)
    return _apply_country_fallback(_apply_coordinate_fallback(df))


def query_date_bounds(engine: Engine) -> Dict[str, Any]:
    sql = text(
        "SELECT "
        "  MIN(recorded_at) AS min_recorded_at, "
        "  MAX(recorded_at) AS max_recorded_at, "
        "  MAX(extracted_at) AS max_extracted_at, "
        "  COUNT(*) AS total_hourly_records "
        "FROM dbo.weather_clean"
    )
    summary_sql = text(
        "SELECT "
        "  MIN(summary_date) AS min_summary_date, "
        "  MAX(summary_date) AS max_summary_date, "
        "  COUNT(*) AS total_daily_summaries "
        "FROM dbo.daily_summary"
    )
    with engine.connect() as conn:
        hourly = conn.execute(sql).mappings().one()
        daily = conn.execute(summary_sql).mappings().one()

    min_rec = pd.to_datetime(hourly["min_recorded_at"], utc=True, errors="coerce")
    max_rec = pd.to_datetime(hourly["max_recorded_at"], utc=True, errors="coerce")
    max_ext = pd.to_datetime(hourly["max_extracted_at"], utc=True, errors="coerce")

    min_date = daily["min_summary_date"] or (min_rec.date() if pd.notna(min_rec) else None)
    max_date = daily["max_summary_date"] or (max_rec.date() if pd.notna(max_rec) else None)

    if isinstance(min_date, str):
        min_date = date.fromisoformat(min_date[:10])
    if isinstance(max_date, str):
        max_date = date.fromisoformat(max_date[:10])

    return {
        "min_date": min_date,
        "max_date": max_date,
        "min_recorded_at": None if pd.isna(min_rec) else min_rec.to_pydatetime(),
        "max_recorded_at": None if pd.isna(max_rec) else max_rec.to_pydatetime(),
        "max_extracted_at": None if pd.isna(max_ext) else max_ext.to_pydatetime(),
        "total_hourly_records": int(hourly["total_hourly_records"] or 0),
        "total_daily_summaries": int(daily["total_daily_summaries"] or 0),
    }


def query_overview_kpis(
    engine: Engine,
    city_ids: Sequence[int],
    start_date: date,
    end_date: date,
) -> Dict[str, Any]:
    if not city_ids:
        return {
            "monitored_cities": 0,
            "total_records": 0,
            "avg_temperature": None,
            "min_temperature": None,
            "max_temperature": None,
            "avg_humidity": None,
            "total_precipitation": None,
            "avg_wind_speed": None,
            "latest_observation": None,
            "latest_extraction": None,
        }

    start_ts, end_excl_ts = _utc_bounds_from_dates(start_date, end_date)
    sql = text(
        "SELECT "
        "  COUNT(DISTINCT w.city_id) AS monitored_cities, "
        "  COUNT(*) AS total_records, "
        "  AVG(CAST(w.temperature_celsius AS FLOAT)) AS avg_temperature, "
        "  MIN(CAST(w.temperature_celsius AS FLOAT)) AS min_temperature, "
        "  MAX(CAST(w.temperature_celsius AS FLOAT)) AS max_temperature, "
        "  AVG(CAST(w.relative_humidity_pct AS FLOAT)) AS avg_humidity, "
        "  SUM(COALESCE(CAST(w.precipitation_mm AS FLOAT), 0.0)) AS total_precipitation, "
        "  AVG(CAST(w.wind_speed_kmh AS FLOAT)) AS avg_wind_speed, "
        "  MAX(w.recorded_at) AS latest_observation, "
        "  MAX(w.extracted_at) AS latest_extraction "
        "FROM dbo.weather_clean AS w "
        "WHERE w.city_id IN :city_ids "
        "  AND w.recorded_at >= :start_ts "
        "  AND w.recorded_at < :end_excl_ts"
    ).bindparams(bindparam("city_ids", expanding=True))

    with engine.connect() as conn:
        row = conn.execute(
            sql,
            {
                "city_ids": [int(c) for c in city_ids],
                "start_ts": start_ts,
                "end_excl_ts": end_excl_ts,
            },
        ).mappings().one()

    latest_obs = pd.to_datetime(row["latest_observation"], utc=True, errors="coerce")
    latest_ext = pd.to_datetime(row["latest_extraction"], utc=True, errors="coerce")
    total_records = int(row["total_records"] or 0)

    return {
        "monitored_cities": int(row["monitored_cities"] or 0),
        "total_records": total_records,
        "avg_temperature": None if row["avg_temperature"] is None else round(float(row["avg_temperature"]), 2),
        "min_temperature": None if row["min_temperature"] is None else round(float(row["min_temperature"]), 2),
        "max_temperature": None if row["max_temperature"] is None else round(float(row["max_temperature"]), 2),
        "avg_humidity": None if row["avg_humidity"] is None else round(float(row["avg_humidity"]), 2),
        "total_precipitation": None if total_records == 0 else round(float(row["total_precipitation"] or 0.0), 2),
        "avg_wind_speed": None if row["avg_wind_speed"] is None else round(float(row["avg_wind_speed"]), 2),
        "latest_observation": None if pd.isna(latest_obs) else latest_obs.to_pydatetime(),
        "latest_extraction": None if pd.isna(latest_ext) else latest_ext.to_pydatetime(),
    }


def query_daily_series(
    engine: Engine,
    city_ids: Sequence[int],
    start_date: date,
    end_date: date,
) -> pd.DataFrame:
    if not city_ids:
        return pd.DataFrame()
    with engine.connect() as conn:
        country_expr = "c.country, " if _has_country_column(conn) else ""
        sql = text(
            "SELECT "
            f"  ds.summary_id, ds.city_id, c.city_name, c.city_key, {country_expr}ds.summary_date, "
            "  ds.avg_temperature, ds.min_temperature, ds.max_temperature, "
            "  ds.avg_humidity, ds.total_precipitation, ds.avg_wind_speed "
            "FROM dbo.daily_summary AS ds "
            "INNER JOIN dbo.cities AS c ON c.city_id = ds.city_id "
            "WHERE ds.city_id IN :city_ids "
            "  AND ds.summary_date >= :start_date "
            "  AND ds.summary_date <= :end_date "
            "ORDER BY ds.summary_date ASC, c.city_name ASC"
        ).bindparams(bindparam("city_ids", expanding=True))

        df = pd.read_sql_query(
            sql,
            conn,
            params={
                "city_ids": [int(c) for c in city_ids],
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
            },
        )
    if not df.empty:
        df = _apply_country_fallback(df)
        df["summary_date"] = pd.to_datetime(df["summary_date"])
        for col in (
            "avg_temperature",
            "min_temperature",
            "max_temperature",
            "avg_humidity",
            "total_precipitation",
            "avg_wind_speed",
        ):
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def query_hourly_series(
    engine: Engine,
    city_ids: Sequence[int],
    start_date: date,
    end_date: date,
) -> pd.DataFrame:
    if not city_ids:
        return pd.DataFrame()
    start_ts, end_excl_ts = _utc_bounds_from_dates(start_date, end_date)
    with engine.connect() as conn:
        country_expr = "c.country, " if _has_country_column(conn) else ""
        sql = text(
            "SELECT "
            f"  w.weather_id, w.city_id, c.city_name, c.city_key, {country_expr}w.recorded_at, "
            "  w.temperature_celsius, w.relative_humidity_pct, "
            "  w.precipitation_mm, w.wind_speed_kmh, w.weather_code, w.extracted_at "
            "FROM dbo.weather_clean AS w "
            "INNER JOIN dbo.cities AS c ON c.city_id = w.city_id "
            "WHERE w.city_id IN :city_ids "
            "  AND w.recorded_at >= :start_ts "
            "  AND w.recorded_at < :end_excl_ts "
            "ORDER BY w.recorded_at ASC, c.city_name ASC"
        ).bindparams(bindparam("city_ids", expanding=True))

        df = pd.read_sql_query(
            sql,
            conn,
            params={
                "city_ids": [int(c) for c in city_ids],
                "start_ts": start_ts,
                "end_excl_ts": end_excl_ts,
            },
        )
    if not df.empty:
        df = _apply_country_fallback(df)
        df["recorded_at"] = pd.to_datetime(df["recorded_at"], utc=True)
        df["extracted_at"] = pd.to_datetime(df["extracted_at"], utc=True)
        for col in (
            "temperature_celsius",
            "relative_humidity_pct",
            "precipitation_mm",
            "wind_speed_kmh",
        ):
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def query_city_comparison_summary(
    engine: Engine,
    city_ids: Sequence[int],
    start_date: date,
    end_date: date,
) -> pd.DataFrame:
    if not city_ids:
        return pd.DataFrame()
    with engine.connect() as conn:
        has_country = _has_country_column(conn)
        country_select = "c.country, " if has_country else ""
        country_group = "c.country, " if has_country else ""
        sql = text(
            "SELECT "
            f"  c.city_id, c.city_name, c.city_key, {country_select}c.latitude, c.longitude, "
            "  COUNT(ds.summary_id) AS days_count, "
            "  AVG(CAST(ds.avg_temperature AS FLOAT)) AS avg_temperature, "
            "  MIN(CAST(ds.min_temperature AS FLOAT)) AS min_temperature, "
            "  MAX(CAST(ds.max_temperature AS FLOAT)) AS max_temperature, "
            "  AVG(CAST(ds.avg_humidity AS FLOAT)) AS avg_humidity, "
            "  SUM(COALESCE(CAST(ds.total_precipitation AS FLOAT), 0.0)) AS total_precipitation, "
            "  AVG(CAST(ds.avg_wind_speed AS FLOAT)) AS avg_wind_speed "
            "FROM dbo.daily_summary AS ds "
            "INNER JOIN dbo.cities AS c ON c.city_id = ds.city_id "
            "WHERE ds.city_id IN :city_ids "
            "  AND ds.summary_date >= :start_date "
            "  AND ds.summary_date <= :end_date "
            f"GROUP BY c.city_id, c.city_name, c.city_key, {country_group}c.latitude, c.longitude "
            "ORDER BY avg_temperature DESC"
        ).bindparams(bindparam("city_ids", expanding=True))

        df = pd.read_sql_query(
            sql,
            conn,
            params={
                "city_ids": [int(c) for c in city_ids],
                "start_date": start_date.isoformat(),
                "end_date": end_date.isoformat(),
            },
        )
    if not df.empty:
        df = _apply_country_fallback(_apply_coordinate_fallback(df))
        for col in (
            "avg_temperature",
            "min_temperature",
            "max_temperature",
            "avg_humidity",
            "total_precipitation",
            "avg_wind_speed",
        ):
            df[col] = pd.to_numeric(df[col], errors="coerce").round(2)
    return df


def query_latest_city_observations(
    engine: Engine,
    city_ids: Sequence[int],
    start_date: date,
    end_date: date,
) -> pd.DataFrame:
    """Return latest available observation per city within the selected date window."""
    if not city_ids:
        return pd.DataFrame()
    start_ts, end_excl_ts = _utc_bounds_from_dates(start_date, end_date)
    with engine.connect() as conn:
        has_country = _has_country_column(conn)
        country_inner = "c.country, " if has_country else ""
        country_outer = "country, " if has_country else ""
        sql = text(
            "WITH ranked AS ( "
            "  SELECT "
            f"    w.city_id, c.city_name, c.city_key, {country_inner}c.latitude, c.longitude, "
            "    w.recorded_at, w.temperature_celsius, w.relative_humidity_pct, "
            "    w.precipitation_mm, w.wind_speed_kmh, w.weather_code, w.extracted_at, "
            "    ROW_NUMBER() OVER (PARTITION BY w.city_id ORDER BY w.recorded_at DESC) AS rn "
            "  FROM dbo.weather_clean AS w "
            "  INNER JOIN dbo.cities AS c ON c.city_id = w.city_id "
            "  WHERE w.city_id IN :city_ids "
            "    AND w.recorded_at >= :start_ts "
            "    AND w.recorded_at < :end_excl_ts "
            ") "
            "SELECT "
            f"  city_id, city_name, city_key, {country_outer}latitude, longitude, "
            "  recorded_at, temperature_celsius, relative_humidity_pct, "
            "  precipitation_mm, wind_speed_kmh, weather_code, extracted_at "
            "FROM ranked "
            "WHERE rn = 1 "
            "ORDER BY city_name ASC"
        ).bindparams(bindparam("city_ids", expanding=True))

        df = pd.read_sql_query(
            sql,
            conn,
            params={
                "city_ids": [int(c) for c in city_ids],
                "start_ts": start_ts,
                "end_excl_ts": end_excl_ts,
            },
        )
    if not df.empty:
        df = _apply_country_fallback(_apply_coordinate_fallback(df))
        df["recorded_at"] = pd.to_datetime(df["recorded_at"], utc=True)
        df["extracted_at"] = pd.to_datetime(df["extracted_at"], utc=True)
    return df


def query_pipeline_monitoring(engine: Engine) -> Dict[str, Any]:
    """Compute warehouse-level freshness, coverage, null, and duplicate checks."""
    null_checks_sql = text(
        "SELECT "
        "  COUNT(*) AS total_rows, "
        "  SUM(CASE WHEN temperature_celsius IS NULL THEN 1 ELSE 0 END) AS null_temperature, "
        "  SUM(CASE WHEN relative_humidity_pct IS NULL THEN 1 ELSE 0 END) AS null_humidity, "
        "  SUM(CASE WHEN precipitation_mm IS NULL THEN 1 ELSE 0 END) AS null_precipitation, "
        "  SUM(CASE WHEN wind_speed_kmh IS NULL THEN 1 ELSE 0 END) AS null_wind_speed, "
        "  SUM(CASE WHEN weather_code IS NULL THEN 1 ELSE 0 END) AS null_weather_code "
        "FROM dbo.weather_clean"
    )

    duplicate_check_sql = text(
        "SELECT COUNT(*) AS duplicate_groups FROM ( "
        "  SELECT city_id, recorded_at "
        "  FROM dbo.weather_clean "
        "  GROUP BY city_id, recorded_at "
        "  HAVING COUNT(*) > 1 "
        ") AS dups"
    )

    daily_dup_sql = text(
        "SELECT COUNT(*) AS duplicate_groups FROM ( "
        "  SELECT city_id, summary_date "
        "  FROM dbo.daily_summary "
        "  GROUP BY city_id, summary_date "
        "  HAVING COUNT(*) > 1 "
        ") AS dups"
    )

    coord_check_sql = text(
        "SELECT "
        "  COUNT(*) AS total_cities, "
        "  SUM(CASE WHEN latitude IS NULL OR longitude IS NULL THEN 1 ELSE 0 END) AS cities_missing_coords "
        "FROM dbo.cities"
    )

    with engine.connect() as conn:
        has_country = _has_country_column(conn)
        country_select = "c.country, " if has_country else ""
        country_group = ", c.country" if has_country else ""
        per_city_sql = text(
            "SELECT "
            f"  c.city_id, c.city_name, c.city_key, {country_select}"
            "  COUNT(w.weather_id) AS hourly_records, "
            "  MIN(w.recorded_at) AS first_observation, "
            "  MAX(w.recorded_at) AS latest_observation, "
            "  MAX(w.extracted_at) AS latest_extraction, "
            "  (SELECT COUNT(*) FROM dbo.daily_summary AS ds WHERE ds.city_id = c.city_id) AS daily_summary_count "
            "FROM dbo.cities AS c "
            "LEFT JOIN dbo.weather_clean AS w ON w.city_id = c.city_id "
            f"GROUP BY c.city_id, c.city_name, c.city_key{country_group} "
            "ORDER BY c.city_name ASC"
        )
        per_city_df = pd.read_sql_query(per_city_sql, conn)
        null_row = dict(conn.execute(null_checks_sql).mappings().one())
        hourly_dups = int(conn.execute(duplicate_check_sql).scalar_one() or 0)
        daily_dups = int(conn.execute(daily_dup_sql).scalar_one() or 0)
        coord_row = dict(conn.execute(coord_check_sql).mappings().one())

    if not per_city_df.empty:
        per_city_df = _apply_country_fallback(per_city_df)
        for col in ("first_observation", "latest_observation", "latest_extraction"):
            per_city_df[col] = pd.to_datetime(per_city_df[col], utc=True, errors="coerce")

    return {
        "per_city": per_city_df,
        "null_checks": {k: int(v or 0) for k, v in null_row.items()},
        "hourly_duplicate_groups": hourly_dups,
        "daily_duplicate_groups": daily_dups,
        "total_cities": int(coord_row["total_cities"] or 0),
        "cities_missing_coords": int(coord_row["cities_missing_coords"] or 0),
    }


EXPLORER_SORT_COLUMNS: Dict[str, str] = {
    "recorded_at": "w.recorded_at",
    "city_name": "c.city_name",
    "country": "c.country",
    "temperature_celsius": "w.temperature_celsius",
    "relative_humidity_pct": "w.relative_humidity_pct",
    "precipitation_mm": "w.precipitation_mm",
    "wind_speed_kmh": "w.wind_speed_kmh",
}


def query_explorer_count(
    engine: Engine,
    city_ids: Sequence[int],
    start_date: date,
    end_date: date,
    search_text: str = "",
) -> int:
    if not city_ids:
        return 0
    start_ts, end_excl_ts = _utc_bounds_from_dates(start_date, end_date)
    cleaned = (search_text or "").strip().lower()
    params: Dict[str, Any] = {
        "city_ids": [int(c) for c in city_ids],
        "start_ts": start_ts,
        "end_excl_ts": end_excl_ts,
    }

    with engine.connect() as conn:
        has_country = _has_country_column(conn)
        search_clause = ""
        if cleaned:
            country_search = " OR LOWER(COALESCE(c.country, '')) LIKE :search_pat" if has_country else ""
            search_clause = (
                "  AND (LOWER(c.city_name) LIKE :search_pat "
                "       OR LOWER(c.city_key) LIKE :search_pat "
                f"       {country_search} "
                "       OR LOWER(CAST(w.recorded_at AS VARCHAR(40))) LIKE :search_pat) "
            )
            params["search_pat"] = f"%{cleaned}%"

        sql = text(
            "SELECT COUNT(*) AS row_count "
            "FROM dbo.weather_clean AS w "
            "INNER JOIN dbo.cities AS c ON c.city_id = w.city_id "
            "WHERE w.city_id IN :city_ids "
            "  AND w.recorded_at >= :start_ts "
            "  AND w.recorded_at < :end_excl_ts "
            f"{search_clause}"
        ).bindparams(bindparam("city_ids", expanding=True))

        count = conn.execute(sql, params).scalar_one()
    return int(count or 0)


def query_explorer_page(
    engine: Engine,
    city_ids: Sequence[int],
    start_date: date,
    end_date: date,
    columns: Sequence[str],
    limit: int = 200,
    offset: int = 0,
    sort_desc: bool = True,
    sort_col: str = "recorded_at",
    search_text: str = "",
) -> pd.DataFrame:
    """Server-side paginated, searchable, sortable query over dbo.weather_clean."""
    if not city_ids:
        return pd.DataFrame()
    valid_cols = [c for c in columns if c in EXPLORER_COLUMNS]
    if not valid_cols:
        valid_cols = ["recorded_at", "city_name", "temperature_celsius"]

    direction = "DESC" if sort_desc else "ASC"
    start_ts, end_excl_ts = _utc_bounds_from_dates(start_date, end_date)
    cleaned = (search_text or "").strip().lower()

    params: Dict[str, Any] = {
        "city_ids": [int(c) for c in city_ids],
        "start_ts": start_ts,
        "end_excl_ts": end_excl_ts,
        "limit": int(max(1, limit)),
        "offset": int(max(0, offset)),
    }

    is_sqlite = engine.dialect.name == "sqlite"
    pagination = "LIMIT :limit OFFSET :offset" if is_sqlite else "OFFSET :offset ROWS FETCH NEXT :limit ROWS ONLY"

    with engine.connect() as conn:
        has_country = _has_country_column(conn)
        sql_cols = [c for c in valid_cols if has_country or c != "country"]
        need_city_key_for_fallback = (not has_country) and ("country" in valid_cols) and ("city_key" not in sql_cols)
        if need_city_key_for_fallback:
            sql_cols.append("city_key")

        select_clause = ", ".join(f"{EXPLORER_COLUMNS[c][0]} AS {c}" for c in sql_cols)
        order_expr = EXPLORER_SORT_COLUMNS.get(sort_col, "w.recorded_at")
        if sort_col == "country" and not has_country:
            order_expr = "c.city_name"

        search_clause = ""
        if cleaned:
            country_search = " OR LOWER(COALESCE(c.country, '')) LIKE :search_pat" if has_country else ""
            search_clause = (
                "  AND (LOWER(c.city_name) LIKE :search_pat "
                "       OR LOWER(c.city_key) LIKE :search_pat "
                f"       {country_search} "
                "       OR LOWER(CAST(w.recorded_at AS VARCHAR(40))) LIKE :search_pat) "
            )
            params["search_pat"] = f"%{cleaned}%"

        sql = text(
            f"SELECT {select_clause} "
            "FROM dbo.weather_clean AS w "
            "INNER JOIN dbo.cities AS c ON c.city_id = w.city_id "
            "WHERE w.city_id IN :city_ids "
            "  AND w.recorded_at >= :start_ts "
            "  AND w.recorded_at < :end_excl_ts "
            f"{search_clause}"
            f"ORDER BY {order_expr} {direction}, c.city_name ASC "
            f"{pagination}"
        ).bindparams(bindparam("city_ids", expanding=True))

        df = pd.read_sql_query(sql, conn, params=params)

    if "country" in valid_cols:
        df = _apply_country_fallback(df)
        if need_city_key_for_fallback and "city_key" in df.columns:
            df = df.drop(columns=["city_key"])
        df = df[[c for c in valid_cols if c in df.columns]]

    for ts_col in ("recorded_at", "extracted_at"):
        if ts_col in df.columns:
            df[ts_col] = pd.to_datetime(df[ts_col], utc=True, errors="coerce")
    return df


def query_table_statistics(engine: Engine) -> pd.DataFrame:
    """Return real row counts and roles for all five WeatherDataWarehouse tables."""
    tables = [
        ("dbo.cities", "City reference metadata, country & coordinates"),
        ("dbo.weather_clean", "Cleaned hourly weather observations"),
        ("dbo.daily_summary", "Daily UTC weather aggregations"),
        ("dbo.staging_weather", "Incoming ETL staging snapshot"),
        ("dbo.raw_weather", "Schema provision (raw JSON archived on disk in data/raw/)"),
    ]
    rows = []
    with engine.connect() as conn:
        for table_name, purpose in tables:
            try:
                cnt = int(conn.execute(text(f"SELECT COUNT(*) FROM {table_name}")).scalar_one() or 0)
                status = "Populated" if cnt > 0 else ("Disk JSON archive" if table_name == "dbo.raw_weather" else "Empty")
            except Exception:  # noqa: BLE001
                cnt = None
                status = "Unavailable"
            rows.append(
                {
                    "Table": table_name,
                    "Rows": cnt,
                    "Purpose": purpose,
                    "Status": status,
                }
            )
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Streamlit-cached wrappers
# ---------------------------------------------------------------------------

@st.cache_data(ttl=_CACHE_TTL, show_spinner=False)
def get_cities() -> pd.DataFrame:
    return query_cities(get_engine())


@st.cache_data(ttl=_CACHE_TTL, show_spinner=False)
def get_date_bounds() -> Dict[str, Any]:
    return query_date_bounds(get_engine())


@st.cache_data(ttl=_CACHE_TTL, show_spinner=False)
def get_overview_kpis(
    city_ids: Tuple[int, ...],
    start_date: date,
    end_date: date,
) -> Dict[str, Any]:
    return query_overview_kpis(get_engine(), city_ids, start_date, end_date)


@st.cache_data(ttl=_CACHE_TTL, show_spinner=False)
def get_daily_series(
    city_ids: Tuple[int, ...],
    start_date: date,
    end_date: date,
) -> pd.DataFrame:
    return query_daily_series(get_engine(), city_ids, start_date, end_date)


@st.cache_data(ttl=_CACHE_TTL, show_spinner=False)
def get_hourly_series(
    city_ids: Tuple[int, ...],
    start_date: date,
    end_date: date,
) -> pd.DataFrame:
    return query_hourly_series(get_engine(), city_ids, start_date, end_date)


@st.cache_data(ttl=_CACHE_TTL, show_spinner=False)
def get_city_comparison_summary(
    city_ids: Tuple[int, ...],
    start_date: date,
    end_date: date,
) -> pd.DataFrame:
    return query_city_comparison_summary(get_engine(), city_ids, start_date, end_date)


@st.cache_data(ttl=_CACHE_TTL, show_spinner=False)
def get_latest_city_observations(
    city_ids: Tuple[int, ...],
    start_date: date,
    end_date: date,
) -> pd.DataFrame:
    return query_latest_city_observations(get_engine(), city_ids, start_date, end_date)


@st.cache_data(ttl=_CACHE_TTL, show_spinner=False)
def get_pipeline_monitoring() -> Dict[str, Any]:
    return query_pipeline_monitoring(get_engine())


@st.cache_data(ttl=_CACHE_TTL, show_spinner=False)
def get_explorer_count(
    city_ids: Tuple[int, ...],
    start_date: date,
    end_date: date,
    search_text: str = "",
) -> int:
    return query_explorer_count(get_engine(), city_ids, start_date, end_date, search_text=search_text)


@st.cache_data(ttl=_CACHE_TTL, show_spinner=False)
def get_explorer_page(
    city_ids: Tuple[int, ...],
    start_date: date,
    end_date: date,
    columns: Tuple[str, ...],
    limit: int,
    offset: int,
    sort_desc: bool = True,
    sort_col: str = "recorded_at",
    search_text: str = "",
) -> pd.DataFrame:
    return query_explorer_page(
        get_engine(),
        city_ids=city_ids,
        start_date=start_date,
        end_date=end_date,
        columns=columns,
        limit=limit,
        offset=offset,
        sort_desc=sort_desc,
        sort_col=sort_col,
        search_text=search_text,
    )


def clear_all_caches() -> None:
    """Clear all cached dashboard query results so fresh warehouse data is loaded."""
    st.cache_data.clear()


@st.cache_data(ttl=_CACHE_TTL, show_spinner=False)
def get_table_statistics() -> pd.DataFrame:
    return query_table_statistics(get_engine())
