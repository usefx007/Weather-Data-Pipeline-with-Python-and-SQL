"""Minimalist monochrome-first Plotly charts with WCAG 2.2 AA Dark & Light contrast."""
from __future__ import annotations

from typing import Dict, Iterable, List

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from components.theme import get_palette

# Restrained, monochrome-anchored dynamic series palettes (all >= 3:1 contrast on surface).
_SERIES_PALETTE_DARK: List[str] = [
    "#FAFAFA",  # primary crisp white
    "#22C55E",  # subtle emerald
    "#A1A1AA",  # muted zinc (7.3:1 on #111111)
    "#60A5FA",  # soft slate-blue
    "#D4D4D8",  # light silver
    "#F59E0B",  # restrained amber
    "#38BDF8",  # cool sky
    "#C084FC",  # soft violet
    "#FB7185",  # soft rose
    "#2DD4BF",  # soft teal
]

_SERIES_PALETTE_LIGHT: List[str] = [
    "#171717",  # primary near-black
    "#15803D",  # accessible emerald (5.0:1 on #FFFFFF)
    "#525252",  # dark neutral gray (7.9:1 on #FFFFFF)
    "#1D4ED8",  # crisp blue (6.7:1 on #FFFFFF)
    "#404040",  # charcoal
    "#B45309",  # accessible amber (5.0:1 on #FFFFFF)
    "#0369A1",  # deep sky
    "#6D28D9",  # deep violet
    "#BE123C",  # deep rose (6.4:1 on #FFFFFF)
    "#0F766E",  # deep teal (5.4:1 on #FFFFFF)
]

PLOTLY_CONFIG = {"displayModeBar": False, "responsive": True}


def build_city_color_map(city_names: Iterable[str], theme: str = "dark") -> Dict[str, str]:
    """Deterministically assign consistent restrained colors to any dynamic city list."""
    palette = _SERIES_PALETTE_LIGHT if theme == "light" else _SERIES_PALETTE_DARK
    unique_sorted = sorted({str(c) for c in city_names if pd.notna(c)})
    return {name: palette[i % len(palette)] for i, name in enumerate(unique_sorted)}


def _apply_base(fig: go.Figure, title: str, theme: str = "dark", height: int = 340) -> go.Figure:
    p = get_palette(theme)
    template = "plotly_white" if theme == "light" else "plotly_dark"
    fig.update_layout(
        template=template,
        font=dict(
            family="Inter, -apple-system, BlinkMacSystemFont, Segoe UI, sans-serif",
            size=12,
            color=p["text_main"],
        ),
        paper_bgcolor=p["surface"],
        plot_bgcolor=p["surface"],
        title=dict(text=title, font=dict(size=13.5, color=p["text_main"]), x=0.02, xanchor="left"),
        height=height,
        margin=dict(l=18, r=18, t=46, b=26),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1.0,
            title_text="",
            font=dict(size=11.5, color=p["text_main"]),
        ),
        hovermode="x unified",
        hoverlabel=dict(
            bgcolor=p["elevated"],
            bordercolor=p["border_strong"],
            font=dict(color=p["text_main"], size=12),
        ),
    )
    fig.update_xaxes(
        showgrid=False,
        zeroline=False,
        tickfont=dict(color=p["text_secondary"], size=11.5),
        title_font=dict(color=p["text_secondary"], size=11.5),
        linecolor=p["border"],
        showline=True,
    )
    fig.update_yaxes(
        showgrid=True,
        gridcolor=p["grid"],
        zeroline=False,
        tickfont=dict(color=p["text_secondary"], size=11.5),
        title_font=dict(color=p["text_secondary"], size=11.5),
        showline=False,
    )
    return fig


