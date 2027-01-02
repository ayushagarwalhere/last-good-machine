"""The owner's boundaries note reaches the night: Controller.act blocks a path the note calls mine."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from lgm import personal
from lgm.app import Application
from lgm.integrations import REFUSAL_LINE, BoxMemory

ROOT = Path(__file__).resolve().parents[1]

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

    def test_box_note_blocks_the_write_and_says_box(self):
        box = Mock(spec=BoxMemory)
        box.note.return_value = {
            "text": f"`{CRONTAB}` is mine\n",
            "sha1": "ab" * 20,
            "line": "Box says DAKSH K saved this version at 01 Jan 23:10 IST; sha1 abababababab checked against Box",
        }
        self.app.authority = (
            box  # the guard memory stays local; only the note is in Box
        )
        record = self.app.controller.act(self.run["id"], write(CRONTAB))
        self.assertEqual(record["status"], "blocked")
        self.assertEqual(
            record["guard"]["reason"],
            f"your boundaries note in Box says `{CRONTAB}` is yours",
        )
        self.assertEqual(record["guard"]["boundaries"][0]["path"], CRONTAB)
        self.assertIn("DAKSH K saved this version", record["guard"]["owner_edit"])

    def test_box_note_that_fails_to_load_changes_nothing(self):
        box = Mock(spec=BoxMemory)
        box.note.side_effect = OSError("box down")
        self.app.authority = box
        record = self.app.controller.act(self.run["id"], write(CRONTAB))
        self.assertEqual(record["guard"]["decision"], "allow")


class SpokenRefusalAndLabels(unittest.TestCase):
    def test_refusal_points_to_the_workos_step_up_button(self):
        self.assertIn("WorkOS", REFUSAL_LINE)
        app_js = (ROOT / "web/src/desk/desk.js").read_text(encoding="utf-8")
        self.assertIn("Approve with a fresh WorkOS sign-in", app_js)
        self.assertIn("Approve with a fresh WorkOS sign-in", REFUSAL_LINE)
        self.assertNotIn("token", REFUSAL_LINE.lower())

    def test_r2_to_r5_are_labelled_tts_everywhere(self):
        receipts = json.loads(
            (ROOT / "examples/deepgram-voice-night/receipts.json").read_text(
                encoding="utf-8"
            )
        )
        for line in ("r2", "r3", "r4", "r5"):
            self.assertIn("Deepgram TTS", receipts["r2_r5"][line]["said_by"])
        for doc in (
            "README.md",
            "docs/rounds/README.md",
            "docs/rounds/voice-session-2027-01-01.md",
        ):
            self.assertIn("TTS", (ROOT / doc).read_text(encoding="utf-8"), doc)


if __name__ == "__main__":
    unittest.main()
