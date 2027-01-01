"""GitHub capture of round 6's follow-up paragraph (Pinecone 0.5076, Box guard active, exact-path block).
  python capture/gh_followup.py OUT_DIR"""
import json, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
OUT = Path(sys.argv[1]); URL = "https://github.com/ayushagarwalhere/last-good-machine/blob/main/docs/rounds/real-round-2027-01-01-nye.md"
JS = """([t, clip]) => { const w = document.createTreeWalker(document.querySelector('article'), NodeFilter.SHOW_TEXT); let n;
  while ((n = w.nextNode())) { const i = n.textContent.indexOf(t); if (i >= 0) { const r = document.createRange(); r.setStart(n, i); r.setEnd(n, i + t.length);
    const b = r.getBoundingClientRect(); return [b.left + scrollX - clip.x, b.top + scrollY - clip.y, b.width, b.height].map(v => Math.round(v * 2)); } } return null; }"""
with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge"); pg = b.new_context(viewport={"width": 1400, "height": 1000}, device_scale_factor=2, color_scheme="light").new_page()
    pg.goto(URL, wait_until="domcontentloaded", timeout=90000); pg.wait_for_timeout(6000)
    y = pg.evaluate("""() => { const w = document.createTreeWalker(document.querySelector('article'), NodeFilter.SHOW_TEXT); let n;
      while ((n = w.nextNode())) if (n.textContent.includes('Follow-up session')) { const r = document.createRange(); r.selectNodeContents(n); return r.getBoundingClientRect().top + scrollY; } return null; }""")
    art = pg.query_selector("article").bounding_box(); sy = pg.evaluate("scrollY")
    clip = {"x": art["x"] - 24, "y": y - 40, "width": art["width"] + 48, "height": 520}
    pg.screenshot(path=str(OUT / "gh_followup.png"), clip=clip, full_page=True)
    A = {k: pg.evaluate(JS, [t, clip]) for k, t in {"score": "0.5076", "active": "guard `active`", "guard_active": "active", "blocked": "blocked", "notpine": "not Pinecone", "exact": "exact-path guard"}.items()}
    print(A); json.dump(A, open(OUT / "gh_followup.json", "w")); b.close()
