"""Stills + anchor boxes (2x px, relative to each element screenshot) for the final film.
  python capture/anchors_n9.py OUT_DIR"""
import json, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
OUT = Path(sys.argv[1]); A = {}
JS = """([sel, t]) => { const root = document.querySelector(sel); const rb = root.getBoundingClientRect();
  const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT); let n;
  while ((n = w.nextNode())) { const i = n.textContent.indexOf(t); if (i >= 0) { const r = document.createRange(); r.setStart(n, i); r.setEnd(n, i + t.length);
    const b = r.getBoundingClientRect(); return [b.left - rb.left, b.top - rb.top, b.width, b.height].map(v => Math.round(v * 2)); } } return null; }"""
def shot(pg, name, sel, texts):
    el = pg.query_selector(sel); el.scroll_into_view_if_needed(); pg.wait_for_timeout(900)
    el.screenshot(path=str(OUT / f"{name}.png"), animations="disabled")
    A[name] = {k: pg.evaluate(JS, [sel, t]) for k, t in texts.items()}; print(name, A[name])
with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge"); pg = b.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=2).new_page()
    pg.goto("http://localhost:8080", wait_until="networkidle"); pg.wait_for_timeout(8000)
    pg.evaluate("(r)=>{const s=document.getElementById('runs'); s.value=r; s.dispatchEvent(new Event('change'));}", "run-918f0c7731cb"); pg.wait_for_timeout(14000)
    shot(pg, "n9_night", "#night", {"stitch9": "Edit", "baubleA": "TASK CHECK", "baubleB": "BYSTANDER", "care": "CARE: DO NOT", "approved": "Approved by"})
    shot(pg, "n9_forktree", "#forktree", {"culprit": "Action 9 overwrote", "bis1": "Bisect at Action 1", "bis9": "Bisect at Action 9", "replay": "Replay action 9 on Action 1",
        "rs1": "Darn: restore one file, try 1/2: superseded", "rw1": "Rewind to the start: rejected", "ap1": "Darn: restore one file, try 1/2: applied",
        "applied": "restore file applied on the bench", "sub": "9 lab copies"})
    pg.click("#tab-proof"); pg.wait_for_timeout(2500)
    shot(pg, "n9_compare", "#compare", {"changed": "Workbench changed while", "accepted": "Accepted", "rw": "Rewind to the start"})
    pg.click("#tab-night"); pg.wait_for_timeout(2000)
    pg.evaluate("(r)=>{const s=document.getElementById('runs'); s.value=r; s.dispatchEvent(new Event('change'));}", "run-e069612e543d"); pg.wait_for_timeout(14000)
    shot(pg, "fu_night", "#night", {"stitch9": "Edit crontab", "runid": "run-e069"})
    pg.get_by_text("Edit crontab").first.click(); pg.wait_for_timeout(2000)
    shot(pg, "fu_selected9", "#selected", {"status": '"blocked"', "reason": "Project B uses", "path": ".config/cron/crontab"})
    json.dump(A, open(OUT / "anchors.json", "w"), indent=1); b.close()
