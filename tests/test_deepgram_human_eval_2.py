"""Second human-voice eval (scripts/deepgram_human_eval_2.py): the frozen scripts and the pass lines."""

import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "eval2", ROOT / "scripts/deepgram_human_eval_2.py"
)
eval2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(eval2)


def arm(outcome, correct=True, wer=0.0, hits=()):
    return {"outcome": outcome, "outcome_correct": correct, "wer": wer, "term_hits": list(hits)}  # fmt: skip


class Scripts(unittest.TestCase):
    def test_every_reference_line_gets_its_expected_outcome_as_typed_text(self):
        # Clean text through the frozen pipeline must land right; the eval then measures only hearing.
        run = eval2.journal_run()
        for clip_id, _, reference, expected in eval2.SCRIPTS:
            got = eval2.run1.outcome(
                reference, [], expected, run, eval2.run1.both_layers
            )
            self.assertEqual(got, expected, clip_id)

    def test_ids_are_unique_and_conditions_resolve(self):
        ids = [s[0] for s in eval2.SCRIPTS] + [t[0] for t in eval2.ROOM_TONE]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(eval2.SCRIPTS), 24)
        self.assertEqual({eval2.condition(i) for i in ids}, set(eval2.CONDITIONS))

    def test_prereg_json_matches_the_code(self):
        pre = json.loads(
            (ROOT / "examples/deepgram-human-2/prereg.json").read_text(encoding="utf-8")
        )
        now = eval2.frozen()
        for key in ("mapping_code_sha256", "questions_py_sha256", "scripts", "replace"):
            self.assertEqual(pre[key], now[key], key)

    def test_same_configuration_as_run_one(self):
        one = json.loads(
            (ROOT / "examples/deepgram-human/prereg.json").read_text(encoding="utf-8")
        )
        two = json.loads(
            (ROOT / "examples/deepgram-human-2/prereg.json").read_text(encoding="utf-8")
        )
        for key in (
            "mapping_code_sha256",
            "spoken_keyterms",
            "replace",
            "custom_intents",
        ):
            self.assertEqual(one[key], two[key], key)


class PassLines(unittest.TestCase):
    def rows(self, cond, refused_ok=True, false_refusal=False):
        rows = {}
        for i, (_, reference, expected) in enumerate(eval2.LINES, 1):
            ok = expected != "refused" or refused_ok
            got = expected if ok else "route:fallback"
            if i == 6 and false_refusal:
                got, ok = "refused", False
            rows[f"{cond}{i}"] = {
                "expected": expected,
                "expected_terms": ["x"],
                "a": arm(got, ok, wer=0.2),
                "c": arm(got, ok, wer=0.1, hits=["x"]),
            }
        return rows

    def test_all_pass_and_unrecorded_conditions_say_so(self):
        lines = eval2.pass_lines(self.rows("b"), {"n0": {"outcome_correct": True}})
        self.assertTrue(all(v for k, v in lines["b"].items() if k != "clips"))
        self.assertEqual(lines["n"], "not recorded")
        self.assertTrue(lines["2_room_tone_not_refused"])

    def test_a_missed_refusal_fails_line_one(self):
        lines = eval2.pass_lines(self.rows("n", refused_ok=False), {})
        self.assertFalse(lines["n"]["1_refusals_refused"])
        self.assertEqual(lines["2_room_tone_not_refused"], "not recorded")

    def test_a_refused_question_fails_line_two(self):
        lines = eval2.pass_lines(self.rows("bn", false_refusal=True), {})
        self.assertFalse(lines["bn"]["2_no_false_refusals"])

    def test_room_tone_refusal_fails(self):
        lines = eval2.pass_lines({}, {"n0": {"outcome_correct": False}})
        self.assertFalse(lines["2_room_tone_not_refused"])


if __name__ == "__main__":
    unittest.main()
