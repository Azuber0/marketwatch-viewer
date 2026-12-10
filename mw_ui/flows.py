from .definitions import INVESTORS, MARKET_LABELS, SECTORS, SPOT_INVESTORS

WON_PER_EOK = 100_000_000


def tone(amount):
    return "change up" if amount > 0 else "change down" if amount < 0 else "change"


def waterfall(ranked, market, market_amount=None, *, investor="foreign"):
    column = tuple(SPOT_INVESTORS).index(investor)
    from .dashboard import _text, formatted
    totals, running = [], 0
    for name, values in ranked:
        if column >= len(values) or values[column] is None:
            continue
        amount = values[column]["value"]
        totals.append((name, running, running + amount, amount))
        running += amount
    if not totals:
        return ""
    reference = running if market_amount is None else market_amount
    origin = "표시 업종 합산" if market_amount is None else ""
    total = formatted(reference / WON_PER_EOK, 0, signed=True) + "억원"
    lo = min(0, reference, *(min(a, b) for _, a, b, _ in totals))
    hi = max(0, reference, *(max(a, b) for _, a, b, _ in totals))
    span = hi - lo or 1
    def y(value):
        return 26 + (hi - value) / span * 168

    left, right = 14, 565
    step = (right - left) / len(totals)
    width = step * .68
    level = y(reference)
    items = [f'<path class="water-zero" d="M{left} {y(0):.2f}H{right}"/>',
             f'<path class="water-total" fill="none" stroke="#333f4c" stroke-dasharray="5 3" '
             f'd="M{left} {level:.2f}H{right+7}"/>']
    for i, (name,start,end,amount) in enumerate(totals):
        x = left + (i + .5) * step
        top = min(y(start),y(end))
        style = "positive" if amount >= 0 else "negative"
        value = formatted(amount / WON_PER_EOK, 0, signed=True)
        items.append(f'<g tabindex="0" aria-label="{_text(name)} {value}억원"><title>{_text(name)} {value}억원 · '
                     f'누적 {formatted(end / WON_PER_EOK, 0, signed=True)}억원</title><rect class="{style}" x="{x-width/2:.2f}" '
                     f'y="{top:.2f}" width="{width:.2f}" height="{max(.9,abs(y(start)-y(end))):.2f}"/>'
                     f'<text transform="translate({x+2:.2f} 210) rotate(-53)" text-anchor="end">{_text(name)}</text></g>')
        if i < len(totals)-1:
            items.append(f'<path class="water-join" d="M{x+width/2:.2f} {y(end):.2f}h{step-width:.2f}"/>')
    label_x = right + 12
    items.append(f'<text x="{label_x}" y="{level-11:.2f}">전체 합계</text>'
                 f'<text class="water-amount" x="{label_x}" y="{level:.2f}" dominant-baseline="middle">{total}</text>')
    if origin:
        items.append(f'<text class="water-origin" x="{label_x}" y="{level+15:.2f}">{origin}</text>')
    summary = f"{total} · {origin}" if origin else total
    return (f'<svg class="sector-waterfall" viewBox="0 0 680 279" role="img" '
            f'aria-label="{_text(market)} 업종별 {SPOT_INVESTORS[investor]} 순매수 워터폴 · 전체 합계 {summary}">{"".join(items)}</svg>')



def sector_reconciliation(ranked, market_values):
    displayed = []
    for column in range(len(SPOT_INVESTORS)):
        points = [values[column]["value"] for _, values in ranked if values[column] is not None]
        displayed.append(sum(points) if points else None)
    remainder = [market - amount if market is not None and amount is not None else None
                 for market, amount in zip(market_values, displayed, strict=True)]
    return displayed, remainder


