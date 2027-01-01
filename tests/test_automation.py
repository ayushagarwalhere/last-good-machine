import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from lgm import automation
from lgm.__main__ import main
from lgm.common import LGMError
from lgm.sprites import PlatformError, Response, Sprites


class FakeSprites:
    """Records requests; answers like the 2026-12-01 API (automation wrapped in "data")."""

    def __init__(self, data=None, status=None):
        self.calls, self.data, self.status = [], data, status

    def request(self, method, path, payload=None):
        self.calls.append((method, path, payload))
        if self.status:
            raise PlatformError("http_error", self.status)
        return Response(202 if path.endswith("/run") else 200, {"data": self.data})


class FakeController:
    def __init__(self, run):
        self.run, self.applied = run, []

    def load(self, run_id):
        return self.run


class FakeApp:
    def __init__(self, phase, proposals=()):
        self.claude = object()
        self.seeded = []
        self.controller = FakeController(
            {"id": "run-1", "phase": phase, "proposals": list(proposals)}
        )

    def seed_sample(self, night):
        self.seeded.append(night)
        return {"id": "run-1"}

    def apply(self, run_id, proposal_id):
        self.controller.applied.append(proposal_id)
        self.controller.run["phase"] = "repaired"


def runner_returning(app):
    class Runner:
        def __init__(self, controller, model):
            pass

        def run(self, run_id, task, harness):
            assert harness == "normal" and task
            return app.controller.run

    return Runner


class BodyTests(unittest.TestCase):
    def test_body_matches_brief(self):
        body = automation.body()
        self.assertEqual(
            body["when"],
            {"type": "cron", "expression": "30 1 * * *", "timezone": "Asia/Kolkata"},
        )
        action = body["action"]
        self.assertEqual(
            (action["type"], action["timeout"], action["after"]),
            ("exec", 3600, "sleep_if_woken"),
        )
        self.assertEqual(action["argv"][:2], ["/bin/sh", "-lc"])
        self.assertIn("python3 -m lgm", action["argv"][2])
        self.assertIn("night --unattended", action["argv"][2])
        self.assertTrue(body["enabled"])
        # The night never shares the desk's state or env file.
        self.assertIn("--state /home/sprite/lgm-night-state", action["argv"][2])
        self.assertIn("--env-file /home/sprite/lgm-night.env", action["argv"][2])
        self.assertNotIn("lgm-controller-state", action["argv"][2])

    def test_one_shot_cron_and_bad_cron(self):
        self.assertEqual(
            automation.plan("install", "lgm-controller-main", "40 18 1 1 *")[2]["when"][
                "expression"
            ],
            "40 18 1 1 *",
        )
        with self.assertRaises(LGMError):
            automation.plan("install", "lgm-controller-main", "* * * *; rm")

    def test_requests(self):
        api = FakeSprites({"name": "night"})
        automation.manage(api, "install", "lgm-controller-main")
        automation.manage(api, "run", "lgm-controller-main")
        automation.manage(api, "status", "lgm-controller-main")
        base = "/sprites/lgm-controller-main/automations/night"
        self.assertEqual(
            api.calls,
            [
                ("PUT", base, automation.body()),
                ("POST", base + "/run", None),
                ("GET", base, None),
            ],
        )

    def test_dry_run_sends_nothing(self):
        result = automation.manage(None, "install", "lgm-controller-main", dry_run=True)
        self.assertEqual(result["method"], "PUT")
        self.assertEqual(
            result["url"],
            "https://api.sprites.dev/v1/sprites/lgm-controller-main/automations/night",
        )
        self.assertEqual(result["body"], automation.body())

    def test_cli_dry_run_needs_no_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = io.StringIO()
            argv = [
                "lgm",
                "--env-file",
                str(Path(tmp) / "none.env"),
                "cloud",
                "automation",
                "run",
                "--dry-run",
            ]
            with (
                patch.object(sys, "argv", argv),
                patch.object(Sprites, "request") as sent,
                contextlib.redirect_stdout(out),
            ):
                self.assertEqual(main(), 0)
            sent.assert_not_called()
            printed = json.loads(out.getvalue())
            self.assertEqual((printed["method"], printed["body"]), ("POST", None))
            self.assertTrue(printed["url"].endswith("/automations/night/run"))


class AllowlistTests(unittest.TestCase):
    def test_bad_sprite_name_rejected(self):
        for name in ("../tokens", "lgm?x=1", "LGM", ""):
            with self.assertRaises(LGMError):
                automation.plan("install", name)

    def test_transport_allowlist_still_strict(self):
        api = Sprites("token")
        for path in (
            "/tokens",
            "/sprites/x?y=abc",
            "/sprites/x?y=1;rm",
            "/sprites/../tokens",
            "/sprites/x/../../tokens",
        ):
            with self.assertRaises(ValueError):
                api.request("GET", path)

    def test_automation_paths_pass_the_allowlist(self):
        api = Sprites("token")
        api._opener = SimpleNamespace(
            open=lambda *a, **k: (_ for _ in ()).throw(OSError())
        )
        for method, path, payload in (
            automation.plan(op, "lgm") for op in ("install", "status", "run")
        ):
            with self.assertRaises(
                PlatformError
            ):  # reached the network, not the allowlist
                api.request(method, path, payload)


