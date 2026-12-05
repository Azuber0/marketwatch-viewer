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
    picker.addEventListener("change", setMonth);
    for (const button of buttons) button.addEventListener("click", () => {
        picker.selectedIndex += Number(button.dataset.irStep);
        setMonth();
    });
    setMonth();
})();
