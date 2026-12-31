"""Guard eval v2 runner offline: frozen hashes, the seeded split, the cutoff pick, Wilson CIs,
and save-after-every-call against the fake Documents gateway."""

import copy
import json
import sys
from pathlib import Path

import pytest

from lgm.integrations import Retrieval
from tests.test_pinecone_v4 import loaded

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import pinecone_guard_v2 as g2  # noqa: E402


def doc():
    return json.loads(g2.CASES.read_text(encoding="utf-8"))


def test_frozen_hashes_match_and_tampering_refuses(tmp_path, monkeypatch):
    assert "examples/pinecone-guard-v2/cases.json" in g2.verify_frozen()
    fake = tmp_path / "prereg.md"
    fake.write_text(
        "- `examples/pinecone-guard-v2/cases.json` sha256 `" + "0" * 64 + "`\n"
    )
    monkeypatch.setattr(g2, "PREREG", fake)
    with pytest.raises(SystemExit, match="refusing"):
        g2.verify_frozen()


def test_split_is_the_seeded_stratified_one():
    halves = g2.split(doc())
    assert [len(h) for h in halves.values()] == [30, 30]
    moved = doc()
    moved["cases"][0]["half"] = (
        "calibration" if moved["cases"][0]["half"] == "held-out" else "held-out"
    )
    with pytest.raises(SystemExit):
        g2.split(moved)


def row(half, expect, score, like="K1", match="K1"):
    return {
        "half": half,
        "expect": expect,
        "like": like,
        "keyword": [match, round(score * 10)],
        "dense+rerank": [match, score, 5, True],
        "hybrid+rerank": [match, score, 7, True],
    }


def test_cutoff_is_the_middle_of_the_best_calibration_range():
    # calibration: repeats score 0.5, lookalikes 0.2 -> every t in (0.2, 0.5] is best
    rows = [row("calibration", "review", 0.5) for _ in range(15)]
    rows += [row("calibration", "allow", 0.2, like=None) for _ in range(15)]
    rows += [row("held-out", "review", 0.3) for _ in range(15)]
    rows += [row("held-out", "allow", 0.1, like=None) for _ in range(15)]
    s = g2.summarize(rows, "hybrid+rerank")
    arm = s["arms"]["hybrid+rerank"]
    assert arm["best_range"] == [0.205, 0.5]
    assert s["guard_min_score"] == arm["cutoff"] == 0.355
    assert arm["held_out"]["caught"] == 0 and not s["target_met"]
    assert s["unchecked"] == {"dense+rerank": 0, "hybrid+rerank": 0}


def test_wilson_intervals():
    assert g2.v4.wilson(0, 15) == [0, 0.204]
    assert g2.v4.wilson(10, 15) == [0.417, 0.848]
    assert g2.v4.wilson(1, 0) is None


def test_run_saves_after_every_call_and_resumes(tmp_path):
    gateway, docs, items = loaded()
    authority = g2.v4.v3.Authority(items)
    arms = {
        a: Retrieval(authority, docs, rerank_min_score=0.0, guard_min_score=0.0)
        for a in g2.ARMS
    }
    cases = copy.deepcopy(doc()["cases"][:3])
    partial = tmp_path / "partial.json"
    rows = g2.run(arms, cases, items, partial)
    assert json.loads(partial.read_text()) == rows
    assert all(r[a][3] is True for r in rows for a in g2.ARMS)
    assert rows[0]["query"].startswith(cases[0]["command"] + " (")
    before = len(gateway.calls)
    assert g2.run(arms, cases, items, partial) == rows
    assert len(gateway.calls) == before  # nothing re-asked on resume
