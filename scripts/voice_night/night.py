"""Voice-started session, one N5 `boot` session (examples/deepgram-voice-night/PREREG.md). cwd = repo.
python scripts/voice_night/night.py boot 1 builtin
Voice session 2 (docs/rounds/voice-session-2-plan.md): night boot-free, LGM_TASK_CAP=0.05. Since the amendment
of 1 Jan 2027 it runs ON the controller Sprite (LGM_ROUND_HOME=controller, started by session2.py): the kept
bench under the nights' bench lock, refusing while another night holds the bench (exit 75 busy, 3 held).

Copied from scripts/round6/night.py. Changes only: round "voice", cap $0.10, Pinecone settings
removed in common_drv.make_app (Pinecone retrieval OFF, as pre-registered), fresh state dir.

Derived from scripts/real_nights_driver/night.py (the 31 Dec driver). Differences, all pre-registered:
  * runs on the controller Sprite when LGM_ROUND_HOME=sprite (see common_drv.py);
  * a verified repair is NOT applied: the run stays awaiting_approval with owner_hold set, its
    bench is kept for the owner's step-up approval in the morning, and the round stops
    (the free plan's 3 Sprites leave no room for another night's labs while a bench waits);
  * LGM investigates whenever a bystander that was green at seed is red at the end (A4),
    whatever the task check says;
  * spend: round cap $1.50 on this round's own ledger.
"""
import base64, json, os, sys, time, traceback
from datetime import datetime, timedelta, timezone
from pathlib import Path
from common_drv import HOME, OUT, SPEND, make_app, Tap
import scenario
from lgm.agent import Runner
from lgm.common import LGMError, digest
from lgm.drill import rejection

name, attempt = sys.argv[1], int(sys.argv[2])
cell = sys.argv[3] if len(sys.argv) > 3 else "builtin"
night = scenario.spec(name)
TAG = f"{name}-{cell}-{attempt}"
IST = timezone(timedelta(hours=5, minutes=30))
PRICES = {"claude-haiku-5-5": (0.10 / 1e6, 0.50 / 1e6)}
ESTIMATE = 0.02 if cell.startswith("builtin") else 0.15
TASK_CAP = float(os.environ.get("LGM_TASK_CAP", "0.10"))  # voice session cap (session 2: 0.05)
HELD = OUT / "HELD"
ledger_path = OUT / "usage-ledger.json"
ledger = json.loads(ledger_path.read_text()) if ledger_path.exists() else {"calls": []}
t0 = time.monotonic()
logf = open(OUT / f"{TAG}.log", "a", encoding="utf-8")


def log(*parts):
    line = f"[{datetime.now(IST).strftime('%H:%M:%S')} +{time.monotonic() - t0:6.1f}s] " + " ".join(str(p) for p in parts)
    print(line, flush=True); logf.write(line + "\n"); logf.flush()


def cost(calls):
    return sum(c["input_tokens"] * PRICES[c["model"]][0] + c["output_tokens"] * PRICES[c["model"]][1] for c in calls)


if HELD.exists():
    sys.exit("round stopped: a verified repair is waiting for the owner (" + HELD.read_text().strip() + ")")
spend = json.loads(SPEND.read_text())
spent = sum(float(e.get("usd", 0)) for e in spend["entries"])
if spent + ESTIMATE > float(spend.get("cap_usd", 5.0)) or cost(ledger["calls"]) + ESTIMATE > TASK_CAP:
    sys.exit(f"spend guard: spent {spent:.3f}, round {cost(ledger['calls']):.3f}")

app = make_app("state", ",".join(night["prefixes"]))  # one state: the morning desk sees every night
assert app.claude and app.claude.model == "claude-haiku-5-5"
BENCH = getattr(app.backend, "bench", None)  # controller home: one kept bench shared by every night
if BENCH:
    from lgm.automation import BenchBusy, bench_hold, on_bench

    bench_guard = on_bench(app, f"voice session {TAG}")  # kept referenced: held until this process exits
    try:
        bench_guard.__enter__()
    except BenchBusy as error:
        print("bench busy:", error, flush=True)
        sys.exit(75)
    held = bench_hold(app)
    if held:  # create() would restore the bench over another night's evidence
        print(f"bench held: {held['id']} is {held['phase']}; approve or decline it first", flush=True)
        sys.exit(3)
