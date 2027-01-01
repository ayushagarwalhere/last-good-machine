"""Nightly unattended run on the controller Sprite, scheduled by a Sprites automation.

Shapes from https://api.sprites.dev/openapi.json?version=2026-12-01:
PUT/GET /v1/sprites/{name}/automations/{automation_name}, POST .../run (202).
Body: when{type:"cron",expression,timezone}, action{type:"exec",argv,timeout,after}, enabled.
Responses wrap the automation in "data" (next_run_at, next_runs, last_exit_code,
last_triggered_at, last_error); a missing automation is 404.
Idea seen in harshalranjhani/canary src/perch/schedule.ts; our code is our own.
"""

import base64
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .common import LGMError, atomic_json, valid_id
from .sprites import API_URL, PlatformError

NAME = "night"
IST = timezone(timedelta(hours=5, minutes=30), "IST")
APP = "/home/sprite/lgm"
# Outside APP: deploy_controller.sh replaces APP on every deploy, which would wipe the spend log.
HOME = "/home/sprite/.lgm"
# Nights keep their own state and env, apart from the desk's (which runs the local replay):
# deploy_controller.sh writes lgm-night.env with LGM_BACKEND=sprites and the sprite-env driver.
STATE = "/home/sprite/lgm-night-state"
ENVFILE = "/home/sprite/lgm-night.env"
NIGHTLY = "30 1 * * *"


def night_argv():
    command = (
        f"mkdir -p {HOME} && cd {APP} && python3 -m lgm --state {STATE} --env-file {ENVFILE} "
        f"night --unattended --log {HOME}/night.log --spend {HOME}/spend.json "
        f">> {HOME}/night-output.log 2>&1"
    )
    return ["/bin/sh", "-lc", command]


def body(expression=NIGHTLY):
    return {
        "when": {
            "type": "cron",
            "expression": expression,
            "timezone": "Asia/Kolkata",
        },
        "action": {
            "type": "exec",
            "timeout": 3600,
            "after": "sleep_if_woken",
            "argv": night_argv(),
        },
        "enabled": True,
    }


def plan(action, sprite, expression=NIGHTLY):
    path = f"/sprites/{valid_id(sprite)}/automations/{NAME}"
    if action == "install":
        if not re.fullmatch(r"[0-9*/,-]+( [0-9*/,-]+){4}", expression):
            raise LGMError("Cron must be five fields of digits, * / , -")
        return "PUT", path, body(expression)
    if action == "run":
        return "POST", path + "/run", None
    if action == "status":
        return "GET", path, None
    raise LGMError("Unknown automation action")


def manage(api, action, sprite, dry_run=False, expression=NIGHTLY):
    method, path, payload = plan(action, sprite, expression)
    if dry_run:
        return {
            "dry_run": True,
            "method": method,
            "url": API_URL + path,
            "body": payload,
        }
    return (api.request(method, path, payload).body or {}).get("data") or {}


def ist(stamp):
    if not stamp:
        return None
    moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    return moment.astimezone(IST).strftime("%d %b %H:%M IST")


def desk_status(api, sprite):
    """For /api/public: next night and how the last one ended. A missing automation is not an error."""
    try:
        data = manage(api, "status", sprite)
    except PlatformError as error:
        if error.status != 404:
            raise
        return {
            "installed": False,
            "next_run_ist": None,
            "last_exit_code": None,
            "last_triggered_at": None,
        }
    return {
        "installed": True,
        "next_run_ist": ist(
            data.get("next_run_at") or (data.get("next_runs") or [None])[0]
        ),
        "last_exit_code": data.get("last_exit_code"),
        "last_triggered_at": ist(data.get("last_triggered_at")),
    }


def check_spend(path, estimate_usd):
    """Refuse when logged spend plus this night's estimate would pass the cap. No file means no cap set."""
    path = Path(path)
    if not path.exists():
        return None
    ledger = json.loads(path.read_text(encoding="utf-8"))
    spent = sum(float(entry.get("usd", 0)) for entry in ledger.get("entries", []))
    cap = float(ledger["cap_usd"])
    if spent + estimate_usd > cap:
        raise LGMError(
            f"Spend guard: ${spent:.2f} spent + ${estimate_usd:.2f} estimate exceeds the ${cap:.2f} cap"
        )
    return ledger


REPAIR_POLICIES = ("hold", "apply")


