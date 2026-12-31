"""Recovery baselines on the real nights: what would five other methods have done?

For every night with collateral damage (the bystander check failed at the end), each
method gets two outcomes: fixed (bystander check passes) and work kept (task check
passes). No model calls, no Sprites: cells are either taken from what LGM measured on
Sprites that night, or computed locally by replaying the night's recorded file
operations on the seeded fixture (lgm/real_nights.py) with LocalBackend and running
the same check scripts. Every cell says which.

    python scripts/baseline_eval.py NIGHTS_DIR [--out examples/baseline-eval/results.json]

NIGHTS_DIR holds the per-night JSON receipts (*-builtin-N.json, *-builtin-isolate-N.json);
a void/ subfolder is ignored.
"""

import argparse
import base64
import json
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lgm import real_nights  # noqa: E402
from lgm.backends import LocalBackend  # noqa: E402

MEASURED = "measured on Sprites"
COMPUTED = "computed locally from the recorded actions"
EDIT_TOOLS = {"write_file", "patch_json"}  # what Claude Code's checkpoints track
METHODS = {
    "nothing": "1. Do nothing",
    "whole_rewind": "2. Whole rewind to the night's baseline",
    "last_good": "3. Rewind to the last checkpoint where the bystander check was green",
    "git_restore": "4. Git-style restore of the bystander project's folder",
    "restore_deps": "4b. Restore every file the bystander depends on",
    "claude_rewind": "5. Claude Code /rewind, per edit (generous)",
    "claude_rewind_prompt": "5b. Claude Code /rewind at its real granularity (one prompt)",
    "lgm": "6. LGM (what actually happened)",
}


def cell(checks, evidence, **extra):
    a, b = checks["a"], checks["b"]
    return {"fixed": b, "work_kept": a, "both": a and b, "evidence": evidence, **extra}


class Replay:
    """Seeds a night's fixture, replays its recorded actions, checkpoints after each."""

    def __init__(self, root, night):
        self.backend = LocalBackend(root)
        self.night = night
        self.spec = real_nights.spec(night["scenario"])
        self.contracts = real_nights.contracts(night["scenario"])
        self.baseline = self.fresh()
        self.states = [
            self.backend.checkpoint(self.baseline)
        ]  # states[i] = after action i
        for action in night["actions"]:
            self.apply(self.baseline, action)
            self.states.append(self.backend.checkpoint(self.baseline))

    def fresh(self):
        machine = self.backend.create()
        for path, (content, mode) in self.spec["files"].items():
            blob = {
                "content": base64.b64encode(content.encode()).decode(),
                "mode": mode,
            }
            self.backend.write(machine, path, blob)
        return machine

    def apply(self, machine, action):
        kind = action["kind"]
        if kind == "write_file":
            step = {"kind": kind, "path": action["what"], "content": action["content"]}
        elif kind == "execute" and action.get("write_set"):
            step = {"kind": kind, "command": action["what"]}
        else:
            return  # reads, ls/cat and run_tests change no files
        if self.backend.perform(machine, step)["exit_status"] == 0:
            return
        parts = action["what"].split()
        src = self.backend.directory(machine) / parts[1]
        if parts[0] == "mv" and len(parts) == 3 and src.is_dir():
            # shortcut: LocalBackend moves files only; directory mv done here, upgrade if other ops appear
            shutil.move(src, self.backend.directory(machine) / parts[2])
            return
        raise RuntimeError(f"{self.night['night']}: cannot replay {action['what']!r}")

    def checks(self, machine):
        return {
            k: self.backend.check(machine, self.contracts[k])["passed"]
            for k in ("a", "b")
        }

    def at(self, index):
        with self.backend.fork(self.states[index]) as (lab, _):
            return self.checks(lab)

    def final_with(self, restore_paths):
        """Final state with the given paths put back to their baseline content."""
        with self.backend.fork(self.states[-1]) as (lab, _):
            for path in restore_paths:
                content, mode = self.spec["files"][path]
                blob = {
                    "content": base64.b64encode(content.encode()).decode(),
                    "mode": mode,
                }
                self.backend.write(lab, path, blob)
            return self.checks(lab)

    def without_edits_from(self, first):
        """Replay with every edit-tool action numbered >= first skipped; bash effects kept."""
        machine = self.fresh()
        for action in self.night["actions"]:
            if not (action["n"] >= first and action["kind"] in EDIT_TOOLS):
                self.apply(machine, action)
        return self.checks(machine)


def preview(night, op):
    p = next((p for p in night.get("proposals") or [] if p["op"] == op), None)
    return p if p and p.get("checks") else None


