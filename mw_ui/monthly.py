"""월간 반도체 IR 일정. 오프라인 열람기와 인쇄에서도 같은 달을 표시한다."""
from calendar import Calendar
from datetime import date
from html import escape
from urllib.parse import urlsplit


def offset_month(first, offset):
    year, month = divmod(first.year * 12 + first.month - 1 + offset, 12)
    return date(year, month + 1, 1)


def original(label, url):
    try:
        host = urlsplit(url).hostname or ""
        if not url.startswith("https://") or not any(host == d or host.endswith("." + d)
                for d in ("samsung.com", "tsmc.com", "micron.com")):
            return ""
    except ValueError:
        return ""
    return f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">{label}</a>'


def month_body(month, events, as_of, paper):
    key = month.isoformat()[:7]
    next_month = offset_month(month, 1).isoformat()
    rows = [e for e in events if e["start"] < next_month and e["end"] >= month.isoformat()]
    agenda = []
    for e in rows:
        day = e["start"][5:].replace("-", ".")
        if e["end"] != e["start"]:
            day += "–" + e["end"][5:].replace("-", ".")
        timing = (e["time"] + " " + e["zone"]) if e["time"] else (
            "시각 미공표" if e["zone"] == "KST" else e["zone"] + " 날짜")
        links = original("발표 자료", e["result"]) if e.get("result") else ""
        if e["url"] != e.get("result"):
            links = original("공식 일정", e["url"]) + links
        dates = f' data-start="{escape(e["start"])}" data-end="{escape(e["end"])}" tabindex="-1"' if not paper else ""
        agenda.append(f'<li{dates}><div><b>{escape(day)}</b><small>{escape(timing)}</small></div>'
                      f'<div><strong>{escape(e["company"])}</strong> {escape(e["title"])}</div><div>{links}</div></li>')
    grid = ""
    if not paper:
        cells = [f'<span class="ir-weekday">{d}</span>' for d in "월화수목금토일"]
        for d in Calendar().itermonthdates(month.year, month.month):
            if d.month != month.month:
                cells.append('<div class="ir-out"></div>')
                continue
            stamp = d.isoformat()
            names = dict.fromkeys(e["company"] for e in rows if e["start"] <= stamp <= e["end"])
            tags = "".join(f'<small>{escape(name)}</small>' for name in names)
            current = ' aria-current="date"' if stamp == as_of else ''
            content = f'<time datetime="{stamp}">{d.day}</time>{tags}'
            if names:
                label = f'{d.month}월 {d.day}일 {", ".join(names)} 일정 보기'
                cells.append(f'<button type="button" class="ir-day" data-ir-day="{stamp}"{current} '
                             f'aria-label="{escape(label, quote=True)}">{content}</button>')
            else:
                cells.append(f'<div class="ir-day"{current}>{content}</div>')
        grid = '<div class="ir-grid" role="group" aria-label="월간 달력">' + "".join(cells) + '</div>'
    heading = f'{month.year}년 {month.month}월'
    listing = ('<ol class="ir-agenda">' + "".join(agenda) + '</ol>') if agenda else '<p class="ir-empty">이 달에 확인된 반도체 IR 일정이 없습니다.</p>'
    hidden = "" if key == as_of[:7] else " hidden"
    return f'<section data-ir-month="{key}"{hidden}><h2>{heading}</h2>{grid}{listing}</section>'


def monthly_page(events, as_of, paper=False):
    current = date.fromisoformat(as_of).replace(day=1)
    months = [current]
    if not paper:
        months = [offset_month(current, n) for n in range(-12, 13)]
        months.extend(date.fromisoformat(e["start"]).replace(day=1) for e in events)
        months = sorted(set(months))
    options = "".join(f'<option value="{m:%Y-%m}"{" selected" if m == current else ""}>{m.year}년 {m.month}월</option>' for m in months)
    control = "" if paper else (f'<div class="ir-controls"><button data-ir-step="-1" aria-label="이전 달">‹</button>'
                                f'<select aria-label="표시 월">{options}</select><button data-ir-step="1" aria-label="다음 달">›</button></div>')
    return '<article class="ir-calendar">' + control + "".join(month_body(m, events, as_of, paper) for m in months) + '</article>'
