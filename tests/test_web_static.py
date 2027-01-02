import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "lgm" / "web"
SRC = ROOT / "web" / "src"
ALLOWED_EXTERNAL = (
    "https://github.com/",
    "https://app.box.com/s/",
    "https://youtu.be/",
)  # the repo, the owner's view-only case files, and the film
# The desk is built from web/ (React + Vite) into lgm/web. Its behaviour lives in the desk script,
# its look in the source stylesheets; index.html is the prerendered build.
SOURCES = {
    "app.js": [SRC / "desk" / "desk.js"],
    "style.css": [SRC / "styles" / n for n in ("index.css", "desk.css", "page.css")],
}


def read(name):
    files = SOURCES.get(name, [WEB / name])
    return "\n".join(f.read_text(encoding="utf-8") for f in files)


def test_headline_is_on_the_first_screen():
    html = read("index.html")
    hero = html[html.index('id="hero"') : html.index('id="concept"')]
    assert (
        "You asked for one fix." in hero and "Your agent broke something else." in hero
    )
    assert 'id="night-badge"' in hero and 'id="cta"' in hero


def test_embroidered_art_keeps_its_words():
    """Every stitched picture is an image with its words, or decoration hidden from screen readers."""
    html = read("index.html")
    svgs = re.findall(r'<svg class="stitch[^"]*"[^>]*>', html)
    assert len(svgs) >= 20, len(svgs)
    for tag in svgs:
        label = re.search(r'aria-label="([^"]*)"', tag)
        assert ('role="img"' in tag and label and label.group(1).strip()) or (
            'aria-hidden="true"' in tag
        ), tag
    # the real words stay in the DOM next to the embroidery
    assert re.search(r'<h1 id="wordmark"[^>]*>Last Good Machine</h1>', html)


def test_committed_art_is_the_only_art_source():
    """The page build never copies art: npm run art writes lgm/web/art, and that committed folder is served."""
    src = ROOT / "web"
    assert not (src / "public" / "art").exists(), (
        "web/public/art would be copied over the committed art"
    )
    assert "public/art" not in (src / ".gitignore").read_text(encoding="utf-8")
    for script in ("build-art.mjs", "night-shots.mjs"):
        text = (src / "art-src" / script).read_text(encoding="utf-8")
        assert "'../lgm/web/art/" in text and "public/art" not in text.replace(
            "web/public/art", ""
        ), script
    build = (src / "scripts" / "build.mjs").read_text(encoding="utf-8")
    assert "the page build changed lgm/web/art" in build
    assert any((WEB / "art").glob("*.webp")) and any(
        (WEB / "art" / "nights").glob("*.webp")
    )


def test_fonts_carry_their_licences():
    assert "SIL Open Font License" in read("fonts/InstrumentSans-OFL.txt")
    assert "SIL Open Font License" in read("fonts/ZillaSlab-OFL.txt")
    assert "A. V. Hershey" in read("fonts/HERSHEY-ACKNOWLEDGEMENT.txt")
    html = read("index.html")
    # one module bundle, built from web/ with relative URLs
    assert re.search(
        r'<script type="module" crossorigin src="\./assets/index-[\w-]+\.js">', html
    )


