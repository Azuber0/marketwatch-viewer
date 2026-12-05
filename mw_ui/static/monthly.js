(() => {
    const calendar = document.querySelector(".ir-calendar");
    if (!calendar) return;
    const picker = calendar.querySelector("select");
    if (!picker) return;
    const buttons = calendar.querySelectorAll("[data-ir-step]");
    function setMonth() {
        for (const section of calendar.querySelectorAll("[data-ir-month]")) {
            section.hidden = section.dataset.irMonth !== picker.value;
        }
        for (const button of buttons) {
            const next = picker.selectedIndex + Number(button.dataset.irStep);
            button.disabled = next < 0 || next >= picker.options.length;
        }
    }
    calendar.addEventListener("click", event => {
        const day = event.target.closest("button[data-ir-day]");
        if (!day) return;
        const stamp = day.dataset.irDay;
        const section = day.closest("[data-ir-month]");
        let first;
        for (const entry of section.querySelectorAll(".ir-agenda li")) {
            const matches = entry.dataset.start <= stamp && stamp <= entry.dataset.end;
            entry.classList.toggle("ir-match", matches);
            if (matches && !first) first = entry;
        }
        if (first) {
            first.focus({preventScroll:true});
            first.scrollIntoView({block:"center"});
        }
    });
    picker.addEventListener("change", setMonth);
    for (const button of buttons) button.addEventListener("click", () => {
        picker.selectedIndex += Number(button.dataset.irStep);
        setMonth();
    });
    setMonth();
})();
