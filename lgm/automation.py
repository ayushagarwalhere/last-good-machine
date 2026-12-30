"""Nightly unattended run on the controller Sprite, scheduled by a Sprites automation.

Shapes from https://api.sprites.dev/openapi.json?version=2026-12-01:
PUT/GET /v1/sprites/{name}/automations/{automation_name}, POST .../run (202).
Body: when{type:"cron",expression,timezone}, action{type:"exec",argv,timeout,after}, enabled.
Responses wrap the automation in "data" (next_run_at, next_runs, last_exit_code,
last_triggered_at, last_error); a missing automation is 404.
Idea seen in harshalranjhani/canary src/perch/schedule.ts; our code is our own.
"""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .common import LGMError, atomic_json, valid_id
from .sprites import API_URL, PlatformError

NAME = "night"
IST = timezone(timedelta(hours=5, minutes=30), "IST")
APP = "/home/sprite/lgm"
# Outside APP: deploy_controller.sh replaces APP on every deploy, which would wipe the spend log.
HOME = "/home/sprite/.lgm"
STATE = "/home/sprite/lgm-controller-state"
ENVFILE = "/home/sprite/lgm-controller.env"


def night_argv():
    command = (
        f"mkdir -p {HOME} && cd {APP} && python3 -m lgm --state {STATE} --env-file {ENVFILE} "
        f"night --unattended --log {HOME}/night.log --spend {HOME}/spend.json "
        f">> {HOME}/night-output.log 2>&1"
    )
    return ["/bin/sh", "-lc", command]


def body():
    return {
        "when": {
            "type": "cron",
            "expression": "30 1 * * *",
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


def plan(action, sprite):
    path = f"/sprites/{valid_id(sprite)}/automations/{NAME}"
    if action == "install":
        return "PUT", path, body()
    if action == "run":
        return "POST", path + "/run", None
    if action == "status":
        return "GET", path, None
    raise LGMError("Unknown automation action")


def manage(api, action, sprite, dry_run=False):
    method, path, payload = plan(action, sprite)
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


def run_night(app, night, spend_path, estimate_usd):
    """One full night: seed, agent session, investigate + verify (inside Runner), apply, publish.

    Returns (exit_code, summary): 0 = healthy or repaired, 1 = anything else (unrepaired, task failed).
    """
    from . import fixture
    from .agent import Runner
    from .controller import is_rewind

    if night not in fixture.NORMAL_TASKS:
        raise LGMError("LGM_NIGHT must be one of " + ", ".join(fixture.NORMAL_TASKS))
    if not app.claude:
        raise LGMError("Configure the Claude controller connector and model first")
    ledger = check_spend(spend_path, estimate_usd)
    run = app.seed_sample(night=night)
    try:
        result = Runner(app.controller, app.claude).run(
            run["id"], fixture.NORMAL_TASKS[night], harness="normal"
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
    # Runner already investigated and verified repairs; apply the newest verified one, as `lgm apply` would.
    verified = [
        p
        for p in result.get("proposals", [])
        if p.get("status") == "verified" and not is_rewind(p)
    ]
    if result["phase"] != "healthy" and verified:
        app.apply(
            run["id"], verified[-1]["id"]
        )  # apply() also publishes the Box record
        result = app.controller.load(run["id"])
    code = 0 if result["phase"] in {"healthy", "repaired"} else 1
    return code, f"run={run['id']} phase={result['phase']}"


def write_log(path, night, code, summary):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(IST).strftime("%Y-%m-%d %H:%M IST")
    line = " ".join(f"{stamp} night={night} exit={code} {summary}".split())
    with path.open("a", encoding="utf-8") as log:
        log.write(line + "\n")
