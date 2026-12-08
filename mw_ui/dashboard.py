import re
from datetime import datetime, timedelta, timezone
from contextvars import ContextVar
from hashlib import blake2s
from html.parser import HTMLParser
VOID = set('area base br col embed hr img input link meta param source track wbr'.split())
from html import escape
from urllib.parse import urlencode, urlsplit

_VIEW = ContextVar("dashboard_view", default={})


def is_output():
    return _VIEW.get().get("output", False)


def panel_grid(css, panels):
    panels = list(panels)
    if _VIEW.get().get("paper"):
        return _VIEW.get()["paper_grid"](css, panels)
    return f'<div class="grid {css}">' + "".join(panels) + '</div>'


class OutputMarkup(HTMLParser):
    """Remove editor annotations before sending a report to any viewer."""
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.depth = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        hidden = "data-editor-only" in fields or "source-only" in (fields.get("class") or "").split()
        if self.depth or hidden:
            self.depth += int(tag not in VOID)
        else:
            self.parts.append(self.get_starttag_text())

    def handle_startendtag(self, tag, attrs):
        if not self.depth and "data-editor-only" not in dict(attrs):
            self.parts.append(self.get_starttag_text())

    def handle_endtag(self, tag):
        if self.depth:
            self.depth -= 1
        else:
            self.parts.append(f"</{tag}>")

    def handle_data(self, data):
        if not self.depth:
            self.parts.append(data)

    def handle_entityref(self, name):
        self.handle_data("&" + name + ";")

    def handle_charref(self, name):
        self.handle_data("&#" + name + ";")


TABS = {
    "daily": "Daily Monitor",
    "flows": "국내 수급",
    "watch": "삼성전자·SK하이닉스",
    "monthly": "캘린더",
}
BRAND_MARK = '<span class="market-symbol" aria-hidden="true"><i></i></span>'
SUBTITLES = {
    "daily": "주요 시장의 현지 종가와 직전 거래일 대비 변화",
    "flows": "코스피·코스닥과 주요 업종의 투자자별 순매수",
    "watch": "종가·수급·실적·밸류에이션",
    "monthly": "반도체 기업의 월간 실적 발표와 IR 일정",
}

MARKETS = (
    ("kospi", "코스피"),
    ("kosdaq", "코스닥"),
    ("sp500", "S&P 500"),
    ("nasdaq", "나스닥 종합"),
    ("sox", "필라델피아 반도체지수 (SOX)"),
    ("nikkei225", "니케이 225"), ("vix", "VIX"), ("vkospi", "VKOSPI"),
    ("hsi", "항셍지수"),
    ("taiex", "대만 가권지수 (TAIEX)"),
)

MACRO = (
    ("us10y", "미국채 10년물"),
    ("kr10y", "국고채 10년물"),
    ("kr3y", "국고채 3년물"),
    ("usdkrw", "달러/원"),
    ("gold", "금"),
    ("wti", "WTI"),
    ("brent", "브렌트유"),
)
MACRO_UNITS = {
    "KRW/USD": ("", "원"),
    "USD": ("$", ""),
    "USD/oz": ("$", "/oz"),
    "USD/bbl": ("$", "/bbl"),
}
MEMORY = (
    ("dram_ddr5_spot", "DDR5 칩 현물"),
)

EQUITIES = (
    ("한국", (("005930", "삼성전자", "005930"), ("000660", "SK하이닉스", "000660"),
             ("402340", "SK스퀘어", "402340"))),
    ("미국", (("NVDA", "엔비디아", "NVDA"), ("AAPL", "애플", "AAPL"),
             ("TSLA", "테슬라", "TSLA"), ("INTC", "인텔", "INTC"),
             ("MSFT", "마이크로소프트", "MSFT"), ("GOOGL", "알파벳 A", "GOOGL"),
             ("AMZN", "아마존", "AMZN"), ("META", "메타", "META"),
             ("MU", "마이크론", "MU"), ("SNDK", "샌디스크", "SNDK"),
             ("ANT", "앤트로픽", "ANT"), ("CRWV", "코어위브", "CRWV"),
             ("ORCL", "오라클", "ORCL"))),
    ("일본", (("kioxia", "키옥시아", "285A"), ("6857", "어드반테스트", "6857"),
             ("6146", "디스코", "6146"), ("8035", "도쿄일렉트론 (TEL)", "8035"))),
)
CHART_EXCHANGES = {"한국": "KRX", "미국": "NASDAQ", "일본": "TSE"}

