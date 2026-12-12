"""Page 1: Overview — Minimalist monochrome Global Weather Analytics overview."""
from __future__ import annotations

from typing import List

import pandas as pd
import streamlit as st

from components.charts import (
    PLOTLY_CONFIG,
    city_comparison_bar_chart,
    humidity_trend_chart,
    temperature_trend_chart,
)
from components.filters import render_sidebar_filters
from components.metrics import (
    format_number,
    format_timestamp,
    load_custom_css,
    render_header,
    render_kpi_card,
    render_ranked_city_list,
    render_section_title,
)
from services.database import sanitize_error
from services.queries import (
    get_city_comparison_summary,
    get_daily_series,
    get_hourly_series,
    get_overview_kpis,
)

st.set_page_config(
    page_title="Global Weather Analytics",
    page_icon="▪",
    layout="wide",
    initial_sidebar_state="expanded",
)

active_theme = load_custom_css()

state = render_sidebar_filters(
    show_city_multiselect=True,
    show_date_range=True,
    show_granularity=True,
)
if state is None:
    st.stop()

last_update_str = format_timestamp(state.bounds.get("max_extracted_at"), state.timezone_name)
render_header(
    title="Global Weather Analytics",
    subtitle="DEPI | Data Engineering Track · Automated International Weather Data Warehouse",
    last_update_label=last_update_str,
    toggle_key="overview",
)

if not state.selected_city_ids:
    st.warning("Select at least one city in the sidebar to display weather analytics.")
    st.stop()

if state.start_date is None or state.end_date is None:
    st.info("No weather observations are loaded yet. Run the Airflow ETL pipeline to populate SQL Server.")
    st.stop()

try:
    kpis = get_overview_kpis(state.selected_city_ids, state.start_date, state.end_date)
    daily_df = get_daily_series(state.selected_city_ids, state.start_date, state.end_date)
    city_summary_df = get_city_comparison_summary(state.selected_city_ids, state.start_date, state.end_date)
    trend_df = (
        get_hourly_series(state.selected_city_ids, state.start_date, state.end_date)
        if state.granularity == "Hourly"
        else daily_df
    )
except Exception as exc:  # noqa: BLE001
    st.error("Failed to load weather analytics from SQL Server.")
    st.caption(f"Details: {sanitize_error(exc)}")
    st.stop()

if kpis["total_records"] == 0:
    st.info(
        f"No weather records match the selected filters "
        f"({state.start_date.isoformat()} to {state.end_date.isoformat()})."
    )
    st.stop()


def _daily_sparkline(df: pd.DataFrame, col: str, agg: str = "mean", tail: int = 30) -> List[float]:
    if df.empty or col not in df.columns:
        return []
    grouped = df.groupby("summary_date", as_index=False)[col].agg(agg).sort_values("summary_date")
    return grouped[col].dropna().tail(tail).astype(float).tolist()


# ---------------------------------------------------------------------------
# 1. Six Monochrome KPI Cards with Real Historical Sparklines (2 x 3 grid)
# ---------------------------------------------------------------------------
window_label = f"{state.start_date.strftime('%b %d')} – {state.end_date.strftime('%b %d, %Y')}"
r1_c1, r1_c2, r1_c3 = st.columns(3)
with r1_c1:
    render_kpi_card(
        label="Average Temperature",
        value=format_number(kpis["avg_temperature"], 1, "°C"),
        pill=f"{kpis['monitored_cities']} cities · {len(state.selected_countries)} {'country' if len(state.selected_countries) == 1 else 'countries'}",
        subtext=f"Mean across {window_label}",
        sparkline_values=_daily_sparkline(daily_df, "avg_temperature", "mean"),
        theme=active_theme,
    )
with r1_c2:
    render_kpi_card(
        label="Maximum Temperature",
        value=format_number(kpis["max_temperature"], 1, "°C"),
        pill="Peak",
        subtext="Highest recorded hourly reading",
        sparkline_values=_daily_sparkline(daily_df, "max_temperature", "max"),
        theme=active_theme,
    )
