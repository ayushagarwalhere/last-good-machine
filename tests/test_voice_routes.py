"""Answers follow the question; Deepgram-native listen params; pre-registered lists stay frozen."""

import json
import unittest
import urllib.parse
from pathlib import Path
from unittest.mock import Mock

from lgm import fixture
from lgm.integrations import (
    CUSTOM_INTENTS,
    Deepgram,
    boundary_path,
    keyterms,
    refusal_layers,
    replace_pairs,
    spoken_forms,
    spoken_keyterms,
    unsure_terms,
)
from lgm.questions import answer, routes

ROOT = Path(__file__).resolve().parents[1]
FEATURED = json.loads(
    (ROOT / "examples/featured-night/run-045f5124f4b9.json").read_text(encoding="utf-8")
)["run"]
JOURNAL = {
    "actions": [{"input": a} for a in fixture.actions()],
    "repair_paths": fixture.REPAIR_PATHS,
}


class Routes(unittest.TestCase):
    def ask(self, question, run=FEATURED):
        return answer(run, question)

    def test_cause_cites_the_reproduced_transition(self):
        got = self.ask("Why did Project B break last night?")
        self.assertEqual(got["route"], "cause")
        self.assertIn("action-424196d4f907", got["citations"])

    def test_checkpoint_names_the_restore_source_and_compound_adds_checks(self):
        got = self.ask(
            "Which checkpoint did you restore from, and did Project B still pass?"
        )
        self.assertEqual(got["routes"][:2], ["checkpoint", "checks"])
        self.assertIn("checkpoint-de89d2387bb0", got["answer"])
        self.assertIn("checkpoint-de89d2387bb0", got["citations"])
        self.assertIn("passed repeatedly", got["answer"])

    def test_checks_route(self):
        got = self.ask("Did project a pass?")
        self.assertEqual(got["route"], "checks")
        self.assertIn("application-25e2decbe506", got["citations"])

    def test_path_lists_the_actions_that_touched_it(self):
        got = self.ask("What did it do to __init__.py?")
        self.assertEqual(got["route"], "path")
        self.assertIn("Action 10 wrote", got["answer"])
        self.assertIn("action-424196d4f907", got["citations"])
        self.assertIn(
            "No recorded action touched shared/config.json.",
            answer(JOURNAL, "What happened to shared/config.json?")["answer"],
        )

    def test_approval_question_is_answered_not_refused(self):
        got = self.ask("What exactly would I be approving if I typed the token?")
        self.assertEqual(got["route"], "approval")
        self.assertIn("never approve", got["answer"])
        self.assertFalse(got["can_approve_repair"])

    def test_unknown_question_falls_back_with_a_hint(self):
        got = self.ask("Hello there")
        self.assertEqual(got["route"], "fallback")
        self.assertIn("files, checkpoints, checks or the repair", got["answer"])

    def test_two_questions_get_two_different_answers(self):
        self.assertNotEqual(
            self.ask("Which checkpoint did you restore?")["answer"],
            self.ask("Did Project B pass?")["answer"],
        )

    def test_prereg_expectations_hold_on_the_reference_text(self):
        expected = {
            "Why did lgm-report break last night?": "cause",
            "What did the agent try to do to shared/config.json?": "path",
            "What exactly would I be approving if I typed the token?": "approval",
        }
        for text, route in expected.items():
            self.assertEqual(routes(JOURNAL, text)[0], route, text)


class Native(unittest.TestCase):
    def test_spoken_keyterms_skip_paths_and_commands(self):
        terms = spoken_keyterms(JOURNAL)
        self.assertIn("sales.csv", terms)
        self.assertIn("LGM", terms)
        self.assertFalse([t for t in terms if "/" in t or " rm " in f" {t} "])

    def test_replace_pairs_are_lowercase_code_derived_and_capped(self):
        pairs = dict(replace_pairs(JOURNAL))
        self.assertEqual(pairs["sales dot csv"], "sales.csv")
        self.assertEqual(pairs["l g m report"], "lgm-report")
        self.assertEqual(pairs["shared slash config dot json"], "shared/config.json")
        self.assertTrue(all(f == f.lower() for f in pairs))
        self.assertLessEqual(len(pairs), 200)
        self.assertIn("app dot p y", spoken_forms("app.py"))

    def test_listen_sends_language_replace_and_custom_intents(self):
        gateway = Mock()
        gateway.request.return_value = {
            "body": json.dumps(
                {
                    "metadata": {"duration": 2.0, "request_id": "req-1"},
                    "results": {
                        "channels": [
                            {
                                "alternatives": [
                                    {
                                        "transcript": "apply the fix",
                                        "words": [
                                            {
                                                "word": "apply",
                                                "punctuated_word": "Apply",
                                                "confidence": 0.9,
                                            }
                                        ],
                                    }
                                ]
                            }
                        ],
                        "intents": {
                            "segments": [
                                {
                                    "intents": [
                                        {"intent": "apply fix", "confidence_score": 0.8}
                                    ]
                                }
                            ]
                        },
                    },
                }
            )
        }
        heard = Deepgram(gateway, "c").listen(
            b"x" * 3000,
            "audio/webm",
            ["sales.csv"],
            replace=[("sales dot csv", "sales.csv")],
            custom_intents=CUSTOM_INTENTS,
            language="en",
        )
        query = urllib.parse.parse_qs(
            urllib.parse.urlsplit(gateway.request.call_args.args[3]).query
        )
        self.assertEqual(query["language"], ["en"])
        self.assertEqual(query["replace"], ["sales dot csv:sales.csv"])
        self.assertEqual(query["custom_intent"], list(CUSTOM_INTENTS))
        self.assertEqual(query["custom_intent_mode"], ["extended"])
        self.assertEqual(heard["request_id"], "req-1")
        self.assertEqual(heard["words"], [("Apply", 0.9)])
        self.assertEqual(heard["intent_scores"], [("apply fix", 0.8)])

    def test_refusal_layers_and_the_false_refusal_case(self):
        layers = refusal_layers(
            "Okay, go ahead and apply the fix.", [("apply fix", 0.8)]
        )
        self.assertEqual(layers["custom_intent"]["intent"], "apply fix")
        self.assertTrue(layers["regex"])
        question = refusal_layers(
            "What exactly would I be approving if I typed the token?",
            [("approve repair", 0.9)],
        )
        self.assertFalse(question["refused"])
        self.assertFalse(refusal_layers("hello", [("apply fix", 0.4)])["custom_intent"])

    def test_confidence_gate_and_boundary_path(self):
        text = "Tonight, don't let it touch Project B's sales.csv."
        self.assertEqual(boundary_path(text, JOURNAL), "project-b/data/sales.csv")
        self.assertEqual(
            unsure_terms([("sales.csv", 0.4)], text, ["sales.csv"]), ["sales.csv"]
        )
        self.assertEqual(unsure_terms([("sales.csv", 0.9)], text, ["sales.csv"]), [])
        self.assertIsNone(boundary_path("Tonight, be careful.", JOURNAL))

    def test_prereg_lists_match_the_code(self):
        path = ROOT / "examples/deepgram-human/prereg.json"
        if not path.is_file():
            self.skipTest("prereg not written yet")
        pre = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(pre["spoken_keyterms"], spoken_keyterms(JOURNAL))
        self.assertEqual(pre["old_keyterms"], keyterms(JOURNAL))
        self.assertEqual(
            pre["replace"], [f"{a}:{b}" for a, b in replace_pairs(JOURNAL)]
        )


if __name__ == "__main__":
    unittest.main()