MARKET_CHARTS = {
    "nikkei225": "TVC:NI225", "vix": "CBOE:VIX",
    "kospi": "KRX:KOSPI", "kosdaq": "KRX:KOSDAQ", "sp500": "SP:SPX", "nasdaq": "NASDAQ:IXIC",
    "sox": "NASDAQ:SOX", "hsi": "HSI:HSI", "taiex": "TWSE:IX0001", "us10y": "FRED:DGS10",
    "kr10y": "TVC:KR10Y", "kr3y": "TVC:KR03Y", "usdkrw": "FX_IDC:USDKRW", "gold": "OANDA:XAUUSD",
    "wti": "NYMEX:CL1!", "brent": "NYMEX:BZ1!",
}


def market_chart(series, card):
    if series == "dram_ddr5_spot":
        return "https://maerino.com/chart?series=memory_prices.dram.ddr5_16gb_2gx8.spot_avg"
    if series == "vkospi":
        return "https://www.investing.com/indices/kospi-volatility-chart"
    symbol = MARKET_CHARTS[series]
    if series in {"brent", "wti"}:
        if card.get("price_kind") == "spot":
            symbol = "FRED:DCOILBRENTEU" if series == "brent" else "FRED:DCOILWTICO"
        elif series == "brent" and "ICE" in card.get("exchange", "").upper():
            symbol = "ICEEUR:BRN1!"
        contract = card.get("contract_month", "")
        if card.get("price_kind") == "settlement" and re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", contract):
            month_code = "FGHJKMNQUVXZ"[int(contract[-2:]) - 1]
            symbol = symbol.removesuffix("1!") + month_code + contract[:4]
    return "https://www.tradingview.com/chart/?" + urlencode({"symbol": symbol})


EXPERIMENT = {"sox", "kioxia", "us10y", "wti", "brent"}
ALIASES = {"005930": "samsung", "000660": "sk_hynix", "402340": "sk_square"}
STATES = {
    "ok": ("정상", "good"),
    "unchanged": ("정상", "good"),
    "fallback": ("공식 피드 대체", "quiet"),
    "partial": ("일부 수집 실패", "warn"),
    "delayed": ("공표 지연", "warn"),
    "not_published": ("미공표", "warn"),
    "stale": ("지연", "warn"),
    "no_update": ("새 공표 대기", "warn"),
    "structure_changed": ("구조 변경", "bad"),
    "error": ("수집 실패", "bad"),
    "failed": ("수집 실패", "bad"),
    "unavailable": ("미확보", "warn"),
    "unconfigured": ("미확보", "warn"),
    "planned": ("연결 예정", "quiet"),
}
PRICE_KINDS = {
    "index_close": "가격지수 종가",
    "equity_close": "정규장 종가",
    "settlement": "월물 정산가",
    "spot": "현물",
    "representative_futures": "대표 선물 시세",
    "par_yield": "고정만기 파수익률 · 미국 영업일 공시",
    "bond_yield": "국고채 최종호가수익률",
    "fx_reference": "환율 기준 관측값",
    "memory_spot": "현물 세션 평균",
}


def _text(value):
    return escape(str(value)) if value is not None else ""


def _route(path, example, **params):
    if _VIEW.get().get("embedded") and path == "/" and "investor" in params:
        return "#quantity-" + _text(params["investor"])
    if path == "/":
        if is_output():
            path = "/output"
        if _VIEW.get().get("as_of"):
            params["date"] = _VIEW.get()["as_of"]
    if example:
        params["mode"] = "example"
    query = urlencode(params)
    return _text(f"{path}?{query}" if query else path)


def _kst(value):
    if not value:
        return ""
    try:
        parsed = datetime.fromisoformat(value)
        if parsed.tzinfo is None:
            return str(value)
        return parsed.astimezone(timezone(timedelta(hours=9))).strftime("%Y-%m-%d %H:%M:%S KST")
    except (TypeError, ValueError):
        return str(value)


