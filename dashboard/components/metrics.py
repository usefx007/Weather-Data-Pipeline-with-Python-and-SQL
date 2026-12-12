"""Minimalist monochrome UI components: header, KPI cards with SVG sparklines, and accessible status badges."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Optional, Sequence, Tuple
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from components.theme import get_palette, init_theme, render_theme_toggle
from services.queries import clear_all_caches

ASSETS_DIR = Path(__file__).resolve().parents[1] / "assets"

WMO_WEATHER_CODES = {
    0: "Clear sky",
    1: "Mainly clear",
    2: "Partly cloudy",
    3: "Overcast",
    45: "Fog",
    48: "Depositing rime fog",
    51: "Light drizzle",
    53: "Moderate drizzle",
    55: "Dense drizzle",
    56: "Light freezing drizzle",
    57: "Dense freezing drizzle",
    61: "Slight rain",
    63: "Moderate rain",
    65: "Heavy rain",
    66: "Light freezing rain",
    67: "Heavy freezing rain",
    71: "Slight snow fall",
    73: "Moderate snow fall",
    75: "Heavy snow fall",
    77: "Snow grains",
    80: "Slight rain showers",
    81: "Moderate rain showers",
    82: "Violent rain showers",
    85: "Slight snow showers",
    86: "Heavy snow showers",
    95: "Thunderstorm",
    96: "Thunderstorm with slight hail",
    99: "Thunderstorm with heavy hail",
}

_STATUS_SYMBOLS = {
    "status-fresh": "✓",
    "status-warning": "▲",
    "status-stale": "✕",
    "status-neutral": "○",
}


def load_custom_css() -> str:
    """Initialize persistent theme (Dark default) and inject shared monochrome CSS."""
    active_theme = init_theme()
    css_path = ASSETS_DIR / "styles.css"
    if css_path.exists():
        st.markdown(f"<style>{css_path.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)
    return active_theme


def wmo_code_label(code: Optional[float | int]) -> str:
    if code is None:
        return "Not recorded"
    try:
        int_code = int(code)
    except (TypeError, ValueError):
        return "Not recorded"
    return WMO_WEATHER_CODES.get(int_code, f"WMO Code {int_code}")


def format_timestamp(
    dt: Optional[datetime],
    tz_name: str = "UTC",
    fmt: str = "%Y-%m-%d %H:%M",
) -> str:
    if dt is None:
        return "N/A"
    aware = dt.replace(tzinfo=timezone.utc) if dt.tzinfo is None else dt
    target_tz = ZoneInfo(tz_name)
    localized = aware.astimezone(target_tz)
    tz_abbr = "UTC" if tz_name == "UTC" else localized.tzname() or tz_name
    return f"{localized.strftime(fmt)} {tz_abbr}"


def format_number(
    value: Optional[float | int],
    decimals: int = 1,
    unit: str = "",
    integer: bool = False,
) -> str:
    if value is None:
        return "N/A"
    try:
        num = float(value)
    except (TypeError, ValueError):
        return "N/A"
    if num != num:
        return "N/A"
    formatted = f"{int(round(num)):,}" if integer else f"{num:,.{decimals}f}"
    return f"{formatted} {unit}".strip() if unit else formatted


def evaluate_extraction_freshness(
    latest_extraction: Optional[datetime],
    now_utc: Optional[datetime] = None,
) -> Tuple[str, str, str]:
    if latest_extraction is None:
        return "No Extractions", "status-stale", "No extraction timestamp recorded in warehouse."
    now = now_utc or datetime.now(timezone.utc)
    aware = (
        latest_extraction.replace(tzinfo=timezone.utc)
        if latest_extraction.tzinfo is None
        else latest_extraction.astimezone(timezone.utc)
    )
    age_hours = max(0.0, (now - aware).total_seconds() / 3600.0)
    if age_hours <= 36:
        return "Fresh", "status-fresh", f"Extracted {age_hours:.1f}h ago (within daily schedule)"
    if age_hours <= 72:
        return "Delayed", "status-warning", f"Extracted {age_hours:.1f}h ago (>36h since last load)"
    return "Stale", "status-stale", f"Extracted {age_hours / 24.0:.1f}d ago (>72h since last load)"


def evaluate_observation_freshness(
    latest_observation: Optional[datetime],
    now_utc: Optional[datetime] = None,
    buffer_days: int = 5,
) -> Tuple[str, str, str]:
    if latest_observation is None:
        return "No Observations", "status-stale", "No historical observations found."
    now = now_utc or datetime.now(timezone.utc)
    aware = (
        latest_observation.replace(tzinfo=timezone.utc)
        if latest_observation.tzinfo is None
        else latest_observation.astimezone(timezone.utc)
    )
    lag_days = max(0.0, (now - aware).total_seconds() / 86400.0)
    if lag_days <= buffer_days + 2:
        return (
            f"{buffer_days}-day archive buffer",
            "status-fresh",
            f"Latest observation is {lag_days:.1f}d old (expected ~{buffer_days}d Open-Meteo buffer)",
        )
    if lag_days <= buffer_days + 5:
        return (
            "Slightly Lagging",
            "status-warning",
            f"Latest observation is {lag_days:.1f}d old (expected ~{buffer_days}d buffer)",
        )
    return (
        "Historical Snapshot",
        "status-neutral",
        f"Latest observation is {lag_days:.1f}d old (expected ~{buffer_days}d buffer)",
    )


def build_sparkline_svg(
    values: Optional[Iterable[float]],
    theme: str = "dark",
    width: int = 78,
    height: int = 28,
) -> str:
    """Generate a minimalist monochrome SVG sparkline from real historical series."""
    if values is None:
        return ""
    clean = [float(v) for v in values if v is not None and pd.notna(v)]
    if len(clean) < 2:
        return ""

    p = get_palette(theme)
    vmin, vmax = min(clean), max(clean)
    span = vmax - vmin if vmax != vmin else 1.0
    pad_y = 3.0
    usable_h = height - 2 * pad_y
    step_x = width / (len(clean) - 1)

    pts = []
    for idx, val in enumerate(clean):
        x = round(idx * step_x, 2)
        y = round(pad_y + (1.0 - (val - vmin) / span) * usable_h, 2)
        pts.append((x, y))

    line_d = "M " + " L ".join(f"{x},{y}" for x, y in pts)
    area_d = f"{line_d} L {width},{height} L 0,{height} Z"
    return (
        f'<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        f'xmlns="http://www.w3.org/2000/svg" aria-hidden="true">'
        f'<path d="{area_d}" fill="{p["sparkline_fill"]}" stroke="none"/>'
        f'<path d="{line_d}" fill="none" stroke="{p["sparkline_stroke"]}" '
        f'stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>'
        f"</svg>"
    )


def render_header(
    title: str,
    subtitle: str = "DEPI | Data Engineering Track",
    last_update_label: Optional[str] = None,
    toggle_key: str = "page",
    action_link_label: Optional[str] = None,
    action_link_url: Optional[str] = None,
) -> None:
    """Render compact minimalist header with title, last update, Refresh, and Sun/Moon toggle."""
    if action_link_label and action_link_url:
        c_title, c_link, c_ref, c_theme = st.columns([4.1, 1.3, 0.9, 0.85], vertical_alignment="center")
        with c_title:
            st.markdown(
                f'<h1 class="page-title">{title}</h1>'
                f'<div class="page-subtitle">{subtitle}</div>',
                unsafe_allow_html=True,
            )
        with c_link:
            st.link_button(action_link_label, action_link_url, type="secondary", use_container_width=True)
        with c_ref:
            if st.button("↻ Refresh", key=f"refresh_{toggle_key}", type="secondary", use_container_width=True):
                clear_all_caches()
                st.rerun()
        with c_theme:
            render_theme_toggle(key_suffix=toggle_key)
    else:
        c_title, c_pill, c_ref, c_theme = st.columns([3.7, 1.9, 0.9, 0.85], vertical_alignment="center")
        with c_title:
            st.markdown(
                f'<h1 class="page-title">{title}</h1>'
                f'<div class="page-subtitle">{subtitle}</div>',
                unsafe_allow_html=True,
            )
        with c_pill:
            if last_update_label:
                st.markdown(
                    f'<div class="header-meta">'
                    f'<span class="meta-pill">Updated <strong>{last_update_label}</strong></span>'
                    f"</div>",
                    unsafe_allow_html=True,
                )
        with c_ref:
            if st.button("↻ Refresh", key=f"refresh_{toggle_key}", type="secondary", use_container_width=True):
                clear_all_caches()
                st.rerun()
        with c_theme:
            render_theme_toggle(key_suffix=toggle_key)


def render_kpi_card(
    label: str,
    value: str,
    subtext: str = "",
    pill: str = "",
    sparkline_values: Optional[Sequence[float]] = None,
    theme: str = "dark",
) -> None:
    """Render a compact monochrome KPI card with optional pill and inline SVG sparkline."""
    pill_html = f'<span class="kpi-pill">{pill}</span>' if pill else ""
    spark_svg = build_sparkline_svg(sparkline_values, theme=theme) if sparkline_values else ""
    spark_html = f'<div class="kpi-spark">{spark_svg}</div>' if spark_svg else ""
    sub_html = f'<div class="kpi-sub">{subtext}</div>' if subtext else ""
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-top">
                <span class="kpi-label">{label}</span>
                {pill_html}
            </div>
            <div class="kpi-body">
                <div class="kpi-value">{value}</div>
                {spark_html}
            </div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_ranked_city_list(
    summary_df: pd.DataFrame,
    metric_col: str,
    title: str,
    unit: str,
    decimals: int = 1,
) -> None:
    """Render a clean horizontal ranked summary list."""
    if summary_df.empty or metric_col not in summary_df.columns:
        return
    ordered = summary_df.sort_values(metric_col, ascending=False).copy()
    max_val = float(ordered[metric_col].max() or 1.0)
    if max_val <= 0:
        max_val = 1.0

    items_html = []
    for _, row in ordered.iterrows():
        val = float(row[metric_col]) if pd.notna(row[metric_col]) else 0.0
        pct = max(4.0, min(100.0, (val / max_val) * 100.0))
        items_html.append(
            f'<div class="rank-item">'
            f'<div class="rank-row">'
            f'<span class="rank-name">{row["city_name"]}</span>'
            f'<span class="rank-val">{val:.{decimals}f} {unit}</span>'
            f"</div>"
            f'<div class="rank-track"><div class="rank-fill" style="width:{pct:.1f}%;"></div></div>'
            f"</div>"
        )
    st.markdown(
        f'<div class="surface-card">'
        f'<div class="card-title">{title}</div>'
        f'<div class="rank-list">{"".join(items_html)}</div>'
        f"</div>",
        unsafe_allow_html=True,
    )


def render_status_badge(label: str, css_class: str) -> str:
    symbol = _STATUS_SYMBOLS.get(css_class, "")
    prefix = f'<span aria-hidden="true">{symbol}</span> ' if symbol else ""
    return f'<span class="status-badge {css_class}">{prefix}{label}</span>'


def render_section_title(title: str) -> None:
    st.markdown(f'<div class="section-title">{title}</div>', unsafe_allow_html=True)
