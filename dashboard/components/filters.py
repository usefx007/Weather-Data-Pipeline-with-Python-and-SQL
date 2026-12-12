"""Reusable global sidebar filters shared across all dashboard pages."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st

from components.navigation import render_sidebar_navigation
from services.database import get_cache_ttl_seconds, sanitize_error
from services.queries import get_cities, get_date_bounds

TIMEZONE_OPTIONS: List[str] = [
    "UTC",
    "Africa/Cairo",
    "Asia/Riyadh",
    "Asia/Dubai",
    "Asia/Tokyo",
    "America/Chicago",
    "Europe/Berlin",
]


@dataclass(frozen=True)
class FilterState:
    cities_df: pd.DataFrame
    selected_countries: Tuple[str, ...]
    selected_city_names: Tuple[str, ...]
    selected_city_ids: Tuple[int, ...]
    start_date: Optional[date]
    end_date: Optional[date]
    granularity: str
    timezone_name: str
    bounds: Dict


def render_sidebar_filters(
    show_city_multiselect: bool = True,
    show_date_range: bool = True,
    show_granularity: bool = True,
) -> Optional[FilterState]:
    """Render sidebar navigation + country/city/date filters and return FilterState."""
    render_sidebar_navigation()

    try:
        cities_df = get_cities()
        bounds = get_date_bounds()
    except Exception as exc:  # noqa: BLE001
        st.error(
            "Unable to connect to SQL Server (`WeatherDataWarehouse`). "
            "Verify that the `mssql` container is healthy and credentials are configured."
        )
        st.caption(f"Details: {sanitize_error(exc)}")
        return None

    if not cities_df.empty and "country" not in cities_df.columns:
        cities_df = cities_df.copy()
        cities_df["country"] = "Unknown"

    all_countries: List[str] = (
        sorted(cities_df["country"].dropna().astype(str).unique().tolist())
        if not cities_df.empty
        else []
    )
    all_city_names: List[str] = cities_df["city_name"].tolist() if not cities_df.empty else []
    city_name_to_id: Dict[str, int] = (
        dict(zip(cities_df["city_name"], cities_df["city_id"].astype(int)))
        if not cities_df.empty
        else {}
    )

    min_avail: Optional[date] = bounds.get("min_date")
    max_avail: Optional[date] = bounds.get("max_date")

    # Non-widget state keys persist reliably across Streamlit multipage switches.
    if "_saved_filter_countries" not in st.session_state or not set(
        st.session_state["_saved_filter_countries"]
    ).issubset(set(all_countries)):
        st.session_state["_saved_filter_countries"] = list(all_countries)

    if "_saved_filter_cities" not in st.session_state or not set(
        st.session_state["_saved_filter_cities"]
    ).issubset(set(all_city_names)):
        st.session_state["_saved_filter_cities"] = list(all_city_names)

    if "_filter_reset_nonce" not in st.session_state:
        st.session_state["_filter_reset_nonce"] = 0
    if "_city_cascade_nonce" not in st.session_state:
        st.session_state["_city_cascade_nonce"] = 0

    if "filter_date_range" not in st.session_state and min_avail and max_avail:
        st.session_state["filter_date_range"] = (min_avail, max_avail)
    if "_saved_granularity" not in st.session_state:
        st.session_state["_saved_granularity"] = "Daily"
    if "_saved_timezone" not in st.session_state or st.session_state["_saved_timezone"] not in TIMEZONE_OPTIONS:
        st.session_state["_saved_timezone"] = "UTC"

    if min_avail and max_avail and "filter_date_range" in st.session_state:
        cur_start, cur_end = st.session_state["filter_date_range"]
        clamped_start = max(min_avail, min(cur_start, max_avail))
        clamped_end = max(clamped_start, min(cur_end, max_avail))
        st.session_state["filter_date_range"] = (clamped_start, clamped_end)

    if show_city_multiselect or show_date_range or show_granularity:
        st.sidebar.markdown('<div class="nav-section-label">Filters</div>', unsafe_allow_html=True)

    reset_nonce = st.session_state["_filter_reset_nonce"]

    if show_city_multiselect:
        prev_countries = list(st.session_state["_saved_filter_countries"])
        selected_countries = st.sidebar.multiselect(
            "Countries",
            options=all_countries,
            default=prev_countries,
            key=f"sidebar_countries_{reset_nonce}",
        )
        eligible_cities = (
            cities_df.loc[cities_df["country"].isin(selected_countries), "city_name"].tolist()
            if not cities_df.empty and selected_countries
            else []
        )

        if selected_countries != prev_countries:
            st.session_state["_saved_filter_countries"] = list(selected_countries)
            st.session_state["_saved_filter_cities"] = list(eligible_cities)
            st.session_state["_city_cascade_nonce"] += 1

        city_default = [c for c in st.session_state["_saved_filter_cities"] if c in eligible_cities]
        cascade_nonce = st.session_state["_city_cascade_nonce"]
        selected_cities = st.sidebar.multiselect(
            "Cities",
            options=eligible_cities,
            default=city_default,
            key=f"sidebar_cities_{reset_nonce}_{cascade_nonce}",
        )
        st.session_state["_saved_filter_cities"] = list(selected_cities)
    else:
        selected_countries = list(all_countries)
        selected_cities = list(all_city_names)

    start_date: Optional[date] = min_avail
    end_date: Optional[date] = max_avail
    if show_date_range:
        if min_avail and max_avail:
            picked = st.sidebar.date_input(
                "Date Range (UTC)",
                value=st.session_state.get("filter_date_range", (min_avail, max_avail)),
                min_value=min_avail,
                max_value=max_avail,
            )
            if isinstance(picked, tuple) and len(picked) == 2:
                start_date, end_date = picked[0], picked[1]
                if start_date > end_date:
                    start_date, end_date = end_date, start_date
                st.session_state["filter_date_range"] = (start_date, end_date)
            elif isinstance(picked, date):
                start_date = end_date = picked
                st.session_state["filter_date_range"] = (start_date, end_date)
        else:
            st.sidebar.info("No weather observations loaded yet.")

    if show_granularity:
        granularity_opts = ["Daily", "Hourly"]
        gran_idx = granularity_opts.index(st.session_state["_saved_granularity"])
        granularity = st.sidebar.radio(
            "Resolution",
            options=granularity_opts,
            index=gran_idx,
            horizontal=True,
            key=f"sidebar_granularity_{reset_nonce}",
        )
        st.session_state["_saved_granularity"] = granularity
    else:
        granularity = st.session_state.get("_saved_granularity", "Daily")

    tz_idx = TIMEZONE_OPTIONS.index(st.session_state["_saved_timezone"])
    tz_label = st.sidebar.selectbox(
        "Display Timezone",
        options=TIMEZONE_OPTIONS,
        index=tz_idx,
        key=f"sidebar_timezone_{reset_nonce}",
    )
    st.session_state["_saved_timezone"] = tz_label

    if show_city_multiselect or show_date_range or show_granularity:
        if st.sidebar.button("Reset Filters", use_container_width=True):
            st.session_state["_saved_filter_countries"] = list(all_countries)
            st.session_state["_saved_filter_cities"] = list(all_city_names)
            if min_avail and max_avail:
                st.session_state["filter_date_range"] = (min_avail, max_avail)
            st.session_state["_saved_granularity"] = "Daily"
            st.session_state["_saved_timezone"] = "UTC"
            st.session_state["_filter_reset_nonce"] += 1
            st.rerun()

    ttl = get_cache_ttl_seconds()
    st.sidebar.caption(f"SQL Server · Cache TTL {ttl}s")

    selected_ids = tuple(city_name_to_id[c] for c in selected_cities if c in city_name_to_id)
    active_countries = (
        tuple(
            sorted(
                cities_df.loc[cities_df["city_name"].isin(selected_cities), "country"]
                .dropna()
                .astype(str)
                .unique()
                .tolist()
            )
        )
        if not cities_df.empty and selected_cities
        else tuple(selected_countries)
    )

    return FilterState(
        cities_df=cities_df,
        selected_countries=active_countries,
        selected_city_names=tuple(selected_cities),
        selected_city_ids=selected_ids,
        start_date=start_date,
        end_date=end_date,
        granularity=granularity,
        timezone_name=tz_label,
        bounds=bounds,
    )
