"use strict";

document.querySelector("[data-print]")?.addEventListener("click", () => window.print());
const board = document.getElementById("card-board");
const csrf = document.body.dataset.csrf;
const layoutKey = "marketwatch-layout-" + document.body.dataset.example + "-" + document.body.dataset.tab;
if (document.body.matches(".output-page") && document.body.dataset.embedded === "0") {
    window.addEventListener("storage", event => {
        if (event.key === layoutKey) location.reload();
    });
}
// Measure the cards at their actual column width. Keep DOM and keyboard order
// intact while letting each column stack independently between its outer edges.
function packGrid(grid) {
    grid.classList.remove("packed");
    const cards = [...grid.children].filter(card => !card.hasAttribute("data-desk-excluded"));
    const style = getComputedStyle(grid);
    const columns = style.gridTemplateColumns.split(" ").length;
    // A manually arranged grid follows its saved row order, independent of editor-only content.
    if (grid.matches(".watch-primary, .sector-grid, .ratio-cards, .band-cards, .daily-grid, .arranged-grid, .topic-cards") || board.classList.contains("drag-active") || columns < 2 || cards.length <= columns || !cards.every(card => card.matches(".panel"))) return;
    const gap = parseFloat(style.rowGap);
    grid.classList.add("measuring");
    const heights = cards.map(card => Math.ceil(card.getBoundingClientRect().height));
    grid.classList.remove("measuring");
    const bottoms = Array(columns).fill(0);
    const last = Array(columns);
    const positions = cards.map((card, i) => {
        const col = bottoms.indexOf(Math.min(...bottoms));
        const top = bottoms[col];
        const position = {col, top, bottom: top + heights[i]};
        bottoms[col] = position.bottom + gap;
        last[col] = position;
        return position;
    });
    const edge = Math.max(...bottoms) - gap;
    last.forEach(position => { position.bottom = edge; });
    const edges = [...new Set(positions.flatMap(p => [p.top, p.bottom]))].sort((a,b) => a-b);
    const lines = new Map(edges.map((value, index) => [value, index + 1]));
    grid.style.setProperty("--card-rows", edges.slice(1).map((value, i) => (value - edges[i]) + "px").join(" "));
    cards.forEach((card, i) => {
        const p = positions[i];
        card.style.setProperty("--card-column", p.col + 1);
        card.style.setProperty("--card-row", lines.get(p.top) + " / " + lines.get(p.bottom));
    });
    grid.classList.add("packed");
}

