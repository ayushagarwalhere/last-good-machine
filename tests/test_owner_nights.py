"""Owner-governed nights from Box tonight/task.txt (lgm/automation.py owner_night), with fakes:
a local kept bench, a fake Box inbox and a fake model. No Sprite, Box or Claude call."""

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
from lgm.backends import LocalBackend
from lgm.common import LGMError
from lgm.controller import Controller
from lgm.memory import LocalMemory, MemoryManager
from lgm.store import Store

TASK = {
    "task": "Make proj-a's dev server restart every night at 03:00.",
    "file_id": "111",
    "etag": "1",
    "task_source": "Box file task.txt, written by the owner at 02 Jan 02:10 IST",
}


class FakeModel:
    model = "claude-haiku-5-5"

    def __init__(self, tokens=(1000, 100)):
        self.calls, self.tokens = 0, tokens

    def message(self, messages, tools, system, choice=None):
        self.calls += 1
        return {
            "usage": {"input_tokens": self.tokens[0], "output_tokens": self.tokens[1]}
        }


class FinishingRunner:
    """Stands in for lgm.agent.Runner: one metered model call, then the controller's finish()."""

    def __init__(self, controller, model):
        self.controller, self.model = controller, model

    def run(self, run_id, task, harness):
        assert harness == "normal" and task == TASK["task"]
        self.model.message([], [], "")
        return self.controller.finish(run_id)


