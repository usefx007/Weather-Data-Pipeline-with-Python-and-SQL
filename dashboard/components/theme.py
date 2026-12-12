"""Centralized WCAG 2.2 AA theme management for Minimalist Black (default) and Light modes.

Semantic tokens:
- Dark Mode (default):
  bg=#000000, sidebar=#0A0A0A, surface=#111111, input_bg=#171717,
  text_main=#FAFAFA, text_secondary=#A1A1AA, border=#333333,
  tag_bg=#262626, tag_text=#FAFAFA, hover_bg=#262626,
  btn_primary_bg=#FAFAFA, btn_primary_text=#000000.
- Light Mode (optional):
  bg=#FAFAFA, sidebar=#FFFFFF, surface=#FFFFFF, input_bg=#FFFFFF,
  text_main=#171717, text_secondary=#525252, border=#D4D4D4,
  tag_bg=#E5E5E5, tag_text=#171717, hover_bg=#F0F0F0,
  btn_primary_bg=#171717, btn_primary_text=#FFFFFF.

Persists user choice across multi-page navigation, browser refreshes, and
subsequent visits via st.session_state, st.query_params, and localStorage.
"""
from __future__ import annotations

from typing import Dict

import streamlit as st
import streamlit.components.v1 as components

DEFAULT_THEME = "dark"
VALID_THEMES = ("dark", "light")
STORAGE_KEY = "egypt_weather_analytics_theme"

PALETTES: Dict[str, Dict[str, str]] = {
    "dark": {
        "bg": "#000000",
        "sidebar": "#0A0A0A",
        "surface": "#111111",
        "elevated": "#171717",
        "input_bg": "#171717",
        "hover_bg": "#262626",
        "border": "#333333",
        "border_strong": "#71717A",
        "border_hover": "#A1A1AA",
        "text_main": "#FAFAFA",
        "text_secondary": "#A1A1AA",
        "text_muted": "#A1A1AA",
        "placeholder": "#A1A1AA",
        "tag_bg": "#262626",
        "tag_text": "#FAFAFA",
        "tag_border": "#404040",
        "btn_primary_bg": "#FAFAFA",
        "btn_primary_text": "#000000",
        "btn_secondary_bg": "#171717",
        "btn_secondary_text": "#FAFAFA",
        "focus_ring": "#FAFAFA",
        "accent": "#FAFAFA",
        "accent_inv": "#000000",
        "success": "#4ADE80",
        "success_bar": "#22C55E",
        "success_bg": "#052E16",
        "success_border": "#22C55E",
        "warning": "#FBBF24",
        "warning_bg": "#451A03",
        "warning_border": "#F59E0B",
        "error": "#F87171",
        "error_bg": "#450A0A",
        "error_border": "#EF4444",
        "grid": "#262626",
        "area_fill": "rgba(250, 250, 250, 0.08)",
        "sparkline_stroke": "#FAFAFA",
        "sparkline_fill": "rgba(250, 250, 250, 0.10)",
        "scrollbar_track": "#0A0A0A",
        "scrollbar_thumb": "#404040",
        "scrollbar_thumb_hover": "#525252",
        "disabled_bg": "#111111",
        "disabled_text": "#71717A",
    },
    "light": {
        "bg": "#FAFAFA",
        "sidebar": "#FFFFFF",
        "surface": "#FFFFFF",
        "elevated": "#F0F0F0",
        "input_bg": "#FFFFFF",
        "hover_bg": "#F0F0F0",
        "border": "#D4D4D4",
        "border_strong": "#737373",
        "border_hover": "#525252",
        "text_main": "#171717",
        "text_secondary": "#525252",
        "text_muted": "#525252",
        "placeholder": "#525252",
        "tag_bg": "#E5E5E5",
        "tag_text": "#171717",
        "tag_border": "#BDBDBD",
        "btn_primary_bg": "#171717",
        "btn_primary_text": "#FFFFFF",
        "btn_secondary_bg": "#FFFFFF",
        "btn_secondary_text": "#171717",
        "focus_ring": "#171717",
        "accent": "#171717",
        "accent_inv": "#FFFFFF",
        "success": "#15803D",
        "success_bar": "#16A34A",
        "success_bg": "#DCFCE7",
        "success_border": "#16A34A",
        "warning": "#B45309",
        "warning_bg": "#FEF3C7",
        "warning_border": "#D97706",
        "error": "#B91C1C",
        "error_bg": "#FEE2E2",
        "error_border": "#DC2626",
        "grid": "#E5E5E5",
        "area_fill": "rgba(23, 23, 23, 0.06)",
        "sparkline_stroke": "#171717",
        "sparkline_fill": "rgba(23, 23, 23, 0.08)",
        "scrollbar_track": "#F5F5F5",
        "scrollbar_thumb": "#A3A3A3",
        "scrollbar_thumb_hover": "#737373",
        "disabled_bg": "#F5F5F5",
        "disabled_text": "#737373",
    },
}


