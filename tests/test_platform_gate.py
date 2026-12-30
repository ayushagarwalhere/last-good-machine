"""Protocol/failure-path unit tests. These are NOT real platform receipts."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lgm.platform_gate import CHECKS, DENY_ALL, Gate, Receipt, cleanup_receipt, run_gate
from lgm.sprites import PlatformError, Response, Sprites, decode_response


class FakePlatform:
    """Deterministic test double. No network or cloud resources."""

    def __init__(self):
        self.sprites = {}
        self.calls = []
        self.box_match = "connected"
        self.unsafe_memory = False
        self.bad_network = False
        self.bad_mode = False
        self.fail_create = False
        self.fail_delete = False
        self.linger_reads = 0  # GETs that still see a Sprite after its DELETE
        self.lingering = {}

    def request(self, method, path, payload=None):
        self.calls.append((method, path, payload))
        parts = path.split("/")
        name = parts[2] if len(parts) > 2 else None
        if path == "/sprites" and method == "POST":
            name = payload["name"]
            self.sprites[name] = dict(
                payload,
                backend="sprites_2",
                id="test-" + name,
                good=True,
                policy={"rules": []},
            )
            if self.fail_create:
                raise PlatformError("transport_error")
            return Response(201, self.sprites[name])
        if name in self.lingering and method == "GET":
            self.lingering[name] -= 1
            if self.lingering[name] >= 0:
                return Response(200, {"name": name})
            del self.lingering[name]
        if name not in self.sprites:
            raise PlatformError("http_error", 404)
        sprite = self.sprites[name]
        if path.endswith("/checkpoint"):
            sprite["checkpoint"] = payload["id"]
            return Response(200, [{"type": "info", "data": "checkpoint captured"}])
        if "/checkpoints/" in path:
            return Response(200, {"id": sprite["checkpoint"]})
        if path.endswith("/fork"):
            child = payload["new_sprite_name"]
            self.sprites[child] = dict(
                sprite, name=child, id="test-" + child, good=True
            )
            return Response(200, [{"type": "fork", "sprite_name": child}])
        if path.endswith("/policy/network"):
            if method == "POST":
                sprite["policy"] = payload
            return Response(200, sprite["policy"])
        if method == "DELETE":
            if self.fail_delete:
                raise PlatformError("transport_error")
            del self.sprites[name]
            if self.linger_reads:
                self.lingering[name] = self.linger_reads
            return Response(204, None)
        return Response(200, sprite)

    def exec_python(self, name, code, *args):
        if "" in args:
            # Mirrors the live API, which rejects empty argv items.
            raise PlatformError("stream_error")
        sprite = self.sprites[name]
        if "matches_checkpoint" in code:
            if args[0] == "mutate":
                sprite["good"] = False
            return {
                "matches_checkpoint": sprite["good"],
                "mode": "0o755" if sprite["good"] and not self.bad_mode else "0o644",
                "uid": 1000,
            }
        if '"raw_ip"' in code:
            blocked = sprite["policy"] == DENY_ALL and not self.bad_network
            return {
                "https": {
                    "outcome": "dns_refused_or_unavailable" if blocked else "connected"
                },
                "raw_ip": {
                    "outcome": "connection_refused_or_unavailable"
                    if blocked
                    else "connected"
                },
            }
        if args[0] == "isolation":
            return {"memory_connectors_accessible": self.unsafe_memory}
        return {
            "match": self.box_match,
            "box_ok": self.box_match == "connected",
            "http_status": 200,
        }


class GateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def run_fake(self, fake):
        with patch("lgm.platform_gate.Sprites", return_value=fake):
            return run_gate(
                {"SPRITES_TOKEN": "private-test-token"}, live=True, root=self.root
            )

    def test_missing_token_never_contacts_platform(self):
        with patch("lgm.platform_gate.Sprites") as constructor:
            receipt, code = run_gate({}, live=True, root=self.root)
        constructor.assert_not_called()
        self.assertEqual(code, 2)
        self.assertEqual(receipt.data["evidence_kind"], "preflight_only")
        self.assertEqual(receipt.data["cleanup"], "not_needed")
        self.assertEqual(receipt.data["operations"], [])

    def test_live_opt_in_is_required(self):
        with patch("lgm.platform_gate.Sprites") as constructor:
            receipt, code = run_gate(
                {"SPRITES_TOKEN": "private-test-token"}, root=self.root
            )
        constructor.assert_not_called()
        self.assertEqual(code, 2)
        self.assertEqual(receipt.data["blocker"], "live_flag_required")
        self.assertNotIn("private-test-token", receipt.path.read_text())

    def test_full_sequence_deletes_lab_before_workbench(self):
        fake = FakePlatform()
        receipt, code = self.run_fake(fake)
        self.assertEqual(code, 0)
        self.assertEqual(set(receipt.data["checks"]), set(CHECKS))
        self.assertTrue(
            all(value == "passed" for value in receipt.data["checks"].values())
        )
        self.assertEqual(fake.sprites, {})
        deletes = [path for method, path, _ in fake.calls if method == "DELETE"]
        self.assertIn("lgm-lab-", deletes[0])
        self.assertIn("lgm-workbench-", deletes[1])
        self.assertNotIn("private-test-token", receipt.path.read_text())

    def test_missing_box_still_collects_sprite_evidence(self):
        fake = FakePlatform()
        fake.box_match = "available"
        receipt, code = self.run_fake(fake)
        self.assertEqual(code, 2)
        self.assertEqual(receipt.data["checks"]["box_controller"], "blocked")
        self.assertEqual(receipt.data["checks"]["checkpoint_fork"], "passed")
        self.assertEqual(fake.sprites, {})

    def test_gate_never_publishes_a_pass_before_cleanup_finishes(self):
        fake = FakePlatform()
        request = fake.request
        observed = []

        def inspect_status(method, path, payload=None):
            for receipt_path in self.root.glob("*/receipt.json"):
                observed.append(json.loads(receipt_path.read_text())["status"])
            return request(method, path, payload)

        fake.request = inspect_status
        receipt, code = self.run_fake(fake)
        self.assertEqual(code, 0)
        self.assertTrue(observed)
        self.assertEqual(set(observed), {"incomplete"})
        self.assertEqual(receipt.data["status"], "passed")

    def test_guest_connector_access_prevents_pass_and_cleans_up(self):
        fake = FakePlatform()
        fake.unsafe_memory = True
        receipt, code = self.run_fake(fake)
        self.assertEqual(code, 1)
        self.assertEqual(
            receipt.data["error"], "memory_connector_isolation_not_confirmed"
        )
        self.assertFalse(any(path.endswith("/fork") for _, path, _ in fake.calls))
        self.assertEqual(fake.sprites, {})

    def test_connected_lab_network_never_passes_as_blocked(self):
        fake = FakePlatform()
        fake.bad_network = True
        receipt, code = self.run_fake(fake)
        self.assertEqual(code, 1)
        self.assertEqual(receipt.data["checks"]["lab_network"], "failed")
        self.assertEqual(fake.sprites, {})

    def test_create_timeout_still_cleans_created_resource(self):
        fake = FakePlatform()
        fake.fail_create = True
        receipt, code = self.run_fake(fake)
        self.assertEqual(code, 1)
        self.assertEqual(receipt.data["cleanup"], "passed")
        self.assertEqual(fake.sprites, {})

    def test_cleanup_waits_for_asynchronous_deletion(self):
        fake = FakePlatform()
        fake.linger_reads = 2
        with patch("lgm.platform_gate.time.sleep"):
            receipt, code = self.run_fake(fake)
        self.assertEqual(code, 0)
        self.assertEqual(receipt.data["cleanup"], "passed")

    def test_cleanup_fails_when_deletion_never_shows(self):
        fake = FakePlatform()
        fake.linger_reads = 99
        with patch("lgm.platform_gate.time.sleep"):
            receipt, code = self.run_fake(fake)
        self.assertEqual(code, 1)
        self.assertEqual(receipt.data["cleanup"], "failed")

    def test_cleanup_failure_never_marks_gate_passed(self):
        fake = FakePlatform()
        fake.fail_delete = True
        receipt, code = self.run_fake(fake)
        self.assertEqual(code, 1)
        self.assertEqual(receipt.data["status"], "incomplete")
        self.assertEqual(receipt.data["cleanup"], "failed")
        self.assertTrue(fake.sprites)
        fake.fail_delete = False
        with patch("lgm.platform_gate.Sprites", return_value=fake):
            retried, retry_code = cleanup_receipt(
                receipt.path, {"SPRITES_TOKEN": "test"}
            )
        self.assertEqual(retry_code, 0)
        self.assertEqual(retried.data["status"], "incomplete")
        self.assertEqual(fake.sprites, {})

    def test_cleanup_refuses_resource_without_ownership_label(self):
        receipt = Receipt(self.root)
        fake = FakePlatform()
        gate = Gate(fake, receipt)
        fake.sprites[gate.workbench] = {
            "name": gate.workbench,
            "labels": ["someone-else"],
        }
        receipt.data["resources"] = [
            {
                "name": gate.workbench,
                "ownership_label": gate.label,
                "status": "creation_intent",
            }
        ]
        self.assertFalse(gate.cleanup())
        self.assertFalse(any(method == "DELETE" for method, _, _ in fake.calls))

    def test_resume_cleanup_rejects_foreign_name_before_network(self):
        receipt = Receipt(self.root)
        receipt.data["resources"] = [{"name": "production", "ownership_label": "wrong"}]
        receipt.save()
        fake = FakePlatform()
        with patch("lgm.platform_gate.Sprites", return_value=fake):
            with self.assertRaisesRegex(PlatformError, "invalid_resource_intent"):
                cleanup_receipt(receipt.path, {"SPRITES_TOKEN": "test"})
        self.assertEqual(fake.calls, [])


class StreamTests(unittest.TestCase):
    def test_http_200_stream_error_is_a_failure(self):
        raw = b'{"type":"info","data":"started"}\n{"type":"error","error":"secret server text"}\n'
        with self.assertRaisesRegex(PlatformError, "stream_error"):
            decode_response(raw, "application/x-ndjson")

    def test_empty_exec_argument_is_refused_before_the_call(self):
        client = Sprites("test")
        with patch.object(client, "request") as request:
            with self.assertRaisesRegex(ValueError, "Empty exec argument"):
                client.exec_python("test", "code", "box", "")
        request.assert_not_called()

    def test_truncated_ndjson_is_rejected(self):
        with self.assertRaisesRegex(PlatformError, "invalid_response"):
            decode_response(b'{"type":"fork"', "application/x-ndjson")

    def test_missing_exec_final_is_not_success(self):
        client = Sprites("private-test-token")
        with patch.object(
            client, "request", return_value=Response(200, [{"type": "exec_status"}])
        ):
            with self.assertRaisesRegex(PlatformError, "incomplete_exec_stream"):
                client.exec_python("test", "code")

    def test_failed_command_is_not_a_network_block(self):
        client = Sprites("test")
        result = [{"type": "exec", "exit_status": 127, "stderr": "missing python"}]
        with patch.object(client, "request", return_value=Response(200, result)):
            with self.assertRaisesRegex(PlatformError, "probe_command_failed"):
                client.exec_python("test", "code")

    def test_truncated_exec_result_is_rejected(self):
        client = Sprites("test")
        result = [{"type": "exec", "exit_status": 0, "stdout": "{}", "truncated": True}]
        with patch.object(client, "request", return_value=Response(200, result)):
            with self.assertRaisesRegex(PlatformError, "unusable_exec_output"):
                client.exec_python("test", "code")

    def test_successful_exec_uses_json_final_and_keeps_token_out_of_guest(self):
        client = Sprites("private-test-token")
        result = [{"type": "exec", "exit_status": 0, "stdout": '{"ok": true}'}]
        with patch.object(
            client, "request", return_value=Response(200, result)
        ) as request:
            self.assertEqual(client.exec_python("test", "code", "arg"), {"ok": True})
        self.assertNotIn("private-test-token", json.dumps(request.call_args.args))


if __name__ == "__main__":
    unittest.main()
