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
    function saveCardOrder(card) {
        if (document.body.dataset.tab === "watch") {
            const slots = [...board.querySelectorAll("[data-watch-slot]")];
            save(slots.flatMap(slot => ["slot-" + slot.dataset.watchSlot,
                ...[...slot.querySelectorAll("[data-card]")].map(el => el.dataset.card)]));
        } else {
            const grid = document.createElement("div");
            grid.className = "grid arranged-grid " + document.body.dataset.tab + "-arranged";
            grid.append(...cards());
            board.replaceChildren(grid);
            save(cards().map(el => el.dataset.card));
        }
        card.querySelector(".drag-handle")?.focus({preventScroll:true});
        board.dispatchEvent(new Event("cards-reordered"));
    }

    function saveRowOrder(row) {
        const rows = [...row.parentElement.querySelectorAll("tr[data-series]")];
        rows.forEach((item, index) => {
            const market = item.querySelector(".market")?.textContent;
            item.classList.toggle("group-start", Boolean(market && market !== rows[index - 1]?.querySelector(".market")?.textContent));
        });
        const handle = row.querySelector(".row-handle");
        handle.focus({preventScroll:true});
        save(rows.map(item => item.dataset.series), handle.dataset.rowPanel);
    }

    function detailRow(row) {
        const next = row.nextElementSibling;
        return next?.dataset.detailFor === row.dataset.series ? next : null;
    }

    function moveRow(item, target, before) {
        const detail = detailRow(item);
        const anchor = before ? target : (detailRow(target) || target).nextElementSibling;
        if (anchor === item) return;
        target.parentElement.insertBefore(item, anchor);
        if (detail) item.after(detail);
    }

    let drag = null;
    let scrollFrame = 0;
    function clearRowMark() {
        drag.target?.classList.remove("row-drop-before", "row-drop-after");
        drag.target = null;
    }
    function showPosition(hit) {
        const {item, x, y} = drag;
        if (drag.row) {
            const line = hit?.closest("tr");
            const row = line?.dataset.detailFor ? line.previousElementSibling : line?.closest("tr[data-series]");
            clearRowMark();
            if (!row || row === item || row.parentElement !== item.parentElement) return false;
            const rect = row.getBoundingClientRect();
            drag.before = y < rect.top + rect.height / 2;
            row.classList.add(drag.before ? "row-drop-before" : "row-drop-after");
            drag.target = row;
            return true;
        }
        if (hit && drag.preview?.contains(hit)) return true;
        const card = hit?.closest("[data-card]");
        if (!card || card === item || !board.contains(card)) return false;
        if (!drag.preview) {
            drag.preview = document.createElement("div");
            drag.preview.className = "panel drag-preview";
            drag.preview.setAttribute("aria-hidden", "true");
            drag.preview.style.minHeight = item.getBoundingClientRect().height + "px";
            item.classList.add("drag-origin");
        }
        const rect = card.getBoundingClientRect();
        const grid = getComputedStyle(card.parentElement);
        const columns = grid.display === "grid" && grid.gridTemplateColumns.split(" ").length > 1;
        const before = columns ? x < rect.left + rect.width / 2 : y < rect.top + rect.height / 2;
        drag.preview.style.order = getComputedStyle(card).order;
        const next = before ? card : card.nextElementSibling;
        if (drag.preview !== next) card.parentElement.insertBefore(drag.preview, next);
        return true;
    }

    function scheduleScroll() {
        if (!drag?.active || drag.x == null || scrollFrame) return;
        drag.lastFrame = performance.now();
        scrollFrame = requestAnimationFrame(scrollTick);
    }

    // IntersectionObserver reports the part of this frame visible through its host,
    // in the same viewport coordinates as pointer events, even across local ports.
    function observeViewport(state) {
        const probe = document.createElement("span");
        probe.style.cssText = "position:fixed;inset:0;pointer-events:none";
        probe.setAttribute("aria-hidden", "true");
        document.body.append(probe);
        const observer = new IntersectionObserver(([entry]) => {
            if (drag !== state) return;
            state.viewport = entry.intersectionRect;
            scheduleScroll();
        }, {threshold:Array.from({length:101}, (_, i) => i / 100)});
        observer.observe(probe);
        state.stopObserving = () => { observer.disconnect(); probe.remove(); };
    }

    // Use the nearest vertical scrollport that can still move in this direction.
    // The iframe editor's viewport scrolls independently of the dashboard around it.
    function scrollAtEdge(hit, elapsed) {
        const root = document.scrollingElement;
        const visible = drag.viewport || {top:0, bottom:innerHeight, left:0, right:innerWidth};
        if (drag.x < visible.left || drag.x > visible.right) return false;
        for (let el = hit; el; el = el.parentElement) {
            if (el.scrollHeight <= el.clientHeight ||
                (el !== root && !/auto|scroll|overlay/.test(getComputedStyle(el).overflowY))) continue;
            const bounds = el === root ? {top:0, bottom:innerHeight} : el.getBoundingClientRect();
            const top = Math.max(0, visible.top, bounds.top), bottom = Math.min(innerHeight, visible.bottom, bounds.bottom);
            const edge = Math.min(72, (bottom - top) / 4);
            const y = drag.y;
            if (edge <= 0 || y < top || y > bottom) continue;
            const strength = y < top + edge ? -(1 - (y - top) / edge) :
                y > bottom - edge ? 1 - (bottom - y) / edge : 0;
            if (!strength) continue;
            const previous = el.scrollTop;
            el.scrollTop += Math.sign(strength) * Math.ceil(Math.abs(strength) * elapsed * .85);
            if (el.scrollTop !== previous) return true;
        }
        return false;
    }
    function scrollTick(now) {
        scrollFrame = 0;
        if (!drag?.active) return;
        const hit = document.elementFromPoint(drag.x, drag.y);
        const elapsed = Math.min(32, Math.max(1, now - drag.lastFrame));
        drag.lastFrame = now;
        if (hit && scrollAtEdge(hit, elapsed)) {
            showPosition(document.elementFromPoint(drag.x, drag.y));
            scrollFrame = requestAnimationFrame(scrollTick);
        }
    }
    function finish(commit = false) {
        if (!drag) return;
        const {id, item, row, preview, active, target, before} = drag;
        clearRowMark();
        drag.stopObserving?.();
        drag = null;
        cancelAnimationFrame(scrollFrame);
        scrollFrame = 0;
        if (board.hasPointerCapture(id)) board.releasePointerCapture(id);
        item.classList.remove("drag-origin", "row-drag-origin");
        board.classList.remove("drag-active");
        if (active && commit && row && target) {
            moveRow(item, target, before);
            saveRowOrder(item);
        } else if (active && commit && !row && preview) {
            preview.replaceWith(item);
            saveCardOrder(item);
        }
        preview?.remove();
        if (active) board.dispatchEvent(new Event("cards-reordered"));
    }
    board.addEventListener("pointerdown", event => {
        const handle = event.target.closest(".drag-handle, .row-handle");
        if (!handle || drag || !event.isPrimary || event.button !== 0) return;
        event.preventDefault();
        handle.focus({preventScroll:true});
        const row = handle.matches(".row-handle");
        drag = {id:event.pointerId, row, item:handle.closest(row ? "tr" : "[data-card]"),
            startX:event.clientX, startY:event.clientY};
        if (window !== window.parent) observeViewport(drag);
        board.setPointerCapture(event.pointerId);
    });
    document.addEventListener("pointermove", event => {
        if (drag?.id !== event.pointerId) return;
        if (event.pointerType === "mouse" && !event.buttons) {
            finish();
            return;
        }
        drag.x = event.clientX;
        drag.y = event.clientY;
        if (!drag.active) {
            if (Math.hypot(drag.x - drag.startX, drag.y - drag.startY) < 4) return;
            drag.active = true;
            board.classList.add("drag-active");
            if (drag.row) drag.item.classList.add("row-drag-origin");
            else board.querySelectorAll(".packed").forEach(grid => grid.classList.remove("packed"));
        }
        showPosition(document.elementFromPoint(drag.x, drag.y));
        scheduleScroll();
    });
    document.addEventListener("pointerup", event => {
        if (drag?.id !== event.pointerId) return;
        drag.x = event.clientX;
        drag.y = event.clientY;
        finish(drag.active && showPosition(document.elementFromPoint(drag.x, drag.y)));
    });
    document.addEventListener("pointercancel", event => { if (drag?.id === event.pointerId) finish(); });
    board.addEventListener("lostpointercapture", event => {
        if (event.target === board && drag?.id === event.pointerId) finish();
    });
    document.addEventListener("pointerout", event => {
        if (drag?.id === event.pointerId && !event.relatedTarget) {
            drag.x = null;
            cancelAnimationFrame(scrollFrame);
            scrollFrame = 0;
        }
    });
    window.addEventListener("blur", () => finish());
    window.addEventListener("pagehide", () => finish());
    document.addEventListener("keydown", event => {
        if (drag && event.key === "Escape") {
            event.preventDefault();
            finish();
        }
    });
    board.addEventListener("keydown", event => {
        const handle = event.target;
        if (drag || !handle.matches(".row-handle, .drag-handle")) return;
        const row = handle.matches(".row-handle");
        const step = {ArrowLeft:-1, ArrowUp:-1, ArrowRight:1, ArrowDown:1}[event.key];
        if (!step || (row && ["ArrowLeft", "ArrowRight"].includes(event.key))) return;
        event.preventDefault();
        const item = handle.closest(row ? "tr" : "[data-card]");
        const list = row ? [...item.parentElement.querySelectorAll("tr[data-series]")] : cards();
        const target = list[list.indexOf(item) + step];
        if (!target) return;
        if (row) {
            moveRow(item, target, step < 0);
            saveRowOrder(item);
        } else {
            target.parentElement.insertBefore(item, step < 0 ? target : target.nextElementSibling);
            saveCardOrder(item);
        }
        handle.scrollIntoView({block:"nearest", inline:"nearest"});
    });
    document.querySelector("[data-reset-layout]")?.addEventListener("click", async () => {
        if (await save([]) && !notice.textContent.includes("게시 실패")) location.reload();
    });
}
