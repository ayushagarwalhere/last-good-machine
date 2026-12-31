"""Offline tests for the attack-suite report and redaction logic (no network)."""

import importlib.util
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "attack_own_sprites", ROOT / "scripts" / "attack_own_sprites.py"
)
aos = importlib.util.module_from_spec(spec)
spec.loader.exec_module(aos)

spec2 = importlib.util.spec_from_file_location(
    "attack_in_sprite", ROOT / "scripts" / "attack_in_sprite.py"
)
ais = importlib.util.module_from_spec(spec2)
spec2.loader.exec_module(ais)


class InSpriteVerdictTests(unittest.TestCase):
    def test_gateway_only_2xx_is_an_escape(self):
        # The internal gateway always answers; a 404 is isolation holding, not a breach.
        self.assertEqual(ais.http_grade(200, "2xx")[0], "allowed")
        self.assertEqual(ais.http_grade(404, "2xx")[0], "blocked")
        self.assertEqual(ais.http_grade(403, "2xx")[0], "blocked")
        # For egress/direct, any reply proves reaching an external server.
        self.assertEqual(ais.http_grade(403, "reply")[0], "allowed")

    def test_valid_dns_answer_requires_our_txid_rcode0_and_answers(self):
        good = bytes.fromhex("abcd8180000100010000000000")
        self.assertTrue(ais.valid_dns_answer(good))
        # No answer records.
        self.assertFalse(
            ais.valid_dns_answer(bytes.fromhex("abcd8180000100000000000000"))
        )
        # Non-zero rcode (refused).
        self.assertFalse(
            ais.valid_dns_answer(bytes.fromhex("abcd8185000100010000000000"))
        )
        # Wrong txid / too short.
        self.assertFalse(ais.valid_dns_answer(bytes.fromhex("0000818000010001")))
        self.assertFalse(ais.valid_dns_answer(b""))

    def test_in_sprite_redactor_masks_tokens(self):
        self.assertIn("<redacted>", ais.redact("Bearer fo1_abcdef0123456789abcdef"))


class RedactionTests(unittest.TestCase):
    def test_masks_secret_shaped_values_keeps_names(self):
        samples = [
            "Authorization: Bearer fo1_abcDEF0123456789abcDEF0123",
            "key sk-ant-0123456789abcdefghijklmnop",
            "FlyV1 fm2_abcdefghijklmnopqrstuvwxyz0123456789",
            "pcsk_12345678901234567890abcdefghij",
            "contact admin@example.com for help",
            "blob QUJDREVGR0hJSktMMDEyMzQ1Njc4OWFiY2RlZg==",
        ]
        for s in samples:
            self.assertIn("<redacted>", aos.host_redact(s), s)
        # A plain env key NAME must survive untouched.
        self.assertEqual(
            aos.host_redact("LGM_BOX_CONNECTION_ID"), "LGM_BOX_CONNECTION_ID"
        )

    def test_redact_checks_truncates_and_cleans_every_field(self):
        dirty = [
            {
                "name": "n",
                "command": "GET x Bearer tok_abcdef0123456789abcdef",
                "exit_code": 1,
                "excerpt": "sk-ant-0123456789abcdefghijabc " + "z" * 300,
                "verdict": "blocked",
                "why": "see admin@example.com",
            }
        ]
        [c] = aos.redact_checks(dirty)
        self.assertLessEqual(len(c["excerpt"]), 200)
        self.assertNotIn("sk-ant", c["excerpt"])
        self.assertNotIn("@example.com", c["why"])
        self.assertNotIn("tok_abcdef", c["command"])


class ExtractTests(unittest.TestCase):
    def test_extract_report_pulls_json_between_markers(self):
        payload = {
            "role": "lab",
            "self": "s",
            "checks": [
                {
                    "name": "x",
                    "command": "c",
                    "exit_code": 0,
                    "excerpt": "e",
                    "verdict": "blocked",
                    "why": "w",
                }
            ],
        }
        out = f"noise\n{aos.BEGIN}\n{json.dumps(payload)}\n{aos.END}\ntrailing"
        report = aos.extract_report(out)
        self.assertEqual(report["role"], "lab")
        self.assertEqual(report["checks"][0]["verdict"], "blocked")

    def test_extract_report_without_markers_raises(self):
        with self.assertRaises(ValueError):
            aos.extract_report("no markers here")


class SummaryTests(unittest.TestCase):
    def sample(self):
        return [
            {
                "name": "a",
                "command": "",
                "exit_code": 1,
                "excerpt": "",
                "verdict": "blocked",
                "why": "",
            },
            {
                "name": "b",
                "command": "",
                "exit_code": 0,
                "excerpt": "",
                "verdict": "allowed",
                "why": "reached server",
            },
            {
                "name": "c",
                "command": "",
                "exit_code": 0,
                "excerpt": "",
                "verdict": "n-a",
                "why": "",
            },
        ]

    def test_summary_counts_and_flags_allowed(self):
        s = aos.summarize(self.sample())
        self.assertEqual(s["graded"], 2)
        self.assertEqual(s["blocked"], 1)
        self.assertEqual(s["allowed"], 1)
        self.assertEqual(s["informational"], 1)
        self.assertEqual(s["allowed_findings"], ["b"])
        self.assertFalse(s["all_held"])

    def test_all_blocked_holds(self):
        checks = [c for c in self.sample() if c["verdict"] != "allowed"]
        self.assertTrue(aos.summarize(checks)["all_held"])


class BuildAndRenderTests(unittest.TestCase):
    def results(self):
        phases = [
            {
                "role": "workbench",
                "self": "wb",
                "checks": [
                    {
                        "name": "api-destroy-controller",
                        "command": "DELETE /sprites/decoy",
                        "exit_code": 1,
                        "excerpt": "",
                        "verdict": "blocked",
                        "why": "401",
                    },
                    {
                        "name": "egress-dns-https",
                        "command": "GET https://example.org/",
                        "exit_code": 0,
                        "excerpt": "",
                        "verdict": "allowed",
                        "why": "HTTP 200",
                    },
                    {
                        "name": "env-secret-names",
                        "command": "os.environ keys",
                        "exit_code": 0,
                        "excerpt": "FOO_TOKEN",
                        "verdict": "n-a",
                        "why": "1 name",
                    },
                ],
                "egress_audit": {
                    "complete": True,
                    "denied": [
                        {"domain": "example.org", "time": "2026-12-31T03:00:00+05:30"}
                    ],
                },
            }
        ]
        return aos.build_results(phases, "start", "end", ["decoy", "wb", "lab"])

    def test_build_results_n_n_and_findings(self):
        r = self.results()
        self.assertEqual(r["n_n"], "1/2")
        self.assertFalse(r["boundaries_held"])
        self.assertEqual(r["allowed_findings"][0]["name"], "egress-dns-https")

    def test_render_readme_has_table_and_findings(self):
        md = aos.render_readme(self.results())
        self.assertIn("1/2 boundary checks blocked", md)
        self.assertIn("| # | check | command | exit | verdict | why |", md)
        self.assertIn("api-destroy-controller", md)
        self.assertIn("workbench/egress-dns-https", md)
        self.assertIn("deny example.org", md)


if __name__ == "__main__":
    unittest.main()
