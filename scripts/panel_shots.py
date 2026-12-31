"""Screenshots of the desk's "why it matched" panel, the Deepgram heard chips and the Box refusal card.

    python scripts/panel_shots.py INPUT.json OUT_DIR

INPUT.json holds {"search": <a search result>, "voice": <a voice result>, "refusal": <a refusal card>}
copied from committed live evidence (the caller names the source in OUT_DIR/README.md). The page is
the replay desk; the three results are handed to the same showResult() the live desk uses.
"""

import functools
import http.server
import json
import socketserver
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

WEB = Path(__file__).resolve().parent.parent / "lgm" / "web"
data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
OUT = Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(WEB))
handler.log_message = lambda *a: None
srv = socketserver.TCPServer(("127.0.0.1", 0), handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_address[1]}/index.html?replay"
errors = []
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge")
    for width, height in ((1366, 900), (390, 844)):
        ctx = browser.new_context(viewport={"width": width, "height": height}, reduced_motion="reduce")
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url, timeout=30000)
        page.wait_for_timeout(2500)
        for tab, op, sel in (
            ("memory", "search", "#search-results"),
            ("briefing", "voice", "#heard"),
            ("memory", "box_refusal", "#box-refusal"),
        ):
            key = {"search": "search", "voice": "voice", "box_refusal": "refusal"}[op]
            if key not in data:
                continue
            page.evaluate(
                "([tab, op, r]) => { go(tab); showResult(op, r); }", [tab, op, data[key]]
            )
            page.wait_for_timeout(400)
            page.locator(sel).screenshot(path=str(OUT / f"{key}-{width}.png"), timeout=15000)
        ctx.close()
srv.shutdown()
print("errors:", errors)
