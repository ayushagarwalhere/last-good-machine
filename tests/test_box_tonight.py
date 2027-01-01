"""Box as the front door (tonight/task.txt -> the night -> answer.md beside it) and the
repair evidence pack in the case folder. Fake gateway only: no Box calls."""

import tempfile
import unittest
from pathlib import Path

from lgm.app import Application
from lgm.common import file_diff
from lgm.integrations import (
    SECRET_LINE,
    TONIGHT,
    BoxMemory,
    evidence_text,
    unpatch,
)
from lgm.memory import MemoryManager
from tests.test_box_governance import OwnerBox

TOKEN = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2"


def blob(data):
    import base64

    return {"content": base64.b64encode(data).decode(), "mode": 0o644}


class Tonight(OwnerBox):
    def tonight(self):
        return next(e for e in self.items["7"] if e["name"] == TONIGHT)["id"]

    def write_task(self, text, etag, file_id="500", who="Daksh"):
        folder = self.items[self.tonight()]
        folder[:] = [e for e in folder if e["id"] != file_id]
        folder.append(
            {
                "id": file_id,
                "type": "file",
                "name": "task.txt",
                "etag": etag,
                "modified_by": {"type": "user", "name": who},
                "modified_at": "2027-01-01T13:30:00-08:00",
            }
        )
        self.versions[file_id] = [text.encode()]

    def body(self, name):
        entry = next(e for e in self.items[self.tonight()] if e["name"] == name)
        return self.versions[entry["id"]][-1]


def box_app(directory):
    app = Application(Path(directory))
    gateway = Tonight()
    box = BoxMemory(gateway, "conn", "7")
    app.authority = app.retrieval.authority = box
    app.memory = app.controller.memory = MemoryManager(app.store, box)
    box.folder_named(TONIGHT, create=True)
    return app, gateway


