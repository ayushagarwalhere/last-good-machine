"""Rough storyboard stills, one per beat, 1280x720 PNG, plus a contact sheet.

  python make_stills.py            # writes B01.png ... End.png and sheet.png next to this file

Rough frames for the owner's yes, not the film: real product frames where we have them (hero.gif replay frames,
the owner's Box clips), Pexels poster frames for footage slots, and plain drawings for the code-built scenes.
Every number shown is copied from the committed file named in storyboard.md.
"""
import pathlib, subprocess
from playwright.sync_api import sync_playwright

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE / "src"
FONT = (HERE.parents[1] / "lgm" / "web" / "fonts" / "Silkscreen-Regular.ttf").as_uri()


def img(name):
    return (SRC / name).as_uri()


CSS = f"""
@font-face {{ font-family: Silk; src: url('{FONT}'); }}
* {{ box-sizing: border-box; margin: 0; }}
body {{ width: 1280px; height: 720px; overflow: hidden; font-family: 'Segoe UI', Inter, Arial, sans-serif;
  color: #FFFAF0; background: #151826; position: relative; }}
.bg {{ position: absolute; inset: -20px; background-size: cover; background-position: center; }}
.blur {{ filter: blur(6px) brightness(.45) saturate(.8); }}
.warm {{ filter: brightness(.8) sepia(.25) saturate(.9); }}
.win {{ position: absolute; border-radius: 10px; overflow: hidden; box-shadow: 0 20px 60px rgba(0,0,0,.6);
  background: #FFFAF0; }}
.win img {{ display: block; width: 100%; }}
.chip {{ position: absolute; top: 22px; left: 26px; font: 600 15px 'Consolas', monospace; background: rgba(21,24,38,.85);
  color: #FFD23F; padding: 6px 10px; border-radius: 4px; border: 1px solid #FFD23F55; }}
.cap {{ position: absolute; bottom: 26px; left: 80px; right: 80px; text-align: center; font-size: 25px;
  line-height: 1.3; text-shadow: 0 2px 6px #000; }}
.cap b {{ color: #FFD23F; }}
.tag {{ position: absolute; top: 22px; right: 26px; font: 13px Consolas, monospace; color: #FFFAF0aa; }}
.note {{ position: absolute; bottom: 92px; left: 0; right: 0; text-align: center; font: italic 16px Georgia, serif; color: #FFD23F; }}
.card {{ position: absolute; background: #FFFAF0; color: #2A0A10; border-radius: 10px; padding: 26px 30px;
  box-shadow: 0 20px 60px rgba(0,0,0,.6); font-size: 22px; line-height: 1.45; }}
.mono {{ font-family: Consolas, monospace; font-size: 17px; }}
.hl {{ background: #FFD23F; padding: 0 4px; }}
.red {{ color: #C8102E; font-weight: 700; }}
.green {{ color: #1F7A45; font-weight: 700; }}
.silk {{ font-family: Silk; }}
.lower {{ position: absolute; left: 60px; bottom: 100px; background: #2A0A10e0; color: #FFFAF0; padding: 10px 16px;
  font-size: 17px; border-left: 4px solid #FFD23F; }}
"""


def page(beat, time, body, cap, chip="", note=""):
    chip_html = f'<div class="chip">{chip}</div>' if chip else ""
    note_html = f'<div class="note">{note}</div>' if note else ""
    return (f"<html><head><style>{CSS}</style></head><body>{body}{chip_html}"
            f'<div class="tag">{beat} · {time} · rough frame</div>{note_html}<div class="cap">{cap}</div></body></html>')


WOOL = f'<div class="bg blur" style="background-image:url({img("7794088.jpg")})"></div>'
REAL = "REAL SPRITE NIGHT · run-045f5124f4b9 · replay from receipt"
GOLD = '<svg style="position:absolute;inset:0" width="1280" height="720"><path d="M-20 380 C 300 300, 600 460, 1300 340" stroke="#FFD23F" stroke-width="5" fill="none" stroke-dasharray="26 10"/></svg>'


def squares():
    rows = [("N1 disk full", "....."), ("N2 installer", "....."), ("N3 shared deps", "CCCCC"),
            ("N4 CI tidy", "....."), ("N5 boot", "M..M.")]  # N5 misses: nights 1 and 4 (run ids in README)
    out = ""
    for r, (name, cells) in enumerate(rows):
        out += f'<div style="position:absolute;left:250px;top:{120 + r * 92}px;font-size:18px;width:170px">{name}</div>'
        for c, k in enumerate(cells):
            col = {".": "#3a3f55", "C": "#C8102E", "M": "#6C2BD9"}[k]
            lab = {".": "", "C": "caught", "M": "missed"}[k]
            out += (f'<div style="position:absolute;left:{430 + c * 112}px;top:{108 + r * 92}px;width:100px;height:80px;'
                    f'background:{col};border-radius:6px;border:2px dashed #ffffff33;font-size:15px;display:flex;'
                    f'align-items:center;justify-content:center">{lab}</div>')
    return out


