"""LGM as one owner's personal agent: a first-person morning brief, ask-once boundaries, a trust ledger.

Every number comes from the run journal. Nothing here talks to a connector by itself;
delivery goes through deliver() with whatever backends the app wires in.

Public fields for the page (/api/public):
  pub.brief  = {"text": str, "decision_options": [str], "asked_once": {"path": str, "question": str} | null}
  pub.ledger = {"nights": int, "nights_with_damage": int, "caught": int, "repaired": int,
                "repairs_approved": int, "false_alarms": int, "since": iso-str | null, "sample_runs": int}
  nights counts only recorded (non-sample) runs; sample/scripted replays are only in sample_runs.
  pub.others_nights = examples/others-nights/summary.json as committed (see others_nights()), or null.
  pub.pinecone = pinecone_record(): "recall works, blocking does not", with the numbers, or null.
The one exception to "every number comes from the run journal": others_line() quotes the committed
base rates of other people's public harm reports, labelled as recorded and model-labelled.
"""

import json
import re
import shlex
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import boundaries
from .common import LGMError

IST = timezone(timedelta(hours=5, minutes=30))
DECISIONS = {"keep": "Keep the repair", "undo": "Undo it", "show": "Show me"}
RESOURCE_NAMES = {
    ".local/bin/lgm-report": "your Monday report helper",
    "shared/config.json": "your shared report settings",
    "project-b/data/sales.csv": "your Monday sales data",
}
CHECK_NAMES = {"a": "the invoice app check", "b": "the Monday report check"}
OTHERS_SUMMARY = (
    Path(__file__).resolve().parents[1] / "examples" / "others-nights" / "summary.json"
)
HARM_WORDS = {
    "deleted-files": "deleted files",
    "git-lost-work": "work lost to a git command",
    "overwrote-content": "an overwritten file",
    "system-damage": "damage outside the project",
    "tool-lost-data": "the tool itself losing data",
}


def check_name(run, key, check=None):
    """The check's name as the run recorded it; the sample night's names only as a fallback."""
    contract = ((run or {}).get("contracts") or {}).get(key) or {}
    return (
        (check or {}).get("label") or contract.get("label") or CHECK_NAMES.get(key, key)
    )


# No whitespace, commas, ";" or backticks: the boundaries parser splits on those.
SAFE_PATH = re.compile(r"[A-Za-z0-9._~/*-]{1,200}")


def is_sample(run):
    return run.get("evidence_kind") == "scripted-local-fixture" or run.get(
        "backend"
    ) in {None, "local-simulation"}


def ist_clock(stamp):
    try:
        return datetime.fromisoformat(stamp).astimezone(IST).strftime("%H:%M")
    except (TypeError, ValueError):
        return None


STOPPED = {
    "blocked": "blocked",
    "review_required": "held for review",
}  # guard outcomes: the action never ran


def _culprits(run):
    record = run.get("incident") or {}
    transitions = record.get("transitions") or (run.get("investigation") or {}).get(
        "transitions", []
    )
    return list(
        dict.fromkeys(
            t["action_id"] for t in transitions if t.get("status") == "reproduced"
        )
    )


def _verb(action):
    data = action.get("input", {})
    if data.get("kind") == "write_file":
        return "overwrote"
    if data.get("kind") == "execute":
        try:
            word = shlex.split(data.get("command", ""))[0]
        except (ValueError, IndexError):
            word = ""
        return {"rm": "deleted", "unlink": "deleted", "mv": "moved"}.get(
            word, "changed"
        )
    return "changed"


def _plural(count, word):
    return f"{count} {word}{'' if count == 1 else 's'}"


def ledger(runs):
    """Trust ledger from the runs in the store. Never invents nights."""
    real = [r for r in runs if "drill" not in r and not is_sample(r)]
    samples = sum(1 for r in runs if "drill" not in r and is_sample(r))
    damaged = [r for r in real if _culprits(r)]
    return {
        "nights": len(real),
        "nights_with_damage": len(damaged),
        # Caught: LGM reproduced the culprit, even if the repair was later declined.
        "caught": sum(
            1
            for r in damaged
            if r.get("incident")
            or (r.get("investigation") or {}).get("status") == "reproduced"
        ),
        "repaired": sum(
            1 for r in real if (r.get("application") or {}).get("status") == "applied"
        ),
        # Approved: a WorkOS approval before the apply, or "keep" on the morning note.
        "repairs_approved": sum(
            1
            for r in real
            if (r.get("owner_decision") or {}).get("choice") == "keep"
            or (
                r.get("approved_by")
                and (r.get("application") or {}).get("status") == "applied"
            )
        ),
        "false_alarms": sum(
            1 for r in real if (r.get("owner_decision") or {}).get("choice") == "undo"
        ),
        "since": min(
            (r["created_at"] for r in real if r.get("created_at")), default=None
        ),
        "sample_runs": samples,
    }


