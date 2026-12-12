"""Automated offline unit, WCAG 2.2 AA contrast, and SQLite-backed integration tests for the dashboard."""
from __future__ import annotations

import py_compile
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import pandas as pd
import plotly.graph_objects as go
import pytest
import yaml
from sqlalchemy import create_engine, text

DASHBOARD_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = DASHBOARD_DIR.parent
sys.path.insert(0, str(DASHBOARD_DIR))

from components.charts import (
    build_city_color_map,
    city_comparison_bar_chart,
    daily_precipitation_bar_chart,
    humidity_trend_chart,
    multi_city_metric_series_chart,
    records_per_city_bar_chart,
    single_city_daily_temp_chart,
    single_city_hourly_metric_chart,
    temperature_trend_chart,
)
from components.metrics import (
    build_sparkline_svg,
    evaluate_extraction_freshness,
    evaluate_observation_freshness,
    format_number,
    format_timestamp,
    render_status_badge,
    wmo_code_label,
)
from services import airflow_client, database, queries


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _wcag_contrast(fg_hex: str, bg_hex: str) -> float:
    def _lum(rgb: tuple[int, int, int]) -> float:
        def _lin(c: int) -> float:
            s = c / 255.0
            return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4
        return 0.2126 * _lin(rgb[0]) + 0.7152 * _lin(rgb[1]) + 0.0722 * _lin(rgb[2])

    l1, l2 = _lum(_hex_to_rgb(fg_hex)), _lum(_hex_to_rgb(bg_hex))
    hi, lo = max(l1, l2), min(l1, l2)
    return round((hi + 0.05) / (lo + 0.05), 2)


@pytest.fixture()
def sample_warehouse_engine():
    """Create an in-memory SQLite database with attached `dbo` schema matching SQL Server."""
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(text("ATTACH DATABASE ':memory:' AS dbo"))
        conn.execute(
            text(
                """
                CREATE TABLE dbo.cities (
                    city_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    city_name TEXT NOT NULL,
                    city_key TEXT NOT NULL UNIQUE,
                    latitude REAL NULL,
                    longitude REAL NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE dbo.weather_clean (
                    weather_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    city_id INTEGER NOT NULL,
                    recorded_at TEXT NOT NULL,
                    temperature_celsius REAL NULL,
                    relative_humidity_pct REAL NULL,
                    precipitation_mm REAL NULL,
                    wind_speed_kmh REAL NULL,
                    weather_code INTEGER NULL,
                    extracted_at TEXT NOT NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE dbo.daily_summary (
                    summary_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    city_id INTEGER NOT NULL,
                    summary_date TEXT NOT NULL,
                    avg_temperature REAL NULL,
                    min_temperature REAL NULL,
                    max_temperature REAL NULL,
                    avg_humidity REAL NULL,
                    total_precipitation REAL NULL,
                    avg_wind_speed REAL NULL
                )
                """
            )
        )

        conn.execute(
            text(
                """
                INSERT INTO dbo.cities (city_id, city_name, city_key, latitude, longitude) VALUES
                (1, 'Cairo', 'cairo', NULL, NULL),
                (2, 'Aswan', 'aswan', 24.0889, 32.8998)
                """
            )
        )

        conn.execute(
            text(
                """
                INSERT INTO dbo.weather_clean
                    (city_id, recorded_at, temperature_celsius, relative_humidity_pct,
                     precipitation_mm, wind_speed_kmh, weather_code, extracted_at)
                VALUES
                (1, '2026-11-26T00:00:00+00:00', 18.0, 60.0, 0.0,  10.0, 0,    '2026-12-02T22:19:16+00:00'),
                (1, '2026-11-26T12:00:00+00:00', 26.0, 40.0, 0.5,  14.0, 2,    '2026-12-02T22:19:16+00:00'),
                (1, '2026-11-27T00:00:00+00:00', 19.0, 55.0, NULL, 12.0, NULL, '2026-12-02T22:19:16+00:00'),
                (2, '2026-11-26T00:00:00+00:00', 22.0, 30.0, 0.0,  8.0,  0,    '2026-12-02T22:19:17+00:00'),
                (2, '2026-11-27T12:00:00+00:00', 30.0, 20.0, 0.0,  16.0, 1,    '2026-12-02T22:19:17+00:00')
                """
            )
        )

        conn.execute(
            text(
                """
                INSERT INTO dbo.daily_summary
                    (city_id, summary_date, avg_temperature, min_temperature, max_temperature,
                     avg_humidity, total_precipitation, avg_wind_speed)
                VALUES
                (1, '2026-11-26', 22.0, 18.0, 26.0, 50.0, 0.5, 12.0),
                (1, '2026-11-27', 19.0, 19.0, 19.0, 55.0, 0.0, 12.0),
                (2, '2026-11-26', 22.0, 22.0, 22.0, 30.0, 0.0, 8.0),
                (2, '2026-11-27', 30.0, 30.0, 30.0, 20.0, 0.0, 16.0)
                """
            )
        )
    yield engine
    engine.dispose()


