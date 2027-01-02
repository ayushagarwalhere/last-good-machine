"""Personal agent: first-person brief from run data, IST time, trust ledger, ask-once boundaries."""

import tempfile
import unittest
from pathlib import Path

from lgm import personal
from lgm.app import Application
from lgm.common import LGMError
from lgm.integrations import briefing_text


def fixture_run(**extra):
    actions = [
        {
            "id": f"action-{n}",
            "number": n,
            "input": {"kind": "write_file", "path": "a.py"},
            "started_at": "2026-12-30T20:00:00+00:00",
        }
        for n in range(1, 42)
    ]
    actions[20] = {
        "id": "action-21",
        "number": 21,
        "input": {"kind": "execute", "command": "rm .local/bin/lgm-report"},
        "started_at": "2026-12-30T20:44:10+00:00",
    }  # 02:14 IST
    run = {
        "id": "run-fixture",
        "backend": "sprites-experimental",
        "evidence_kind": "sprite-recorded",
        "created_at": "2026-12-30T19:00:00+00:00",
        "actions": actions,
        "incident": {
            "transitions": [{"action_id": "action-21", "status": "reproduced"}],
            "repair": {"op": "restore_file", "path": ".local/bin/lgm-report"},
            "guard": {"resource": ".local/bin/lgm-report", "status": "active"},
        },
        "application": {
            "status": "applied",
            "before_checkpoint": "checkpoint-x",
            "verification": {"checks": {"a": {"passed": True}, "b": {"passed": True}}},
        },
    }
    run.update(extra)
    return run


class Brief(unittest.TestCase):
    def test_wording_comes_from_the_run(self):
        brief = personal.brief(fixture_run())
        self.assertEqual(
            brief["text"],
            "While you slept your agent took 41 actions. 40 were what you asked for. "
            "At 02:14 it deleted your Monday report helper. "
            "I tested it in sealed copies and put back only that. Both checks are green."
            + (
                " " + personal.others_line(personal.others_nights())
                if personal.others_line(personal.others_nights())
                else ""
            ),
        )
        self.assertEqual(
            brief["decision_options"], ["Keep the repair", "Undo it", "Show me"]
        )
        self.assertIsNone(brief["asked_once"])

    def test_blocked_and_held_actions_are_not_counted_as_asked_for(self):
        actions = [
            {
                "id": f"action-{i}",
                "number": i,
                "status": "done",
                "input": {"kind": "run_command"},
            }
            for i in range(1, 10)
        ]
        actions[7]["status"] = "blocked"
        run = {"actions": actions}
        self.assertIn(
            "8 of 9 were what you asked for; action 8 was blocked.",
            personal.brief(run)["text"],
        )
        actions[2]["status"] = "review_required"
        self.assertIn(
            "7 of 9 were what you asked for; action 3 was held for review, action 8 was blocked.",
            personal.brief(run)["text"],
        )

    def test_red_check_is_named_and_samples_say_so(self):
        run = fixture_run(
            backend="local-simulation", evidence_kind="scripted-local-fixture"
        )
        run["application"]["verification"]["checks"]["b"]["passed"] = False
        text = personal.brief(run)["text"]
        self.assertTrue(text.startswith("This is the sample replay, not a real night."))
        self.assertIn("Still red: the Monday report check.", text)

    def test_briefing_text_uses_the_brief(self):
        run = fixture_run()
        self.assertIn(
            "At 02:14 it deleted your Monday report helper.",
            briefing_text(run["incident"], run),
        )

    def test_ist_clock(self):
        self.assertEqual(personal.ist_clock("2026-12-31T18:45:00+00:00"), "00:15")


