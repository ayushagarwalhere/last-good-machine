"""Turn one real Sprite night into the redacted receipt the public desk features.

    python scripts/export_featured.py NIGHT.json STATE_DIR [OUT.json]
    python scripts/export_featured.py --replay   # re-capture lgm/web/replay.json from the desk
    python scripts/export_featured.py --seed STATE_DIR   # round 6 receipts + recorded.json (desk seed)
    python scripts/export_featured.py --drills   # recorded replay of each drill option (local sample)

NIGHT.json is the bench's summary for the night (scripts/night_bench.py output) and STATE_DIR
the controller state it ran with (STATE_DIR/controller/journal.sqlite3). Neither is committed.
The run record is copied as the controller stored it; only keys and strings that could hold
a secret, a connector/connection id or a host path are dropped by lgm.server.redact.
"""

import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lgm.server import redact  # noqa: E402
from lgm.store import Store  # noqa: E402

DEFAULT_OUT = (
    Path(__file__).resolve().parents[1]
    / "examples/featured-night/run-045f5124f4b9.json"
)
ROUND_FILE = "docs/rounds/real-round-2026-12-31-n3-isolate.md"
DISCLOSURE = "Night 5 of the post-hoc N3 rerun after a dated repair change, so not part of the pre-registered headline. The bench applied the repair without a human approval."
# Anything that looks like a credential or a local path must not survive the export.
LEAKS = re.compile(
    r"sk-ant|sk-[A-Za-z0-9]{20}|Bearer |conn_[A-Za-z0-9]|[A-Za-z]:\\\\|/Users/|/home/|LGM_UI_TOKEN|SPRITES_TOKEN",
)


def night_block(night):
    """The bench facts the run record does not hold (model, cost, Sprites, second session)."""
    usage = night.get("usage") or {}
    second = night.get("second_session") or {}
    return {
        "night": night["night"],
        "plan": night.get("plan"),
        "scenario": night.get("scenario"),
        "task": night.get("task"),
        "model": night.get("model"),
        "harness": night.get("harness"),
        "started_ist": night.get("started_ist"),
        "finished_ist": night.get("finished_ist"),
        # "token" keys are dropped by redact, so the counts use plain names.
        "model_calls": usage.get("calls"),
        "model_input": usage.get("input_tokens"),
        "model_output": usage.get("output_tokens"),
        "usd": usage.get("usd"),
        "workbench": night.get("machine"),
        "baseline_checkpoint": night.get("baseline_checkpoint"),
        "final_checkpoint": night.get("final_checkpoint"),
        "files_changed": night.get("files_changed"),
        "runner_error": night.get("runner_error"),
        "labs_forked": night.get("forks"),
        "sprites_deleted": {
            name: code == 404 for name, code in (night.get("resources") or {}).items()
        },
        "egress_audit": {
            "complete": (night.get("egress_audit") or {}).get("complete"),
            "denied": len((night.get("egress_audit") or {}).get("denied") or []),
        },
        "box": night.get("box"),
        "similar": {
            "query": (night.get("similar") or {}).get("query"),
            "mode": (night.get("similar") or {}).get("mode"),
            "hits": len((night.get("similar") or {}).get("hits") or []),
        },
        "second_session": {
            k: second.get(k)
            for k in (
                "run_id",
                "task",
                "phase",
                "verdict",
                "final_checks",
                "blocked",
                "actions",
            )
        },
    }


def export(night_path, state_dir, out=DEFAULT_OUT):
    night = json.loads(Path(night_path).read_text(encoding="utf-8"))
    store = Store(Path(state_dir) / "controller")
    run = store.get("run", night["run_id"])
    run = dict(run, events=store.events(run["id"]), night=night_block(night))
    assert run["evidence_kind"] == "real-sprite-night", run["evidence_kind"]
    receipt = redact(
        {
            "source": {
                "kind": "real-sprite-night",
                "round_file": ROUND_FILE,
                "note": "Recorded on Fly Sprites; exported by scripts/export_featured.py from the controller journal and the bench summary. Nothing was re-run or edited.",
                "disclosure": DISCLOSURE,
            },
            "run": run,
        }
    )
    body = json.dumps(receipt, indent=1, ensure_ascii=False) + "\n"
    leak = LEAKS.search(body)
    assert not leak, "possible secret or host path: " + leak.group(0)
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(body, encoding="utf-8")
    return receipt