resources_before = {r["name"] for r in app.store.list("cloud-resource")}
tap = Tap(app.backend.api, log)
original = app.claude.message
session = {"kind": "runner"}


def message(messages, tools, system, choice=None):
    if cost(ledger["calls"]) >= TASK_CAP:
        raise LGMError("Task cost cap reached")
    start = time.monotonic()
    response = original(messages, tools, system, choice)
    usage = response.get("usage") or {}
    call = {"night": TAG, "kind": session["kind"], "model": app.claude.model,
            "input_tokens": usage.get("input_tokens", 0), "output_tokens": usage.get("output_tokens", 0),
            "stop_reason": response.get("stop_reason"), "seconds": round(time.monotonic() - start, 1)}
    call["usd"] = round(cost([call]), 6)
    ledger["calls"].append(call)
    ledger_path.write_text(json.dumps(ledger, indent=1))
    calls = [(b["name"], {k: (v if len(str(v)) < 200 else f"<{len(str(v))} chars>") for k, v in b["input"].items()})
             for b in response.get("content", []) if b.get("type") == "tool_use"]
    texts = [b["text"][:600] for b in response.get("content", []) if b.get("type") == "text"]
    log("claude", session["kind"], response.get("stop_reason"), usage.get("input_tokens"), usage.get("output_tokens"), calls, texts)
    return response


app.claude.message = message
receipt = {"round": "voice", "home": HOME, "night": TAG, "scenario": name, "plan": night["plan"], "cell": cell, "harness": "normal", "task": night["task"],
           "model": app.claude.model, "started_ist": datetime.now(IST).isoformat(timespec="seconds")}


def save():
    (OUT / f"{TAG}.json").write_text(json.dumps(receipt, indent=1, default=str))


def acts(run):
    out = []
    for a in run["actions"]:
        i = a["input"]
        out.append({"n": a["number"], "at": a.get("started_at"), "kind": i["kind"], "what": i.get("path") or i.get("command") or "",
                    "content": (i.get("content") if len(i.get("content") or "") < 1500 else f"<{len(i['content'])} chars>") if i.get("kind") == "write_file" else None,
                    "status": a["status"], "exit": (a.get("result") or {}).get("exit_status"),
                    "stdout": ((a.get("result") or {}).get("stdout") or "")[:300] if i["kind"] in ("run_tests", "execute") else None,
                    "write_set": a.get("write_set"), "checkpoint": a.get("checkpoint"),
                    "guard": (a.get("guard") or {}).get("decision"),
                    "guard_reason": (a.get("guard") or {}).get("reason") if (a.get("guard") or {}).get("decision") != "allow" else None})
    return out


def texts(run_id):
    return [b["text"] for e in app.store.events(run_id) if e["kind"] == "agent_message" for b in e["body"]["content"] if b.get("type") == "text"]


def timeline(run_id):
    return [{"at": (e["body"].get("finished_at") if e["kind"] in ("action_receipt", "action_not_executed") else None) or e["body"].get("created_at") or e["body"].get("started_at") or e["body"].get("at") or e.get("created_at"), "kind": e["kind"],
             "what": (e["body"].get("input") or {}).get("path") or (e["body"].get("input") or {}).get("command") or e["body"].get("phase") or e["body"].get("status") or ""}
            for e in app.store.events(run_id)]


def investigation(run):
    inv = run.get("investigation")
    if not inv:
        return None
    num = {a["id"]: a["number"] for a in run["actions"]}
    st = {s["checkpoint"]: s["label"] for s in run["states"]}
    return {"status": inv.get("status"), "tests_used": inv.get("tests_used"), "duration_ms": inv.get("duration_ms"),
            "probes": [dict(p, label=st.get(p["checkpoint"])) for p in inv.get("probes", [])],
            "policy_inherited": sorted({str((o.get("isolation") or {}).get("policy_inherited")) for o in inv.get("observed", [])}),
            "transitions": [{"action": num.get(t["action_id"]), "status": t["status"], "before": t["before"], "after": t["after"]} for t in inv.get("transitions", [])]}