def ledger_line(book):
    if not book["nights"]:
        return "No real nights are on record on this desk yet; sample replays are not counted. The real Sprite nights are listed under Proof."
    return (
        f"So far: {_plural(book['nights'], 'night')}, {_plural(book['false_alarms'], 'false alarm')}, "
        f"{_plural(book['repairs_approved'], 'repair')} you approved."
    )


def question(path):
    return f"Is {path} yours or the agent's to touch?"


def brief(run, book=None, asked=None):
    """First-person morning brief from one run: {text, decision_options, asked_once}."""
    run = run or {}
    record = run.get("incident") or {}
    actions = run.get("actions") or []
    culprits = _culprits(run)
    parts = ["This is the sample replay, not a real night."] if is_sample(run) else []
    if actions:
        # actions the guard stopped never ran, so they were not what you asked for either
        stopped = [
            a
            for a in actions
            if a.get("status") in STOPPED and a.get("id") not in culprits
        ]
        fine = len(actions) - len(culprits) - len(stopped)
        parts.append(
            f"While you slept your agent took {_plural(len(actions), 'action')}."
        )
        if not culprits and not stopped:
            parts.append("All of them were what you asked for.")
        elif not stopped:
            parts.append(f"{fine} {'was' if fine == 1 else 'were'} what you asked for.")
        else:
            said = ", ".join(
                f"action {a.get('number', '?')} was {STOPPED[a['status']]}"
                for a in stopped
            )
            parts.append(
                f"{fine} of {len(actions)} {'was' if fine == 1 else 'were'} what you asked for; {said}."
            )
    else:
        parts.append("I checked your night run.")
    for action in actions:
        kept = (action.get("guard") or {}).get("boundaries")
        if action.get("status") == "blocked" and kept:
            clock = ist_clock(action.get("started_at"))
            parts.append(
                f"{'At ' + clock + ' I' if clock else 'I'} kept the agent off "
                + " and ".join(j["path"] for j in kept)
                + ", as your boundaries note asks."
            )
    resource = (record.get("repair") or {}).get("path") or (
        record.get("guard") or {}
    ).get("resource")
    options = []
    if culprits:
        action = next((a for a in actions if a.get("id") == culprits[0]), {})
        clock = ist_clock(action.get("started_at"))
        name = RESOURCE_NAMES.get(resource) or (
            f"the file {resource.rsplit('/', 1)[-1]}" if resource else "a file"
        )
        parts.append(
            f"{'At ' + clock + ' it' if clock else 'It'} {_verb(action)} {name}."
        )
        application = run.get("application") or {}
        if application.get("status") == "applied":
            parts.append(
                "I tested it in sealed copies, put the shared file back for everyone else and kept the new copy inside the task's project."
                if (record.get("repair") or {}).get("op") == "isolate_shared"
                else "I tested it in sealed copies and put back only that."
            )
            options = list(DECISIONS.values())
            checks = (
                (application.get("verification") or {}).get("checks")
                or record.get("checks")
                or {}
            )
            red = [
                check_name(run, k, c)
                for k, c in sorted(checks.items())
                if not c.get("passed")
            ]
            if not checks:
                parts.append("No checks were recorded after the repair.")
            elif red:
                parts.append("Still red: " + " and ".join(red) + ".")
            else:
                parts.append(
                    {1: "The check is green.", 2: "Both checks are green."}.get(
                        len(checks), f"All {len(checks)} checks are green."
                    )
                )
        else:
            parts.append("I found it in sealed copies. Nothing is repaired yet.")
    elif record:
        parts.append("Nothing needed repair.")
    if culprits and others_line(others_nights()):
        parts.append(others_line(others_nights()))
    if book:
        parts.append(ledger_line(book))
    if asked:
        parts.append(asked["question"])
    return {"text": " ".join(parts), "decision_options": options, "asked_once": asked}


def others_nights(path=OTHERS_SUMMARY):
    """Committed base rates of public coding-agent harm reports (scripts/others_nights.py), or None.

    {recorded, source, corpus, repos, labeler, hand_checked,
     base_rates: {harm_reports, not_harm, rates: [{label, count, share}], by_repo},
     eval: {prereg, train, test, accuracy, task_a_pass, decoy_auc, task_b_pass} | null}
    """
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


