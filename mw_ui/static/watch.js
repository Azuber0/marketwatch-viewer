"use strict";

for (const module of document.querySelectorAll("[data-investor-module]")) {
    const links = module.querySelectorAll("[data-investor]");
    const charts = module.querySelectorAll("[data-quantity]");
    module.addEventListener("click", (event) => {
        const link = event.target.closest("[data-investor]");
        if (!link || event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) {
            return;
        }
        event.preventDefault();
        for (const choice of links) {
            if (choice === link) {
                choice.setAttribute("aria-current", "true");
            } else {
                choice.removeAttribute("aria-current");
            }
        }
        for (const chart of charts) {
            chart.hidden = chart.dataset.quantity !== link.dataset.investor;
        }
        if (document.body.dataset.embedded !== "1") window.history.replaceState(null, "", link.href);
    });
}

document.addEventListener("click", (event) => {
    const row = event.target.closest("tr.chart-row");
    if (!row || event.button !== 0 || event.target.closest("a, button") || window.getSelection()?.toString()) return;
    row.querySelector(".chart-link")?.click();
});

function bindTrend(figure) {
    const samples = JSON.parse(figure.dataset.trend);
    const svg = figure.querySelector("svg");
    const cursor = figure.querySelector(".trend-cursor");
    const dots = figure.querySelector(".hover-points");
    const tooltip = figure.querySelector(".trend-tooltip");
    let selected = samples.length - 1;

    function show(index) {
        if (index === selected && !tooltip.hidden) return;
        selected = index;
        const [day, x, values, points] = samples[index];
        dots.replaceChildren(...points.map(([style, cx, cy]) => {
            const dot = document.createElementNS("http://www.w3.org/2000/svg", "circle");
            dot.setAttribute("class", style);
            dot.setAttribute("r", "3.7");
            dot.setAttribute("cx", cx);
            dot.setAttribute("cy", cy);
            return dot;
        }));
        const date = document.createElement("strong");
        date.textContent = day;
        tooltip.replaceChildren(date, ...values.map((value) => {
            const line = document.createElement("span");
            line.textContent = value;
            return line;
        }));
        tooltip.classList.toggle("on-left", x > svg.viewBox.baseVal.width / 2);
        tooltip.hidden = false;
        cursor.setAttribute("x1", x);
        cursor.setAttribute("x2", x);
        cursor.setAttribute("visibility", "visible");
    }

    function hide() {
        tooltip.hidden = true;
        dots.replaceChildren();
        cursor.setAttribute("visibility", "hidden");
    }

    function track(event) {
        const matrix = svg.getScreenCTM();
        if (!matrix) return;
        const x = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse()).x;
        const index = samples.reduce((best, sample, i) =>
            Math.abs(sample[1] - x) < Math.abs(samples[best][1] - x) ? i : best, 0);
        show(index);
    }

    svg.addEventListener("pointermove", track);
    svg.addEventListener("click", track);
    svg.addEventListener("pointerleave", () => {
        if (document.activeElement !== svg) hide();
    });
    svg.addEventListener("focus", () => show(selected));
    svg.addEventListener("blur", hide);
    svg.addEventListener("keydown", (event) => {
        if (event.key === "Escape") {
            hide();
            return;
        }
        const step = {ArrowLeft: -1, ArrowRight: 1}[event.key];
        if (!step) return;
        event.preventDefault();
        show(Math.min(samples.length - 1, Math.max(0, selected + step)));
    });
}

for (const figure of document.querySelectorAll("[data-trend]")) bindTrend(figure);

