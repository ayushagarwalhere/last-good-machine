import argparse
import base64
import json
import time
from datetime import datetime
from pathlib import Path

from . import fixture
from .cli_help import document
from .common import LGMError, atomic_json, identifier, now
from .integrations import BoxMemory
from .platform_gate import cleanup_receipt, load_settings, run_gate
from .sprites import PlatformError, Sprites


def emit(value):
    print(json.dumps(value, indent=2))


def sweep_labs(backend, older_than_minutes, delete=False, now_ms=None):
    """List (and with delete=True remove) leaked lgm-lab-* Sprites older than N minutes."""
    now_ms = time.time() * 1000 if now_ms is None else now_ms
    body = backend.api.request("GET", "/sprites").body or {}
    found = []
    for sprite in body.get("sprites", []):
        name = sprite.get("name", "")
        owners = [x for x in sprite.get("labels", []) if x.startswith("lgm/owned/")]
        created = sprite.get("created_at_ms") or (
            datetime.fromisoformat(
                sprite["created_at"].replace("Z", "+00:00")
            ).timestamp()
            * 1000
            if sprite.get("created_at")
            else None
        )
        # Unknown age or no ownership label: never touch it.
        if not name.startswith("lgm-lab-") or not owners or created is None:
            continue
        age = (now_ms - created) / 60000
        if age < older_than_minutes:
            continue
        entry = {"name": name, "age_minutes": round(age, 1), "deleted": False}
        if delete:
            # delete_owned re-checks the label and confirms the Sprite is gone.
            backend.delete_owned(name, owners[0].removeprefix("lgm/owned/"))
            entry["deleted"] = True
        found.append(entry)
    # shortcut: one page (newest 50) only; paginate if the org ever holds more than 50 Sprites.
    return {"labs": found, "more_sprites_unlisted": bool(body.get("has_more"))}


PATDOWN_FILE = "patdown.json"


def pat_down(api, names, out):
    """Count key-shaped strings on each Sprite (files + env). Records counts, never matched text."""
    code = (Path(__file__).parent / "probes" / "patdown.py").read_text(encoding="utf-8")
    sprites = []
    for name in names:
        try:
            found = api.exec_python(name, code, timeout_ms=90000)
            counts = {str(k): int(v) for k, v in found["counts"].items()}
            sprites.append(
                {
                    "name": name,
                    "checked": True,
                    "files_scanned": int(found["files_scanned"]),
                    "env_vars_scanned": int(found.get("env_vars_scanned", 0)),
                    "truncated": bool(found.get("truncated")),
                    "patterns": sorted(counts),
                    "counts": counts,
                    "hits": sum(counts.values()),
                }
            )
        except (PlatformError, KeyError, TypeError, ValueError) as error:
            # A Sprite we could not search is never reported as clean.
            reason = (
                error.code if isinstance(error, PlatformError) else type(error).__name__
            )
            sprites.append(
                {"name": name, "checked": False, "error": reason, "hits": None}
            )
    report = {"checked_at": now(), "sprites": sprites}
    atomic_json(out, report)
    return report