# ---------------------------------------------------------------------------
# 1. Static SQL, Security & Credentials Tests
# ---------------------------------------------------------------------------

def test_no_select_star_in_dashboard_queries():
    src = (DASHBOARD_DIR / "services" / "queries.py").read_text(encoding="utf-8")
    code_only = re.sub(r'^""".*?"""', "", src, count=1, flags=re.S)
    assert not re.search(r"SELECT\s+\*", code_only, re.IGNORECASE)


def test_new_sql_scripts_are_non_destructive_and_match_verified_coords():
    for name in ("03_backfill_city_coordinates.sql", "04_create_dashboard_readonly_user.sql"):
        sql = (REPO_ROOT / "database" / "sql" / name).read_text(encoding="utf-8")
        code = re.sub(r"/\*.*?\*/", "", sql, flags=re.S)
        code = re.sub(r"--[^\n]*", "", code)
        assert not re.search(r"\b(DROP|TRUNCATE|DELETE)\b", code, re.IGNORECASE)

    sys.path.insert(0, str(REPO_ROOT / "extraction"))
    import config as extraction_config  # noqa: PLC0415

    for city_key, meta in extraction_config.CITIES.items():
        lat, lon = queries.VERIFIED_CITY_COORDINATES[city_key]
        assert lat == pytest.approx(meta["latitude"])
        assert lon == pytest.approx(meta["longitude"])


def test_error_sanitization_strips_credentials():
    exc = RuntimeError(
        "pyodbc.Error: mssql+pyodbc://sa:SuperSecret99!@mssql:1433/WeatherDataWarehouse "
        "UID=sa;PWD=SuperSecret99!;"
    )
    safe = database.sanitize_error(exc)
    assert "SuperSecret99!" not in safe
    assert "***" in safe


def test_connection_url_prefers_readonly_account(monkeypatch):
    monkeypatch.setenv("DB_AUTH", "sql")
    monkeypatch.setenv("DB_SERVER", "mssql")
    monkeypatch.setenv("DB_PORT", "1433")
    monkeypatch.setenv("DB_NAME", "WeatherDataWarehouse")
    monkeypatch.setenv("DB_USER", "sa")
    monkeypatch.setenv("DB_PASSWORD", "SaPass123!")
    monkeypatch.setenv("DASHBOARD_DB_USER", "weather_dashboard_ro")
    monkeypatch.setenv("DASHBOARD_DB_PASSWORD", "RoPass123!")

    url = database.build_connection_url()
    assert url.username == "weather_dashboard_ro"
    assert url.password == "RoPass123!"
    assert url.host == "mssql"
    assert url.port == 1433
    assert url.query["ApplicationIntent"] == "ReadOnly"

    monkeypatch.setenv("DASHBOARD_DB_PASSWORD", "")
    url_fallback = database.build_connection_url()
    assert url_fallback.username == "sa"
    assert url_fallback.password == "SaPass123!"


# ---------------------------------------------------------------------------
# 2. Query, KPI, Pagination, Search, Sort & Monitoring Tests
# ---------------------------------------------------------------------------

def test_cities_and_coordinate_fallback(sample_warehouse_engine):
    df = queries.query_cities(sample_warehouse_engine)
    assert len(df) == 2
    cairo = df.loc[df["city_key"] == "cairo"].iloc[0]
    aswan = df.loc[df["city_key"] == "aswan"].iloc[0]
    assert cairo["latitude"] == pytest.approx(30.0444)
    assert cairo["longitude"] == pytest.approx(31.2357)
    assert cairo["coord_source"] == "verified_config"
    assert aswan["coord_source"] == "database"


