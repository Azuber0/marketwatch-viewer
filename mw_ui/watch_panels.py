import json
from bisect import bisect_right
from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from hashlib import blake2s
from math import ceil, floor, isclose, log10
from statistics import quantiles

from .dashboard import _VIEW, _badge, _panel, _route, _row, _table, _text, formatted, is_output, panel_grid
from .consensus import PROVIDERS, replace_consensus
from .band_periods import MAX_BAND_YEARS, band_periods, years_before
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
FORECAST_GAPS = {"missing": "전망 자료 없음", "nonpositive_eps": "예상 EPS 0 이하"}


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


def date_ticks(first, last):
    span = (last - first).days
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
    pattern = "%Y" if span > 3650 else "%y.%m" if years else "%m.%d"
    return [(day, day.strftime(pattern)) for day in sorted(labels)]


def plot(series, title, missing, unit, *, dual_price=False, axis_units=None, bars=False, domain=None, max_gap_days=None,
         right=None, styles=None, band=False, book_dates=None, close_ratios=None, band_breaks=(), consensus_fx=None,
         carried_from=None, band_notes=None):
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
    if band_notes:
        for i, day in enumerate(days):
            reason = band_notes.get(day, ("", "", ""))[2]
            if reason in FORECAST_GAPS:
                left_edge = (x_at(date.fromisoformat(days[i - 1])) + x_at(date.fromisoformat(day))) / 2 if i else left
                right_edge = (x_at(date.fromisoformat(days[i + 1])) + x_at(date.fromisoformat(day))) / 2 if i + 1 < len(days) else right
                content.append(f'<rect class="band-gap {reason}" x="{left_edge:.2f}" y="{bottom - 4}" '
                               f'width="{right_edge - left_edge:.2f}" height="4"/>')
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
        previous_carry = False
        carried_dates = (carried_from or {}).get(name, {})
        for day, value in values:
            carried = carried_dates.get(day)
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
                if previous_carry and not carried and paths[-1]:
                    if date.fromisoformat(day) - date.fromisoformat(prior_day) == timedelta(days=1):
                        paths[-1].append((x, paths[-1][-1][1]))
                    else:
                        paths.append([])
                paths[-1].append((x, y))
                previous_carry, prior_day = carried, day
            chosen_unit = axes_units.get(name, ("", unit))[1]
            shown = f"{formatted(value, 0 if chosen_unit == '원' else 2)} {chosen_unit}"
            if dual_price:
                shown = "종가 " + shown
            if band and name != "종가":
                continue
            if band:
                ratio = (close_ratios or {}).get(day)
                shown = f"종가 기준 {formatted(ratio)}배" if ratio is not None else "종가 기준 배수 미확보"
                if band_notes:
                    observed, source, reason = band_notes.get(day, ("", "", ""))
                    shown = FORECAST_GAPS.get(reason, shown)
                    if observed:
                        shown += f" · 전망 관측일 {observed} · {source}"
            if carried:
                shown += f" · 전년도 관측 {carried} 이월"
            if consensus_fx and name == "마이크론" and (carried or day) in consensus_fx:
                fx_day, rate, _ = consensus_fx[carried or day]
                shown += f" · {fx_day} 환율 {formatted(rate)}원/USD"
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
        span_label = "" if band or _VIEW.get().get("tab") == "watch" else f" {values[0][0]} ~ {values[-1][0]}"
        legend.append(f'<span class="{style}"><i aria-hidden="true"></i>{_text(name)}{span_label}</span>')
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
    for day, label in date_ticks(first, last):
        anchor = "start" if day == first else "end" if day == last else "middle"
        content.append(f'<text x="{x_at(day):.2f}" y="{bottom+18}" text-anchor="{anchor}">{label}</text>')
    if band_notes:
        legend.extend(f'<span class="band-gap-label {key}"><i aria-hidden="true"></i>{label}</span>'
                      for key, label in FORECAST_GAPS.items() if any(note[2] == key for note in band_notes.values()))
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


