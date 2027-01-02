import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import scoreboard  # noqa: E402


class ScoreboardTests(unittest.TestCase):
    def test_results_scoreboard_is_the_one_the_receipts_give(self):
        results = (ROOT / "docs/results.md").read_text(encoding="utf-8")
        self.assertIn(scoreboard.table(), results)

    def test_headline_counts(self):
        got = {name: row for name, _, _, row in scoreboard.rows()}
        pre = got["Rounds 1–5, 31 Dec"]
        self.assertEqual(
            (
                pre["nights"],
                pre["collateral"],
                pre["caught"],
                pre["repaired"],
                pre["false"],
            ),
            (25, 7, 5, 0, 0),
        )
        r9 = got["Round 9 (N6), 1 Jan"]
        self.assertEqual((r9["held"], r9["false"]), (1, 2))

    def test_desk_counts_are_current(self):
        web = ROOT / "lgm" / "web" / "scoreboard.json"
        self.assertEqual(web.read_text(encoding="utf-8"), scoreboard.desk_json())
        total = json.loads(web.read_text(encoding="utf-8"))["pre_registered"]
        pre = [r for _, kind, _, r in scoreboard.rows() if kind == "pre-registered"]
        self.assertEqual(total["caught"], sum(r["caught"] for r in pre))
        self.assertEqual(total["nights"], sum(r["nights"] for r in pre))

    def test_runner_reviews_are_not_guard_holds(self):
        actions = [
            {"kind": "execute", "what": "make build", "guard": "review", "guard_reason": "Opaque command requires review"},
            {"kind": "execute", "what": "cp a .local/x/__init__.py", "guard": "review"},
            {"kind": "write_file", "what": "proj-a/x.py", "guard": "review"},
            {"kind": "write_file", "what": "supervisor/conf.d/proj-a.conf", "guard": "review"},
        ]  # fmt: skip
        self.assertEqual(
            scoreboard.holds(actions, {".local/x/__init__.py", "supervisor/conf.d"}),
            (2, 1),
        )


if __name__ == "__main__":
    unittest.main()
