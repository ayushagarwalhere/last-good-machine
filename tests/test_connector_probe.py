"""Run the actual guest discovery script with local fakes, never live credentials."""

import io
import json
import runpy
import subprocess
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import MagicMock, patch

PROBE = Path(__file__).parents[1] / "lgm/probes/connectors.py"


class ConnectorProbeTests(unittest.TestCase):
    def run_probe(self, mode, discovery, expected=""):
        process = subprocess.CompletedProcess([], 0, json.dumps(discovery), "")
        output = io.StringIO()
        opener = MagicMock()
        response = opener.open.return_value.__enter__.return_value
        response.status = 200
        response.read.return_value = json.dumps(
            {"id": "private-user-id", "type": "user", "login": "private@example.org"}
        ).encode()
        with (
            patch("sys.argv", [str(PROBE), mode, expected]),
            patch("subprocess.run", return_value=process),
            patch("urllib.request.build_opener", return_value=opener),
            redirect_stdout(output),
        ):
            runpy.run_path(str(PROBE), run_name="__main__")
        return json.loads(output.getvalue()), output.getvalue(), opener

    def test_box_uses_discovered_gateway_without_credentials_or_profile_output(self):
        discovery = {
            "match": "connected",
            "connector": {
                "provider": "box",
                "id": "conn_test",
                "gateway_base_url": "http://sprite.internal/test-discovered-box-gateway",
            },
        }
        result, output, opener = self.run_probe("box", discovery)
        self.assertTrue(result["box_ok"])
        request = opener.open.call_args.args[0]
        self.assertEqual(
            request.full_url,
            discovery["connector"]["gateway_base_url"] + "/2.0/users/me?fields=id,type",
        )
        self.assertIsNone(request.get_header("Authorization"))
        self.assertNotIn("private-user-id", output)
        self.assertNotIn("private@example.org", output)
        self.assertNotIn("gateway", output)

    def test_missing_box_does_not_call_provider(self):
        result, _, opener = self.run_probe("box", {"match": "available"})
        self.assertFalse(result["box_ok"])
        opener.open.assert_not_called()

    def test_wrong_account_is_blocked_before_provider_request(self):
        discovery = {
            "match": "connected",
            "connector": {"provider": "box", "id": "conn_wrong"},
        }
        result, _, opener = self.run_probe("box", discovery, expected="conn_wanted")
        self.assertEqual(result["match"], "ambiguous")
        self.assertFalse(result["box_ok"])
        opener.open.assert_not_called()

    def test_unknown_connection_shape_cannot_claim_isolation(self):
        result, _, _ = self.run_probe("isolation", {"connections": [{"id": "unknown"}]})
        self.assertNotIn("memory_connectors_accessible", result)
        self.assertEqual(result["probe_error"], "connector_probe_failed")

    def test_accessible_box_is_reported_as_a_leak(self):
        result, _, _ = self.run_probe(
            "isolation", {"connections": [{"provider": "box", "id": "conn_test"}]}
        )
        self.assertTrue(result["memory_connectors_accessible"])


if __name__ == "__main__":
    unittest.main()