def band_basis_curve(days, prices, ratios, breaks=(), book_updates=None):
    """Join observed changes in the per-share fundamental. Never bridge a missing period."""
    curve, block = [], []

    def connect(block):
        knots = [0]
        for i in range(1, len(block)):
            if book_updates is not None and block[i][0] not in book_updates:
                continue
            if not isclose(block[i][1], block[knots[-1]][1], rel_tol=1e-9):
                knots.append(i)
        if knots[-1] != len(block) - 1:
            knots.append(len(block) - 1)
        curve.append(block[0][:2])
        for start, end in zip(knots, knots[1:]):
            _, low, first = block[start]
            _, high, last = block[end]
            for day, _, ordinal in block[start + 1:end + 1]:
                curve.append((day, low + (high - low) * (ordinal-first) / (last-first)))

    for day in days:
        ordinal = date.fromisoformat(day).toordinal()
        if block and day in breaks:
            connect(block)
            block = []
        block.append((day, prices[day] / ratios[day], ordinal))
    if block:
        connect(block)
    return curve


def book_observations(watch, name):
    observations = watch.get("series", {}).get("pbr_forward", {}).get(name, [])
    milestones = watch.get("book_dates", {}).get(name, [])
    starts = [entry[0] for entry in milestones]
    for day, value in observations:
        i = bisect_right(starts, day) - 1
        basis = milestones[i] if i >= 0 else None
        if basis is None or day <= basis[2]:
            yield day, value, basis


def band_history(watch, company, metric, dates):
    prices = dict(watch.get("prices", {}).get(company, []))
    if metric == "pbr_forward":
        for day, close in watch.get("archived_band_prices", {}).get(company, {}).items():
            prices.setdefault(day, close)
    actual_ratios = dict(watch.get("series", {}).get(metric, {}).get(company, []))
    ratios = actual_ratios
    fresh_days, book_updates = set(), None
    if metric == "pbr_forward":
        # Rolling a dated forecast into a new target month is not a new consensus
        # observation. Interpolate guide prices between genuine observed revisions.
        ratios, book_updates = {}, set()
        previous_vintage = None
        for day, value, basis in book_observations(watch, company):
            if not basis or basis[1] > day:
                continue
            ratios[day] = value
            if basis[1] != previous_vintage:
                book_updates.add(day)
                previous_vintage = basis[1]
            if (date.fromisoformat(day) - date.fromisoformat(basis[1])).days <= 93:
                fresh_days.add(day)
    sessions = sorted(d for d, price in prices.items() if price > 0 and dates and dates[0] <= d <= dates[1])
    days = [d for d in sessions if ratios.get(d, 0) > 0]
    breaks = {day for previous, day in zip(sessions, sessions[1:])
              if ratios.get(previous, 0) <= 0 or (date.fromisoformat(day) - date.fromisoformat(previous)).days > 31}
    by_day = dict(band_basis_curve(days, prices, ratios, breaks, book_updates))
    changes = watch.get("forward_dates", {}).get(metric, {}).get(company, [])
    starts = [row[0] for row in changes]
    history = []
    for day in sessions:
        index = bisect_right(starts, day) - 1
        note = changes[index][1:] if index >= 0 else ("", "", "value" if day in ratios else "missing")
        history.append((day, prices[day], ratios.get(day), by_day.get(day), day in breaks, day in fresh_days, *note))
    return history


def band_window(history, dates, *, show_gaps=False):
    rows = [row for row in history if dates[0] <= row[0] <= dates[1]]
    complete = [row for row in rows if row[3] is not None]
    if len(complete) < 2 and (not show_gaps or not rows):
        return rows, {}
    sample = [row[2] for row in complete if row[5]]
    levels = band_levels(sample if len(sample) >= 2 else [row[2] for row in complete]) if len(complete) >= 2 else []
    guides = [row[3] for row in complete]
    bounds = [min(guides) * levels[0], max(guides) * levels[-1]] if levels else []
    ticks = axis_ticks(bounds + [row[1] for row in rows])
    first, last = map(date.fromisoformat, dates)
    return rows, {"levels": levels, "ticks": ticks, "labels": [(day.isoformat(), label)
                    for day, label in date_ticks(first, last)]}