def _card(cards, series):
    return cards.get(series) or cards.get(ALIASES.get(series, ""), {})


def _badge(state):
    if is_output():
        return '<span class="muted">—</span>' if state in {"unavailable","planned","unconfigured"} else ""
    label, tone = STATES.get(state, (state or "미확보", "warn"))
    return f'<span class="status {tone}">{_text(label)}</span>'


def _source(card, state):
    label = card.get("source_label")
    url = card.get("url") or ""
    day = card.get("trade_date") or ""
    if card.get("source_id") == "treasury_10y" and re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
        month = day[:7].replace("-", "")
        url = ("https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView"
               f"?type=daily_treasury_yield_curve&field_tdr_date_value_month={month}")
    try:
        parsed = urlsplit(url)
        public_url = parsed.scheme in ("http", "https") and bool(parsed.hostname) and not parsed.hostname.endswith(".invalid")
    except ValueError:
        public_url = False
    source = ""
    if label:
        source = (
            f'<a href="{_text(url)}" target="_blank" rel="noopener noreferrer" class="source-link">{_text(label)}</a>'
            if public_url
            else f'<span class="source-link">{_text(label)}</span>'
        )
    return f'<div class="provenance">{source}{_badge(state)}</div>'


def formatted(value, digits=2, *, signed=False):
    text = format(value, f"{'+' if signed else ''},.{digits}f")
    whole, dot, fraction = text.partition(".")
    return whole if dot and not fraction.strip("0") else text


def _change(card):
    value = card.get("change")
    if value is None:
        return '<span class="muted">—</span>'
    unit = card.get("change_unit") or "%"
    if unit == "bp" and card.get("price_kind") in {"bond_yield", "par_yield"}:
        # Old saved dashboards recorded the yield difference in basis points.
        previous = card["value"] - value / 100
        if abs(previous) < 1e-12:
            return '<span class="muted">—</span>'
        value, unit = value / previous, "%"
    sign = "up" if value > 0 else "down" if value < 0 else "neutral"
    gap = " " if unit == "bp" else ""
    return f'<span class="change {sign}">{formatted(value, signed=True)}{gap}{_text(unit)}</span>'


def _value_cells(card, separate_unit):
    value = card.get("value")
    kind = card.get("price_kind", "")
    digits = 3 if kind == "bond_yield" or kind.startswith("memory_") else 2
    number = formatted(value, digits) if value is not None else '<span class="muted">—</span>'
    unit = _text((card.get("unit") or "").replace("troy oz", "oz")) if value is not None else ""
    if separate_unit:
        prefix, suffix = MACRO_UNITS.get(unit, ("", unit))
        if prefix:
            number = f"-{prefix}{number[1:]}" if number.startswith("-") else f"{prefix}{number}"
        unit_class = "macro-unit" if unit == "%" else "macro-unit unit"
        return f'<td class="number macro-amount">{number}</td><td class="{unit_class}">{suffix}</td>'
    gap = "" if unit == "%" else " "
    suffix = f'<span class="unit">{gap}{unit}</span>' if unit else ""
    return f'<td class="number">{number}{suffix}</td>'


def _detail(card):
    text_parts = (
        PRICE_KINDS.get(card.get("price_kind"), card.get("price_kind")),
        card.get("instrument"),
        card.get("exchange"),
        ("직전 세션 동일 시각 대비" if card.get("source_id") in {"yahoo_brent_close", "yahoo_wti_close"} else "원문 공표 등락률") if card.get("published_change_pct") is not None else "",
        f'{card["contract_month"]} 월물' if card.get("contract_month") else "",
        f'마지막 거래일 {card["last_trade_date"]}' if card.get("last_trade_date") else "",
        f'공표일 {card["publication_date"]}' if card.get("publication_date") else "",
        f'읽은 시각 {_kst(card["fetched_at"])}' if card.get("fetched_at") else "",
        card.get("detail"),
    )
    return " · ".join(_text(part) for part in text_parts if part)