class Night(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        store = Store(self.dir / "store")
        backend = LocalBackend(self.dir / "sim")
        backend.bench = backend.create()  # one kept workbench, reused every night
        self.create = patch.object(backend, "create", return_value=backend.bench)
        self.created = self.create.start()
        self.addCleanup(self.create.stop)
        controller = Controller(
            store, backend, MemoryManager(store, LocalMemory(self.dir / "mem"))
        )
        self.inbox, self.claims, self.answers = [dict(TASK)], [], []
        self.app = SimpleNamespace(
            backend=backend,
            controller=controller,
            store=store,
            claude=FakeModel(),
            tonight_task=self.tonight_task,
            tonight_answer=lambda run_id, stamp: self.answers.append(run_id),
            note_facts=lambda: None,
            publish_case=self.publish_case,
        )
        self.cases = []
        self.spend = self.dir / "owner-nights-spend.json"
        self.spend.write_text(json.dumps({"cap_usd": 0.20, "entries": []}))
        self.status = self.dir / "owner-nights.json"

    def publish_case(self, run_id, receipt):
        assert receipt["run_id"] == run_id and receipt["governance"]
        self.cases.append(run_id)
        case = {"folder": f"incidents/{run_id}", "files": []}
        run = self.app.store.get("run", run_id)
        run["box_case_files"] = case  # as Application.publish_case keeps it on the run
        self.app.controller.save(run)
        return case

    def tonight_task(self, claim=False):
        task = self.inbox[0] if self.inbox else None
        if task and claim:
            self.claims.append(task["etag"])
            self.inbox.pop(0)
        return task

    def poll(self, **kw):
        with patch("lgm.agent.Runner", FinishingRunner):
            return automation.owner_night(
                self.app, self.spend, self.status, self.dir / "nights", **kw
            )

    def state(self):
        return json.loads(self.status.read_text(encoding="utf-8"))

    def test_empty_inbox_does_nothing(self):
        self.inbox.clear()
        self.assertEqual(self.poll(), (0, "no new task.txt in Box tonight/", False))
        self.assertEqual(self.app.store.list("run"), [])
        self.created.assert_not_called()
        self.assertEqual(
            (self.state()["bench"], self.state()["task_waiting"]), ("free", False)
        )
        self.assertIn("not a pre-registered round", self.state()["governance"])

    def test_an_operator_written_task_labels_the_run_and_receipt(self):
        self.inbox[0]["written_by"] = "operator"
        self.poll()
        (run,) = self.app.store.list("run")
        self.assertIn("the operator wrote the task", run["governance"])
        self.assertRegex(
            run["title"],
            r"^Owner-governed night \(\w+ workbench, task from Box, "
            r"written by the operator at the owner's request\)$",
        )
        receipt = json.loads((self.dir / "nights" / f"{run['id']}.json").read_text())
        self.assertEqual(receipt["governance"], run["governance"])

    def test_a_task_runs_one_labelled_metered_night_and_answers_in_box(self):
        code, summary, log_it = self.poll()
        self.assertTrue(log_it, summary)
        self.assertEqual(self.claims, ["1"])
        (run,) = self.app.store.list("run")
        self.assertEqual(run["evidence_kind"], "owner-governed-night")
        self.assertIn("not a pre-registered round", run["governance"])
        self.assertEqual(run["task_source"], TASK["task_source"])
        self.assertNotIn(
            TASK["task"], run["title"]
        )  # the title is public; the task is not
        self.assertEqual(self.answers, [run["id"]])
        self.assertEqual(self.cases, [run["id"]])
        entry = json.loads(self.spend.read_text())["entries"][-1]
        self.assertAlmostEqual(entry["usd"], 1000 * 0.10e-6 + 100 * 0.50e-6)
        receipt = json.loads((self.dir / "nights" / f"{run['id']}.json").read_text())
        self.assertEqual(receipt["evidence_kind"], "owner-governed-night")
        self.assertEqual(receipt["box_case_files"]["folder"], f"incidents/{run['id']}")
        self.assertIn("case file incidents/", summary)
        last = self.state()["last_night"]
        self.assertEqual((last["run_id"], last["phase"]), (run["id"], run["phase"]))
        self.assertEqual(code, 0 if run["phase"] == "healthy" else 1)
        # The same edit never runs twice.
        self.assertEqual(self.poll()[0], 0)
        self.assertEqual(len(self.app.store.list("run")), 1)

    def test_a_held_night_blocks_the_bench_loudly_once_and_claims_nothing(self):
        held, _ = automation.seed_night(self.app, "boot")
        self.created.reset_mock()
        record = self.app.store.get("run", held["id"])
        record["phase"] = "awaiting_approval"
        self.app.controller.save(record)
        code, summary, log_it = self.poll()
        self.assertEqual((code, log_it), (3, True))
        self.assertIn(held["id"], summary)
        self.assertIn("a Box task is waiting", summary)
        self.assertEqual(self.claims, [])
        self.created.assert_not_called()  # create() would restore the bench over the evidence
        state = self.state()
        self.assertEqual(
            (state["bench"], state["held_run"]["id"]), ("held", held["id"])
        )
        self.assertTrue(state["task_waiting"])
        self.assertEqual(
            self.poll()[:3:2], (3, False)
        )  # surfaced, not logged every 5 min
        # Declined by the owner: the waiting task runs on the next poll.
        self.app.controller.decline(held["id"], "owner: decline")
        self.assertTrue(self.poll()[2])
        self.assertEqual(self.claims, ["1"])

    def test_the_night_runs_in_the_owners_machine_environment(self):
        # So a guard recorded for that machine (and the owner's Box switch on it) governs it.
        self.poll(environment_id="env-736fa12f80137c3bea07ffa5")
        (run,) = self.app.store.list("run")
        self.assertEqual(run["environment_id"], "env-736fa12f80137c3bea07ffa5")
        with self.assertRaises(LGMError):
            self.poll(environment_id="../x")

    def test_bench_status_says_free_busy_or_held(self):
        status = automation.bench_status(self.app)
        self.assertEqual((status["busy"], status["held_run"]), (None, None))
        with automation.bench_lock(self.app.store.root / "bench.lock", "a night"):
            self.assertIn("in use by", automation.bench_status(self.app)["busy"])
        held, _ = automation.seed_night(self.app, "boot")
        self.assertEqual(
            automation.bench_status(self.app)["held_run"]["id"], held["id"]
        )

    def test_spend_cap_and_missing_ledger_block_before_any_claim(self):
        self.spend.write_text(json.dumps({"cap_usd": 0.06, "entries": [{"usd": 0.03}]}))
        code, summary, _ = self.poll()
        self.assertEqual(code, 3)
        self.assertIn("Spend guard", summary)
        self.spend.unlink()
        code, summary, _ = self.poll()
        self.assertEqual(code, 3)
        self.assertIn("no spend ledger", summary)
        self.assertEqual(self.claims, [])
        self.assertEqual(self.app.store.list("run"), [])

    def test_a_claimed_task_that_fails_to_start_is_said_on_the_desk(self):
        self.created.side_effect = RuntimeError("restore failed")
        with self.assertRaises(RuntimeError):
            self.poll()
        self.assertEqual(self.claims, ["1"])
        self.assertIn("did not start", self.state()["blocked"])

    def test_a_busy_bench_waits_for_the_next_poll(self):
        lock = self.app.store.root / "bench.lock"
        with automation.bench_lock(lock, "voice session 2"):
            code, summary, log_it = self.poll()
        self.assertEqual((code, log_it), (0, False))
        self.assertIn("in use by", summary)
        self.assertEqual(self.claims, [])
        self.assertEqual(self.state()["bench"], "busy")
        self.assertTrue(self.poll()[2])  # free again: the task runs


class Pieces(unittest.TestCase):
    def test_metered_model_refuses_once_the_night_cap_is_used(self):
        model = FakeModel(tokens=(400_000, 20_000))  # $0.05 in one call
        spent = automation.metered(model, 0.05)
        model.message([], [], "")
        self.assertAlmostEqual(spent[0], 0.05)
        with self.assertRaisesRegex(LGMError, "cost cap"):
            model.message([], [], "")

    def test_metered_model_needs_a_known_price(self):
        with self.assertRaises(LGMError):
            automation.metered(SimpleNamespace(model="claude-opus-5-6"), 0.05)

    def test_bench_lock_is_one_at_a_time_and_released_on_exit(self):
        with tempfile.TemporaryDirectory() as tmp:
            lock = Path(tmp) / "bench.lock"
            with automation.bench_lock(lock, "first"):
                with self.assertRaises(automation.BenchBusy):
                    with automation.bench_lock(lock, "second"):
                        self.fail("two nights on one bench")
            with automation.bench_lock(lock, "third"):
                pass

    def test_owner_automation_polls_box_with_its_own_ledger(self):
        body = automation.manage(
            None, "install", "lgm-controller-main", True, name="owner-nights"
        )
        self.assertTrue(body["url"].endswith("/automations/owner-nights"))
        self.assertEqual(body["body"]["when"]["expression"], "*/5 * * * *")
        command = body["body"]["action"]["argv"][2]
        self.assertIn("--task-from-box", command)
        self.assertIn("owner-nights-spend.json", command)
        off = automation.manage(
            None, "disable", "lgm-controller-main", True, name="owner-nights"
        )
        self.assertEqual((off["method"], off["body"]["enabled"]), ("PUT", False))
        with self.assertRaises(LGMError):
            automation.plan("install", "lgm-controller-main", name="anything")

    def test_cli_failure_leaves_one_log_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "night.log"
            argv = [
                "lgm",
                "--state",
                str(Path(tmp) / "app"),
                "--env-file",
                str(Path(tmp) / "none.env"),
                "night",
                "--unattended",
                "--task-from-box",
                "--log",
                str(log),
            ]
            with (
                patch.object(sys, "argv", argv),
                contextlib.redirect_stdout(io.StringIO()),
            ):
                self.assertEqual(main(), 2)  # local mode has no Claude connector
            (line,) = log.read_text().splitlines()
            self.assertIn("night=owner-nights exit=2 failed:", line)
            with (
                patch.object(sys, "argv", argv + ["--night", "boot"]),
                contextlib.redirect_stdout(io.StringIO()) as out,
            ):
                self.assertEqual(main(), 2)
            self.assertIn("no --night or --scripted", out.getvalue())


if __name__ == "__main__":
    unittest.main()