with r1_c3:
    render_kpi_card(
        label="Minimum Temperature",
        value=format_number(kpis["min_temperature"], 1, "°C"),
        pill="Low",
        subtext="Lowest recorded hourly reading",
        sparkline_values=_daily_sparkline(daily_df, "min_temperature", "min"),
        theme=active_theme,
    )

st.markdown('<div style="height:0.65rem;"></div>', unsafe_allow_html=True)

r2_c1, r2_c2, r2_c3 = st.columns(3)
with r2_c1:
    render_kpi_card(
        label="Average Humidity",
        value=format_number(kpis["avg_humidity"], 1, "%"),
        pill="Relative",
        subtext="Mean relative humidity across selection",
        sparkline_values=_daily_sparkline(daily_df, "avg_humidity", "mean"),
        theme=active_theme,
    )
with r2_c2:
    render_kpi_card(
        label="Total Precipitation",
        value=format_number(kpis["total_precipitation"], 1, "mm"),
        pill="Cumulative",
        subtext="Sum of hourly precipitation",
        sparkline_values=_daily_sparkline(daily_df, "total_precipitation", "sum"),
        theme=active_theme,
    )
with r2_c3:
    render_kpi_card(
        label="Average Wind Speed",
        value=format_number(kpis["avg_wind_speed"], 1, "km/h"),
        pill=f"{format_number(kpis['total_records'], integer=True)} obs",
        subtext="Mean wind speed across selection",
        sparkline_values=_daily_sparkline(daily_df, "avg_wind_speed", "mean"),
        theme=active_theme,
    )

# ---------------------------------------------------------------------------
# 2. Primary Temperature Trend Chart (Ref 1 & 2 Monochrome Style)
# ---------------------------------------------------------------------------
render_section_title("Temperature Trend")
st.plotly_chart(
    temperature_trend_chart(
        trend_df,
        granularity=state.granularity,
        tz_name=state.timezone_name,
        theme=active_theme,
    ),
    use_container_width=True,
    config=PLOTLY_CONFIG,
)

# ---------------------------------------------------------------------------
# 3. City Comparison Bar Chart + Ranked Summary (Ref 3 Style)
# ---------------------------------------------------------------------------
render_section_title("Average Temperature by City")
col_bar, col_rank = st.columns([1.45, 1.0])
with col_bar:
    st.plotly_chart(
        city_comparison_bar_chart(
            city_summary_df,
            metric_col="avg_temperature",
            metric_label="Average Temperature (°C)",
            title="Average Temperature Comparison (°C)",
            theme=active_theme,
        ),
        use_container_width=True,
        config=PLOTLY_CONFIG,
    )
with col_rank:
    render_ranked_city_list(
        city_summary_df,
        metric_col="avg_temperature",
        title="City Temperature Ranking",
        unit="°C",
        decimals=1,
    )

# ---------------------------------------------------------------------------
# 4. Humidity Trend + Precipitation & Wind Summaries
# ---------------------------------------------------------------------------
render_section_title("Humidity, Precipitation & Wind")
st.plotly_chart(
    humidity_trend_chart(
        trend_df,
        granularity=state.granularity,
        tz_name=state.timezone_name,
        theme=active_theme,
    ),
    use_container_width=True,
    config=PLOTLY_CONFIG,
)

col_precip, col_wind = st.columns(2)
with col_precip:
    render_ranked_city_list(
        city_summary_df,
        metric_col="total_precipitation",
        title="Cumulative Precipitation by City",
        unit="mm",
        decimals=1,
    )
with col_wind:
    render_ranked_city_list(
        city_summary_df,
        metric_col="avg_wind_speed",
        title="Average Wind Speed by City",
        unit="km/h",
        decimals=1,
    )

latest_obs_str = format_timestamp(kpis["latest_observation"], state.timezone_name)
st.markdown(
    f'<div class="notice-banner">'
    f'<strong>Coverage:</strong> {window_label} · '
    f'<strong>Latest Observation:</strong> {latest_obs_str} · '
    f'<strong>Records Evaluated:</strong> {format_number(kpis["total_records"], integer=True)} hourly rows'
    f"</div>",
    unsafe_allow_html=True,
)