def _row(cards, series, label, *, market=None, symbol=None, group_start=False, chart_url=None, row_controls="",
         separate_unit=False):
    card = _card(cards, series)
    state = card.get("status") or ("unavailable" if series in EXPERIMENT else "planned")
    date = card.get("trade_date")
    baseline = '<small class="last-good">마지막 정상값</small>' if date and state not in {"ok", "unchanged", "fallback"} else ""
    kind = card.get("definition") or PRICE_KINDS.get(card.get("price_kind"), card.get("price_kind"))
    if series == "usdkrw":
        kind = card.get("instrument") or kind
    if series in dict(MEMORY):
        kind = card.get("instrument") or kind
        if card.get("definition"):
            kind = f'{kind} · {card["definition"]}'
    if card.get("series_id") == "brent_yahoo":
        kind = "BZ=F · " + (card.get("definition") or "NYMEX 대표 선물")
    contract = card.get("contract_month")
    if contract:
        qualifier = f'<small class="qualifier">{_text(contract)} {_text(kind or "월물")}</small>'
    elif (series in {"us10y", "kr10y", "kr3y", "wti", "brent", "gold", "usdkrw"}
          or series in dict(MEMORY) or card.get("definition")) and kind:
        qualifier = f'<small class="qualifier">{_text(kind)}</small>'
    else:
        qualifier = ""
    classes = []
    if group_start:
        classes.append("group-start")
    if chart_url:
        classes.append("chart-row")
    market_cell = f'<td class="market">{_text(market)}</td>' if market is not None else ""
    symbol_tag = f'<small class="symbol">{_text(symbol)}</small>' if symbol else ""
    label_markup = f'{_text(label)} {symbol_tag}'
    if chart_url:
        label_markup = (f'<a class="chart-link" href="{_text(chart_url)}" target="_blank" rel="noopener noreferrer" '
                        f'aria-label="{_text(label)} {_text(symbol)} 차트 새 탭에서 열기">{label_markup}</a>')
    detail = "" if is_output() else _detail(card)
    detail_attr = f' title="{detail}"' if detail else ""
    source_cell = "" if is_output() else f'<td>{_source(card, state)}</td>'
    baseline = "" if is_output() else baseline
    clock = (f'<small class="symbol">{_text(_kst(card["observed_at"]))}</small>'
             if card.get("observed_at") else "")
    if card.get("period_label"):
        clock += f'<small class="symbol">{_text(card["period_label"])}</small>'
    return (
        f'<tr data-series="{_text(series.lower())}" class="{" ".join(classes)}"{detail_attr}>{market_cell}'
        f'<th scope="row">{row_controls}{label_markup}{qualifier}</th>'
        f'<td class="date">{_text(date) if date else "—"}{clock}{baseline}</td>'
        f'{_value_cells(card, separate_unit)}<td class="number">{_change(card)}</td>'
        f'{source_cell}</tr>'
    )


def _table(headings, rows, panel):
    columns = []
    for text, css, *span in headings:
        if is_output() and text == "출처 / 상태":
            continue
        header = f'colspan="{span[0]}"' if span else 'scope="col"'
        columns.append(f'<th {header} class="{css}">{_text(text)}</th>')
    return f'<div class="table-wrap"><table aria-label="{_text(panel)}"><thead><tr>{"".join(columns)}</tr></thead><tbody>{rows}</tbody></table></div>'


def _panel(title, content, note="", panel_id="", *, wide=False, market="", compact_order=None):
    key = panel_id or "card-" + blake2s(title.encode(), digest_size=6).hexdigest()
    ident = f' id="{_text(key)}" data-card="{_text(key)}"'
    if compact_order is not None:
        ident += f' data-compact-order="{int(compact_order)}"'
    if wide:
        ident += ' data-wide="true"'
    if market:
        ident += f' data-desk-market="{_text(market)}"'
    meta = f'<span class="panel-note">{_text(note)}</span>' if note else ""
    handle = ('<button type="button" class="drag-handle" aria-label="카드 이동" '
              'title="끌거나 방향키로 카드 이동">⠿</button>' if _VIEW.get().get("editable") else "")
    html = f'<section class="panel"{ident}><header class="panel-heading">{handle}<h2>{_text(title)}</h2>{meta}</header>{content}</section>'
    if "panels" in _VIEW.get():
        _VIEW.get()["panels"][key] = html
    return html


