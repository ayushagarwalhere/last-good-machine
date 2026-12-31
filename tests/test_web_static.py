import json
import re
import shutil
import subprocess
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "lgm" / "web"
ALLOWED_EXTERNAL = ("https://github.com/",)


def read(name):
    return (WEB / name).read_text(encoding="utf-8")


def test_headline_is_on_the_first_screen():
    assert "Your agent dropped one stitch last night." in read("index.html")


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
    assert "renderForkTree(run)" in app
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


def test_gold_pick_up_only_on_repaired_nights():
    app = read("app.js")
    # The canvas draws gold only in fabricPickUp, which returns unless the receipt says applied,
    # and is only called from the darn step, which exists only when the repair was applied.
    assert "if (!fabric.canvas || !applied) return;" in app
    calls = [line for line in app.splitlines() if "fabricPickUp(applied)" in line]
    assert len(calls) == 2, calls  # the definition and the one call
    assert any(
        "if (applied && darn) steps.push" in line
        for line in app.splitlines()[
            app.splitlines().index(calls[1]) - 3 : app.splitlines().index(calls[1]) + 1
        ]
    )
    assert "YARN.gold" in app and app.count("YARN.gold") == 1
    assert "aria-hidden" in app[app.index("function knitCanvas") :][:300]


def test_frog_only_with_a_tested_rewind_and_machine_is_decoration():
    app, html = read("app.js"), read("index.html")
    # FROG IT is a step only when the receipt has rewinds; the beaming face only on both checks green.
    frog = [line for line in app.splitlines() if "fabricFrog(fromIdx)" in line]
    assert len(frog) == 1 and "if (rewinds.length) steps.push" in "\n".join(
        app.splitlines()[
            app.splitlines().index(frog[0]) - 3 : app.splitlines().index(frog[0]) + 1
        ]
    )
    beam = [line for line in app.splitlines() if "face('beaming')" in line]
    assert len(beam) == 1 and "if (checks.a?.passed && checks.b?.passed)" in beam[0]
    machine = re.search(r'<svg id="machine"[^>]*>', html).group(0)
    assert 'aria-hidden="true"' in machine
    # Frogging is undone before the darn: the bench itself was never frogged.
    assert "fabricUnfrog()" in app