function renderBand(target, data, view) {
    if (!view.levels) {
        target.innerHTML = data.empty;
        return;
    }

    const left = 38, right = 365, top = 21, bottom = 179;
    const dayNumber = day => Date.parse(day) / 86400000;
    const start = dayNumber(view.start), span = dayNumber(data.end) - start;
    const x = day => span ? left + (day - start) * (right - left) / span : (left + right) / 2;
    const low = view.ticks[0], high = view.ticks.at(-1);
    const y = value => bottom - (value - low) / (high - low) * (bottom - top);
    const ticks = new Intl.NumberFormat("en-US", {maximumFractionDigits: 6});
    const multiplier = new Intl.NumberFormat("en-US", {minimumFractionDigits: 2, maximumFractionDigits: 2});
    const elements = [`<text x="33" y="9" text-anchor="end">${data.unit}</text>`];
    for (const tick of view.ticks) {
        elements.push(`<path d="M${left} ${y(tick)}H${right}" class="trend-grid"/>
            <text x="33" y="${y(tick) + 3}" text-anchor="end">${ticks.format(data.unit === "만원" ? tick / 10000 : tick)}</text>`);
    }
    for (const [day, label] of view.labels) {
        const anchor = day === view.start ? "start" : day === data.end ? "end" : "middle";
        elements.push(`<text x="${x(dayNumber(day))}" y="${bottom + 18}" text-anchor="${anchor}">${label}</text>`);
    }

    const rows = data.rows.filter(([day]) => day >= view.start)
        .map(([day, close, ratio, basis, split, observed, source, state]) =>
            ({day, close, ratio, basis, split, observed, source, state, time: dayNumber(day)}));
    const gapLabels = {missing: "전망 자료 없음", nonpositive_eps: "예상 EPS 0 이하"};
    const gaps = new Set();
    for (let i = 0; i < rows.length; i++) {
        const row = rows[i];
        if (!Object.hasOwn(gapLabels, row.state)) continue;
        gaps.add(row.state);
        const first = rows[i - 1] ? x((rows[i - 1].time + row.time) / 2) : left;
        while (rows[i + 1]?.state === row.state) i++;
        const end = rows[i + 1] ? x((rows[i].time + rows[i + 1].time) / 2) : right;
        elements.push(`<rect class="band-gap ${row.state}" x="${first}" y="${bottom - 4}" width="${end - first}" height="4"/>`);
    }
    function path(rows, value, style, guide) {
        const segments = [[]];
        let previous;
        for (const row of rows) {
            if (previous && (row.time - previous.time > 31 || (guide && row.split))) segments.push([]);
            segments.at(-1).push([x(row.time), y(value(row))]);
            previous = row;
        }
        const parts = segments.map(segment => {
            const [cx, cy] = segment.at(-1);
            if (segment.length === 1) return `<circle cx="${cx}" cy="${cy}" r="1.8"/>`;
            const points = segment.map(([px, py]) => `${px.toFixed(2)},${py.toFixed(2)}`).join(" ");
            const halo = guide ? "" : `<polyline class="price-halo" points="${points}"/>`;
            return halo + `<polyline points="${points}"/>`;
        });
        elements.push(`<g class="${style}">${parts.join("")}</g>`);
    }
    const guides = rows.filter(row => row.basis !== null);
    const last = guides.at(-1);
    const distinct = new Map(view.levels.map((level, index) => [level, index]));
    const labels = [];
    for (const [level, index] of distinct) {
        const style = "series-band-" + index;
        path(guides, row => row.basis * level, style, true);
        const mark = y(last.basis * level);
        labels.push({level, style, mark});
    }
    path(rows, row => row.close, data.style, false);
    labels.sort((a, b) => a.mark - b.mark);
    let labelY = top - 18;
    const endX = last ? x(last.time) : right;
    for (const [index, label] of labels.entries()) {
        labelY = Math.min(Math.max(label.mark, labelY + 18), bottom - 18 * (labels.length - index - 1));
        elements.push(`<path class="band-leader ${label.style}" d="M${endX} ${label.mark} L${endX + 7} ${labelY}"/>
            <text class="band-label" x="${endX + 9}" y="${labelY + 3.5}">${label.level.toFixed(1)}배</text>`);
    }
    target.innerHTML = `<figure class="trend band-plot"><svg viewBox="0 0 420 204" tabindex="0" role="img">
        ${elements.join("")}<line class="trend-cursor" y1="${top}" y2="${bottom}" visibility="hidden"/>
        <g class="hover-points" aria-hidden="true"></g></svg><output class="trend-tooltip" hidden></output>
        <figcaption><span class="${data.style}"><i aria-hidden="true"></i>종가</span>${[...gaps].map(state =>
            `<span class="band-gap-label ${state}"><i aria-hidden="true"></i>${gapLabels[state]}</span>`).join("")}</figcaption></figure>`;
    const figure = target.querySelector("figure");
    figure.querySelector("svg").setAttribute("aria-label", data.title);
    figure.dataset.trend = JSON.stringify(rows.map(row => {
        const px = x(row.time), py = y(row.close);
        let value = gapLabels[row.state] ?? (row.ratio === null ? "종가 기준 배수 미확보"
            : `종가 기준 ${multiplier.format(row.ratio).replace(/\.00$/, "")}배`);
        if (row.observed) value += ` · 전망 관측일 ${row.observed} · ${row.source}`;
        return [row.day, px, [value], [[data.style, px, py]]];
    }));
    bindTrend(figure);
}

for (const band of document.querySelectorAll("[data-band-range]")) {
    const slider = band.querySelector("input");
    const label = band.querySelector(".band-period output");
    const target = band.querySelector("[data-band-chart]");
    let data, frame;
    slider.addEventListener("input", () => {
        data ??= JSON.parse(band.querySelector('script[type="application/json"]').textContent);
        const view = data.windows[slider.valueAsNumber];
        label.value = view.label;
        slider.setAttribute("aria-valuetext", view.label);
        cancelAnimationFrame(frame);
        frame = requestAnimationFrame(() => {
            renderBand(target, data, view);
            document.getElementById("card-board")?.dispatchEvent(new Event("cards-reordered"));
        });
    });
}

const sectorTip = document.createElement("div");
sectorTip.className = "sector-popup";
sectorTip.setAttribute("role", "tooltip");
sectorTip.hidden = true;
document.body.append(sectorTip);
let activeSector;
function positionSectorTip() {
    if (!activeSector || sectorTip.hidden) return;
    const box = activeSector.getBoundingClientRect();
    const w = sectorTip.offsetWidth, h = sectorTip.offsetHeight;
    sectorTip.style.left = Math.max(6, Math.min(box.left, innerWidth - w - 6)) + "px";
    sectorTip.style.top = (box.bottom + h + 6 < innerHeight ? box.bottom + 4 : Math.max(4, box.top - h - 4)) + "px";
}
for (const trigger of document.querySelectorAll("[data-sector-tip]")) {
    function show() {
        activeSector = trigger;
        sectorTip.textContent = trigger.dataset.sectorTip;
        sectorTip.hidden = false;
        positionSectorTip();
    }
    trigger.addEventListener("mouseenter", show);
    trigger.addEventListener("focus", show);
    for (const event of ["mouseleave", "blur"])
        trigger.addEventListener(event, () => {if (activeSector === trigger) sectorTip.hidden = true;});
}
window.addEventListener("scroll", positionSectorTip, true);
window.addEventListener("resize", positionSectorTip);
document.addEventListener("keydown", e => {if (e.key === "Escape") sectorTip.hidden = true;});
