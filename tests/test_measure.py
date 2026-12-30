"""Timing harness: padded nights keep the culprit, and both scripts dry-run without Docker or Sprites."""

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import night_bench  # noqa: E402


class MeasureTest(unittest.TestCase):
    def test_padded_nights(self):
        self.assertEqual(
            night_bench.night(night_bench.BASE_N), night_bench.fixture.actions()
        )
        for n in (7, 24, 50):
            actions = night_bench.night(n)
            self.assertEqual(len(actions), n)
            culprit = [
                i
                for i, a in enumerate(actions)
                if a.get("command") == "rm .local/bin/lgm-report"
            ]
            self.assertEqual(len(culprit), 1)
            self.assertTrue(0 < culprit[0] < n - 1)
        with self.assertRaises(ValueError):
            night_bench.night(night_bench.BASE_N - 1)

    def test_stats(self):
        self.assertEqual(night_bench.stats([3, 1, 2])["p50"], 2)
        self.assertEqual(night_bench.stats(list(range(1, 21)))["p95"], 19)
        self.assertIsNone(night_bench.stats([]))

    def test_measure_sprites_dry_run_finds_the_culprit_locally(self):
        result = subprocess.run(
            [sys.executable, "scripts/measure_sprites.py", "--dry-run", "--n", "7"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=600,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("NOT Sprite numbers", result.stdout)
        self.assertIn('"found_action": 4', result.stdout)
        self.assertIn('"culprit_action": 4', result.stdout)
        self.assertIn("nothing written", result.stdout)

    def test_docker_baseline_dry_run(self):
        result = subprocess.run(
            [sys.executable, "scripts/docker_baseline.py", "--dry-run"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--network none", result.stdout)
        self.assertIn("docker commit", result.stdout)


if __name__ == "__main__":
    unittest.main()