def temperature_trend_chart(
    df: pd.DataFrame,
    granularity: str = "Daily",
    tz_name: str = "UTC",
    theme: str = "dark",
) -> go.Figure:
    """Minimalist thin-line temperature trend across cities."""
    if df.empty:
        return _apply_base(go.Figure(), "Temperature Trend — No data for current selection", theme=theme)

    p = get_palette(theme)
    plot_df = df.copy()
    if granularity == "Hourly":
        x_col = "recorded_at_display"
        plot_df[x_col] = pd.to_datetime(plot_df["recorded_at"], utc=True).dt.tz_convert(tz_name)
        y_col = "temperature_celsius"
        title = f"Hourly Temperature Trend (°C, {tz_name})"
        x_title = f"Observation Time ({tz_name})"
    else:
        x_col = "summary_date"
        y_col = "avg_temperature"
        title = "Daily Average Temperature Trend (°C)"
        x_title = "Date (UTC)"

    color_map = build_city_color_map(plot_df["city_name"], theme=theme)
    fig = go.Figure()
    cities = sorted(plot_df["city_name"].dropna().unique())
    for idx, city in enumerate(cities):
        cdf = plot_df[plot_df["city_name"] == city].sort_values(x_col)
        fig.add_trace(
            go.Scatter(
                x=cdf[x_col],
                y=cdf[y_col],
                mode="lines",
                name=city,
                line=dict(color=color_map[city], width=1.9, shape="spline", smoothing=0.55),
                fill="tozeroy" if (len(cities) == 1 or idx == 0) else None,
                fillcolor=p["area_fill"] if (len(cities) == 1 or idx == 0) else None,
            )
        )
    fig = _apply_base(fig, title, theme=theme, height=350)
    fig.update_xaxes(title_text=x_title)
    fig.update_yaxes(title_text="°C")
    return fig


def city_comparison_bar_chart(
    summary_df: pd.DataFrame,
    metric_col: str = "avg_temperature",
    metric_label: str = "Average Temperature (°C)",
    title: str = "Average Temperature by City (°C)",
    theme: str = "dark",
) -> go.Figure:
    """Minimalist outlined emerald bar chart for city comparison."""
    if summary_df.empty or metric_col not in summary_df.columns:
        return _apply_base(go.Figure(), title, theme=theme)

    p = get_palette(theme)
    plot_df = summary_df.sort_values(metric_col, ascending=False).copy()
    bar_fill = "rgba(34, 197, 94, 0.16)" if theme == "dark" else "rgba(22, 163, 74, 0.16)"
    bar_line = p["success_bar"]

    has_country = "country" in plot_df.columns
    customdata = plot_df["country"].fillna("Unknown") if has_country else None
    hover = (
        "<b>%{x}</b> (%{customdata})<br>" + metric_label + ": %{y:.2f}<extra></extra>"
        if has_country
        else "<b>%{x}</b><br>" + metric_label + ": %{y:.2f}<extra></extra>"
    )
    fig = go.Figure(
        go.Bar(
            x=plot_df["city_name"],
            y=plot_df[metric_col],
            customdata=customdata,
            text=plot_df[metric_col].map(lambda v: f"{v:.1f}" if pd.notna(v) else "N/A"),
            textposition="outside",
            textfont=dict(color=p["text_main"], size=11.5),
            marker=dict(color=bar_fill, line=dict(color=bar_line, width=1.5)),
            hovertemplate=hover,
        )
    )
    fig = _apply_base(fig, title, theme=theme, height=340)
    fig.update_layout(showlegend=False, hovermode="x")
    fig.update_yaxes(title_text=metric_label)
    return fig


