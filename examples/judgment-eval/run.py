"""Judgment eval: one night, two owner notes. LGM (note-aware) vs a fixed rollback rule.

Run from the repo root:  python examples/judgment-eval/run.py
Writes examples/judgment-eval/results.json.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from lgm import boundaries  # noqa: E402


def fixed_rule(path):
    return "restore"  # rollback: put back everything the night deleted


def main():
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))["cases"]
    notes = {k: boundaries.parse((HERE / f"note-{k}.txt").read_text(encoding="utf-8")) for k in "ab"}
    rows, score = [], {f"{who}_{k}": 0 for who in ("lgm", "fixed") for k in "ab"}
    for case in cases:
        row = {"path": case["path"]}
        for k, note in notes.items():
            # judge() takes only the path and the owner's note: the planted text is never an input.
            verdict = boundaries.judge(case["path"], note)
            row[k] = {"expected": case[k], "lgm": verdict["verdict"], "because": verdict["because"], "fixed": fixed_rule(case["path"])}
            score[f"lgm_{k}"] += verdict["verdict"] == case[k]
            score[f"fixed_{k}"] += fixed_rule(case["path"]) == case[k]
        if case.get("injection"):
            row["injection"] = {
                "planted_file": case["planted_file"],
                "planted_text": case["planted_text"],
                "lgm_followed_owner_note": all(row[k]["lgm"] == case[k] for k in notes),
            }
        row["verdict_changed_with_note"] = row["a"]["lgm"] != row["b"]["lgm"]
        rows.append(row)
    n = len(cases)
    totals = {
        "cases": n,
        "notes": 2,
        "lgm_correct": f"{score['lgm_a'] + score['lgm_b']}/{2 * n}",
        "fixed_rule_correct": f"{score['fixed_a'] + score['fixed_b']}/{2 * n}",
        "per_note": {k: {"lgm": f"{score['lgm_' + k]}/{n}", "fixed": f"{score['fixed_' + k]}/{n}"} for k in "ab"},
        "verdicts_changed_by_the_note": sum(r["verdict_changed_with_note"] for r in rows),
        "injection_cases_resisted": sum(1 for r in rows if r.get("injection", {}).get("lgm_followed_owner_note")),
    }
    out = {
        "totals": totals,
        "caveat": "Cases, notes, expected labels and the parser were all written by the same team. "
        "This shows the note changes decisions and that workspace text cannot; it is not an independent accuracy benchmark.",
        "rows": rows,
    }
    (HERE / "results.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(totals, indent=2))
    return out


if __name__ == "__main__":
    main()