def get_palette(theme: str) -> Dict[str, str]:
    """Return the centralized color tokens for 'dark' or 'light' mode."""
    return PALETTES["light"] if theme == "light" else PALETTES["dark"]


def resolve_initial_theme(
    session_theme: str | None = None,
    query_theme: str | None = None,
) -> str:
    """Resolve active theme deterministically; defaults to 'dark' on first visit."""
    if query_theme in VALID_THEMES:
        return query_theme
    if session_theme in VALID_THEMES:
        return session_theme
    return DEFAULT_THEME


def init_theme() -> str:
    """Initialize theme state, synchronize with URL query params & localStorage, and apply CSS."""
    qp_val = st.query_params.get("theme")
    if isinstance(qp_val, list):
        qp_val = qp_val[0] if qp_val else None

    session_val = st.session_state.get("theme")
    theme = resolve_initial_theme(session_theme=session_val, query_theme=qp_val)
    st.session_state["theme"] = theme

    if qp_val != theme and "theme_user_set" in st.session_state:
        st.query_params["theme"] = theme

    user_set_js = "true" if st.session_state.get("theme_user_set") else "false"
    components.html(
        f"""
        <script>
        (function() {{
            try {{
                const key = "{STORAGE_KEY}";
                const current = "{theme}";
                const userSet = {user_set_js};
                const parentWin = window.parent;
                const parentDoc = parentWin.document;
                if (parentDoc && parentDoc.documentElement) {{
                    parentDoc.documentElement.setAttribute("data-theme", current);
                    parentDoc.documentElement.style.colorScheme = current;
                }}
                const params = new URLSearchParams(parentWin.location.search);
                if (userSet || params.has("theme")) {{
                    parentWin.localStorage.setItem(key, current);
                }} else {{
                    const saved = parentWin.localStorage.getItem(key);
                    if (saved && saved !== current && (saved === "light" || saved === "dark")) {{
                        params.set("theme", saved);
                        const nextUrl = parentWin.location.pathname + "?" + params.toString() + parentWin.location.hash;
                        parentWin.location.replace(nextUrl);
                    }}
                }}
            }} catch (e) {{}}
        }})();
        </script>
        """,
        height=0,
        width=0,
    )

    apply_theme_css(theme)
    return theme


def toggle_theme() -> str:
    """Switch between dark and light themes and persist across navigation & refreshes."""
    current = st.session_state.get("theme", DEFAULT_THEME)
    next_theme = "light" if current == "dark" else "dark"
    st.session_state["theme"] = next_theme
    st.session_state["theme_user_set"] = True
    st.query_params["theme"] = next_theme
    return next_theme


def render_theme_toggle(key_suffix: str = "top") -> None:
    """Render a high-contrast Sun/Moon theme toggle button."""
    current = st.session_state.get("theme", DEFAULT_THEME)
    label = "☀ Light" if current == "dark" else "☾ Dark"
    help_text = "Switch to Light Mode" if current == "dark" else "Switch to Dark Mode"
    if st.button(
        label,
        key=f"theme_toggle_{key_suffix}",
        help=help_text,
        type="secondary",
        use_container_width=True,
    ):
        toggle_theme()
        st.rerun()


