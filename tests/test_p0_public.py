"""P0 hardening: proxy-aware rate limits, voice meter and TTS cache, health route,
Pinecone fallback, Box view kept on disk."""

import base64
import json
import sys
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(
    0, str(Path(__file__).parent)
)  # shares the PublicDesk fixture under unittest and pytest

from test_server_public import PublicDesk

from lgm import server as server_module
from lgm.integrations import Retrieval


class ClientKey(PublicDesk):
    def test_rightmost_forwarded_entry_is_the_client(self):
        with patch.dict(server_module.LIMITS, {"ask": [("client", 1, 3600)]}):
            spoof = {"X-Forwarded-For": "1.1.1.1, 203.0.113.5"}
            self.assertEqual(
                self.request(
                    "POST", "/api/public/ask", {"question": "a"}, headers=spoof
                )[0],
                200,
            )
            # Same proxy-appended entry, different spoofed prefix: still the same visitor.
            again = {"X-Forwarded-For": "9.9.9.9, 203.0.113.5"}
            self.assertEqual(
                self.request(
                    "POST", "/api/public/ask", {"question": "b"}, headers=again
                )[0],
                429,
            )
            other = {"X-Forwarded-For": "203.0.113.6"}
            self.assertEqual(
                self.request(
                    "POST", "/api/public/ask", {"question": "c"}, headers=other
                )[0],
                200,
            )


class Voice(PublicDesk):
    def setUp(self):
        super().setUp()
        self.app.speech = Mock()
        self.app.speech.transcribe_full.return_value = ("What broke?", 30.0)
        self.app.speech.breath.return_value = {
            "audio": b"mp3bytes",
            "chunks": [b"mp3bytes"],
            "first_audio_ms": 5,
        }
        self.clip = base64.b64encode(b"x" * 3000).decode()

    def ask(self, speak=False):
        return self.request(
            "POST",
            "/api/public/voice",
            {"audio": self.clip, "content_type": "audio/webm", "speak": speak},
        )

    def test_spoken_answer_is_cached_by_text(self):
        first = json.loads(self.ask(speak=True)[1])
        second = json.loads(self.ask(speak=True)[1])
        self.assertEqual(first["audio"], second["audio"])
        self.assertEqual(self.app.speech.breath.call_count, 1)

    def test_daily_minutes_cap_returns_briefing_fallback(self):
        self.server.voice_budget(seconds=server_module.VOICE_SECONDS_PER_DAY)
        code, body = self.ask()
        self.assertEqual(code, 429)
        self.assertEqual(json.loads(body)["fallback_audio"], "/api/public/briefing.mp3")
        self.app.speech.transcribe_full.assert_not_called()


class Health(PublicDesk):
    def test_health_reports_connectors_without_calling_them(self):
        self.server.mark("box", False, "HTTPError")
        code, body = self.request("GET", "/api/public/health")
        data = json.loads(body)
        self.assertEqual(code, 200)
        self.assertFalse(data["connectors"]["box"]["ok"])
        self.assertIn("last_error", data["connectors"]["box"])
        self.assertIsNone(data["connectors"]["deepgram"]["ok"])
        self.assertTrue(data["featured_run"])

    def test_box_view_survives_restart(self):
        self.server.box_view_file.write_text(
            json.dumps({"tags": ["guard-on"]}), encoding="utf-8"
        )
        self.assertEqual(
            self.server.load_json(self.server.box_view_file)["tags"], ["guard-on"]
        )


def test_pinecone_error_falls_back_to_keyword():
    authority = Mock()
    authority.list.return_value = []
    semantic = Mock()
    semantic.search.side_effect = RuntimeError("gateway 500")
    result = Retrieval(authority, semantic).search("deleted report helper")
    assert result["mode"] == "keyword-fallback"
    assert "Pinecone unavailable" in result["note"]
    assert result["no_match"]


def test_pinecone_ok_reports_mode():
    authority = Mock()
    semantic = Mock()
    semantic.search.return_value = []
    assert Retrieval(authority, semantic).search("x")["mode"] == "pinecone"


class StaticFiles(PublicDesk):
    def test_replay_and_font_are_served_but_nothing_outside_web(self):
        self.assertEqual(self.request("GET", "/replay.json")[0], 200)
        self.assertEqual(self.request("GET", "/fonts/Silkscreen-Regular.ttf")[0], 200)
        for bad in (
            "/../server.py",
            "/fonts/../../.env",
            "/%2e%2e/server.py",
            "/server.py",
        ):
            self.assertNotEqual(self.request("GET", bad)[0], 200, bad)