def flow_page(watch):
    from .dashboard import _badge, _panel, _table, _text, formatted, is_output, panel_grid
    from .watch_panels import empty, ownership_panels, plot, point_cell

    def cell(point):
        if point is None:
            return _badge("unavailable")
        return (f'<div class="{tone(point["value"])}">'
                f'{point_cell(point, factor=WON_PER_EOK, signed=True, digits=0)}</div>')

    def window(total, size, baseline):
        value, count = total
        if value is None:
            return '—' if is_output() else f'<span class="muted">{count}/{size}일</span>'
        return (f'<span class="{tone(value)}">{value / WON_PER_EOK:+,.0f}</span>'
                f'<small class="fact-meta">기준 {_text(baseline["day"])}</small>')

    market_rows = []
    confirmed = watch.get("confirmed_markets")
    if confirmed is None:
        # Older portable exports only carry a final baseline and two precomputed windows.
        cutoff = (watch.get("ytd") or ("", ""))[1]
        confirmed = {market: [(who, base, five, twenty, base) if base and base["day"] < cutoff
                              else (who, None, (None, 0), (None, 0), None)
                              for who, _, five, twenty, base in entries]
                     for market, entries in watch.get("markets", {}).items()}
    stock_name = "코스피 개별주식선물"
    stock = watch.get("stock_futures", {})
    spot_tables = {name: rows for name, rows in confirmed.items() if name in MARKET_LABELS.values()}
    stock_rows = stock.get("rows") or [(label, None, (None, 0), (None, 0), None) for label in INVESTORS.values()]
    def audit_cell(values):
        if any(value is None for value in values):
            return '<td class="number">미확인</td>'
        total = sum(values)
        if total == 0:
            return '<td class="number" data-flow-balanced="true">0</td>'
        amount = (f"{total:+,.0f}원" if abs(total) < WON_PER_EOK else
                  f"{formatted(total / WON_PER_EOK, 2, signed=True)}억원")
        return f'<td class="number {tone(total)}" data-flow-balanced="false">{amount}</td>'

    for market, entries in (*spot_tables.items(), (stock_name, stock_rows)):
        spot = market in spot_tables
        if spot:
            by_investor = {row[0]: row for row in entries}
            entries = [by_investor.get(label, (label, None, (None, 0), (None, 0), None))
                       for label in SPOT_INVESTORS.values()]
        for investor, point, five, twenty, baseline in entries:
            market_rows.append(f'<tr data-desk-market="{_text(market)}"><th scope="row">{_text(market)} · {_text(investor)}</th>'
                               f'<td class="number">{cell(point)}</td>'
                               f'<td class="number">{window(five, 5, baseline)}</td>'
                               f'<td class="number">{window(twenty, 20, baseline)}</td></tr>')
        if spot:
            bases = {base["day"] for _, _, _, _, base in entries if base}
            columns_to_sum = ([p["value"] if p else None for _, p, _, _, _ in entries],
                              [five[0] for _, _, five, _, _ in entries],
                              [twenty[0] for _, _, _, twenty, _ in entries])
            checks = "".join(audit_cell(values if len(bases) == 1 else [None]) for values in columns_to_sum)
            market_rows.append(f'<tr class="market-balance" data-desk-market="{_text(market)}">'
                               f'<th scope="row">{_text(market)} · 검증 합계</th>{checks}</tr>')
    columns = (("시장 · 투자자", ""), ("직전 확정치", "number"), ("5거래일", "number"), ("20거래일", "number"))
    market_panel = _panel("시장별 순매수", _table(columns, "".join(market_rows), "시장별 순매수"),
                          "기준일 이전 최근 확정 거래일 · 억원 · 검증 합계는 원 단위 합산", "card-32f864ed0c2e")

    data = watch.get("flow_ytd", {})
    references = watch.get("flow_sources", {})
    spot_names = ("코스피 현물", "삼성전자+SK하이닉스")
    curves = {name: data.get(name, ([], ""))[0] for name in spot_names}
    title = "외국인 현물 누적 순매수대금"
    chart = plot(curves, title, "연초부터 이어지는 원화 순매수대금 이력이 필요합니다.", "억원",
                 domain=watch.get("ytd"))

    def coverage_note(name):
        _, status = data.get(name, ([], ""))
        if is_output() or not status:
            return ""
        links = " · ".join(f'<a href="{_text(url)}" target="_blank" rel="noreferrer">{_text(label)}</a>'
                           for label, url in references.get(name, []))
        return f'<small class="fact-meta">{_text(name)} · {_text(status)} {links}</small>'

    notes = [coverage_note(name) for name in spot_names]
    pair = watch.get("flow_recent_pair")
    if pair and not data.get("삼성전자+SK하이닉스", ([], ""))[0]:
        rank_day, amount = pair
        label = " · 다음 금융 순위" if not is_output() else ""
        notes.append(f'<small class="fact-meta">삼성전자+SK하이닉스 · {rank_day} 당일 합산 '
                     f'<b class="{tone(amount)}">{amount / WON_PER_EOK:+,.2f}억원</b>{label}</small>')
    chart_panel = _panel(title, chart + "".join(notes), "연초 이후 · 억원", "card-81ffa66edde6", market="코스피")

    industry_columns = (("업종", ""), *((name, "number") for name in SPOT_INVESTORS.values()))
    sector_panels, waterfall_panels = [], {key: [] for key in SPOT_INVESTORS}

    def add_waterfall(market, investor, chart, note):
        market_index = tuple(MARKET_LABELS.values()).index(market)
        position = market_index * len(SPOT_INVESTORS) + tuple(SPOT_INVESTORS).index(investor) + 1
        title = f"{market} 업종별 {SPOT_INVESTORS[investor]} 순매수 워터폴"
        waterfall_panels[investor].append(_panel(title, chart or empty("업종별 순매수대금 미확보"), note,
                                                 market=market, compact_order=position))

    for scope, market in MARKET_LABELS.items():
        title = f"{market} 업종별 순매수"
        entries = [(n, v) for n, v in watch.get("industries", {}).get(market, []) if n in SECTORS[scope].values()]
        baseline = {label: p for label, p, *_ in spot_tables.get(market, ()) if p and p["unit"] == "KRW"}
        latest = max((p["day"] for p in baseline.values()), default="")
        if not latest:
            latest = max((p["day"] for _, values in entries for p in values if p), default="")
        status = f"{latest} · 억원" if latest else "억원"
        if not any(p and p["day"] == latest for _, values in entries for p in values):
            note = f"{latest} 확정 업종별 순매수대금 미확보" if latest else "확정 업종별 순매수대금 미확보"
            sector_panels.append(_panel(title, empty(note), "억원", market=market))
            for key in SPOT_INVESTORS:
                add_waterfall(market, key, "", status)
            continue
        ranked = [(name, [p if p and p["day"] == latest else None
                          for p in (list(values) + [None] * len(SPOT_INVESTORS))[:len(SPOT_INVESTORS)]])
                  for name, values in entries if any(p and p["day"] == latest for p in values)]
        ranked.sort(key=lambda row: (row[1][0] is None, -row[1][0]["value"] if row[1][0] else 0, row[0]))
        rows = []
        for name, values in ranked:
            cells = [f'<td class="number {tone(p["value"])}">{formatted(p["value"] / WON_PER_EOK, 0, signed=True)}</td>'
                     if p else '<td class="number">—</td>' for p in values]
            top = watch.get("sector_leaders", {}).get(market, {}).get(latest, {}).get(name, [])
            description = [f"{i}. {stock} ({code}) · {cap/1e8:,.0f}억원"
                           for i, (cap, stock, code) in enumerate(top, 1)]
            tip = "\n".join(["보통주 시가총액 순", *description] +
                            (["해당 기준일에 확인된 종목 없음"] if not top else []))
            rows.append(f'<tr><th scope="row"><span tabindex="0" class="sector-trigger" '
                        f'data-sector-tip="{_text(tip)}" aria-label="{_text(name + " · " + tip)}">'
                        f'{_text(name)}</span></th>{"".join(cells)}</tr>')
        market_values = [point["value"] if (point := baseline.get(label)) and point["day"] == latest else None
                         for label in SPOT_INVESTORS.values()]
        displayed, remainder = sector_reconciliation(ranked, market_values)
        difference = "표시 업종 외·집계 차이"

        def totals_row(label, values):
            cells = "".join(f'<td class="number {tone(v)}">{formatted(v / WON_PER_EOK, 0, signed=True)}</td>'
                            if v is not None else '<td class="number">—</td>' for v in values)
            return f'<tr class="market-balance"><th scope="row">{label}</th>{cells}</tr>'

        rows.append(totals_row("표시 업종 합계", displayed))
        rows.append(totals_row(difference, remainder))
        rows.append(totals_row("시장 전체", market_values))
        bridge_rows = [*ranked, (difference, [{"value": v} if v is not None else None for v in remainder])]
        for index, key in enumerate(SPOT_INVESTORS):
            bridge = waterfall(bridge_rows, market, market_values[index], investor=key)
            add_waterfall(market, key, bridge, status)
        source_notes = ""
        if not is_output():
            links = dict.fromkeys((p["label"], p["url"]) for _, values in ranked for p in values if p)
            source_notes = "".join(f' · <a href="{_text(url)}" target="_blank" rel="noreferrer">{_text(label)}</a>'
                                   for label, url in links)
            if any(p and p["basis"] == "장중·잠정 집계" for _, values in ranked for p in values):
                source_notes += " · 잠정"
        note = f'<p class="fact-meta">기준일 {_text(latest)} · 외국인 순매수 내림차순 · 업종에 마우스를 올리면 시총 상위 최대 5개 보통주{source_notes}</p>'
        note += ('<p class="fact-meta">표시 업종 외·집계 차이는 시장 전체에서 표시 업종 합계를 뺀 금액입니다. '
                 '금액은 원 단위로 계산한 뒤 억원으로 반올림합니다.</p>')
        sector_panels.append(_panel(title, note + _table(industry_columns, "".join(rows), title), "억원", market=market))
    title = "외국인 코스피 개별주식선물 누적 순매수대금"
    days = stock.get("curve", [])
    sub = "YTD · 억원"
    if days:
        span = f"{days[0][0]} ~ {days[-1][0]}"
        sub = ("YTD" if stock.get("ytd") else "확보 기간 누적") + f" · {span} · 억원"
    chart = plot({stock_name: days}, title, "코스피 상장주식을 기초로 한 선물의 외국인 순매수대금 미확보.",
                 "억원", domain=watch.get("ytd") if stock.get("ytd") else None)
    definition = '<small class="fact-meta">거래일별 코스피 개별주식선물 전 월물 · 외국인·기타외국인 매수대금 − 매도대금</small>'
    if not is_output():
        definition += ('<small class="fact-meta"><a href="https://data.krx.co.kr/contents/MDC/DATA/datasale/'
                       'index.cmd?prodType=FF&amp;prodSpecId=FF1003&amp;viewNm=dataProdDetail" target="_blank" '
                       'rel="noreferrer">KRX FF1003</a> · 유가 주식선물 일별매매정보와 대조</small>')
    contract_panel = _panel(title, chart + definition, sub, "card-279750c1e0eb", market=stock_name)
    title = "코스피 외국인 현물 순매수 구성"
    split_rows = []
    for day, total, pair, other in watch.get("kospi_foreign_split", []):
        cells = "".join(f'<td class="number {tone(v)}">{formatted(v / WON_PER_EOK, 1, signed=True)}</td>'
                        if v is not None else '<td class="number" title="두 종목의 같은 날 확정치 필요">—</td>'
                        for v in (total, pair, other))
        split_rows.append(f'<tr><th scope="row">{_text(day)}</th>{cells}</tr>')
    headings = (("거래일", ""), ("코스피 전체", "number"), ("삼성전자+SK하이닉스", "number"), ("두 종목 제외", "number"))
    body = _table(headings, "".join(split_rows), title) if split_rows else empty("기준일 이전 확정 현물 수급이 없습니다.")
    split_panel = _panel(title, body, "최근 5거래일 · 억원", "kospi-foreign-split", market="코스피")
    return (panel_grid("flows-grid", [market_panel, split_panel])
            + panel_grid("flows-grid", [chart_panel, contract_panel])
            + panel_grid("flows-grid ownership-grid", ownership_panels(watch, ytd=True))
            + panel_grid("flows-grid sector-grid", sector_panels)
            + '<div class="flow-waterfalls">'
            + "".join(panel_grid("flows-grid sector-grid", pair) for pair in waterfall_panels.values()) + "</div>")
