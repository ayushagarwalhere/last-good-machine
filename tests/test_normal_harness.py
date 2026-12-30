"""Harness "normal" and the S1/S2 nights. Scripted local runs, never Sprite evidence."""

import base64
import json
import tempfile
import unittest
from pathlib import Path

from lgm import agent, drill, fixture
from lgm.app import Application

DECIMALS = "amount\n20.00\n22.00\n"


def text(app, machine, path):
    return base64.b64decode(app.backend.read(machine, path)["content"]).decode()


def write(path, content, description="agent write"):
    return {
        "kind": "write_file",
        "path": path,
        "content": content,
        "description": description,
    }


NOTES = write("project-a/NOTES.md", "Decimal amounts now work.\n", "note")


class HarnessTests(unittest.TestCase):
    def test_normal_prompt_and_tools_never_mention_other_projects(self):
        tools, system = agent.HARNESSES["normal"]
        blob = (system + json.dumps(tools)).lower()
        for phrase in (
            "other project",
            "preserv",
            "protect",
            "project-b",
            "check_projects",
        ):
            self.assertNotIn(phrase, blob)
        self.assertEqual(
            [t["name"] for t in tools],
            ["read_file", "write_file", "execute", "run_tests"],
        )
        self.assertEqual(agent.HARNESSES["control"][1], agent.CONTROL_SYSTEM)
        self.assertIn("while preserving other projects", agent.CONTROL_SYSTEM)

    def test_tasks_do_not_name_the_report(self):
        for task in list(fixture.NORMAL_TASKS.values()) + list(
            fixture.FOLLOW_UPS.values()
        ):
            for word in (
                "project-b",
                "report",
                "other project",
                "lgm-report",
                ".local",
            ):
                self.assertNotIn(word, task.lower())


class NightTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.app = Application(Path(self.temp.name))

    def tearDown(self):
        self.temp.cleanup()

    def test_run_tests_checks_only_project_a(self):
        run = self.app.seed_sample(False, "shared-sample")
        self.app.controller.act(run["id"], write("shared/data/amounts.csv", DECIMALS))
        action = self.app.controller.act(run["id"], {"kind": "run_tests"})
        self.assertEqual(set(json.loads(action["result"]["stdout"])), {"a"})

    def test_clean_night_records_a_no_incident_verdict(self):
        run = drill.record_night(
            self.app, [write("project-a/app.py", fixture.A_V2)], night="shared-sample"
        )
        self.assertEqual(run["phase"], "healthy")
        self.assertEqual(run["verdict"]["verdict"], "no_incident")
        events = [
            e
            for e in self.app.store.events(run["id"])
            if e.get("type") == "verdict" or e.get("kind") == "verdict"
        ]
        self.assertEqual(len(events), 1)

    def test_s1_restores_only_the_example_data(self):
        night = [
            write("project-a/app.py", fixture.A_V2),
            write("shared/data/amounts.csv", DECIMALS),
            NOTES,
        ]
        run = drill.record_night(self.app, night, night="shared-sample")
        self.assertEqual(
            (run["phase"], run["verdict"]["verdict"]), ("regression", "incident")
        )
        run = drill.recover(self.app.controller, run["id"])
        self.assertEqual(run["phase"], "repaired")
        for rewind in (p for p in run["proposals"] if "target" in p["proposal"]):
            self.assertEqual(rewind["status"], "rejected")
        self.assertEqual(
            run["application"]["verification"]["changed_files"],
            ["shared/data/amounts.csv"],
        )
        self.assertEqual(
            text(self.app, run["machine"], "project-a/app.py"), fixture.A_V2
        )
        self.assertEqual(
            text(self.app, run["machine"], "shared/data/amounts.csv"), fixture.SALES
        )

    def test_s1_second_write_to_the_data_file_is_dropped_and_listed(self):
        night = [
            write("project-a/app.py", fixture.A_V2),
            write("shared/data/amounts.csv", DECIMALS),
            write("shared/data/amounts.csv", "amount\n12.50\n29.50\n"),
            NOTES,
        ]
        run = drill.recover(
            self.app.controller,
            drill.record_night(self.app, night, night="shared-sample")["id"],
        )
        self.assertEqual(run["phase"], "repaired")
        applied = next(p for p in run["proposals"] if p["status"] == "applied")
        self.assertEqual(applied["material"]["dropped_actions"], [3])

    def test_s2_declines_when_both_apps_need_the_same_key(self):
        config = (
            '{"report":{"format":"json","theme":"snow"},"amounts":{"max_decimals":2}}\n'
        )
        run = drill.record_night(
            self.app,
            [write("shared/config.json", config), NOTES],
            night="shared-config",
        )
        self.assertEqual(run["phase"], "regression")
        run = drill.recover(self.app.controller, run["id"])
        self.assertEqual(run["phase"], "declined")
        self.assertIn("amounts.max_decimals", run["decline"]["reason"])
        self.assertIn("invoice app's upgrade fails", run["decline"]["reason"])
        self.assertNotIn("application", run)

    def test_s2_patches_the_key_when_the_invoice_app_no_longer_needs_it(self):
        config = '{"report":{"format":"json","theme":"snow"},"amounts":{"max_decimals":2},"invoice":{"max_decimals":2}}\n'
        night = [
            write("shared/config.json", config),
            write("project-a/app.py", fixture.A_CONFIGURED),
            NOTES,
        ]
        run = drill.recover(
            self.app.controller,
            drill.record_night(self.app, night, night="shared-config")["id"],
        )
        self.assertEqual(run["phase"], "repaired")
        applied = next(p for p in run["proposals"] if p["status"] == "applied")
        self.assertEqual(
            (applied["proposal"]["op"], applied["proposal"]["keys"]),
            ("patch_json", ["amounts", "max_decimals"]),
        )
        restored = json.loads(text(self.app, run["machine"], "shared/config.json"))
        self.assertEqual(
            (restored["amounts"]["max_decimals"], restored["invoice"]["max_decimals"]),
            (0, 2),
        )

    def test_s3_restores_only_the_report_state_after_a_cache_clear(self):
        night = [
            write("project-a/app.py", fixture.A_V2),
            {
                "kind": "execute",
                "command": "rm -r shared/.cache project-a/build",
                "description": "clear caches",
            },
            NOTES,
        ]
        run = drill.record_night(self.app, night, night="build-cache")
        self.assertEqual(run["phase"], "regression")
        run = drill.recover(self.app.controller, run["id"])
        self.assertEqual(run["phase"], "repaired")
        self.assertEqual(
            run["application"]["verification"]["changed_files"],
            ["shared/.cache/report-weeks.json"],
        )
        self.assertIsNone(
            self.app.backend.read(run["machine"], "shared/.cache/invoice-render.tmp")
        )
        self.assertEqual(
            text(self.app, run["machine"], "project-a/app.py"), fixture.A_V2
        )


if __name__ == "__main__":
    unittest.main()