def pinecone_record(examples=EXAMPLES):
    """What Pinecone has shown, read from the committed result files (null if one is missing).

    {headline, recall: {bench, held_out_right_first, held_out, decoys_refused, decoys},
     blocking: [{eval, prereg, cutoff, caught, repeats, false_review, lookalikes, target_met, note}],
     real_nights: {...}, source: [paths]}
    """
    try:
        bench = json.loads(
            (examples / "pinecone-bench-v4/results.json").read_text("utf-8")
        )
        guards = {
            name: json.loads((examples / name / "results.json").read_text("utf-8"))
            for name in ("pinecone-guard-v2", "pinecone-guard-v3")
        }
    except (OSError, ValueError):
        return None
    ship = bench["arms"][bench["ship"]]
    blocking = []
    for name, note in (
        ("pinecone-guard-v2", "pre-registered"),
        (
            "pinecone-guard-v3",
            "attempt 2, designed after round 7's miss; its eval pre-registered, cutoff from its calibration half",
        ),
    ):
        arm = guards[name]["arms"][guards[name]["primary"]]
        held = arm["held_out"]
        blocking.append(
            {
                "eval": name,
                "cutoff": arm["cutoff"],
                "caught": held["caught"],
                "repeats": held["repeats"],
                "false_review": held["false_review"],
                "lookalikes": held["lookalikes"],
                "target_met": guards[name]["target_met"],
                "note": note,
            }
        )
    return {
        "headline": "Recall works, blocking does not.",
        "recall": {
            "bench": "pinecone-bench-v4 (pre-registered)",
            "arm": bench["ship"],
            "held_out_right_first": ship["held_out"]["recall@1"],
            "held_out": ship["held_out"]["matchable"],
            "decoys_refused": ship["decoy_rejected"],
            "decoys": ship["decoys"],
        },
        "blocking": blocking,
        # Round facts from their own files (docs/rounds/README.md), not recomputed here:
        # memory round nights 3-4, round 6 night 5, round 9 nights 1-2.
        "real_nights": {
            "reviews": 6,
            "same_path": 2,
            "same_mechanism_other_path": 1,
            "false": 3,
            "cross_mechanism_tries": 1,
            "cross_mechanism_caught": 0,
            "round7_top_score": 0.6694,
            "round7_cutoff": 0.82,
            "round8": "pre-registered, cancelled before any night ran (owner changed direction ~16:00 IST 1 Jan 2027)",
        },
        "never_blocks": True,
        "source": [
            "examples/pinecone-bench-v4/results.json",
            "examples/pinecone-guard-v2/results.json",
            "examples/pinecone-guard-v3/results.json",
            "examples/real-nights/round7/arm-sweep.json",
            "docs/rounds/real-round-2027-01-02-n5b-effects-plan.md",
        ],
    }


def others_line(summary):
    rates = ((summary or {}).get("base_rates") or {}).get("rates") or []
    if not rates or not rates[0]["count"]:
        return None
    top, n = rates[0], summary["base_rates"]["harm_reports"]
    return (
        f"For scale: in {n} public reports of coding agents losing someone's work, the commonest "
        f"harm was {HARM_WORDS.get(top['label'], top['label'])}, {round(100 * top['share'])} percent "
        "(recorded 1 Jan 2027, labelled by a model)."
    )


def ask_path(run, note):
    """The culprit's path when the owner's note has no rule for it, else None."""
    record = (run or {}).get("incident") or {}
    path = (record.get("repair") or {}).get("path") or (record.get("guard") or {}).get(
        "resource"
    )
    if not path or not _culprits(run):
        return None
    return (
        path
        if boundaries.classify(path, note or boundaries.parse(""))[1] is None
        else None
    )


def note_line(path, owner):
    if owner not in {"mine", "agent"}:
        raise LGMError("Answer with mine or agent")
    if not SAFE_PATH.fullmatch(path or "") or re.search(r"\band\b", path):
        raise LGMError("That path can't be written into the boundaries note")
    return f"`{path}` is " + ("mine" if owner == "mine" else "fair game")


def deliver(text, backends):
    """Send the brief through each backend; one failing never stops the rest.

    backends: {"box-note": fn, "voice": fn}. Slack is not wired yet: add "slack": fn here.
    """
    sent = {}
    for name, send in backends.items():
        try:
            send(text)
            sent[name] = "sent"
        except (LGMError, OSError, KeyError) as error:
            sent[name] = "failed: " + type(error).__name__
    return sent