class TonightInbox(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.app, self.gateway = box_app(self.directory.name)

    def tearDown(self):
        self.directory.cleanup()

    def test_new_file_runs_and_records_its_source(self):
        self.gateway.write_task("make proj-a's dev server restart at 03:00\n", "0")
        run = self.app.seed_sample(False)
        task = self.app.task_from_box(run["id"])
        self.assertEqual(task["task"], "make proj-a's dev server restart at 03:00")
        source = "Box file task.txt, written by Daksh at 02 Jan 03:00 IST"
        self.assertEqual(task["task_source"], source)
        self.assertEqual(self.app.store.get("run", run["id"])["task_source"], source)

    def test_same_etag_is_skipped_and_an_edit_runs_again(self):
        self.gateway.write_task("night one", "0")
        self.assertEqual(self.app.tonight_task()["task"], "night one")  # peek
        self.assertEqual(self.app.tonight_task(claim=True)["task"], "night one")
        self.assertIsNone(self.app.tonight_task())
        restarted = Application(self.app.root)  # seen pairs live in the state dir
        restarted.authority = self.app.authority
        self.assertIsNone(restarted.tonight_task())
        self.gateway.write_task("night two", "1")
        self.assertEqual(self.app.tonight_task(claim=True)["task"], "night two")
        self.assertIsNone(self.app.tonight_task(claim=True))

    def test_empty_or_whitespace_file_is_ignored(self):
        self.gateway.write_task("  \n\t\n", "0")
        self.assertIsNone(self.app.tonight_task(claim=True))
        self.gateway.write_task("", "1")
        self.assertIsNone(self.app.tonight_task())

    def test_other_files_in_tonight_are_not_tasks(self):
        self.gateway.write_task("real", "0")
        self.gateway.items[self.gateway.tonight()][0]["name"] = "notes.txt"
        self.assertIsNone(self.app.tonight_task())

    def test_answer_is_a_sibling_with_no_secrets(self):
        run = self.app.seed_sample(False)
        stored = self.app.store.get("run", run["id"])
        stored["task_source"] = (
            "Box file task.txt, written by Daksh at 02 Jan 03:00 IST"
        )
        self.app.controller.save(stored)
        self.app.brief = lambda r: {
            "text": f"I ran the night.\nSPRITES_TOKEN={TOKEN}\nlog at /home/sprite/x.log\n"
        }
        written = self.app.tonight_answer(run["id"], "2027-01-02")
        self.assertEqual(written["written"], ["2027-01-02 answer.md"])
        body = self.gateway.body("2027-01-02 answer.md").decode()
        self.assertIn("I ran the night.", body)
        self.assertIn("written by Daksh", body)
        self.assertIn("/#night", body)
        self.assertNotIn(TOKEN, body)
        self.assertNotIn("/home/sprite", body)
        self.assertIsNone(SECRET_LINE.search(body))
        self.assertNotIn("conn", body)
        with self.assertRaises(ValueError):
            self.app.tonight_answer(run["id"], "../x")
        # Several nights on one date: each answer gets its own file.
        written = self.app.tonight_answer(run["id"], "2027-01-02", stamp="03-05")
        self.assertEqual(written["written"], ["2027-01-02 03-05 answer.md"])
        with self.assertRaises(ValueError):
            self.app.tonight_answer(run["id"], "2027-01-02", stamp="../x")

    def test_briefing_mp3_lands_next_to_the_answer(self):
        run = self.app.seed_sample(False)
        stored = self.app.store.get("run", run["id"])
        stored["incident"] = {"id": "incident-sample"}
        self.app.controller.save(stored)
        self.app.brief = lambda r: {"text": "ok"}
        mp3 = self.app.briefing_path("incident-sample")
        mp3.parent.mkdir(parents=True, exist_ok=True)
        mp3.write_bytes(b"ID3fake")
        written = self.app.tonight_answer(run["id"], "2027-01-02")["written"]
        self.assertEqual(written, ["2027-01-02 answer.md", "2027-01-02 briefing.mp3"])
        self.assertEqual(self.gateway.body("2027-01-02 briefing.mp3"), b"ID3fake")


class EvidencePack(unittest.TestCase):
    def setUp(self):
        self.gateway = Tonight()
        self.box = BoxMemory(self.gateway, "conn", "7")

    def case(self, name):
        folder = next(
            e for e in self.gateway.items["7"] if e["name"] == "lgm-incident-x"
        )
        entry = next(e for e in self.gateway.items[folder["id"]] if e["name"] == name)
        return self.gateway.versions[entry["id"]][-1].decode()

    def test_before_after_and_diff_without_secrets(self):
        before = f"0 3 * * * run\nAPI_KEY={TOKEN}\npath C:\\Users\\me\\x\n".encode()
        after = (
            f"0 3 * * * run --fixed\nAPI_KEY={TOKEN}\npath C:\\Users\\me\\x\n".encode()
        )
        pack = self.box.evidence_pack(
            "incident-x",
            [{"path": ".config/cron/crontab", "before": before, "after": after}],
        )
        self.assertEqual(
            pack["files"], ["before - crontab", "after - crontab", "repair.diff"]
        )
        diff = self.case("repair.diff")
        self.assertIn("-0 3 * * * run\n", diff)
        self.assertIn("+0 3 * * * run --fixed\n", diff)
        for text in (diff, self.case("before - crontab"), self.case("after - crontab")):
            self.assertNotIn(TOKEN, text)
            self.assertNotIn("API_KEY", text)
            self.assertNotIn("C:\\Users", text)

    def test_binary_and_large_files_are_a_note_line(self):
        pack = self.box.evidence_pack(
            "incident-x",
            [
                {"path": "bin/tool", "before": b"\x7fELF\0\0", "after": b"\x7fELF\0\1"},
                {"path": "big.log", "before": b"a", "after": b"a" * (1024 * 1024 + 1)},
            ],
        )
        self.assertEqual(pack["files"], ["repair.diff"])
        diff = self.case("repair.diff")
        self.assertIn("# bin/tool: not included (before is binary)", diff)
        self.assertIn("# big.log: not included (after is over 1 MiB)", diff)
        self.assertEqual(evidence_text(b"ok"), ("ok", None))

    def test_a_new_file_has_only_an_after(self):
        pack = self.box.evidence_pack(
            "incident-x", [{"path": "a/new.py", "before": None, "after": b"x = 1\n"}]
        )
        self.assertEqual(pack["files"], ["after - new.py", "repair.diff"])
        self.assertIn("+x = 1", self.case("repair.diff"))

    def test_unpatch_rebuilds_the_pre_image_from_the_stored_diff(self):
        cases = [
            ("a\nb\nc\n", "a\nB\nc\n"),
            (
                "".join(f"{i}\n" for i in range(40)),
                "".join(f"{i}\n" for i in range(3, 45)),
            ),
            ("", "new\n"),
            ("gone\n", ""),
            ("x\n", "x\n"),
        ]
        for old, new in cases:
            diff = file_diff("f", blob(old.encode()), blob(new.encode()))["preview"]
            self.assertEqual(unpatch(new, diff), old)


class EvidenceAfterApply(unittest.TestCase):
    def test_applied_sample_repair_puts_its_pack_in_the_case_folder(self):
        with tempfile.TemporaryDirectory() as directory:
            app, gateway = box_app(directory)
            run = app.sample(use_venvs=False, full=True)
            # The sample restores a deleted helper: there is no "before" copy to show.
            pack = run["box_evidence"]
            self.assertEqual(
                pack, {"files": ["after - lgm-report", "repair.diff"], "notes": []}
            )
            case = BoxMemory.incident_folder(app.authority, run["incident"]["id"])
            names = {e["name"]: e["id"] for e in gateway.items[case["id"]]}
            diff = gateway.versions[names["repair.diff"]][-1].decode()
            self.assertIn("+#!/usr/bin/env python3", diff)

    def test_pre_image_is_rebuilt_and_checked_against_the_night_manifest(self):
        import hashlib

        with tempfile.TemporaryDirectory() as directory:
            app, _ = box_app(directory)
            old, new = b"0 3 * * * a\nkeep\n", b"0 4 * * * a\nkeep\n"
            sha = {"sha256": hashlib.sha256(new).hexdigest()}
            app.backend.read = lambda machine, path: blob(new)
            run = {
                "machine": "m",
                "final_manifest": {"c": {"sha256": hashlib.sha256(old).hexdigest()}},
                "application": {
                    "verification": {
                        "changed_files": ["c"],
                        "manifest": {"c": sha},
                        "diff": file_diff("c", blob(old), blob(new)),
                    }
                },
            }
            self.assertEqual(
                app.evidence_files(run), [{"path": "c", "before": old, "after": new}]
            )
            run["final_manifest"]["c"]["sha256"] = "0" * 64
            self.assertEqual(
                app.evidence_files(run)[0]["note"],
                "the pre-repair copy could not be rebuilt",
            )

    def test_a_box_failure_never_blocks_the_repair(self):
        with tempfile.TemporaryDirectory() as directory:
            app, _ = box_app(directory)
            app.authority.evidence_pack = lambda *a: (_ for _ in ()).throw(
                RuntimeError("Box down")
            )
            run = app.sample(use_venvs=False, full=True)
            self.assertEqual(run["phase"], "repaired")
            self.assertEqual(run["box_evidence"]["status"], "failed")


if __name__ == "__main__":
    unittest.main()
