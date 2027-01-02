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
import os
import re
import sys
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .common import LGMError, atomic_json, valid_id
from .sprites import API_URL, PlatformError

IST = timezone(timedelta(hours=5, minutes=30), "IST")
APP = "/home/sprite/lgm"
# Outside APP: deploy_controller.sh replaces APP on every deploy, which would wipe the spend log.
HOME = "/home/sprite/.lgm"
# Nights keep their own state and env, apart from the desk's (which runs the local replay):
# deploy_controller.sh writes lgm-night.env with LGM_BACKEND=sprites and the sprite-env driver.
STATE = "/home/sprite/lgm-night-state"
ENVFILE = "/home/sprite/lgm-night.env"
NIGHTLY = "30 1 * * *"
# The owner's phone nights: every 5 minutes, look for a new Box tonight/task.txt (lgm/automation.py
# owner_night). Its own ledger: round 9's spend.json keeps round 9's cap.
OWNER = "owner-nights"
OWNER_CRON = "*/5 * * * *"
AUTOMATIONS = {"night": NIGHTLY, OWNER: OWNER_CRON}


def night_argv(name="night"):
    extra = (
        f"--task-from-box --spend {HOME}/owner-nights-spend.json"
        if name == OWNER
        else f"--spend {HOME}/spend.json"
    )
    command = (
        f"mkdir -p {HOME} && cd {APP} && python3 -m lgm --state {STATE} --env-file {ENVFILE} "
        f"night --unattended --log {HOME}/night.log {extra} "
        f">> {HOME}/night-output.log 2>&1"
    )
    return ["/bin/sh", "-lc", command]


def body(expression=NIGHTLY, name="night", enabled=True):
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
            "argv": night_argv(name),
        },
        "enabled": enabled,
    }


def plan(action, sprite, expression=None, name="night"):
    if name not in AUTOMATIONS:
        raise LGMError("Automation must be one of " + ", ".join(AUTOMATIONS))
    expression = expression or AUTOMATIONS[name]
    path = f"/sprites/{valid_id(sprite)}/automations/{name}"
    if action in ("install", "disable"):
        if not re.fullmatch(r"[0-9*/,-]+( [0-9*/,-]+){4}", expression):
            raise LGMError("Cron must be five fields of digits, * / , -")
        # No delete in the API: disable is the same automation with enabled false.
        return "PUT", path, body(expression, name, action == "install")
    if action == "run":
        return "POST", path + "/run", None
    if action == "status":
        return "GET", path, None
    raise LGMError("Unknown automation action")


def manage(api, action, sprite, dry_run=False, expression=None, name="night"):
    method, path, payload = plan(action, sprite, expression, name)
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


def desk_status(api, sprite, name="night"):
    """Next night and how the last one ended. A missing automation is not an error."""
    try:
        data = manage(api, "status", sprite, name=name)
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


def seed_night(app, night, evidence_kind="real-sprite-night", environment_id=None):
    """Seed tonight's workbench: a fixture night (lgm/fixture.py) or a real night (lgm/real_nights.py).
    The run records the guard rules it runs under, so every receipt of it (the desk's, the Box
    case file, a rewrite after the owner decides) names them, even after a redeploy."""
    run, task = _seed(app, night, evidence_kind, environment_id)
    run["guard_policy"] = guard_policy()
    app.controller.save(run)
    return run, task


def _seed(app, night, evidence_kind, environment_id):
    from . import fixture, real_nights
    from .common import relative_path

    if night in fixture.NORMAL_TASKS:
        return app.seed_sample(night=night), fixture.NORMAL_TASKS[night]
    spec = real_nights.spec(night)
    # The backend may touch only this night's registered paths.
    app.backend.prefixes = [relative_path(p) for p in spec["prefixes"]]
    # A kept bench is restored by create(): refuse first, or a held night's evidence is wiped.
    held = bench_hold(app)
    if held:
        raise LGMError(
            f"{held['id']} on {app.backend.bench} is {held['phase']}: approve or decline it "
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
        environment_id=environment_id,
    )
    return run, spec["task"]


def bench_hold(app):
    """The run still open on the kept bench (held repair, incomplete, mid-investigation), or None."""
    bench = getattr(app.backend, "bench", None)
    return app.controller.open_run(bench) if bench else None


class BenchBusy(LGMError):
    pass


