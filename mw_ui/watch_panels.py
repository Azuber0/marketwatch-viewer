import json
from bisect import bisect_right
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from hashlib import blake2s
from math import ceil, floor, isclose, log10
from statistics import quantiles

from .dashboard import _badge, _panel, _route, _row, _table, _text, formatted, is_output, panel_grid
from .definitions import CLOSE_TABLE_EXTRAS, COMPANIES, INVESTORS


SERIES_STYLE = {
    "삼성전자": "series-samsung",
    "SK하이닉스": "series-hynix",
    "코스피": "series-kospi",
    "코스닥": "series-kosdaq",
    "마이크론": "series-micron",
    "코스피 현물": "series-kospi",
    "코스피200 선물": "series-kosdaq",
    "삼성전자+SK하이닉스": "series-hynix",
}
PRICE_AXES = {"삼성전자": ("좌축", "원"), "SK하이닉스": ("우측 첫 축", "원"), "마이크론": ("우측 바깥 축", "USD")}
PRICE_PLOT_RIGHT = 750  # 분기 영업이익과 공유하는 3년 시간축


def empty(message):
    if is_output():
        return '<div class="empty">—</div>'
    return f'<div class="empty">{_badge("unavailable")}<p>{_text(message)}</p></div>'


def axis_ticks(values, bars=False):
    low, high = min(values), max(values)
    if bars:
        low, high = min(0, low), max(0, high)
    if high == low:
        padding = abs(low) * .05 or 1
        low, high = low - padding, high + padding
    target = (high - low) / 4
    power = 10 ** floor(log10(target))
    step = min((power * n for n in (1, 2, 5, 10)), key=lambda v: abs(log10(v / target)))
    return [i * step for i in range(floor(low / step), ceil(high / step) + 1)]


def tick_label(value):
    return f"{value:,.6f}".rstrip("0").rstrip(".")


