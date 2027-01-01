import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "lgm" / "web"
ALLOWED_EXTERNAL = ("https://github.com/",)


def read(name):
    return (WEB / name).read_text(encoding="utf-8")


def test_headline_is_on_the_first_screen():
    html = read("index.html")
    hero = html[html.index('id="hero"') : html.index('id="concept"')]
    assert (
        "You asked for one fix." in hero and "Your agent broke something else." in hero
    )
    assert 'id="night-badge"' in hero and 'id="cta"' in hero


def test_embroidered_headings_keep_their_text():
    html = read("index.html")
    headings = re.findall(r"<(h[12]|p)[^>]*data-embroider[^>]*>([^<]*)</\1>", html)
    assert len(headings) >= 12, headings
    assert all(t.strip() for _, t in headings)
    # The drawing is aria-hidden; the real words stay in an sr-only span.
    stitch = read("stitch.js")
    assert "sr.className = 'sr-only'" in stitch and "'aria-hidden': 'true'" in stitch


def test_vendored_libraries_carry_their_licences():
    for name in ("gsap.min.js", "ScrollTrigger.min.js", "lenis.min.js"):
        assert (WEB / "vendor" / name).is_file(), name
    assert "gsap.com/standard-license" in read("vendor/GSAP-LICENSE.txt")
    assert "MIT License" in read("vendor/LENIS-LICENSE.txt")
    assert "SIL Open Font License" in read("fonts/InstrumentSans-OFL.txt")
    html = read("index.html")
    for src in (
        "vendor/gsap.min.js",
        "vendor/ScrollTrigger.min.js",
        "vendor/lenis.min.js",
        "stitch.js",
        "app.js",
    ):
        assert f'src="{src}"' in html, src


def test_every_track_has_a_try_a_receipt_and_a_limit():
    html, app = read("index.html"), read("app.js")
    tracks = re.findall(
        r"\{key: '(\w+)', n: '(\d\d)', name: '([^']+)'[^}]*panel: '([\w-]+)'", app
    )
    assert [t[1] for t in tracks] == ["01", "02", "03", "04", "05", "06", "07"]
    assert [t[2] for t in tracks] == [
        "Fly Sprites",
        "Claude agent",
        "Box",
        "Pinecone",
        "Deepgram",
        "WorkOS",
        "Ugliest Sweater",
    ]
    for _key, _n, name, panel in tracks:
        start = html.index(f'id="{panel}"')
        block = html[start : html.index("</section>", start)]
        assert "Honest limit." in block and "<h3>Try it</h3>" in block, name
    # The operator and owner controls are still on the page.
    for node in (
        "record-boundary",
        "token",
        "operator-desk",
        "auth-login",
        "audit-export",
        "approve",
        "guard-form",
    ):
        assert f'id="{node}"' in html, node


def test_no_external_assets():
    html = read("index.html")
    for url in re.findall(r'(?:src|href)="([^"]+)"', html):
        if re.match(r"^[a-z]+:", url) and not url.startswith("data:"):
            assert url.startswith(ALLOWED_EXTERNAL), url
        assert not url.startswith("/"), (
            "use relative URLs so the folder works as a static site: " + url
        )
    assert "@import" not in read("style.css")
    assert not re.search(r"url\(\s*['\"]?(https?:)?//", read("style.css"))


def test_static_replay_is_wired_and_honest():
    app = read("app.js")
    assert "replay.json" in app and "live-receipts.json" in app
    replay = json.loads(read("replay.json"))
    # The static replay carries the committed real-night receipt, labelled as such.
    assert replay["evidence"] == "sprite-receipt"
    assert replay["featured"]["evidence_kind"] == "real-sprite-night"
    assert replay["featured"]["receipt"]["read_only"] is True
    assert "sample" not in replay["brief"]["text"].lower()
    assert replay["featured"]["actions"]
    # Every other recorded file is forced to sample-replay.
    assert "data.evidence !== 'sprite-receipt'" in app
    # REAL SPRITE RUN is only ever shown when the desk itself says sprite-live.
    assert "pub?.evidence === 'sprite-live'" in app


def test_spoken_replies_are_off_by_default():
    html = read("index.html")
    assert re.search(r'<input id="speak" type="checkbox">', html)
    assert "speak: $('speak').checked" in read("app.js")


def test_public_text_floor_is_14px():
    css = read("style.css")
    sizes = [int(s) for s in re.findall(r"font(?:-size)?:[^;]*?\b(\d+)px", css)]
    assert sizes and min(sizes) >= 14, sorted(sizes)[:5]


