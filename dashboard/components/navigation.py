"""Shared minimalist sidebar navigation component (Ref 1 & Ref 2 style)."""
from __future__ import annotations

import streamlit as st


def render_sidebar_navigation() -> None:
    """Render compact grouped sidebar branding and navigation across all 5 pages."""
    st.sidebar.markdown(
        """
        <div class="sidebar-brand">
            <div class="sidebar-brand-title">
                <span class="sidebar-brand-dot"></span>
                Global Weather Analytics
            </div>
            <div class="sidebar-brand-sub">DEPI | Data Engineering Track</div>
        </div>
        <div class="nav-section-label">Analytics</div>
        """,
        unsafe_allow_html=True,
    )
    st.sidebar.page_link("app.py", label="Overview", icon=":material/dashboard:")
    st.sidebar.page_link("pages/1_City_Analysis.py", label="City Analysis", icon=":material/show_chart:")
    st.sidebar.page_link("pages/2_City_Comparison.py", label="City Comparison", icon=":material/compare_arrows:")

    st.sidebar.markdown('<div class="nav-section-label">Data Engineering</div>', unsafe_allow_html=True)
    st.sidebar.page_link(
        "pages/3_Pipeline_Monitoring.py",
        label="Data Pipeline & Monitoring",
        icon=":material/account_tree:",
    )
    st.sidebar.page_link("pages/4_Data_Explorer.py", label="Data Explorer", icon=":material/table_rows:")