def plot(series, title, missing, unit, *, dual_price=False, axis_units=None, bars=False, domain=None, max_gap_days=None,
         right=None, styles=None, band_anchors=None, book_dates=None, close_ratios=None, band_breaks=()):
    usable = {name: [(day, value) for day, value in values
                     if not domain or domain[0] <= day <= domain[1]] for name, values in series.items()}
    usable = {name: values for name, values in usable.items() if values}
    if not usable:
        return empty(missing)
    days = sorted({day for values in usable.values() for day, _ in values})
    first, last = map(date.fromisoformat, domain or (days[0], days[-1]))
    axes_units = PRICE_AXES if dual_price else axis_units or {}
    left, top, bottom = 54, 25, 145
    if right is None:
        right = PRICE_PLOT_RIGHT if dual_price else 691 if axis_units else 741
    band = band_anchors is not None
    svg_width, height = (420, 204) if band else (760, 170)
    if band:
        left, right, top, bottom = 38, 365, 21, 179
    span = (last - first).days

    def x_at(day):
        return left + (day - first).days / span * (right - left) if span else (left + right) / 2

    shared = axis_ticks([v for values in usable.values() for _, v in values], bars)
    axes = {name: axis_ticks([v for _, v in values], bars) if name in axes_units else shared
            for name, values in usable.items()}
    if axis_units:
        primary = axis_ticks([v for label, values in usable.items() if label not in axis_units for _, v in values] or [0])
        axes = {name: ticks if name in axis_units else primary for name, ticks in axes.items()}

    def y_at(name, value):
        ticks = axes[name]
        return bottom - (value - ticks[0]) / (ticks[-1] - ticks[0]) * (bottom - top)

    content, legend, shared_axis = [], [], False
    for index, (name, ticks) in enumerate(axes.items()):
        if dual_price and name != "삼성전자":
            continue
        mode = axes_units.get(name)
        if not mode and shared_axis:
            continue
        shared_axis |= not mode
        right_axis = bool(mode and mode[0] != "좌축")
        x, anchor = (right + 7, "start") if right_axis else (left - 5, "end")
        style = f'axis-price {SERIES_STYLE[name]}' if mode and not dual_price else ""
        if mode:
            content.append(f'<text class="{style}" data-axis="{_text(name)}" x="{x}" y="14" '
                           f'text-anchor="{anchor}">{_text(mode[1])}</text>')
        if band and not mode:
            axis_unit = "만원" if unit == "원" else unit
            content.append(f'<text x="{x}" y="9" text-anchor="{anchor}">{_text(axis_unit)}</text>')
        for value in ticks:
            y = y_at(name, value)
            if index == 0:
                content.append(f'<path d="M{left} {y:.2f}H{right}" class="trend-grid"/>')
            axis_value = value / 10_000 if band and unit == "원" else value
            content.append(f'<text class="{style}" x="{x}" y="{y+3:.2f}" text-anchor="{anchor}">{tick_label(axis_value)}</text>')

    positions = {day: round(x_at(date.fromisoformat(day)), 3) for day in days}
    descriptions, markers = defaultdict(list), defaultdict(list)
    end_labels = []
    for index, (name, values) in enumerate(usable.items()):
        style = (styles or SERIES_STYLE).get(name, "series-kospi")
        changes = (book_dates or {}).get(name, [])
        basis_starts = [change[0] for change in changes]
        paths = [[]]
        previous = None
        for day, value in values:
            x, y = positions[day], y_at(name, value)
            if bars:
                width = min(12, (right - left) * 65 / max(1, span) / max(1, len(usable)))
                x += (index - (len(usable) - 1) / 2) * (width + 1)
                zero = y_at(name, 0)
                content.append(f'<rect class="trend-bar {style}" x="{x-width/2:.2f}" y="{min(y,zero):.2f}" '
                               f'width="{width:.2f}" height="{max(.7,abs(y-zero)):.2f}"/>')
            else:
                if max_gap_days is not None:
                    current = date.fromisoformat(day)
                    if previous and ((current - previous).days > max_gap_days
                                     or (band and name != "종가" and day in band_breaks)):
                        paths.append([])
                    previous = current
                paths[-1].append((x, y))
            chosen_unit = axes_units.get(name, ("", unit))[1]
            shown = f"{formatted(value, 0 if chosen_unit == '원' else 2)} {chosen_unit}"
            if dual_price:
                shown = "종가 " + shown
            if band and name != "종가":
                continue
            if band:
                ratio = (close_ratios or {}).get(day)
                shown = f"종가 기준 {formatted(ratio)}배" if ratio is not None else "종가 기준 배수 미확보"
            if changes:
                i = bisect_right(basis_starts, day) - 1
                if i >= 0:
                    _, observed, target = changes[i]
                    shown += f" · BPS 관측 {observed}"
                    if day > target:
                        shown += f" (당시 전망 대상월 {target[:7]} 경과)"
            descriptions[day].append(shown if band else f"{name} {shown}")
            markers[day].append([style, round(x, 2), round(y, 2)])
        if paths[0]:
            lines = []
            for path in paths:
                if len(path) > 1:
                    coords = " ".join(f"{px:.2f},{py:.2f}" for px, py in path)
                    if band and name == "종가":
                        lines.append(f'<polyline class="price-halo" points="{coords}"/>')
                    lines.append(f'<polyline points="{coords}"/>')
                px, py = path[-1]
                if not band or len(path) == 1 or name == "종가":
                    lines.append(f'<circle cx="{px:.2f}" cy="{py:.2f}" r="{1.8 if band else 2.6}"/>')
            content.append(f'<g class="{style}">{"".join(lines)}</g>')
        if band and name != "종가":
            end_day, end_value = values[-1]
            end_labels.append((y_at(name, end_value), name, style, positions[end_day]))
            continue
        extra = "" if band else f' {values[0][0]} ~ {values[-1][0]}'
        legend.append(f'<span class="{style}"><i aria-hidden="true"></i>{_text(name)}{extra}</span>')
    for name, values in series.items():
        if name not in usable:
            style = SERIES_STYLE.get(name, "series-kospi")
            absence = " —" if is_output() else " · 미확보"
            legend.append(f'<span class="{style}"><i aria-hidden="true"></i>{_text(name)}{absence}</span>')
    # Separate close end-labels while preserving their ordering on the price axis.
    label_spacing = 18
    labeled = []
    for y, name, style, end_x in sorted(end_labels):
        label_y = max(y, labeled[-1][0] + label_spacing) if labeled else y
        labeled.append([label_y, y, name, style, end_x])
    for i in range(len(labeled) - 1, -1, -1):
        labeled[i][0] = min(labeled[i][0], labeled[i+1][0] - label_spacing if i+1 < len(labeled) else bottom)
    for label_y, y, name, style, end_x in labeled:
        label_x = min(right, end_x) + 9
        content.append(f'<path class="band-leader {style}" d="M{end_x:.2f} {y:.2f} L{label_x-2:.2f} {label_y:.2f}"/>'
                       f'<text class="band-label" x="{label_x:.2f}" y="{label_y+3.5:.2f}">{_text(name)}</text>')
    years = span > 500
    labels = {first, last}
    if years:
        step = max(1, ceil((last.year - first.year) / 8))
        labels.update(date(year, 1, 1) for year in range(first.year + step, last.year + 1, step)
                      if (date(year, 1, 1) - first).days > span * .15
                      and (last - date(year, 1, 1)).days > span * .15)
    elif span > 160:
        labels.update(date(first.year, month, 1) for month in (4, 7, 10)
                      if first < date(first.year, month, 1) < last and (last - date(first.year, month, 1)).days > 28)
    for day in sorted(labels):
        anchor = "start" if day == first else "end" if day == last else "middle"
        label = day.strftime("%Y" if span > 3650 else "%y.%m" if years else "%m.%d")
        content.append(f'<text x="{x_at(day):.2f}" y="{bottom+18}" text-anchor="{anchor}">{label}</text>')
    samples = [[day, x, descriptions[day], markers[day]] for day, x in positions.items()]
    data = _text(json.dumps(samples, ensure_ascii=False, separators=(",", ":")))
    figure_class = "trend band-plot" if band else "trend"
    return (f'<figure class="{figure_class}" data-trend="{data}"><svg viewBox="0 0 {svg_width} {height}" tabindex="0" '
            f'role="img" aria-label="{_text(title)}. 날짜별 값은 방향키로 이동">'
            f'{"".join(content)}<line class="trend-cursor" y1="{top}" y2="{bottom}" visibility="hidden"/>'
            f'<g class="hover-points" aria-hidden="true"></g></svg><output class="trend-tooltip" hidden></output>'
            f'<figcaption>{"".join(legend)}</figcaption></figure>')