def test_every_product_part_has_a_try_a_receipt_and_a_limit():
    """The product, part by part, in its own words: no track list, no numbered sponsor cards."""
    html, app = read("index.html"), read("app.js")
    parts = re.findall(
        r"\{key: '(\w+)', n: '\d\d', name: '([^']+)', credit: '([^']+)'[^}]*panel: '([\w-]+)'",
        app,
    )
    assert [p[0] for p in parts] == [
        "sprites",
        "pinecone",
        "box",
        "workos",
        "deepgram",
        "claude",
    ]
    assert [p[2] for p in parts] == [
        "Fly Sprites",
        "Pinecone",
        "Box",
        "WorkOS",
        "Deepgram",
        "Claude",
    ]
    product = html[
        html.index('id="product"') : html.index(
            "</section>", html.index('id="product"')
        )
    ]
    # each service is named where the product uses it, inside the part's own sentence: no badges
    assert "Powered by" not in product
    lines = dict(
        re.findall(
            r'<li class="how-part how-(\w+)[^"]*">[\s\S]*?<p class="how-line">([^<]+)</p>',
            product,
        )
    )
    for key, name, credit, panel in parts:
        # the page's headline and the sheet's title are the same words
        assert f'data-track="{key}"' in product and name in product, name
        # "Fly Sprites" is "a Fly Sprite" in a sentence
        assert credit.rstrip("s") in lines[key], (key, lines.get(key))
        start = html.index(f'id="{panel}"')
        block = html[start : html.index("</section>", start)]
        assert "Honest limit." in block and "<h3>Try it</h3>" in block, name
        assert name in block, name
    assert "https://app.box.com/s/xx1ef8ixcqc99zauqumhlcia3w8w3mpb" in product
    for cheap in ("Ugliest Sweater", "Seven tracks", ">Tracks<", "Track #"):
        assert cheap not in html and cheap not in app, cheap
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
    built = "\n".join(f.read_text(encoding="utf-8") for f in WEB.glob("assets/*.css"))
    assert built and "@import" not in built
    assert not re.search(r"url\(\s*['\"]?(https?:)?//", built)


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


def test_every_stitched_picture_ships_with_its_mask():
    """The page's art index, the embroidery images and their needle-path masks agree."""
    index = json.loads((SRC / "art" / "index.json").read_text(encoding="utf-8"))
    assert {
        "hero-pc",
        "hero-sp",
        "loader-pc",
        "loader-sp",
        "foot-pc",
        "foot-sp",
    } <= set(index)
    for art, meta in index.items():
        assert (WEB / "art" / f"{art}.webp").is_file(), art
        mask = json.loads((WEB / "art" / f"{art}.json").read_text(encoding="utf-8"))
        assert (mask["w"], mask["h"]) == (meta["w"], meta["h"]), art
        assert mask["paths"] and all(
            p["w"] > 0 and p["d"].startswith("M") for p in mask["paths"]
        ), art
    # the loader sews one statement line per group, then the wordmark: 7-8 groups in all
    assert 7 <= json.loads(read("art/loader-pc.json"))["groups"] <= 8


def test_every_night_card_has_its_photo_and_embroidered_twin():
    nights = json.loads(read("nights.json"))["nights"]
    for x in nights:
        assert (WEB / "art" / "nights" / f"{x['run']}.webp").is_file(), x["run"]
        assert (WEB / "art" / "nights" / f"{x['run']}-emb.webp").is_file(), x["run"]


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


def test_recorded_memory_quotes_the_indexed_text():
    """The Pinecone suggestions' recorded fallback quotes the committed index text word for word."""
    app = read("app.js")
    block = re.search(r"^const RECORDED_MEMORY = \{\n([\s\S]*?)\n\};", app, re.M).group(
        1
    )
    table = (ROOT / "examples/pinecone-fleet/backfill-v2/table.md").read_text(
        encoding="utf-8"
    )
    quotes = re.findall(r"(?:harm|effect): '([^']*)'", block)
    ids = re.findall(r"'(incident-[0-9a-f]{12})'", block)
    assert len(quotes) == 4 and len(ids) == 2
    rows = {i: next(r for r in table.splitlines() if f"`{i}`" in r) for i in ids}
    for i, row in rows.items():
        line = next(x for x in block.splitlines() if i in x)
        for q in re.findall(r"(?:harm|effect): '([^']*)'", line):
            assert q in row, (i, q)
    # every suggestion chip names one of those incidents
    html = read("index.html")
    chips = re.findall(r'class="chip" data-q="[^"]+" data-incident="([^"]+)"', html)
    assert len(chips) == 3 and set(chips) <= set(ids), chips
    prompts = re.search(r"^const RECORDED_MEMORY_FOR = (\{.*\});$", app, re.M).group(1)
    assert set(re.findall(r"'(incident-[0-9a-f]{12})'", prompts)) <= set(ids)
