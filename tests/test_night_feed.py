import json
import os
import shutil
import tempfile
from pathlib import Path

from test_server_public import PublicDesk

ROOT = Path(__file__).resolve().parent.parent
SMOKE = ROOT / "examples" / "controller-nights" / "smoke-run-74e953a3a9ee.json"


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
