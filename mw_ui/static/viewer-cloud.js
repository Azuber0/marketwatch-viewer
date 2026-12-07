(() => {
    // Community Cloud renders the hosting badge in the same-origin parent page.
    let host;
    try {
        if (window.frameElement?.title !== "streamlitApp") return;
        host = window.parent.document;
    } catch {
        return;
    }
    if (!host.getElementById("marketwatch-cloud-badge-style")) {
        const style = host.createElement("style");
        style.id = "marketwatch-cloud-badge-style";
        style.textContent = 'a[href="https://streamlit.io/cloud"][class*="_viewerBadge_"] { display: none !important; }';
        host.head.append(style);
    }

    // Cloud sends toolbar actions asynchronously. Match the Fork label only.
    const toolbar = document.querySelector('[data-testid="stToolbar"]');
    if (!toolbar || toolbar.dataset.marketwatchCloudChrome) return;
    toolbar.dataset.marketwatchCloudChrome = "active";
    const style = document.createElement("style");
    style.textContent = '[data-marketwatch-fork] { display: none !important; }';
    toolbar.append(style);
    const hideFork = () => {
        toolbar.querySelectorAll('[data-testid="stToolbarActionButton"]').forEach(action => {
            const label = action.querySelector('[data-testid="stToolbarActionButtonLabel"]');
            action.toggleAttribute("data-marketwatch-fork", label?.textContent.trim() === "Fork");
        });
    };
    const observer = new MutationObserver(hideFork);
    observer.observe(toolbar, {childList: true, characterData: true, subtree: true});
    hideFork();
})();