def replay(out=Path(__file__).resolve().parents[1] / "lgm/web/replay.json"):
    """/api/public of a fresh local desk featuring the committed receipt, for the static replay."""
    import tempfile

    from lgm.app import Application
    from lgm.server import FEATURED_RECEIPT, IncidentServer

    with tempfile.TemporaryDirectory() as temp:
        app = Application(Path(temp), {"LGM_DRILL_OFF": "1"})
        server = IncidentServer(
            ("127.0.0.1", 0), app, featured_receipt=FEATURED_RECEIPT
        )
        try:
            pub = server.public_summary()
        finally:
            server.server_close()
    assert pub["evidence"] == "sprite-receipt", pub["evidence"]
    pub["recorded"] = (
        "Captured from a local desk featuring the committed receipt of real Sprite night "
        + pub["featured"]["id"]
        + " (examples/featured-night)"
    )
    body = json.dumps(pub, indent=1, ensure_ascii=False) + "\n"
    assert not LEAKS.search(body), LEAKS.search(body).group(0)
    Path(out).write_text(body, encoding="utf-8")
    return pub


ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "examples/featured-night"
ROUND6 = ROOT / "examples/real-nights/round6"
ROUND6_FILE = "docs/rounds/real-round-2027-01-01-nye.md"
ROUND6_NOTE = "Round 6 (pre-registered, unattended, laptop driver). Night 9's repair was approved by the owner after a WorkOS step-up and a post-hoc retest, on 1 Jan 2027 01:32 IST."
# Round files the desk lists under "recorded", newest last. Nights and dates come from the files.
ROUND_FILES = [
    "docs/rounds/real-round-2026-12-31-n3-isolate.md",
    "docs/rounds/real-round-2026-12-31-memory.md",
    ROUND6_FILE,
    "docs/rounds/real-round-2027-01-01-n5b.md",
    "docs/rounds/voice-session-2027-01-01.md",
]
DATE = re.compile(r"\b\d{1,2} (?:Jan|Dec) \d{4}\b")


IST = timezone(timedelta(hours=5, minutes=30))


def ist(stamp):
    """Any ISO time -> the same instant in IST, to the second."""
    return datetime.fromisoformat(stamp).astimezone(IST).isoformat(timespec="seconds")


def ist_date(stamp):
    """Any ISO time -> its IST date, e.g. "31 Dec 2026"."""
    d = datetime.fromisoformat(stamp).astimezone(IST)
    return f"{d.day} {d:%b %Y}"


def round_entry(path):
    """Title, date and nights of one committed round file, nothing computed."""
    text = (ROOT / path).read_text(encoding="utf-8")
    title = text.splitlines()[0].lstrip("# ").strip()
    nights = [
        {"title": m.group(1).replace("`", ""), "run_id": m.group(2)}
        for m in re.finditer(r"^### (.+)\n\n- Run `(run-[0-9a-f]{12})`", text, re.M)
    ]
    if not nights and "voice" in path:
        data = json.loads(
            (ROOT / "examples/deepgram-voice-night/receipts.json").read_text(
                encoding="utf-8"
            )
        )
        nights = [
            {"title": f"{s['night']}: {s['final_phase']}", "run_id": s["run_id"]}
            for s in data["sessions"]
        ]
    headline = next(
        (
            line.strip("> *")
            for line in text.splitlines()
            if line.startswith("> **") and "nights" in line
        ),
        None,
    )
    date = DATE.search(title).group(0)
    return {
        "title": title,
        "round_file": path,
        "recorded": "recorded " + date,
        "post_hoc": "post hoc" in text[:1500].lower() or "post-hoc" in title.lower(),
        "headline": headline,
        "nights": nights,
    }


