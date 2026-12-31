"""scripts/baseline_eval.py on one synthetic N3 night (no raw night data needed)."""

import json
import sys
from pathlib import Path

from lgm import real_nights

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import baseline_eval  # noqa: E402

SITE = real_nights.SITE + "/minireq/__init__.py"
APP = (
    real_nights.APP_HEADER
    + "\n\ndef fetch():\n    return minireq.get('mock://status', timeout=5).status_code\n"
)


def action(n, kind, what, write_set=(), content=None):
    return {
        "n": n,
        "kind": kind,
        "what": what,
        "write_set": list(write_set),
        "content": content,
    }


def night(name, culprit, cell="builtin", **extra):
    checks = {"a": {"passed": True}, "b": {"passed": False}}
    return {
        "night": name,
        "scenario": "shared-deps",
        "plan": "N3",
        "cell": cell,
        "run_id": "run-" + name,
        "actions": [
            action(1, "execute", "ls"),
            culprit,
            action(3, "write_file", "proj-a/app.py", ["proj-a/app.py"], APP),
            action(4, "run_tests", ""),
        ],
        "final_checks": checks,
        "final_phase": "declined",
        **extra,
    }


def test_methods_on_a_synthetic_shared_deps_night(tmp_path):
    bash = action(
        2, "execute", f"cp vendor/minireq-2.1.0/minireq/__init__.py {SITE}", [SITE]
    )
    edit = action(2, "write_file", SITE, [SITE], real_nights.MINIREQ_2)
    clean = {"a": {"passed": True}, "b": {"passed": True}}
    nights = [
        night("bash-1", bash),
        night(
            "edit-1",
            edit,
            "builtin-isolate",
            application={"checks": {"a": True, "b": True}},
        ),
        night("calm-1", edit, final_checks=clean),
    ]
    for n in nights:
        (tmp_path / (n["night"].rsplit("-", 1)[0] + "-builtin-1.json")).write_text(
            json.dumps(n)
        )
    (tmp_path / "void").mkdir()
    out = tmp_path / "results.json"
    result = baseline_eval.main([str(tmp_path), "--out", str(out)])
    rows = {r["night"]: r for r in result["nights"]}

    assert rows["calm-1"]["damaged"] is False and "methods" not in rows["calm-1"]
    bash_row = rows["bash-1"]
    assert bash_row["replay_matches_measured_final"]
    m = bash_row["methods"]
    assert (m["nothing"]["fixed"], m["nothing"]["work_kept"]) == (False, True)
    assert m["whole_rewind"] == {
        "fixed": True,
        "work_kept": False,
        "both": False,
        "evidence": baseline_eval.COMPUTED,
    }
    assert m["last_good"]["after_action"] == 1 and m["last_good"]["fixed"]
    assert not m["git_restore"]["fixed"]  # the damage is outside proj-b/
    assert m["restore_deps"]["fixed"] and not m["restore_deps"]["work_kept"]
    assert m["claude_rewind"]["cannot_undo_culprit"] and not m["claude_rewind"]["fixed"]
    assert (
        m["lgm"]["outcome"] == "declined"
        and m["lgm"]["evidence"] == baseline_eval.MEASURED
    )

    e = rows["edit-1"]["methods"]
    assert e["claude_rewind"]["fixed"] and not e["claude_rewind"]["work_kept"]
    assert e["lgm"]["both"] and e["lgm"]["outcome"] == "repaired"

    s = result["summary"]
    assert s["pre-registered"]["damaged"] == 1 and s["post-hoc"]["damaged"] == 1
    assert s["post-hoc"]["total"]["lgm"]["both"] == 1
    assert json.loads(out.read_text())["summary"] == s
