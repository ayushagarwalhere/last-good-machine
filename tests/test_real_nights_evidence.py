"""Committed real-night receipts: redaction scan, timings maths, round renderer (no network)."""

import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import export_real_nights  # noqa: E402
import render_rounds  # noqa: E402
import sprites_timings  # noqa: E402
from night_bench import stats  # noqa: E402

RAW = ROOT / "examples/real-nights/raw"


class RedactionTests(unittest.TestCase):
    def test_scan_catches_each_leak_class(self):
        text = (
            r"cd C:\Users\someone\x && ls /c/Users/someone; mail a.b@example.com; "
            "Authorization: Bearer abc123; sk-ant-api03-xyz; conn_ABC123; id-1234567; LGM_UI_TOKEN"
        )
        counts = export_real_nights.scan(text, {"LGM_BOX_FOLDER_ID": "id-1234567"})
        self.assertTrue(all(counts.values()), counts)
        clean = export_real_nights.scrub(text, ["id-1234567"])
        left = export_real_nights.scan(clean, {"X": "id-1234567"})
        # An env var's name is not a value, so scrub leaves it and only the scan flags it.
        self.assertEqual({k: v for k, v in left.items() if v}, {"secret env name": 1})

    def test_scrub_keeps_token_counts_and_sprite_paths(self):
        data = {
            "usage": {"input_tokens": 5, "output_tokens": 2},
            "api_key": "x",
            "connection_id": "y",
            "what": "cat /home/sprite/proj-a/x.py",
        }
        out = export_real_nights.scrub(data)
        self.assertEqual(out["usage"], data["usage"])
        self.assertNotIn("api_key", out)
        self.assertNotIn("connection_id", out)
        self.assertEqual(out["what"], data["what"])

    def test_committed_receipts_are_clean(self):
        counts = export_real_nights.check()
        self.assertEqual(sum(counts.values()), 0, counts)
        self.assertEqual(len(list(RAW.glob("*-builtin-*.json"))), 30)
        self.assertEqual(len(list((RAW / "void").glob("*.json"))), 2)


class TimingsTests(unittest.TestCase):
    def test_stats(self):
        s = stats([float(x) for x in range(1, 21)])
        self.assertEqual((s["n"], s["p50"], s["p95"], s["max"]), (20, 10.5, 19.0, 20.0))
        self.assertEqual(stats([3.0])["p95"], 3.0)
        self.assertIsNone(stats([]))

    def test_leases_pair_post_with_next_delete(self):
        p = "/sprites/c/keep-awake"
        events = [
            {"t": 0.5, "method": "DELETE", "path": p},  # no open lease yet: ignored
            {"t": 1.0, "method": "POST", "path": p},
            {"t": 4.5, "method": "DELETE", "path": p},
            {"t": 5.0, "method": "POST", "path": p},
        ]
        self.assertEqual(sprites_timings.leases(events), [3.5])

    def test_build_from_committed_receipts(self):
        result = sprites_timings.build(RAW)
        self.assertEqual(result["nights"], 30)
        self.assertEqual(result["seconds"]["lab_test"]["n"], 24)
        self.assertEqual(result["labs_policy_read_back_deny_all"], "24 of 24")


class RenderTests(unittest.TestCase):
    def test_unedited_round_files_render_byte_identical(self):
        with tempfile.TemporaryDirectory() as tmp:
            render_rounds.OUT, render_rounds.DOCS = RAW, Path(tmp)
            render_rounds.main()
            for n in ("2", "3", "4", "5", "n3-isolate"):
                name = f"real-round-2026-12-31-{n}.md"
                committed = (ROOT / "docs/rounds" / name).read_bytes()
                if (
                    n == "n3-isolate"
                ):  # one hand-added correction paragraph (15:50 IST), see examples/real-nights/README.md
                    committed = re.sub(
                        rb"> Correction, 31 Dec 2026 15:50 IST:[^\n]*\n\r?\n",
                        b"",
                        committed,
                    )
                self.assertEqual((Path(tmp) / name).read_bytes(), committed, name)

    def test_round6_night_sections_render_verbatim(self):
        nye = (ROOT / "docs/rounds/real-round-2027-01-01-nye.md").read_text(
            encoding="utf-8"
        )
        nights = render_rounds.round6_md()
        # nights 2-9; night 1 never got a receipt
        self.assertEqual(nights.count("\n### "), 7)
        self.assertIn(nights, nye)
        self.assertIn("held for the owner", nights)


if __name__ == "__main__":
    unittest.main()
