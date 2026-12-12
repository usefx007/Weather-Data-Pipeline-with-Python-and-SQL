"""Page 2: City Analysis — Detailed single-city weather analytics."""
from __future__ import annotations

from typing import List

import pandas as pd
import streamlit as st

from components.charts import (
    PLOTLY_CONFIG,
    daily_precipitation_bar_chart,
    single_city_daily_temp_chart,
    single_city_hourly_metric_chart,
)
from components.filters import render_sidebar_filters
from components.metrics import (
    format_number,
    format_timestamp,
    load_custom_css,
    render_header,
    render_kpi_card,
    render_section_title,
    wmo_code_label,
)
from components.theme import get_palette
from services.database import sanitize_error
from services.queries import (
    get_daily_series,
    get_hourly_series,
    get_latest_city_observations,
    get_overview_kpis,
)

st.set_page_config(
    page_title="City Analysis | Global Weather Analytics",
    page_icon="▪",
    layout="wide",
    initial_sidebar_state="expanded",
)

active_theme = load_custom_css()
palette = get_palette(active_theme)

state = render_sidebar_filters(
    show_city_multiselect=False,
    show_date_range=True,
    show_granularity=False,
)
if state is None:
    st.stop()

last_update_str = format_timestamp(state.bounds.get("max_extracted_at"), state.timezone_name)
render_header(
    title="City Analysis",
    subtitle="Single-city temperature, humidity, precipitation, and wind diagnostics",
    last_update_label=last_update_str,
    toggle_key="city_analysis",
)

if state.cities_df.empty or state.start_date is None or state.end_date is None:
    st.info("No city weather data available yet.")
    st.stop()

all_countries = sorted(state.cities_df["country"].dropna().astype(str).unique().tolist()) if "country" in state.cities_df.columns else []
country_options = ["All Countries"] + all_countries

c_country, sel_col, info_col = st.columns([1.05, 1.15, 2.2], vertical_alignment="bottom")
with c_country:
    selected_country_filter = st.selectbox("Country", options=country_options, key="city_analysis_country")

filtered_cities_df = (
    state.cities_df
    if selected_country_filter == "All Countries" or "country" not in state.cities_df.columns
    else state.cities_df[state.cities_df["country"] == selected_country_filter]
)
city_names = filtered_cities_df["city_name"].tolist()
name_to_id = dict(zip(filtered_cities_df["city_name"], filtered_cities_df["city_id"].astype(int)))
name_to_country = (
    dict(zip(filtered_cities_df["city_name"], filtered_cities_df["country"].astype(str)))
    if "country" in filtered_cities_df.columns
    else {}
)

with sel_col:
    selected_city = st.selectbox("Select City", options=city_names, key="city_analysis_select")

selected_city_country = name_to_country.get(selected_city, "Unknown")
city_id = (name_to_id[selected_city],)

try:
    kpis = get_overview_kpis(city_id, state.start_date, state.end_date)
    daily_df = get_daily_series(city_id, state.start_date, state.end_date)
    hourly_df = get_hourly_series(city_id, state.start_date, state.end_date)
    latest_df = get_latest_city_observations(city_id, state.start_date, state.end_date)
except Exception as exc:  # noqa: BLE001
    st.error("Failed to load single-city analytics from SQL Server.")
    st.caption(f"Details: {sanitize_error(exc)}")
    st.stop()

if kpis["total_records"] == 0:
    st.info(f"No observations recorded for {selected_city} between {state.start_date} and {state.end_date}.")
    st.stop()

with info_col:
    latest_cond = "N/A"
    latest_ts_str = format_timestamp(kpis["latest_observation"], state.timezone_name)
    if not latest_df.empty:
        latest_cond = wmo_code_label(latest_df.iloc[0].get("weather_code"))
    st.markdown(
        f'<div class="header-meta">'
        f'<span class="meta-pill">Country <strong>{selected_city_country}</strong></span>'
        f'<span class="meta-pill">Latest Condition <strong>{latest_cond}</strong></span>'
        f'<span class="meta-pill">Last Observation <strong>{latest_ts_str}</strong></span>'
        f"</div>",
        unsafe_allow_html=True,
    )


def _city_spark(df: pd.DataFrame, col: str, tail: int = 30) -> List[float]:
    if df.empty or col not in df.columns:
        return []
    return df.sort_values("summary_date")[col].dropna().tail(tail).astype(float).tolist()


# ---------------------------------------------------------------------------
# 1. Six Single-City KPI Cards with Sparklines
# ---------------------------------------------------------------------------
r1_c1, r1_c2, r1_c3 = st.columns(3)
with r1_c1:
    render_kpi_card(
        label="Average Temperature",
        value=format_number(kpis["avg_temperature"], 1, "°C"),
        pill=selected_city,
        subtext=f"{state.start_date.isoformat()} to {state.end_date.isoformat()}",
        sparkline_values=_city_spark(daily_df, "avg_temperature"),
        theme=active_theme,
    )
with r1_c2:
    render_kpi_card(
        label="Maximum Temperature",
        value=format_number(kpis["max_temperature"], 1, "°C"),
        pill="Peak",
        subtext="Highest hourly reading in window",
        sparkline_values=_city_spark(daily_df, "max_temperature"),
        theme=active_theme,
    )