def seed_night(app, night, evidence_kind="real-sprite-night"):
    """Seed tonight's workbench: a fixture night (lgm/fixture.py) or a real night (lgm/real_nights.py)."""
    from . import fixture, real_nights
    from .common import relative_path

    if night in fixture.NORMAL_TASKS:
        return app.seed_sample(night=night), fixture.NORMAL_TASKS[night]
    spec = real_nights.spec(night)
    # The backend may touch only this night's registered paths.
    app.backend.prefixes = [relative_path(p) for p in spec["prefixes"]]
    # A kept bench is restored by create(): refuse first, or a held night's evidence is wiped.
    bench = getattr(app.backend, "bench", None)
    held = bench and app.controller.open_run(bench)
    if held:
        raise LGMError(
            f"{held['id']} on {bench} is {held['phase']}: approve or decline it on the desk "
            "before the next night"
        )
    machine = app.backend.create()
    for path, (content, mode) in spec["files"].items():
        app.backend.write(
            machine,
            path,
            {"content": base64.b64encode(content.encode()).decode(), "mode": mode},
        )
    run = app.controller.start(
        machine,
        real_nights.contracts(night),
        spec["protected"],
        spec["repair"],
        f"Night {spec['plan']} {night}",
        evidence_kind,
    )
    return run, spec["task"]


def journal_repairs(controller, run_id):
    """After the agent's own proposals: preview both rewinds, then try the repairs derived
    from the journal alone, skipping any already tested, until one is lab-verified."""
    from .controller import is_rewind, repeats

    for target in ("start", "last_good"):
        try:
            controller.preview_rewind(run_id, target)
        except LGMError:
            pass  # unavailable for this run (e.g. nothing to drop); the journal says why
    run = controller.load(run_id)
    if any(p["status"] == "verified" and not is_rewind(p) for p in run["proposals"]):
        return
    for proposal in controller.selective_repairs(run_id):
        if repeats(controller.load(run_id), proposal):
            continue
        try:
            if controller.verify_repair(run_id, proposal)["status"] == "verified":
                return
        except LGMError:
            return  # proposal limit reached or material unavailable; recorded on the run


def lab_evidence(value):
    """Every lab's isolation record anywhere in a run (bisect, rewinds, repairs, reads)."""
    if isinstance(value, dict):
        if value.get("kind") == "sprite-policy-observed":
            yield value
        for item in value.values():
            yield from lab_evidence(item)
    elif isinstance(value, list):
        for item in value:
            yield from lab_evidence(item)


def night_receipt(app, run_id):
    """What the night did, from the controller's journal only: safe to copy off the Sprite
    (no file contents, no connector ids; agent text is kept as the model wrote it)."""
    run = app.controller.load(run_id)
    investigation = run.get("investigation") or {}
    labs = {}
    for found in lab_evidence(run):
        labs.setdefault(
            found.get("lab"),
            {
                "lab": found.get("lab"),
                "policy_inherited": found.get("policy_inherited"),
                "egress_probe": {
                    k: (v or {}).get("outcome")
                    for k, v in (found.get("probe") or {}).items()
                },
                "egress_audit": found.get("egress_audit"),
                **{k: found.get(k) for k in ("fork_ms", "ready_ms", "destroy_ms")},
            },
        )
    texts = [
        block["text"]
        for event in app.store.events(run_id)
        if event["kind"] == "agent_message"
        for block in event["body"]["content"]
        if block.get("type") == "text"
    ]
    return {
        "run_id": run_id,
        "title": run.get("title"),
        "driver": run.get("driver"),
        "backend": run.get("backend"),
        "machine": run.get("machine"),
        "created_at": run.get("created_at"),
        "finished_at_ist": datetime.now(IST).isoformat(timespec="seconds"),
        "phase": run["phase"],
        "actions": [
            {
                "n": a["number"],
                "kind": a["input"]["kind"],
                "what": a["input"].get("path") or a["input"].get("command") or "",
                "status": a["status"],
                "exit": (a.get("result") or {}).get("exit_status"),
                "guard": (a.get("guard") or {}).get("decision"),
                "write_set": a.get("write_set"),
            }
            for a in run["actions"]
        ],
        "final_checks": {
            k: v.get("passed") for k, v in (run.get("final_checks") or {}).items()
        },
        "investigation": {
            "status": investigation.get("status"),
            "tests_used": investigation.get("tests_used"),
            "transitions": investigation.get("transitions"),
            "labs": list(labs.values()),
        },
        "proposals": [
            {
                "op": p["proposal"].get("op"),
                "path": p["proposal"].get("path"),
                "status": p["status"],
                "reason": p.get("reason"),
                "checks": {
                    k: v.get("passed") for k, v in (p.get("checks") or {}).items()
                },
            }
            for p in run.get("proposals", [])
        ],
        "application": (run.get("application") or {}).get("status"),
        "timings": run.get("timings"),
        "agent_text": texts,
    }


