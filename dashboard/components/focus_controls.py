"""Interactive Focus Mode and city selection limit controls for multi-city time-series charts.

Design principles:
- Pure, deterministic selection helpers with zero hardcoded city names or counts.
- Independent of global sidebar filters, KPIs, and database queries.
- Preserves valid city selections across mode switches and metric tabs.
- Supports Single City, Compare Cities (default, max 3), and All Cities modes.
"""
from __future__ import annotations

from typing import List, Optional, Sequence, Tuple

import pandas as pd
import streamlit as st

MODE_SINGLE = "Single City"
MODE_COMPARE = "Compare Cities"
MODE_ALL = "All Cities"
VISUALIZATION_MODES: Tuple[str, str, str] = (MODE_SINGLE, MODE_COMPARE, MODE_ALL)
MAX_COMPARE_CITIES = 3


def select_contrasting_default_cities(
    available_cities: Sequence[str],
    summary_df: Optional[pd.DataFrame] = None,
    max_cities: int = MAX_COMPARE_CITIES,
) -> List[str]:
    """Select up to `max_cities` cities, preferring contrasting average temperatures."""
    unique_avail = list(dict.fromkeys(str(c) for c in available_cities if pd.notna(c) and str(c).strip()))
    if len(unique_avail) <= max_cities:
        return unique_avail

    if (
        summary_df is not None
        and not summary_df.empty
        and "city_name" in summary_df.columns
        and "avg_temperature" in summary_df.columns
    ):
        temps = (
            summary_df[summary_df["city_name"].isin(unique_avail)][["city_name", "avg_temperature"]]
            .dropna(subset=["avg_temperature"])
            .drop_duplicates(subset=["city_name"])
            .sort_values(["avg_temperature", "city_name"], ascending=[True, True])
        )
        ranked = temps["city_name"].tolist()
        if len(ranked) >= max_cities:
            if max_cities == 1:
                return [ranked[0]]
            if max_cities == 2:
                return [ranked[0], ranked[-1]]
            # Pick coolest, middle, and warmest (generalized evenly spaced indices)
            step = (len(ranked) - 1) / (max_cities - 1)
            indices = [round(i * step) for i in range(max_cities)]
            picked = list(dict.fromkeys(ranked[idx] for idx in indices))
            if len(picked) == max_cities:
                return picked

    return unique_avail[:max_cities]


def reconcile_focus_state(
    mode: Optional[str],
    available_cities: Sequence[str],
    single_city: Optional[str],
    compare_cities: Optional[Sequence[str]],
    summary_df: Optional[pd.DataFrame] = None,
    max_compare: int = MAX_COMPARE_CITIES,
) -> Tuple[str, Optional[str], List[str]]:
    """Reconcile stored local focus selections against the currently available global cities."""
    avail_list = list(dict.fromkeys(str(c) for c in available_cities if pd.notna(c) and str(c).strip()))
    avail_set = set(avail_list)

    normalized_mode = mode if mode in VISUALIZATION_MODES else MODE_COMPARE
    if not avail_list:
        return normalized_mode, None, []

    if compare_cities is None:
        valid_compare = select_contrasting_default_cities(avail_list, summary_df=summary_df, max_cities=max_compare)
    else:
        valid_compare = [c for c in compare_cities if c in avail_set][:max_compare]

    if single_city in avail_set:
        valid_single: Optional[str] = single_city
    elif valid_compare:
        valid_single = valid_compare[0]
    else:
        valid_single = avail_list[0]

    return normalized_mode, valid_single, valid_compare


def resolve_active_cities(
    mode: str,
    available_cities: Sequence[str],
    single_city: Optional[str],
    compare_cities: Sequence[str],
    max_compare: int = MAX_COMPARE_CITIES,
) -> List[str]:
    """Return the exact list of cities to display for the active visualization mode."""
    avail_list = list(dict.fromkeys(str(c) for c in available_cities if pd.notna(c) and str(c).strip()))
    avail_set = set(avail_list)

    if mode == MODE_SINGLE:
        if single_city in avail_set:
            return [single_city]
        return avail_list[:1]
    if mode == MODE_ALL:
        return avail_list
    # Default: Compare Cities (strictly capped at max_compare)
    return [c for c in compare_cities if c in avail_set][:max_compare]


