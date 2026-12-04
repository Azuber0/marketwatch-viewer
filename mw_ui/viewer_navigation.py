"""Masthead, report controls and navigation shared by both read-only viewers."""
from html import escape
from pathlib import Path

import streamlit as st

from .assets import inline_assets
from .dashboard import BRAND_MARK, SUBTITLES, TABS, render_dashboard


def viewer_tab(example=False):
    st.html(Path(__file__).with_name("static") / "viewer-navigation.css")
    with st.container(horizontal=True, gap=None, vertical_alignment="center", key="market_masthead"):
        st.html(f'<div class="market-identity">{BRAND_MARK}<strong>MarketWatch</strong></div>', width="content")
        tabs = st.tabs(list(TABS.values()), key="market_navigation", on_change="rerun")
        mode = "예시 데이터" if example else "실데이터"
        st.html(f'<span class="market-mode">{mode}</span>', width="content")
    return next(key for key, panel in zip(TABS, tabs, strict=True) if panel.open)


def viewer_toolbar():
    with st.container(horizontal=True, vertical_alignment="center", key="market_toolbar"):
        heading = st.empty()
        controls = st.container(horizontal=True, vertical_alignment="bottom", width="content", key="market_controls")
    return heading, controls


def show_report(heading, tab, model, layout, *, example=False, latest="", supply_targets=()):
    history = model.get("history_kind")
    notes = [SUBTITLES[tab]]
    if latest:
        notes.append(f"최근 자료 {latest}")
    if history:
        notes.append(history)
    heading.html(f'<header class="desk-heading"><h1>{escape(TABS[tab])}</h1>'
                 f'<p>{escape(" · ".join(notes))}</p></header>')
    page = render_dashboard(model, tab, example=example, output=True, embedded=True, layout=layout,
                            supply_targets=supply_targets)
    # The host scrolls while the content-height report iframe is replaced on rerun.
    reset_on_tab_change = """<script>
    {
        const main = window.frameElement?.closest('[data-testid="stMain"]');
        const tab = document.body.dataset.tab;
        if (main && tab) {
            if (main.dataset.marketReportTab && main.dataset.marketReportTab !== tab) {
                main.scrollTo({top: 0, behavior: "instant"});
            }
            main.dataset.marketReportTab = tab;
        }
    }
    </script>"""
    st.iframe(inline_assets(page).replace("</body>", reset_on_tab_change + "</body>"), height="content", alt=TABS[tab])
