"use strict";

(() => {
    const desk = document.querySelector(".research-desk");
    if (!desk) return;
    const board = desk.querySelector("#card-board");
    const rail = desk.querySelector(".desk-rail");
    const options = rail.querySelector(".desk-options");
    const groups = new Map();
    function add(label, element, count) {
        if (!groups.has(label)) groups.set(label, {elements: [], count: 0});
        const group = groups.get(label);
        group.elements.push(element);
        group.count += count;
    }
    switch (document.body.dataset.tab) {
    case "flows":
        // Counts represent investor rows in the market table. Charts follow their market.
        for (const row of board.querySelectorAll("tr[data-desk-market]")) add(row.dataset.deskMarket, row, 1);
        for (const card of board.querySelectorAll(".panel[data-desk-market]")) add(card.dataset.deskMarket, card, 0);
        break;
    case "watch": {
        const labels = {primary: "종가·실적", ratios: "투자 지표", bands: "밸류에이션 밴드",
                        consensus: "이익 컨센서스", investors: "투자자 수급·보유", loans: "대차·공매도"};
        for (const slot of board.querySelectorAll("[data-watch-slot]")) {
            const count = slot.querySelectorAll(".panel").length;
            if (count) add(labels[slot.dataset.watchSlot], slot, count);
        }
        break;
    }
    default:
        for (const card of board.querySelectorAll(".panel")) {
            add(card.querySelector(".panel-heading h2").textContent, card,
                card.querySelectorAll("tbody tr, .news-row li").length);
        }
    }

    if (!groups.size) return;
    function makeOption(label, count, scope) {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = label;
        button.dataset.scope = scope;
        button.setAttribute("aria-controls", "card-board");
        button.setAttribute("aria-pressed", String(!scope));
        const badge = document.createElement("span");
        badge.textContent = String(count);
        button.append(badge);
        options.append(button);
    }
    makeOption("전체", Array.from(groups.values()).reduce((sum, group) => sum + group.count, 0), "");
    for (const [label, group] of groups) makeOption(label, group.count, label);
    rail.hidden = false;
    options.addEventListener("click", event => {
        const button = event.target.closest("button[data-scope]");
        if (!button) return;
        const scope = button.dataset.scope;
        rail.querySelector("summary").textContent = scope ? "표시 범위 · " + scope : "표시 범위";
        for (const [label, group] of groups) {
            for (const el of group.elements) el.toggleAttribute("data-desk-excluded", Boolean(scope && scope !== label));
        }
        for (const option of options.children) option.setAttribute("aria-pressed", String(option === button));
        board.dispatchEvent(new Event("cards-reordered"));
    });
})();