def test_sample_tag_only_on_scripted_nights():
    node = shutil.which("node")
    if not node:
        import pytest

        pytest.skip("node is not installed")
    tag = re.search(r"^const nightTag = .*$", read("app.js"), re.M).group(0)
    script = (
        tag
        + """
const real = {id: 'r', evidence_kind: 'real-sprite-night', backend: 'sprites-experimental'};
const sample = {id: 's', evidence_kind: 'scripted-local-fixture', backend: 'local-simulation'};
console.log(JSON.stringify([nightTag(real, false), nightTag(real, true), nightTag(sample, false),
  nightTag({...sample, drill: {}}, false), nightTag({id: 'p', evidence_kind: 'scripted-local-fixture', backend: 'sprites-experimental'}, true)]));
"""
    )
    out = subprocess.run(
        [node, "-e", script], capture_output=True, encoding="utf-8", check=True
    )
    assert json.loads(out.stdout) == [
        "REAL SPRITE NIGHT",
        "REAL SPRITE NIGHT",
        "SAMPLE REPLAY",
        "YOUR DRILL · SAMPLE",
        "REAL SPRITE RUN",
    ]


def test_fork_tree_is_drawn_only_from_the_run():
    html, app = read("index.html"), read("app.js")
    assert 'id="forktree"' in html and 'id="ft-table"' in html
    # Drawn from the featured run once the walk's end is near (showForkTree defers, never skips it).
    assert "showForkTree(run)" in app and "renderForkTree(treeRun)" in app
    node = shutil.which("node")
    if not node:
        import pytest

        pytest.skip("node is not installed")
    helpers = "\n".join(
        re.search(rf"^const {name} = .*$", app, re.M).group(0)
        for name in ("label", "culpritOf", "isRewind", "REWINDS", "rewindName")
    )
    repairs = re.search(r"^const REPAIRS = .*$", app, re.M).group(0)
    probes = re.search(r"^function probesOf[\s\S]*?\n}\n", app, re.M).group(0)
    model = re.search(
        r"// fork-tree-model:start\n([\s\S]*?)// fork-tree-model:end", app
    ).group(1)
    receipt = WEB.parents[1] / "examples" / "featured-night" / "run-045f5124f4b9.json"
    script = f"""{helpers}
{repairs}
{probes}
{model}
const d = JSON.parse(require('fs').readFileSync(process.argv[1], 'utf8'));
const r = {{...d.run, night: d.night || d.run.night}};
console.log(JSON.stringify([forkTreeOf(r), forkTreeOf({{id: 'empty', actions: []}})]));
"""
    out = subprocess.run(
        [node, "-e", script, str(receipt)],
        capture_output=True,
        encoding="utf-8",
        check=True,
    )
    tree, empty = json.loads(out.stdout)
    text = receipt.read_text(encoding="utf-8")
    # Every lab, checkpoint and time on the tree is copied from the receipt.
    for b in tree["branches"]:
        assert b["lab"] in text, b
        assert b["from"] == "end" or b["from"] in text, b
        assert b["at"] in text, b
    assert [b["kind"] for b in tree["branches"]] == (
        ["bisect", "bisect", "replay", "rewind", "rewind"] + ["repair"] * 4
    )
    assert tree["culprit"] == "10" and len(tree["trunk"]) == 14
    assert [b["passed"] for b in tree["branches"] if b["kind"] == "repair"] == [
        False,
        False,
        True,
        True,
    ]
    assert [a["n"] for a in tree["next"]["actions"] if a["blocked"]] == ["6"]
    assert tree["egress"] is True and len(tree["unplaced"]) == 4
    # No run data, nothing invented.
    assert empty["branches"] == [] and empty["app"] is None and empty["next"] is None