with r1_c3:
    render_kpi_card(
        label="Minimum Temperature",
        value=format_number(kpis["min_temperature"], 1, "°C"),
        pill="Low",
        subtext="Lowest hourly reading in window",
        sparkline_values=_city_spark(daily_df, "min_temperature"),
        theme=active_theme,
    )

st.markdown('<div style="height:0.65rem;"></div>', unsafe_allow_html=True)

r2_c1, r2_c2, r2_c3 = st.columns(3)
with r2_c1:
    render_kpi_card(
        label="Average Humidity",
        value=format_number(kpis["avg_humidity"], 1, "%"),
        pill="Relative",
        subtext="Mean hourly relative humidity",
        sparkline_values=_city_spark(daily_df, "avg_humidity"),
        theme=active_theme,
    )
with r2_c2:
    render_kpi_card(
        label="Total Precipitation",
        value=format_number(kpis["total_precipitation"], 1, "mm"),
        pill="Cumulative",
        subtext="Total precipitation in window",
        sparkline_values=_city_spark(daily_df, "total_precipitation"),
        theme=active_theme,
    )
with r2_c3:
    render_kpi_card(
        label="Average Wind Speed",
        value=format_number(kpis["avg_wind_speed"], 1, "km/h"),
        pill=f"{format_number(kpis['total_records'], integer=True)} obs",
        subtext="Mean hourly wind speed",
        sparkline_values=_city_spark(daily_df, "avg_wind_speed"),
        theme=active_theme,
    )

# ---------------------------------------------------------------------------
# 2. Daily Min / Avg / Max + 7-Day Moving Average
# ---------------------------------------------------------------------------
render_section_title("Daily Temperature Range & 7-Day Moving Average")
st.plotly_chart(
    single_city_daily_temp_chart(daily_df, selected_city, theme=active_theme),
    use_container_width=True,
    config=PLOTLY_CONFIG,
)

# ---------------------------------------------------------------------------
# 3. Hourly Temperature & Humidity Trends
# ---------------------------------------------------------------------------
render_section_title("Hourly Temperature & Humidity")
c_htemp, c_hhum = st.columns(2)
with c_htemp:
    st.plotly_chart(
        single_city_hourly_metric_chart(
            hourly_df,
            metric_col="temperature_celsius",
            metric_label="Temperature (°C)",
            title=f"{selected_city} — Hourly Temperature (°C)",
            color=palette["accent"],
            tz_name=state.timezone_name,
            theme=active_theme,
        ),
        use_container_width=True,
        config=PLOTLY_CONFIG,
    )
with c_hhum:
    st.plotly_chart(
        single_city_hourly_metric_chart(
            hourly_df,
            metric_col="relative_humidity_pct",
            metric_label="Relative Humidity (%)",
            title=f"{selected_city} — Hourly Humidity (%)",
            color=palette["success"],
            tz_name=state.timezone_name,
            theme=active_theme,
        ),
        use_container_width=True,
        config=PLOTLY_CONFIG,
    )

# ---------------------------------------------------------------------------
# 4. Daily Precipitation & Hourly Wind Speed
# ---------------------------------------------------------------------------
render_section_title("Precipitation & Wind")
c_prec, c_wind = st.columns(2)
with c_prec:
    st.plotly_chart(
        daily_precipitation_bar_chart(daily_df, selected_city, theme=active_theme),
        use_container_width=True,
        config=PLOTLY_CONFIG,
    )
with c_wind:
    st.plotly_chart(
        single_city_hourly_metric_chart(
            hourly_df,
            metric_col="wind_speed_kmh",
            metric_label="Wind Speed (km/h)",
            title=f"{selected_city} — Hourly Wind Speed (km/h)",
            color=palette["text_secondary"],
            tz_name=state.timezone_name,
            theme=active_theme,
        ),
        use_container_width=True,
        config=PLOTLY_CONFIG,
    )

# ---------------------------------------------------------------------------
# 5. Descriptive Statistics Table
# ---------------------------------------------------------------------------
render_section_title(f"{selected_city} — Descriptive Statistics (Hourly Observations)")
stat_cols = {
    "temperature_celsius": "Temperature (°C)",
    "relative_humidity_pct": "Relative Humidity (%)",
    "precipitation_mm": "Precipitation (mm)",
    "wind_speed_kmh": "Wind Speed (km/h)",
}
stats_rows = []
for col_key, label in stat_cols.items():
    if col_key in hourly_df.columns:
        s = hourly_df[col_key].dropna()
        if not s.empty:
            stats_rows.append(
                {
                    "Metric": label,
                    "Mean": round(float(s.mean()), 2),
                    "Std Dev": round(float(s.std(ddof=1)) if len(s) > 1 else 0.0, 2),
                    "Min": round(float(s.min()), 2),
                    "Median": round(float(s.median()), 2),
                    "Max": round(float(s.max()), 2),
                    "Observations": int(s.count()),
                }
            )
if stats_rows:
    st.dataframe(pd.DataFrame(stats_rows), use_container_width=True, hide_index=True)