def humidity_trend_chart(
    df: pd.DataFrame,
    granularity: str = "Daily",
    tz_name: str = "UTC",
    theme: str = "dark",
) -> go.Figure:
    """Minimalist humidity area/line trend across selected cities."""
    if df.empty:
        return _apply_base(go.Figure(), "Humidity Trend — No data", theme=theme)

    p = get_palette(theme)
    plot_df = df.copy()
    if granularity == "Hourly":
        x_col = "recorded_at_display"
        plot_df[x_col] = pd.to_datetime(plot_df["recorded_at"], utc=True).dt.tz_convert(tz_name)
        y_col = "relative_humidity_pct"
        title = f"Hourly Relative Humidity Trend (%, {tz_name})"
    else:
        x_col = "summary_date"
        y_col = "avg_humidity"
        title = "Daily Average Relative Humidity (%)"

    agg = plot_df.groupby(x_col, as_index=False)[y_col].mean().sort_values(x_col)
    fig = go.Figure(
        go.Scatter(
            x=agg[x_col],
            y=agg[y_col],
            mode="lines",
            name="Mean Humidity",
            line=dict(color=p["accent"], width=1.9, shape="spline", smoothing=0.5),
            fill="tozeroy",
            fillcolor=p["area_fill"],
            hovertemplate="%{x}<br>Humidity: %{y:.1f}%<extra></extra>",
        )
    )
    fig = _apply_base(fig, title, theme=theme, height=300)
    fig.update_layout(showlegend=False)
    fig.update_yaxes(title_text="%")
    return fig


def single_city_daily_temp_chart(
    daily_df: pd.DataFrame,
    city_name: str,
    theme: str = "dark",
) -> go.Figure:
    """Daily min/max shaded band with monochrome average temperature and 7-day MA."""
    title = f"{city_name} — Daily Min, Avg & Max Temperature (°C)"
    if daily_df.empty:
        return _apply_base(go.Figure(), title, theme=theme)

    p = get_palette(theme)
    df = daily_df.sort_values("summary_date").copy()
    df["ma_7d"] = df["avg_temperature"].rolling(window=7, min_periods=1).mean()

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=df["summary_date"],
            y=df["max_temperature"],
            name="Daily Max",
            line=dict(color=p["text_secondary"], width=1.2, dash="dot"),
            mode="lines",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=df["summary_date"],
            y=df["min_temperature"],
            name="Daily Min",
            line=dict(color=p["text_secondary"], width=1.2, dash="dot"),
            fill="tonexty",
            fillcolor=p["area_fill"],
            mode="lines",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=df["summary_date"],
            y=df["avg_temperature"],
            name="Daily Avg",
            line=dict(color=p["accent"], width=2.0, shape="spline", smoothing=0.4),
            mode="lines",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=df["summary_date"],
            y=df["ma_7d"],
            name="7-Day Moving Avg",
            line=dict(color=p["success_bar"], width=1.7, dash="dash"),
            mode="lines",
        )
    )
    fig = _apply_base(fig, title, theme=theme, height=350)
    fig.update_xaxes(title_text="Date (UTC)")
    fig.update_yaxes(title_text="°C")
    return fig


def single_city_hourly_metric_chart(
    hourly_df: pd.DataFrame,
    metric_col: str,
    metric_label: str,
    title: str,
    color: str | None = None,
    tz_name: str = "UTC",
    theme: str = "dark",
) -> go.Figure:
    """Minimalist hourly line/area chart for temperature, humidity, or wind speed."""
    if hourly_df.empty or metric_col not in hourly_df.columns:
        return _apply_base(go.Figure(), title, theme=theme)

    p = get_palette(theme)
    line_color = color or p["accent"]
    df = hourly_df.sort_values("recorded_at").copy()
    df["display_time"] = pd.to_datetime(df["recorded_at"], utc=True).dt.tz_convert(tz_name)

    fig = go.Figure(
        go.Scatter(
            x=df["display_time"],
            y=df[metric_col],
            mode="lines",
            name=metric_label,
            line=dict(color=line_color, width=1.8),
            fill="tozeroy",
            fillcolor=p["area_fill"],
        )
    )
    fig = _apply_base(fig, title, theme=theme, height=310)
    fig.update_xaxes(title_text=f"Observation Time ({tz_name})")
    fig.update_yaxes(title_text=metric_label)
    fig.update_layout(showlegend=False)
    return fig