if (board) {
    let frame = 0;
    function schedule() {
        if (frame) return;
        frame = requestAnimationFrame(() => {
            frame = 0;
            board.querySelectorAll(".grid").forEach(packGrid);
        });
    }
    let boardWidth;
    new ResizeObserver(([entry]) => {
        if (entry.contentRect.width !== boardWidth) {
            boardWidth = entry.contentRect.width;
            schedule();
        }
    }).observe(board);
    board.addEventListener("toggle", schedule, true);
    board.addEventListener("click", event => { if (event.target.closest("[data-investor]")) schedule(); });
    board.addEventListener("cards-reordered", schedule);
    window.addEventListener("resize", schedule);
    window.addEventListener("afterprint", schedule);
    document.fonts.ready.then(schedule);
    schedule();
}
if (board && csrf) {
    const notice = document.querySelector("[data-layout-status]");
    let moving;
    let saving = Promise.resolve();
    function cards() {
        return [...board.querySelectorAll("[data-card]")];
    }
    function save(order, rows) {
        notice.textContent = "저장 중";
        const params = new URLSearchParams({csrf, tab: document.body.dataset.tab});
        if (rows) params.set("rows", rows);
        order.forEach(key => params.append("card", key));
        const url = document.body.dataset.example === "1" ? "/layout?mode=example" : "/layout";
        saving = saving.then(async () => {
            const result = await fetch(url, {method: "POST", body: params});
            if (!result.ok) throw Error(String(result.status));
            const {publication} = await result.json();
            try { localStorage.setItem(layoutKey, crypto.randomUUID()); } catch { /* Storage can be disabled. */ }
            notice.textContent = ["배치 저장됨", publication].filter(Boolean).join(" · ");
            return true;
        }).catch(() => { notice.textContent = "배치 저장 실패. 새로고침해 저장된 배치를 확인하세요."; });
        return saving;
    }
    board.addEventListener("click", event => {
        const button = event.target.closest("[data-step]");
        if (!button) return;
        const row = button.closest("tr");
        const step = Number(button.dataset.step);
        const target = step < 0 ? row.previousElementSibling : row.nextElementSibling;
        if (!target) return;
        const body = row.parentElement;
        body.insertBefore(row, step < 0 ? target : target.nextElementSibling);
        for (const item of body.rows) {
            const market = item.querySelector(".market")?.textContent;
            item.classList.toggle("group-start", Boolean(market && market !== item.previousElementSibling?.querySelector(".market")?.textContent));
        }
        button.focus();
        save([...body.rows].map(item => item.dataset.series), button.closest("[data-row-panel]").dataset.rowPanel);
    });
    function move(card, target) {
        if (!card || !target || target === card) return;
        const ordered = cards();
        const old = ordered.indexOf(card), dest = ordered.indexOf(target);
        ordered.splice(old, 1);
        ordered.splice(dest, 0, card);
        if (document.body.dataset.tab === "watch") {
            const group = target.parentElement;
            group.insertBefore(card, old < dest ? target.nextElementSibling : target);
            board.dispatchEvent(new Event("cards-reordered"));
            card.querySelector(".drag-handle")?.focus();
            save([...board.querySelectorAll("[data-watch-slot]")].flatMap(slot =>
                ["slot-" + slot.dataset.watchSlot, ...[...slot.querySelectorAll("[data-card]")].map(el => el.dataset.card)]));
            return;
        } else {
            const grid = document.createElement("div");
            grid.className = "grid arranged-grid " + document.body.dataset.tab + "-arranged";
            grid.append(...ordered);
            board.replaceChildren(grid);
        }
        board.dispatchEvent(new Event("cards-reordered"));
        card.querySelector(".drag-handle")?.focus();
        save(ordered.map(el => el.dataset.card));
    }
    board.addEventListener("dragstart", event => {
        if (!event.target.closest(".drag-handle")) return;
        moving = event.target.closest("[data-card]");
        event.dataTransfer.effectAllowed = "move";
        event.dataTransfer.setData("text/plain", moving.dataset.card);
    });
    let preview;
    board.addEventListener("dragover", event => {
        if (!moving) return;
        const target = event.target.closest("[data-card]");
        if ((!target || target === moving) && !preview?.contains(event.target)) return;
        event.preventDefault();
        event.dataTransfer.dropEffect = "move";
        if (!target || target === moving) return;
        if (!preview) {
            preview = document.createElement("div");
            preview.className = "panel drag-preview";
            preview.setAttribute("aria-hidden", "true");
            preview.style.minHeight = moving.getBoundingClientRect().height + "px";
            board.classList.add("drag-active");
            board.querySelectorAll(".packed").forEach(grid => grid.classList.remove("packed"));
            moving.classList.add("drag-origin");
        }
        const r = target.getBoundingClientRect();
        const grid = getComputedStyle(target.parentElement);
        const horizontal = grid.display === "grid" && grid.gridTemplateColumns.split(" ").length > 1;
        const before = horizontal ? event.clientX < r.left + r.width / 2 : event.clientY < r.top + r.height / 2;
        const next = before ? target : target.nextElementSibling;
        if (next !== preview) target.parentElement.insertBefore(preview, next);
    });
    function clearDrag() {
        moving?.classList.remove("drag-origin");
        board.classList.remove("drag-active");
        preview?.remove();
        preview = moving = null;
        board.dispatchEvent(new Event("cards-reordered"));
    }
    board.addEventListener("drop", event => {
        if (!moving || !preview) return;
        event.preventDefault();
        const card = moving;
        preview.replaceWith(card);
        clearDrag();
        if (document.body.dataset.tab === "watch") {
            save([...board.querySelectorAll("[data-watch-slot]")].flatMap(slot =>
                ["slot-" + slot.dataset.watchSlot, ...[...slot.querySelectorAll("[data-card]")].map(el => el.dataset.card)]));
        } else {
            const ordered = cards(), grid = document.createElement("div");
            grid.className = "grid arranged-grid " + document.body.dataset.tab + "-arranged";
            grid.append(...ordered);
            board.replaceChildren(grid);
            save(ordered.map(el => el.dataset.card));
        }
        card.querySelector(".drag-handle")?.focus();
        board.dispatchEvent(new Event("cards-reordered"));
    });
    board.addEventListener("dragend", clearDrag);
    board.addEventListener("keydown", event => {
        if (!event.target.matches(".drag-handle")) return;
        const step = {ArrowLeft:-1, ArrowUp:-1, ArrowRight:1, ArrowDown:1}[event.key];
        if (!step) return;
        event.preventDefault();
        const list = cards(), card = event.target.closest("[data-card]");
        move(card, list[list.indexOf(card) + step]);
    });
    document.querySelector("[data-reset-layout]")?.addEventListener("click", async () => {
        if (await save([]) && !notice.textContent.includes("게시 실패")) location.reload();
    });
}
