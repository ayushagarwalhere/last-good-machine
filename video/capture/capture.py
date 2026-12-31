"""Capture the real desk and the repo pages for the film (Playwright Python + Edge).

  timeout 600 python capture.py OUT_DIR [video|stills|all]

video : CDP screencast of the live desk (night tab plays the real receipt run-045f5124f4b9), 2x pixels,
        assembled to 30 fps CFR H.264 with ffmpeg.
stills: 2x screenshots of desk panels and GitHub pages, plus anchors.json = bounding boxes (in screenshot
        pixels) of the exact lines the narration names, so the film camera zooms to real positions.
Never clicks operator actions; only public tabs and the replay buttons.
"""
import base64, json, os, subprocess, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

DESK = "https://lgm-controller-main-caqil.sprites.app"
GH = "https://github.com/ayushagarwalhere/last-good-machine/blob/main/"
OUT = Path(sys.argv[1]).resolve(); OUT.mkdir(parents=True, exist_ok=True)
MODE = sys.argv[2] if len(sys.argv) > 2 else "all"
DPR = 2
anchors = json.loads((OUT / "anchors.json").read_text()) if (OUT / "anchors.json").exists() else {}

def boxes(pg, shot, el_sel, texts, clip=None):
    """Bounding boxes of the smallest elements containing each text, relative to the screenshot."""
    res = {}
    for key, t in texts.items():
        b = pg.evaluate("""([sel, t]) => {
          const root = document.querySelector(sel) || document.body;
          const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
          let n; while ((n = w.nextNode())) { const i = n.textContent.indexOf(t); if (i >= 0) {
            const r = document.createRange(); r.setStart(n, i); r.setEnd(n, i + t.length);
            const b = r.getBoundingClientRect(); return [b.left + scrollX, b.top + scrollY, b.width, b.height]; } }
          return null; }""", [el_sel, t])
        if b is None: print("  anchor not found:", shot, key); continue
        ox, oy = (clip["x"], clip["y"]) if clip else (0, 0)
        res[key] = [round((b[0] - ox) * DPR), round((b[1] - oy) * DPR), round(b[2] * DPR), round(b[3] * DPR)]
    anchors[shot] = res

def el_shot(pg, name, sel, texts):
    el = pg.query_selector(sel); el.scroll_into_view_if_needed(); time.sleep(0.6)
    bb = el.bounding_box(); sx, sy = pg.evaluate("[scrollX, scrollY]")
    clip = {"x": bb["x"] + sx, "y": bb["y"] + sy, "width": bb["width"], "height": bb["height"]}
    el.screenshot(path=str(OUT / f"{name}.png"), timeout=60000, animations="disabled")
    boxes(pg, name, "body", texts, clip)
    print("still", name, round(bb["width"]), "x", round(bb["height"]))

def screencast(pg, name, actions):
    cdp = pg.context.new_cdp_session(pg); frames = []
    cdp.on("Page.screencastFrame", lambda f: (frames.append((f["metadata"]["timestamp"], f["data"])),
                                              cdp.send("Page.screencastFrameAck", {"sessionId": f["sessionId"]})))
    cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 92, "everyNthFrame": 1})
    t0 = time.time(); log = []
    for a in actions:
        if a[0] == "hold": pg.wait_for_timeout(int(a[1] * 1000))
        elif a[0] == "click": log.append([round(time.time() - t0, 2), "click", a[1]]); pg.click(a[1])
        elif a[0] == "scroll": pg.evaluate(f"document.querySelector('{a[1]}').scrollIntoView({{block:'start'}})")
        elif a[0] == "goto": pg.goto(a[1], wait_until="domcontentloaded", timeout=60000)
    cdp.send("Page.stopScreencast"); time.sleep(0.3)
    d = OUT / f"{name}_frames"; d.mkdir(exist_ok=True); lst = []
    for i, (ts, data) in enumerate(frames):
        p = d / f"{i:05d}.jpg"; p.write_bytes(base64.b64decode(data))
        dur = (frames[i + 1][0] - ts) if i + 1 < len(frames) else 0.5
        lst.append(f"file '{p.as_posix()}'\nduration {max(dur, 0.001):.4f}")
    (d / "list.txt").write_text("\n".join(lst) + f"\nfile '{(d / f'{len(frames)-1:05d}.jpg').as_posix()}'\n")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(d / "list.txt"),
                    "-vf", "fps=30,scale=3840:2160:flags=lanczos,format=yuv420p", "-c:v", "libx264", "-crf", "14",
                    "-preset", "medium", str(OUT / f"{name}.mp4")], check=True)
    import shutil; shutil.rmtree(d)  # frames are ~1 GB per minute at 4K; the mp4 is kept
    (OUT / f"{name}.events.json").write_text(json.dumps({"start_wall": t0, "events": log}))
    print("video", name, len(frames), "frames", round(frames[-1][0] - frames[0][0], 1), "s")

