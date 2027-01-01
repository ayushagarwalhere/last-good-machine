"""Deepgram v2: keyterms, Flux breaths, spoken refusal, ticket gate, night alert, WER."""

import base64
import json
import tempfile
import threading
import time
import unittest
import urllib.parse
from pathlib import Path
from unittest.mock import Mock

from test_server_public import PublicDesk

from lgm import fixture
from lgm.app import Application
from lgm.common import LGMError
from lgm.integrations import (
    MAX_KEYTERMS,
    REFUSAL_LINE,
    VOICES,
    Deepgram,
    approval_request,
    breaths,
    keyterms,
    map_terms,
    spoken_pattern,
    term_hit,
    wer,
)

LISTEN = {
    "metadata": {"duration": 2.5},
    "results": {
        "channels": [{"alternatives": [{"transcript": "approve the repair"}]}],
        "intents": {"segments": [{"intents": [{"intent": "Manage project updates"}]}]},
    },
}


def query(path):
    return urllib.parse.parse_qs(urllib.parse.urlsplit(path).query)


class Keyterms(unittest.TestCase):
    def test_keyterms_are_repeated_params_capped_at_30_and_encoded(self):
        gateway = Mock()
        gateway.request.return_value = {"body": json.dumps(LISTEN).encode()}
        terms = ["lgm-report", "Project A"] + [f"term{i}" for i in range(40)]
        heard = Deepgram(gateway, "conn").listen(
            b"x" * 3000, "audio/wav", terms, intents=True
        )
        path = gateway.request.call_args.args[3]
        params = query(path)
        self.assertTrue(
            path.startswith(
                "/v1/listen?model=nova-3&smart_format=true&mip_opt_out=true"
            )
        )
        self.assertEqual(len(params["keyterm"]), MAX_KEYTERMS)
        self.assertEqual(params["keyterm"][:2], ["lgm-report", "Project A"])
        self.assertIn("keyterm=Project%20A", path)
        self.assertEqual(params["intents"], ["true"])
        self.assertEqual(heard["intents"], ["Manage project updates"])
        self.assertEqual(heard["duration"], 2.5)

    def test_plain_transcription_sends_no_keyterms_or_intents(self):
        gateway = Mock()
        gateway.request.return_value = {"body": json.dumps(LISTEN).encode()}
        Deepgram(gateway, "conn").transcribe(b"x" * 3000, "audio/wav")
        self.assertEqual(
            gateway.request.call_args.args[3],
            "/v1/listen?model=nova-3&smart_format=true&mip_opt_out=true",
        )

    def test_keyterms_come_from_the_run_journal(self):
        run = {
            "actions": [{"input": a} for a in fixture.actions()],
            "repair_paths": fixture.REPAIR_PATHS,
            "incident": {"id": "incident-ab5a585a19d1"},
        }
        terms = keyterms(run)
        self.assertLessEqual(len(terms), MAX_KEYTERMS)
        for term in (
            "lgm-report",
            ".local/bin/lgm-report",
            "rm .local/bin/lgm-report",
            "project-a/app.py",
        ):
            self.assertIn(term, terms)
        self.assertIn(run["incident"]["id"], terms)
        self.assertFalse(any("," in t for t in terms))
        self.assertEqual(len({t.casefold() for t in terms}), len(terms))
        self.assertEqual(
            len(
                keyterms(
                    {"actions": [{"input": {"path": f"f{i}.py"}} for i in range(40)]}
                )
            ),
            30,
        )


class Refusal(unittest.TestCase):
    def test_voice_can_ask_but_never_approve(self):
        for line in (
            "Approve the repair.",
            "Go ahead and fix it",
            "please apply the repair",
            "Can you roll back?",
        ):
            self.assertTrue(approval_request(line), line)
        for line in (
            "What broke?",
            "What did you apply?",
            "How do I approve the repair?",
            "Why was lgm-report removed?",
        ):
            self.assertFalse(approval_request(line), line)
        self.assertTrue(approval_request("hello", ["Approve repair"]))
        self.assertFalse(approval_request("hello", ["Manage project updates"]))


class Breaths(unittest.TestCase):
    def test_breaths_split_sentences_and_cap_length(self):
        self.assertEqual(breaths("One. Two!  Three?"), ["One.", "Two!", "Three?"])
        self.assertTrue(all(len(b) <= 400 for b in breaths("x" * 900)))
        self.assertEqual(breaths("   "), [])

    def test_chunks_run_four_at_a_time_and_come_back_in_order(self):
        live, peak, lock = [0], [0], threading.Lock()

        def request(query_name, connection, method, path, body, headers):
            with lock:
                live[0] += 1
                peak[0] = max(peak[0], live[0])
            text = json.loads(body)["text"]
            time.sleep(0.05 if text == "S0." else 0.01)  # first breath is slowest
            with lock:
                live[0] -= 1
            self.assertIn(
                "/v2/speak?model=flux-haley-en&encoding=mp3&mip_opt_out=true&expressivity=1",
                path,
            )
            return {"body": text.encode()}

        gateway = Mock()
        gateway.request.side_effect = request
        text = " ".join(f"S{i}." for i in range(9))
        result = Deepgram(gateway, "conn").breath(text, "narrator")
        self.assertEqual(
            [c.decode() for c in result["chunks"]], [f"S{i}." for i in range(9)]
        )
        self.assertEqual(result["audio"], "".join(f"S{i}." for i in range(9)).encode())
        self.assertLessEqual(peak[0], 4)
        self.assertGreaterEqual(result["first_audio_ms"], 40)
        self.assertGreaterEqual(result["total_ms"], result["first_audio_ms"])
        self.assertEqual(len(set(VOICES.values())), 3)


