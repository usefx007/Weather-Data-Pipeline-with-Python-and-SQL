"""Page 5: Data Explorer — Searchable, sortable, paginated SQL Server table explorer & CSV export."""
from __future__ import annotations

import math

import pandas as pd
import streamlit as st

from components.filters import render_sidebar_filters
from components.metrics import (
    format_number,
    format_timestamp,
    load_custom_css,
    render_header,
)
from services.database import sanitize_error
from services.queries import (
    EXPLORER_COLUMNS,
    EXPLORER_SORT_COLUMNS,
    get_explorer_count,
    get_explorer_page,
)

st.set_page_config(
    page_title="Data Explorer | Global Weather Analytics",
    page_icon="▪",
    layout="wide",
    initial_sidebar_state="expanded",
)

load_custom_css()

state = render_sidebar_filters(
    show_city_multiselect=True,
    show_date_range=True,
    show_granularity=False,
)
if state is None:
    st.stop()

last_update_str = format_timestamp(state.bounds.get("max_extracted_at"), state.timezone_name)
render_header(
    title="Data Explorer",
    subtitle="Search, filter, sort, paginate, and export cleaned hourly observations from dbo.weather_clean",
    last_update_label=last_update_str,
    toggle_key="data_explorer",
)

if not state.selected_city_ids:
    st.warning("Select at least one city in the sidebar to inspect records.")
    st.stop()

if state.start_date is None or state.end_date is None:
    st.info("No weather observations are loaded yet.")
    st.stop()

# ---------------------------------------------------------------------------
# 1. Search, Sort, Column Selection & Page Size Controls (Ref 2 Style)
# ---------------------------------------------------------------------------
c_search, c_sort_col, c_sort_dir, c_size = st.columns([2.2, 1.25, 1.05, 0.8])
with c_search:
    search_text = st.text_input(
        "Search",
        placeholder="Filter by city, country, key, or timestamp (e.g. Tokyo, Germany, 2026-11)...",
        key="explorer_search",
    )
with c_sort_col:
    sort_col_labels = {k: EXPLORER_COLUMNS[k][1] for k in EXPLORER_SORT_COLUMNS}
    sort_col = st.selectbox(
        "Sort By",
        options=list(EXPLORER_SORT_COLUMNS.keys()),
        format_func=lambda k: sort_col_labels[k],
        key="explorer_sort_col",
    )
with c_sort_dir:
    sort_dir = st.selectbox(
        "Order",
        options=["Descending", "Ascending"],
        key="explorer_sort_dir",
    )
    sort_desc = sort_dir == "Descending"
with c_size:
    page_size = st.selectbox("Rows / Page", options=[50, 100, 200, 500], index=1, key="explorer_page_size")

default_cols = [
    "recorded_at",
    "city_name",
    "country",
    "temperature_celsius",
    "relative_humidity_pct",
    "precipitation_mm",
    "wind_speed_kmh",
    "weather_code",
]
selected_cols = st.multiselect(
    "Visible Columns",
    options=list(EXPLORER_COLUMNS.keys()),
    default=default_cols,
    format_func=lambda k: EXPLORER_COLUMNS[k][1],
    key="explorer_columns",
)
if not selected_cols:
    st.warning("Select at least one column to display.")
    st.stop()

# ---------------------------------------------------------------------------
# 2. Server-Side Count & Pagination
# ---------------------------------------------------------------------------
try:
    total_rows = get_explorer_count(
        state.selected_city_ids,
        state.start_date,
        state.end_date,
        search_text=search_text,
    )
except Exception as exc:  # noqa: BLE001
    st.error("Failed to count matching records in SQL Server.")
    st.caption(f"Details: {sanitize_error(exc)}")
    st.stop()

if total_rows == 0:
    st.info("No records match the current filters and search query.")
    st.stop()

total_pages = max(1, math.ceil(total_rows / page_size))

nav_l, nav_mid, nav_r = st.columns([1.4, 1.2, 1.4], vertical_alignment="center")
with nav_l:
    st.caption(
        f"Showing **{format_number(total_rows, integer=True)}** matching records · "
        f"{total_pages:,} page(s)"
    )
with nav_mid:
    page_num = st.number_input(
        "Page",
        min_value=1,
        max_value=total_pages,
        value=1,
        step=1,
        label_visibility="collapsed",
        key="explorer_page_num",
    )
offset = (int(page_num) - 1) * int(page_size)

try:
    page_df = get_explorer_page(
        city_ids=state.selected_city_ids,
        start_date=state.start_date,
        end_date=state.end_date,
        columns=tuple(selected_cols),
        limit=int(page_size),
        offset=offset,
        sort_desc=sort_desc,
        sort_col=sort_col,
        search_text=search_text,
    )
except Exception as exc:  # noqa: BLE001
    st.error("Failed to fetch explorer page from SQL Server.")
    st.caption(f"Details: {sanitize_error(exc)}")
    st.stop()


def _format_display_df(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for ts_col in ("recorded_at", "extracted_at"):
        if ts_col in out.columns:
            out[ts_col] = pd.to_datetime(out[ts_col], utc=True, errors="coerce").dt.tz_convert(
                state.timezone_name
            ).dt.strftime("%Y-%m-%d %H:%M")
    rename_map = {}
    for col in out.columns:
        label = EXPLORER_COLUMNS[col][1] if col in EXPLORER_COLUMNS else col
        if col in ("recorded_at", "extracted_at"):
            label = label.replace("(UTC)", f"({state.timezone_name})")
        rename_map[col] = label
    return out.rename(columns=rename_map)


display_df = _format_display_df(page_df)

with nav_r:
    export_cap = min(total_rows, 50000)
    export_df = (
        page_df
        if total_rows <= page_size
        else get_explorer_page(
            city_ids=state.selected_city_ids,
            start_date=state.start_date,
            end_date=state.end_date,
            columns=tuple(selected_cols),
            limit=export_cap,
            offset=0,
            sort_desc=sort_desc,
            sort_col=sort_col,
            search_text=search_text,
        )
    )
    csv_bytes = _format_display_df(export_df).to_csv(index=False).encode("utf-8")
    st.download_button(
        label=f"Export CSV ({format_number(len(export_df), integer=True)} rows)",
        data=csv_bytes,
        file_name=f"global_weather_{state.start_date.isoformat()}_to_{state.end_date.isoformat()}.csv",
        mime="text/csv",
        use_container_width=True,
    )

st.dataframe(display_df, use_container_width=True, hide_index=True)

if total_rows > 50000:
    st.caption("CSV export is capped at 50,000 rows per download; narrow your date or city filters for smaller exports.")