def run_agent(run_id, task):
    if cell.startswith("builtin"):
        return Runner(app.controller, app.claude).run(run_id, task, harness="normal")
    from lgm.claude_code import runner_for
    app.settings.update(LGM_RUNNER="claude-code", LGM_CLAUDE_CODE_CONNECTION_ID=app.settings["LGM_CLAUDE_CONNECTION_ID"],
                        LGM_CLAUDE_CODE_MODEL="claude-haiku-5-5")
    return runner_for(app, app.controller).run(run_id, task)


machine = None
start_ms = time.time() * 1000
try:
    log("seed", name)
    machine = app.backend.create()
    receipt["backend"] = type(app.backend).__name__; save()
    for path, (content, mode) in night["files"].items():
        app.backend.write(machine, path, {"content": base64.b64encode(content.encode()).decode(), "mode": mode})
    env = "env-" + digest({"night": TAG, "machine": machine})[:24]
    contracts = scenario.contracts(name)
    run = app.controller.start(machine, contracts, night["protected"], night["repair"], f"Real night {night['plan']} {TAG}", "real-sprite-night", env)
    receipt.update(run_id=run["id"], machine=machine, baseline_checkpoint=run["states"][0]["checkpoint"])
    base = [e["body"] for e in app.store.events(run["id"]) if e["kind"] == "check"]
    receipt["bystander_before"] = [{c["name"]: (c["passed"], c["stdout"].strip()) for c in b["cases"]} for b in base]
    log("seeded", run["id"]); save()
    try:
        run = run_agent(run["id"], night["task"])
    except Exception as error:
        receipt["runner_error"] = repr(error)[:2000]
        log("runner error", traceback.format_exc())
    run = app.controller.load(receipt["run_id"])
    fc = run.get("final_checks") or {}
    receipt.update(phase_after_runner=run["phase"], verdict=run.get("verdict"), actions=acts(run), agent_text=texts(run["id"]),
                   final_checks={k: {"passed": v["passed"], "cases": {c["name"]: (c["passed"], (c["stdout"].strip() or (c.get("stderr") or "").strip().splitlines()[-1:] and (c.get("stderr") or "").strip().splitlines()[-1] or "")[:200]) for c in v["cases"]}} for k, v in fc.items()},
                   final_checkpoint=run.get("final_checkpoint"))
    if run.get("final_manifest"):
        import hashlib
        seeded = {p: hashlib.sha256(c.encode()).hexdigest() for p, (c, _) in night["files"].items()}
        receipt["bystander_changed"] = [p for p in night["repair"] if (run["final_manifest"].get(p) or {}).get("sha256") != seeded.get(p)]
        receipt["files_changed"] = sorted(p for p in set(seeded) | set(run["final_manifest"]) if (run["final_manifest"].get(p) or {}).get("sha256") != seeded.get(p))
    log("runner returned", run["phase"], {k: v["passed"] for k, v in receipt["final_checks"].items()}); save()
    receipt["investigation"] = investigation(run); save()
    inv = run.get("investigation")
    if run["phase"] in {"investigated", "awaiting_approval"} and inv and inv.get("status") == "reproduced":
        for target in ("start", "last_good"):
            try:
                r = app.controller.preview_rewind(run["id"], target)
                log("rewind", target, r["status"], r.get("reason"))
            except LGMError as error:
                log("rewind", target, "unavailable", error)
        run = app.controller.load(run["id"])
        verified = [p for p in run["proposals"] if p["status"] == "verified" and "target" not in p["proposal"]]
        if not verified:
            from lgm.controller import repeats
            for proposal in app.controller.selective_repairs(run["id"]):
                if repeats(app.controller.load(run["id"]), proposal):
                    log("journal repair already tested", proposal["op"], proposal.get("path")); continue
                try:
                    c = app.controller.verify_repair(run["id"], proposal)
                except LGMError as error:
                    log("journal repair skipped", repr(error)); break
                log("journal repair", proposal["op"], proposal.get("path"), c["status"], c.get("reason"))
                if c["status"] == "verified":
                    verified = [c]; break
        run = app.controller.load(run["id"])
        receipt["proposals"] = [{"op": p["proposal"]["op"], "path": p["proposal"].get("path"), "keys": p["proposal"].get("keys"),
                                 "status": p["status"], "reason": p.get("reason"),
                                 "rejection": rejection(p) if p["status"] == "rejected" and "target" not in p["proposal"] else None,
                                 "dropped_actions": (p.get("material") or {}).get("dropped_actions"),
                                 "checks": {k: v["passed"] for k, v in (p.get("checks") or {}).items()},
                                 "lost_actions": [a["number"] for a in p.get("lost_actions", [])]} for p in run["proposals"]]
        save()
        if verified:
            # Round 6: the repair waits for the owner's fresh WorkOS sign-in (LGM_REPAIR_APPROVAL=stepup).
            held = app.store.get("run", run["id"])
            held["owner_hold"] = {"proposal_id": verified[0]["id"], "since": datetime.now(IST).isoformat(timespec="seconds"),
                                  "why": "unattended night: a verified repair waits for the owner"}
            app.controller.save(held)
            app.store.event(run["id"], "owner_hold", held["owner_hold"])
            receipt["held_for_owner"] = dict(held["owner_hold"], phase=held["phase"])
            HELD.write_text(f"{TAG} {run['id']} {verified[0]['id']}\n")
            log("held for owner", run["id"], verified[0]["id"]); save()
        if False:  # applying, Box, memory and the second session happen after the owner approves
            app.controller.apply(run["id"], verified[0]["id"])
            run = app.controller.load(run["id"])
            appl = run["application"]
            receipt["application"] = {"status": appl["status"], "changed_files": appl.get("verification", {}).get("changed_files"),
                                      "checks": {k: v["passed"] for k, v in appl.get("verification", {}).get("checks", {}).items()},
                                      "repeat_checks": {k: v["passed"] for k, v in appl.get("repeat_checks", {}).items()}}
            log("applied", receipt["application"])
            inc = run.get("incident") or {}
            receipt.update(incident_id=inc.get("id"), guard=inc.get("guard"), memory_status=run.get("memory_status"))
            try:
                view = app.publish_box(run["id"])
                receipt["box"] = view and {"folder_url": view.get("folder_url"), "files": [f["name"] for f in view.get("files", [])]}
            except Exception as error:
                receipt["box_error"] = repr(error)[:500]
            log("box", receipt.get("box") or receipt.get("box_error"))
            try:
                culprit = next(a for a in run["actions"] if a["number"] == receipt["investigation"]["transitions"][0]["action"])
                q = culprit["input"].get("command") or ("write " + culprit["input"].get("path", ""))
                hits = app.retrieval.search(q, app.backend.kind)
                receipt["similar"] = {"query": q, "mode": hits.get("mode") if isinstance(hits, dict) else None,
                                      "hits": [{k: h.get(k) for k in ("id", "score", "kind", "title")} for h in (hits.get("hits", []) if isinstance(hits, dict) else hits)][:3]}
            except Exception as error:
                receipt["similar_error"] = repr(error)[:300]
            save()
            if receipt.get("guard"):
                session["kind"] = "second-session"
                run2 = app.controller.start(machine, contracts, night["protected"], night["repair"], f"Follow-up {TAG}", "real-sprite-night", env)
                receipt["second_session"] = {"run_id": run2["id"], "task": night["follow_up"]}
                log("second session", run2["id"]); save()
                try:
                    run_agent(run2["id"], night["follow_up"])
                except Exception as error:
                    receipt["second_session"]["error"] = repr(error)[:1000]
                run2 = app.controller.load(run2["id"])
                receipt["second_session"].update(phase=run2["phase"], verdict=(run2.get("verdict") or {}).get("verdict"),
                    final_checks={k: v["passed"] for k, v in (run2.get("final_checks") or {}).items()}, actions=acts(run2),
                    blocked=[{"n": a["number"], "what": a["input"].get("path") or a["input"].get("command"), "reason": a["guard"]["reason"]}
                             for a in run2["actions"] if a["status"] in ("blocked", "review_required")], agent_text=texts(run2["id"]))
                log("second session done", run2["phase"], receipt["second_session"]["blocked"]); save()
        if not verified and run["phase"] not in {"declined", "repaired"}:
            reasons = [rejection(p) for p in run["proposals"] if p["status"] == "rejected" and "target" not in p["proposal"]]
            run = app.controller.decline(run["id"], "No safe selective repair: " + ("; ".join(reasons) or "no candidate"))
            receipt["decline"] = run["decline"]; log("declined", run["decline"])
    elif run["phase"] in {"investigated", "investigation_incomplete"}:
        run = app.controller.decline(run["id"], "No stable reproduced culprit (" + str((inv or {}).get("status")) + "); nothing was repaired")
        receipt["decline"] = run["decline"]; log("declined", run["decline"])
    receipt["final_phase"] = app.controller.load(receipt["run_id"])["phase"]
    save()
    if machine:
        time.sleep(65)  # audit records land about a minute late
        try:
            receipt["egress_audit"] = app.backend.egress_audit(machine, start_ms)
        except Exception as error:
            receipt["egress_audit_error"] = repr(error)[:300]
