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

for (const figure of document.querySelectorAll("[data-trend]")) {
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
