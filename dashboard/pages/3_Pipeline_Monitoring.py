"""Page 4: Data Pipeline & Monitoring — End-to-end architecture, Airflow DAG, and warehouse health."""
from __future__ import annotations

from datetime import datetime
from typing import Dict, Optional

import pandas as pd
import streamlit as st

from components.charts import PLOTLY_CONFIG, records_per_city_bar_chart
from components.filters import render_sidebar_filters
from components.metrics import (
    evaluate_extraction_freshness,
    evaluate_observation_freshness,
    format_number,
    format_timestamp,
    load_custom_css,
    render_header,
    render_section_title,
    render_status_badge,
)
from services.airflow_client import get_airflow_public_url, get_airflow_status
from services.database import check_connection, sanitize_error
from services.queries import get_pipeline_monitoring, get_table_statistics

st.set_page_config(
    page_title="Data Pipeline & Monitoring | Global Weather Analytics",
    page_icon="▪",
    layout="wide",
    initial_sidebar_state="expanded",
)

active_theme = load_custom_css()

state = render_sidebar_filters(
    show_city_multiselect=False,
    show_date_range=False,
    show_granularity=False,
)

conn_status = check_connection()
airflow_url = get_airflow_public_url()
bounds = state.bounds if state is not None else {}
tz_name = state.timezone_name if state is not None else "UTC"

render_header(
    title="Data Pipeline & Monitoring",
    subtitle="End-to-End Automated ETL Architecture & Warehouse Health · Daily @UTC",
    action_link_label="Open Airflow UI ↗",
    action_link_url=airflow_url,
    toggle_key="pipeline_monitoring",
)

