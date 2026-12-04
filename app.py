import json
import zlib
from pathlib import Path

import streamlit as st

from mw_ui.assets import inline_assets
from mw_ui.dashboard import TABS, render_dashboard
from mw_ui.dataset import LIMIT, read_file


st.set_page_config(page_title="MarketWatch", layout="wide", initial_sidebar_state="collapsed")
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
    heading, picker = st.columns([3, 1])
    tab = heading.selectbox("화면", list(TABS), format_func=TABS.get)
    day = picker.selectbox("기준일", meta["dates"])
    st.caption(("예시 데이터 · " if meta["example"] else "") + "마지막 데이터 기준일 " + meta["dates"][0])
    if meta.get("trimmed"):
        st.caption("용량 한도로 최근 기준일부터 담았습니다. 가장 오래된 기준일 " + meta["dates"][-1])
    model = report_bytes(payload, day)
    layouts = meta.get("layouts", {})
    layout_file = ROOT / "viewer_layouts.json"
    if not meta["example"] and layout_file.is_file():
        layouts = json.loads(layout_file.read_text(encoding="utf-8"))
    page = render_dashboard(model, tab, example=meta["example"], output=True, embedded=True,
                            layout=layouts.get(tab, []), supply_targets=meta.get("supply_targets", []))
    st.iframe(inline_assets(page), height="content", alt=TABS[tab])
except (OSError, ValueError, EOFError, KeyError, TypeError, zlib.error):
    st.error("웹 열람 데이터를 읽을 수 없습니다. Daily에서 다시 내보낸 viewer_data.json.gz를 app.py 옆에 놓아 주세요.")

# Viewer revision 81a47564375773451fa907a27742febacb5c7edf01ffaf52eb4582f4b6e48527