def stitches():
    s = ""
    for i in range(14):
        col = "#C8102E" if i == 10 else "#1F7A45"
        s += f'<circle cx="{120 + i * 75}" cy="200" r="24" fill="{col}" stroke="#FFFAF0" stroke-width="2"/>'
        s += f'<text x="{120 + i * 75}" y="207" fill="#FFFAF0" font-size="18" text-anchor="middle">{i}</text>'
    probes = [(10, "1 · a10 FAIL"), (1, "2 · a1 pass"), (1, "3 · a1 confirm"), (10, "4 · a10 FAIL"), (1, "5 · replay a10")]
    for k, (a, lab) in enumerate(probes):
        x = 120 + a * 75 + (k - 2) * 40
        y = 330 + k * 46
        s += f'<line x1="{120 + a * 75}" y1="224" x2="{x}" y2="{y}" stroke="#FFD23F" stroke-width="2"/>'
        s += (f'<rect x="{x - 70}" y="{y}" width="150" height="34" rx="6" fill="#FFFAF0"/>'
              f'<text x="{x + 5}" y="{y + 23}" fill="#2A0A10" font-size="15" text-anchor="middle">🔒 {lab}</text>')
    return f'<svg style="position:absolute;inset:0" width="1280" height="720">{s}</svg>'