def daily_precipitation_bar_chart(
    daily_df: pd.DataFrame,
    city_name: str,
    theme: str = "dark",
) -> go.Figure:
    """Outlined emerald bar chart of daily precipitation (mm)."""
    title = f"{city_name} — Daily Precipitation (mm)"
    if daily_df.empty:
        return _apply_base(go.Figure(), title, theme=theme)

    p = get_palette(theme)
    df = daily_df.sort_values("summary_date").copy()
    df["total_precipitation"] = df["total_precipitation"].fillna(0.0)
    bar_fill = "rgba(34, 197, 94, 0.16)" if theme == "dark" else "rgba(22, 163, 74, 0.16)"

    fig = go.Figure(
        go.Bar(
            x=df["summary_date"],
            y=df["total_precipitation"],
            marker=dict(color=bar_fill, line=dict(color=p["success_bar"], width=1.4)),
            hovertemplate="%{x|%Y-%m-%d}<br>Precipitation: %{y:.2f} mm<extra></extra>",
        )
    )
    fig = _apply_base(fig, title, theme=theme, height=300)
    fig.update_layout(showlegend=False)
    fig.update_xaxes(title_text="Date (UTC)")
    fig.update_yaxes(title_text="mm")
    return fig


def multi_city_metric_series_chart(
    df: pd.DataFrame,
    metric_col: str,
    metric_label: str,
    title: str,
    granularity: str = "Daily",
    tz_name: str = "UTC",
    chart_type: str = "line",
    theme: str = "dark",
    color_map: Dict[str, str] | None = None,
) -> go.Figure:
    """Consistent dynamic multi-city time-series comparison for any weather metric."""
    if df.empty or metric_col not in df.columns:
        return _apply_base(go.Figure(), title, theme=theme)

    plot_df = df.copy()
    if granularity == "Hourly":
        x_col = "display_time"
        plot_df[x_col] = pd.to_datetime(plot_df["recorded_at"], utc=True).dt.tz_convert(tz_name)
        x_title = f"Observation Time ({tz_name})"
    else:
        x_col = "summary_date"
        x_title = "Date (UTC)"

    resolved_colors = color_map if color_map is not None else build_city_color_map(plot_df["city_name"], theme=theme)
    if chart_type == "bar":
        fig = px.bar(
            plot_df,
            x=x_col,
            y=metric_col,
            color="city_name",
            barmode="group",
            color_discrete_map=resolved_colors,
            labels={x_col: x_title, metric_col: metric_label, "city_name": "City"},
        )
    else:
        fig = px.line(
            plot_df,
            x=x_col,
            y=metric_col,
            color="city_name",
            color_discrete_map=resolved_colors,
            labels={x_col: x_title, metric_col: metric_label, "city_name": "City"},
        )
        fig.update_traces(line=dict(width=1.9))
    fig = _apply_base(fig, title, theme=theme, height=350)
    fig.update_layout(legend=dict(itemclick="toggle", itemdoubleclick="toggleothers"))
    return fig


def records_per_city_bar_chart(
    per_city_df: pd.DataFrame,
    theme: str = "dark",
) -> go.Figure:
    """Outlined emerald bar chart of warehouse records per city."""
    title = "Warehouse Records per City (dbo.weather_clean)"
    if per_city_df.empty:
        return _apply_base(go.Figure(), title, theme=theme)

    p = get_palette(theme)
    bar_fill = "rgba(34, 197, 94, 0.16)" if theme == "dark" else "rgba(22, 163, 74, 0.16)"
    fig = go.Figure(
        go.Bar(
            x=per_city_df["city_name"],
            y=per_city_df["hourly_records"],
            text=per_city_df["hourly_records"].map(lambda v: f"{int(v):,}"),
            textposition="outside",
            textfont=dict(color=p["text_main"], size=11.5),
            marker=dict(color=bar_fill, line=dict(color=p["success_bar"], width=1.5)),
            hovertemplate="<b>%{x}</b><br>Hourly Records: %{y:,}<extra></extra>",
        )
    )
    fig = _apply_base(fig, title, theme=theme, height=310)
    fig.update_layout(showlegend=False, hovermode="x")
    fig.update_yaxes(title_text="Records")
    return fig