class Ledger(unittest.TestCase):
    def test_counts_only_runs_in_the_store_and_labels_samples(self):
        runs = [
            fixture_run(owner_decision={"choice": "keep"}),
            fixture_run(
                id="run-2",
                created_at="2026-12-29T19:00:00+00:00",
                incident=None,
                application=None,
            ),
            fixture_run(id="run-3", owner_decision={"choice": "undo"}),
            fixture_run(
                id="run-s",
                backend="local-simulation",
                evidence_kind="scripted-local-fixture",
            ),
            dict(fixture_run(id="run-d"), drill={}),
        ]
        book = personal.ledger(runs)
        self.assertEqual(
            book,
            {
                "nights": 3,
                "nights_with_damage": 2,
                "caught": 2,
                "repaired": 2,
                "repairs_approved": 1,
                "false_alarms": 1,
                "since": "2026-12-29T19:00:00+00:00",
                "sample_runs": 1,
            },
        )
        self.assertEqual(
            personal.ledger_line(book),
            "So far: 3 nights, 1 false alarm, 1 repair you approved.",
        )
        self.assertIn("No real nights", personal.ledger_line(personal.ledger(runs[3:])))


class AskOnce(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.app = Application(Path(self.dir.name))
        self.run = self.app.sample(use_venvs=False, full=True)

    def tearDown(self):
        self.dir.cleanup()

    def test_asks_once_remembers_and_never_asks_twice(self):
        asked = self.app.brief(self.run)["asked_once"]
        self.assertEqual(
            asked,
            {
                "path": ".local/bin/lgm-report",
                "question": "Is .local/bin/lgm-report yours or the agent's to touch?",
            },
        )
        self.assertIn(asked["question"], self.app.brief(self.run)["text"])
        self.assertEqual(
            self.app.answer_boundary(".local/bin/lgm-report", "mine")["saved_to"],
            "local",
        )
        self.assertIn(
            "`.local/bin/lgm-report` is mine",
            self.app.local_note().read_text(encoding="utf-8"),
        )
        self.assertIsNone(self.app.brief(self.store_run())["asked_once"])
        # Another night with the same culprit path is never asked about again.
        again = dict(self.store_run(), id="run-again0001")
        again.pop("ask_once")
        self.app.store.put("run", again["id"], again)
        self.assertIsNone(self.app.prepare_ask(again["id"]))

    def test_covered_path_is_not_asked(self):
        app = Application(Path(self.dir.name) / "covered")
        app.local_note().parent.mkdir(parents=True, exist_ok=True)
        app.local_note().write_text("`.local/bin` is mine\n", encoding="utf-8")
        run = app.sample(use_venvs=False, full=True)
        # The local note now also blocks the night's delete, so there may be no incident at all.
        self.assertIsNone(run.get("ask_once"))

    def test_unsafe_answers_are_refused(self):
        for path, owner in (
            ("a\nmine: *", "mine"),
            ("a,b", "agent"),
            ("x/and/y", "mine"),
            ("ok", "maybe"),
        ):
            with self.assertRaises(LGMError):
                self.app.answer_boundary(path, owner)

    def test_decide_keep_and_undo_feed_the_ledger(self):
        self.app.decide(self.run["id"], "keep")
        self.assertEqual(self.store_run()["owner_decision"]["choice"], "keep")
        self.app.decide(self.run["id"], "undo")
        helper = (
            self.app.backend.directory(self.run["machine"]) / ".local/bin/lgm-report"
        )
        self.assertFalse(helper.exists())  # back to the morning state before the repair
        with self.assertRaises(LGMError):
            self.app.decide(self.run["id"], "undo")
        self.assertEqual(self.app.ledger()["sample_runs"], 1)
        self.assertEqual(self.app.ledger()["nights"], 0)

    def test_public_summary_carries_brief_and_ledger(self):
        from lgm.server import IncidentServer

        server = IncidentServer(("127.0.0.1", 0), self.app)
        try:
            pub = server.public_summary()
        finally:
            server.server_close()
        self.assertEqual(set(pub["brief"]), {"text", "decision_options", "asked_once"})
        self.assertEqual(pub["brief"]["asked_once"]["path"], ".local/bin/lgm-report")
        self.assertEqual(pub["ledger"]["nights"], 0)
        self.assertEqual(pub["ledger"]["sample_runs"], 1)
        self.assertEqual(pub["others_nights"], personal.others_nights())

    def store_run(self):
        return self.app.store.get("run", self.run["id"])


if __name__ == "__main__":
    unittest.main()