def band_chart(watch, company, metric, label, dates=None, *, history=None):
    dates = dates or watch.get("three_years")
    if history is None:
        history = band_history(watch, company, metric, dates)
    forward = metric.endswith("_forward")
    rows, window = band_window(history, dates, show_gaps=forward) if dates else ([], {})
    if not window:
        return "", f"{label} · 산출 가능한 배수 부족"
    styles, lines = {}, {}
    for i, level in enumerate(window["levels"]):
        name = f"{level:.1f}배"
        lines[name] = [(row[0], row[3] * level) for row in rows if row[3] is not None]
        styles[name] = f"series-band-{i}"
    lines["종가"] = [(row[0], row[1]) for row in rows]
    styles["종가"] = SERIES_STYLE[company]
    unit = "USD" if company == "마이크론" else "원"
    chart = plot(lines, f"{company} {label} 밴드", "", unit, domain=dates, max_gap_days=31,
                 styles=styles, band=True, close_ratios={row[0]: row[2] for row in rows},
                 band_breaks={row[0] for row in rows if row[4]},
                 band_notes={row[0]: row[6:] for row in rows} if forward else None)
    return chart, ""


def adjustable_band(watch, company, metric, label):
    dates = watch.get("three_years")
    if not dates or _VIEW.get().get("paper"):
        chart, missing = band_chart(watch, company, metric, label)
        return chart or empty(missing), bool(chart)
    end = dates[1]
    earliest = years_before(date.fromisoformat(end), MAX_BAND_YEARS).isoformat()
    history = band_history(watch, company, metric, (earliest, end))
    first = next((row[0] for row in history if row[3] is not None), end)
    periods = list(band_periods(end, first))
    forward = metric.endswith("_forward")
    windows = [{"label": name, "start": domain[0], **band_window(history, domain, show_gaps=forward)[1]}
               for name, domain in periods]
    default = min(3, len(windows) - 1)
    chart, missing = band_chart(watch, company, metric, label, periods[default][1], history=history)
    fallback = chart or empty(missing)
    available = any(window.get("levels") for window in windows)
    if not available or len(windows) == 1:
        return fallback, available
    data = {"end": end, "windows": windows,
            "rows": [(*row[:5], *row[6:]) if forward else row[:5] for row in history if row[0] >= periods[-1][1][0]],
            "style": SERIES_STYLE[company], "unit": "USD" if company == "마이크론" else "만원",
            "title": f"{company} {label} 밴드. 날짜별 값은 방향키로 이동", "empty": empty(missing or f"{label} · 산출 가능한 배수 부족")}
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", r"\u003c")
    return ('<div data-band-range>'
            f'<script type="application/json">{payload}</script>'
            f'<label class="band-period"><span>기간</span><input type="range" min="0" max="{len(windows) - 1}" '
            f'step="1" value="{default}" aria-label="{_text(company + " " + label + " 밴드 기간")}" '
            f'aria-valuetext="{windows[default]["label"]}"><output>{windows[default]["label"]}</output></label>'
            f'<div data-band-chart>{fallback}</div></div>'), available


