"""HTTP access control, controller memory, model loop, and connector boundaries."""

import base64
import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from lgm import fixture
from lgm.agent import Runner
from lgm.app import Application
from lgm.common import LGMError
from lgm.integrations import (
    BoxMemory,
    ConnectorError,
    Gateway,
    GatewaySprites,
    PineconeMemory,
    Retrieval,
)
from lgm.memory import LocalMemory, MemoryManager
from lgm.server import IncidentServer
from lgm.sprites import PlatformError
from lgm.store import Store


def record():
    return {
        "schema": 1,
        "id": "incident-sample",
        "status": "applied",
        "summary": "Missing shared executable broke the weekly report",
        "environment": {"backend": "local-simulation"},
        "repair": {"op": "restore_file"},
        "guard": {
            "id": "guard-sample",
            "incident_id": "incident-sample",
            "project": "Project B",
            "resource": ".local/bin/helper",
            "status": "active",
        },
    }


class MemoryTests(unittest.TestCase):
    def test_failed_refresh_retains_guards_and_marks_them_stale(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            authority = LocalMemory(root / "memory")
            authority.put(record())
            memory = MemoryManager(Store(root / "controller"), authority)
            state = memory.refresh()
            self.assertFalse(state["stale"])
            with patch.object(authority, "list", side_effect=OSError("offline")):
                stale = memory.refresh()
            self.assertTrue(stale["stale"])
            self.assertEqual(stale["guards"], state["guards"])
            authority.disable("incident-sample")
            self.assertEqual(memory.cached()["guards"][0]["status"], "active")
            self.assertEqual(memory.refresh()["guards"][0]["status"], "disabled")

    def test_deleted_authoritative_record_disappears_after_refresh(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            authority = LocalMemory(root / "memory")
            authority.put(record())
            memory = MemoryManager(Store(root / "controller"), authority)
            memory.refresh()
            (root / "memory/incident-sample.json").unlink()
            self.assertEqual(memory.refresh()["guards"], [])

    def test_keyword_benchmark_does_not_invent_semantic_results(self):
        authority = Mock()
        authority.list.return_value = [record()]
        authority.get.return_value = record()
        result = Retrieval(authority).benchmark(
            [{"query": "missing executable", "expected": ["incident-sample"]}]
        )
        self.assertTrue(result["cases"][0]["keyword_hit"])
        self.assertIsNone(result["cases"][0]["semantic_hit"])
        self.assertFalse(result["semantic_configured"])

    def test_pinecone_uses_connector_index_name_paths(self):
        gateway = Mock()
        gateway.json.return_value = {
            "result": {"hits": [{"_id": "incident-sample", "_score": 0.4, "fields": {}}]}
        }
        memory = PineconeMemory(gateway, "conn", "lgm-incidents", "lgm")
        self.assertEqual(memory.search("gone")[0]["id"], "incident-sample")
        query, _, _, path = gateway.json.call_args.args[:4]
        self.assertEqual(query, "pinecone")
        self.assertEqual(path, "/indexes/lgm-incidents/records/namespaces/lgm/search")
        with self.assertRaises(LGMError):
            PineconeMemory(gateway, "conn", "host.svc.pinecone.io/x")
        result = Retrieval(Mock(list=Mock(return_value=[record()]), get=Mock(return_value=record())), memory).benchmark(
            [{"query": "gone", "expected": ["incident-sample"]}]
        )
        self.assertEqual(result["totals"]["semantic_top1"], 1)
        self.assertEqual(result["totals"]["keyword_top1"], 0)


class ModelTests(unittest.TestCase):
    def test_fake_model_actions_are_serialized_and_cannot_grant_an_override(self):
        with tempfile.TemporaryDirectory() as directory:
            app = Application(Path(directory))
            run = app.seed_sample(False)
            app.backend.supports_agent = (
                True  # Test double, not the product local mode.
            )
            responses = [
                {
                    "stop_reason": "tool_use",
                    "content": [
                        {
                            "type": "tool_use",
                            "id": "t1",
                            "name": "write_file",
                            "input": {
                                "path": "project-a/app.py",
                                "content": fixture.A_V2,
                            },
                        },
                        {
                            "type": "tool_use",
                            "id": "t2",
                            "name": "execute",
                            "input": {
                                "command": "rm .local/bin/lgm-report",
                                "override": True,
                            },
                        },
                    ],
                },
                {
                    "stop_reason": "end_turn",
                    "content": [{"type": "text", "text": "Upgrade complete"}],
                },
            ]
            model = Mock()
            model.message.side_effect = responses
            result = Runner(app.controller, model).run(run["id"], "Add decimal support")
            self.assertEqual(result["phase"], "healthy")
            self.assertEqual(len(result["actions"]), 1)
            self.assertTrue(app.backend.read(run["machine"], ".local/bin/lgm-report"))
            results = model.message.call_args_list[1].args[0][-2]["content"]
            self.assertTrue(any(block.get("is_error") for block in results))

    def test_product_local_mode_rejects_real_agent_execution(self):
        with tempfile.TemporaryDirectory() as directory:
            app = Application(Path(directory))
            run = app.seed_sample(False)
            with self.assertRaisesRegex(LGMError, "only in the isolated Sprite"):
                Runner(app.controller, Mock()).run(run["id"], "Do work")


class ConnectorTests(unittest.TestCase):
    def test_credentials_are_rejected_before_a_controller_exec(self):
        sprites = Mock()
        gateway = Gateway(sprites, "lgm-controller-test")
        with self.assertRaises(LGMError):
            gateway.request(
                "box",
                "conn-box",
                "GET",
                "/2.0/users/me",
                headers={"Authorization": "Bearer fake-test-secret"},
            )
        sprites.exec_python.assert_not_called()

    def test_controller_request_contains_no_organization_token(self):
        sprites = Mock()
        sprites.exec_python.return_value = {
            "status": 200,
            "body": base64.b64encode(b"{}").decode(),
            "content_type": "application/json",
        }
        gateway = Gateway(sprites, "lgm-controller-test")
        gateway.json("box", "conn-box", "GET", "/2.0/users/me")
        args = sprites.exec_python.call_args.args
        request = json.loads(base64.b64decode("".join(args[2:])))
        self.assertEqual(request["connection_id"], "conn-box")
        self.assertEqual(request["headers"], {"Content-Type": "application/json"})
        self.assertNotIn("Authorization", json.dumps(request))

    def test_box_uploads_use_the_same_connection_and_upload_routes(self):
        gateway = Mock()
        gateway.request.return_value = {"body": b'{"entries":[{"id":"42"}]}'}
        box = BoxMemory(gateway, "conn-box", "7")
        self.assertEqual(box.upload(record()), "42")
        query, connection, method, path, body, headers = gateway.request.call_args.args
        self.assertEqual((query, connection, method), ("box", "conn-box", "POST"))
        self.assertEqual(path, "/upload/files/content")
        self.assertLess(body.index(b'name="attributes"'), body.index(b'name="file"'))
        self.assertIn(b'"parent": {"id": "7"}', body)
        self.assertNotIn("If-Match", headers)
        box.upload(record(), {"id": "42", "etag": "3"})
        path, body, headers = gateway.request.call_args.args[3:]
        self.assertEqual(path, "/upload/files/42/content")
        self.assertEqual(headers["If-Match"], "3")
        self.assertNotIn(b"parent", body)
        with self.assertRaises(LGMError):
            box.upload(record(), {"id": "../42"})

    def test_control_gateway_preserves_404_for_safe_cleanup(self):
        gateway = Mock()
        gateway.request.side_effect = ConnectorError("not found", 404)
        with self.assertRaises(PlatformError) as context:
            GatewaySprites(gateway, "control").request("GET", "/sprites/missing")
        self.assertEqual(context.exception.status, 404)

    def test_control_gateway_decodes_http_200_stream_errors(self):
        gateway = Mock()
        gateway.request.return_value = {
            "status": 200,
            "body": b'{"type":"error","error":"failed"}\n',
            "content_type": "application/x-ndjson",
        }
        with self.assertRaises(PlatformError):
            GatewaySprites(gateway, "control").request("POST", "/sprites/lab/fork", {})


class HttpTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.app = Application(Path(self.temp.name))
        self.server = IncidentServer(("127.0.0.1", 0), self.app)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.temp.cleanup()

    def request(self, method, path, payload=None, headers=None):
        connection = http.client.HTTPConnection(
            "127.0.0.1", self.server.server_port, timeout=5
        )
        connection.request(
            method, path, json.dumps(payload) if payload else None, headers or {}
        )
        response = connection.getresponse()
        code, data = response.status, response.read()
        connection.close()
        return code, data

    def test_private_data_needs_token_and_rebinding_hosts_are_rejected(self):
        self.assertEqual(self.request("GET", "/api/state")[0], 401)
        headers = {"Authorization": "Bearer " + self.server.token}
        self.assertEqual(self.request("GET", "/api/state", headers=headers)[0], 200)
        headers["Host"] = "evil.example"
        self.assertEqual(self.request("GET", "/api/session", headers=headers)[0], 403)

    def test_cross_origin_post_is_rejected_even_with_valid_token(self):
        headers = {
            "Authorization": "Bearer " + self.server.token,
            "Origin": "https://evil.example",
        }
        self.assertEqual(
            self.request("POST", "/api/jobs", {"operation": "refresh"}, headers)[0], 403
        )

    def test_public_binding_requires_explicit_https_and_access_token(self):
        with self.assertRaises(LGMError):
            IncidentServer(("0.0.0.0", 0), self.app)


if __name__ == "__main__":
    unittest.main()