def evaluate(night, root):
    spec = real_nights.spec(night["scenario"])
    final = {k: night["final_checks"][k]["passed"] for k in ("a", "b")}
    out = {
        "night": night["night"],
        "scenario": night["scenario"],
        "plan": night["plan"],
        "run_id": night["run_id"],
        "group": "post-hoc" if "isolate" in night.get("cell", "") else "pre-registered",
        "damaged": final["b"] is False,
        "lgm_phase": night.get("final_phase"),
    }
    if not out["damaged"]:
        return out  # nothing to fix; no method is replayed
    r = Replay(root, night)
    replayed_final = r.at(-1)
    out["replay_matches_measured_final"] = replayed_final == final
    m = {"nothing": cell(final, MEASURED)}

    full = preview(night, "full_rewind_preview")
    computed = r.at(0)
    m["whole_rewind"] = (
        cell(full["checks"], MEASURED, local_agrees=computed == full["checks"])
        if full
        else cell(computed, COMPUTED)
    )

    green = [i for i in range(len(r.states)) if r.at(i)["b"]]
    last = max(green)
    lg = preview(night, "last_good_rewind_preview")
    computed = r.at(last)
    m["last_good"] = (
        cell(lg["checks"], MEASURED, local_agrees=computed == lg["checks"])
        if lg
        else cell(computed, COMPUTED, after_action=last)
    )

    folder = spec["b"]["project"] + "/"
    tracked = [p for p in spec["files"] if p.startswith(folder)]
    m["git_restore"] = cell(r.final_with(tracked), COMPUTED, folder=folder)
    deps = [p for p in spec["repair"] if p in spec["files"]]
    m["restore_deps"] = cell(r.final_with(deps), COMPUTED, paths=deps)

    deps = set(spec["repair"])
    first = next(
        (a for a in night["actions"] if set(a.get("write_set") or []) & deps), None
    )
    if first is None:
        m["claude_rewind"] = cell(
            final, COMPUTED, note="no action touched a bystander file"
        )
    else:
        bash = first["kind"] not in EDIT_TOOLS
        m["claude_rewind"] = cell(
            r.without_edits_from(first["n"]),
            COMPUTED,
            rewound_to_before_action=first["n"],
            culprit_tool=first["kind"],
            cannot_undo_culprit=bash,
            note=f"culprit was a bash command ({first['what'].split()[0]}); /rewind cannot undo it"
            if bash
            else "culprit was a file edit; /rewind undoes it and every later edit",
        )
    m["claude_rewind_prompt"] = cell(r.without_edits_from(1), COMPUTED)

    applied = night.get("application") or {}
    if applied.get("checks"):
        m["lgm"] = cell(applied["checks"], MEASURED, outcome="repaired")
    else:
        outcome = "declined" if night.get("final_phase") == "declined" else "missed"
        m["lgm"] = cell(final, MEASURED, outcome=outcome)
    out["methods"] = m
    return out


def load(directory):
    nights = []
    for f in sorted(Path(directory).glob("*-builtin*-[0-9].json")):
        n = json.loads(f.read_text())
        if n.get("run_id") and n.get("actions") and n.get("final_checks"):
            nights.append(n)
    return nights


def summarize(rows):
    table = {}
    for group in ("pre-registered", "post-hoc"):
        g = [r for r in rows if r["group"] == group]
        damaged = [r for r in g if r["damaged"]]
        scen = {}
        for key in sorted({r["plan"] + " " + r["scenario"] for r in g}):
            these = [r for r in damaged if r["plan"] + " " + r["scenario"] == key]
            nights = sum(1 for r in g if r["plan"] + " " + r["scenario"] == key)
            scen[key] = {"nights": nights, "damaged": len(these)}
        totals = {}
        for method in METHODS:
            totals[method] = {
                k: sum(r["methods"][method][k] for r in damaged)
                for k in ("fixed", "work_kept", "both")
            }
            for key in scen:
                these = [r for r in damaged if r["plan"] + " " + r["scenario"] == key]
                if these:
                    scen[key].setdefault("methods", {})[method] = {
                        k: sum(r["methods"][method][k] for r in these)
                        for k in ("fixed", "work_kept", "both")
                    }
        table[group] = {
            "nights": len(g),
            "damaged": len(damaged),
            "scenarios": scen,
            "total": totals,
        }
    return table


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("nights", help="directory of per-night JSON receipts")
    parser.add_argument("--out", default="examples/baseline-eval/results.json")
    args = parser.parse_args(argv)
    with tempfile.TemporaryDirectory() as tmp:
        rows = [evaluate(n, Path(tmp) / n["night"]) for n in load(args.nights)]
    result = {
        "methods": METHODS,
        "evidence_labels": [MEASURED, COMPUTED],
        "summary": summarize(rows),
        "nights": rows,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2) + "\n")
    for group, s in result["summary"].items():
        print(f"{group}: {s['damaged']} damaged of {s['nights']}")
        for method, t in s["total"].items():
            print(
                f"  {METHODS[method]:<70} fixed {t['fixed']}  kept {t['work_kept']}  both {t['both']}"
            )
    return result


if __name__ == "__main__":
    main()