def _walk(
    receipt_patch="",
    receipt=None,
    load="{...d.run, night: d.night || d.run.night}",
    tail=None,
    phone=False,
):
    node = shutil.which("node")
    if not node:
        import pytest

        pytest.skip("node is not installed")
    app = read("app.js")
    helpers = "\n".join(
        re.search(rf"^const {name} = .*$", app, re.M).group(0)
        for name in (
            "label",
            "culpritOf",
            "describe",
            "isRewind",
            "REWINDS",
            "rewindName",
            "REPAIRS",
            "finalChecks",
            "rewindLoses",
            "taskFailedBefore",
        )
    )
    funcs = "\n".join(
        re.search(rf"^function {name}\([\s\S]*?\n}}\n", app, re.M).group(0)
        for name in ("names", "fixesOf", "outcome", "probesOf")
    )
    tree = re.search(
        r"// fork-tree-model:start\n([\s\S]*?)// fork-tree-model:end", app
    ).group(1)
    walk = re.search(r"// walk-model:start\n([\s\S]*?)// walk-model:end", app).group(1)
    receipt = receipt or (
        WEB.parents[1] / "examples" / "featured-night" / "run-045f5124f4b9.json"
    )
    block = re.search(r"// walk-layout:start\n([\s\S]*?)// walk-layout:end", app).group(
        1
    )
    default = """console.log(JSON.stringify({applied: m.applied, culprit: m.culpritIndex, halves: m.halves, labs: m.labs.length, beats: walkBeats(r, m).map(b => b.key), captions: walkBeats(r, m).map(b => b.caption), loses: rewindLoses(r), why: notRepairedWhy(r)}));
"""
    script = f"""const ROLE = {{}}; const roleWords = x => x; const narrow = () => {str(phone).lower()};
{helpers}
{funcs}
{tree}
{walk}
{block}
const d = JSON.parse(require('fs').readFileSync(process.argv[1], 'utf8'));
const r = {load};
{receipt_patch}
const m = walkModel(r);
{tail or default}"""
    out = subprocess.run(
        [node, "-e", script, str(receipt)],
        capture_output=True,
        encoding="utf-8",
        check=True,
    )
    return json.loads(out.stdout)


def test_gold_restitch_only_on_repaired_nights():
    repaired = _walk()
    assert (
        repaired["applied"] is True
        and "mend" in repaired["beats"]
        and "why" not in repaired["beats"]
    )
    # Same night, receipt without an applied repair: no mend beat, the curl stays with the reason.
    held = _walk("delete r.application; r.phase = 'awaiting_approval';")
    assert (
        held["applied"] is False
        and "mend" not in held["beats"]
        and "why" in held["beats"]
    )
    assert "waiting for the owner" in held["why"]
    # The gold thread is drawn in exactly one place, guarded by the receipt's own applied flag.
    app = read("app.js")
    assert app.count("'w-gold'") == 1
    gold = app.splitlines()[
        next(i for i, line in enumerate(app.splitlines()) if "'w-gold'" in line) - 1
    ]
    assert "if (m.applied && m.darn)" in gold
    assert "applied = r.application?.status === 'applied'" in app


def test_rewind_is_not_called_worse_when_every_fix_fails_the_task():
    # Night 9 (the desk's featured night): the rewinds and LGM's applied repair all fail the task check,
    # so the checks cannot show that a rewind throws away more work. The walk must not claim it.
    w = _walk(receipt=WEB / "replay.json", load="d.featured")
    rewind = next(c for k, c in zip(w["beats"], w["captions"]) if k == "rewind")
    assert w["loses"] is False and "throw away" not in rewind
    assert "the agent's own task failed that night" in rewind
    assert "as it did before the repair" in w["captions"][-1]
    # The same night, had the applied repair kept the task check passing: now the checks do show it.
    kept = _walk(
        "r.proposals.filter(p => p.status === 'applied').forEach(p => { p.verification.at(-1).checks.a.passed = true; });",
        receipt=WEB / "replay.json",
        load="d.featured",
    )
    assert kept["loses"] is True
    assert any("A rewind would throw away" in c for c in kept["captions"])
    # The hero chip uses the same rule.
    assert "if (rewindLoses(r)) chips.push(" in read("app.js")


def test_bisect_halves_come_from_the_real_probe_order():
    w = _walk()
    # Each half is the stretch still suspect after a lab ran; it only ever narrows, and ends on the culprit.
    spans = [(h["lo"], h["hi"]) for h in w["halves"]]
    assert spans and all(lo <= hi for lo, hi in spans)
    assert all(a[0] <= b[0] and a[1] >= b[1] for a, b in zip(spans, spans[1:]))
    assert spans[-1][0] < w["culprit"] <= spans[-1][1]
    assert w["labs"] == 9


def test_nights_index_is_current_and_honest():
    out = subprocess.run(
        [
            sys.executable,
            str(WEB.parents[1] / "scripts" / "build_nights_index.py"),
            "--check",
        ],
        capture_output=True,
        encoding="utf-8",
    )
    assert out.returncode == 0, out.stdout + out.stderr
    data = json.loads(read("nights.json"))
    rows = data["nights"]
    assert len({r["run"] for r in rows}) == len(rows) == 40
    for r in rows:
        assert not (r["caught"] and r["missed"]), r["run"]
        assert r["missed"] <= r["damage"] and r["caught"] <= r["damage"], r["run"]
        if r["repaired"]:
            assert r["phase"] == "repaired" or r["repaired_post_hoc"], r["run"]
    repaired = {r["run"] for r in rows if r["repaired"]}
    # One pre-registered night was repaired, after the round, on the owner's approval.
    assert {r["run"] for r in rows if r["repaired"] and r["pre_registered"]} == {
        "run-918f0c7731cb"
    }
    assert len(repaired) == 6
    assert sum(r["missed"] for r in rows if r["pre_registered"]) == 2
    text = read("nights.json")
    assert not re.search(r"conn_|token|secret|org_|daksh-wadhwa", text, re.I)


