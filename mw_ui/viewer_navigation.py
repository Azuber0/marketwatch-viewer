"""Masthead, report controls and navigation shared by both read-only viewers."""
from contextlib import contextmanager
from html import escape
from pathlib import Path

import streamlit as st

from .dashboard import TABS


@contextmanager
def viewer_header(latest=""):
    st.html(Path(__file__).with_name("static") / "viewer-navigation.css")
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center",
                      key="market_masthead"):
        stamp = f'<small>최근 자료 <time>{escape(latest)}</time></small>' if latest else ""
        st.html(f'<div class="market-identity"><span class="market-symbol" aria-hidden="true"><i></i></span>'
                f'<div><strong>Market Watch</strong>{stamp}</div></div>', width="content")
        with st.container(horizontal=True, vertical_alignment="bottom", width="content", key="market_controls"):
            yield


def viewer_tab():
    tabs = st.tabs(list(TABS.values()), key="market_navigation", on_change="rerun")
    return next(key for key, panel in zip(TABS, tabs, strict=True) if panel.open)