# ---------------------------------------------------------------------------
# 1. End-to-End Architecture Diagram (Docker Compose)
# ---------------------------------------------------------------------------
st.markdown(
    """
    <div class="surface-card">
        <div class="card-title">End-to-End Architecture (Docker Compose)</div>
        <div class="arch-wrapper">
            <div class="arch-row">
                <div class="arch-node accent-node">
                    <div class="arch-node-title">Apache Airflow 2.10.4</div>
                    <div class="arch-node-sub">LocalExecutor · @daily (UTC)</div>
                </div>
                <span class="arch-arrow">↔</span>
                <div class="arch-node">
                    <div class="arch-node-title">PostgreSQL 15</div>
                    <div class="arch-node-sub">Airflow Metadata Only</div>
                </div>
            </div>
            <div class="arch-connector-label">↓ Orchestrates 8-task ETL DAG</div>
            <div class="arch-row">
                <div class="arch-node">
                    <div class="arch-node-title">Open-Meteo Weather API</div>
                    <div class="arch-node-sub">Historical Archive (5-day buffer)</div>
                </div>
                <span class="arch-arrow">→</span>
                <div class="arch-node">
                    <div class="arch-node-title">Python ETL Pipeline</div>
                    <div class="arch-node-sub">Extract · Clean · Validate · Load</div>
                </div>
                <span class="arch-arrow">→</span>
                <div class="arch-node">
                    <div class="arch-node-title">SQL Server 2022 Warehouse</div>
                    <div class="arch-node-sub">WeatherDataWarehouse (mssql:1433)</div>
                </div>
                <span class="arch-arrow">→</span>
                <div class="arch-node accent-node">
                    <div class="arch-node-title">Streamlit Dashboard</div>
                    <div class="arch-node-sub">Plotly Analytics · Read-Only</div>
                </div>
            </div>
        </div>
    </div>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# 2. Airflow DAG Workflow — weather_pipeline_dag (8 Tasks)
# ---------------------------------------------------------------------------
DAG_TASKS = [
    "extract_weather_data",
    "transform_and_clean_data",
    "load_staging",
    "validate_staging",
    "incremental_load",
    "validate_clean",
    "daily_summary",
    "validate_final",
]

af = get_airflow_status()
task_state_map: Dict[str, str] = {}
if af["available"] and af["latest_tasks"]:
    for t in af["latest_tasks"]:
        tid = t.get("task_id")
        if tid:
            task_state_map[tid] = str(t.get("state") or "").lower()


def _task_css_class(task_id: str) -> str:
    st_val = task_state_map.get(task_id, "")
    if st_val == "success":
        return "state-success"
    if st_val in ("failed", "upstream_failed"):
        return "state-failed"
    if st_val in ("running", "queued", "up_for_retry"):
        return "state-running"
    return ""


def _compute_run_duration(run: Dict) -> Optional[str]:
    start_s = run.get("start_date")
    end_s = run.get("end_date")
    if not start_s or not end_s:
        return None
    try:
        dt_start = datetime.fromisoformat(str(start_s).replace("Z", "+00:00"))
        dt_end = datetime.fromisoformat(str(end_s).replace("Z", "+00:00"))
        secs = max(0, int((dt_end - dt_start).total_seconds()))
        return f"{secs}s" if secs < 60 else f"{secs // 60}m {secs % 60}s"
    except ValueError:
        return None


steps_html_parts = []
for idx, task_name in enumerate(DAG_TASKS, start=1):
    cls = _task_css_class(task_name)
    steps_html_parts.append(
        f'<span class="dag-step {cls}"><span class="dag-dot"></span>{idx}. {task_name}</span>'
    )
    if idx < len(DAG_TASKS):
        steps_html_parts.append('<span class="arch-arrow">→</span>')

if af["available"] and af["recent_runs"]:
    latest_run = af["recent_runs"][0]
    run_state = str(latest_run.get("state") or "unknown").lower()
    badge_cls = (
        "status-fresh"
        if run_state == "success"
        else ("status-stale" if run_state == "failed" else "status-warning")
    )
    dur_str = _compute_run_duration(latest_run)
    dur_part = f" · Duration: <strong>{dur_str}</strong>" if dur_str else ""
    exec_date = latest_run.get("logical_date") or latest_run.get("start_date") or "N/A"
    dag_meta_html = (
        f'<span>Latest Run: {render_status_badge(run_state.title(), badge_cls)}</span>'
        f"<span>{dur_part}</span>"
        f"<span>Logical Date: {exec_date}</span>"
        f"<span>· Source: Verified Airflow REST API</span>"
    )
elif af["available"]:
    dag_meta_html = "<span>Verified Airflow REST API connected · No DAG runs recorded yet.</span>"
else:
    dag_meta_html = (
        f'<span>Airflow REST API: {render_status_badge("Unavailable", "status-neutral")} '
        f"— {af['error']} (Task states are never fabricated.)</span>"
    )

st.markdown(
    f"""
    <div class="surface-card">
        <div class="card-title">Airflow DAG Workflow — <code>weather_pipeline_dag</code> (8 Tasks)</div>
        <div class="dag-chain">{"".join(steps_html_parts)}</div>
        <div class="dag-meta">{dag_meta_html}</div>
    </div>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# 3. SQL Server Connectivity + Freshness & Data Quality + Table Statistics
# ---------------------------------------------------------------------------
if not conn_status["connected"] or state is None:
    st.error(
        f"SQL Server (`{conn_status['server_name']}/{conn_status['database_name']}`) is unreachable: "
        f"{conn_status['error']}"
    )
    st.stop()

try:
    mon = get_pipeline_monitoring()
    table_stats_df = get_table_statistics()
except Exception as exc:  # noqa: BLE001
    st.error("Failed to query pipeline monitoring metrics from SQL Server.")
    st.caption(f"Details: {sanitize_error(exc)}")
    st.stop()

per_city_df = mon["per_city"]
null_checks = mon["null_checks"]
total_rows = null_checks.get("total_rows", 0)
hourly_dups = mon["hourly_duplicate_groups"]
daily_dups = mon["daily_duplicate_groups"]
dup_total = hourly_dups + daily_dups
total_daily = int(per_city_df["daily_summary_count"].sum()) if not per_city_df.empty else 0
total_nulls = (
    null_checks.get("null_temperature", 0)
    + null_checks.get("null_humidity", 0)
    + null_checks.get("null_precipitation", 0)
    + null_checks.get("null_wind_speed", 0)
    + null_checks.get("null_weather_code", 0)
)

ext_label, ext_cls, _ = evaluate_extraction_freshness(bounds.get("max_extracted_at"))
obs_label, obs_cls, _ = evaluate_observation_freshness(bounds.get("max_recorded_at"))

col_left, col_right = st.columns([1.0, 1.15])

with col_left:
    dup_badge = render_status_badge(
        f"{dup_total} detected", "status-fresh" if dup_total == 0 else "status-stale"
    )
    null_badge = render_status_badge(
        f"{total_nulls:,} NULLs", "status-fresh" if total_nulls == 0 else "status-warning"
    )
    sql_badge = render_status_badge(f"Connected · {conn_status['latency_ms']} ms", "status-fresh")
    st.markdown(
        f"""
        <div class="surface-card">
            <div class="card-title">Freshness &amp; Data Quality</div>
            <div class="kv-list">
                <div class="kv-row">
                    <span class="kv-label">SQL Server Warehouse</span>
                    <span class="kv-value">{sql_badge}</span>
                </div>
                <div class="kv-row">
                    <span class="kv-label">Extraction Freshness</span>
                    <span class="kv-value">{format_timestamp(bounds.get("max_extracted_at"), tz_name)} {render_status_badge(ext_label, ext_cls)}</span>
                </div>
                <div class="kv-row">
                    <span class="kv-label">Observation Freshness</span>
                    <span class="kv-value">{format_timestamp(bounds.get("max_recorded_at"), tz_name)} {render_status_badge(obs_label, obs_cls)}</span>
                </div>
                <div class="kv-row">
                    <span class="kv-label">Monitored Coverage</span>
                    <span class="kv-value">{mon["total_cities"]} cities · {per_city_df["country"].nunique() if not per_city_df.empty and "country" in per_city_df.columns else 0} countries</span>
                </div>
                <div class="kv-row">
                    <span class="kv-label">Processed Hourly Records</span>
                    <span class="kv-value">{format_number(total_rows, integer=True)}</span>
                </div>
                <div class="kv-row">
                    <span class="kv-label">Daily Aggregation Counts</span>
                    <span class="kv-value">{format_number(total_daily, integer=True)}</span>
                </div>
                <div class="kv-row">
                    <span class="kv-label">Duplicate Key Groups</span>
                    <span class="kv-value">{dup_badge}</span>
                </div>
                <div class="kv-row">
                    <span class="kv-label">Missing Metric Cells</span>
                    <span class="kv-value">{null_badge}</span>
                </div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

with col_right:
    st.markdown('<div class="card-title">Database Table Statistics (WeatherDataWarehouse)</div>', unsafe_allow_html=True)
    st.dataframe(table_stats_df, use_container_width=True, hide_index=True)
    st.caption(
        f"Server: `{conn_status['server_name']}` · Login: `{conn_status['login_name']}` "
        f"({conn_status['credential_mode']}). `dbo.raw_weather` is empty by design because raw "
        "Open-Meteo JSON snapshots are archived on disk under `data/raw/`."
    )

# ---------------------------------------------------------------------------
# 4. City Coverage, Records per City & Column NULL Breakdown
# ---------------------------------------------------------------------------
render_section_title("Records per City & Column Missing-Value Audit")
c_chart, c_nulls = st.columns([1.25, 1.0])
with c_chart:
    st.plotly_chart(
        records_per_city_bar_chart(per_city_df, theme=active_theme),
        use_container_width=True,
        config=PLOTLY_CONFIG,
    )

with c_nulls:
    null_table = pd.DataFrame(
        [
            ("temperature_celsius", null_checks.get("null_temperature", 0)),
            ("relative_humidity_pct", null_checks.get("null_humidity", 0)),
            ("precipitation_mm", null_checks.get("null_precipitation", 0)),
            ("wind_speed_kmh", null_checks.get("null_wind_speed", 0)),
            ("weather_code", null_checks.get("null_weather_code", 0)),
        ],
        columns=["Column", "NULL Count"],
    )
    null_table["NULL %"] = (
        (null_table["NULL Count"] / total_rows * 100.0).round(3) if total_rows > 0 else 0.0
    )
    null_table["Status"] = null_table["NULL Count"].map(lambda n: "Clean" if n == 0 else "Has NULLs")
    st.dataframe(null_table, use_container_width=True, hide_index=True)

    if mon["cities_missing_coords"] > 0:
        st.caption(
            f"{mon['cities_missing_coords']} of {mon['total_cities']} cities in `dbo.cities` have NULL "
            "coordinates (verified fallback from `extraction/config.py` is active)."
        )

render_section_title("Per-City Date Coverage")
if not per_city_df.empty:
    cov_df = per_city_df.copy()
    cov_df["First Observation"] = cov_df["first_observation"].apply(
        lambda v: format_timestamp(v.to_pydatetime() if pd.notna(v) else None, tz_name)
    )
    cov_df["Latest Observation"] = cov_df["latest_observation"].apply(
        lambda v: format_timestamp(v.to_pydatetime() if pd.notna(v) else None, tz_name)
    )
    cov_df["Latest Extraction"] = cov_df["latest_extraction"].apply(
        lambda v: format_timestamp(v.to_pydatetime() if pd.notna(v) else None, tz_name)
    )
    cov_cols = ["city_name"] + (["country"] if "country" in cov_df.columns else []) + [
            "hourly_records",
            "daily_summary_count",
            "First Observation",
            "Latest Observation",
            "Latest Extraction",
    ]
    display_cov = cov_df[cov_cols].rename(
        columns={
            "city_name": "City",
            "country": "Country",
            "hourly_records": "Hourly Records",
            "daily_summary_count": "Daily Summaries",
        }
    )
    st.dataframe(display_cov, use_container_width=True, hide_index=True)

if af["available"] and af["recent_runs"]:
    render_section_title("Recent Airflow DAG Runs (Verified REST API)")
    st.dataframe(pd.DataFrame(af["recent_runs"]), use_container_width=True, hide_index=True)
