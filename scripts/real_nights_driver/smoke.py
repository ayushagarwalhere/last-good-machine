"""Live smoke: scripted sample night (delete-helper) with full recovery on Sprites."""
import base64, json, time, traceback
from common_drv import OUT, make_app, Tap
from lgm import fixture
from lgm.common import digest
from lgm.drill import recover

app = make_app("smoke-state", "project-a,project-b,.local/bin,shared")
tap = Tap(app.backend.api, None)
rec = {"started": time.time()}
machine = None
try:
    machine = app.backend.create()
    rec["machine"] = machine
    for path, (content, mode) in fixture.initial_files("sample").items():
        app.backend.write(machine, path, {"content": base64.b64encode(content.encode()).decode(), "mode": mode})
    env = "env-" + digest({"smoke": machine})[:24]
    run = app.controller.start(machine, fixture.contracts(False, "sample"), ["project-a/app.py"], fixture.REPAIR_PATHS,
                               "Live smoke: scripted sample night", "scripted-sprite-smoke", env)
    rec["run_id"] = run["id"]
    for a in fixture.actions("delete-helper"):
        app.controller.act(run["id"], a)
    run = app.controller.finish(run["id"])
    rec["phase_after_finish"] = run["phase"]
    t_inv = time.time()
    run = recover(app.controller, run["id"])
    rec["recover_s"] = round(time.time() - t_inv, 1)
    run = app.controller.load(run["id"])
    inv = run["investigation"]
    rec["phase"] = run["phase"]
    rec["probes"] = inv.get("probes")
    rec["transitions"] = [{"action": t["action_id"], "n": next(a["number"] for a in run["actions"] if a["id"] == t["action_id"]), "status": t["status"]} for t in inv["transitions"]]
    rec["tests_used"] = inv["tests_used"]
    rec["policy_inherited"] = sorted({str(o["isolation"].get("policy_inherited")) for o in inv["observed"]})
    rec["proposals"] = [{"op": p["proposal"]["op"], "path": p["proposal"].get("path"), "status": p["status"]} for p in run["proposals"]]
    rec["incident"] = (run.get("incident") or {}).get("id")
    # Egress audit: run the network probe on the workbench so a deny is recorded, then read it back.
    probe = (app.backend.code and open("lgm/probes/network.py").read())
    t_probe = time.time() * 1000
    rec["bench_probe"] = app.backend.api.exec_python(machine, probe)
    time.sleep(75)
    rec["egress_audit"] = app.backend.egress_audit(machine, t_probe - 5000, run_id=run["id"])
    rec["lease_errors"] = app.backend.lease_errors
    rec["leases_open"] = dict(app.backend.leases)
except BaseException as e:
    rec["error"] = traceback.format_exc()
finally:
    if machine:
        try:
            app.backend.delete_owned(machine); rec["deleted"] = machine
        except Exception as e:
            rec["delete_error"] = repr(e)
    status = {}
    for r in app.store.list("cloud-resource"):
        try:
            app.backend.api.request("GET", "/sprites/" + r["name"]); status[r["name"]] = 200
        except Exception as e:
            status[r["name"]] = getattr(e, "status", repr(e))
    rec["resources"] = status
    rec["api_events"] = tap.events
    rec["forks"] = sum(1 for e in tap.events if e["path"].endswith("/fork"))
    rec["keep_awake"] = [e for e in tap.events if "keep-awake" in e["path"]]
    (OUT / "smoke.json").write_text(json.dumps(rec, indent=1, default=str))
    print(json.dumps({k: rec.get(k) for k in ("run_id", "phase", "tests_used", "forks", "policy_inherited", "transitions", "proposals", "incident", "egress_audit", "keep_awake", "lease_errors", "error")}, indent=1, default=str))
    print({k: v for k, v in status.items() if v != 404}, "non-404 of", len(status))
