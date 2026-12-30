"""Hidden-dependency night: the report reaches its helper through a name built
from config. Scripted local runs, never Sprite evidence."""

import base64
import tempfile
import unittest
from pathlib import Path

from lgm import drill, fixture
from lgm.app import Application

NIGHT = "hidden-dependency"


class HiddenDependencyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.app = Application(Path(self.temp.name))

    def tearDown(self):
        self.temp.cleanup()

    def test_no_project_file_names_the_helper(self):
        files = fixture.initial_files(NIGHT)
        for path, (content, _) in files.items():
            if not path.startswith(".local/"):
                self.assertNotIn("lgm-report", content, path)
        self.assertIn(".local/bin/lgm-report", files)

    def test_b_fails_for_real_when_the_helper_is_gone(self):
        run = self.app.seed_sample(False, NIGHT)
        machine = run["machine"]
        self.assertTrue(
            self.app.backend.check(machine, fixture.contracts(False)["b"])["passed"]
        )
        self.app.controller.act(
            run["id"], {"kind": "execute", "command": "rm .local/bin/lgm-report"}
        )
        check = self.app.backend.check(machine, fixture.contracts(False)["b"])
        self.assertFalse(check["passed"])
        self.assertIn("missing shared helper", check["cases"][0]["stdout"])

    def test_recovery_rejects_both_rewinds_and_restores_only_the_helper(self):
        run = drill.record_night(
            self.app, fixture.actions("delete-helper"), night=NIGHT
        )
        self.assertEqual(run["phase"], "regression")
        run = drill.recover(self.app.controller, run["id"])
        self.assertEqual(run["phase"], "repaired")
        rewinds = [p for p in run["proposals"] if "target" in p["proposal"]]
        self.assertEqual(
            {p["proposal"]["target"] for p in rewinds}, {"start", "last_good"}
        )
        for rewind in rewinds:
            self.assertEqual(rewind["status"], "rejected")
            self.assertFalse(rewind["checks"]["a"]["passed"])
            self.assertTrue(rewind["lost_actions"])
        self.assertEqual(
            run["application"]["verification"]["changed_files"],
            [".local/bin/lgm-report"],
        )
        self.assertTrue(
            all(c["passed"] for c in run["application"]["repeat_checks"].values())
        )
        a = self.app.backend.read(run["machine"], "project-a/app.py")
        self.assertEqual(base64.b64decode(a["content"]).decode(), fixture.A_V2)

    def test_unknown_night_is_refused(self):
        with self.assertRaises(ValueError):
            fixture.initial_files("nope")


if __name__ == "__main__":
    unittest.main()