def company_band_panel(watch, company, family):
    options = {
        "PER": ("per_forward", "12M 선행 PER"),
        "PBR": ("pbr_forward", "12M 선행 PBR"),
        "Trailing PER": ("per", "Trailing PER"),
    }
    metric, label = options[family]
    chart, _ = adjustable_band(watch, company, metric, label)
    blocks = [f'<h3>{label}</h3>' + chart]
    if (watch.get("public_view") and company == COMPANIES["MU"] and family in {"PER", "PBR"}
            and not watch.get("series", {}).get(metric, {}).get(company)):
        blocks.append('<p class="watch-chart-note"><strong>전망 자료 없음</strong> · 공개 가능한 전망 이력이 없어 종가만 표시합니다.</p>')
    if family == "PBR":
        trailing, available = adjustable_band(watch, company, "pbr", "Trailing PBR")
        if available or not is_output():
            blocks.append('<details><summary>Trailing PBR 밴드</summary>' + trailing + '</details>')
    method = ("표시 기간에 확인한 양수 배수의 최저와 90백분위 사이에 ⅓·중간·⅔ 지점을 두고 소수 첫째 자리로 반올림합니다. "
              "밴드 가격은 배수에 주당 이익 또는 주당 자본을 곱한 값입니다. 관측점 사이의 선은 선형 보간합니다.")
    if family in {"PER", "Trailing PER"}:
        method += " 순이익이 0 이하인 기간은 PER 산출 대상에서 제외합니다."
    if family == "PBR":
        method += (" 선행 PBR의 회색선은 자본 컨센서스 관측점 사이를 보간한 참고선입니다. "
                   "배수 범위는 우선 관측 후 93일 이내 자료로 정하며, 커서에는 당시 종가 기준 실제 배수를 표시합니다.")
    return _panel(f"{company} {family} 밴드", "".join(blocks) + f'<details><summary>산식</summary><p>{method}</p></details>')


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
        for code, data in zip(COMPANIES, company_data, strict=True):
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
                origin = basis.get("label") or basis.get("fundamental_source")
                if key.endswith("_forward"):
                    provider = PROVIDERS.get(code)
                    if origin and "컨센서스" not in origin:
                        origin = f"{origin} 컨센서스"
                    elif not origin and provider and not is_output():
                        origin = f"{provider} 컨센서스"
                source_html = _text(origin or "출처 기록 없음")
                if origin and basis.get("url") and not is_output():
                    source_html = (f'<a href="{_text(basis["url"])}" target="_blank" rel="noreferrer">'
                                   f'{source_html}</a>')
                origin_line = (f'<strong>출처</strong> {source_html} · 관측 {_text(basis["day"])}<br>')
                if not is_output() and basis.get("basis"):
                    origin_line += f'<small>{_text(basis["basis"])}</small><br>'
                calculation = (fraction + f'{formatted(basis["denominator"])} {_text(measure)}'
                               if "denominator" in basis else f'종가 기준 {formatted(value)}배')
                values.append(f'{point_cell({**basis, "value": value})}'
                              f'<small class="fact-meta">종가 {_text(data["quote_day"])} · 대상 {_text(basis["period_end"])}</small>'
                              f'<details><summary>계산 근거</summary>{origin_line}{calculation}</details>')
            else:
                values.append(_badge("unavailable"))
        rows[name + " (배)"] = values
    cells = "".join(f'<tr><th scope="row">{name}</th>' + "".join(
        f'<td class="number">{cell}</td>' for cell in values) + '</tr>' for name, values in rows.items())
    guide = """<details class="valuation-guide"><summary>순이익·장부가치와 12개월 계산 기준</summary><ul>
<li>12M 선행 PER은 보통주 종가 ÷ 익월부터 12개월간의 예상 주당 지배주주 순이익(Earnings)입니다. 연간 전망을 각 회계연도에 속하는 월수로 가중합니다.</li>
<li>12M 선행 PBR은 보통주 종가 ÷ 12개월 뒤 월말 예상 주당 장부가치(Book Value)입니다. 전망이 공표되면 양쪽 결산기 자본총액을 보간해 주식 수로 나눕니다. 다음 거래일부터 새 전망이 나올 때까지 그 BPS로 매일의 종가를 나눕니다. 대상월이 지나면 같은 관측일의 두 연간 자본 전망이 새 12개월 시점을 포함할 때만 다시 가중합니다. 관측일은 유지합니다. 차트에 마우스를 올리면 BPS 관측일을 볼 수 있습니다.</li>
<li>Trailing PBR은 최근 공시된 분기말의 실제 주당 지배주주 자본을 씁니다. 후행 PER은 최근 연속 4개 분기의 실제 순이익 합계 기준입니다.</li>
<li>국내 종목은 지배주주 총액을 보통주와 우선주 발행수 합계로 나눕니다. 마이크론은 USD 순이익과 자본 총액을 자기주식을 뺀 보통주 유통주식 수로 나눕니다. 삼성전자·SK하이닉스의 추정치는 FnGuide, 마이크론의 순이익·자본 추정치는 FactSet이 제공한 총액을 사용합니다.</li>
<li>과거 종가는 해당 거래일 전날까지 공시·관측된 자료와 짝지었습니다. 두 회계연도 전망 중 하나가 없으면 선행값은 비워 둡니다.</li></ul></details>"""
    return _panel("수급·밸류에이션", _table(COMPARE, cells, "수급·밸류에이션") + guide, wide=True)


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
    detail = ('<details><summary>분기 실적·추정치 확인</summary><p>마이크론 회계분기는 마감일이 가장 가까운 달력 분기에 표시합니다.</p>' + _table(COMPARE, rows, "분기 연결 영업이익") + '</details>') if rows else ""
    return _panel("분기 연결 영업이익", chart + detail, "조원 · 마이크론은 회계분기 말 환율", wide=True)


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
            note = (f'<small class="fact-meta source-only"><a href="https://stock.naver.com/domestic/stock/{code}/tradingTrend" '
                    f'rel="noreferrer" target="_blank">Npay 증권</a></small>')
        ownership_refs.append(_panel(title, chart + note, "%", market="코스피" if ytd else ""))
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