def _news_items(articles):
    return "".join(
        f'<li><time datetime="{_text(item["published_at"])}">{_text(_kst(item["published_at"]))}</time>'
        f'<a href="{_text(item["url"])}" target="_blank" rel="noopener noreferrer">{_text(item["title"])}</a>'
        + ("" if is_output() else f'<small>{_text(item["source"])}</small>') + '</li>'
        for item in articles
    )


def _news_sections(news, example):
    sections = []
    for key, name in (("macro", "매크로"), ("tech", "테크"), ("ai", "AI 소식"), ("supply", "공급망 실적·IR")):
        group = news.get(key, {})
        articles = group.get("articles", [])
        statuses = group.get("sources", [])
        failures = [source["label"] for source in statuses if source["status"] not in {"ok", "unchanged"}]
        if not statuses and not articles:
            content = '<p>예시 뉴스 없음</p>' if example else _badge("unavailable")
        elif articles:
            content = f'<ul>{_news_items(articles[:2])}</ul>'
            if len(articles) > 2:
                content += (f'<details><summary>{len(articles) - 2}건 더 보기</summary>'
                            f'<ul>{_news_items(articles[2:])}</ul></details>')
        else:
            message = "새 뉴스 없음" if len(failures) < len(statuses) else ("—" if is_output() else "출처 확인 필요")
            content = f'<p>{message}</p>'
        if failures and not is_output():
            content += f'<p class="news-sources">확인 필요 · {_text(", ".join(failures))}</p>'
        help_markup = ""
        if key == "supply":
            groups = {key: [] for key in ("메모리", "비메모리", "장비", "수요처", "기타")}
            for entry in _VIEW.get().get("supply_targets", ()):
                group, label = entry if isinstance(entry, (list, tuple)) and len(entry) == 2 else ("기타", entry)
                groups.get(group, groups["기타"]).append(str(label).replace("앤드로픽", "앤트로픽"))
            targets = "".join(f'<span class="ir-group"><strong>{group}</strong>{_text(" · ".join(labels))}</span>'
                              for group, labels in groups.items() if labels)
            help_markup = (
                '<button type="button" class="ir-help" aria-label="공급망 실적·IR 대상 기업" '
                'aria-describedby="supply-ir-targets">?</button>'
                f'<span class="ir-tooltip" id="supply-ir-targets" role="tooltip">{targets}</span>'
            )
        sections.append(f'<section class="news-row"><h3 class="news-topic">{name}{help_markup}</h3>{content}</section>')
    return "".join(sections)


def _session_row(symbol, rows, *, after_hours=False):
    session = "애프터마켓" if after_hours else "오버나이트"
    row = (rows or {}).get(symbol, {})
    npay = row.get("provider") == "npay_overnight"
    nasdaq = row.get("provider") == "nasdaq_summary"
    if rows is None or nasdaq or after_hours:
        href, label = f"https://www.nasdaq.com/market-activity/stocks/{symbol.lower()}", "Nasdaq 종목 원문"
        if nasdaq or after_hours:
            label = "Nasdaq Last Sale"
    elif npay:
        href, label = f"https://m.stock.naver.com/worldstock/stock/{symbol}.O/total", "Npay 증권"
    else:
        href, label = "https://massive.com/docs/rest/stocks/trades-quotes/trades", "Massive · 미국 통합 SIP"
    source = f'<a href="{href}" target="_blank" rel="noopener noreferrer">{label}</a>'
    parts = []
    if row.get("value") is not None:
        value = row["value"]
        number = f"{value:,.2f}" if value == round(value, 2) else f"{value:,.4f}".rstrip("0")
        parts = [f"${number}"]
        change = row.get("change")
        if change is not None:
            baseline = _text(row["baseline_day"])
            parts.append(f'<span title="{baseline} 정규장 종가 대비">{change:+.2f}%</span>')
        stamp = datetime.fromisoformat(row["observed_at"]).astimezone(timezone(timedelta(hours=9)))
        clock = stamp.strftime("%H:%M:%S" if npay else "%H:%M")
        parts.append(f'<time datetime="{_text(row["observed_at"])}">{clock} KST</time>')
        delay = row["delay_minutes"]
        if delay < 0:
            parts.append("지연 여부 미표기")
        elif delay:
            parts.append(f"{delay}분 지연")
        else:
            parts.append("Nasdaq 실시간 표기" if nasdaq else "Npay 실시간 표기" if npay else "실시간 계약")
    detail = ("외부 공개용 시세 권한 미확인" if rows is None
              else row.get("detail", f"이 기준일에 확인된 {session} 체결이 없습니다."))
    if not parts:
        parts.append("—")
    if detail:
        parts.append(_text(detail))
    parts.append(source)
    colspan = 5 if is_output() else 6
    return (f'<tr class="overnight-row" data-detail-for="{symbol.lower()}"><td colspan="{colspan}">'
            f'<strong>{session}</strong> {" · ".join(parts)}</td></tr>')