def test_judge_hooks_are_wired():
    """docs/ui-hooks.md: Try to approve is a plain link, the trail has its six columns, MCP is read-only."""
    html, app = read("index.html"), read("app.js")
    for column in ("Time (IST)", "Decision", "Who", "Role", "Run", "Source"):
        assert f'<th scope="col">{column}</th>' in html
    assert "maybe('/api/public/audit')" in app
    assert "'Try to approve'" in app and "go.href = p.approve_url" in app
    assert "No repair is waiting for approval right now." in app
    # The Admin Portal link is a bearer URL: a plain link, never fetched from JS.
    assert 'href="audit/workos"' in html and "fetch('audit/workos" not in app
    assert 'id="build"' in html and "Read it from your own agent (MCP)" in html
    assert "name: 'list_nights'" in app and "structuredContent?.result" in app
    assert "act('box_search'" in app and 'class="post op-only"' in html
    # Lane B: recorded drill replays first; the drill is a local sample only (no Sprite mini night).
    assert "maybe('/api/public/drill/' + encodeURIComponent(replay.id))" in app
    assert "mode: 'sprites'" not in app and "drill-sprites" not in html
    # Owner-governed phone nights: labelled, and a held bench is said out loud.
    assert 'id="tonight-line"' in html and "renderTonight();" in app
    assert (
        "(not pre-registered)" in app
        and "until the owner approves or declines it" in app
    )
    assert "pub?.recorded?.connectors" in app
    # Lane F's voice session 2 steps link to the old Briefing tab.
    assert "'tab-briefing': 'deepgram'" in app and 'id="record-boundary"' in html
    # Pinecone's receipt reads the desk's committed record (recall and blocking), never a fixed number.
    assert (
        "pub?.pinecone" in app
        and 'id="pc-blocking"' in html
        and 'id="pc-recall"' in html
    )


def test_guard_review_is_never_shown_as_allowed():
    app = read("app.js")
    line = next(x for x in app.splitlines() if x.startswith("const verdictWord"))
    src = (
        line
        + "\nconsole.log(JSON.stringify(['block', 'review', 'allow', 'odd'].map(verdictWord)));"
    )
    label = "const label = v => String(v || '').replaceAll('_', ' ');\n"
    node = shutil.which("node")
    if not node:
        import pytest

        pytest.skip("node is not installed")
    out = subprocess.run(
        [node, "-e", label + src], capture_output=True, encoding="utf-8", check=True
    ).stdout
    words = json.loads(out)
    assert (
        words[0].startswith("✗") and "review" in words[1] and words[2].startswith("✓")
    )
    assert not words[1].startswith("✓") and not words[3].startswith("✓")


def test_lettering_edges_never_paint_the_satin():
    """The edge clones copy the satin tspans; only the masked fill may paint satin before it is sewn."""
    css = read("style.css")
    assert ".emb-edge tspan { fill: none; }" in css
    dash = re.search(r"\.emb-edge text \{[^}]*stroke-dasharray: (\d+)", css).group(1)
    assert f"strokeDashoffset: {dash}" in read("stitch.js")


def test_satin_strands_run_across_each_stroke():
    """Satin is sewn edge to edge: a tall bar gets level strands, a wide bar upright ones, none outside."""
    node = shutil.which("node")
    if not node:
        import pytest

        pytest.skip("node is not installed")
    script = """
const {satinStrands} = require(process.argv[1]);
function bar(w, h, x0, y0, x1, y1) {
  const m = new Uint8Array(w * h);
  for (let y = y0; y < y1; y++) for (let x = x0; x < x1; x++) m[y * w + x] = 1;
  return m;
}
function probe(inside, w, h) {
  const s = satinStrands(inside, w, h, 100), out = {n: s.length / 5, across: 0, outside: 0};
  for (let k = 0; k < s.length; k += 5) {
    const [x, y, a, half] = s.slice(k, k + 4);
    out.across += Math.abs(Math.cos(a));
    for (const t of [-0.8, 0, 0.8]) {
      const px = (x + Math.cos(a) * half * t) | 0, py = (y + Math.sin(a) * half * t) | 0;
      // A strand may overlap the edge by a pixel, as real satin does; further out is a miss.
      let near = false;
      for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) near = near || !!inside[(py + dy) * w + px + dx];
      if (!near) out.outside++;
    }
  }
  out.across /= out.n;
  return out;
}
console.log(JSON.stringify([probe(bar(120, 200, 45, 10, 75, 190), 120, 200), probe(bar(200, 120, 10, 45, 190, 75), 200, 120)]));
"""
    out = subprocess.run(
        [node, "-e", script, str(WEB / "satin-worker.js")],
        capture_output=True,
        encoding="utf-8",
        check=True,
    )
    tall, wide = json.loads(out.stdout)
    assert tall["n"] > 50 and wide["n"] > 50
    # |cos| near 1 means level strands; near 0 means upright ones.
    assert tall["across"] > 0.9, tall
    assert wide["across"] < 0.1, wide
    assert tall["outside"] == 0 and wide["outside"] == 0, (tall, wide)


