"""Turn one real Sprite night into the redacted receipt the public desk features.

    python scripts/export_featured.py NIGHT.json STATE_DIR [OUT.json]
    python scripts/export_featured.py --replay   # re-capture lgm/web/replay.json from the desk

NIGHT.json is the bench's summary for the night (scripts/night_bench.py output) and STATE_DIR
the controller state it ran with (STATE_DIR/controller/journal.sqlite3). Neither is committed.
The run record is copied as the controller stored it; only keys and strings that could hold
a secret, a connector/connection id or a host path are dropped by lgm.server.redact.
"""

import json
import re
import sys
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


if __name__ == "__main__":
    if sys.argv[1:] == ["--replay"]:
        sys.exit(print(replay()["evidence"]))
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    receipt = export(*sys.argv[1:])
    print(receipt["run"]["id"], len(receipt["run"]["actions"]), "actions")
