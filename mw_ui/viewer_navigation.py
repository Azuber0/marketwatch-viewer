"""Masthead, report controls and navigation shared by both read-only viewers."""
from html import escape
from pathlib import Path

import streamlit as st

from .assets import inline_assets
from .dashboard import BRAND_MARK, SUBTITLES, TABS, render_dashboard


# Observe selection in the Streamlit document, which owns the scrollbar.
# Its report iframe still displays the old tab while the server rebuilds the page.
_TAB_SCROLL = """<script>
(() => {
    const main = document.querySelector('[data-testid="stMain"]');
    if (!main || main.dataset.marketTabScroll) return;
    main.dataset.marketTabScroll = "active";
    const activeTab = '.st-key-market_navigation [role="tab"][aria-selected="true"]';
    let current = main.querySelector(activeTab)?.textContent;
    const observer = new MutationObserver(changes => {
        if (!changes.some(change => change.target.matches(activeTab))) return;
        const selected = main.querySelector(activeTab)?.textContent;
        if (selected && selected !== current) {
            main.scrollTo({top: 0, behavior: "instant"});
            current = selected;
        }
    });
    observer.observe(main, {attributes: true, subtree: true, attributeFilter: ["aria-selected"]});
})();
</script>"""


def viewer_tab(example=False, *, public_cloud=False):
    static = Path(__file__).with_name("static")
    st.html(static / "viewer-navigation.css")
    cloud_chrome = ""
    if public_cloud:
        script = (static / "viewer-cloud.js").read_text(encoding="utf-8")
        cloud_chrome = f"<script>{script}</script>"
    with st.container(horizontal=True, gap=None, vertical_alignment="center", key="market_masthead"):
        st.html(f'<div class="market-identity">{BRAND_MARK}<strong>MarketWatch</strong></div>', width="content")
        tabs = st.tabs(list(TABS.values()), key="market_navigation", on_change="rerun")
        mode = "예시 데이터" if example else "실데이터"
        st.html(f'<span class="market-mode">{mode}</span>' + _TAB_SCROLL + cloud_chrome, width="content",
                unsafe_allow_javascript=True)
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
    st.iframe(inline_assets(page), height="content", alt=TABS[tab])