def _walk_layout(receipt, load, phone):
    tail = "const g = walkGeometry(m); console.log(JSON.stringify({W: g.W, H: g.H, labW: g.labW, labH: g.labH, tiles: labTiles(m, g), from: m.labs.map(b => labSource(m, b))}));"
    return _walk(receipt=receipt, load=load, tail=tail, phone=phone)


def _trace(d):
    # Sample an SVG path made of M, C, V and H commands into a polyline.
    tok = re.findall(r"[MCVH]|-?\d+(?:\.\d+)?", d)
    pts, i, x, y = [], 0, 0.0, 0.0
    while i < len(tok):
        c = tok[i]
        i += 1
        if c == "M":
            x, y = float(tok[i]), float(tok[i + 1])
            i += 2
            pts.append((x, y))
        elif c == "C":
            x1, y1, x2, y2, x3, y3 = map(float, tok[i : i + 6])
            i += 6
            for k in range(1, 41):
                t = k / 40
                u = 1 - t
                pts.append(
                    (
                        u**3 * x + 3 * u * u * t * x1 + 3 * u * t * t * x2 + t**3 * x3,
                        u**3 * y + 3 * u * u * t * y1 + 3 * u * t * t * y2 + t**3 * y3,
                    )
                )
            x, y = x3, y3
        elif c == "V":
            y = float(tok[i])
            i += 1
            pts.append((x, y))
        elif c == "H":
            x = float(tok[i])
            i += 1
            pts.append((x, y))
    return pts


def _cross(a, b, c, d):
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])

    return (
        orient(a, b, c) * orient(a, b, d) < 0 and orient(c, d, a) * orient(c, d, b) < 0
    )


def test_walk_fork_threads_never_cross():
    nights = [
        (WEB / "replay.json", "d.featured"),
        (
            WEB.parents[1] / "examples" / "featured-night" / "run-045f5124f4b9.json",
            "{...d.run, night: d.night || d.run.night}",
        ),
    ]
    for receipt, load in nights:
        for phone in (False, True):
            lay = _walk_layout(receipt, load, phone)
            tiles = lay["tiles"]
            assert tiles and len(tiles) == len(lay["from"])
            boxes = [
                (t["x"], t["y"], t["x"] + lay["labW"], t["y"] + lay["labH"])
                for t in tiles
            ]
            # Tiles stay inside the drawing and never overlap.
            for i, (x1, y1, x2, y2) in enumerate(boxes):
                assert 0 <= x1 and x2 <= lay["W"] and y2 <= lay["H"], (phone, i)
                for j, (u1, v1, u2, v2) in enumerate(boxes[:i]):
                    assert x2 <= u1 or u2 <= x1 or y2 <= v1 or v2 <= y1, (phone, i, j)
            paths = [_trace(t["d"]) for t in tiles]
            segs = [list(zip(p, p[1:])) for p in paths]
            for i in range(len(paths)):
                # A thread ends on its own tile's edge and never runs through another tile.
                end = paths[i][-1]
                x1, y1, x2, y2 = boxes[i]
                assert x1 - 0.5 <= end[0] <= x2 + 0.5 and y1 - 0.5 <= end[1] <= y2 + 0.5
                for j, (u1, v1, u2, v2) in enumerate(boxes):
                    if j != i:
                        assert not any(
                            u1 + 1 < x < u2 - 1 and v1 + 1 < y < v2 - 1
                            for x, y in paths[i]
                        ), (phone, i, j)
                # No two threads cross (threads from the same stitch may share their first point).
                for j in range(i):
                    hits = [
                        (a, b)
                        for a, b in segs[i]
                        for c, d in segs[j]
                        if _cross(a, b, c, d)
                    ]
                    assert not hits, (str(receipt), phone, i, j)