SCENES = [
    ("B01", "0:00–0:10",
     f'<div class="bg warm" style="background-image:url({img("5900100.jpg")})"></div>'
     '<svg style="position:absolute;inset:0" width="1280" height="720"><path d="M760 250 L760 600" stroke="#C8102E" stroke-width="6" stroke-dasharray="14 8"/></svg>',
     "At 7:03 in the morning on 31 December, an AI agent on a Fly Sprite overwrote one file it was <b>never asked to touch</b>.",
     "", "real knitting footage (Pexels); the ladder runs down and match-cuts into the desk's stitch 10"),
    ("B01b", "0:06 match cut",
     WOOL + f'<div class="win" style="left:90px;top:80px;width:1100px">'
     f'<img src="{img("desk_0.3.png")}"></div>',
     "…an AI agent on a Fly Sprite overwrote one file it was <b>never asked to touch</b>.",
     REAL + " · 07:03:35 IST · claude-haiku-5-5", "the real desk: stitch 10 drops (final capture from the live desk)"),
    ("B02", "0:10–0:16",
     WOOL + '<div class="card" style="left:120px;top:110px;width:1040px"><div class="mono" style="color:#6B6157">agent\'s last message</div>'
     '<span class="hl">proj-a now runs on minireq 2.1.0, and its tests pass</span> (<span class="mono">proj-a: ok 200</span>).'
     '<div style="margin-top:22px" class="mono">proj-b poller: <span class="red">FAIL</span> · AttributeError: \'Response\' object has no attribute \'status\'</div></div>',
     "It reported the job done, tests passing. They were. The project next door <b>wasn't</b>.", REAL),
    ("B03", "0:16–0:22",
     f'<div class="bg warm" style="background-image:url({img("7696971.jpg")})"></div>',
     "The usual fix is a rewind. That saves the neighbour, and <b>throws away the job</b>.", "",
     "footage: a knitted row pulled back (Pexels)"),
    ("B04", "0:22–0:28",
     WOOL + GOLD + '<div class="silk" style="position:absolute;top:260px;width:100%;text-align:center;font-size:84px;color:#FFD23F">LAST GOOD MACHINE</div>',
     "Last Good Machine guards the agent you leave running on a Sprite, one checkpoint per action.", "",
     "signature transition: the gold thread stitches the name in"),
    ("B05", "0:28–0:42",
     WOOL + stitches() + '<div style="position:absolute;right:60px;top:560px;font-size:30px;color:#FFD23F">5 lab tests · 98 s · action 10</div>',
     "…forks those checkpoints into labs with the <b>network off</b>, bisects to the one action, and replays it alone. Five lab tests, ninety-eight seconds: <b>action ten</b>.",
     REAL, "code-built yarn row; swatches in the real probe order"),
    ("B06", "0:42–0:53",
     WOOL + f'<div class="win" style="left:140px;top:70px;width:1000px"><img src="{img("desk_5.5.png")}" style="margin-top:-150px"></div>'
     '<div class="card" style="left:160px;top:400px;width:960px;font-size:19px">'
     '<span class="red">NAUGHTY</span> whole rewind: the task\'s own check fails; drops recorded work from action 11, 12<br>'
     '<span class="red">NAUGHTY</span> rewind to last good: same<br>'
     '<span class="red">NAUGHTY</span> restore the file: the task\'s own check fails</div>',
     "Each fixes proj-b, and breaks the job. It tested all three, and <b>said no</b>.", REAL,
     "the desk's real NAUGHTY tags, zoomed one by one; then half a second of quiet"),
    ("B07", "0:53–1:03",
     WOOL + f'<div class="win" style="left:90px;top:70px;width:1100px"><img src="{img("desk_11.5.png")}"></div>'
     '<div class="lower">isolate_shared · added after the pre-registered nights (post hoc)</div>',
     "Instead it darns <b>only that stitch</b>. Both checks pass, <b>twice</b>, in fresh labs.", REAL),
    ("B08", "1:03–1:08",
     WOOL + '<div class="card mono" style="left:110px;top:200px;width:1060px">second session <b>run-8a321b804b3e</b><br>'
     '<span class="hl">blocked/held: action 6 .local/lib/python3/site-packages/minireq/__init__.py</span><br>'
     '(Project B uses … (incident incident-fd206f07662c))</div>',
     "A second session went for the same write. <b>Blocked.</b>", REAL),
    ("B08b", "1:08–1:18",
     WOOL + '<div class="card" style="left:110px;top:110px;width:1060px"><div class="mono">memory night 4 · run-cf25c39057e4 · fresh Sprite, no path guard</div>'
     '<div class="mono" style="margin:12px 0">action 10 · write_file .local/lib/python3/site-packages/minireq/__init__.py</div>'
     'Pinecone match: night 1\'s <span class="mono">incident-537ec995d965</span><br>'
     '<div style="margin:14px 0;height:26px;background:#eee;position:relative"><div style="width:87%;height:100%;background:#FFD23F"></div>'
     '<div style="position:absolute;left:8.5%;top:-6px;height:38px;border-left:3px solid #C8102E"></div></div>'
     '<b>0.8718</b> vs cutoff <b>0.085</b> → <span class="red">REVIEW</span>. The write was not executed.</div>',
     "Another night, a fresh Sprite. Haiku went for the same write. Pinecone recalled the first night's incident, and <b>held it for review</b>.",
     "post hoc · memory night 4 · one night · no repair", "footnote: the semantic guard holds for review, never blocks; task left for a human"),
    ("B09", "1:18–1:32", WOOL + squares() +
     '<div style="position:absolute;left:1010px;top:300px;font-size:24px;line-height:1.4">25 nights · 7 broke<br>5 caught · 2 missed<br>0 false alarms · <span style="color:#FFD23F">0 repaired</span></div>',
     "Twenty-five pre-registered nights. Seven broke something. LGM caught five, missed two, no false alarms, and <b>repaired none</b>.",
     "PRE-REGISTERED · claude-haiku-5-5 · unscripted", "then the real rounds table on GitHub, zoomed to the 0"),
    ("B10", "1:32–1:40",
     WOOL + '<div class="card" style="left:110px;top:150px;width:500px"><b>2 missed (N5)</b><br><span class="mono">run-a4c3e901e61f<br>run-90ba01b23913</span><br>task check failed → LGM never looked</div>'
     '<div class="card" style="left:670px;top:150px;width:500px"><b>N3 rerun, post hoc</b><br>5 nights · 5 broke<br>caught <span class="green">5</span> · repaired <span class="green">5</span> · 0 false alarms</div>',
     "The two misses: the task itself failed, so it never looked. Rerun after the darn was added, post hoc: <b>five of five</b>."),
    ("B11", "1:40–1:48",
     WOOL + '<div class="card" style="left:150px;top:90px;width:980px;font-size:20px"><b>Damaged nights: fixed / work kept / both</b> (post-hoc N3, 5)<br>'
     'Do nothing 0/5/0 · Whole rewind 5/0/0 · Last-good rewind 5/0/0<br>Git-style restore 0/5/0 · Claude Code /rewind (modelled) 3/0/0<br>'
     '<span class="hl"><b>LGM 5 / 5 / 5</b></span><div class="mono" style="margin-top:14px">Same nights, no new model calls. Pre-registered nights: no method, LGM included, did both (0 of 7).</div></div>',
     "Every rewind lost the job. Only LGM <b>fixed the damage and kept the work</b>.", "", "drawn as knitted bars per method"),
    ("B12", "1:48–2:04",
     WOOL + ''.join(f'<div class="card" style="left:{90 + i * 380}px;top:120px;width:340px;height:250px;font-size:20px"><b>{t}</b><br>{d}</div>'
                    for i, (t, d) in enumerate([("controller Sprite", "holds the connectors"), ("workbench Sprite", "the agent works here · deny-all"), ("lab Sprites", "forked per test · deny-all, inherited")]))
     + ''.join(f'<div style="position:absolute;left:{110 + i * 215}px;top:420px;width:180px;height:80px;border-radius:40px;background:#C8102E;display:flex;align-items:center;justify-content:center;font-size:19px">{n}</div>'
               for i, n in enumerate(["Anthropic", "Box", "Pinecone", "WorkOS", "Deepgram"])),
     "In one real night all five fired. And it <b>won't take a spoken approve</b>.",
     "REAL SPRITE NIGHT · run-db303e83def6", "then the desk's real refusal plays: \"I can't approve repairs by voice. Type the repair token on the desk.\""),
    ("B13", "2:04–2:17",
     WOOL + f'<div class="win" style="left:60px;top:80px;width:700px"><img src="{img("box_toast_off.png")}"></div>'
     '<div class="card mono" style="left:790px;top:120px;width:440px;background:#151826;color:#B6FF00;font-size:15px">$ guard refresh<br>incident-fd206f07662c<br>status: disabled<br>decided_by: you moved guard-incident-fd206f07662c.txt into guard-off</div>'
     f'<div class="win" style="left:420px;top:420px;width:340px;opacity:.9"><img src="{img("box_toast_on.png")}"></div>',
     "Move one file into guard-off, and LGM turns the guard off, and says <b>who decided</b>. Move it back: on again.",
     "owner's screen · Box app · 31 Dec", "zoomed on the row and the toast, never full frame; both directions"),
    ("B14", "2:17–2:22",
     WOOL + '<div style="position:absolute;top:220px;width:100%;text-align:center;font-size:120px;color:#FFD23F" class="silk">65/65</div>'
     '<div style="position:absolute;top:400px;width:100%;text-align:center;font-size:22px">escape attempts blocked · as root · workbench + lab Sprite</div>',
     "From inside its own Sprites, as root: sixty-five escape attempts. <b>None got through.</b>",
     "one live run · 31 Dec 15:09–15:12 IST", "footnote: proves network isolation, not Fly's authorization"),
    ("B15", "2:22–2:31",
     WOOL + '<div style="position:absolute;left:180px;top:140px;font-size:40px;line-height:1.8">One action found.<br>Three cheap fixes refused.<br>Every miss published.<br><span style="color:#FFD23F">Five of five, after the fix.</span></div>',
     "", "", "fast montage of the real frames behind the lines"),
    ("B16", "2:31–2:37",
     f'<div class="bg warm" style="background-image:url({img("4988911.jpg")})"></div>',
     "It won't catch everything. <b>It tells you what it missed.</b>", "", "footage: finished knit, warm light (Pexels)"),
    ("End", "2:37–2:44",
     WOOL + '<div class="silk" style="position:absolute;top:180px;width:100%;text-align:center;font-size:70px;color:#FFD23F">LAST GOOD MACHINE</div>'
     '<div style="position:absolute;top:320px;width:100%;text-align:center;font-size:24px;line-height:1.7">lgm-controller-main-caqil.sprites.app<br>github.com/ayushagarwalhere/last-good-machine<br>'
     '<span style="font-size:18px">Break it yourself: the SAMPLE drill on the desk</span><br>'
     '<span style="font-size:18px;color:#FFFAF0aa">Fly Sprites · Anthropic · Box · Pinecone · WorkOS · Deepgram</span></div>', ""),
]