def _daily(cards, news, example, memory_prices=None, overnight=None, after_hours=None):
    market_title = "주요 지수"
    macro_title = "금리·환율·원자재"
    equity_title = "관심 종목"
    def rows_for(panel, entries):
        order = _VIEW.get().get("row_orders", {}).get(panel, [])
        ranks = {key: i for i, key in enumerate(order)}
        entries = sorted(entries, key=lambda entry: ranks.get(entry[0].lower(), len(ranks)))
        result = []
        previous_market = None
        for series, label, market, symbol, url in entries:
            controls = ""
            if _VIEW.get().get("editable"):
                controls = (f'<button type="button" class="row-handle" data-row-panel="{panel}" '
                            f'aria-label="{_text(label)} 행 이동" title="끌거나 위아래 방향키로 행 이동">⠿</button>')
            result.append(_row(cards, series, label, symbol=symbol, chart_url=url, row_controls=controls,
                               separate_unit=panel == "macro", market=market,
                               group_start=bool(market and market != previous_market)))
            if not example and panel == "stocks" and symbol in {"MU", "NVDA"}:
                rows = after_hours if after_hours is not None else overnight
                result.append(_session_row(symbol, rows, after_hours=after_hours is not None))
            previous_market = market
        return "".join(result)

    def market_entries(items):
        return [(key, label, None, None, market_chart(key, cards.get(key, {}))) for key, label in items]

    market_rows = rows_for("indices", market_entries(MARKETS))
    macro_rows = rows_for("macro", market_entries(MACRO + MEMORY))
    equity_rows = rows_for("stocks", [
        (key, label, market, symbol, "https://www.tradingview.com/chart/?" + urlencode({
            "symbol": f'{("NYSE" if symbol == "ORCL" else CHART_EXCHANGES[market])}:{symbol}'}))
        for market, group in EQUITIES for key, label, symbol in group])
    daily_columns = (("거래일", "date"), ("종가", "number"), ("1D", "number"), ("출처 / 상태", ""))
    macro_columns = (("지표", ""), ("관측일", "date"), ("값", "macro-value-heading", 2), ("1D", "number"), ("출처 / 상태", ""))
    market_panel = _panel(market_title, _table((("지수", ""),) + daily_columns, market_rows, market_title), "현지 종가", "major-indices")
    equity_panel = _panel(
        equity_title,
        _table((("시장", "market"), ("종목 · 코드", "")) + daily_columns, equity_rows, equity_title),
        "한국 주식은 기준일 직전 거래일 종가 · 현지 통화",
        "watchlist",
    )
    news_rows = _news_sections(news, example)
    news_panel = _panel("뉴스", f'<div class="news-list">{news_rows}</div>', "최근 3일 · 발표 시각 KST", "news")
    macro_panel = _panel(macro_title, _table(macro_columns, macro_rows, macro_title),
                         "금리 1D는 직전 공표 금리 대비 변화율(%) · 환율 차트는 시장환율 · 표는 고시환율", "macro-commodities")
    return panel_grid("daily-grid", [market_panel, macro_panel, equity_panel, news_panel])