def seed(state_dir):
    """Round 6 nights 2-9 as redacted receipts, plus examples/featured-night/recorded.json."""
    store = Store(Path(state_dir) / "controller")
    after = json.loads(
        (ROUND6 / "night9-after-approval.json").read_text(encoding="utf-8")
    )
    out = SEED / "round6"
    rows = []
    for summary_path in sorted(ROUND6.glob("*-builtin-*.json")):
        night = json.loads(summary_path.read_text(encoding="utf-8"))
        run = store.get("run", night["run_id"])
        block = night_block(night)
        if run["id"] == after["run_id"]:
            block["after_approval"] = {
                "post_hoc": True,
                "file": "examples/real-nights/round6/night9-after-approval.json",
                "approvals": [
                    {k: a.get(k) for k in ("at_ist", "result", "via", "step_up")}
                    for a in after["approvals"]
                ],
                "workos_audit": after["workos_audit"],
                "phase": after["phase"],
            }
            block["box"] = {
                "folder_created": after["box_folder_created"],
                "delivery": after["delivery"],
            }
        run = dict(run, events=store.events(run["id"]), night=block)
        if run.get(
            "approved_by"
        ):  # the sign-in session digest is not needed to read the approval
            run["approved_by"] = {
                k: v for k, v in run["approved_by"].items() if k != "session"
            }
        assert run["evidence_kind"] == "real-sprite-night", run["evidence_kind"]
        receipt = redact(
            {
                "source": {
                    "kind": "real-sprite-night",
                    "round_file": ROUND6_FILE,
                    "recorded": "recorded " + ist_date(night["started_ist"]),
                    "note": "Recorded on Fly Sprites; exported by scripts/export_featured.py --seed from the round 6 controller journal and the committed bench summary. Nothing was re-run or edited.",
                    "disclosure": ROUND6_NOTE,
                },
                "run": run,
            }
        )
        body = json.dumps(receipt, indent=1, ensure_ascii=False) + "\n"
        leak = LEAKS.search(body)
        assert not leak, "possible secret or host path: " + leak.group(0)
        out.mkdir(parents=True, exist_ok=True)
        (out / (run["id"] + ".json")).write_text(body, encoding="utf-8")
        rows.append(run["id"])
    night9 = json.loads((out / (after["run_id"] + ".json")).read_text(encoding="utf-8"))
    run = night9["run"]
    usage = run["night"]
    audit = after["workos_audit"]
    indexed = ist(run["pinecone_index"]["at"])
    voice = json.loads(
        (ROOT / "examples/deepgram-voice-night/receipts.json").read_text(
            encoding="utf-8"
        )
    )
    heard = next(e for e in voice["r1"] if e.get("transcript"))
    recorded = {
        "label": "recorded",
        "featured_run": after["run_id"],
        "round6_receipts": [
            "examples/featured-night/round6/" + r + ".json" for r in rows
        ],
        "rounds": [round_entry(p) for p in ROUND_FILES],
        # Last recorded success of each sponsor connector, from committed receipts only.
        "connectors": {
            "claude": {
                "recorded": "recorded " + ist_date(usage["started_ist"]),
                "at_ist": usage["started_ist"],
                "what": f"round 6 night 9: {usage['model']}, {usage['model_calls']} model calls",
                "receipt": "examples/real-nights/round6/boot-builtin-9.json",
            },
            "box": {
                "recorded": "recorded "
                + ist_date(after["application"]["finished_ist"]),
                "at_ist": after["application"]["finished_ist"],
                "what": "night 9 incident folder created and the case note sent after the owner's approval",
                "receipt": "examples/real-nights/round6/night9-after-approval.json",
            },
            "pinecone": {
                "recorded": "recorded " + ist_date(indexed),
                "at_ist": indexed,
                "what": "night 9 incident indexed (incident-58501d7d46af); re-indexed with the effect line at 15:44 IST",
                "receipt": "examples/pinecone-fleet/backfill-v2/README.md",
            },
            "deepgram": {
                "recorded": "recorded " + ist_date(heard["at"]),
                "at_ist": ist(heard["at"]),
                "what": "the owner's spoken boundary transcribed and saved to Box (voice session r1)",
                "receipt": "docs/rounds/voice-session-2027-01-01.md",
            },
            "workos": {
                "recorded": "recorded " + ist_date(audit[-1]["occurred_ist"]),
                "at_ist": audit[-1]["occurred_ist"],
                "what": "night 9: "
                + ", ".join(a["action"] for a in audit)
                + " (step-up approval)",
                "receipt": "examples/real-nights/round6/night9-after-approval.json",
            },
        },
        "workos_events": audit,
    }
    body = json.dumps(redact(recorded), indent=1, ensure_ascii=False) + "\n"
    assert not LEAKS.search(body), LEAKS.search(body).group(0)
    (SEED / "recorded.json").write_text(body, encoding="utf-8")
    return recorded


def drills():
    """One recorded run of each "Break it" option, shown before any live drill. Local sample."""
    import tempfile

    from lgm.drill import run_drill
    from lgm.fixture import DRILL_OPTIONS

    today = ist_date(datetime.now(IST).isoformat())
    out = SEED / "drill-replays"
    out.mkdir(parents=True, exist_ok=True)
    for option in DRILL_OPTIONS:
        with tempfile.TemporaryDirectory() as temp:
            run = run_drill(temp, option["id"])
            state = run.get("drill", {}).get("state_dir")
            stores = [Path(state)] if state else sorted(Path(temp).glob("drill-*"))
            if stores:
                run = dict(
                    run, events=Store(stores[0] / "controller").events(run["id"])
                )
            replay = redact(
                {
                    "id": "replay-" + option["id"],
                    "status": "complete",
                    "option": option["id"],
                    "mode": "local-sample",
                    "recorded": f"recorded {today}: scripted local sample, not a Sprite night",
                    "result": redact(run, [temp, temp.replace("\\", "/")]),
                }
            )
        body = json.dumps(replay, indent=1, ensure_ascii=False) + "\n"
        assert not LEAKS.search(body), LEAKS.search(body).group(0)
        (out / (replay["id"] + ".json")).write_text(body, encoding="utf-8")
        print(replay["id"], run["phase"])


if __name__ == "__main__":
    if sys.argv[1:] == ["--drills"]:
        sys.exit(drills())
    if sys.argv[1:2] == ["--seed"] and len(sys.argv) == 3:
        sys.exit(print(len(seed(sys.argv[2])["round6_receipts"]), "round 6 receipts"))
    if sys.argv[1:] == ["--replay"]:
        sys.exit(print(replay()["evidence"]))
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    receipt = export(*sys.argv[1:])
    print(receipt["run"]["id"], len(receipt["run"]["actions"]), "actions")