def test_date_bounds_and_overview_kpis(sample_warehouse_engine):
    bounds = queries.query_date_bounds(sample_warehouse_engine)
    assert bounds["min_date"] == date(2026, 11, 26)
    assert bounds["max_date"] == date(2026, 11, 27)
    assert bounds["total_hourly_records"] == 5
    assert bounds["total_daily_summaries"] == 4

    kpis = queries.query_overview_kpis(
        sample_warehouse_engine, [1, 2], date(2026, 11, 26), date(2026, 11, 27)
    )
    assert kpis["monitored_cities"] == 2
    assert kpis["total_records"] == 5
    assert kpis["avg_temperature"] == pytest.approx(23.0)
    assert kpis["min_temperature"] == pytest.approx(18.0)
    assert kpis["max_temperature"] == pytest.approx(30.0)
    assert kpis["total_precipitation"] == pytest.approx(0.5)

    empty = queries.query_overview_kpis(
        sample_warehouse_engine, [], date(2026, 11, 26), date(2026, 11, 27)
    )
    assert empty["total_records"] == 0
    assert empty["avg_temperature"] is None

    oor = queries.query_overview_kpis(
        sample_warehouse_engine, [1], date(2025, 1, 1), date(2025, 1, 2)
    )
    assert oor["total_records"] == 0
    assert oor["total_precipitation"] is None


def test_series_comparison_monitoring_and_explorer(sample_warehouse_engine):
    daily = queries.query_daily_series(
        sample_warehouse_engine, [1, 2], date(2026, 11, 26), date(2026, 11, 27)
    )
    assert len(daily) == 4

    hourly = queries.query_hourly_series(
        sample_warehouse_engine, [1, 2], date(2026, 11, 26), date(2026, 11, 27)
    )
    assert len(hourly) == 5

    comp = queries.query_city_comparison_summary(
        sample_warehouse_engine, [1, 2], date(2026, 11, 26), date(2026, 11, 27)
    )
    assert set(comp["city_name"]) == {"Cairo", "Aswan"}

    latest = queries.query_latest_city_observations(
        sample_warehouse_engine, [1, 2], date(2026, 11, 26), date(2026, 11, 27)
    )
    assert len(latest) == 2

    mon = queries.query_pipeline_monitoring(sample_warehouse_engine)
    assert mon["hourly_duplicate_groups"] == 0
    assert mon["daily_duplicate_groups"] == 0
    assert mon["null_checks"]["null_precipitation"] == 1
    assert mon["null_checks"]["null_weather_code"] == 1
    assert mon["cities_missing_coords"] == 1

    count = queries.query_explorer_count(
        sample_warehouse_engine, [1, 2], date(2026, 11, 26), date(2026, 11, 27)
    )
    assert count == 5

    aswan_count = queries.query_explorer_count(
        sample_warehouse_engine, [1, 2], date(2026, 11, 26), date(2026, 11, 27), search_text="aswan"
    )
    assert aswan_count == 2

    page1 = queries.query_explorer_page(
        sample_warehouse_engine,
        city_ids=[1, 2],
        start_date=date(2026, 11, 26),
        end_date=date(2026, 11, 27),
        columns=["recorded_at", "city_name", "temperature_celsius", "INJECTED_BAD_COL"],
        limit=2,
        offset=0,
        sort_desc=True,
        sort_col="temperature_celsius",
        search_text="aswan",
    )
    assert len(page1) == 2
    assert list(page1.columns) == ["recorded_at", "city_name", "temperature_celsius"]
    assert list(page1["temperature_celsius"]) == [30.0, 22.0]
    assert set(page1["city_name"]) == {"Aswan"}

    fallback_page = queries.query_explorer_page(
        sample_warehouse_engine,
        city_ids=[1, 2],
        start_date=date(2026, 11, 26),
        end_date=date(2026, 11, 27),
        columns=["recorded_at", "city_name"],
        limit=2,
        offset=0,
        sort_col="1; DROP TABLE dbo.cities;--",
    )
    assert len(fallback_page) == 2


# ---------------------------------------------------------------------------
# 3. Chart Rendering, Dynamic Colors, Sparklines & Freshness Helpers
# ---------------------------------------------------------------------------

