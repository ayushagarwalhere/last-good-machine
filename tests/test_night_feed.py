import json
import os
import shutil
import tempfile
from pathlib import Path

from test_server_public import PublicDesk

ROOT = Path(__file__).resolve().parent.parent
SMOKE = ROOT / "examples" / "controller-nights" / "smoke-run-74e953a3a9ee.json"
# Night 1's real receipt: task_written_by operator, governance written before the label existed.
NIGHT1 = ROOT / "examples/owner-nights/night1-run-0fbbed0ce563/receipt.json"


class NightFeed(PublicDesk):
    def setUp(self):
        self.nights = tempfile.TemporaryDirectory()
        self.settings = dict(PublicDesk.settings, LGM_NIGHT_RECEIPTS=self.nights.name)
        super().setUp()

    def tearDown(self):
        super().tearDown()
        self.nights.cleanup()

    def test_empty_folder_is_an_empty_feed(self):
        code, body = self.request("GET", "/api/public/nights")
        assert code == 200 and json.loads(body) == {"nights": []}

    def test_newest_first_with_labs_and_broken_files_skipped(self):
        folder = Path(self.nights.name)
        old, new = folder / "run-old.json", folder / "run-new.json"
        shutil.copy(SMOKE, old)
        shutil.copy(SMOKE, new)
        os.utime(old, (1, 1))
        (folder / "run-broken.json").write_text("{nope", encoding="utf-8")
        code, body = self.request("GET", "/api/public/nights")
        nights = json.loads(body)["nights"]
        assert code == 200 and len(nights) == 2
        night = nights[0]
        assert night["driver"] == "controller-sprite" and len(night["labs"]) == 9
        assert all(lab["policy_inherited"] for lab in night["labs"])
        assert "actions" not in night and "agent_text" not in night

    def test_an_operator_written_task_is_labelled_in_the_feed(self):
        receipt = json.loads(NIGHT1.read_text(encoding="utf-8"))
        assert receipt["task_written_by"] == "operator"
        assert "operator" not in receipt["governance"]  # as recorded on 2 Jan
        shutil.copy(NIGHT1, Path(self.nights.name) / "run-0fbbed0ce563.json")
        [night] = json.loads(self.request("GET", "/api/public/nights")[1])["nights"]
        assert "the operator wrote the task" in night["governance"]
        assert "at the owner's request" in night["governance"]
        assert "not a pre-registered round" in night["governance"]
        assert "written by the operator at the owner's request" in night["title"]
        night2 = dict(
            receipt,
            title="Night N5 boot, written by the operator at the owner's request)",
        )
        (Path(self.nights.name) / "run-0fbbed0ce563.json").write_text(
            json.dumps(night2)
        )
        [night] = json.loads(self.request("GET", "/api/public/nights")[1])["nights"]
        assert night["title"] == (
            "Owner-governed night (task from Box, written by the operator at the owner's request)"
        )  # nights 2 and 3 were recorded with this broken title
        owner = dict(receipt, task_written_by="box-user")
        (Path(self.nights.name) / "run-0fbbed0ce563.json").write_text(json.dumps(owner))
        [night] = json.loads(self.request("GET", "/api/public/nights")[1])["nights"]
        assert "operator" not in night["governance"] + night["title"]


class OwnerNightsLine(PublicDesk):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.file = Path(self.folder.name) / "owner-nights.json"
        self.settings = dict(
            PublicDesk.settings, LGM_OWNER_NIGHTS_STATUS=str(self.file)
        )
        super().setUp()

    def tearDown(self):
        super().tearDown()
        self.folder.cleanup()

    def public(self):
        return json.loads(self.request("GET", "/api/public")[1])

    def test_no_status_file_is_no_line(self):
        assert self.public()["tonight"] is None

    def test_a_held_bench_is_shown_without_the_owner_name_or_task(self):
        self.file.write_text(
            json.dumps(
                {
                    "checked_ist": "02 Jan 02:15 IST",
                    "governance": "owner-governed night: not a pre-registered round",
                    "bench": "held",
                    "held_run": {
                        "id": "run-aaaaaaaaaaaa",
                        "phase": "awaiting_approval",
                        "x": 1,
                    },
                    "task_waiting": True,
                    "blocked": "bench held by run-aaaaaaaaaaaa",
                    "logged": "111:1:bench held",
                    "last_night": {
                        "run_id": "run-bbbbbbbbbbbb",
                        "phase": "task_failed",
                        "finished_ist": "02 Jan 02:05 IST",
                        "task_source": "Box file task.txt, written by Some Owner",
                    },
                }
            ),
            encoding="utf-8",
        )
        tonight = self.public()["tonight"]
        assert tonight["bench"] == "held" and tonight["task_waiting"] is True
        assert tonight["held_run"] == {
            "id": "run-aaaaaaaaaaaa",
            "phase": "awaiting_approval",
        }
        assert "not a pre-registered round" in tonight["governance"]
        assert "Some Owner" not in json.dumps(tonight) and "logged" not in tonight

    def test_a_broken_status_file_is_no_line(self):
        self.file.write_text("{half", encoding="utf-8")
        assert self.public()["tonight"] is None