def render_timeseries_focus_controls(
    available_cities: Sequence[str],
    summary_df: Optional[pd.DataFrame] = None,
    key_prefix: str = "cmp_ts",
    max_compare: int = MAX_COMPARE_CITIES,
) -> Tuple[str, List[str]]:
    """Render compact Focus Mode segmented control and chart-local city selector.

    Returns:
        Tuple of (active_mode, active_city_names).
    """
    avail_list = list(dict.fromkeys(str(c) for c in available_cities if pd.notna(c) and str(c).strip()))
    if not avail_list:
        return MODE_COMPARE, []

    mode_key = f"{key_prefix}_mode"
    last_mode_key = f"{key_prefix}_last_mode"
    single_key = f"{key_prefix}_single_city"
    compare_key = f"{key_prefix}_compare_cities"
    compare_init_key = f"{key_prefix}_compare_initialized"

    # Initialize or reconcile persisted state against current global city list
    stored_mode = st.session_state.get(mode_key)
    if stored_mode not in VISUALIZATION_MODES:
        stored_mode = st.session_state.get(last_mode_key, MODE_COMPARE)
        if stored_mode not in VISUALIZATION_MODES:
            stored_mode = MODE_COMPARE
        st.session_state[mode_key] = stored_mode

    compare_initialized = bool(st.session_state.get(compare_init_key, False))
    stored_compare = st.session_state.get(compare_key) if compare_initialized else None
    stored_single = st.session_state.get(single_key)

    reconciled_mode, reconciled_single, reconciled_compare = reconcile_focus_state(
        mode=stored_mode,
        available_cities=avail_list,
        single_city=stored_single,
        compare_cities=stored_compare,
        summary_df=summary_df,
        max_compare=max_compare,
    )

    # If user previously had valid compare cities and global filters removed all of them,
    # re-seed cleanly with contrasting defaults from the newly available cities.
    if compare_initialized and stored_compare and not reconciled_compare:
        reconciled_compare = select_contrasting_default_cities(
            avail_list, summary_df=summary_df, max_cities=max_compare
        )

    st.session_state[single_key] = reconciled_single
    st.session_state[compare_key] = reconciled_compare
    st.session_state[compare_init_key] = True

    c_mode, c_picker = st.columns([1.15, 1.85], vertical_alignment="top")

    with c_mode:
        if hasattr(st, "segmented_control"):
            picked_mode = st.segmented_control(
                "View Mode",
                options=list(VISUALIZATION_MODES),
                selection_mode="single",
                key=mode_key,
            )
            # Guard against deselecting all options in segmented_control
            if picked_mode not in VISUALIZATION_MODES:
                picked_mode = st.session_state.get(last_mode_key, MODE_COMPARE)
        else:
            picked_mode = st.radio(
                "View Mode",
                options=list(VISUALIZATION_MODES),
                horizontal=True,
                key=mode_key,
            )
        st.session_state[last_mode_key] = picked_mode

    with c_picker:
        if picked_mode == MODE_SINGLE:
            selected_single = st.selectbox(
                "Focus City",
                options=avail_list,
                key=single_key,
            )
            active_cities = resolve_active_cities(
                mode=MODE_SINGLE,
                available_cities=avail_list,
                single_city=selected_single,
                compare_cities=reconciled_compare,
                max_compare=max_compare,
            )
        elif picked_mode == MODE_COMPARE:
            selected_compare = st.multiselect(
                f"Compare Cities (up to {max_compare})",
                options=avail_list,
                max_selections=max_compare,
                placeholder="Search and select up to 3 cities...",
                key=compare_key,
            )
            active_cities = resolve_active_cities(
                mode=MODE_COMPARE,
                available_cities=avail_list,
                single_city=reconciled_single,
                compare_cities=selected_compare,
                max_compare=max_compare,
            )
            if len(active_cities) >= max_compare and len(avail_list) > max_compare:
                st.caption(
                    f"Limit of {max_compare} cities reached — remove a city to swap, or switch to All Cities."
                )
        else:
            active_cities = resolve_active_cities(
                mode=MODE_ALL,
                available_cities=avail_list,
                single_city=reconciled_single,
                compare_cities=reconciled_compare,
                max_compare=max_compare,
            )
            st.markdown('<div style="height:1.55rem;"></div>', unsafe_allow_html=True)
            st.caption(
                f"Showing all {len(active_cities)} globally selected "
                f"{'city' if len(active_cities) == 1 else 'cities'} · "
                "Click legend items to toggle individual traces."
            )

    return picked_mode, active_cities