def band_levels(ratios):
    low = Decimal(str(min(ratios)))
    upper = quantiles(ratios, n=10, method="inclusive")[-1] if len(ratios) > 1 else ratios[0]
    high = Decimal(str(upper))
    # The two trisection points and the midpoint give three inner lines.
    return [float((low + (high - low) * sixth / 6).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
            for sixth in (0, 2, 3, 4, 6)]


def band_basis_curve(days, prices, ratios, breaks=()):
    """Join observed changes in the per-share fundamental. Never bridge a missing period."""
    curve, anchors, block = [], set(), []

    def connect(block):
        knots = [0]
        for i in range(1, len(block)):
            if not isclose(block[i][1], block[knots[-1]][1], rel_tol=1e-9):
                knots.append(i)
        if knots[-1] != len(block) - 1:
            knots.append(len(block) - 1)
        anchors.update(block[i][0] for i in knots)
        curve.append(block[0][:2])
        for start, end in zip(knots, knots[1:]):
            _, low, first = block[start]
            _, high, last = block[end]
            for day, _, ordinal in block[start + 1:end + 1]:
                curve.append((day, low + (high - low) * (ordinal-first) / (last-first)))

    for day in days:
        ordinal = date.fromisoformat(day).toordinal()
        if block and (ordinal - block[-1][2] > 10 or day in breaks):
            connect(block)
            block = []
        block.append((day, prices[day] / ratios[day], ordinal))
    if block:
        connect(block)
    return curve, anchors


def book_observations(watch, name):
    observations = watch.get("series", {}).get("pbr_forward", {}).get(name, [])
    milestones = watch.get("book_dates", {}).get(name, [])
    starts = [entry[0] for entry in milestones]
    for day, value in observations:
        i = bisect_right(starts, day) - 1
        basis = milestones[i] if i >= 0 else None
        if basis is None or day <= basis[2]:
            yield day, value, basis


def band_chart(watch, company, metric, label):
    dates = watch.get("three_years")
    prices = dict(watch.get("prices", {}).get(company, []))
    if metric == "pbr_forward":
        for day, close in watch.get("archived_band_prices", {}).get(company, {}).items():
            prices.setdefault(day, close)
    actual_ratios = dict(watch.get("series", {}).get(metric, {}).get(company, []))
    ratios, breaks = actual_ratios, set()
    if metric == "pbr_forward":
        # The close and its reported multiple remain visible even when the last
        # equity estimate is stale. Stop the guides at the end of its quarter.
        ratios, previous_vintage = {}, None
        for day, value, basis in book_observations(watch, company):
            if not basis:
                continue
            vintage = date.fromisoformat(basis[1])
            if not 0 <= (date.fromisoformat(day) - vintage).days <= 93:
                continue
            if previous_vintage and (vintage - previous_vintage).days > 93:
                breaks.add(day)
            ratios[day] = value
            previous_vintage = vintage
    days = sorted(d for d in prices.keys() & ratios.keys() if prices[d] > 0 and ratios[d] > 0
                  and dates and dates[0] <= d <= dates[1])
    if len(days) < 2:
        return "", f"{label} · 종가와 배수를 함께 확인한 {len(days)}거래일"
    levels = band_levels([ratios[d] for d in days])
    basis, anchors = band_basis_curve(days, prices, ratios, breaks)
    styles, lines = {}, {}
    for i, level in enumerate(levels):
        name = f"{level:.1f}배"
        lines[name] = [(day, value * level) for day, value in basis]
        styles[name] = f"series-band-{i}"
    lines["종가"] = sorted((d, value) for d, value in prices.items() if dates[0] <= d <= dates[1] and value > 0)
    styles["종가"] = SERIES_STYLE[company]
    unit = "USD" if company == "마이크론" else "원"
    chart = plot(lines, f"{company} {label} 밴드", "", unit, domain=dates, max_gap_days=10,
                 styles=styles, band_anchors=anchors, close_ratios=actual_ratios, band_breaks=breaks)
    overlap = " · 반올림한 배수가 같은 선은 겹침" if len(set(levels)) < 5 else ""
    note = f'{days[0]} ~ {days[-1]} · 배수 확인 {len(days)}거래일{overlap}'
    return chart + f'<small class="fact-meta">{_text(note)}</small>', ""


def company_band_panel(watch, company, family):
    blocks = []
    default, alternative = ((("per_forward", "12M 선행 PER"), ("per", "최근 4분기 PER"))
                            if family == "PER" else (("pbr_forward", "12M 선행 PBR"), ("pbr", "Trailing PBR")))
    plot_a, missing_a = band_chart(watch, company, *default)
    plot_b, missing_b = band_chart(watch, company, *alternative)
    first, second = default[1], alternative[1]
    if company == "마이크론" and not plot_a and plot_b:
        first, second, plot_a, plot_b, missing_b = second, first, plot_b, "", missing_a
    blocks.append(f'<h3>{first}</h3>' + (plot_a or empty(missing_a)))
    if plot_b:
        blocks.append(f'<details><summary>{second} 밴드</summary>{plot_b}</details>')
    elif missing_b and not is_output():
        blocks.append(f'<details><summary>{second} 밴드</summary><p>{_text(missing_b)}</p></details>')
    method = ("3년간 확인한 양수 배수의 최저와 90백분위 사이에 ⅓·중간·⅔ 지점을 두고 소수 첫째 자리로 반올림합니다. "
              "밴드 가격은 배수에 주당 이익 또는 주당 자본을 곱한 값입니다. 관측점 사이의 선은 선형 보간합니다.")
    if family == "PBR":
        method += " 선행 밴드는 자본 추정치 관측 후 93일까지 표시하며, 관측 공백을 가로질러 연결하지 않습니다."
    return _panel(f"{company} {family} 밴드", "".join(blocks) + f'<details><summary>산식</summary><p>{method}</p></details>',
                  "최근 3년 · 상단은 90백분위" + (" · 선행 자본 추정 공백은 선을 끊어 표시" if family == "PBR" else ""))


def point_cell(point, *, factor=1, signed=False, digits=2):
    if not point:
        return _badge("unavailable")
    value = formatted(point["value"] / factor, digits, signed=signed)
    if is_output():
        return value + f'<small class="fact-meta">{_text(point["day"])}</small>'
    status = point.get("status")
    indicator = _badge(status) if status in {"error", "delayed", "structure_changed", "not_published"} else ""
    fallback = f' <span class="status quiet">{_text(point["fallback"])}</span>' if point.get("fallback") else ""
    link = (f'<span class="source-only"> · <a href="{_text(point["url"])}" target="_blank" '
            f'rel="noreferrer">{_text(point["label"])}</a></span>')
    return (f'<span title="{_text(point["basis"])}">{value}</span>{fallback} {indicator}'
            f'<small class="fact-meta">{_text(point["day"])}{link}</small>')


def coverage(summary, size):
    value, count = summary
    return f"{value / 1e8:+,.0f}" if value is not None else f'<span class="muted">{count}/{size}일</span>'


def flow_page(watch):
    rows = []
    for market, entries in watch.get("markets", {}).items():
        for investor, point, five, twenty, baseline in entries:
            provisional = ' <small class="status warn">잠정</small>' if point and point["basis"] == "장중·잠정 집계" else ""
            date_label = ""
            if baseline:
                status = _badge(baseline["status"]) if baseline["status"] in {
                    "error", "delayed", "structure_changed", "not_published", "partial"
                } else ""
                date_label = (f'<small class="fact-meta"><a href="{_text(baseline["url"])}" '
                              f'target="_blank" rel="noreferrer">{_text(baseline["day"])} · {_text(baseline["label"])}</a> {status}</small>')
            rows.append(f'<tr><th scope="row">{market} · {investor}</th><td class="number">'
                        f'{point_cell(point, factor=1e8, signed=True, digits=0)}{provisional}</td>'
                        f'<td class="number">{coverage(five, 5)}{date_label}</td>'
                        f'<td class="number">{coverage(twenty, 20)}{date_label}</td></tr>')
    columns = (("시장 · 투자자", ""), ("최근 집계", "number"), ("5거래일", "number"), ("20거래일", "number"))
    table = _table(columns, "".join(rows), "시장별 순매수") if rows else empty("시장 순매수 자료가 없습니다.")
    market_panel = _panel("시장별 순매수", table, "억원 · 5일·20일은 표시된 기준일까지의 마감 거래일 합계")
    chart = _panel("외국인 누적 순매수", plot(watch.get("market_series", {}),
                   "외국인 누적 순매수", "시장별 연속 관측값이 쌓이면 누적 추이를 표시합니다.", "억원"), "최근 20거래일 · 억원")
    industry_columns = (("업종", ""), *((name, "number") for name in INVESTORS.values()))
    sector_tables = []
    for market, entries in watch.get("industries", {}).items():
        industry_rows = "".join(
            f'<tr><th scope="row">{_text(name)}</th>' + "".join(
                f'<td class="number">{point_cell(point, factor=1e8, signed=True, digits=0)}</td>' for point in points
            ) + '</tr>' for name, points in entries
        )
        if industry_rows:
            table = _table(industry_columns, industry_rows, f"{market} 업종별 순매수")
            sector_tables.append(f'<details><summary>{_text(market)} 업종 {len(entries)}개 보기</summary>{table}</details>')
    sectors = _panel("업종별 순매수", "".join(sector_tables) if sector_tables else
                     empty("업종 수급 자료가 없습니다."), "억원 · KRX·NXT 통합 잠정값 · 5·20일 이력 미확보")
    return f'<div class="grid flows-grid">{market_panel}{chart}{sectors}</div>'


COMPARE = (("항목", ""), *((name, "number") for name in COMPANIES.values()))


def company_numbers(company_data):
    rows = {
        **{f"{name} 순매수대금 (억원)": [point_cell(data.get("flows", {}).get(key), factor=1e8, signed=True)
                                        for data in company_data] for key, name in INVESTORS.items()},
        "대차잔고 (만 주)": [point_cell(data.get("loan"), factor=10_000) if code != "MU" else "—"
                        for code, data in zip(COMPANIES, company_data, strict=True)],
        "적용 주식 수 (주)": [point_cell(data.get("shares"), digits=0) for data in company_data],
    }
    for key, name in (("per", "후행 PER"), ("pbr", "후행 PBR"), ("per_forward", "12M 선행 PER"),
                      ("pbr_forward", "12M 선행 PBR")):
        values = []
        for data in company_data:
            ratio = data.get("ratios", {}).get(key)
            if ratio and ratio[0] is not None:
                value, basis = ratio
                shares = basis.get("shares")
                field = ("조정 순이익(비GAAP)" if key.startswith("per") and "비GAAP" in basis.get("basis", "")
                         else "지배주주 순이익" if key.startswith("per") else "지배주주 자본")
                blend = f'<br>연간 추정치 보간 · {_text(basis["blend"])}' if "blend" in basis else ""
                measure = basis.get("denominator_unit", "원/주")
                currency, scale = ("십억 USD", 1e9) if basis["unit"] == "USD" else ("조원", 1e12)
                fraction = ""
                if shares:
                    fraction = (f'{field} {formatted(basis["aggregate"] / scale, 3)} {currency}{blend}<br>'
                                f'÷ {shares["value"]:,.0f}주 ({_text(shares["day"])})<br>= ')
                elif blend:
                    fraction = blend[4:] + "<br>= "
                origin = ""
                if basis.get("url") and not is_output():
                    origin = (f'<br>{_text(basis.get("basis", ""))} · '
                              f'<a href="{_text(basis["url"])}" target="_blank" rel="noreferrer">'
                              f'{_text(basis.get("label") or "원문")}</a> · 관측 {_text(basis["day"])}')
                values.append(f'{point_cell({**basis, "value": value})}'
                              f'<small class="fact-meta">종가 {_text(data["quote_day"])} · 대상 {_text(basis["period_end"])}</small>'
                              f'<details><summary>계산 근거</summary>{fraction}'
                              f'{formatted(basis["denominator"])} {_text(measure)}{origin}</details>')
            else:
                values.append(_badge("unavailable"))
        rows[name + " (배)"] = values
    cells = "".join(f'<tr><th scope="row">{name}</th>' + "".join(
        f'<td class="number">{cell}</td>' for cell in values) + '</tr>' for name, values in rows.items())
    guide = """<details class="valuation-guide"><summary>순이익·장부가치와 12개월 계산 기준</summary><ul>
<li>12M 선행 PER은 보통주 종가 ÷ 익월부터 12개월간의 예상 주당 지배주주 순이익(Earnings)입니다. 연간 전망을 각 회계연도에 속하는 월수로 가중합니다.</li>
<li>12M 선행 PBR은 보통주 종가 ÷ 12개월 뒤 월말 예상 주당 장부가치(Book Value)입니다. 전망이 공표되면 양쪽 결산기 자본총액을 보간해 주식 수로 나눕니다. 다음 거래일부터 새 전망이 나올 때까지 그 BPS로 매일의 종가를 나눕니다. 대상월이 지나면 같은 관측일의 두 연간 자본 전망이 새 12개월 시점을 포함할 때만 다시 가중합니다. 관측일은 유지합니다. 차트에 마우스를 올리면 BPS 관측일을 볼 수 있습니다.</li>
<li>Trailing PBR은 최근 공시된 분기말의 실제 주당 지배주주 자본을 씁니다. 후행 PER은 최근 연속 4개 분기의 실제 순이익 합계 기준입니다.</li>
<li>국내 종목은 지배주주 총액을 보통주와 우선주 발행수 합계로 나눕니다. 마이크론은 USD 순이익과 자본 총액을 자기주식을 뺀 보통주 유통주식 수로 나눕니다. 마이크론 8월 결산의 순이익 전망에는 해외 FactSet·MarketScreener 관측값과, 보조 자료로 하나증권에 실린 Bloomberg 컨센서스를 사용하며, 조정 순이익 출처를 쓴 관측값은 계산 근거에 비GAAP로 표시합니다.</li>
<li>과거 종가는 해당 거래일 전날까지 공시·관측된 자료와 짝지었습니다. 두 회계연도 전망 중 하나가 없으면 선행값은 비워 둡니다.</li></ul></details>"""
    return _panel("수급·밸류에이션", _table(COMPARE, cells, "수급·밸류에이션") + guide, "각 값에 기준일 표시", wide=True)


def earnings_panel(company_data, domain):
    series = {}
    periods = {}
    for index, data in enumerate(company_data):
        name = list(COMPANIES.values())[index]
        series[name] = [(p["period_end"], p["value"] / 1e12) for p in data.get("profits", []) if p["unit"] == "KRW"]
        for key, kind in (("profits", "실적"), ("estimates", "추정")):
            for point in data.get(key, []):
                periods.setdefault((point["period_end"], kind), [None] * len(COMPANIES))[index] = point

    def cash_cell(point):
        if not point:
            return _badge("unavailable")
        suffix = ""
        if fiscal := point.get("fiscal_end"):
            suffix = f'<small class="fact-meta">회계기간 말 {_text(fiscal)}'
            fx = point.get("fx")
            suffix += (f' · 환율 {_text(fx["day"])} {formatted(fx["value"])}원/USD'
                       if fx else '' if is_output() else ' · 기말 환율 미확보')
            suffix += f' · 원문 {formatted(point["original_value"] / 1e9)}십억 USD</small>'
        if point["unit"] == "USD":
            return suffix
        return point_cell(point, factor=1e12) + suffix

    rows = "".join(f'<tr><th scope="row">{period[:4]} CQ{int(period[5:7]) // 3} <small>{kind}</small></th>' + "".join(
        f'<td class="number">{cash_cell(point)}</td>' for point in values) + '</tr>'
        for (period, kind), values in sorted(periods.items()) if not domain or period >= domain[0])
    chart = plot(series, "분기 연결 영업이익", "분기별 실적을 확보하면 표시합니다.", "조원",
                 bars=True, domain=domain, right=PRICE_PLOT_RIGHT)
    detail = ('<details><summary>분기 실적·추정치 확인</summary>' + _table(COMPARE, rows, "분기 연결 영업이익") + '</details>') if rows else ""
    comparison = ""
    paired = [(period, values[1], values[2]) for (period, kind), values in periods.items()
              if kind == "실적" and values[1] and values[2] and values[2].get("fx")]
    if paired:
        period, hynix, micron = max(paired, key=lambda row: row[0])
        fx = micron["fx"]
        comparison = (f'<p class="watch-chart-note"><strong>{period[:4]} CQ{int(period[5:7]) // 3}</strong> · '
                      f'SK하이닉스 {formatted(hynix["value"] / 1e12)}조원 ({_text(period)} 종료) · '
                      f'마이크론 {formatted(micron["value"] / 1e12)}조원 '
                      f'({_text(micron["fiscal_end"])} 종료, {formatted(micron["original_value"] / 1e9, 3)}십억 USD '
                      f'× {formatted(fx["value"])}원/USD)</p>')
    guide = '<p class="watch-chart-note">마이크론의 회계분기는 가장 가까운 달력 분기(CQ)에 배치합니다. 회계분기 종료일 당일 또는 직전 영업일 USD/KRW를 적용합니다.</p>'
    return _panel("분기 연결 영업이익", chart + comparison + guide + detail, "최근 3년 · 조원 · 실적", wide=True)


def ownership_panels(watch, *, ytd=False):
    holdings = watch.get("series", {}).get("foreign_ownership", {})
    ownership_refs = []
    for code in ("005930", "000660"):
        name = COMPANIES[code]
        title = f"{name} 외국인 보유비중"
        chart = plot({name: holdings.get(name, [])}, title, "일별 외국인 보유비중 자료가 없습니다.", "%",
                     domain=watch.get("ytd" if ytd else "three_years"), max_gap_days=10)
        covered = watch.get("ownership_coverage", {}).get(code)
        note = ""
        if covered:
            first, last, count = covered
            note = (f'<small class="fact-meta" data-editor-only>전체 저장 {first} ~ {last} · {count:,}일</small>'
                    f'<small class="fact-meta source-only"><a href="https://stock.naver.com/domestic/stock/{code}/tradingTrend" '
                    f'rel="noreferrer" target="_blank">Npay 증권</a></small>')
        ownership_refs.append(_panel(title, chart + note, "YTD · %" if ytd else "최근 3년 · %"))
    return ownership_refs


def grouped_watch_cards(defaults, layout):
    """Flat legacy layouts set within-group order. New layouts also save column boundaries."""
    cards = {panel.partition('data-card="')[2].partition('"')[0]: (key, panel)
             for key, panels in defaults.items() for panel in panels}
    grouped = {key: [] for key in defaults}
    current = None
    for item in layout:
        if item.startswith("slot-") and item[5:] in grouped:
            current = item[5:]
        elif item in cards:
            original, panel = cards.pop(item)
            grouped[current or original].append(panel)
    for original, panel in cards.values():
        grouped[original].append(panel)
    return grouped


def watch_page(cards, watch, example, investor, layout=()):
    quotes = {**cards, **watch.get("quotes", {})}
    fields = (("종목", ""), ("거래일", "date"), ("종가", "number"), ("1D", "number"), ("출처 / 상태", ""))
    symbols = [(code, name, code) for code, name in COMPANIES.items()]
    rows = "".join(_row(quotes, code, name, symbol=ticker) for code, name, ticker in [*symbols, *CLOSE_TABLE_EXTRAS])
    daily = _panel("종가", _table(fields, rows, "당일 종가"), "단위 · KRW / USD / JPY", wide=True)
    companies = [watch.get("companies", {}).get(code, {}) for code in COMPANIES]
    domain, ytd = watch.get("three_years"), watch.get("ytd")
    prices = _panel("일별 종가 추이", plot(watch.get("prices", {}), "일별 종가 추이",
                                        "일별 종가가 필요합니다.", "원", dual_price=True, domain=domain),
                    "최근 3년 · 좌축은 삼성전자(원). 하이닉스·마이크론은 각 종목의 가격 범위로 높이를 맞추고 축을 생략했습니다.", wide=True)
    series = watch.get("series", {})
    nav = []
    for key, name in INVESTORS.items():
        active = ' aria-current="true"' if key == investor else ""
        nav.append(f'<a href="{_route("/", example, tab="watch", investor=key)}" '
                   f'data-investor="{key}" aria-controls="quantity-{key}"{active}>{name}</a>')
    charts = []
    for key, name in INVESTORS.items():
        hidden = " hidden" if key != investor else ""
        flows = series.get(f"flow_{key}", {})
        chart = plot(flows, f"{name} 순매매 대금",
                     "투자자별 순매매 대금 원문을 확보하면 표시합니다.", "억원", max_gap_days=10)
        chart += history_coverage(flows)
        annual = series.get("annual_flow_" + key, {})
        if any(annual.values()):
            chart += ('<details><summary>연도별 순매매 대금 · 억원</summary>'
                      + plot(annual, name + " 연도별 순매매 대금", "", "억원", bars=True)
                      + '<small class="fact-meta">올해는 최근 집계일까지 · 원문 반올림 금액</small></details>')
        charts.append(f'<div id="quantity-{key}" data-quantity="{key}"{hidden}>{chart}</div>')
    quantities = _panel("종목별 순매매 대금", f'<div data-investor-module><nav class="watch-filters" '
                        f'aria-label="투자자">{"".join(nav)}</nav>{"".join(charts)}</div>', "확보된 전체 기간 · 일별 · 억원")
    references = [
        _panel(title, plot({k: v for k, v in series.get(key, {}).items() if k != "마이크론"}, title, reason, note.split(" · ")[0], domain=ytd),
               "YTD · " + (note.split(" · ")[0] if is_output() else note))
        for key, title, note, reason in (
            ("loan_shares", "대차잔고 추이", "만 주 · 예탁결제원", "일별 대차잔고 주수 자료가 없습니다."),
            ("loan_reference", "대차잔고비중", "% · FnGuide 주간 참고", "주간 대차잔고비중 자료가 없습니다."),
            ("short_reference", "차입공매도비중", "% · FnGuide 주간 참고", "주간 차입공매도비중 자료가 없습니다."),
        )
    ]
    links = " · ".join(f'<a href="https://wcomp.fnguide.com/CompanyInfo/Consensus?cmp_cd={code}" '
                       f'target="_blank" rel="noreferrer">{company}</a>' for code, company in COMPANIES.items() if code != "MU")
    consensus = []
    for year in (2027, 2028):
        title = f"{year}년 연간 영업이익 컨센서스 추이"
        chart = plot(series.get(f"annual_consensus_{year}", {}), title,
                     f"{year}년 영업이익 전망의 날짜별 기록이 없습니다.", "조원", domain=ytd,
                     axis_units={"마이크론": ("우축", "십억 USD")})
        old_key = "card-" + blake2s(f"{year}년 연간 영업이익 추정 이력".encode(), digest_size=6).hexdigest()
        consensus.append(_panel(title, chart + f'<small class="fact-meta source-only">국내 FnGuide · {links} · 마이크론 FactSet / Stock Analysis / MarketScreener</small>',
                                 "추정 기준일 · 국내 12월 결산(조원) · 마이크론 FY(십억 USD)", old_key))
    valuation_day = watch.get("valuation_day", "")
    last_closes = watch.get("valuation_closes", {})
    latest_note = ""
    if valuation_day and last_closes:
        days = " · ".join(f"{name} {day}" for name, day in last_closes.items())
        latest_note = f'<p class="watch-chart-note">{_text(valuation_day)} 평가에 적용한 최종 종가 · {_text(days)}</p>'
    book_lines, old_vintages = {}, {}
    for name in series.get("pbr_forward", {}):
        book_lines[name] = []
        for day, value, basis in book_observations(watch, name):
            book_lines[name].append((day, value))
            if name == "SK하이닉스" and ytd and ytd[0] <= day <= ytd[1] and basis and basis[1] < ytd[0]:
                old_vintages.setdefault(basis[1], []).append(day)
    notes = [f"하이닉스 {min(days)} ~ {max(days)} 종가에 {observed} 관측 자본 컨센서스 적용."
             for observed, days in old_vintages.items()]
    book_note = f'<small class="fact-meta">{_text(" ".join(notes))}</small>' if notes else ""
    ratio_panels = [_panel(name, plot(book_lines if key == "pbr_forward" else series.get(key, {}), name,
                          "거래일 전에 공표되거나 확인된 재무 자료가 필요합니다.", "배",
                          domain=ytd, max_gap_days=10,
                               book_dates=watch.get("book_dates") if key == "pbr_forward" else None)
                          + (book_note + history_coverage(book_lines) if key == "pbr_forward" else ""),
                          ("YTD · 일별 종가 ÷ 최근 관측한 예상 BPS" if key == "pbr_forward" else "YTD · 배 · 종가 전날 공표 기준"))
                          for key, name in (("pbr_forward", "12M 선행 PBR"), ("per_forward", "12M 선행 PER"), ("pbr", "Trailing PBR"))]
    coverage_note = ('<p class="watch-chart-note" data-editor-only>미국의 공개자료에서 마이크론 종목의 국내형 투자자 분류별 '
                     '순매매 대금은 아직 확보하지 못했습니다.</p>')
    groups = grouped_watch_cards({
        "primary": [daily, prices, company_numbers(companies), earnings_panel(companies, domain)],
        "ratios": ratio_panels,
        "bands": [company_band_panel(watch, name, family) for family in ("PER", "PBR") for name in COMPANIES.values()],
        "consensus": consensus,
        "investors": [quantities, *ownership_panels(watch)],
        "loans": references,
    }, layout)

    def row(key, css):
        return f'<div data-watch-slot="{key}">{panel_grid(css, groups[key])}</div>'

    topics = []
    for key, title in (("consensus", "이익 컨센서스"), ("investors", "투자자 수급·보유"), ("loans", "대차·공매도")):
        topics.append(f'<section class="watch-topic" data-watch-slot="{key}"><h2>{title}</h2>'
                      + panel_grid("watch-bottom topic-cards", groups[key]) + '</section>')
    return (f'<div class="watch-wide">{row("primary", "watch-primary")}'
            f'<div>{row("ratios", "watch-bottom ratio-cards")}{latest_note}</div>'
            f'{row("bands", "watch-bottom band-cards")}<div class="watch-topics">{"".join(topics)}</div>'
            f'{coverage_note}</div>')


def history_coverage(series):
    return "".join(f'<small class="fact-meta">{_text(name)} · {values[0][0]} ~ {values[-1][0]} · '
                   f'{len(values):,}거래일</small>' for name, values in series.items() if values)
