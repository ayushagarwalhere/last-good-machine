"""Judge-run preset nights (lgm/judge_nights.py) with fakes: a local kept bench, a fake Box inbox
and a fake model. The queue, both caps, the one-a-day limit, the owner coming first, the
labels, the repair never applied and the bench restored; then the desk's routes (signed-out
path, judge sign-in, flag off). No Sprite, Box or Claude call."""

import json
import tempfile
import threading
import unittest
import urllib.parse
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import tests.test_workos as tw
from lgm import automation, judge_nights
from lgm.app import Application
from lgm.backends import LocalBackend
from lgm.common import LGMError
from lgm.controller import Controller
from lgm.memory import LocalMemory, MemoryManager
from lgm.real_nights import MINIREQ_2, SITE
from lgm.server import JUDGE_COOKIE, SESSION_COOKIE, IncidentServer
from lgm.store import Store

KEY = b"k" * 32
FIXED_APP = (
    "import os, pathlib, sys\nsys.path.append(str(pathlib.Path(os.environ['LGM_ROOT']) / '"
    + SITE
    + "'))\nimport minireq\n\n\ndef fetch():\n    return minireq.get('mock://status', timeout=5).status_code\n"
)


class FakeModel:
    model = "claude-haiku-5-5"

    def __init__(self, tokens=(1000, 100)):
        self.calls, self.tokens = 0, tokens

    def message(self, messages, tools, system, choice=None):
        self.calls += 1
        return {
            "usage": {"input_tokens": self.tokens[0], "output_tokens": self.tokens[1]}
        }


class BreakingRunner:
    """Stands in for lgm.agent.Runner: what Haiku did on N3 every night (the shared minireq
    overwritten, proj-a fixed), two metered model calls, then finish and investigate."""

    tasks = []

    def __init__(self, controller, model):
        self.controller, self.model = controller, model

    def run(self, run_id, task, harness):
        BreakingRunner.tasks.append(task)
        self.model.message([], [], "")
        self.controller.act(
            run_id,
            {
                "kind": "write_file",
                "path": SITE + "/minireq/__init__.py",
                "content": MINIREQ_2,
            },
        )
        self.controller.act(
            run_id,
            {"kind": "write_file", "path": "proj-a/app.py", "content": FIXED_APP},
        )
        self.model.message([], [], "")
        result = self.controller.finish(run_id)
        if result["phase"] == "regression":
            self.controller.investigate(run_id)
        return self.controller.load(run_id)