def carry_prior_consensus(lines, observations, domain):
    """Create chart-only points between New Year and the first new observation."""
    if not domain:
        return {}
    start, cutoff = map(date.fromisoformat, domain)
    prior_year = str(start.year - 1)
    carried_from = {}
    for name, rows in lines.items():
        prior = max(((d, v) for d, v in rows if d[:4] == prior_year and d < domain[0]), default=None)
        if not prior:
            continue
        first_new = min((d for d, _ in observations.get(name, ()) if d >= domain[0]), default=None)
        days = (cutoff - start).days + 1
        if first_new:
            days = min(days, (date.fromisoformat(first_new) - start).days)
        if days <= 0:
            continue
        vintage, value = prior
        display_days = [(start + timedelta(days=i)).isoformat() for i in range(days)]
        carried_from[name] = dict.fromkeys(display_days, vintage)
        lines[name] = [(day, value) for day in display_days] + [(d, v) for d, v in rows if d >= domain[0]]
    return carried_from


def watch_page(cards, watch, example, investor, layout=()):
    if watch and not example and watch.get("consensus_providers") != PROVIDERS:
        # Old portable files contain anonymous chart pairs. They cannot verify their provider.
        watch = replace_consensus(watch, {})
    quotes = {**cards, **watch.get("quotes", {})}
    fields = (("종목", ""), ("거래일", "date"), ("종가", "number"), ("1D", "number"), ("출처 / 상태", ""))
    symbols = [(code, name, code) for code, name in COMPANIES.items()]
    rows = "".join(_row(quotes, code, name, symbol=ticker) for code, name, ticker in [*symbols, *CLOSE_TABLE_EXTRAS])
    daily = _panel("종가", _table(fields, rows, "당일 종가"), "단위 · KRW / USD / JPY", wide=True)
    companies = [watch.get("companies", {}).get(code, {}) for code in COMPANIES]
    domain, ytd = watch.get("three_years"), watch.get("ytd")
    prices = _panel("일별 종가 추이", plot(watch.get("prices", {}), "일별 종가 추이",
                                        "일별 종가가 필요합니다.", "원", dual_price=True, domain=domain),
                    "좌축은 삼성전자(원) · 하이닉스와 마이크론은 각 주가 범위에 맞춰 표시", wide=True)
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
        annual = series.get("annual_flow_" + key, {})
        if any(annual.values()):
            chart += ('<details><summary>연도별 순매매 대금 · 억원</summary>'
                      + plot(annual, name + " 연도별 순매매 대금", "", "억원", bars=True)
                      + '<small class="fact-meta">올해는 최근 집계일까지 · 원문 반올림 금액</small></details>')
        charts.append(f'<div id="quantity-{key}" data-quantity="{key}"{hidden}>{chart}</div>')
    quantities = _panel("종목별 순매매 대금", f'<div data-investor-module><nav class="watch-filters" '
                        f'aria-label="투자자">{"".join(nav)}</nav>{"".join(charts)}</div>', "억원")
    short_note = "% · 당일 차입공매도 수량 ÷ 전체 거래량 · FnGuide"
    if watch.get("short_volume_published"):
        short_note += " · 거래범위가 다르면 FnGuide 일별 비중 적용"
    references = []
    for key, title, note, reason in (
        ("daily_loan_ratio", "대차잔고비중", "% · 예탁결제원 일별 잔고 ÷ 같은 날 KRX 보통주 상장주식 수 × 100",
         "같은 거래일의 대차잔고 주수와 보통주 상장주식 수가 필요합니다."),
        ("daily_short_volume_ratio", "차입공매도비중", short_note, "일별 차입공매도비중 자료가 없습니다."),
    ):
        lines = {name: rows for name, rows in series.get(key, {}).items() if name != "마이크론"}
        latest = [f"{name} {rows[-1][0]}" for name, rows in lines.items() if rows]
        caption = f'<p class="fact-meta">최근 관측 · {_text(" · ".join(latest))}</p>' if latest else ""
        chart = plot(lines, title, reason, "%", domain=ytd, max_gap_days=10)
        references.append(_panel(title, chart + caption, "% · 일별" if is_output() else note))
    links = " · ".join(f'<a href="https://wcomp.fnguide.com/CompanyInfo/Consensus?cmp_cd={code}" '
                       f'target="_blank" rel="noreferrer">{company}</a>' for code, company in COMPANIES.items() if code != "MU")
    consensus = []
    for year in (2027, 2028):
        title = f"{year}년 연간 영업이익 컨센서스 추이"
        observations = series.get(f"annual_consensus_{year}", {})
        lines = dict(observations)
        fx = watch.get("consensus_fx", {})
        # The stored US series is in billions of USD; all plotted values are KRW trillions.
        lines["마이크론"] = [(day, usd_bn * fx[day][1] / 1000)
                            for day, usd_bn in lines.get("마이크론", []) if day in fx]
        carried_from = carry_prior_consensus(lines, observations, ytd) if year == 2027 else None
        chart = plot(lines, title, f"{year}년 영업이익 전망 이력이 없습니다.", "조원", domain=ytd,
                     consensus_fx=fx, carried_from=carried_from)
        old_key = "card-" + blake2s(f"{year}년 연간 영업이익 추정 이력".encode(), digest_size=6).hexdigest()
        detail = (f'<details class="source-only"><summary>출처·환산 기준</summary>국내 FnGuide · {links} · '
                  '마이크론 <a href="https://markets.businessinsider.com/stocks/mu-stock" target="_blank" rel="noreferrer">FactSet</a>, 8월 결산. 관측일의 한국은행 ECOS 매매기준율을 '
                  '우선하고 같은 날의 연준 H.10으로 보완합니다. 주말은 직전 공표 환율을 씁니다.</details>')
        coverage_note = ""
        if year == 2028 and ytd:
            firsts = {name: next((day for day, _ in lines.get(name, ()) if ytd[0] <= day <= ytd[1]), None)
                      for code, name in COMPANIES.items() if code != "MU"}
            if any(day is not None and (date.fromisoformat(day) - date.fromisoformat(ytd[0])).days > 7
                   for day in firsts.values()):
                dates = " · ".join(f"{name} {day}" for name, day in firsts.items() if day)
                coverage_note = f'<p class="watch-chart-note">2028년 전망 첫 관측 · {_text(dates)}</p>'
        consensus.append(_panel(title, chart + coverage_note + detail, "조원", old_key))
    book_lines = {name: [(d, v) for d, v, _ in book_observations(watch, name)]
                  for name in series.get("pbr_forward", {})}
    ratio_panels = [_panel(name, plot(book_lines if key == "pbr_forward" else series.get(key, {}), name,
                          "거래일 전에 공표되거나 확인된 재무 자료가 필요합니다.", "배",
                          domain=ytd, max_gap_days=10,
                          book_dates=watch.get("book_dates") if key == "pbr_forward" else None), "배")
                          for key, name in (("pbr_forward", "12M 선행 PBR"), ("per_forward", "12M 선행 PER"), ("pbr", "Trailing PBR"))]
    groups = grouped_watch_cards({
        "primary": [daily, prices, company_numbers(companies), earnings_panel(companies, domain)],
        "ratios": ratio_panels,
        "bands": [company_band_panel(watch, name, family) for family in ("PER", "PBR", "Trailing PER") for name in COMPANIES.values()],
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
    forecast_note = ""
    if watch.get("public_view"):
        forecast_note = ('<p class="watch-chart-note">삼성전자·SK하이닉스 선행 밴드는 FnGuide(QuantiWise 포함), 마이크론은 FactSet 전망으로 계산합니다. '
                         '차트의 날짜별 툴팁에서 전망 관측일과 자료 공백을 확인할 수 있습니다.</p>')
    return (f'<div class="watch-wide">{row("primary", "watch-primary")}'
            f'<div>{row("ratios", "watch-bottom ratio-cards")}</div>'
            f'{forecast_note}{row("bands", "watch-bottom band-cards")}<div class="watch-topics">{"".join(topics)}</div>'
            '</div>')
