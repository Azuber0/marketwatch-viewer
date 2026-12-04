import re
from pathlib import Path


def inline_assets(page):
    assets = Path(__file__).with_name("static")
    def style(tag):
        return "<style>" + (assets / tag[1]).read_text(encoding="utf-8") + "</style>"
    page = re.sub(r'<link rel="stylesheet" href="/static/([\w.-]+)">', style, page)
    scripts = re.findall(r'<script src="/static/([\w.-]+)" defer></script>', page)
    page = re.sub(r'\s*<script src="/static/[\w.-]+" defer></script>', "", page)
    script = "\n".join((assets / name).read_text(encoding="utf-8") for name in scripts)
    return page.replace("</body>", f"<script>{script}</script></body>")