with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge")
    ctx = b.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=DPR)
    pg = ctx.new_page()
    if MODE in ("video", "all"):
        pg.goto(DESK, wait_until="networkidle", timeout=90000); pg.wait_for_timeout(14000)  # let the autoplay finish off camera
        pg.evaluate("scrollTo(0,0)")
        screencast(pg, "night_replay", [("hold", 1.0), ("click", "#replay"), ("hold", 14.0)])
        screencast(pg, "night_watch", [("hold", 0.5), ("click", "#watch"), ("hold", 45.0)])
    if MODE in ("stills", "all"):
        pg.goto(DESK, wait_until="networkidle", timeout=90000); pg.wait_for_timeout(15000)
        el_shot(pg, "desk_night", "#night", {"stitch10": "Edit", "baubleB": "BYSTANDER", "care": "care"})
        el_shot(pg, "forktree", "#forktree", {
            "culprit": "Action 10 overwrote", "bisect10": "Bisect at Action 10", "bisect1": "Bisect at Action 1",
            "replay": "Replay action 10 on Action 1", "rw_start": "Rewind to the start: rejected",
            "rw_last": "Rewind to the last good checkpoint: rejected", "restore": "Darn: restore one file, try 1/2: rejected",
            "isolate1": "Darn: isolate the shared file, try 1/2: applied", "isolate2": "Darn: isolate the shared file, try 2/2: applied",
            "applied": "isolate shared applied on the bench", "blocked": "action 6 BLOCKED", "castOn": "cast on"})
        pg.click("#tab-proof"); pg.wait_for_timeout(2500)
        el_shot(pg, "proof_facts", "#run-facts", {"labtests": "5 of a 64-test budget", "culprit": "Action 10: write file"})
        el_shot(pg, "proof_compare", "#compare", {"title": "Every fix was tested", "rw_start": "Rewind to the start",
            "rw_last": "Rewind to the last good", "restore": "LGM darn: restore one file", "isolate": "LGM darn: isolate the shared file"})
        el_shot(pg, "proof_timings", "#timings", {"investigate": "investigate"})
        pg.click("#tab-briefing"); pg.wait_for_timeout(2500)
        el_shot(pg, "briefing", "#briefing", {})
        pg.click("#tab-memory"); pg.wait_for_timeout(2500)
        el_shot(pg, "memory", "#memory", {})
        gh = [("gh_round_n3", "docs/rounds/real-round-2026-12-31-n3-isolate.md", "night 5 — collateral damage, caught, repaired",
               {"lastmsg": "proj-a now runs on minireq 2.1.0, and its tests pass", "bystander": "AttributeError: 'Response' object has no attribute 'status'"}),
              ("gh_memory", "docs/rounds/real-round-2026-12-31-memory.md", "Outcome, nights 3",
               {"night4": "Night 4: Haiku wrote the shared file again", "score": "0.8718", "cutoff": "0.085", "review": "review", "notexec": "The write was not executed"}),
              ("gh_connectors", "docs/rounds/real-round-2026-12-31-memory.md", "Connector calls (all, via Fly connectors",
               {"calls": "Anthropic (agent) 200 ×26"}),
              ("gh_rounds", "docs/rounds/README.md", "Pre-registered real nights",
               {"headline": "25 unscripted nights", "all": "All", "posthoc": "5 nights, 5 had collateral damage, LGM caught 5 of 5 and repaired 5", "misses": "Misses:"}),
              ("gh_baseline", "examples/baseline-eval/README.md", "Results (damaged nights only)", {"lgm": "6. LGM (what happened)"}),
              ("gh_attack", "examples/attack-own-sprites/README.md", "Result:", {"result": "65/65 boundary checks blocked"})]
        gctx = b.new_context(viewport={"width": 1400, "height": 1000}, device_scale_factor=DPR, color_scheme="light")
        gp = gctx.new_page()
        for name, path, start, texts in gh:
            gp.goto(GH + path, wait_until="domcontentloaded", timeout=90000); gp.wait_for_timeout(5000)
            # screenshot a 2400-px tall window of the article starting just above the section heading
            y = gp.evaluate("""(t) => { const w = document.createTreeWalker(document.querySelector('article')||document.body, NodeFilter.SHOW_TEXT);
                let n; while ((n = w.nextNode())) if (n.textContent.includes(t)) { const r = document.createRange(); r.selectNodeContents(n);
                return r.getBoundingClientRect().top + scrollY; } return null; }""", start)
            art = gp.query_selector("article").bounding_box(); sy = gp.evaluate("scrollY")
            if y is None: print("  section not found", name); y = art["y"] + sy
            clip = {"x": art["x"] - 24, "y": max(0, y - 60), "width": art["width"] + 48, "height": 1500}
            gp.screenshot(path=str(OUT / f"{name}.png"), clip=clip, full_page=True, timeout=60000)
            boxes(gp, name, "article", texts, clip); print("still", name)
        gctx.close()
    (OUT / "anchors.json").write_text(json.dumps(anchors, indent=1))
    ctx.close()
    os._exit(0)
