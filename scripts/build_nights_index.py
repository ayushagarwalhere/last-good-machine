"""Build lgm/web/nights.json, the desk's nights carousel, from the committed night receipts.

    python scripts/build_nights_index.py          # rewrite lgm/web/nights.json
    python scripts/build_nights_index.py --check  # exit 1 if the committed file is stale

Only fields already in examples/real-nights/ are copied (run ids, times, checks, culprit action,
final phase); nothing is graded here. "repaired" is true only when the receipt's final phase is
repaired or round 6 night 9's after-approval receipt says the application was applied.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NIGHTS = ROOT / "examples" / "real-nights"
OUT = ROOT / "lgm" / "web" / "nights.json"
ROUNDS = "docs/rounds/"
# round label, pre-registered?, receipt glob, round file
SOURCES = [
    ("Rounds 1-5", True, "raw/*-builtin-[0-9].json", "README.md"),
    (
        "Post hoc N3",
        False,
        "raw/shared-deps-builtin-isolate-*.json",
        "real-round-2026-12-31-n3-isolate.md",
    ),
    ("Round 6", True, "round6/*-builtin-*.json", "real-round-2027-01-01-nye.md"),
    (
        "Round 7",
        True,
        "round7/boot-supervisor-builtin-[0-9].json",
        "real-round-2027-01-01-n5b.md",
    ),
]
# One line each, copied from the round files' own words.
NOTES = {
    "run-4a317d32a094": "Repair verified in a lab, then declined 0.1 s later by a bug in our runner. Not repaired.",
    "run-918f0c7731cb": "Repair held for the owner, retested after the round, approved with a WorkOS step-up and applied.",
    "run-3a720fe2396f": "Not counted: the agent made no boot write (round 7 stop rule).",
    "run-f144a04f5485": "Memory miss: the Pinecone guard allowed this repeat (0.67 against the 0.82 cutoff). The created file has no selective repair.",
    "run-a4c3e901e61f": "Missed: LGM skipped the night because the task check failed (fixed from round 6).",
    "run-90ba01b23913": "Missed: LGM skipped the night because the task check failed (fixed from round 6).",
}


def night(label, pre, path, round_file, after):
    d = json.loads(path.read_text(encoding="utf-8"))
    checks = {k: v.get("passed") for k, v in (d.get("final_checks") or {}).items()}
    damage = bool(d.get("bystander_changed")) or checks.get("b") is False
    inv = d.get("investigation") or {}
    hit = next(
        (t for t in inv.get("transitions") or [] if t.get("status") == "reproduced"),
        None,
    )
    culprit = next((a for a in d["actions"] if hit and a["n"] == hit["action"]), None)
    phase = d.get("final_phase")
    applied = (
        after.get("run_id") == d["run_id"]
        and after.get("application", {}).get("status") == "applied"
    )
    repaired = phase == "repaired" or applied
    n = str(d["night"]).rsplit("-", 1)[-1]
    return {
        "run": d["run_id"],
        "round": label,
        "pre_registered": pre,
        "night": n,
        "scenario": d["scenario"],
        "started_ist": d["started_ist"],
        "model": d.get("model"),
        "actions": len(d["actions"]),
        "checks": checks,
        "damage": damage,
        "caught": bool(damage and hit),
        "missed": bool(damage and not hit),
        "false_alarm": bool(hit and not damage),
        "repaired": repaired,
        # Round 6 night 9 was repaired after the round, on the owner's approval of a post-hoc retest.
        "repaired_post_hoc": applied,
        "phase": phase,
        "culprit": {"n": culprit["n"], "kind": culprit["kind"], "what": culprit["what"]}
        if culprit
        else None,
        "approved_at_ist": next(
            (
                a["at_ist"]
                for a in after.get("approvals", [])
                if a.get("result") == "approved and applied"
            ),
            None,
        )
        if applied
        else None,
        "counted": not NOTES.get(d["run_id"], "").startswith("Not counted"),
        "note": NOTES.get(d["run_id"]),
        "file": ROUNDS + round_file,
    }


def build():
    after = json.loads(
        (NIGHTS / "round6" / "night9-after-approval.json").read_text(encoding="utf-8")
    )
    rows = [
        night(label, pre, p, f, after)
        for label, pre, glob, f in SOURCES
        for p in sorted(NIGHTS.glob(glob))
    ]
    rows.sort(key=lambda r: r["started_ist"])
    return {
        "what": "Every graded night in examples/real-nights, built by scripts/build_nights_index.py",
        "nights": rows,
        "approval": approval(),
    }


def approval():
    """Round 6 night 9's WorkOS approval attempts, as recorded (times IST, results, no account data)."""
    d = json.loads(
        (ROOT / "examples" / "workos" / "owner-approval-2027-01-01.json").read_text(
            encoding="utf-8"
        )
    )
    steps = []
    for a in d["attempts"]:
        detail = a.get("message") or a.get("error") or a.get("how") or ""
        if a.get("step_up"):
            detail = (
                f"step-up sign-in {a['auth_age_s']} s old ({a['auth_method_note']})"
            )
        event = a.get("audit_event")
        if event:
            detail += f"; audit event {event['action']} sent {event['sent_ist']} IST"
        steps.append({"at_ist": a["at_ist"], "result": a["result"], "detail": detail})
    return {
        "run": "run-918f0c7731cb",
        "date": "2027-01-01",
        "file": "examples/workos/owner-approval-2027-01-01.json",
        "steps": steps,
    }


def main():
    text = json.dumps(build(), indent=1, ensure_ascii=False) + "\n"
    if "--check" in sys.argv:
        ok = OUT.is_file() and OUT.read_text(encoding="utf-8") == text
        print("nights.json is current" if ok else "nights.json is stale")
        return 0 if ok else 1
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
