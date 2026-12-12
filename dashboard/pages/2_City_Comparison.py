"""Page 3: City Comparison — Dynamic multi-city weather comparison."""
from __future__ import annotations

import streamlit as st

from components.charts import (
    PLOTLY_CONFIG,
    build_city_color_map,
    city_comparison_bar_chart,
    multi_city_metric_series_chart,
)
from components.filters import render_sidebar_filters
from components.focus_controls import render_timeseries_focus_controls
from components.metrics import (
    format_timestamp,
    load_custom_css,
    render_header,
    render_ranked_city_list,
    render_section_title,
)
from services.database import sanitize_error
from services.queries import (
    get_city_comparison_summary,
    get_daily_series,
    get_hourly_series,
)

st.set_page_config(
    page_title="City Comparison | Global Weather Analytics",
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
    title="City Comparison",
    subtitle="Compare temperature, humidity, precipitation, and wind across monitored cities",
    last_update_label=last_update_str,
    toggle_key="city_comparison",
)

if not state.selected_city_ids:
    st.warning("Select at least one city in the sidebar to compare weather metrics.")
    st.stop()

if state.start_date is None or state.end_date is None:
    st.info("No weather observations are loaded yet.")
    st.stop()

try:
    summary_df = get_city_comparison_summary(state.selected_city_ids, state.start_date, state.end_date)
    series_df = (
        get_hourly_series(state.selected_city_ids, state.start_date, state.end_date)
        if state.granularity == "Hourly"
        else get_daily_series(state.selected_city_ids, state.start_date, state.end_date)
    )
except Exception as exc:  # noqa: BLE001
    st.error("Failed to load multi-city comparison data from SQL Server.")
    st.caption(f"Details: {sanitize_error(exc)}")
    st.stop()

if summary_df.empty:
    st.info("No summary records found for the selected cities and date range.")
    st.stop()

# ---------------------------------------------------------------------------
# 1. Metric Comparison Bar Chart + Ranked Summary
# ---------------------------------------------------------------------------
METRIC_OPTIONS = {
    "Average Temperature (°C)": ("avg_temperature", "°C", 1),
    "Average Humidity (%)": ("avg_humidity", "%", 1),
    "Total Precipitation (mm)": ("total_precipitation", "mm", 1),
    "Average Wind Speed (km/h)": ("avg_wind_speed", "km/h", 1),
}

sel_label = st.selectbox("Comparison Metric", options=list(METRIC_OPTIONS.keys()), key="cmp_metric_select")
metric_col, metric_unit, decimals = METRIC_OPTIONS[sel_label]

c_bar, c_rank = st.columns([1.45, 1.0])
with c_bar:
    st.plotly_chart(
        city_comparison_bar_chart(
            summary_df,
            metric_col=metric_col,
            metric_label=sel_label,
            title=f"{sel_label} by City",
            theme=active_theme,
        ),
        use_container_width=True,
        config=PLOTLY_CONFIG,
    )
with c_rank:
    render_ranked_city_list(
        summary_df,
        metric_col=metric_col,
        title=f"Ranked — {sel_label}",
        unit=metric_unit,
        decimals=decimals,
    )

# ---------------------------------------------------------------------------
# 2. Multi-City Interactive Time-Series Comparison (with Focus Mode)
# ---------------------------------------------------------------------------
render_section_title(f"Multi-City {state.granularity} Time-Series")

available_ts_cities = sorted(series_df["city_name"].dropna().unique().tolist()) if not series_df.empty else []
city_color_map = build_city_color_map(state.cities_df["city_name"], theme=active_theme)

_focus_mode, active_ts_cities = render_timeseries_focus_controls(
    available_cities=available_ts_cities,
    summary_df=summary_df,
    key_prefix="cmp_ts",
)

focused_series_df = (
    series_df[series_df["city_name"].isin(active_ts_cities)]
    if active_ts_cities and not series_df.empty
    else series_df.iloc[0:0]
)

tab_temp, tab_hum, tab_prec, tab_wind = st.tabs(["Temperature", "Humidity", "Precipitation", "Wind Speed"])

is_hourly = state.granularity == "Hourly"

if not active_ts_cities:
    with tab_temp:
        st.info("Select at least one city above to display Temperature trends.")
    with tab_hum:
        st.info("Select at least one city above to display Humidity trends.")
    with tab_prec:
        st.info("Select at least one city above to display Precipitation trends.")
    with tab_wind:
        st.info("Select at least one city above to display Wind Speed trends.")
else:
    with tab_temp:
        st.plotly_chart(
            multi_city_metric_series_chart(
                focused_series_df,
                metric_col="temperature_celsius" if is_hourly else "avg_temperature",
                metric_label="Temperature (°C)",
                title=f"Multi-City {state.granularity} Temperature (°C)",
                granularity=state.granularity,
                tz_name=state.timezone_name,
                chart_type="line",
                theme=active_theme,
                color_map=city_color_map,
            ),
            use_container_width=True,
            config=PLOTLY_CONFIG,
        )

    with tab_hum:
        st.plotly_chart(
            multi_city_metric_series_chart(
                focused_series_df,
                metric_col="relative_humidity_pct" if is_hourly else "avg_humidity",
                metric_label="Relative Humidity (%)",
                title=f"Multi-City {state.granularity} Relative Humidity (%)",
                granularity=state.granularity,
                tz_name=state.timezone_name,
                chart_type="line",
                theme=active_theme,
                color_map=city_color_map,
            ),
            use_container_width=True,
            config=PLOTLY_CONFIG,
        )

    with tab_prec:
        st.plotly_chart(
            multi_city_metric_series_chart(
                focused_series_df,
                metric_col="precipitation_mm" if is_hourly else "total_precipitation",
                metric_label="Precipitation (mm)",
                title=f"Multi-City {state.granularity} Precipitation (mm)",
                granularity=state.granularity,
                tz_name=state.timezone_name,
                chart_type="bar",
                theme=active_theme,
                color_map=city_color_map,
            ),
            use_container_width=True,
            config=PLOTLY_CONFIG,
        )

    with tab_wind:
        st.plotly_chart(
            multi_city_metric_series_chart(
                focused_series_df,
                metric_col="wind_speed_kmh" if is_hourly else "avg_wind_speed",
                metric_label="Wind Speed (km/h)",
                title=f"Multi-City {state.granularity} Wind Speed (km/h)",
                granularity=state.granularity,
                tz_name=state.timezone_name,
                chart_type="line",
                theme=active_theme,
                color_map=city_color_map,
            ),
            use_container_width=True,
            config=PLOTLY_CONFIG,
        )

# ---------------------------------------------------------------------------
# 3. Comparative Statistics Table
# ---------------------------------------------------------------------------
render_section_title("Comparative City Statistics")
cols_to_show = ["city_name"] + (["country"] if "country" in summary_df.columns else []) + [
        "days_count",
        "avg_temperature",
        "min_temperature",
        "max_temperature",
        "avg_humidity",
        "total_precipitation",
        "avg_wind_speed",
]
display_df = summary_df[cols_to_show].rename(
    columns={
        "city_name": "City",
        "country": "Country",
        "days_count": "Days",
        "avg_temperature": "Avg Temp (°C)",
        "min_temperature": "Min Temp (°C)",
        "max_temperature": "Max Temp (°C)",
        "avg_humidity": "Avg Humidity (%)",
        "total_precipitation": "Total Precip (mm)",
        "avg_wind_speed": "Avg Wind (km/h)",
    }
)
st.dataframe(display_df, use_container_width=True, hide_index=True)
