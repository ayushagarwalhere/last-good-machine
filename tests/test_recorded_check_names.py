"""Briefings and Box summaries name checks the way the run recorded them, not with the sample night's names."""

import glob
import json
import unittest

from lgm import integrations, personal


def _night9():
    path = glob.glob("examples/featured-night/round6/run-918f0c7731cb*.json")[0]
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return data["run"]


class RecordedCheckNames(unittest.TestCase):
    def test_check_name_prefers_recorded_label(self):
        run = {"contracts": {"a": {"label": "the task's own check"}}}
        self.assertEqual(personal.check_name(run, "a"), "the task's own check")
        self.assertEqual(
            personal.check_name(run, "a", {"label": "boot check"}), "boot check"
        )
        self.assertEqual(personal.check_name({}, "a"), personal.CHECK_NAMES["a"])
        self.assertEqual(personal.check_name(None, "zz"), "zz")

    def test_real_night_briefing_has_no_sample_names(self):
        run = _night9()
        text = personal.brief(run)["text"]
        self.assertNotIn("invoice", text)
        self.assertNotIn("Monday", text)

    def test_real_night_box_summary_has_no_sample_names(self):
        run = _night9()
        record = run.get("incident")
        if not record or "environment" not in record:
            self.skipTest("night 9 export carries no full incident record")
        # Rewind explanations are quoted from the receipt as recorded; check only the text we generate.
        for proposal in run.get("proposals") or []:
            proposal.get("proposal", {})["explanation"] = "recorded explanation"
        text = integrations.incident_summary(record, run)
        self.assertNotIn("invoice", text)
        self.assertNotIn("Monday", text)
        self.assertIn("the task's own check", text)


if __name__ == "__main__":
    unittest.main()