@contextmanager
def bench_lock(path, owner):
    """One night on the kept bench at a time, for every script that drives it from this store.
    The OS drops the lock when its process dies, so a crashed night never leaves it stuck."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(path, "a+b")
    try:
        try:
            if os.name == "nt":
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            try:
                holder = json.loads(path.read_bytes() or b"{}")
            except (OSError, ValueError):
                holder = {}  # Windows: the holder's locked byte cannot be read
            raise BenchBusy(
                "The bench is in use by "
                + str(holder.get("owner") or "another night")
                + (f" since {holder['since_ist']}" if holder.get("since_ist") else "")
            ) from None
        handle.seek(0)
        handle.truncate()
        handle.write(
            json.dumps(
                {
                    "owner": owner,
                    "pid": os.getpid(),
                    "since_ist": datetime.now(IST).strftime("%d %b %H:%M IST"),
                }
            ).encode()
        )
        handle.flush()
        yield
    finally:
        handle.close()


@contextmanager
def on_bench(app, owner):
    """The bench lock around a night on a kept bench (in the store's folder, so every user of
    that store shares it). A backend with its own workbench per night needs none."""
    if getattr(getattr(app, "backend", None), "bench", None):
        with bench_lock(app.store.root / "bench.lock", owner):
            yield
    else:
        yield


def bench_status(app):
    """Is the kept bench free, in use by a night, or held by an open run? (checked, not guessed)"""
    held = bench_hold(app)
    try:
        with on_bench(app, "bench status check"):
            busy = None
    except BenchBusy as error:
        busy = str(error)
    return {
        "bench": app.backend.bench,
        "busy": busy,
        "held_run": held and {"id": held["id"], "phase": held["phase"]},
    }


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
        "evidence_kind": run.get("evidence_kind"),
        "governance": run.get("governance"),
        "guard_policy": run.get(
            "guard_policy"
        ),  # None: seeded before policies were recorded
        "task_source": run.get("task_source"),
        "task_written_by": run.get("task_written_by"),
        "boundaries_note": run.get("boundaries_note"),
        "box_case": run.get("box_case"),
        # The case files' Box sha1 checks, kept on the run so every rewrite of this receipt keeps them.
        "box_case_files": run.get("box_case_files"),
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
                "reason": (a.get("guard") or {}).get("reason"),
                "owner_edit": (a.get("guard") or {}).get("owner_edit"),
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
                "precedent": p.get("precedent"),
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
    environment_id=None,
):
    """One full night: seed, agent session, investigate + verify, repair decision, publish.

    environment_id (LGM_NIGHT_ENV): run a registered real night in a recorded environment, so the
    guards recorded for that machine govern it (as owner nights do); None = the default.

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
    if environment_id is not None and (
        night not in real_nights.REAL_NIGHTS
        or not re.fullmatch(r"env-[0-9a-f]{24}", environment_id)
    ):
        raise LGMError(
            "LGM_NIGHT_ENV needs a registered real night and must look like env- and 24 hex digits"
        )
    with on_bench(app, f"scheduled night {night}"):
        if scripted:
            if not real_nights.REAL_NIGHTS.get(night, {}).get("scripted"):
                raise LGMError("This night has no registered scripted actions")
            ledger = None
            run, _ = seed_night(app, night, "scripted-sprite-smoke", environment_id)
            task = real_nights.spec(night)["scripted"]
        else:
            if not app.claude:
                raise LGMError(
                    "Configure the Claude controller connector and model first"
                )
            ledger = check_spend(spend_path, estimate_usd)
            run, task = seed_night(app, night, environment_id=environment_id)
        try:
            return _night(app, run, task, ledger, spend_path, estimate_usd, repair)
        finally:
            write_receipt(app, run["id"], receipt_dir)


def guard_policy():
    """The guard rules this code runs, for the receipt: which guard, which effect fields."""
    from .effects import EFFECTS_VERSION
    from .integrations import GUARD_MIN_SCORE, GUARD_RRF_MIN, GUARD_VERSION

    return {
        "guard": GUARD_VERSION,
        "effects": EFFECTS_VERSION,
        "rerank_min_score": GUARD_MIN_SCORE,
        "rank_fusion_holds": GUARD_RRF_MIN is not None,
    }


def write_receipt(app, run_id, receipt_dir, **extra):
    if receipt_dir is None:
        return
    try:
        atomic_json(
            Path(receipt_dir) / f"{run_id}.json", night_receipt(app, run_id) | extra
        )
    except (LGMError, OSError, KeyError, TypeError) as error:
        # Never hide the night's own outcome behind a receipt failure.
        print("LGM night: receipt not written:", type(error).__name__, file=sys.stderr)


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


# ---------------------------------------------------------------- owner-governed nights
# The owner types a task into Box tonight/task.txt from the phone; the owner-nights automation
# runs `lgm night --unattended --task-from-box` every few minutes. No pre-registration: these
# nights are labelled owner-governed everywhere and never count in a pre-registered round.
GOVERNANCE = (
    "owner-governed night: the task came from the owner's Box tonight/task.txt; "
    "not a pre-registered round"
)
OPERATOR_GOVERNANCE = (
    "owner-governed night: the operator wrote the task into the owner's Box tonight/task.txt "
    "through the Box connector, at the owner's request; not a pre-registered round"
)