def test_all_charts_render_populated_and_empty(sample_warehouse_engine):
    daily = queries.query_daily_series(
        sample_warehouse_engine, [1, 2], date(2026, 11, 26), date(2026, 11, 27)
    )
    hourly = queries.query_hourly_series(
        sample_warehouse_engine, [1, 2], date(2026, 11, 26), date(2026, 11, 27)
    )
    comp = queries.query_city_comparison_summary(
        sample_warehouse_engine, [1, 2], date(2026, 11, 26), date(2026, 11, 27)
    )
    mon = queries.query_pipeline_monitoring(sample_warehouse_engine)
    empty = pd.DataFrame()

    for fig in [
        temperature_trend_chart(daily, "Daily"),
        temperature_trend_chart(hourly, "Hourly", "Africa/Cairo"),
        temperature_trend_chart(empty, "Daily"),
        city_comparison_bar_chart(comp),
        city_comparison_bar_chart(empty),
        humidity_trend_chart(daily, "Daily"),
        humidity_trend_chart(hourly, "Hourly", "Africa/Cairo"),
        humidity_trend_chart(empty, "Daily"),
        single_city_daily_temp_chart(daily[daily["city_name"] == "Cairo"], "Cairo"),
        single_city_daily_temp_chart(empty, "Cairo"),
        single_city_hourly_metric_chart(
            hourly[hourly["city_name"] == "Cairo"],
            "relative_humidity_pct",
            "Humidity (%)",
            "Test",
        ),
        single_city_hourly_metric_chart(empty, "relative_humidity_pct", "Humidity (%)", "Test"),
        daily_precipitation_bar_chart(daily[daily["city_name"] == "Cairo"], "Cairo"),
        daily_precipitation_bar_chart(empty, "Cairo"),
        multi_city_metric_series_chart(daily, "avg_humidity", "Humidity (%)", "Test"),
        multi_city_metric_series_chart(empty, "avg_humidity", "Humidity (%)", "Test"),
        records_per_city_bar_chart(mon["per_city"]),
        records_per_city_bar_chart(empty),
    ]:
        assert isinstance(fig, go.Figure)


def test_dynamic_city_color_map_and_sparkline_svg():
    cmap = build_city_color_map(["Luxor", "Giza", "Suez"], theme="dark")
    assert set(cmap.keys()) == {"Luxor", "Giza", "Suez"}
    assert all(c.startswith("#") for c in cmap.values())

    svg_dark = build_sparkline_svg([18.0, 21.5, 24.0, 22.0], theme="dark")
    assert svg_dark.startswith("<svg") and "#FAFAFA" in svg_dark

    svg_light = build_sparkline_svg([18.0, 21.5, 24.0], theme="light")
    assert svg_light.startswith("<svg") and "#171717" in svg_light

    assert build_sparkline_svg([20.0]) == ""
    assert build_sparkline_svg(None) == ""


def test_freshness_formatting_and_accessible_badges():
    now = datetime(2026, 12, 11, 12, 0, tzinfo=timezone.utc)
    lbl, cls, _ = evaluate_extraction_freshness(now - timedelta(hours=4), now_utc=now)
    assert lbl == "Fresh" and cls == "status-fresh"

    lbl_obs, cls_obs, _ = evaluate_observation_freshness(now - timedelta(days=5), now_utc=now)
    assert lbl_obs == "5-day archive buffer" and cls_obs == "status-fresh"

    lbl_stale, cls_stale, _ = evaluate_extraction_freshness(now - timedelta(days=5), now_utc=now)
    assert lbl_stale == "Stale" and cls_stale == "status-stale"

    assert format_timestamp(now, "UTC") == "2026-12-11 12:00 UTC"
    assert format_timestamp(now, "Africa/Cairo").startswith("2026-12-11 14:00")
    assert format_number(None) == "N/A"
    assert format_number(3600, integer=True) == "3,600"
    assert wmo_code_label(0) == "Clear sky"

    # Badges include non-color indicator symbols
    assert "✓" in render_status_badge("Fresh", "status-fresh")
    assert "▲" in render_status_badge("Delayed", "status-warning")
    assert "✕" in render_status_badge("Stale", "status-stale")


# ---------------------------------------------------------------------------
# 4. Airflow Client & Infrastructure Configuration Tests
# ---------------------------------------------------------------------------

def test_airflow_client_never_fabricates_when_unconfigured():
    res = airflow_client.fetch_airflow_status_live(username="", password="")
    assert res["available"] is False
    assert res["configured"] is False
    assert res["recent_runs"] == []
    assert res["latest_tasks"] == []


def test_airflow_client_parses_verified_api_response():
    dag_resp = MagicMock(json=lambda: {"dag_id": "weather_pipeline_dag", "is_paused": False, "is_active": True})
    runs_resp = MagicMock(json=lambda: {"dag_runs": [{"dag_run_id": "scheduled__2026-12-10", "state": "success"}]})
    tasks_resp = MagicMock(json=lambda: {"task_instances": [{"task_id": "extract_weather_data", "state": "success", "try_number": 1, "duration": 4.2}]})

    with patch.object(airflow_client.requests, "get", side_effect=[dag_resp, runs_resp, tasks_resp]):
        res = airflow_client.fetch_airflow_status_live(
            api_url="http://airflow-webserver:8080",
            dag_id="weather_pipeline_dag",
            username="admin",
            password="secret",
        )
    assert res["available"] is True
    assert res["dag_info"]["is_paused"] is False
    assert len(res["recent_runs"]) == 1
    assert res["latest_tasks"][0]["task_id"] == "extract_weather_data"