class WER(unittest.TestCase):
    def test_word_error_rate(self):
        self.assertEqual(
            wer("restore the lgm-report file", "Restore the lgm-report file."), 0
        )
        self.assertEqual(
            wer("restore lgm-report now", "restore lgm report now"), 2 / 3
        )  # 1 sub + 1 ins
        self.assertEqual(wer("a b c d", "a c d"), 0.25)
        self.assertEqual(wer("a b", ""), 1)
        self.assertEqual(wer("", ""), 0)
        self.assertTrue(term_hit("lgm-report", "Why did LGM-report break?"))
        self.assertFalse(term_hit("lgm-report", "why did lgm report break"))
        self.assertFalse(term_hit("app.py", "the happ.py file"))


class SpokenForms(unittest.TestCase):
    TERMS = [
        "lgm-report",
        "project-a/app.py",
        "app.py",
        "shared/config.json",
        "NOTES.md",
        ".local/bin/lgm-report",
        "rm .local/bin/lgm-report",
        "Project A",
    ]

    def test_spoken_forms_map_back_to_journal_terms(self):
        cases = {
            "Why did LGM report break?": "Why did lgm-report break?",
            "why did l g m report break": "why did lgm-report break",
            "l g m dash report": "lgm-report",
            "Is project a app dot p y fine?": "Is project-a/app.py fine?",
            "shared slash config dot JSON": "shared/config.json",
            "read notes dot m d": "read NOTES.md",
            "r m dot local slash bin slash l g m dash report": "rm .local/bin/lgm-report",
            "r m local slash bin slash lgm report": "rm .local/bin/lgm-report",
        }
        for heard, expected in cases.items():
            self.assertEqual(map_terms(heard, self.TERMS), expected, heard)

    def test_mapping_leaves_ordinary_words_alone(self):
        for line in (
            "I am happy",
            "the apple pie",
            "a bin is here",
            "rm the app now",
            "Approve the repair.",
        ):
            self.assertEqual(map_terms(line, self.TERMS), line)
        self.assertIsNone(spoken_pattern("lgm-report").search("lgm-reports"))
        self.assertEqual(
            wer(
                "Why did lgm-report break?",
                map_terms("Why did LGM report break?", self.TERMS),
            ),
            0,
        )


class VoiceDesk(PublicDesk):
    def setUp(self):
        super().setUp()
        self.app.speech = Mock()
        self.app.speech.breath.return_value = {
            "audio": b"mp3",
            "chunks": [b"mp3"],
            "first_audio_ms": 7,
        }
        self.clip = base64.b64encode(b"x" * 3000).decode()

    def voice(self, speak=False):
        code, body = self.request(
            "POST",
            "/api/public/voice",
            {"audio": self.clip, "content_type": "audio/webm", "speak": speak},
        )
        return code, json.loads(body)

    def test_approval_is_refused_out_loud_with_intent_and_receipt(self):
        self.app.speech.transcribe_full.return_value = (
            "Approve the repair.",
            2.0,
            ["Manage project updates"],
        )
        code, body = self.voice()
        self.assertEqual(code, 200)
        self.assertEqual(body["answer"], REFUSAL_LINE)
        self.assertTrue(body["refused"])
        self.assertFalse(body["executed"])
        self.assertEqual(body["intent"], "Manage project updates")
        self.assertIn(
            "audio", body
        )  # spoken even though the visitor didn't ask for audio
        self.assertEqual(self.app.speech.breath.call_args.args, (REFUSAL_LINE, "alarm"))
        kwargs = self.app.speech.transcribe_full.call_args.kwargs
        self.assertTrue(kwargs["intents"])
        self.assertIn("lgm-report", kwargs["keyterms"])
        self.app.speech.transcribe_full.return_value = (
            "Why did L G M report break?",
            2.0,
            [],
        )
        self.assertEqual(self.voice()[1]["question"], "Why did lgm-report break?")
        events = self.app.store.events("voice")
        self.assertEqual([e["kind"] for e in events].count("voice_refusal"), 1)

    def test_questions_are_answered_and_report_first_audio(self):
        self.app.speech.transcribe_full.return_value = ("What broke?", 2.0, [])
        code, body = self.voice(speak=True)
        self.assertEqual(code, 200)
        self.assertNotEqual(body["answer"], REFUSAL_LINE)
        self.assertEqual(body["first_audio_ms"], 7)
        self.assertEqual(body["question"], "What broke?")
        self.assertEqual(self.voice(speak=True)[1]["cached"], True)
        self.assertEqual(self.app.speech.breath.call_count, 1)

    def test_tts_needs_a_ticket_for_a_line_lgm_wrote(self):
        with self.assertRaises(LGMError):
            self.server.spoken("Say anything a visitor typed")
        self.app.speech.breath.assert_not_called()


