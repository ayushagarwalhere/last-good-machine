"""scripts/smoke_desk.py: offline against a local seeded desk, live only with LGM_SMOKE_URL."""

import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from lgm.app import Application
from lgm.server import FEATURED_RECEIPT, SEED_DIR, IncidentServer

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import smoke_desk  # noqa: E402

TOKEN = "t" * 40


class LocalSeededDesk(unittest.TestCase):
    """The smoke logic against this repo's desk on loopback, no connectors, no network."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        app = Application(Path(self.temp.name), {"LGM_DRILL_OFF": "1"})
        self.server = IncidentServer(
            ("127.0.0.1", 0),
            app,
            TOKEN,
            featured_receipt=FEATURED_RECEIPT,
            seed_dir=SEED_DIR,
        )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()

    def test_seeded_checks_pass_and_no_secret_leaks(self):
        url = f"http://127.0.0.1:{self.server.server_port}"
        desk = smoke_desk.smoke(url, secrets=[TOKEN], voice=False, drill=False)
        # Only the sign-in redirect needs a live sponsor (WorkOS) and may fail offline.
        self.assertLessEqual(
            desk.failures, {"track workos: sign-in redirect"}, desk.lines
        )
        self.assertFalse(
            [line for line in desk.lines if line.startswith("FAIL no secret")]
        )
        self.assertIn("PASS featured night", "\n".join(desk.lines))

    def test_leak_scan_catches_token_shapes_and_env_values(self):
        desk = smoke_desk.Desk("http://x", secrets=["abcdef123456"])
        desk.scan(
            "/api/public",
            b'{"x": "conn_ABCDEF123", "y": "Bearer abcdefghijklmnopqrstuvwxyz"}',
        )
        desk.scan("/api/public", b'{"x": "has abcdef123456 inside"}')
        desk.scan(
            "/auth/login",
            b"",
            "https://api.workos.com/x?client_id=client_01ABCDEFGHIJKLMN",
        )
        self.assertEqual(desk.failed, 2, desk.lines)


@unittest.skipUnless(
    os.environ.get("LGM_SMOKE_URL"), "set LGM_SMOKE_URL to smoke the live desk"
)
class LiveDesk(unittest.TestCase):
    def test_live_desk(self):
        env = ROOT / ".env"
        desk = smoke_desk.smoke(
            os.environ["LGM_SMOKE_URL"],
            smoke_desk.env_values(env) if env.is_file() else [],
            voice=os.environ.get("LGM_SMOKE_VOICE", "1") == "1",
        )
        self.assertEqual(desk.failed, 0, "\n".join(desk.lines))


if __name__ == "__main__":
    unittest.main()