def test_compose_dockerfile_and_preserved_fixes():
    compose = yaml.safe_load((REPO_ROOT / "compose.yaml").read_text(encoding="utf-8"))
    services = compose["services"]
    for expected in (
        "postgres",
        "mssql",
        "mssql-init",
        "airflow-init",
        "airflow-webserver",
        "airflow-scheduler",
        "dashboard",
    ):
        assert expected in services

    dash = services["dashboard"]
    assert dash["environment"]["DB_SERVER"] == "mssql"
    assert dash["environment"]["DB_PORT"] == "1433"
    assert dash["environment"]["DB_NAME"] == "WeatherDataWarehouse"
    assert any("127.0.0.1:" in p and ":8501" in p for p in dash["ports"])
    assert "healthcheck" in dash
    assert "mssql" in dash["depends_on"]
    assert "mssql-init" in dash["depends_on"]

    meta_src = (REPO_ROOT / "orchestration" / "metadata_url.py").read_text(encoding="utf-8")
    assert 'print(metadata_url(), end="")' in meta_src

    df_src = (DASHBOARD_DIR / "Dockerfile").read_text(encoding="utf-8")
    assert "microsoft-prod.list" in df_src
    assert "msodbcsql18" in df_src
    assert "ODBC Driver 18 for SQL Server" in df_src

    for py_file in DASHBOARD_DIR.rglob("*.py"):
        py_compile.compile(str(py_file), doraise=True)


# ---------------------------------------------------------------------------
# 5. Centralized Theme Tokens, WCAG 2.2 AA Contrast & BaseWeb Selector Tests
# ---------------------------------------------------------------------------