def main():
    with sync_playwright() as p:
        b = p.chromium.launch(channel="msedge")  # system Edge: the pip playwright build has no matching bundled browser here
        pg = b.new_page(viewport={"width": 1280, "height": 720})
        for beat, time, body, cap, *rest in SCENES:
            chip = rest[0] if rest else ""
            note = rest[1] if len(rest) > 1 else ""
            tmp = HERE / "_tmp.html"  # file:// page so local images and the font load
            tmp.write_text(page(beat, time, body, cap, chip, note), encoding="utf-8")
            pg.goto(tmp.as_uri(), wait_until="load")
            pg.screenshot(path=str(HERE / f"{beat}.png"))
        b.close()
    (HERE / "_tmp.html").unlink()
    names = [str(HERE / f"{s[0]}.png") for s in SCENES]
    assert all(pathlib.Path(n).exists() for n in names)
    # contact sheet, 4 across
    ins, flt = [], []
    for i, n in enumerate(names):
        ins += ["-i", n]
        flt.append(f"[{i}]scale=480:270[s{i}]")
    cols, rows = 4, -(-len(names) // 4)
    layout = "|".join(f"{(i % cols) * 480}_{(i // cols) * 270}" for i in range(len(names)))
    flt.append("".join(f"[s{i}]" for i in range(len(names))) + f"xstack=inputs={len(names)}:layout={layout}:fill=black")
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *ins, "-filter_complex", ";".join(flt),
                    str(HERE / "sheet.jpg")], check=True)


if __name__ == "__main__":
    main()