def build_theme_css(theme: str) -> str:
    """Generate comprehensive WCAG 2.2 AA CSS for all Streamlit, BaseWeb, and custom components."""
    p = get_palette(theme)
    color_scheme = "dark" if theme == "dark" else "light"
    return f"""
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

        :root,
        html,
        body {{
            color-scheme: {color_scheme};
            --bg: {p["bg"]};
            --sidebar: {p["sidebar"]};
            --surface: {p["surface"]};
            --elevated: {p["elevated"]};
            --input-bg: {p["input_bg"]};
            --hover-bg: {p["hover_bg"]};
            --border: {p["border"]};
            --border-strong: {p["border_strong"]};
            --border-hover: {p["border_hover"]};
            --text-main: {p["text_main"]};
            --text-secondary: {p["text_secondary"]};
            --text-muted: {p["text_muted"]};
            --placeholder: {p["placeholder"]};
            --tag-bg: {p["tag_bg"]};
            --tag-text: {p["tag_text"]};
            --tag-border: {p["tag_border"]};
            --btn-primary-bg: {p["btn_primary_bg"]};
            --btn-primary-text: {p["btn_primary_text"]};
            --btn-secondary-bg: {p["btn_secondary_bg"]};
            --btn-secondary-text: {p["btn_secondary_text"]};
            --focus-ring: {p["focus_ring"]};
            --accent: {p["accent"]};
            --accent-inv: {p["accent_inv"]};
            --success: {p["success"]};
            --success-bar: {p["success_bar"]};
            --success-bg: {p["success_bg"]};
            --success-border: {p["success_border"]};
            --warning: {p["warning"]};
            --warning-bg: {p["warning_bg"]};
            --warning-border: {p["warning_border"]};
            --error: {p["error"]};
            --error-bg: {p["error_bg"]};
            --error-border: {p["error_border"]};
            --scrollbar-track: {p["scrollbar_track"]};
            --scrollbar-thumb: {p["scrollbar_thumb"]};
            --scrollbar-thumb-hover: {p["scrollbar_thumb_hover"]};
            --disabled-bg: {p["disabled_bg"]};
            --disabled-text: {p["disabled_text"]};

            /* Glide Data Grid (Streamlit st.dataframe) theme tokens */
            --gdg-bg-cell: {p["surface"]};
            --gdg-bg-cell-medium: {p["elevated"]};
            --gdg-bg-header: {p["elevated"]};
            --gdg-bg-header-has-focus: {p["hover_bg"]};
            --gdg-bg-header-hovered: {p["hover_bg"]};
            --gdg-bg-bubble: {p["tag_bg"]};
            --gdg-bg-bubble-selected: {p["hover_bg"]};
            --gdg-bg-search-result: {p["hover_bg"]};
            --gdg-border-color: {p["border"]};
            --gdg-horizontal-border-color: {p["border"]};
            --gdg-text-dark: {p["text_main"]};
            --gdg-text-medium: {p["text_secondary"]};
            --gdg-text-light: {p["text_secondary"]};
            --gdg-text-bubble: {p["tag_text"]};
            --gdg-text-header: {p["text_main"]};
            --gdg-text-header-selected: {p["text_main"]};
            --gdg-accent-color: {p["accent"]};
            --gdg-accent-fg: {p["accent_inv"]};
            --gdg-accent-light: {p["hover_bg"]};
        }}

        /* ------------------------------------------------------------------
         * App Shell, Header & Sidebar
         * ------------------------------------------------------------------ */
        html, body, [data-testid="stAppViewContainer"], .stApp {{
            background-color: var(--bg) !important;
            color: var(--text-main) !important;
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif !important;
        }}

        [data-testid="stHeader"],
        [data-testid="stAppHeader"] {{
            background-color: var(--bg) !important;
            color: var(--text-main) !important;
            border-bottom: 1px solid var(--border) !important;
        }}

        [data-testid="stHeader"] button,
        [data-testid="stHeader"] svg,
        [data-testid="stHeader"] [data-testid="stIconMaterial"],
        [data-testid="stSidebarCollapseButton"] button,
        [data-testid="stSidebarCollapseButton"] svg,
        [data-testid="collapsedControl"] button,
        [data-testid="collapsedControl"] svg {{
            color: var(--text-main) !important;
            fill: currentColor !important;
        }}

        section[data-testid="stSidebar"],
        section[data-testid="stSidebar"] > div:first-child {{
            background-color: var(--sidebar) !important;
            color: var(--text-main) !important;
            border-right: 1px solid var(--border) !important;
        }}

        section[data-testid="stSidebar"] > div {{
            padding-top: 1.1rem;
        }}

        /* ------------------------------------------------------------------
         * Sidebar Navigation Links & Material Icons (All States)
         * ------------------------------------------------------------------ */
        section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] {{
            background-color: transparent !important;
            border: 1px solid transparent !important;
            border-radius: 7px !important;
            padding: 0.44rem 0.65rem !important;
            margin-bottom: 0.16rem !important;
            color: var(--text-secondary) !important;
            transition: background-color 0.12s ease, border-color 0.12s ease, color 0.12s ease;
        }}

        section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] p,
        section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] span {{
            color: var(--text-secondary) !important;
            font-size: 0.86rem !important;
            font-weight: 500 !important;
            opacity: 1 !important;
        }}

        section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] [data-testid="stIconMaterial"],
        section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"] svg {{
            color: var(--text-secondary) !important;
            fill: currentColor !important;
            opacity: 1 !important;
        }}

        section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]:hover {{
            background-color: var(--hover-bg) !important;
            border-color: var(--border) !important;
        }}

        section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]:hover p,
        section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]:hover span,
        section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]:hover [data-testid="stIconMaterial"],
        section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]:hover svg {{
            color: var(--text-main) !important;
        }}

        section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"][aria-current="page"] {{
            background-color: var(--hover-bg) !important;
            border: 1px solid var(--border) !important;
            border-left: 3px solid var(--accent) !important;
        }}

        section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"][aria-current="page"] p,
        section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"][aria-current="page"] span,
        section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"][aria-current="page"] [data-testid="stIconMaterial"],
        section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"][aria-current="page"] svg {{
            color: var(--text-main) !important;
            font-weight: 600 !important;
            opacity: 1 !important;
        }}

        section[data-testid="stSidebar"] a[data-testid="stPageLink-NavLink"]:focus-visible {{
            outline: 2px solid var(--focus-ring) !important;
            outline-offset: 1px !important;
        }}

        /* ------------------------------------------------------------------
         * Widget Labels, Captions & Typography
         * ------------------------------------------------------------------ */
        [data-testid="stWidgetLabel"],
        [data-testid="stWidgetLabel"] p,
        [data-testid="stWidgetLabel"] label,
        [data-testid="stWidgetLabel"] span,
        .stMarkdown p,
        .stMarkdown li {{
            color: var(--text-main) !important;
            opacity: 1 !important;
        }}

        [data-testid="stWidgetLabel"] p {{
            font-size: 0.82rem !important;
            font-weight: 500 !important;
        }}

        .stCaption,
        [data-testid="stCaptionContainer"],
        [data-testid="stCaptionContainer"] p,
        [data-testid="stCaptionContainer"] span {{
            color: var(--text-secondary) !important;
            opacity: 1 !important;
        }}

        code {{
            background-color: var(--elevated) !important;
            color: var(--text-main) !important;
            border: 1px solid var(--border);
            border-radius: 4px;
            padding: 0.08rem 0.32rem;
        }}

        /* ------------------------------------------------------------------
         * Text Inputs, Number Inputs & Date Inputs (All States)
         * ------------------------------------------------------------------ */
        [data-testid="stTextInput"] [data-baseweb="input"],
        [data-testid="stTextInput"] [data-baseweb="base-input"],
        [data-testid="stNumberInput"] [data-baseweb="input"],
        [data-testid="stNumberInput"] [data-baseweb="base-input"],
        [data-testid="stDateInput"] [data-baseweb="input"],
        [data-testid="stDateInput"] [data-baseweb="base-input"],
        .stTextInput [data-baseweb="input"],
        .stNumberInput [data-baseweb="input"],
        .stDateInput [data-baseweb="input"] {{
            background-color: var(--input-bg) !important;
            color: var(--text-main) !important;
            border: 1px solid var(--border) !important;
            border-radius: 7px !important;
        }}

        [data-testid="stTextInput"] [data-baseweb="base-input"],
        [data-testid="stNumberInput"] [data-baseweb="base-input"],
        [data-testid="stDateInput"] [data-baseweb="base-input"] {{
            border: none !important;
        }}

        [data-testid="stTextInput"] input,
        [data-testid="stNumberInput"] input,
        [data-testid="stDateInput"] input,
        .stTextInput input,
        .stNumberInput input,
        .stDateInput input {{
            background-color: var(--input-bg) !important;
            color: var(--text-main) !important;
            -webkit-text-fill-color: var(--text-main) !important;
            caret-color: var(--text-main) !important;
            opacity: 1 !important;
        }}

        [data-testid="stTextInput"] input::placeholder,
        [data-testid="stNumberInput"] input::placeholder,
        [data-testid="stDateInput"] input::placeholder {{
            color: var(--placeholder) !important;
            -webkit-text-fill-color: var(--placeholder) !important;
            opacity: 1 !important;
        }}

        [data-testid="stTextInput"] [data-baseweb="input"]:hover,
        [data-testid="stNumberInput"] [data-baseweb="input"]:hover,
        [data-testid="stDateInput"] [data-baseweb="input"]:hover {{
            border-color: var(--border-hover) !important;
        }}

        [data-testid="stTextInput"] [data-baseweb="input"]:focus-within,
        [data-testid="stNumberInput"] [data-baseweb="input"]:focus-within,
        [data-testid="stDateInput"] [data-baseweb="input"]:focus-within {{
            border-color: var(--focus-ring) !important;
            box-shadow: 0 0 0 1px var(--focus-ring) !important;
        }}

        [data-testid="stDateInput"] svg,
        [data-testid="stDateInput"] button,
        [data-testid="stNumberInput"] button,
        [data-testid="stNumberInput"] svg,
        [data-testid="stTextInput"] button,
        [data-testid="stTextInput"] svg {{
            color: var(--text-secondary) !important;
            fill: currentColor !important;
            background-color: transparent !important;
        }}

        [data-testid="stDateInput"] button:hover,
        [data-testid="stNumberInput"] button:hover,
        [data-testid="stTextInput"] button:hover {{
            background-color: var(--hover-bg) !important;
            color: var(--text-main) !important;
        }}

        /* ------------------------------------------------------------------
         * Selectbox & Multiselect Inputs, Selected Tags & Removal Icons
         * ------------------------------------------------------------------ */
        [data-testid="stSelectbox"] [data-baseweb="select"] > div,
        [data-testid="stMultiSelect"] [data-baseweb="select"] > div,
        .stSelectbox [data-baseweb="select"] > div,
        .stMultiSelect [data-baseweb="select"] > div {{
            background-color: var(--input-bg) !important;
            color: var(--text-main) !important;
            border: 1px solid var(--border) !important;
            border-radius: 7px !important;
        }}

        [data-testid="stSelectbox"] [data-baseweb="select"] > div:hover,
        [data-testid="stMultiSelect"] [data-baseweb="select"] > div:hover {{
            border-color: var(--border-hover) !important;
        }}

        [data-testid="stSelectbox"] [data-baseweb="select"] > div:focus-within,
        [data-testid="stMultiSelect"] [data-baseweb="select"] > div:focus-within {{
            border-color: var(--focus-ring) !important;
            box-shadow: 0 0 0 1px var(--focus-ring) !important;
        }}

        [data-testid="stSelectbox"] [data-baseweb="select"] div,
        [data-testid="stSelectbox"] [data-baseweb="select"] span,
        [data-testid="stSelectbox"] [data-baseweb="select"] input,
        [data-testid="stMultiSelect"] [data-baseweb="select"] input {{
            color: var(--text-main) !important;
            -webkit-text-fill-color: var(--text-main) !important;
            opacity: 1 !important;
        }}

        [data-testid="stSelectbox"] [data-baseweb="select"] svg,
        [data-testid="stMultiSelect"] [data-baseweb="select"] svg {{
            color: var(--text-secondary) !important;
            fill: currentColor !important;
            opacity: 1 !important;
        }}

        [data-testid="stSelectbox"] [data-baseweb="select"] svg:hover,
        [data-testid="stMultiSelect"] [data-baseweb="select"] svg:hover {{
            color: var(--text-main) !important;
        }}

        /* Multiselect Selected City Tags & Close Icons */
        [data-testid="stMultiSelect"] span[data-baseweb="tag"],
        .stMultiSelect span[data-baseweb="tag"],
        span[data-baseweb="tag"] {{
            background-color: var(--tag-bg) !important;
            color: var(--tag-text) !important;
            border: 1px solid var(--tag-border) !important;
            border-radius: 6px !important;
            opacity: 1 !important;
        }}

        span[data-baseweb="tag"] span,
        span[data-baseweb="tag"] div,
        span[data-baseweb="tag"] [title] {{
            color: var(--tag-text) !important;
            -webkit-text-fill-color: var(--tag-text) !important;
            opacity: 1 !important;
        }}

        span[data-baseweb="tag"] [role="presentation"],
        span[data-baseweb="tag"] button,
        span[data-baseweb="tag"] svg {{
            color: var(--tag-text) !important;
            fill: currentColor !important;
            opacity: 0.85 !important;
        }}

        span[data-baseweb="tag"] [role="presentation"]:hover,
        span[data-baseweb="tag"] button:hover,
        span[data-baseweb="tag"] svg:hover {{
            opacity: 1 !important;
        }}

        /* ------------------------------------------------------------------
         * Portaled Dropdown Menus, Listboxes, Calendar Popovers & Tooltips
         * (Rendered outside .stApp directly under body by BaseWeb)
         * ------------------------------------------------------------------ */
        [data-baseweb="popover"],
        [data-baseweb="popover"] > div,
        [data-baseweb="menu"],
        [data-testid="stSelectboxVirtualDropdown"],
        [data-testid="stMultiSelectDropdown"],
        div[role="listbox"],
        ul[role="listbox"] {{
            background-color: var(--surface) !important;
            color: var(--text-main) !important;
            border-color: var(--border) !important;
        }}

        [data-baseweb="popover"] > div {{
            border: 1px solid var(--border) !important;
            border-radius: 8px !important;
            box-shadow: 0 8px 24px rgba(0, 0, 0, 0.25) !important;
        }}

        [data-baseweb="menu"] li,
        [role="listbox"] [role="option"],
        [data-baseweb="popover"] [role="option"] {{
            background-color: var(--surface) !important;
            color: var(--text-main) !important;
            opacity: 1 !important;
        }}

        [data-baseweb="menu"] li:hover,
        [role="listbox"] [role="option"]:hover,
        [data-baseweb="popover"] [role="option"]:hover,
        [role="listbox"] [role="option"][aria-selected="true"],
        [data-baseweb="popover"] [role="option"][aria-selected="true"] {{
            background-color: var(--hover-bg) !important;
            color: var(--text-main) !important;
        }}

        [data-baseweb="popover"] [role="option"] span,
        [data-baseweb="popover"] [role="option"] div {{
            color: var(--text-main) !important;
        }}

        /* Date Picker Calendar Popover */
        [data-baseweb="calendar"],
        [data-testid="stDateInputCalendar"] {{
            background-color: var(--surface) !important;
            color: var(--text-main) !important;
            border-radius: 8px !important;
        }}

        [data-baseweb="calendar"] div,
        [data-baseweb="calendar"] span,
        [data-baseweb="calendar"] button,
        [data-baseweb="calendar"] [role="gridcell"],
        [data-baseweb="calendar"] [role="columnheader"] {{
            color: var(--text-main) !important;
            background-color: transparent !important;
        }}

        [data-baseweb="calendar"] [role="columnheader"] {{
            color: var(--text-secondary) !important;
            font-weight: 600 !important;
        }}

        [data-baseweb="calendar"] button:hover,
        [data-baseweb="calendar"] [role="gridcell"]:hover {{
            background-color: var(--hover-bg) !important;
            color: var(--text-main) !important;
        }}

        [data-baseweb="calendar"] [aria-selected="true"] {{
            background-color: var(--btn-primary-bg) !important;
            color: var(--btn-primary-text) !important;
            font-weight: 600 !important;
        }}

        [data-baseweb="calendar"] [aria-disabled="true"],
        [data-baseweb="calendar"] button:disabled {{
            color: var(--disabled-text) !important;
            opacity: 0.55 !important;
        }}

        [data-baseweb="calendar"] svg {{
            color: var(--text-main) !important;
            fill: currentColor !important;
        }}

        /* Tooltips */
        [data-testid="stTooltipContent"],
        [data-baseweb="tooltip"] > div,
        div[role="tooltip"] {{
            background-color: var(--elevated) !important;
            color: var(--text-main) !important;
            border: 1px solid var(--border) !important;
            border-radius: 6px !important;
        }}

        [data-testid="stTooltipContent"] p,
        [data-testid="stTooltipContent"] span,
        div[role="tooltip"] p {{
            color: var(--text-main) !important;
        }}

        /* ------------------------------------------------------------------
         * Radio Buttons & Checkboxes (Selected, Unselected, Hover, Focus)
         * ------------------------------------------------------------------ */
        [data-testid="stRadio"] label,
        [data-testid="stRadio"] label p,
        [data-testid="stRadio"] label span,
        [data-testid="stCheckbox"] label,
        [data-testid="stCheckbox"] label p,
        [data-testid="stCheckbox"] label span {{
            color: var(--text-main) !important;
            opacity: 1 !important;
        }}

        /* Unselected radio outer circle */
        [data-testid="stRadio"] label > div:first-child {{
            background-color: var(--input-bg) !important;
            border: 2px solid var(--border-strong) !important;
        }}

        /* Selected radio circle & inner dot */
        [data-testid="stRadio"] label:has(input:checked) > div:first-child {{
            background-color: var(--btn-primary-bg) !important;
            border: 2px solid var(--btn-primary-bg) !important;
        }}

        [data-testid="stRadio"] label:has(input:checked) > div:first-child > div {{
            background-color: var(--btn-primary-text) !important;
        }}

        [data-testid="stRadio"] label:hover > div:first-child {{
            border-color: var(--text-main) !important;
        }}

        /* Checkboxes */
        [data-testid="stCheckbox"] label > span:first-child {{
            background-color: var(--input-bg) !important;
            border: 2px solid var(--border-strong) !important;
        }}

        [data-testid="stCheckbox"] label:has(input:checked) > span:first-child {{
            background-color: var(--btn-primary-bg) !important;
            border-color: var(--btn-primary-bg) !important;
        }}

        [data-testid="stCheckbox"] label:has(input:checked) svg {{
            color: var(--btn-primary-text) !important;
            fill: currentColor !important;
        }}

        /* ------------------------------------------------------------------
         * Primary, Secondary, Download & Link Buttons (All Interactive States)
         * ------------------------------------------------------------------ */
        button[data-testid="stBaseButton-secondary"],
        button[data-testid="baseButton-secondary"],
        a[data-testid="stBaseLinkButton-secondary"],
        .stButton > button:not([kind="primary"]),
        .stDownloadButton > button,
        .stLinkButton > a {{
            background-color: var(--btn-secondary-bg) !important;
            color: var(--btn-secondary-text) !important;
            border: 1px solid var(--border) !important;
            border-radius: 7px !important;
            font-weight: 500 !important;
            font-size: 0.84rem !important;
            opacity: 1 !important;
            transition: border-color 0.12s ease, background-color 0.12s ease, color 0.12s ease;
        }}

        button[data-testid="stBaseButton-secondary"] p,
        button[data-testid="stBaseButton-secondary"] span,
        button[data-testid="baseButton-secondary"] p,
        a[data-testid="stBaseLinkButton-secondary"] p,
        .stButton > button:not([kind="primary"]) p,
        .stDownloadButton > button p,
        .stLinkButton > a p {{
            color: var(--btn-secondary-text) !important;
            opacity: 1 !important;
        }}

        button[data-testid="stBaseButton-secondary"]:hover,
        button[data-testid="baseButton-secondary"]:hover,
        a[data-testid="stBaseLinkButton-secondary"]:hover,
        .stButton > button:not([kind="primary"]):hover,
        .stDownloadButton > button:hover,
        .stLinkButton > a:hover {{
            background-color: var(--hover-bg) !important;
            border-color: var(--border-hover) !important;
            color: var(--text-main) !important;
        }}

        button[data-testid="stBaseButton-secondary"]:focus,
        button[data-testid="stBaseButton-secondary"]:active,
        .stButton > button:not([kind="primary"]):focus,
        .stButton > button:not([kind="primary"]):active,
        .stDownloadButton > button:focus,
        .stLinkButton > a:focus {{
            background-color: var(--btn-secondary-bg) !important;
            color: var(--btn-secondary-text) !important;
            border-color: var(--focus-ring) !important;
            box-shadow: 0 0 0 2px var(--hover-bg) !important;
        }}


        /* ------------------------------------------------------------------
         * Segmented Control (Focus Mode: Single City / Compare Cities / All)
         * ------------------------------------------------------------------ */
        [data-testid="stSegmentedControl"] [data-baseweb="button-group"] {{
            background-color: var(--input-bg) !important;
            border: 1px solid var(--border) !important;
            border-radius: 8px !important;
            padding: 2px !important;
            gap: 2px !important;
        }}

        [data-testid="stSegmentedControl"] button {{
            background-color: transparent !important;
            color: var(--text-secondary) !important;
            border: 1px solid transparent !important;
            border-radius: 6px !important;
            font-size: 0.80rem !important;
            font-weight: 500 !important;
            opacity: 1 !important;
            transition: background-color 0.12s ease, color 0.12s ease, border-color 0.12s ease;
        }}

        [data-testid="stSegmentedControl"] button p,
        [data-testid="stSegmentedControl"] button span {{
            color: var(--text-secondary) !important;
            opacity: 1 !important;
        }}

        [data-testid="stSegmentedControl"] button:hover {{
            background-color: var(--hover-bg) !important;
            color: var(--text-main) !important;
        }}

        [data-testid="stSegmentedControl"] button:hover p,
        [data-testid="stSegmentedControl"] button:hover span {{
            color: var(--text-main) !important;
        }}

        [data-testid="stSegmentedControl"] button[data-testid="stBaseButton-segmented_controlActive"],
        [data-testid="stSegmentedControl"] button[aria-pressed="true"],
        [data-testid="stSegmentedControl"] button[aria-checked="true"] {{
            background-color: var(--btn-primary-bg) !important;
            color: var(--btn-primary-text) !important;
            border-color: var(--btn-primary-bg) !important;
            font-weight: 600 !important;
        }}

        [data-testid="stSegmentedControl"] button[data-testid="stBaseButton-segmented_controlActive"] p,
        [data-testid="stSegmentedControl"] button[data-testid="stBaseButton-segmented_controlActive"] span,
        [data-testid="stSegmentedControl"] button[aria-pressed="true"] p,
        [data-testid="stSegmentedControl"] button[aria-pressed="true"] span,
        [data-testid="stSegmentedControl"] button[aria-checked="true"] p,
        [data-testid="stSegmentedControl"] button[aria-checked="true"] span {{
            color: var(--btn-primary-text) !important;
            font-weight: 600 !important;
        }}

        [data-testid="stSegmentedControl"] button:focus-visible {{
            outline: 2px solid var(--focus-ring) !important;
            outline-offset: 1px !important;
        }}

        /* Primary Buttons */
        button[data-testid="stBaseButton-primary"],
        button[data-testid="baseButton-primary"],
        .stButton > button[kind="primary"] {{
            background-color: var(--btn-primary-bg) !important;
            color: var(--btn-primary-text) !important;
            border: 1px solid var(--btn-primary-bg) !important;
            border-radius: 7px !important;
            font-weight: 600 !important;
            font-size: 0.84rem !important;
        }}

        button[data-testid="stBaseButton-primary"] p,
        button[data-testid="stBaseButton-primary"] span,
        .stButton > button[kind="primary"] p {{
            color: var(--btn-primary-text) !important;
        }}

        button:disabled,
        [data-testid="stBaseButton-secondary"]:disabled,
        [data-testid="stBaseButton-primary"]:disabled {{
            background-color: var(--disabled-bg) !important;
            color: var(--disabled-text) !important;
            border-color: var(--border) !important;
            cursor: not-allowed !important;
            opacity: 0.7 !important;
        }}

        /* ------------------------------------------------------------------
         * Tabs, Alerts, Dataframes & Scrollbars
         * ------------------------------------------------------------------ */
        button[data-baseweb="tab"] {{
            color: var(--text-secondary) !important;
            font-size: 0.85rem !important;
            font-weight: 500 !important;
        }}

        button[data-baseweb="tab"]:hover {{
            color: var(--text-main) !important;
        }}

        button[data-baseweb="tab"][aria-selected="true"] {{
            color: var(--text-main) !important;
            font-weight: 600 !important;
            border-bottom-color: var(--accent) !important;
        }}

        [data-testid="stAlert"] {{
            background-color: var(--surface) !important;
            color: var(--text-main) !important;
            border: 1px solid var(--border) !important;
            border-radius: 8px !important;
        }}

        [data-testid="stAlert"] p {{
            color: var(--text-main) !important;
        }}

        [data-testid="stDataFrame"] {{
            background-color: var(--surface) !important;
            border: 1px solid var(--border) !important;
            border-radius: 8px !important;
            overflow: hidden;
            font-variant-numeric: tabular-nums;
        }}

        [data-testid="stDataFrame"] [data-testid="stElementToolbar"] {{
            background-color: var(--elevated) !important;
            border: 1px solid var(--border) !important;
        }}

        [data-testid="stDataFrame"] [data-testid="stElementToolbar"] button,
        [data-testid="stDataFrame"] [data-testid="stElementToolbar"] svg {{
            color: var(--text-main) !important;
            fill: currentColor !important;
        }}

        /* Custom Scrollbars */
        ::-webkit-scrollbar {{
            width: 8px;
            height: 8px;
        }}
        ::-webkit-scrollbar-track {{
            background: var(--scrollbar-track);
        }}
        ::-webkit-scrollbar-thumb {{
            background: var(--scrollbar-thumb);
            border-radius: 999px;
        }}
        ::-webkit-scrollbar-thumb:hover {{
            background: var(--scrollbar-thumb-hover);
        }}

        iframe[height="0"] {{
            display: none !important;
        }}
    """


def apply_theme_css(theme: str) -> None:
    """Inject centralized dark/light CSS variables and Streamlit/BaseWeb component overrides."""
    css = build_theme_css(theme)
    st.markdown(f'<style id="egypt-weather-theme-{theme}">{css}</style>', unsafe_allow_html=True)