def build_parser():
    parser = argparse.ArgumentParser(prog="lgm")
    parser.add_argument("--state", type=Path, default=Path(".lgm/app"))
    parser.add_argument("--env-file", type=Path, default=Path(".env"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("doctor")
    platform = commands.add_parser("platform", help="verify the real Sprite/Box gate")
    actions = platform.add_subparsers(dest="action", required=True)
    verify = actions.add_parser("verify")
    verify.add_argument(
        "--live",
        action="store_true",
        help="create three disposable Sprites (usage charges apply), test, then delete",
    )
    verify.add_argument("--env-file", type=Path, default=argparse.SUPPRESS)
    cleanup = actions.add_parser("cleanup")
    cleanup.add_argument("receipt", type=Path)
    cleanup.add_argument("--env-file", type=Path, default=argparse.SUPPRESS)
    demo = commands.add_parser("demo", help="run the clearly labeled local sample")
    demo.add_argument("--record-only", action="store_true")
    demo.add_argument(
        "--no-venvs",
        action="store_true",
        help="use the test interpreter instead of separate fixture environments",
    )
    website = commands.add_parser("serve", help="open the incident desk")
    website.add_argument("--port", type=int, default=8765)
    website.add_argument("--host", default="127.0.0.1")
    commands.add_parser("runs")
    for name in (
        "show",
        "investigate",
        "rewind",
        "propose",
        "apply",
        "retest",
        "night-two",
        "decline",
        "publish",
        "seed",
        "agent",
        "export",
    ):
        command = commands.add_parser(name)
        if name != "seed":
            command.add_argument("run_id")
        else:
            command.add_argument("--night", choices=fixture.NIGHTS, default="sample")
        if name == "propose":
            command.add_argument("--proposal", type=Path)
        if name == "apply":
            command.add_argument("proposal_id")
        if name == "decline":
            command.add_argument("--reason", required=True)
        if name == "agent":
            source = command.add_mutually_exclusive_group(required=True)
            source.add_argument("--task")
            source.add_argument(
                "--task-from-box",
                action="store_true",
                help="claim tonight's task from Box tonight/task.txt",
            )
        if name == "export":
            command.add_argument("--output", type=Path)
    init = commands.add_parser(
        "init-run", help="register controller-owned checks and initial files"
    )
    init.add_argument("config", type=Path)
    act = commands.add_parser(
        "act", help="explicit human tool action / scoped override"
    )
    act.add_argument("run_id")
    act.add_argument("action_file", type=Path)
    act.add_argument("--override-reason")
    guard = commands.add_parser("guard")
    guard_actions = guard.add_subparsers(dest="action", required=True)
    guard_check = guard_actions.add_parser("check")
    guard_check.add_argument("text")
    guard_actions.add_parser("refresh")
    disable = guard_actions.add_parser("disable")
    disable.add_argument("incident_id")
    tonight = commands.add_parser(
        "tonight",
        help="Box tonight/ inbox: the owner's task.txt and the morning answer",
    )
    tonight_actions = tonight.add_subparsers(dest="action", required=True)
    tonight_check = tonight_actions.add_parser(
        "check", help="print tonight's unseen task, or null"
    )
    tonight_check.add_argument(
        "--claim", action="store_true", help="mark it seen (a run is starting)"
    )
    tonight_write = tonight_actions.add_parser(
        "write-task",
        help="operator: write tonight/task.txt through the Box connector, at the owner's request",
    )
    tonight_write.add_argument("text")
    tonight_answer = tonight_actions.add_parser(
        "answer", help="write tonight/<date> answer.md (+ briefing.mp3)"
    )
    tonight_answer.add_argument("run_id")
    tonight_answer.add_argument("--date", help="YYYY-MM-DD, default today in IST")
    search = commands.add_parser("search")
    search.add_argument("query")
    search.add_argument(
        "--box",
        action="store_true",
        help="Box full-text search, limited to LGM's folder",
    )
    benchmark = commands.add_parser("benchmark")
    benchmark.add_argument("cases", type=Path)
    question = commands.add_parser("ask")
    question.add_argument("run_id")
    question.add_argument("question")
    index = commands.add_parser("index")
    index.add_argument("incident_id")
    reuse = commands.add_parser(
        "reuse", help="verify a prior repair against current evidence"
    )
    reuse.add_argument("run_id")
    reuse.add_argument("incident_id")
    jobs = commands.add_parser(
        "jobs", help="inspect / explicitly abandon interrupted server jobs"
    )
    jobs.add_argument("--abandon")
    locks = commands.add_parser("locks")
    locks.add_argument("--release")
    locks.add_argument("--owner")
    cloud = commands.add_parser("cloud")
    cloud_actions = cloud.add_subparsers(dest="action", required=True)
    cloud_actions.add_parser("create-controller")
    cloud_actions.add_parser("resources")
    delete = cloud_actions.add_parser("delete")
    delete.add_argument("name")
    sweep = cloud_actions.add_parser(
        "sweep-labs", help="list leaked lgm-lab-* Sprites; --delete removes them"
    )
    sweep.add_argument("--older-than", type=float, default=10, help="minutes")
    sweep.add_argument("--delete", action="store_true")
    cloud_actions.add_parser(
        "bench-init",
        help="on the controller: take the kept bench's clean base checkpoint (once)",
    )
    cloud_actions.add_parser(
        "bench-status",
        help="on the controller: is the kept bench free, running a night, or held?",
    )
    patdown = cloud_actions.add_parser(
        "pat-down",
        help="count key-shaped strings on each LGM Sprite; caches counts for the site",
    )
    patdown.add_argument(
        "--sprite", action="append", help="repeat; default LGM_PATDOWN_SPRITES"
    )
    automation = cloud_actions.add_parser(
        "automation", help="nightly Sprites automation on the controller"
    )
    automation.add_argument("op", choices=("install", "status", "run", "disable"))
    automation.add_argument(
        "--name",
        choices=("night", "owner-nights"),
        default="night",
        help="night: the scheduled round night; owner-nights: poll Box tonight/task.txt",
    )
    automation.add_argument(
        "--sprite", help="default: LGM_CONTROLLER_SPRITE or lgm-controller-main"
    )
    automation.add_argument(
        "--dry-run", action="store_true", help="print the request, send nothing"
    )
    automation.add_argument(
        "--cron",
        help="five-field cron, Asia/Kolkata (default: 30 1 * * * for night, */5 * * * * for owner-nights)",
    )
    night = commands.add_parser("night", help="one full night, end to end, no prompts")
    night.add_argument("--unattended", action="store_true", required=True)
    night.add_argument("--night", help="default: LGM_NIGHT or shared-config")
    night.add_argument("--log", type=Path, default=Path(".lgm/night.log"))
    night.add_argument("--spend", type=Path, default=Path(".lgm/spend.json"))
    night.add_argument(
        "--task-from-box",
        action="store_true",
        help="owner-governed: run the owner's new Box tonight/task.txt, if any (LGM_OWNER_NIGHT workbench)",
    )
    night.add_argument(
        "--status",
        type=Path,
        help="owner nights' desk status file (default: owner-nights.json next to --log)",
    )
    night.add_argument(
        "--scripted",
        action="store_true",
        help="no model: the night's registered scripted actions (a live smoke, never counted)",
    )
    night.add_argument(
        "--receipts",
        type=Path,
        help="directory for one JSON receipt per night (default: next to --log)",
    )
    return document(parser)


def arguments():
    return build_parser().parse_args()


def main():
    args = arguments()
    try:
        settings = load_settings(args.env_file)
        if args.command == "doctor":
            from .doctor import diagnose, report

            return report(diagnose(args.state, settings))
        if args.command == "platform":
            receipt, code = (
                cleanup_receipt(args.receipt, settings)
                if args.action == "cleanup"
                else run_gate(settings, args.live)
            )
            emit(
                {
                    "status": receipt.data["status"],
                    "receipt": str(receipt.path),
                    "cleanup": receipt.data["cleanup"],
                    "blocker": receipt.data.get("blocker"),
                    "checks": receipt.data["checks"],
                }
            )
            return code
        if args.command == "cloud" and args.action == "pat-down":
            if not settings.get("SPRITES_TOKEN"):
                raise LGMError("Configure SPRITES_TOKEN locally")
            names = args.sprite or [
                n.strip()
                for n in settings.get("LGM_PATDOWN_SPRITES", "lgm,bench,lab").split(",")
                if n.strip()
            ]
            emit(
                pat_down(
                    Sprites(settings["SPRITES_TOKEN"]),
                    names,
                    args.state.resolve() / PATDOWN_FILE,
                )
            )
            return 0
        if args.command == "cloud" and args.action == "create-controller":
            from .store import Store

            gate = json.loads(
                Path(settings.get("LGM_PLATFORM_RECEIPT", "")).read_text()
            )
            if gate.get("status") != "passed" or gate.get("cleanup") != "passed":
                raise LGMError(
                    "Pass the real platform gate first and configure LGM_PLATFORM_RECEIPT"
                )
            if not settings.get("SPRITES_TOKEN"):
                raise LGMError("Configure SPRITES_TOKEN locally")
            name = identifier("lgm-controller")
            store = Store(args.state / "controller")
            store.put(
                "cloud-resource",
                name,
                {"name": name, "role": "controller", "status": "creation_intent"},
            )
            result = (
                Sprites(settings["SPRITES_TOKEN"])
                .request(
                    "POST",
                    "/sprites",
                    {
                        "name": name,
                        "labels": ["lgm/controller", "lgm/owned/" + name],
                        "url_settings": {"auth": "sprite"},
                    },
                )
                .body
            )
            if result.get("backend") != "sprites_2":
                raise LGMError("Controller does not report Sprites 2")
            store.put(
                "cloud-resource",
                name,
                {"name": name, "role": "controller", "status": "created"},
            )
            emit(
                {
                    "controller": name,
                    "next_step": "Set LGM_CONTROLLER_SPRITE and controller-only connector policies. This persistent controller incurs charges until deleted.",
                }
            )
            return 0
        if args.command == "cloud" and args.action == "automation":
            from .automation import desk_status, manage

            sprite = (
                args.sprite
                or settings.get("LGM_CONTROLLER_SPRITE")
                or "lgm-controller-main"
            )
            if not args.dry_run and not settings.get("SPRITES_TOKEN"):
                raise LGMError("Configure SPRITES_TOKEN locally")
            api = None if args.dry_run else Sprites(settings["SPRITES_TOKEN"])
            live_status = args.op == "status" and not args.dry_run
            emit(
                desk_status(api, sprite, args.name)
                if live_status
                else manage(api, args.op, sprite, args.dry_run, args.cron, args.name)
            )
            return 0
        from .app import Application

        if args.command == "night" and args.task_from_box:
            from .automation import (
                OWNER,
                OWNER_CAP_USD,
                OWNER_NIGHT,
                owner_night,
                write_log,
            )

            if args.scripted or args.night:
                raise LGMError(
                    "--task-from-box takes the task from Box: no --night or --scripted"
                )
            try:
                code, summary, log_it = owner_night(
                    Application(args.state, settings),
                    args.spend,
                    args.status or args.log.parent / "owner-nights.json",
                    args.receipts or args.log.parent / "nights",
                    float(settings.get("LGM_OWNER_NIGHT_CAP_USD", OWNER_CAP_USD)),
                    settings.get("LGM_OWNER_NIGHT", OWNER_NIGHT),
                    settings.get("LGM_OWNER_NIGHT_ENV") or None,
                )
            except Exception as error:  # unattended: always leave a log line
                code, log_it = 2, True
                detail = error.code if isinstance(error, PlatformError) else str(error)
                summary = "failed: " + type(error).__name__ + ": " + detail[:300]
            if log_it:
                write_log(args.log, OWNER, code, summary)
            print("LGM owner night:", summary)
            return code
        if args.command == "night":
            from .automation import run_night, write_log

            name = args.night or settings.get("LGM_NIGHT") or "shared-config"
            try:
                code, summary = run_night(
                    Application(args.state, settings),
                    name,
                    args.spend,
                    float(settings.get("LGM_NIGHT_ESTIMATE_USD", "0.20")),
                    settings.get("LGM_NIGHT_REPAIR", "hold"),
                    args.receipts or args.log.parent / "nights",
                    args.scripted,
                    settings.get("LGM_NIGHT_ENV") or None,
                )
            except (
                Exception
            ) as error:  # unattended: always leave a log line and a non-zero exit
                code = 2
                detail = error.code if isinstance(error, PlatformError) else str(error)
                summary = "failed: " + type(error).__name__ + ": " + detail[:300]
            write_log(args.log, name, code, summary)
            print("LGM night:", summary)
            return code
        app = Application(args.state, settings)
        c = app.controller
        command = args.command
        if command == "serve":
            from .server import serve

            serve(app, args.host, args.port)
        elif command == "demo":
            run = app.sample(not args.no_venvs, not args.record_only)
            emit(
                {
                    "run_id": run["id"],
                    "phase": run["phase"],
                    "evidence_kind": run["evidence_kind"],
                    "application": run.get("application", {}).get("status"),
                    "next_session": run.get("next_session"),
                }
            )
        elif command == "seed":
            emit(app.seed_sample(night=args.night))
        elif command == "init-run":
            config = json.loads(args.config.read_text(encoding="utf-8"))
            if app.backend.kind == "local-simulation":
                raise LGMError(
                    "Custom coding projects need cloud mode; local mode is for the trusted sample"
                )
            machine = app.backend.create()
            for path, value in config.get("files", {}).items():
                app.backend.write(
                    machine,
                    path,
                    {
                        "content": base64.b64encode(value["content"].encode()).decode(),
                        "mode": value.get("mode", 0o644),
                    },
                )
            if config.get("create_environments"):
                app.backend.worker(machine, {"op": "environments"})
            emit(
                c.start(
                    machine,
                    config["contracts"],
                    config["protected_sources"],
                    config["repair_paths"],
                    config["title"],
                    "recorded-sprite-agent",
                    environment_id=config.get("environment_id"),
                )
            )
        elif command == "runs":
            emit(app.status())
        elif command == "act":
            emit(
                c.act(
                    args.run_id,
                    json.loads(args.action_file.read_text()),
                    args.override_reason,
                )
            )
        elif command == "show":
            emit(app.view(args.run_id))
        elif command == "investigate":
            emit(c.investigate(args.run_id))
        elif command == "rewind":
            emit(c.preview_rewind(args.run_id))
        elif command == "propose":
            emit(
                c.verify_repair(args.run_id, json.loads(args.proposal.read_text()))
                if args.proposal
                else app.propose(args.run_id)
            )
        elif command in ("apply", "decline"):
            from .automation import decide_held

            # Operator fallback: journaled as the operator at the CLI, never as WorkOS.
            who = {"name": "Operator (CLI)", "via": "operator-cli"}
            emit(
                decide_held(
                    app,
                    args.run_id,
                    (lambda: app.apply(args.run_id, args.proposal_id, who))
                    if command == "apply"
                    else (lambda: app.decline(args.run_id, args.reason, who)),
                    settings.get("LGM_NIGHT_RECEIPTS"),
                    settings.get("LGM_OWNER_NIGHTS_STATUS"),
                )
            )
        elif command == "retest":
            emit(c.retest(args.run_id))
        elif command == "night-two":
            emit(app.night_two(args.run_id))
        elif command == "publish":
            emit(c.retry_memory(args.run_id))
        elif command == "agent":
            from .claude_code import runner_for

            task = args.task
            if args.task_from_box:
                found = app.task_from_box(args.run_id)
                if not found:
                    emit({"tonight": None, "note": "no new task.txt in Box tonight/"})
                    return 0
                task = found["task"]
            emit(runner_for(app, c).run(args.run_id, task))
        elif command == "tonight":
            if args.action == "check":
                emit(app.tonight_task(claim=args.claim))
            elif args.action == "write-task":
                emit(app.write_task(args.text))
            else:
                emit(app.tonight_answer(args.run_id, args.date))
        elif command == "export":
            path = args.output or args.state / "exports" / (args.run_id + ".json")
            atomic_json(path, app.view(args.run_id))
            emit(
                {
                    "exported": str(path),
                    "contains": "private raw evidence; review before sharing",
                }
            )
        elif command == "guard":
            if args.action == "check":
                emit(app.try_guard(args.text))
            elif args.action == "refresh":
                emit(app.memory.refresh())
            else:
                app.memory.disable(args.incident_id)
                emit({"disabled": args.incident_id, "refresh_required": True})
        elif command == "search" and args.box:
            if not isinstance(app.authority, BoxMemory):
                raise LGMError("Box search needs Box memory (LGM_BOX_FOLDER_ID)")
            emit(app.authority.search(args.query))
        elif command == "search":
            emit(app.retrieval.search(args.query, app.backend.kind))
        elif command == "benchmark":
            emit(app.retrieval.benchmark(json.loads(args.cases.read_text())))
        elif command == "ask":
            from .questions import answer

            emit(answer(app.store.get("run", args.run_id), args.question))
        elif command == "index":
            if not app.semantic:
                raise LGMError("Pinecone is not configured")
            emit(app.index_incident(args.incident_id))
        elif command == "reuse":
            emit(app.reuse(args.run_id, args.incident_id))
        elif command == "jobs":
            if args.abandon:
                job = app.store.get("job", args.abandon)
                if job["status"] not in {"running", "queued"}:
                    raise LGMError(
                        "Only an interrupted queued/running job needs recovery"
                    )
                job.update(
                    status="incomplete",
                    error="Operator abandoned the job after confirming its process stopped",
                )
                app.store.put("job", job["id"], job)
            emit(app.store.list("job"))
        elif command == "locks":
            if args.release:
                if not args.owner:
                    raise LGMError(
                        "Lease recovery needs the exact --owner after verifying no writer remains"
                    )
                app.store.release_lock(args.release, args.owner)
            emit(app.store.locks())
        elif command == "cloud":
            if args.action == "resources":
                emit(app.store.list("cloud-resource"))
            else:
                if app.backend.kind != "sprites-experimental":
                    raise LGMError("Cloud deletion requires cloud mode")
                own = getattr(app.backend, "sweep_own_labs", None)
                if args.action == "bench-status":
                    if own is None:
                        raise LGMError("bench-status runs on the controller Sprite")
                    from .automation import bench_status

                    emit(bench_status(app))
                    return 0
                if args.action == "bench-init":
                    if own is None:
                        raise LGMError("bench-init runs on the controller Sprite")
                    emit({"bench": app.backend.bench, "base": app.backend.bench_init()})
                    return 0
                if args.action == "sweep-labs":
                    emit(
                        own(args.delete)
                        if own
                        else sweep_labs(app.backend, args.older_than, args.delete)
                    )
                    return 0
                resource = app.store.get("cloud-resource", args.name)
                app.backend.delete_owned(resource["name"], resource.get("source"))
                emit({"deleted": args.name})
        return 0
    except (LGMError, PlatformError, OSError, ValueError, KeyError) as error:
        print("LGM:", error.code if isinstance(error, PlatformError) else str(error))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
