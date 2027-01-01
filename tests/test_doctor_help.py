"""`lgm doctor` with fake flyctl/desk, and --help examples on every command."""

import argparse
import subprocess
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from lgm import doctor
from lgm.__main__ import build_parser


def done(code, out=""):
    return subprocess.CompletedProcess([], code, out, "")


HEALTHY = {"connectors": {"box": {"ok": True}, "pinecone": {"ok": None}}}


class Doctor(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.fly = Path(self.temp.name) / "flyctl.exe"
        self.fly.write_text("")
        self.settings = {"FLY": str(self.fly), "LGM_DESK_URL": "https://desk.example/"}
        self.urls = []

    def tearDown(self):
        self.temp.cleanup()

    def run_doctor(
        self, whoami=done(0, "someone@example.com"), health=HEALTHY, version=(3, 12, 1)
    ):
        def fetch(url):
            self.urls.append(url)
            if isinstance(health, Exception):
                raise health
            return health

        results = doctor.diagnose(
            Path(self.temp.name) / "state",
            self.settings,
            run=lambda *a, **k: whoami,
            fetch=fetch,
            version=version,
        )
        lines = []
        code = doctor.report(results, lines.append)
        return {r["check"]: r for r in results}, code, "\n".join(lines)

    def test_all_good(self):
        results, code, text = self.run_doctor()
        self.assertEqual(code, 0, text)
        self.assertEqual(self.urls, ["https://desk.example/api/public/health"])
        self.assertIn("box ok, pinecone unused", text)
        self.assertNotIn("someone@example.com", text)  # whoami prints the email
        self.assertTrue((Path(self.temp.name) / "state").is_dir())

    def test_each_failure_prints_a_fix(self):
        self.settings["FLY"] = str(Path(self.temp.name) / "missing")
        with (
            unittest.mock.patch("shutil.which", return_value=None),
            unittest.mock.patch("pathlib.Path.home", return_value=Path(self.temp.name)),
        ):
            results, code, text = self.run_doctor(
                health=OSError("down"), version=(3, 10, 0)
            )
        self.assertEqual(code, 1)
        for name in ("python", "flyctl", "connectors (via the controller)"):
            self.assertFalse(results[name]["ok"], name)
            self.assertTrue(results[name]["fix"], name)
        self.assertNotIn("fly login", results)
        self.assertIn("fix: Install flyctl", text)

    def test_not_logged_in_and_broken_connector(self):
        results, code, _ = self.run_doctor(
            whoami=done(1), health={"connectors": {"box": {"ok": False}}}
        )
        self.assertEqual(code, 1)
        self.assertIn("auth login", results["fly login"]["fix"])
        self.assertIn("box", results["connectors (via the controller)"]["fix"])

    def test_unwritable_state(self):
        blocker = Path(self.temp.name) / "file"
        blocker.write_text("x")
        results = doctor.diagnose(
            blocker / "state",
            self.settings,
            run=lambda *a, **k: done(0),
            fetch=lambda url: HEALTHY,
        )
        state = next(r for r in results if r["check"] == "state dir")
        self.assertFalse(state["ok"])
        self.assertIn("--state", state["fix"])


class HelpExamples(unittest.TestCase):
    def test_every_command_has_a_description_and_examples(self):
        seen = []

        def walk(parser):
            seen.append(parser.prog)
            self.assertTrue(parser.description, parser.prog)
            self.assertIn("Examples:\n  lgm", parser.format_help(), parser.prog)
            for action in parser._actions:
                if isinstance(action, argparse._SubParsersAction):
                    listed = [c.dest for c in action._choices_actions]
                    self.assertEqual(listed, list(action.choices), parser.prog)
                    for sub in action.choices.values():
                        walk(sub)

        walk(build_parser())
        self.assertIn("lgm doctor", seen)
        self.assertIn("lgm cloud automation", seen)
        self.assertGreater(len(seen), 40)


if __name__ == "__main__":
    unittest.main()