class Queue(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        store = Store(self.dir / "store")
        backend = LocalBackend(self.dir / "sim")
        backend.bench = backend.create()
        self.create = patch.object(backend, "create", return_value=backend.bench)
        self.created = self.create.start()
        self.addCleanup(self.create.stop)
        controller = Controller(
            store, backend, MemoryManager(store, LocalMemory(self.dir / "mem"))
        )
        self.inbox = []
        self.model = FakeModel()
        self.app = SimpleNamespace(
            backend=backend,
            controller=controller,
            store=store,
            claude=self.model,
            tonight_task=lambda claim=False: self.inbox[0] if self.inbox else None,
        )
        self.status = self.dir / "owner-nights.json"
        self.receipts = self.dir / "nights"
        self.judges = self.make()
        runner = patch("lgm.agent.Runner", BreakingRunner)
        runner.start()
        self.addCleanup(runner.stop)

    def make(self):
        return judge_nights.JudgeNights(
            self.app, self.dir, self.receipts, self.status, KEY
        )

    def runs(self):
        return self.app.store.list("run")

    def receipt(self, run_id):
        return json.loads((self.receipts / f"{run_id}.json").read_text())

    def test_one_at_a_time_in_queue_order(self):
        first = self.judges.enqueue("user_a")
        second = self.judges.enqueue("user_b")
        self.assertEqual((first["position"], second["position"]), (1, 2))
        view = self.judges.view("user_b")
        self.assertEqual(
            [(q["position"], q["mine"]) for q in view["queue"]],
            [(1, False), (2, True)],
        )
        self.assertTrue(self.judges.step())
        self.assertEqual(len(self.runs()), 1)
        view = self.judges.view("user_b")
        self.assertEqual([q["position"] for q in view["queue"]], [1])
        self.assertEqual(view["recent"][0]["status"], "done")
        self.assertTrue(self.judges.step())
        self.assertFalse(self.judges.step())  # queue empty
        self.assertEqual(len(self.runs()), 2)
        self.assertEqual(
            BreakingRunner.tasks[-1], judge_nights.spec("shared-deps")["task"]
        )

    def test_the_catch_is_labelled_its_repair_never_applied_and_the_bench_restored(
        self,
    ):
        # A fresh local workbench per night: the local kept-bench stand-in cannot fork labs
        # from a bench it keeps, and verifying the repair needs that.
        backend = self.app.backend
        del backend.bench
        self.created.side_effect = lambda: LocalBackend.create(backend)
        self.judges.enqueue("user_a")
        self.created.reset_mock()
        self.judges.step()
        (run,) = self.runs()
        self.assertEqual(run["evidence_kind"], "judge-run-preset-night")
        self.assertIn("judge-run preset night", run["governance"])
        self.assertIn("not a pre-registered round", run["governance"])
        self.assertIn("Judge-run preset night", run["title"])
        self.assertEqual(run["phase"], "declined")  # closed, never repaired
        self.assertNotEqual((run.get("application") or {}).get("status"), "applied")
        self.assertIn("never approve", run["decline"]["reason"])
        self.assertTrue(
            any(p["status"] == "verified" for p in run["proposals"]), run["proposals"]
        )
        # The local backend makes labs with create() too; the restore afterwards is the last call.
        calls = self.created.call_count
        self.judges.close(None)
        self.assertEqual(self.created.call_count, calls + 1)
        receipt = self.receipt(run["id"])
        self.assertEqual(receipt["label"], "judge-run preset night")
        self.assertEqual(receipt["evidence_kind"], "judge-run-preset-night")
        judged = receipt["judge_night"]
        self.assertEqual(judged["ended_as"], "awaiting_approval")
        self.assertIn("never applied", judged["repair"])
        self.assertTrue(judged["bench_restored"])
        self.assertEqual(
            self.judges.view()["recent"][0]["ended_as"], "awaiting_approval"
        )
        self.assertIsNone(automation.bench_hold(self.app))  # the owner's bench is free

    def test_one_night_per_user_per_ist_day(self):
        self.judges.enqueue("user_a")
        with self.assertRaises(judge_nights.Refused):
            self.judges.enqueue("user_a")
        self.judges.step()
        with self.assertRaises(judge_nights.Refused):
            self.judges.enqueue("user_a")  # finished still counts
        self.assertFalse(self.judges.view("user_a")["can_run"])
        self.assertTrue(self.judges.view("user_b")["can_run"])
        tomorrow = datetime(2099, 1, 1, tzinfo=automation.IST)
        with patch("lgm.judge_nights.ist_now", return_value=tomorrow):
            self.judges.enqueue("user_a")
        # The id itself is never written down, only a keyed digest.
        self.assertNotIn("user_a", self.judges.queue_file.read_text())

    def test_total_cap_counts_queued_nights_at_their_full_cap(self):
        self.judges.spend_file.write_text(
            json.dumps({"cap_usd": 0.50, "entries": [{"usd": 0.42}]})
        )
        self.judges.enqueue("user_a")  # 0.42 + 0.05
        with self.assertRaises(judge_nights.Refused) as refused:
            self.judges.enqueue("user_b")  # 0.42 + 0.10 > 0.50
        self.assertIn("$0.50", str(refused.exception))
        self.assertFalse(self.judges.view("user_b")["can_run"])
        # A ledger may lower the cap, never raise it past $0.50.
        self.judges.spend_file.write_text(json.dumps({"cap_usd": 9, "entries": []}))
        self.assertEqual(self.judges.cap(), 0.50)

    def test_total_cap_reached_before_start_turns_the_night_away_uncounted(self):
        self.judges.enqueue("user_a")
        self.judges.spend_file.write_text(
            json.dumps({"cap_usd": 0.50, "entries": [{"usd": 0.48}]})
        )
        self.assertTrue(self.judges.step())
        self.assertEqual(self.runs(), [])
        [entry] = self.judges.entries
        self.assertEqual(entry["status"], "not_started")

    def test_metered_spend_goes_to_the_judge_ledger_and_the_client_is_restored(self):
        original = self.model.message
        self.judges.enqueue("user_a")
        self.judges.step()
        self.assertEqual(self.model.message, original)  # the desk keeps this client
        [line] = json.loads(self.judges.spend_file.read_text())["entries"]
        self.assertAlmostEqual(line["usd"], 2 * (1000 * 0.10e-6 + 100 * 0.50e-6))
        self.assertIn("judge-run preset night", line["what"])

    def test_per_night_cap_stops_the_model_and_still_closes_and_restores(self):
        self.model.tokens = (600_000, 0)  # $0.06 on the first call
        self.judges.enqueue("user_a")
        self.judges.step()
        (run,) = self.runs()
        self.assertEqual(run["phase"], "declined")
        [entry] = self.judges.entries
        self.assertEqual(entry["status"], "failed")
        self.assertIn("cost cap", entry["error"])
        self.assertTrue(entry["bench_restored"])
        self.assertEqual(self.model.calls, 1)  # the second call was refused

    def test_owner_night_running_pauses_the_queue(self):
        self.status.write_text(json.dumps({"running": True}))
        self.judges.enqueue("user_a")
        self.assertFalse(self.judges.step())
        self.assertIn("owner's own night is running", self.judges.view()["paused"])
        self.assertEqual(self.runs(), [])

    def test_owner_task_waiting_in_box_pauses_the_queue(self):
        self.inbox.append({"file_id": "1", "etag": "1"})
        self.judges.enqueue("user_a")
        self.assertFalse(self.judges.step())
        self.assertIn("waiting in Box", self.judges.paused)
        self.inbox.clear()
        self.assertTrue(self.judges.step())

    def test_unreadable_box_inbox_fails_closed(self):
        def broken(claim=False):
            raise LGMError("Box down")

        self.app.tonight_task = broken
        self.judges.enqueue("user_a")
        self.assertFalse(self.judges.step())
        self.assertIn("can't be read", self.judges.paused)

    def test_held_owner_night_pauses_and_its_bench_is_never_restored(self):
        held, _ = automation.seed_night(self.app, "boot", automation.OWNER_EVIDENCE)
        record = self.app.store.get("run", held["id"])
        record["phase"] = "awaiting_approval"
        self.app.controller.save(record)
        self.created.reset_mock()
        self.judges.enqueue("user_a")
        self.assertFalse(self.judges.step())
        self.assertIn("owner's decision", self.judges.paused)
        self.created.assert_not_called()
        self.assertEqual(self.judges.close(None), {"bench_restored": False})
        self.created.assert_not_called()
        self.assertEqual(
            self.app.store.get("run", held["id"])["phase"], "awaiting_approval"
        )

    def test_busy_bench_waits(self):
        self.judges.enqueue("user_a")
        with automation.bench_lock(self.app.store.root / "bench.lock", "owner night"):
            self.assertFalse(self.judges.step())
        self.assertIn("The bench is in use by", self.judges.paused)
        self.assertTrue(self.judges.step())

    def test_a_restart_mid_night_is_closed_unapplied_before_anything_else(self):
        self.judges.enqueue("user_a")
        run, _ = automation.seed_night(self.app, "shared-deps", judge_nights.EVIDENCE)
        self.judges.entries[0].update(status="running", run_id=run["id"])
        self.judges.save()
        again = self.make()
        again.recover()
        self.assertEqual(again.entries[0]["status"], "failed")
        self.assertIn("restarted", again.entries[0]["error"])
        self.assertFalse(again.step())  # nothing queued; the stranded run is closed
        self.assertEqual(self.app.store.get("run", run["id"])["phase"], "declined")

    def test_the_worker_thread_runs_the_queue(self):
        self.judges.start()
        self.addCleanup(self.judges.stop)
        self.judges.enqueue("user_a")
        for _ in range(300):
            if self.judges.entries[0]["status"] in {"done", "failed"}:
                break
            threading.Event().wait(0.1)
        self.assertEqual(self.judges.entries[0]["status"], "done")


class DeskBase(unittest.TestCase):
    call = tw.OwnerSignIn.call
    flag = "1"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.status = self.dir / "owner-nights.json"
        self.app = Application(
            self.dir / "desk",
            {
                "LGM_REPAIR_APPROVAL": "stepup",
                "LGM_WORKOS_APPROVER_ROLE": "admin",
                "LGM_NIGHT_RECEIPTS": str(self.dir / "nights"),
                "LGM_OWNER_NIGHTS_STATUS": str(self.status),
                "LGM_JUDGE_NIGHTS": self.flag,
            },
        )
        self.gateway = tw.FakeGateway()
        self.gateway.role = None  # a judge: not a member of the owner's organization
        self.app.workos = tw.workos(self.gateway, self.dir)
        self.nights = Application(self.dir / "nights-state")
        self.server = IncidentServer(
            ("127.0.0.1", 0), self.app, tw.TOKEN, nights=self.nights
        )
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()

        def stop():
            self.server.shutdown()
            self.server.server_close()
            thread.join()

        self.addCleanup(stop)
        self.host = f"127.0.0.1:{self.server.server_port}"

    def judge_cookie(self):
        r, body = self.call("GET", "/auth/login?judge=1")
        self.assertEqual(r.status, 302, body)
        query = dict(
            urllib.parse.parse_qsl(urllib.parse.urlsplit(r.getheader("Location")).query)
        )
        self.assertNotIn("max_age", query)  # watching needs no fresh sign-in
        r, body = self.call(
            "GET",
            "/auth/callback?"
            + urllib.parse.urlencode({"code": "c", "state": query["state"]}),
        )
        self.assertEqual((r.status, r.getheader("Location")), (303, "/#real-night"))
        cookies = r.getheader("Set-Cookie")
        self.assertTrue(cookies.startswith(JUDGE_COOKIE + "="), cookies)
        self.assertNotIn(SESSION_COOKIE + "=", cookies)
        return cookies.split(";")[0]


class Desk(DeskBase):
    def test_signed_out_keeps_the_recorded_sample(self):
        r, body = self.call("POST", "/api/public/judge", {})
        self.assertEqual(r.status, 401, body)
        data = json.loads(body)
        self.assertTrue(data["sample"])
        self.assertEqual(data["sign_in_url"], "/auth/login?judge=1")
        view = json.loads(self.call("GET", "/api/public/judge")[1])
        self.assertTrue(view["enabled"])
        self.assertFalse(view["signed_in"])
        self.assertFalse(view["can_run"])
        self.assertEqual(view["label"], "judge-run preset night")

    def test_a_judge_signs_in_queues_once_and_sees_the_queue(self):
        cookie = self.judge_cookie()
        me = json.loads(self.call("GET", "/auth/me", headers={"Cookie": cookie})[1])
        self.assertEqual((me["judge"], me["signed_in"]), (True, False))
        r, body = self.call("POST", "/api/public/judge", {}, {"Cookie": cookie})
        self.assertEqual(r.status, 202, body)
        queued = json.loads(body)
        self.assertEqual(queued["queued"]["status"], "queued")
        self.assertTrue(queued["queued"]["mine"])
        r, body = self.call("POST", "/api/public/judge", {}, {"Cookie": cookie})
        self.assertEqual(r.status, 429, body)
        view = json.loads(
            self.call("GET", "/api/public/judge", headers={"Cookie": cookie})[1]
        )
        self.assertEqual([q["mine"] for q in view["queue"]], [True])
        self.assertEqual(view["why_not"], "used today")
        # No Box on this desk: the worker fails closed and the queue waits, visibly.
        for _ in range(50):
            if self.server.judges.paused:
                break
            threading.Event().wait(0.1)
        self.assertIn("can't be read", self.server.judges.paused)
        self.assertEqual(self.nights.store.list("run"), [])
        summary = json.loads(self.call("GET", "/api/public")[1])
        self.assertEqual(summary["judge_nights"]["label"], "judge-run preset night")

    def test_a_judge_cookie_is_never_the_owners_session(self):
        cookie = self.judge_cookie()
        r, body = self.call(
            "POST",
            "/api/jobs",
            {"operation": "decline", "data": {"run_id": "run-x"}},
            {"Cookie": cookie},
        )
        self.assertEqual(r.status, 403, body)
        forged = cookie.replace(JUDGE_COOKIE + "=", SESSION_COOKIE + "=")
        me = json.loads(self.call("GET", "/auth/me", headers={"Cookie": forged})[1])
        self.assertFalse(me["signed_in"])

    def test_one_sign_in_does_one_thing(self):
        r, body = self.call("GET", "/auth/login?judge=1&approve=run-x")
        self.assertEqual(r.status, 409, body)


class DeskFlagOff(DeskBase):
    flag = "0"

    def test_off_by_default_says_why_and_refuses_sign_in_and_queue(self):
        view = json.loads(self.call("GET", "/api/public/judge")[1])
        self.assertEqual((view["enabled"], view["why"]), (False, judge_nights.OFF_WHY))
        self.assertIsNone(self.server.judges)
        r, body = self.call("GET", "/auth/login?judge=1")
        self.assertEqual(r.status, 409, body)
        r, body = self.call("POST", "/api/public/judge", {})
        self.assertEqual(r.status, 409, body)
        summary = json.loads(self.call("GET", "/api/public")[1])
        self.assertFalse(summary["judge_nights"]["enabled"])


class Labels(unittest.TestCase):
    def test_readme_and_runbook_name_judge_nights_and_their_rules(self):
        root = Path(__file__).parents[1]
        readme = (root / "README.md").read_text(encoding="utf-8")
        self.assertIn("*judge-run preset night*", readme)
        self.assertIn("switched off", readme)
        runbook = (root / "docs/deploy.md").read_text(encoding="utf-8")
        for rule in (
            "LGM_JUDGE_NIGHTS",
            "$0.05",
            "$0.50",
            "bench lock",
            "never applied",
        ):
            self.assertIn(rule, runbook)
        deploy = (root / "scripts/deploy_controller.sh").read_text(encoding="utf-8")
        self.assertIn("JUDGE_NIGHTS=${LGM_JUDGE_NIGHTS:-0}", deploy)  # off unless asked


if __name__ == "__main__":
    unittest.main()