def night_labels(record, scenario=None):
    """governance and title of an owner night, saying who wrote its task: the owner, or the
    operator through the connector at the owner's request (task_written_by: operator)."""
    operator = record.get("task_written_by") == "operator"
    title = record.get("title") or ""
    if scenario or not title.startswith("Owner-governed night ("):
        # seed_night titles every run "Night <plan> <scenario>"; an owner night gets its own name
        where = f"{scenario} workbench, " if scenario else ""
        title = f"Owner-governed night ({where}task from Box)"
    if operator and "written by the operator" not in title:
        title = (
            title.removesuffix(")")
            + ", written by the operator at the owner's request)"
        )
    return {
        "governance": OPERATOR_GOVERNANCE if operator else GOVERNANCE,
        "title": title,
    }


OWNER_NIGHT = (
    "boot"  # N5's workbench (proj-a's dev server, proj-b on 8080, the crontab)
)
OWNER_EVIDENCE = "owner-governed-night"  # evidence_kind of every owner night's run
OWNER_CAP_USD = 0.05  # metered per night; the ledger's cap_usd is the total left
# Haiku rate per token (input, output), the same rate the round drivers meter with.
PRICES = {"claude-haiku-5-5": (0.10e-6, 0.50e-6)}


def metered(claude, cap_usd):
    """Meter every model call by its reported tokens; refuse a call once the night's cap is used.
    Returns the running total as a one-item list (read it after the night)."""
    if claude.model not in PRICES:
        raise LGMError(
            f"No metered price for {claude.model}; owner nights use Haiku 5.5"
        )
    price_in, price_out = PRICES[claude.model]
    spent, send = [0.0], claude.message

    def message(messages, tools, system, choice=None):
        if spent[0] >= cap_usd:
            raise LGMError(f"Night cost cap reached (${cap_usd:.2f})")
        response = send(messages, tools, system, choice)
        usage = response.get("usage") or {}
        spent[0] += (
            usage.get("input_tokens", 0) * price_in
            + usage.get("output_tokens", 0) * price_out
        )
        return response

    claude.message = message
    return spent


