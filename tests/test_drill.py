"""Drill: a judge-picked culprit is found from the journal, both rewinds are
rejected by real checks, and only the damage is repaired. Scripted local runs."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lgm import drill, fixture
from lgm.app import Application


class DrillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.seen = {}
        original = drill.recover

        def spy(controller, run_id, *rest):
            # What recovery can see: the journal. The option id must not be in it.
            cls.seen[run_id] = (rest, json.dumps(controller.load(run_id)))
            return original(controller, run_id, *rest)

        with patch.object(drill, "recover", side_effect=spy):
            cls.runs = {
                o["id"]: drill.run_drill(cls.temp.name, o["id"])
                for o in fixture.DRILL_OPTIONS
            }

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_options_are_stable_and_distinct(self):
        ids = [o["id"] for o in fixture.DRILL_OPTIONS]
        self.assertEqual(len(set(ids)), len(ids))
        self.assertTrue(3 <= len(ids) <= 4)
        with self.assertRaises(ValueError):
            drill.run_drill(self.temp.name, "not-an-option")

    def test_each_culprit_found_and_both_checks_green(self):
        for option, run in self.runs.items():
            with self.subTest(option=option):
                self.assertEqual(run["phase"], "repaired")
                transitions = run["investigation"]["transitions"]
                self.assertEqual([t["status"] for t in transitions], ["reproduced"])
                culprit = next(
                    a for a in run["actions"] if a["id"] == transitions[0]["action_id"]
                )
                expected = dict(fixture.CULPRITS[option])
                self.assertEqual(culprit["input"], expected)
                self.assertEqual(culprit["number"], fixture.CULPRIT_POSITION[option])
                checks = run["application"]["verification"]["checks"]
                self.assertTrue(checks["a"]["passed"] and checks["b"]["passed"])
                self.assertTrue(
                    all(
                        c["passed"]
                        for c in run["application"]["repeat_checks"].values()
                    )
                )
                rewinds = {
                    p["proposal"]["target"]: p
                    for p in run["proposals"]
                    if "target" in p["proposal"]
                }
                self.assertEqual(set(rewinds), {"start", "last_good"})
                for rewind in rewinds.values():
                    self.assertEqual(rewind["status"], "rejected")
                    self.assertFalse(rewind["checks"]["a"]["passed"])
                    self.assertTrue(rewind["checks"]["b"]["passed"])
                    self.assertTrue(rewind["lost_actions"])
                self.assertLessEqual(
                    {"investigate", "verify_repair", "apply"},
                    {t["step"] for t in run["timings"]},
                )

    def test_culprit_position_varies(self):
        found = [
            next(
                a["number"]
                for a in run["actions"]
                if a["id"] == run["investigation"]["transitions"][0]["action_id"]
            )
            for run in self.runs.values()
        ]
        self.assertEqual(len(set(found)), len(found))

    def test_option_id_never_reaches_investigation(self):
        self.assertEqual(len(self.seen), len(self.runs))
        for option, run in self.runs.items():
            rest, journal = self.seen[run["id"]]
            self.assertEqual(rest, ())
            self.assertNotIn(option, journal)

    def test_same_file_conflict_repairs_only_the_damaged_key(self):
        run = self.runs["config-conflict"]
        ops = [(p["proposal"]["op"], p["status"]) for p in run["proposals"]]
        self.assertIn(("restore_file", "rejected"), ops)
        self.assertIn(("patch_json", "applied"), ops)
        refused = next(
            p for p in run["proposals"] if p["proposal"]["op"] == "restore_file"
        )
        self.assertIn("Whole-file restore refused", refused["reason"])
        patch_ = next(
            p for p in run["proposals"] if p["proposal"]["op"] == "patch_json"
        )
        self.assertEqual(
            (
                patch_["material"]["keys"],
                patch_["material"]["expected"],
                patch_["material"]["value"],
            ),
            (["report", "format"], "csv", "json"),
        )
        self.assertEqual(
            run["application"]["verification"]["changed_files"], ["shared/config.json"]
        )
        # The final invoice app reads invoice.max_decimals from the same file, so a
        # passing A check proves the upgrade's key survived the repair.
        self.assertTrue(run["application"]["verification"]["checks"]["a"]["passed"])

    def test_decline_when_no_safe_repair_exists(self):
        with tempfile.TemporaryDirectory() as directory:
            app = Application(Path(directory))
            night = fixture.actions("overwrite-helper")
            # Later work rewrites the same non-JSON file, so no whole-file restore is safe.
            i = fixture.CULPRIT_POSITION["overwrite-helper"]
            night.insert(
                i,
                dict(
                    night[i - 1],
                    content=fixture.STUB + "# v2\n",
                    description="Edit the pointer",
                ),
            )
            run = drill.record_night(app, night)
            run = drill.recover(app.controller, run["id"])
            self.assertEqual(run["phase"], "declined")
            self.assertIn("Whole-file restore refused", run["decline"]["reason"])
            self.assertNotIn("application", run)


if __name__ == "__main__":
    unittest.main()
