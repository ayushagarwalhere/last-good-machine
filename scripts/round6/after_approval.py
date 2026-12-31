"""Round 6, night 9 after the round: the owner's approvals, the retest, the apply and the follow-up session,
as one receipt. Reads the controller journal read-only; writes LGM_NIGHTS_OUT/night9-after-approval.json.
python scripts/round6/after_approval.py   (then scripts/export_real_nights.py redacts it into the repo)"""
import json, os, sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

OUT = Path(os.environ["LGM_NIGHTS_OUT"])
RUN = "run-918f0c7731cb"
IST = timezone(timedelta(hours=5, minutes=30))


def ist(at):
    return datetime.fromisoformat(at.replace("Z", "+00:00")).astimezone(IST).isoformat(timespec="seconds")


db = sqlite3.connect(f"file:{(OUT / 'state/controller/journal.sqlite3').as_posix()}?mode=ro", uri=True)
get = lambda kind, id: json.loads(db.execute("SELECT body FROM objects WHERE kind=? AND id=?", (kind, id)).fetchone()[0])
events = [(k, json.loads(b)) for k, b in db.execute("SELECT kind, body FROM events WHERE run_id=? ORDER BY seq", (RUN,))]
run, failed, done = get("run", RUN), get("job", "job-6fab0ae581c3"), get("job", "job-31225b20d8b0")
retest = next(b for k, b in events if k == "retested")
appl, who, inc = run["application"], run["approved_by"], run["incident"]
cases = lambda checks: {k: {c["name"]: c["passed"] for c in v["cases"]} for k, v in checks.items()}
receipt = {
    "round": "6", "night": 9, "run_id": RUN, "post_hoc": True,
    "approvals": [
        {"at_ist": "2027-01-01T01:06", "result": "refused", "journaled": False,
         "source": "the owner's screen recording (not committed)",
         "message": "You signed in, but WorkOS does not list this account as admin in this desk's organization (role: not a member). Nothing was changed.",
         "why_not_journaled": "the refusal came from the sign-in path, which had no run id; fixed after the round (finish_login journals it against the pending run)"},
        {"at_ist": "2027-01-01T01:08", "result": "operator added the owner's WorkOS user to the LGM organization as admin",
         "source": "operator, WorkOS API POST /user_management/organization_memberships (role admin)"},
        {"at_ist": ist(failed["started_at"]), "result": "approved, apply refused", "job": failed["id"], "job_status": failed["status"],
         "error": failed["error"], "proposal_id": "proposal-07c71529690b", "workbench_written": False},
        {"at_ist": ist(who["at"]), "result": "approved and applied", "job": done["id"], "job_status": done["status"],
         "proposal_id": appl["proposal_id"], "via": who["via"], "step_up": who["step_up"], "auth_method": who["auth_method"],
         "auth_age_s": who["auth_age_s"], "proposal_sha256": who["proposal_sha256"], "name": who["name"]},
    ],
    "retest": {"at_ist": ist(retest["at"]), "proposal_id": retest["proposal_id"], "added": sorted(retest["added"]),
               "removed": len(retest["removed"]), "changed": len(retest["changed"]),
               "old_final_checkpoint": retest["old_final_checkpoint"], "new_final_checkpoint": retest["new_final_checkpoint"],
               "proposals": [{"id": p["id"], "status": p["status"], "reason": p.get("reason")} for p in run["proposals"] if "target" not in p["proposal"]]},
    "application": {"id": appl["id"], "status": appl["status"], "started_ist": ist(appl["started_at"]), "finished_ist": ist(appl["finished_at"]),
                    "duration_ms": appl["duration_ms"], "changed_files": appl["verification"]["changed_files"],
                    "sources_intact": appl["verification"]["sources_intact"],
                    "checks": cases(appl["verification"]["checks"]), "repeat_checks": cases(appl["repeat_checks"])},
    "workos_audit": [{"action": b["action"], "occurred_ist": ist(b["occurred_at"]), "status": b["status"]}
                     for k, b in events if k == "workos_audit" and b["occurred_at"] >= "2026-12-31T19"],
    "phase": run["phase"],
    "incident": {"id": inc["id"], "status": inc["status"], "summary": inc["summary"],
                 "guard": {k: inc["guard"][k] for k in ("resource", "status", "override")}},
    "memory_status": run["memory_status"], "box_folder_created": bool(run.get("box_folder")),
    "pinecone_index": run.get("pinecone_index", {}).get("status"), "delivery": run.get("delivery"),
    "follow_up": json.loads((OUT / "night9-follow-up.json").read_text()),
    "workbench": {"name": run["machine"], "destroyed_ist": "2027-01-01T01:46:30", "sprites_left": ["lgm-controller-main"]},
}
(OUT / "night9-after-approval.json").write_text(json.dumps(receipt, indent=1))
print("wrote", OUT / "night9-after-approval.json")