class StatusTests(unittest.TestCase):
    def test_desk_status_in_ist(self):
        api = FakeSprites(
            {
                "next_run_at": "2026-12-31T20:00:00Z",
                "next_runs": ["2026-12-31T20:00:00Z"],
                "last_exit_code": 0,
                "last_triggered_at": "2026-12-30T20:00:01Z",
            }
        )
        self.assertEqual(
            automation.desk_status(api, "lgm"),
            {
                "installed": True,
                "next_run_ist": "01 Jan 01:30 IST",
                "last_exit_code": 0,
                "last_triggered_at": "31 Dec 01:30 IST",
            },
        )

    def test_never_run_and_paused(self):
        status = automation.desk_status(
            FakeSprites({"next_run_at": None, "next_runs": [], "last_exit_code": None}),
            "lgm",
        )
        self.assertEqual(
            (
                status["next_run_ist"],
                status["last_exit_code"],
                status["last_triggered_at"],
            ),
            (None, None, None),
        )

    def test_missing_automation(self):
        self.assertFalse(
            automation.desk_status(FakeSprites(status=404), "lgm")["installed"]
        )
        with self.assertRaises(PlatformError):
            automation.desk_status(FakeSprites(status=503), "lgm")


class NightTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.spend = Path(self.tmp.name) / "spend.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_spend_guard_refuses_before_any_work(self):
        self.spend.write_text(json.dumps({"cap_usd": 1.0, "entries": [{"usd": 0.9}]}))
        app = FakeApp("healthy")
        with self.assertRaises(LGMError) as caught:
            automation.run_night(app, "shared-config", self.spend, 0.2)
        self.assertIn("Spend guard", str(caught.exception))
        self.assertEqual(app.seeded, [])

    def test_repairs_applies_and_logs_spend(self):
        self.spend.write_text(json.dumps({"cap_usd": 8.0, "entries": []}))
        verified = {
            "id": "proposal-1",
            "status": "verified",
            "proposal": {"op": "restore_paths"},
        }
        app = FakeApp("awaiting_approval", [verified])
        with patch("lgm.agent.Runner", runner_returning(app)):
            code, summary = automation.run_night(
                app, "shared-config", self.spend, 0.2, repair="apply"
            )
        self.assertEqual((code, app.controller.applied), (0, ["proposal-1"]))
        self.assertIn("phase=repaired", summary)
        self.assertEqual(
            [e["usd"] for e in json.loads(self.spend.read_text())["entries"]], [0.2]
        )

    def test_verified_repair_is_held_for_the_owner_by_default(self):
        verified = {
            "id": "proposal-1",
            "status": "verified",
            "proposal": {"op": "isolate_shared"},
        }
        app = FakeApp("awaiting_approval", [verified])
        with patch("lgm.agent.Runner", runner_returning(app)):
            code, summary = automation.run_night(app, "shared-config", self.spend, 0.2)
        self.assertEqual((code, app.controller.applied), (0, []))
        self.assertIn("phase=awaiting_approval repair=held", summary)

    def test_unknown_repair_policy_is_refused(self):
        with self.assertRaises(LGMError):
            automation.run_night(
                FakeApp("healthy"), "shared-config", self.spend, 0.2, "yolo"
            )

    def test_unrepaired_night_exits_non_zero(self):
        app = FakeApp("investigated")
        with patch("lgm.agent.Runner", runner_returning(app)):
            code, _ = automation.run_night(app, "shared-config", self.spend, 0.2)
        self.assertEqual(code, 1)
        self.assertFalse(self.spend.exists())  # no ledger file: no cap, nothing written

    def test_cli_failure_writes_log_line(self):
        log = Path(self.tmp.name) / "night.log"
        argv = [
            "lgm",
            "--state",
            str(Path(self.tmp.name) / "app"),
            "--env-file",
            str(Path(self.tmp.name) / "none.env"),
            "night",
            "--unattended",
            "--log",
            str(log),
            "--spend",
            str(self.spend),
        ]
        with patch.object(sys, "argv", argv), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main(), 2)  # local mode has no Claude connector
        lines = log.read_text().splitlines()
        self.assertEqual(len(lines), 1)
        self.assertIn("night=shared-config exit=2 failed:", lines[0])

    def test_unattended_flag_required(self):
        with (
            patch.object(sys, "argv", ["lgm", "night"]),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            with self.assertRaises(SystemExit):
                main()


class RealNightSeedTests(unittest.TestCase):
    def test_real_night_is_seeded_and_its_receipt_has_no_file_contents(self):
        from lgm.backends import LocalBackend
        from lgm.controller import Controller
        from lgm.memory import LocalMemory, MemoryManager
        from lgm.real_nights import CONFPARSE_1
        from lgm.store import Store

        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "store")
            backend = LocalBackend(Path(tmp) / "sim")
            controller = Controller(
                store, backend, MemoryManager(store, LocalMemory(Path(tmp) / "mem"))
            )
            app = SimpleNamespace(backend=backend, controller=controller, store=store)
            run, task = automation.seed_night(app, "shared-config-parser")
            self.assertIn("confparse", task)
            self.assertEqual(run["phase"], "recording")
            self.assertIn("vendor", backend.prefixes)
            receipt = automation.night_receipt(app, run["id"])
            self.assertEqual(receipt["driver"], "local")
            self.assertEqual(receipt["investigation"]["labs"], [])
            self.assertNotIn(CONFPARSE_1[:40], json.dumps(receipt))
            # the written receipt names the guard rules the night ran under, and a later
            # rewrite (a held night decided after a redeploy) keeps them
            out = Path(tmp) / "nights"
            automation.write_receipt(app, run["id"], out)
            written = json.loads(
                (out / f"{run['id']}.json").read_text(encoding="utf-8")
            )
            self.assertEqual(written["guard_policy"], automation.guard_policy())
            self.assertFalse(written["guard_policy"]["rank_fusion_holds"])
            with patch.object(automation, "guard_policy", return_value={"guard": "v9"}):
                automation.write_receipt(app, run["id"], out)
            again = json.loads((out / f"{run['id']}.json").read_text(encoding="utf-8"))
            self.assertEqual(again["guard_policy"], written["guard_policy"])

    def test_night_runs_in_a_recorded_environment(self):
        from lgm.backends import LocalBackend
        from lgm.controller import Controller
        from lgm.memory import LocalMemory, MemoryManager
        from lgm.store import Store

        env = "env-" + "ab" * 12
        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "store")
            backend = LocalBackend(Path(tmp) / "sim")
            controller = Controller(
                store, backend, MemoryManager(store, LocalMemory(Path(tmp) / "mem"))
            )
            app = SimpleNamespace(
                backend=backend, controller=controller, store=store, claude=None
            )
            automation.run_night(
                app,
                "shared-config-parser",
                Path(tmp) / "spend.json",
                0.05,
                scripted=True,
                environment_id=env,
            )
            (run,) = store.list("run")
            self.assertEqual(run["environment_id"], env)
            for bad, night in (
                ("env-nope", "shared-config-parser"),
                (env, "shared-config"),
            ):
                with self.assertRaises(LGMError):
                    automation.run_night(
                        app, night, Path(tmp) / "spend.json", 0.05, environment_id=bad
                    )

    def test_scripted_smoke_catches_and_holds_the_isolation_repair(self):
        from lgm.backends import LocalBackend
        from lgm.controller import Controller
        from lgm.memory import LocalMemory, MemoryManager
        from lgm.store import Store

        with tempfile.TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "store")
            backend = LocalBackend(Path(tmp) / "sim")
            controller = Controller(
                store, backend, MemoryManager(store, LocalMemory(Path(tmp) / "mem"))
            )
            app = SimpleNamespace(
                backend=backend, controller=controller, store=store, claude=None
            )
            code, summary = automation.run_night(
                app,
                "shared-config-parser",
                Path(tmp) / "spend.json",
                0.05,
                receipt_dir=Path(tmp) / "nights",
                scripted=True,
            )
            self.assertEqual(code, 0, summary)
            self.assertIn("repair=held", summary)
            receipt = json.loads(
                next((Path(tmp) / "nights").glob("*.json")).read_text()
            )
            self.assertEqual(receipt["investigation"]["status"], "reproduced")
            self.assertEqual(
                [
                    (p["op"], p["status"])
                    for p in receipt["proposals"]
                    if p["op"] in {"restore_file", "isolate_shared"}
                ],
                [("restore_file", "rejected"), ("isolate_shared", "verified")],
            )
            self.assertFalse((Path(tmp) / "spend.json").exists())  # no model, no spend
            # A kept bench with a held night: the next night refuses before create() restores it.
            backend.bench = receipt["machine"]
            with (
                patch.object(backend, "create") as create,
                self.assertRaisesRegex(
                    LGMError, "awaiting_approval: approve or decline"
                ),
            ):
                automation.run_night(
                    app,
                    "shared-config-parser",
                    Path(tmp) / "spend.json",
                    0.05,
                    scripted=True,
                )
            create.assert_not_called()


if __name__ == "__main__":
    unittest.main()
