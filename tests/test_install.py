"""install.sh --dry-run prints every step and request, hides the token, changes nothing."""

import os
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SH = shutil.which("sh")
SECRET = "sprites-token-must-not-appear-0123456789"


@unittest.skipUnless(SH, "needs a POSIX sh")
class InstallDryRunTest(unittest.TestCase):
    def run_install(self, *args, **env):
        return subprocess.run(
            [SH, "scripts/install.sh", *args],
            cwd=ROOT,
            env=dict(os.environ, SPRITES_TOKEN=SECRET, **env),
            capture_output=True,
            text=True,
            timeout=120,
        )

    def test_dry_run_steps_and_no_secret(self):
        before = (ROOT / ".lgm/deploy-bundle.tgz").exists()
        result = self.run_install("--dry-run", "--org", "test-org")
        out = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0, out)
        self.assertNotIn(SECRET, out)
        for expected in (
            "1/5 Controller Sprite and app",
            "+ flyctl sprites create -o test-org lgm-controller-main",
            "+ flyctl sprites file push -o test-org -s lgm-controller-main",
            "+ flyctl sprites services register -o test-org -s lgm-controller-main http --port 8080",
            "+ GET https://api.sprites.dev/v1/sprites/lgm-workbench-bench",
            '"labels":["lgm/workbench","lgm/owned/lgm-workbench-bench"]',
            "+ POST https://api.sprites.dev/v1/sprites/lgm-workbench-bench/policy/network",
            '{"rules":[{"domain":"*","action":"deny"}]}',
            "+ GET https://api.sprites.dev/v1/sprites/lgm-workbench-bench/policy/network",
            "cloud automation install",
            "Name prefix: lgm-controller      Labels: (leave empty)",
            "Bearer [redacted]",
            "nothing was changed",
        ):
            self.assertIn(expected, out)
        for connector in (
            "Box",
            "Pinecone",
            "Deepgram",
            "Anthropic",
            "WorkOS",
            "https://api.workos.com",
        ):
            self.assertIn(connector, out)
        self.assertEqual((ROOT / ".lgm/deploy-bundle.tgz").exists(), before)

    def test_bad_names_are_refused(self):
        self.assertEqual(
            self.run_install("--dry-run", "--org", "Bad Org").returncode, 2
        )
        result = self.run_install("--dry-run", LGM_BENCH_SPRITE="lgm-controller-x")
        self.assertEqual(result.returncode, 2)
        self.assertIn("lgm-workbench-", result.stderr)

    def test_real_run_needs_a_token(self):
        # Checked first: with a real token in .env this would be a live install.
        if (ROOT / ".env").is_file() and "SPRITES_TOKEN=" in (ROOT / ".env").read_text(
            encoding="utf-8", errors="ignore"
        ):
            self.skipTest("a local .env provides SPRITES_TOKEN")
        result = subprocess.run(
            [SH, "scripts/install.sh", "--org", "test-org"],
            cwd=ROOT,
            env={k: v for k, v in os.environ.items() if k != "SPRITES_TOKEN"}
            | {"LGM_STATE": ".lgm/none"},
            capture_output=True,
            text=True,
            timeout=60,
        )
        self.assertEqual(result.returncode, 2)
        self.assertIn("Set SPRITES_TOKEN", result.stderr)


if __name__ == "__main__":
    unittest.main()