def render_dashboard(model: dict, tab: str = "daily", example: bool = False, investor: str = "foreign",
                     *, output=False, layout=(), token="", embedded=False, paper=False, paper_grid=None, supply_targets=()) -> str:
    row_orders = {}
    for key in layout:
        if key.startswith("row-") and len(parts := key.split("-", 2)) == 3:
            row_orders.setdefault(parts[1], []).append(parts[2])
    layout = [key for key in layout if not key.startswith("row-")]
    context = _VIEW.set({"tab": tab, "row_orders": row_orders, "embedded": embedded, "supply_targets": supply_targets, "paper_grid": paper_grid, "output": output, "paper": paper, "editable": bool(token) and not output,
                         "as_of": model.get("as_of"), "panels": {}})
    try:
        return _render(model, tab, example, investor, layout, token, embedded)
    finally:
        _VIEW.reset(context)


def _render(model, tab, example, investor, layout, token, embedded):
    from .watch_panels import watch_page
    from .flows import flow_page
    from .monthly import monthly_page
    from .definitions import INVESTORS

    tab = tab if tab in TABS else "daily"
    cards = model.get("cards") or {}
    run = model.get("run") or {}
    active_tab = TABS[tab]
    title = "삼성전자·SK하이닉스 Daily Watch" if tab == "watch" else active_tab
    tab_links = []
    for tab_id, name in TABS.items():
        current = ' aria-current="page"' if tab_id == tab else ""
        label = _text(name)
        tab_links.append(f'<a href="{_route("/", example, tab=tab_id)}"{current}>{label}</a>')
    mode_label = "예시 데이터" if example else "실데이터"
    latest = _kst(run.get("finished_at") or run.get("started_at"))
    update = f'마지막 실행 {_text(latest)}' if latest else "갱신 기록 없음"
    other_mode = "실데이터 보기" if example else "예시 보기"
    version = f'<span>코드 {_text(run["version"])}</span>' if run.get("version") else ""
    example_note = '<p class="example-note">예시 데이터 · 가상 수치로 표시와 계산을 확인합니다.</p>' if example else ""
    watch = model.get("watch") or {}
    investor = investor if investor in INVESTORS else "foreign"
    day = model.get("as_of") or datetime.now(timezone(timedelta(hours=9))).date().isoformat()
    contents = {"monthly": lambda: monthly_page(model.get("calendar_events", []), day, _VIEW.get().get("paper")),
                "daily": lambda: _daily({**cards, **model.get("daily_domestic_closes", {})}, model.get("news") or {}, example,
                                        model.get("memory_prices"), model.get("overnight"), model.get("after_hours")),
                "flows": lambda: flow_page(watch), "watch": lambda: watch_page(cards, watch, example, investor, layout)}
    content = contents[tab]()
    panels = _VIEW.get()["panels"]
    if layout and panels and tab != "watch":
        ordered = dict.fromkeys([*layout, *panels])
        ordered_panels = [panels[k] for k in ordered if k in panels]
        content = panel_grid(f"arranged-grid {tab}-arranged", ordered_panels)
    output = is_output()
    screen = not _VIEW.get().get("paper")
    if output:
        markup = OutputMarkup()
        markup.feed(content)
        markup.close()
        content = "".join(markup.parts)
    today = datetime.now(timezone(timedelta(hours=9))).date().isoformat()
    current_path = "/output" if output else "/"
    hidden_mode = '<input type="hidden" name="mode" value="example">' if example else ""
    picker = (f'<form class="date-picker" action="{current_path}" method="get">'
              f'<input type="hidden" name="tab" value="{_text(tab)}">{hidden_mode}'
              f'<label>기준일 <input type="date" name="date" max="{today}" value="{_text(day)}" required></label>'
              f'<button>조회</button> <a href="{_text(current_path)}?tab={_text(tab)}'
              + ('&amp;mode=example' if example else '') + '">오늘</a></form>')
    day_value = datetime.fromisoformat(day)
    steps = []
    for delta, label in ((-1,"전날"),(1,"다음 날")):
        adjacent = (day_value + timedelta(days=delta)).date().isoformat()
        if adjacent <= today:
            params = {"tab":tab,"date":adjacent}
            if example:
                params["mode"] = "example"
            steps.append(f'<a href="{current_path}?{_text(urlencode(params))}">{label}</a>')
    picker = picker.replace("</form>", " ".join(steps)+"</form>")
    history = f'<span>{_text(model.get("history_kind"))}</span>' if model.get("history_kind") else ""
    date_param = f'&amp;date={day}' if model.get("as_of") else ""
    view_url = ("/" if output else "/output") + f"?tab={tab}" + date_param + ("&amp;mode=example" if example else "")
    tools = f'<a href="{view_url}">{"편집 화면" if output else "출력 화면"}</a>'
    if not output:
        tools += (f'<a href="{_route("/sources", example)}">출처 · HTML 검증</a>'
                  f'<a href="{_route("/", not example, tab=tab)}">{other_mode}</a>')
        tools += f'<a href="{_route("/viewer_data.json.gz", example, date=day)}" download>웹 열람용 내보내기</a>'
        if tab == "watch" and not example:
            tools += f'<a href="{_route("/watch-history", False, date=day)}">마이크론 전체 이력 보기</a>'
        if token:
            tools += '<button type="button" data-reset-layout>기본 배치</button><span role="status" data-layout-status></span>'
    else:
        tools += '<button type="button" data-print>인쇄</button>'
        if not example:
            tools += f'<a href="/report.pdf?date={day}">전체 탭 PDF 저장</a>'
    if embedded:
        navigation = ""
        controls = f'<div class="report-date"><time datetime="{_text(day)}">{_text(day)}</time> {history}</div>'
    else:
        navigation = f'<header class="topbar"><div class="topbar-inner"><a class="brand" href="{_route("/",example)}">{BRAND_MARK}MarketWatch</a><nav aria-label="대시보드">{"".join(tab_links)}</nav><span class="mode">{mode_label}</span></div></header>'
        controls = f'<div class="run-meta">{picker}<div class="view-links">{tools}</div></div>'

    board = f'<div id="card-board">{content}</div>'
    history_panel = history_assets = ""
    if token and not output and not embedded:
        params = {"day": model["as_of"]} if model.get("as_of") else {}
        history_url = _route("/collection-history", example, **params)
        history_panel = (f'<details class="collection-history" data-history-url="{history_url}">'
                         '<summary>수집 이력 · 미수집 사유</summary><div data-history-body></div>'
                         '<p role="status" data-history-status></p></details>')
        history_assets = ('<link rel="stylesheet" href="/static/collection-history.css">'
                          '<script src="/static/collection-history.js" defer></script>')
    desk_assets = ""
    if screen:
        desk_assets = '<link rel="stylesheet" href="/static/viewer-report.css">'
        if not embedded:
            desk_assets += '<link rel="stylesheet" href="/static/viewer-navigation.css">'
        if output:
            desk_assets += '<script src="/static/research-desk.js" defer></script>'
            board = ('<div class="research-desk"><details class="desk-rail" hidden>'
                     '<summary>표시 범위</summary><div class="desk-options"></div></details>' + board + '</div>')
    return f'''<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{_text(title)} | MarketWatch</title>
  <link rel="stylesheet" href="/static/dashboard.css">
  <link rel="stylesheet" href="/static/workspace.css">
  <link rel="stylesheet" href="/static/watch-wide.css">
  <link rel="stylesheet" href="/static/flows.css">
  <script src="/static/watch.js" defer></script>
  <script src="/static/layout.js" defer></script>
  {'<link rel="stylesheet" href="/static/monthly.css"><script src="/static/monthly.js" defer></script>' if tab == "monthly" else ''}
  {desk_assets}{history_assets}
</head>
<body class="{'output-page' if output else 'edit-page'}" data-tab="{tab}" data-csrf="{_text(token) if not output else ''}" data-example="{int(example)}" data-embedded="{int(embedded)}">
  {navigation}
  <main class="frame">
    <header class="page-heading">
      <div><h1>{_text(active_tab if screen else title)}</h1><p>{SUBTITLES[tab]}</p></div>
      {controls}
    </header>
    {example_note}
    {"" if embedded else f'<div class="report-date">{_text(day)} {history}</div>'}
    {history_panel}
    {board}
    <footer class="footer"><span>{"" if output else update}</span>{"" if output else version}</footer>
  </main>
</body>
</html>'''
