import json
import zlib
from pathlib import Path

import streamlit as st

from mw_ui.viewer_navigation import show_report, viewer_tab, viewer_toolbar
from mw_ui.dataset import LIMIT, read_file


_CLOUD_CHROME = """<style>
[data-testid="stElementContainer"]:has(#marketwatch-cloud-chrome) { display: none; }
</style>
<span id="marketwatch-cloud-chrome" hidden></span>
<script>
(() => {
    // Community Cloud renders the hosting badge in the same-origin parent page.
    let host;
    try {
        if (window.frameElement?.title !== "streamlitApp") return;
        host = window.parent.document;
    } catch {
        return;
    }
    if (!host.getElementById("marketwatch-cloud-badge-style")) {
        const style = host.createElement("style");
        style.id = "marketwatch-cloud-badge-style";
        style.textContent = 'a[href="https://streamlit.io/cloud"][class*="_viewerBadge_"] { display: none !important; }';
        host.head.append(style);
    }

    // Cloud sends toolbar actions asynchronously. Match the Fork label only.
    const toolbar = document.querySelector('[data-testid="stToolbar"]');
    if (!toolbar || toolbar.dataset.marketwatchCloudChrome) return;
    toolbar.dataset.marketwatchCloudChrome = "active";
    const style = document.createElement("style");
    style.textContent = '[data-marketwatch-fork] { display: none !important; }';
    toolbar.append(style);
    const hideFork = () => {
        toolbar.querySelectorAll('[data-testid="stToolbarActionButton"]').forEach(action => {
            const label = action.querySelector('[data-testid="stToolbarActionButtonLabel"]');
            action.toggleAttribute("data-marketwatch-fork", label?.textContent.trim() === "Fork");
        });
    };
    const observer = new MutationObserver(hideFork);
    observer.observe(toolbar, {childList: true, characterData: true, subtree: true});
    hideFork();
})();
</script>"""


st.set_page_config(page_title="MarketWatch", layout="wide", initial_sidebar_state="collapsed")
st.html(_CLOUD_CHROME, unsafe_allow_javascript=True)
ROOT = Path(__file__).resolve().parent
path = ROOT / "viewer_data.json.gz"
if not path.exists():
    path = ROOT / "viewer_data.example.json.gz"


@st.cache_data(max_entries=8, show_spinner=False)
def report_bytes(data, day=None):
    return read_file(data, day)


try:
    with path.open("rb") as stream:
        payload = stream.read(LIMIT)
    meta = report_bytes(payload)
    tab = viewer_tab(example=meta["example"])
    heading, controls = viewer_toolbar()
    with controls:
        day = st.selectbox("기준일", meta["dates"], width=142)
    if meta.get("trimmed"):
        st.caption("용량 한도로 최근 기준일부터 담았습니다. 가장 오래된 기준일 " + meta["dates"][-1])
    model = report_bytes(payload, day)
    layouts = meta.get("layouts", {})
    layout_file = ROOT / "viewer_layouts.json"
    if not meta["example"] and layout_file.is_file():
        layouts = json.loads(layout_file.read_text(encoding="utf-8"))
    show_report(heading, tab, model, layouts.get(tab, []), example=meta["example"],
                latest=meta["dates"][0], supply_targets=meta.get("supply_targets", []))
except (OSError, ValueError, EOFError, KeyError, TypeError, zlib.error):
    st.error("웹 열람 데이터를 읽을 수 없습니다. Daily에서 다시 내보낸 viewer_data.json.gz를 app.py 옆에 놓아 주세요.")

# Viewer revision b09cb6a6d7b4d75dc2bccce604515b00af37ee451abd5ae51406a6ba3238fbe5
