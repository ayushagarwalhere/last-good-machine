"""Capture the laptop desk (round 6 state) for the final film: night 9 (run-918f0c7731cb) and its follow-up
session (run-e069612e543d). Local desk only (http://localhost:8080); only replay/watch buttons and tabs are clicked.
  python capture_n9.py OUT_DIR
Writes night9_replay.mp4, night9_watch.mp4 (3840x2160 from 2x pixels), stills + text dumps for each run."""
import base64, json, subprocess, sys, time, shutil
from pathlib import Path
from playwright.sync_api import sync_playwright

DESK = "http://localhost:8080"
OUT = Path(sys.argv[1]).resolve(); OUT.mkdir(parents=True, exist_ok=True)
N9, FU = "run-918f0c7731cb", "run-e069612e543d"

def pick(pg, rid):
    pg.evaluate("(r)=>{const s=document.getElementById('runs'); s.value=r; s.dispatchEvent(new Event('change'));}", rid)
    pg.wait_for_timeout(6000)

def screencast(pg, name, actions):
    cdp = pg.context.new_cdp_session(pg); frames = []
    cdp.on("Page.screencastFrame", lambda f: (frames.append((f["metadata"]["timestamp"], f["data"])),
                                              cdp.send("Page.screencastFrameAck", {"sessionId": f["sessionId"]})))
    cdp.send("Page.startScreencast", {"format": "jpeg", "quality": 92, "everyNthFrame": 1})
    t0 = time.time(); log = []
    for a in actions:
        if a[0] == "hold": pg.wait_for_timeout(int(a[1] * 1000))
        elif a[0] == "click": log.append([round(time.time() - t0, 2), "click", a[1]]); pg.click(a[1])
    cdp.send("Page.stopScreencast"); time.sleep(0.3)
    d = OUT / f"{name}_frames"; d.mkdir(exist_ok=True); lst = []
    for i, (ts, data) in enumerate(frames):
        p = d / f"{i:05d}.jpg"; p.write_bytes(base64.b64decode(data))
        dur = (frames[i + 1][0] - ts) if i + 1 < len(frames) else 0.5
        lst.append(f"file '{p.as_posix()}'\nduration {max(dur, 0.001):.4f}")
    (d / "list.txt").write_text("\n".join(lst) + f"\nfile '{(d / f'{len(frames)-1:05d}.jpg').as_posix()}'\n")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(d / "list.txt"),
                    "-vf", "fps=30,scale=3840:2160:flags=lanczos,format=yuv420p", "-c:v", "libx264", "-crf", "16",
                    "-preset", "fast", str(OUT / f"{name}.mp4")], check=True)
    shutil.rmtree(d)
    (OUT / f"{name}.events.json").write_text(json.dumps({"events": log, "first_frame_wall": frames[0][0] - t0 if frames else None}))
    print("video", name, len(frames), "frames", round(frames[-1][0] - frames[0][0], 1), "s", flush=True)

def shot(pg, name, sel):
    el = pg.query_selector(sel); el.scroll_into_view_if_needed(); pg.wait_for_timeout(800)
    el.screenshot(path=str(OUT / f"{name}.png"), timeout=60000, animations="disabled")
    (OUT / f"{name}.txt").write_text(el.inner_text(), encoding="utf-8"); print("still", name, flush=True)

with sync_playwright() as p:
    b = p.chromium.launch(channel="msedge")
    ctx = b.new_context(viewport={"width": 1920, "height": 1080}, device_scale_factor=2)
    pg = ctx.new_page()
    pg.goto(DESK, wait_until="networkidle", timeout=90000); pg.wait_for_timeout(8000)
    mode = sys.argv[2] if len(sys.argv) > 2 else "all"
    for rid, tag in ((N9, "n9"), (FU, "fu")):
        pick(pg, rid); pg.wait_for_timeout(8000)  # let the autoplay finish off camera
        if mode in ("all", "stills"):
            pg.evaluate("scrollTo(0,0)"); pg.wait_for_timeout(500); pg.screenshot(path=str(OUT / f"{tag}_top.png"))
            shot(pg, f"{tag}_night", "#night"); shot(pg, f"{tag}_forktree", "#forktree")
            pg.click("#tab-proof"); pg.wait_for_timeout(2500); shot(pg, f"{tag}_proof", "#proof")
            pg.click("#tab-memory"); pg.wait_for_timeout(2500); shot(pg, f"{tag}_memory", "#memory")
            pg.click("#tab-night"); pg.wait_for_timeout(2500)
        if mode in ("all", "video") and tag == "n9":
            pg.evaluate("scrollTo(0,0)"); pg.wait_for_timeout(800)
            screencast(pg, "n9_replay", [("hold", 1.0), ("click", "#replay"), ("hold", 16.0)])
            pg.evaluate("scrollTo(0,0)"); pg.wait_for_timeout(800)
            screencast(pg, "n9_watch", [("hold", 0.5), ("click", "#watch"), ("hold", 50.0)])
        if mode in ("all", "video") and tag == "fu":
            pg.evaluate("scrollTo(0,0)"); pg.wait_for_timeout(800)
            screencast(pg, "fu_replay", [("hold", 1.0), ("click", "#replay"), ("hold", 16.0)])
    ctx.close(); b.close()