def test_theme_tokens_and_wcag_aa_contrast():
    from components import theme as theme_mod  # noqa: PLC0415

    assert theme_mod.DEFAULT_THEME == "dark"
    assert theme_mod.resolve_initial_theme() == "dark"
    assert theme_mod.resolve_initial_theme(session_theme="light") == "light"
    assert theme_mod.resolve_initial_theme(session_theme="dark", query_theme="light") == "light"
    assert theme_mod.resolve_initial_theme(query_theme="invalid") == "dark"

    dark = theme_mod.get_palette("dark")
    assert dark["bg"] == "#000000"
    assert dark["sidebar"] == "#0A0A0A"
    assert dark["surface"] == "#111111"
    assert dark["input_bg"] == "#171717"
    assert dark["text_main"] == "#FAFAFA"
    assert dark["text_secondary"] == "#A1A1AA"
    assert dark["border"] == "#333333"
    assert dark["tag_bg"] == "#262626"
    assert dark["tag_text"] == "#FAFAFA"
    assert dark["hover_bg"] == "#262626"
    assert dark["btn_primary_bg"] == "#FAFAFA"
    assert dark["btn_primary_text"] == "#000000"

    light = theme_mod.get_palette("light")
    assert light["bg"] == "#FAFAFA"
    assert light["sidebar"] == "#FFFFFF"
    assert light["surface"] == "#FFFFFF"
    assert light["input_bg"] == "#FFFFFF"
    assert light["text_main"] == "#171717"
    assert light["text_secondary"] == "#525252"
    assert light["border"] == "#D4D4D4"
    assert light["tag_bg"] == "#E5E5E5"
    assert light["tag_text"] == "#171717"
    assert light["hover_bg"] == "#F0F0F0"
    assert light["btn_primary_bg"] == "#171717"
    assert light["btn_primary_text"] == "#FFFFFF"

    # WCAG 2.2 AA: >= 4.5:1 for all normal text pairs across both themes
    for mode, p in (("dark", dark), ("light", light)):
        text_pairs = [
            ("primary_on_bg", p["text_main"], p["bg"]),
            ("primary_on_sidebar", p["text_main"], p["sidebar"]),
            ("primary_on_surface", p["text_main"], p["surface"]),
            ("primary_on_input", p["text_main"], p["input_bg"]),
            ("primary_on_hover", p["text_main"], p["hover_bg"]),
            ("secondary_on_bg", p["text_secondary"], p["bg"]),
            ("secondary_on_sidebar", p["text_secondary"], p["sidebar"]),
            ("secondary_on_surface", p["text_secondary"], p["surface"]),
            ("secondary_on_input", p["text_secondary"], p["input_bg"]),
            ("tag_text_on_tag_bg", p["tag_text"], p["tag_bg"]),
            ("btn_primary", p["btn_primary_text"], p["btn_primary_bg"]),
            ("btn_secondary", p["btn_secondary_text"], p["btn_secondary_bg"]),
            ("status_success", p["success"], p["success_bg"]),
            ("status_warning", p["warning"], p["warning_bg"]),
            ("status_error", p["error"], p["error_bg"]),
        ]
        for label, fg, bg in text_pairs:
            ratio = _wcag_contrast(fg, bg)
            assert ratio >= 4.5, f"[{mode}] {label} ({fg} on {bg}) contrast {ratio} < 4.5"

    # config.toml must default to dark without white primaryColor (prevents white-on-white tags)
    cfg = (DASHBOARD_DIR / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    assert 'base = "dark"' in cfg
    assert 'backgroundColor = "#000000"' in cfg
    assert 'primaryColor = "#FAFAFA"' not in cfg


def test_theme_css_covers_all_streamlit_and_baseweb_components():
    from components import theme as theme_mod  # noqa: PLC0415

    for mode in ("dark", "light"):
        css = theme_mod.build_theme_css(mode)
        for required_selector in (
            'span[data-baseweb="tag"]',
            '[data-testid="stDateInput"] [data-baseweb="input"]',
            '[data-baseweb="calendar"]',
            '[data-baseweb="popover"]',
            '[data-baseweb="menu"]',
            '[data-testid="stSelectbox"] [data-baseweb="select"]',
            '[data-testid="stWidgetLabel"]',
            '[data-testid="stIconMaterial"]',
            '[data-testid="stRadio"]',
            '[data-testid="stCheckbox"]',
            '[data-testid="stBaseButton-secondary"]',
            '[data-testid="stBaseButton-primary"]',
            '[data-testid="stTooltipContent"]',
            '[data-testid="stDataFrame"]',
            "--gdg-bg-cell",
        ):
            assert required_selector in css, f"Missing selector {required_selector} in {mode} CSS"


def test_charts_adapt_to_dark_and_light_themes(sample_warehouse_engine):
    daily = queries.query_daily_series(
        sample_warehouse_engine, [1, 2], date(2026, 11, 26), date(2026, 11, 27)
    )
    comp = queries.query_city_comparison_summary(
        sample_warehouse_engine, [1, 2], date(2026, 11, 26), date(2026, 11, 27)
    )
    fig_dark = temperature_trend_chart(daily, "Daily", theme="dark")
    fig_light = temperature_trend_chart(daily, "Daily", theme="light")
    assert fig_dark.layout.paper_bgcolor == "#111111"
    assert fig_light.layout.paper_bgcolor == "#FFFFFF"
    assert fig_dark.layout.xaxis.tickfont.color == "#A1A1AA"
    assert fig_light.layout.xaxis.tickfont.color == "#525252"

    bar_dark = city_comparison_bar_chart(comp, theme="dark")
    bar_light = city_comparison_bar_chart(comp, theme="light")
    assert bar_dark.layout.paper_bgcolor == "#111111"
    assert bar_light.layout.paper_bgcolor == "#FFFFFF"


def test_table_statistics_query(sample_warehouse_engine):
    stats = queries.query_table_statistics(sample_warehouse_engine)
    assert list(stats["Table"]) == [
        "dbo.cities",
        "dbo.weather_clean",
        "dbo.daily_summary",
        "dbo.staging_weather",
        "dbo.raw_weather",
    ]
    row_map = dict(zip(stats["Table"], stats["Rows"]))
    assert row_map["dbo.cities"] == 2
    assert row_map["dbo.weather_clean"] == 5
    assert row_map["dbo.daily_summary"] == 4


# ---------------------------------------------------------------------------
# 6. International 10-City / 6-Country Expansion Tests
# ---------------------------------------------------------------------------

def test_verified_cities_and_countries_match_extraction_config():
    sys.path.insert(0, str(REPO_ROOT / "extraction"))
    import config as extraction_config  # noqa: PLC0415

    assert len(extraction_config.CITIES) == 10
    countries = {meta["country"] for meta in extraction_config.CITIES.values()}
    assert countries == {
        "Egypt",
        "Saudi Arabia",
        "United Arab Emirates",
        "Japan",
        "United States",
        "Germany",
    }

    for city_key, meta in extraction_config.CITIES.items():
        assert city_key in queries.VERIFIED_CITY_COORDINATES
        assert city_key in queries.VERIFIED_CITY_COUNTRIES
        assert queries.VERIFIED_CITY_COUNTRIES[city_key] == meta["country"]
        lat, lon = queries.VERIFIED_CITY_COORDINATES[city_key]
        assert lat == pytest.approx(meta["latitude"])
        assert lon == pytest.approx(meta["longitude"])


def test_ten_city_color_palettes_are_unique_and_wcag_accessible():
    from components import charts as charts_mod  # noqa: PLC0415

    assert len(charts_mod._SERIES_PALETTE_DARK) >= 10
    assert len(charts_mod._SERIES_PALETTE_LIGHT) >= 10
    for c in charts_mod._SERIES_PALETTE_DARK:
        assert _wcag_contrast(c, "#111111") >= 3.0
    for c in charts_mod._SERIES_PALETTE_LIGHT:
        assert _wcag_contrast(c, "#FFFFFF") >= 3.0

    names = [
        "Cairo", "Alexandria", "Mansoura", "Aswan", "Port Said",
        "Makkah", "Dubai", "Tokyo", "Houston, Texas", "Berlin",
    ]
    dark_map = build_city_color_map(names, theme="dark")
    light_map = build_city_color_map(names, theme="light")
    assert len(set(dark_map.values())) == 10
    assert len(set(light_map.values())) == 10


def test_country_column_queries_search_and_sort():
    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(text("ATTACH DATABASE ':memory:' AS dbo"))
        conn.execute(
            text(
                """
                CREATE TABLE dbo.cities (
                    city_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    city_name TEXT NOT NULL,
                    city_key TEXT NOT NULL UNIQUE,
                    country TEXT NULL,
                    latitude REAL NULL,
                    longitude REAL NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE dbo.weather_clean (
                    weather_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    city_id INTEGER NOT NULL,
                    recorded_at TEXT NOT NULL,
                    temperature_celsius REAL NULL,
                    relative_humidity_pct REAL NULL,
                    precipitation_mm REAL NULL,
                    wind_speed_kmh REAL NULL,
                    weather_code INTEGER NULL,
                    extracted_at TEXT NOT NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                CREATE TABLE dbo.daily_summary (
                    summary_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    city_id INTEGER NOT NULL,
                    summary_date TEXT NOT NULL,
                    avg_temperature REAL NULL,
                    min_temperature REAL NULL,
                    max_temperature REAL NULL,
                    avg_humidity REAL NULL,
                    total_precipitation REAL NULL,
                    avg_wind_speed REAL NULL
                )
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO dbo.cities (city_id, city_name, city_key, country, latitude, longitude) VALUES
                (1, 'Cairo', 'cairo', 'Egypt', 30.0444, 31.2357),
                (2, 'Tokyo', 'tokyo', 'Japan', 35.6762, 139.6503),
                (3, 'Berlin', 'berlin', 'Germany', 52.5200, 13.4050)
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO dbo.weather_clean
                    (city_id, recorded_at, temperature_celsius, relative_humidity_pct,
                     precipitation_mm, wind_speed_kmh, weather_code, extracted_at)
                VALUES
                (1, '2026-11-26T00:00:00+00:00', 20.0, 55.0, 0.0, 10.0, 0, '2026-12-02T12:00:00+00:00'),
                (2, '2026-11-26T00:00:00+00:00', 12.0, 70.0, 1.2, 14.0, 61, '2026-12-02T12:00:00+00:00'),
                (3, '2026-11-26T00:00:00+00:00', 5.0,  82.0, 0.4, 18.0, 3, '2026-12-02T12:00:00+00:00')
                """
            )
        )
        conn.execute(
            text(
                """
                INSERT INTO dbo.daily_summary
                    (city_id, summary_date, avg_temperature, min_temperature, max_temperature,
                     avg_humidity, total_precipitation, avg_wind_speed)
                VALUES
                (1, '2026-11-26', 20.0, 20.0, 20.0, 55.0, 0.0, 10.0),
                (2, '2026-11-26', 12.0, 12.0, 12.0, 70.0, 1.2, 14.0),
                (3, '2026-11-26', 5.0,  5.0,  5.0,  82.0, 0.4, 18.0)
                """
            )
        )

    cities = queries.query_cities(engine)
    assert set(cities["country"]) == {"Egypt", "Japan", "Germany"}

    cnt = queries.query_explorer_count(engine, [1, 2, 3], date(2026, 11, 26), date(2026, 11, 26), search_text="japan")
    assert cnt == 1

    page = queries.query_explorer_page(
        engine,
        city_ids=[1, 2, 3],
        start_date=date(2026, 11, 26),
        end_date=date(2026, 11, 26),
        columns=("recorded_at", "city_name", "country", "temperature_celsius"),
        sort_col="country",
        sort_desc=False,
    )
    assert list(page["country"]) == ["Egypt", "Germany", "Japan"]

    comp = queries.query_city_comparison_summary(engine, [1, 2, 3], date(2026, 11, 26), date(2026, 11, 26))
    assert "country" in comp.columns
    assert set(comp["country"]) == {"Egypt", "Japan", "Germany"}

    mon = queries.query_pipeline_monitoring(engine)
    assert "country" in mon["per_city"].columns
    engine.dispose()


# ---------------------------------------------------------------------------
# 7. Multi-City Time-Series Focus Mode & City Selection Limit Tests
# ---------------------------------------------------------------------------

def test_contrasting_default_cities_and_focus_state_logic():
    from components.focus_controls import (  # noqa: PLC0415
        MAX_COMPARE_CITIES,
        MODE_ALL,
        MODE_COMPARE,
        MODE_SINGLE,
        reconcile_focus_state,
        resolve_active_cities,
        select_contrasting_default_cities,
    )

    summary = pd.DataFrame(
        [
            {"city_name": "Berlin", "avg_temperature": 5.2},
            {"city_name": "Tokyo", "avg_temperature": 12.4},
            {"city_name": "Alexandria", "avg_temperature": 19.1},
            {"city_name": "Cairo", "avg_temperature": 21.5},
            {"city_name": "Houston, Texas", "avg_temperature": 23.0},
            {"city_name": "Dubai", "avg_temperature": 28.4},
            {"city_name": "Makkah", "avg_temperature": 31.8},
        ]
    )
    avail = sorted(summary["city_name"].tolist())

    defaults = select_contrasting_default_cities(avail, summary_df=summary)
    assert len(defaults) == MAX_COMPARE_CITIES == 3
    # Coolest (Berlin), median (Cairo), warmest (Makkah)
    assert defaults[0] == "Berlin"
    assert defaults[-1] == "Makkah"
    assert len(set(defaults)) == 3

    # Fewer than 3 cities returns all available without error
    assert select_contrasting_default_cities(["Berlin", "Tokyo"], summary_df=summary) == ["Berlin", "Tokyo"]
    assert select_contrasting_default_cities([], summary_df=summary) == []

    # Reconcile defaults and mode switches
    mode, single, compare = reconcile_focus_state(None, avail, None, None, summary_df=summary)
    assert mode == MODE_COMPARE
    assert compare == defaults
    assert single == defaults[0]

    # Single City returns exactly 1 city
    assert resolve_active_cities(MODE_SINGLE, avail, "Tokyo", compare) == ["Tokyo"]
    # Compare Cities caps strictly at 3 even if >3 passed
    capped = resolve_active_cities(MODE_COMPARE, avail, "Tokyo", ["Berlin", "Tokyo", "Cairo", "Dubai"])
    assert len(capped) == 3
    assert capped == ["Berlin", "Tokyo", "Cairo"]
    # All Cities returns every globally selected city without cap
    all_cities = resolve_active_cities(MODE_ALL, avail, "Tokyo", compare)
    assert all_cities == avail

    # Future city additions work dynamically without code changes
    future_avail = avail + ["Reykjavik", "Singapore"]
    assert resolve_active_cities(MODE_ALL, future_avail, "Reykjavik", compare) == future_avail


def test_consistent_city_colors_across_metrics_and_segmented_control_css():
    from components import theme as theme_mod  # noqa: PLC0415

    all_names = ["Berlin", "Cairo", "Dubai", "Makkah", "Tokyo"]
    cmap = build_city_color_map(all_names, theme="dark")

    df = pd.DataFrame(
        [
            {"city_name": "Berlin", "summary_date": pd.Timestamp("2026-11-26"), "avg_temperature": 5.0, "avg_humidity": 80.0, "total_precipitation": 1.2, "avg_wind_speed": 15.0},
            {"city_name": "Tokyo", "summary_date": pd.Timestamp("2026-11-26"), "avg_temperature": 12.0, "avg_humidity": 65.0, "total_precipitation": 0.4, "avg_wind_speed": 12.0},
            {"city_name": "Makkah", "summary_date": pd.Timestamp("2026-11-26"), "avg_temperature": 31.0, "avg_humidity": 30.0, "total_precipitation": 0.0, "avg_wind_speed": 10.0},
        ]
    )
    fig_temp = multi_city_metric_series_chart(df, "avg_temperature", "Temperature (°C)", "Temp", theme="dark", color_map=cmap)
    fig_wind = multi_city_metric_series_chart(df, "avg_wind_speed", "Wind Speed (km/h)", "Wind", theme="dark", color_map=cmap)

    temp_colors = {t.name: t.line.color for t in fig_temp.data}
    wind_colors = {t.name: t.line.color for t in fig_wind.data}
    assert temp_colors == wind_colors
    for city, col in temp_colors.items():
        assert col == cmap[city]

    # Segmented control CSS must be present in both Dark and Light Mode
    for mode in ("dark", "light"):
        css = theme_mod.build_theme_css(mode)
        assert '[data-testid="stSegmentedControl"]' in css
