"""Sprites timings from the 30 real nights (31 Dec 2026), from the committed receipts only.

    python scripts/sprites_timings.py [--raw examples/real-nights/raw] [--out examples/sprites-timings]

No network. Every number is a duration the controller journal recorded while the night ran
(raw/journals/*.json) or, for keep-awake leases, the driver's request log in the receipt
(raw/*.json). Times are wall clock on the desktop driver over the public Sprites API, so each
includes the round trips from that laptop in India to Fly.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from night_bench import stats  # noqa: E402

WORKBENCH_CHECKS = {
    "baseline",
    "agent_check",
    "completed_task",
    "application",
    "application_repeat",
}
LAB_CHECKS = {"checkpoint", "replay", "rewind_preview", "repair_verification"}
STEPS = {
    "rewind_start": "Rewind preview to the night's start (fork a lab from that checkpoint + both checks)",
    "rewind_last_good": "Rewind preview to the last good checkpoint (fork a lab + both checks)",
    "verify_repair": "Repair verification (fork a lab, apply the candidate, both checks twice)",
    "apply": "Apply a verified repair on the workbench + both checks twice",
    "investigate": "Whole investigation (bisect + culprit replay)",
    "final_checks": "End-of-night checks on the workbench (both projects)",
}


def leases(events):
    """Seconds each keep-awake lease was held: POST to the next DELETE on the same path."""
    held, open_at = [], {}
    for e in sorted(events, key=lambda e: e["t"]):
        if e["method"] == "POST":
            open_at.setdefault(e["path"], e["t"])
        elif e["method"] == "DELETE" and e["path"] in open_at:
            held.append(e["t"] - open_at.pop(e["path"]))
    return held


def collect(raw):
    rows = {}

    def add(key, ms):
        if ms is not None:
            rows.setdefault(key, []).append(ms / 1000)

    nights, inherited = 0, []
    for f in sorted(Path(raw).glob("*-builtin-*.json")):
        receipt = json.loads(f.read_text(encoding="utf-8"))
        nights += 1
        for s in leases(receipt.get("keep_awake") or []):
            rows.setdefault("keep_awake_held", []).append(s)
        journal = json.loads(
            (Path(raw) / "journals" / f.name).read_text(encoding="utf-8")
        )
        for run in journal["runs"].values():
            for a in run["actions"]:
                if a["status"] == "complete":
                    add("action_" + a["kind"], a["duration_ms"])
            inv = run.get("investigation") or {}
            for o in inv.get("observed") or []:
                add("lab_test", o["duration_ms"])
                add("lab_born", o["duration_ms"] - o["check_ms"])
                inherited.append(o["policy_inherited"])
            for x in inv.get("replays") or []:
                add("lab_replay", x["duration_ms"])
            for t in run["timings"]:
                add("step_" + t["step"], t["duration_ms"])
        for c in journal["checks"]:
            side = (
                "workbench"
                if c["phase"] in WORKBENCH_CHECKS
                else "lab"
                if c["phase"] in LAB_CHECKS
                else None
            )
            if side:
                add("check_" + side, c["duration_ms"])
    return nights, rows, inherited


LABELS = {
    "action_read_file": "Agent `read_file` (one exec round trip, no checkpoint)",
    "action_write_file": "Agent `write_file` + manifest before/after + **checkpoint create** (POST, then GET to confirm)",
    "action_execute": "Agent `execute` + manifest before/after + **checkpoint create**",
    "action_run_tests": "Agent `run_tests` (task check) + manifest before/after + **checkpoint create**",
    "check_workbench": "One project check on the workbench (exec of the check script)",
    "lab_born": "**Lab born**: fork from a checkpoint (+ confirm) + policy read-back + egress probe (lab test minus its check)",
    "lab_test": "Lab test: lab born + one bystander check (lab delete not included)",
    "lab_replay": "Lab replay test: lab born + replay the culprit action + bystander check",
    "check_lab": "One project check inside a lab",
    **{"step_" + k: v for k, v in STEPS.items()},
    "keep_awake_held": "Keep-awake lease on the controller Sprite, held (POST to DELETE)",
}


def build(raw):
    nights, rows, inherited = collect(raw)
    table = {k: dict(stats(rows[k]), what=LABELS[k]) for k in LABELS if k in rows}
    return {
        "what": "Sprites operation timings from the real nights, seconds",
        "generated_by": "scripts/sprites_timings.py",
        "source": "examples/real-nights/raw (controller journal durations + driver request log)",
        "measured": "31 Dec 2026 03:17-07:18 IST",
        "nights": nights,
        "client": "desktop driver (Windows laptop, India) calling the public Sprites API; every time includes that network latency",
        "labs_policy_read_back_deny_all": f"{sum(1 for v in inherited if v)} of {len(inherited)}",
        "not_measured": [
            "checkpoint create alone (only inside an action's total)",
            "keep-awake request latency (the driver logged request start times only)",
            "egress audit call",
            "workbench or lab delete",
        ],
        "seconds": table,
    }


def markdown(result):
    lines = ["| Operation | n | p50 | p95 | max |", "| --- | --- | --- | --- | --- |"]
    for row in result["seconds"].values():
        lines.append(
            f"| {row['what']} | {row['n']} | {row['p50']:.2f} s | {row['p95']:.2f} s | {row['max']:.2f} s |"
        )
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default=str(ROOT / "examples/real-nights/raw"))
    ap.add_argument("--out", default=str(ROOT / "examples/sprites-timings"))
    args = ap.parse_args()
    result = build(args.raw)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(
        json.dumps(result, indent=1) + "\n", encoding="utf-8"
    )
    print(markdown(result))


if __name__ == "__main__":
    main()
