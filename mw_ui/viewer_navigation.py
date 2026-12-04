"""Shared screen navigation for the local and hosted read-only viewers."""
from pathlib import Path

import streamlit as st

from .dashboard import TABS


def viewer_tab():
    st.html(Path(__file__).with_name("static") / "viewer-navigation.css")
    tabs = st.tabs(list(TABS.values()), key="market_navigation", on_change="rerun")
    return next(key for key, panel in zip(TABS, tabs, strict=True) if panel.open)