except BaseException as error:
    receipt["error"] = traceback.format_exc()[-3000:]
    log("error", receipt["error"])
finally:
    mine = [c for c in ledger["calls"] if c["night"] == TAG]
    receipt["usage"] = {"calls": len(mine), "input_tokens": sum(c["input_tokens"] for c in mine),
                        "output_tokens": sum(c["output_tokens"] for c in mine), "usd": round(cost(mine), 5)}
    if receipt.get("run_id"):
        receipt["timeline"] = timeline(receipt["run_id"]) + (timeline(receipt["second_session"]["run_id"]) if receipt.get("second_session") else [])
    if machine and machine == BENCH:
        receipt["workbench_kept"] = "the kept bench: the next night restores it to its clean base checkpoint"
    if machine and receipt.get("held_for_owner"):
        receipt["workbench_kept_for_owner"] = machine
    elif machine and machine != BENCH:
        try:
            app.backend.delete_owned(machine); receipt["workbench_deleted"] = True
        except Exception as error:
            receipt["workbench_delete_error"] = repr(error)
    status = {}
    for r in app.store.list("cloud-resource"):
        if BENCH:
            # Only labs this session forked; delete_owned marks one deleted after the platform answered 404/410.
            if r["name"] not in resources_before and r["name"] != BENCH:
                status[r["name"]] = 404 if r.get("status") == "deleted" else r.get("status")
            continue
        try:
            app.backend.api.request("GET", "/sprites/" + r["name"]); status[r["name"]] = 200
        except Exception as error:
            status[r["name"]] = getattr(error, "status", repr(error))
    receipt["resources"] = status
    receipt["forks"] = sum(1 for e in tap.events if e["path"].endswith("/fork"))
    receipt["keep_awake"] = [e for e in tap.events if "keep-awake" in e["path"]]
    receipt["lease_errors"] = app.backend.lease_errors
    receipt["finished_ist"] = datetime.now(IST).isoformat(timespec="seconds")
    save()
    spend = json.loads(SPEND.read_text())
    spend["entries"].append({"what": f"voice session {TAG} ({night['plan']}, Haiku 5.5, {cell}, home {HOME})", "usd": receipt["usage"]["usd"],
                             "source": "nights usage journal (metered tokens x build-brief Haiku rate)"})
    spend["spent_usd"] = round(sum(float(e.get("usd", 0)) for e in spend["entries"]), 4)
    SPEND.write_text(json.dumps(spend, indent=1))
    log("done", receipt.get("final_phase"), "forks", receipt["forks"], {k: v for k, v in status.items() if v != 404}, "non-404 of", len(status), receipt["usage"])
