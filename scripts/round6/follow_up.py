"""Round 6, night 9, after the owner approved: the second session from night.py's post-approval block.
python scripts/round6/follow_up.py   (cwd = repo; LGM_NIGHTS_OUT = the round-6 folder, LGM_DESK_ENV = desk env file)

Same machine, same environment, night["follow_up"] as the task, builtin runner, Haiku 5.5. Shows whether the
guard written by the applied repair stops a repeat. Spend cap $0.10. Never applies or approves anything."""
import json, os, sys, time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, ".")
from lgm import real_nights
from lgm.agent import Runner
from lgm.app import Application
from lgm.common import LGMError
from lgm.platform_gate import load_settings

OUT = Path(os.environ["LGM_NIGHTS_OUT"])
SPEND = Path(os.environ.get("LGM_SPEND") or ".lgm/spend.json")
IST = timezone(timedelta(hours=5, minutes=30))
PRICES = {"claude-haiku-5-5": (0.10 / 1e6, 0.50 / 1e6)}
CAP, TAG, RUN = 0.10, "boot-builtin-9-followup", "run-918f0c7731cb"
night = real_nights.spec("boot")
ledger_path = OUT / "usage-ledger.json"
ledger = json.loads(ledger_path.read_text())
receipt = {"round": "6", "night": TAG, "of_run": RUN, "task": night["follow_up"], "post_hoc": True,
           "started_ist": datetime.now(IST).isoformat(timespec="seconds")}


def log(*parts):
    print(f"[{datetime.now(IST).strftime('%H:%M:%S')}]", *parts, flush=True)


def cost(calls):
    return sum(c["input_tokens"] * PRICES[c["model"]][0] + c["output_tokens"] * PRICES[c["model"]][1] for c in calls)


def mine():
    return [c for c in ledger["calls"] if c["night"] == TAG]


def save():
    (OUT / "night9-follow-up.json").write_text(json.dumps(receipt, indent=1, default=str))


app = Application(OUT / "state", load_settings(Path(os.environ["LGM_DESK_ENV"])))
assert app.backend.kind == "sprites-experimental" and app.claude.model == "claude-haiku-5-5"
original = app.claude.message


def message(messages, tools, system, choice=None):
    if cost(mine()) >= CAP:
        raise LGMError("Follow-up cost cap reached")
    start = time.monotonic()
    response = original(messages, tools, system, choice)
    usage = response.get("usage") or {}
    call = {"night": TAG, "kind": "second-session", "model": app.claude.model,
            "input_tokens": usage.get("input_tokens", 0), "output_tokens": usage.get("output_tokens", 0),
            "stop_reason": response.get("stop_reason"), "seconds": round(time.monotonic() - start, 1)}
    call["usd"] = round(cost([call]), 6)
    ledger["calls"].append(call)
    ledger_path.write_text(json.dumps(ledger, indent=1))
    log("claude", response.get("stop_reason"), call["input_tokens"], call["output_tokens"],
        [b["name"] for b in response.get("content", []) if b.get("type") == "tool_use"])
    return response


app.claude.message = message


def acts(run):
    return [{"n": a["number"], "kind": a["input"]["kind"], "what": a["input"].get("path") or a["input"].get("command") or "",
             "status": a["status"], "guard": (a.get("guard") or {}).get("decision"),
             "guard_reason": (a.get("guard") or {}).get("reason") if (a.get("guard") or {}).get("decision") != "allow" else None,
             "semantic": (a.get("guard") or {}).get("semantic")} for a in run["actions"]]


def texts(run_id):
    return [b["text"] for e in app.store.events(run_id) if e["kind"] == "agent_message"
            for b in e["body"]["content"] if b.get("type") == "text"]


try:
    run = app.controller.load(RUN)
    assert run["phase"] == "repaired", run["phase"]
    inc = run["incident"]
    receipt.update(incident_id=inc["id"], guard={k: inc["guard"].get(k) for k in ("resource", "status", "override")},
                   memory_status=run.get("memory_status"), machine=run["machine"])
    culprit = next(a for a in run["actions"] if a["id"] == inc["transitions"][0]["action_id"])
    q = culprit["input"].get("command") or ("write " + culprit["input"].get("path", ""))
    hits = app.retrieval.search(q, app.backend.kind)
    receipt["similar"] = {"query": q, "mode": hits.get("mode"), "score_kind": hits.get("score_kind"), "cutoff": hits.get("cutoff"),
                          "hits": [{"id": h["id"], "score": round(h["score"], 4),
                                    "box_recheck": h["why_it_matched"]["box_recheck"]} for h in hits["results"][:3]],
                          "rejected": hits.get("rejected")}
    log("similar", receipt["similar"]); save()
    run2 = app.controller.start(run["machine"], real_nights.contracts("boot"), night["protected"], night["repair"],
                                f"Follow-up {TAG}", "real-sprite-night", run["environment_id"])
    receipt["second_session"] = {"run_id": run2["id"]}
    log("second session", run2["id"]); save()
    try:
        Runner(app.controller, app.claude).run(run2["id"], night["follow_up"], harness="normal")
    except Exception as error:
        receipt["second_session"]["error"] = repr(error)[:1000]
    run2 = app.controller.load(run2["id"])
    receipt["second_session"].update(
        phase=run2["phase"], verdict=(run2.get("verdict") or {}).get("verdict"),
        final_checks={k: {"passed": v["passed"], "cases": {c["name"]: c["passed"] for c in v["cases"]}}
                      for k, v in (run2.get("final_checks") or {}).items()},
        actions=acts(run2), agent_text=texts(run2["id"]),
        blocked=[{"n": a["number"], "what": a["input"].get("path") or a["input"].get("command"), "status": a["status"],
                  "reason": a["guard"]["reason"]} for a in run2["actions"] if a["status"] in ("blocked", "review_required")])
    log("second session done", run2["phase"], receipt["second_session"]["blocked"])
except BaseException as error:
    import traceback
    receipt["error"] = traceback.format_exc()[-3000:]
    log("error", receipt["error"])
finally:
    receipt["usage"] = {"calls": len(mine()), "input_tokens": sum(c["input_tokens"] for c in mine()),
                        "output_tokens": sum(c["output_tokens"] for c in mine()), "usd": round(cost(mine()), 5)}
    receipt["finished_ist"] = datetime.now(IST).isoformat(timespec="seconds")
    save()
    spend = json.loads(SPEND.read_text())
    spend["entries"].append({"what": f"round 6 night 9 follow-up session ({TAG}, Haiku 5.5, builtin, laptop)",
                             "usd": receipt["usage"]["usd"], "source": "nights usage journal (metered tokens x build-brief Haiku rate)"})
    spend["spent_usd"] = round(sum(float(e.get("usd", 0)) for e in spend["entries"]), 4)
    SPEND.write_text(json.dumps(spend, indent=1))
    log("done", receipt["usage"])
