"""The owner's boundaries note reaches the night: Controller.act blocks a path the note calls mine."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lgm import personal
from lgm.app import Application

CRONTAB = ".config/cron/crontab"


def write(path):
    return {
        "kind": "write_file",
        "path": path,
        "content": "@reboot true\n",
        "description": "agent write",
    }


class OwnerNoteAtNight(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.app = Application(Path(self.temp.name))  # local authority: no Box
        self.run = self.app.seed_sample(False)

    def tearDown(self):
        self.temp.cleanup()

    def note(self, text):
        path = self.app.local_note()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def test_note_blocks_the_write_and_cites_itself(self):
        self.note(f"`{CRONTAB}` is mine\n")
        record = self.app.controller.act(self.run["id"], write(CRONTAB))
        self.assertEqual(record["guard"]["decision"], "block")
        self.assertEqual(record["status"], "blocked")
        self.assertIn(
            f"your boundaries note says `{CRONTAB}` is yours",
            record["guard"]["reason"],
        )
        run = self.app.store.get("run", self.run["id"])
        self.assertIn(
            f"I kept the agent off {CRONTAB}, as your boundaries note asks.",
            personal.brief(run)["text"],
        )

    def test_no_note_allows(self):
        record = self.app.controller.act(self.run["id"], write(CRONTAB))
        self.assertEqual(record["guard"]["decision"], "allow")

    def test_unreadable_note_changes_nothing(self):
        self.note(f"`{CRONTAB}` is mine\n")
        with patch.object(self.app, "note_text", side_effect=OSError("locked")):
            record = self.app.controller.act(self.run["id"], write(CRONTAB))
        self.assertEqual(record["guard"]["decision"], "allow")

    def test_reading_the_path_is_still_allowed(self):
        self.note(f"`{CRONTAB}` is mine\n")
        record = self.app.controller.act(
            self.run["id"], {"kind": "read_file", "path": CRONTAB}
        )
        self.assertEqual(record["guard"]["decision"], "allow")


if __name__ == "__main__":
    unittest.main()