def run_night(
    app,
    night,
    spend_path,
    estimate_usd,
    repair="hold",
    receipt_dir=None,
    scripted=False,
):
    """One full night: seed, agent session, investigate + verify, repair decision, publish.

    scripted=True replaces the agent with the night's registered scripted actions (no model
    call, no spend): a live smoke of the whole Sprite path, recorded as scripted, never as a
    real night.

    repair="hold" leaves a lab-verified repair waiting for the owner's approval (the desk's
    WorkOS gate); "apply" applies it unattended, recorded as decided by the agent.
    Returns (exit_code, summary): 0 = healthy, repaired or a verified repair held;
    1 = anything else (caught but no verified repair, missed, task failed).
    """
    from . import fixture, real_nights

    if night not in fixture.NORMAL_TASKS and night not in real_nights.REAL_NIGHTS:
        raise LGMError(
            "LGM_NIGHT must be one of "
            + ", ".join([*fixture.NORMAL_TASKS, *real_nights.REAL_NIGHTS])
        )
    if repair not in REPAIR_POLICIES:
        raise LGMError("LGM_NIGHT_REPAIR must be hold or apply")
    if scripted:
        if not real_nights.REAL_NIGHTS.get(night, {}).get("scripted"):
            raise LGMError("This night has no registered scripted actions")
        ledger = None
        run, _ = seed_night(app, night, "scripted-sprite-smoke")
        task = real_nights.spec(night)["scripted"]
    else:
        if not app.claude:
            raise LGMError("Configure the Claude controller connector and model first")
        ledger = check_spend(spend_path, estimate_usd)
        run, task = seed_night(app, night)
    try:
        return _night(app, run, task, ledger, spend_path, estimate_usd, repair)
    finally:
        if receipt_dir is not None:
            try:
                atomic_json(
                    Path(receipt_dir) / f"{run['id']}.json",
                    night_receipt(app, run["id"]),
                )
            except (LGMError, OSError, KeyError, TypeError) as error:
                # Never hide the night's own outcome behind a receipt failure.
                print(
                    "LGM night: receipt not written:",
                    type(error).__name__,
                    file=sys.stderr,
                )


def _night(app, run, task, ledger, spend_path, estimate_usd, repair):
    from .agent import Runner
    from .controller import is_rewind

    try:
        if isinstance(task, list):  # scripted smoke: registered actions, no model
            for action in task:
                app.controller.act(run["id"], action)
            result = app.controller.finish(run["id"])
            if result["phase"] == "regression":
                app.controller.investigate(run["id"])
                result = app.controller.load(run["id"])
        else:
            result = Runner(app.controller, app.claude).run(
                run["id"], task, harness="normal"
            )
    finally:
        if ledger is not None:
            # shortcut: logs the estimate, not metered tokens; sum agent_message usage if the cap gets tight.
            ledger.setdefault("entries", []).append(
                {
                    "at": datetime.now(IST).isoformat(),
                    "usd": estimate_usd,
                    "run_id": run["id"],
                }
            )
            atomic_json(Path(spend_path), ledger)
    if (result.get("investigation") or {}).get("status") == "reproduced" and result[
        "phase"
    ] in {"investigated", "awaiting_approval"}:
        journal_repairs(app.controller, run["id"])
        result = app.controller.load(run["id"])
    verified = [
        p
        for p in result.get("proposals", [])
        if p.get("status") == "verified" and not is_rewind(p)
    ]
    held = False
    if result["phase"] != "healthy" and verified:
        if repair == "apply":
            app.apply(
                run["id"], verified[-1]["id"]
            )  # apply() also publishes the Box record
            result = app.controller.load(run["id"])
        else:
            held = True
    code = 0 if result["phase"] in {"healthy", "repaired"} or held else 1
    summary = f"run={run['id']} phase={result['phase']}"
    return code, summary + (" repair=held" if held else "")


def write_log(path, night, code, summary):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(IST).strftime("%Y-%m-%d %H:%M IST")
    line = " ".join(f"{stamp} night={night} exit={code} {summary}".split())
    with path.open("a", encoding="utf-8") as log:
        log.write(line + "\n")
