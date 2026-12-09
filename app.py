import json
import zlib
from pathlib import Path

import streamlit as st

from mw_ui.bootstrap import load_renderer, renderer_revision
from mw_ui.dataset import LIMIT, read_file


_CLOUD_CHROME = """<style>
[data-testid="stElementContainer"]:has(#marketwatch-cloud-chrome) { display: none; }
:root[data-marketwatch-cloud-viewer] [data-testid="stHeader"] { display: none; }
:root[data-marketwatch-cloud-viewer] [data-testid="stMainBlockContainer"] { padding-top: 0; }
:root[data-marketwatch-cloud-viewer] [data-testid="stLayoutWrapper"]:has(> .st-key-market_masthead) {
    top: 0;
}
</style>
<span id="marketwatch-cloud-chrome" hidden></span>
<script>
(() => {
    // Community Cloud renders its hosting badge and creator profile in the parent page.
    let host;
    try {
        if (window.frameElement?.title !== "streamlitApp") return;
        host = window.parent.document;
    } catch {
        return;
    }
    document.documentElement.setAttribute("data-marketwatch-cloud-viewer", "");
    if (host.getElementById("marketwatch-cloud-viewer-style")) return;
    const style = host.createElement("style");
    style.id = "marketwatch-cloud-viewer-style";
    style.textContent = `
        a[href="https://streamlit.io/cloud"][class*="_viewerBadge_"],
        [class*="_profileContainer_"]:has([data-testid="appCreatorAvatar"]) {
            display: none !important;
        }
    `;
    host.head.append(style);
})();
</script>"""


st.set_page_config(page_title="MarketWatch", layout="wide", initial_sidebar_state="collapsed")
st.html(_CLOUD_CHROME, unsafe_allow_javascript=True)
ROOT = Path(__file__).resolve().parent
path = ROOT / "viewer_data.json.gz"
if not path.exists():
    path = ROOT / "viewer_data.example.json.gz"


@st.cache_resource(show_spinner=False)
def report_renderer(revision):
    return load_renderer(ROOT / "mw_ui", revision)


@st.cache_data(max_entries=8, show_spinner=False)
def report_bytes(data, day=None):
    return read_file(data, day)


try:
    with path.open("rb") as stream:
        payload = stream.read(LIMIT)
    meta = report_bytes(payload)
    renderer = report_renderer(renderer_revision(ROOT / "mw_ui"))
    tab = renderer.viewer_tab(example=meta["example"])
    heading, controls = renderer.viewer_toolbar()
    with controls:
        day = st.selectbox("기준일", meta["dates"], width=142)
    if meta.get("trimmed"):
        st.caption("용량 한도로 최근 기준일부터 담았습니다. 가장 오래된 기준일 " + meta["dates"][-1])
    model = report_bytes(payload, day)
    if tab == "watch" and not meta["example"]:
        model = {**model, "watch": {**model["watch"], "public_view": True}}
    layouts = meta.get("layouts", {})
    layout_file = ROOT / "viewer_layouts.json"
    if not meta["example"] and layout_file.is_file():
        layouts = json.loads(layout_file.read_text(encoding="utf-8"))
    renderer.show_report(heading, tab, model, layouts.get(tab, []), example=meta["example"],
                         latest=meta["dates"][0], supply_targets=meta.get("supply_targets", []))
except (OSError, ValueError, EOFError, KeyError, TypeError, zlib.error):
    st.error("웹 열람 데이터를 읽을 수 없습니다. Daily에서 다시 내보낸 viewer_data.json.gz를 app.py 옆에 놓아 주세요.")

# Viewer revision 05864e0e6c40d7fb5ff093a7a282323a18b4af9ee209c1f5c510485c3d9d7814