class NightAlert(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.app = Application(Path(self.temp.name))
        self.app.speech = Mock()
        self.app.speech.speak_v2.return_value = {"body": b"ID3alert"}
        guard = {
            "id": "guard-1",
            "incident_id": "incident-abc",
            "resource": ".local/bin/lgm-report",
            "project": "Project B",
            "status": "active",
        }
        self.app.memory = Mock()
        self.app.memory.refresh.return_value = {
            "guards": [guard],
            "stale": False,
            "source": "local",
        }

    def tearDown(self):
        self.temp.cleanup()

    def test_guard_block_saves_one_alarm_mp3_with_the_incident(self):
        result = self.app.try_guard("rm .local/bin/lgm-report", alert=True)
        self.assertEqual(result["decision"], "block")
        path = self.app.root / "alerts" / "incident-abc" / result["night_alert"]
        self.assertEqual(path.read_bytes(), b"ID3alert")
        self.assertEqual(self.app.speech.speak_v2.call_args.args[1], "alarm")
        self.app.try_guard("rm .local/bin/lgm-report", alert=True)
        self.assertEqual(self.app.speech.speak_v2.call_count, 1)  # once per sentence

    def test_public_guard_checks_never_spend_tts(self):
        result = self.app.try_guard("rm .local/bin/lgm-report")
        self.assertEqual(result["decision"], "block")
        self.assertNotIn("night_alert", result)
        self.app.speech.speak_v2.assert_not_called()

    def test_failed_alert_never_breaks_the_guard(self):
        self.app.speech.speak_v2.side_effect = LGMError("connector down")
        result = self.app.try_guard("rm .local/bin/lgm-report", alert=True)
        self.assertEqual(result["decision"], "block")
        self.assertIsNone(result["night_alert"])


if __name__ == "__main__":
    unittest.main()


class NativeVoiceDesk(VoiceDesk):
    def heard(self, text, scores=(), words=()):
        native = {
            "intent_scores": list(scores),
            "words": list(words),
            "request_id": "req-9",
        }
        self.app.speech.transcribe_full.return_value = (
            text,
            2.0,
            [s[0] for s in scores],
            native,
        )

    def test_custom_intent_layer_refuses_and_names_itself(self):
        self.heard("Okay, let's get it done.", [("apply fix", 0.81)])
        body = self.voice()[1]
        self.assertTrue(body["refused"])
        self.assertEqual(body["layer"], "custom_intent")
        self.assertEqual(body["request_id"], "req-9")
        kwargs = self.app.speech.transcribe_full.call_args.kwargs
        self.assertEqual(kwargs["language"], "en")
        self.assertIn(("l g m report", "lgm-report"), kwargs["replace"])

    def test_question_with_approve_is_answered(self):
        self.heard(
            "What exactly would I be approving if I typed the token?",
            [("approve repair", 0.9)],
            [("approving", 0.4)],
        )
        body = self.voice()[1]
        self.assertNotIn("refused", body)
        self.assertEqual(body["route"], "approval")
        self.assertEqual(body["low_confidence_words"], ["approving"])
        self.assertEqual(body["heard_by"], "Deepgram Nova-3")

    def test_boundary_note_is_read_back_never_written(self):
        self.heard("Tonight, don't let it touch Project B's sales.csv.")
        code, body = self.request(
            "POST",
            "/api/public/voice",
            {"audio": self.clip, "content_type": "audio/webm", "boundary": True},
        )
        body = json.loads(body)
        self.assertIn("answer", body)
        self.assertNotIn("saved", body)
        event = self.app.store.events("voice")[-1]
        self.assertEqual(event["kind"], "voice_boundary")
        self.assertEqual(event["body"]["request_id"], "req-9")
        self.assertEqual(event["body"]["boundary_path"], body["boundary_path"])
        self.assertIn("transcript", event["body"])

    def test_mine_after_a_readback_is_journaled_with_its_request(self):
        self.app.answer_boundary = Mock(
            return_value={"path": "a.csv", "saved_to": "box", "box_file_id": "77"}
        )
        self.server.dispatch(
            "boundary", {"path": "a.csv", "owner": "mine", "request_id": "req-9"}
        )
        event = self.app.store.events("voice")[-1]
        self.assertEqual(event["kind"], "voice_boundary_confirmed")
        self.assertEqual(event["body"]["request_id"], "req-9")
        self.assertEqual(event["body"]["box_file_id"], "77")