def read_status(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def owner_status(path, **fields):
    """The desk's line about the phone nights (`/api/public` tonight). Rewritten on every poll;
    only the last night and the last logged block carry over."""
    previous = read_status(path)
    atomic_json(
        path,
        {
            "checked_ist": datetime.now(IST).strftime("%d %b %H:%M IST"),
            "governance": GOVERNANCE,
            "last_night": previous.get("last_night"),
            "logged": previous.get("logged"),
        }
        | fields,
    )


def owner_night(
    app,
    spend_path,
    status_path,
    receipt_dir=None,
    cap_usd=OWNER_CAP_USD,
    scenario=OWNER_NIGHT,
    environment_id=None,
):
    """One poll of the Box inbox. Returns (exit code, summary, log it?).

    0 = nothing new, or a night ran and ended healthy, repaired or with a verified repair held;
    1 = a night ran and ended otherwise; 3 = a task is waiting but the bench is busy, held or
    the spend cap is reached (nothing claimed: the same task runs once the block clears).
    A block is logged once per (task, reason), never silently skipped.
    environment_id: the owner's machine, so guards recorded for it (and the owner's Box switches
    on them) govern the night; None gives the workbench's default environment."""
    if environment_id is not None and not re.fullmatch(
        r"env-[0-9a-f]{24}", environment_id
    ):
        raise LGMError("LGM_OWNER_NIGHT_ENV must look like env- and 24 hex digits")
    if not app.claude:
        raise LGMError("Configure the Claude controller connector and model first")
    try:
        with on_bench(app, "owner-governed night"):
            held = bench_hold(app)
            blocked = None
            if held:
                blocked = (
                    f"bench held by {held['id']} ({held['phase']}): approve or decline "
                    "it first"
                )
            elif not Path(spend_path).is_file():
                blocked = f"no spend ledger at {Path(spend_path).name}: no night without a cap"
            else:
                try:
                    check_spend(spend_path, cap_usd)
                except LGMError as error:
                    blocked = str(error)
            if blocked:
                waiting = app.tonight_task(claim=False)
                key = waiting and f"{waiting['file_id']}:{waiting['etag']}:{blocked}"
                log_it = bool(key) and read_status(status_path).get("logged") != key
                owner_status(
                    status_path,
                    bench="held" if held else "free",
                    held_run=held and {"id": held["id"], "phase": held["phase"]},
                    task_waiting=bool(waiting),
                    blocked=blocked,
                    **({"logged": key} if log_it else {}),
                )
                if waiting:
                    return 3, f"not run: a Box task is waiting; {blocked}", log_it
                return 0, "not run: " + blocked, False
            task = app.tonight_task(claim=True)
            if not task:
                owner_status(
                    status_path, bench="free", task_waiting=False, blocked=None
                )
                return 0, "no new task.txt in Box tonight/", False
            owner_status(
                status_path,
                bench="busy",
                task_waiting=False,
                blocked=None,
                running=True,
            )
            try:
                run, _ = seed_night(app, scenario, OWNER_EVIDENCE, environment_id)
            except Exception as error:  # claimed but never started: say so on the desk
                owner_status(
                    status_path,
                    bench="free",
                    task_waiting=False,
                    blocked=f"the claimed task did not start ({type(error).__name__}); save task.txt again to retry",
                )
                raise
            record = app.store.get("run", run["id"])
            note = app.note_facts()
            if note and note.get("sha1"):
                before = (read_status(status_path).get("last_night") or {}).get(
                    "note_sha1"
                )
                note["changed_since_last_night"] = (
                    None if before is None else before != note["sha1"]
                )
            record.update(
                task_source=task["task_source"],
                task_written_by=task.get("written_by"),
                boundaries_note=note,
            )
            record.update(night_labels(record, scenario))
            app.controller.save(record)
            spent = metered(app.claude, cap_usd)
            try:
                code, summary = _night(
                    app, run, task["task"], None, spend_path, cap_usd, "hold"
                )
            except (
                Exception
            ) as error:  # the night still gets its ledger line and receipt
                code, summary = 2, f"run={run['id']} failed: {type(error).__name__}"
            finally:
                ledger = json.loads(Path(spend_path).read_text(encoding="utf-8"))
                ledger["entries"].append(
                    {
                        "at": datetime.now(IST).isoformat(),
                        "usd": round(spent[0], 6),
                        "run_id": run["id"],
                        "what": "owner-governed night, metered tokens",
                    }
                )
                atomic_json(spend_path, ledger)
                write_receipt(app, run["id"], receipt_dir)
            try:
                app.tonight_answer(run["id"], stamp=datetime.now(IST).strftime("%H-%M"))
                answer = "answer.md written to Box tonight/"
            except Exception as error:
                answer = f"Box answer failed: {type(error).__name__}"
            try:  # the case file: answer, summary, briefing, receipt, each sha1-checked in Box
                case = app.publish_case(run["id"], night_receipt(app, run["id"]))
                write_receipt(app, run["id"], receipt_dir)
                answer += f"; case file {case['folder']}/"
            except Exception as error:
                case = None
                answer += f"; Box case file failed: {type(error).__name__}"
            phase = app.controller.load(run["id"])["phase"]
            held_now = bench_hold(app)
            owner_status(
                status_path,
                bench="held" if held_now else "free",
                held_run=held_now
                and {"id": held_now["id"], "phase": held_now["phase"]},
                task_waiting=False,
                blocked=None,
                running=False,
                last_night={
                    "run_id": run["id"],
                    "phase": phase,
                    "task_source": task["task_source"],
                    "usd": round(spent[0], 6),
                    "finished_ist": datetime.now(IST).strftime("%d %b %H:%M IST"),
                    "note_sha1": (note or {}).get("sha1"),
                    "case": case and case["folder"],
                },
            )
            return (
                code,
                f"{summary} usd={spent[0]:.4f} {answer} ({task['task_source']})",
                True,
            )
    except BenchBusy as error:
        owner_status(status_path, bench="busy", blocked=str(error))
        return 0, "not run: " + str(error), False


def decide_held(app, run_id, decide, receipt_dir=None, status_path=None):
    """Apply or decline a night held on the kept bench: the desk's WorkOS step-up and the
    operator CLI both come here. Under the bench lock, so no night starts mid-decision; the
    controller's own checks (workbench unchanged since verification, checks rerun twice) still
    decide. Then the night's receipt and the desk's tonight line are rewritten."""
    with on_bench(app, "decision on " + valid_id(run_id)):
        result = decide()
        write_receipt(app, run_id, receipt_dir)
        if status_path and Path(status_path).is_file():
            held = bench_hold(app)
            status = read_status(status_path)
            if not held:
                status["blocked"] = None  # the next poll re-checks every other block
            atomic_json(
                status_path,
                status
                | {
                    "bench": "held" if held else "free",
                    "held_run": held and {"id": held["id"], "phase": held["phase"]},
                },
            )
    return result
