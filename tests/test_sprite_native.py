"""Sprite-native hardening against a fake Sprites API. NOT real platform receipts."""

import http.server
import io
import json
import socket
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from lgm import cloud
from lgm.cloud import SpriteBackend
from lgm.platform_gate import DENY_ALL
from lgm.sprites import (
    API_VERSION,
    PlatformError,
    SocketSprites,
    Sprites,
    UnixConnection,
    check_path,
    control_route,
    error_reason,
)
from lgm.store import Store

ISOLATED = {"memory_connectors_accessible": False, "accessible_connector_count": 0}
BLOCKED = {
    "https": {"outcome": "dns_refused_or_unavailable"},
    "raw_ip": {"outcome": "connection_refused_or_unavailable"},
}


def _r(body):
    return type("R", (), {"body": body, "status": 200})()


class FakeSprites:
    """Forks copy the source policy, as the 2026-12-01 openapi documents for fork_sprite."""

    def __init__(self, inherit=True):
        self.inherit = inherit
        self.sprites = {
            "bench": {
                "labels": ["lgm/owned/bench"],
                "status": "running",
                "policy": {"rules": []},
            }
        }
        self.calls = []
        self.fork_errors = []  # PlatformErrors raised by the next fork calls
        self.audit = []

    def request(self, method, path, payload=None):
        self.calls.append((method, path))
        parts = path.split("?")[0].split("/")
        name = parts[2] if len(parts) > 2 else None
        tail = "/".join(parts[3:])
        if method == "POST" and path == "/sprites":
            self.sprites[payload["name"]] = {
                "labels": payload["labels"],
                "status": "running",
                "policy": {"rules": []},
            }
            return _r({"backend": "sprites_2"})
        if name not in self.sprites:
            raise PlatformError("http_error", 404)
        sprite = self.sprites[name]
        if tail == "fork":
            if self.fork_errors:
                raise self.fork_errors.pop(0)
            self.sprites[payload["new_sprite_name"]] = {
                "labels": list(sprite["labels"]) + ["lgm/owned/" + name],
                "status": "running",
                "policy": sprite["policy"] if self.inherit else {"rules": []},
            }
            return _r([{"type": "info"}, {"type": "fork"}])
        if tail == "policy/network":
            if method == "POST":
                sprite["policy"] = payload
            return _r(sprite["policy"])
        if tail == "policy/network/audit":
            return _r(self.audit)
        if tail == "keep-awake":
            return _r({"keep_awake_until_ms": None})
        if tail.endswith("/restore"):
            if sprite["status"] != "running":
                raise AssertionError("restore on a sleeping Sprite")
            return _r([{"type": "complete"}])
        if tail == "" and method == "GET":
            return _r(sprite)
        if tail == "" and method == "DELETE":
            del self.sprites[name]
            return _r(None)
        raise AssertionError(path)

    def exec_python(self, name, code, *args, **kw):
        self.calls.append(("EXEC", name))
        self.sprites[name]["status"] = "running"
        if args == ("isolation",):
            return ISOLATED
        if "urlopen" in code:
            return BLOCKED
        return {}


def backend(api):
    root = Path(tempfile.mkdtemp())
    receipt = root / "receipt.json"
    receipt.write_text(
        json.dumps(
            {
                "status": "passed",
                "cleanup": "passed",
                "api_version": API_VERSION,
                "checks": {"a": "passed"},
            }
        )
    )
    b = SpriteBackend(Store(root / "store"), "t", receipt, ["project-a"], api=api)
    b.store.put("cloud-checkpoint", "checkpoint-1", {"machine": "bench"})
    return b


class DenyAllTests(unittest.TestCase):
    def test_workbench_gets_deny_all_before_any_code_runs(self):
        api = FakeSprites()
        machine = backend(api).create()
        self.assertEqual(api.sprites[machine]["policy"], DENY_ALL)
        post = api.calls.index(("POST", f"/sprites/{machine}/policy/network"))
        self.assertLess(post, api.calls.index(("EXEC", machine)))

    def test_lab_inherits_policy_so_no_per_lab_post(self):
        api = FakeSprites()
        api.sprites["bench"]["policy"] = DENY_ALL
        with backend(api).fork("checkpoint-1") as (lab, evidence):
            self.assertTrue(evidence["policy_inherited"])
            self.assertNotIn(("POST", f"/sprites/{lab}/policy/network"), api.calls)
        self.assertNotIn(lab, api.sprites)

    def test_uninherited_policy_falls_back_to_per_lab_post(self):
        api = FakeSprites(inherit=False)
        with backend(api).fork("checkpoint-1") as (lab, evidence):
            self.assertFalse(evidence["policy_inherited"])
            self.assertEqual(api.sprites[lab]["policy"], DENY_ALL)
            post = api.calls.index(("POST", f"/sprites/{lab}/policy/network"))
            self.assertLess(post, api.calls.index(("EXEC", lab)))


class ForkPacingTests(unittest.TestCase):
    def test_busy_source_is_retried_with_backoff(self):
        api = FakeSprites()
        api.fork_errors = [
            PlatformError("http_error", 409, "fork_source_busy"),
            PlatformError("http_error", 429),
        ]
        with patch.object(cloud.time, "sleep") as sleep:
            with backend(api).fork("checkpoint-1") as (lab, _):
                self.assertIn(lab, api.sprites)
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [2.0, 4.0])

    def test_other_conflicts_are_not_retried(self):
        api = FakeSprites()
        api.fork_errors = [PlatformError("http_error", 409, "name_being_deleted")]
        with (
            self.assertRaises(PlatformError),
            patch.object(cloud.time, "sleep") as sleep,
        ):
            with backend(api).fork("checkpoint-1"):
                pass
        sleep.assert_not_called()

    def test_thirty_forks_per_minute_per_source(self):
        api = FakeSprites()
        api.sprites["other"] = dict(api.sprites["bench"])
        b = backend(api)
        clock = [1000.0]
        waits = []

        def sleep(seconds):
            waits.append(seconds)
            clock[0] += seconds

        with (
            patch.object(cloud.time, "monotonic", lambda: clock[0]),
            patch.object(cloud.time, "sleep", sleep),
        ):
            for i in range(31):
                b.fork_call("bench", "checkpoint-1", f"lab-{i}")
            b.fork_call("other", "checkpoint-1", "lab-other")
        self.assertEqual(waits, [60.0])


class AuditTests(unittest.TestCase):
    def test_denied_attempts_are_kept_as_run_evidence(self):
        api = FakeSprites()
        api.audit = [
            {
                "type": "egress",
                "at_ms": 1798662000000,
                "authority": "example.org:443",
                "decision": "deny",
            },
            {
                "type": "egress",
                "at_ms": 1798662001000,
                "authority": "pypi.org:443",
                "decision": "allow",
            },
            {"type": "egress", "at_ms": 1798662002000, "data": "not json"},
            {
                "type": "egress_audit_status",
                "status": "complete",
                "since_ms": 1,
                "until_ms": 2,
            },
        ]
        b = backend(api)
        result = b.egress_audit("bench", 1798661000000, run_id="run-1")
        self.assertTrue(result["complete"])
        self.assertEqual(result["covered_until_ms"], 2)
        self.assertEqual(
            result["denied"],
            [
                {
                    "time": "2026-12-31T01:50:00+05:30",
                    "domain": "example.org:443",
                    "action": "deny",
                }
            ],
        )
        self.assertIn(
            ("GET", "/sprites/bench/policy/network/audit?since_ms=1798661000000"),
            api.calls,
        )
        self.assertEqual(b.store.events("run-1")[0]["kind"], "egress-audit")

    def test_deny_without_timestamp_is_kept(self):
        api = FakeSprites()
        api.audit = [
            {"type": "egress", "authority": "example.org:443", "decision": "deny"}
        ]
        denied = backend(api).egress_audit("bench", 0)["denied"]
        self.assertEqual(
            denied, [{"time": None, "domain": "example.org:443", "action": "deny"}]
        )

    def test_incomplete_range_is_flagged(self):
        result = backend(FakeSprites()).egress_audit("bench", 0)
        self.assertFalse(result["complete"])
        self.assertIsNone(result["covered_until_ms"])


class AwakeAndRestoreTests(unittest.TestCase):
    def test_lease_is_released_even_when_work_fails(self):
        api = FakeSprites()
        b = backend(api)
        with self.assertRaises(RuntimeError):
            with b.awake("bench"), b.awake("bench"):
                raise RuntimeError
        lease = [c for c in api.calls if c[1] == "/sprites/bench/keep-awake"]
        self.assertEqual(
            lease,
            [
                ("POST", "/sprites/bench/keep-awake"),
                ("DELETE", "/sprites/bench/keep-awake"),
            ],
        )

    def test_lease_failure_is_recorded_not_fatal(self):
        b = backend(FakeSprites())
        with b.awake("missing"):
            pass
        self.assertEqual(b.lease_errors, [{"machine": "missing", "status": 404}] * 2)

    def test_controller_is_held_awake_during_lab_work(self):
        api = FakeSprites()
        api.sprites["ctl"] = {
            "labels": [],
            "status": "running",
            "policy": {"rules": []},
        }
        b = backend(api)
        b.controller = "ctl"
        with b.fork("checkpoint-1"):
            self.assertIn(("POST", "/sprites/ctl/keep-awake"), api.calls)
        self.assertEqual(api.calls[-1], ("DELETE", "/sprites/ctl/keep-awake"))

    def test_sleeping_sprite_is_woken_before_restore(self):
        api = FakeSprites()
        api.sprites["bench"]["status"] = "suspended"
        backend(api).restore("bench", "checkpoint-1")
        exec_at = api.calls.index(("EXEC", "bench"))
        restore_at = api.calls.index(
            ("POST", "/sprites/bench/checkpoints/checkpoint-1/restore")
        )
        self.assertLess(exec_at, restore_at)

    def test_running_sprite_is_not_execed(self):
        api = FakeSprites()
        backend(api).restore("bench", "checkpoint-1")
        self.assertNotIn(("EXEC", "bench"), api.calls)


class ClientTests(unittest.TestCase):
    def test_path_allowlist(self):
        for ok in [
            "/sprites",
            "/sprites/bench/fork",
            "/sprites/bench/policy/network/audit?since_ms=5&until_ms=9",
            "/sprites/bench/keep-awake",
            "/sprites/bench/checkpoints/checkpoint-1/restore",
        ]:
            check_path(ok)
        for bad in [
            "/tokens",
            "/sprites/../tokens",
            "/sprites/bench/control/destroy",
            "/sprites/bench/policy/network/audit?since_ms=x",
            "/sprites/bench?a=1#",
        ]:
            with self.assertRaises(ValueError, msg=bad):
                check_path(bad)

    def test_error_reason_keeps_only_machine_codes(self):
        self.assertEqual(
            error_reason(b'{"code":"fork_source_busy","error":"secret"}'),
            "fork_source_busy",
        )
        self.assertEqual(
            error_reason(b'{"error":{"code":"name_being_deleted"}}'),
            "name_being_deleted",
        )
        self.assertIsNone(error_reason(b'{"code":"Has Spaces /etc/passwd"}'))
        self.assertIsNone(error_reason(b"<html>"))

    def test_control_routes(self):
        self.assertEqual(
            control_route(
                "POST", "/sprites/b/fork", {"id": "c", "new_sprite_name": "l"}
            ),
            ("b", "fork", {"checkpoint_id": "c", "new_sprite_name": "l"}),
        )
        self.assertEqual(
            control_route("POST", "/sprites/b/checkpoints/c-1/restore", {}),
            ("b", "restore", {"checkpoint_id": "c-1"}),
        )
        self.assertEqual(
            control_route("DELETE", "/sprites/l", None), ("l", "destroy", {})
        )
        self.assertEqual(
            control_route("POST", "/sprites/b/checkpoint", {"id": "c", "comment": "x"}),
            ("b", "checkpoint", {"checkpoint_id": "c"}),
        )
        self.assertIsNone(control_route("GET", "/sprites/l", None))

    def test_stream_caps_and_errors(self):
        client = Sprites("t")
        body = b"".join(
            json.dumps({"type": "sprite", "n": i}).encode() + b"\n" for i in range(100)
        )
        with patch.object(client, "open", lambda *a: io.BytesIO(body)):
            events = list(
                client.stream("/sprites/bench/changefeed?timeout_ms=1", max_bytes=100)
            )
        self.assertTrue(0 < len(events) < 100)
        with patch.object(client, "open", lambda *a: io.BytesIO(body)):
            self.assertEqual(len(list(client.stream("/sprites/bench/changefeed"))), 100)
        with patch.object(client, "open", lambda *a: io.BytesIO(b'{"type":"error"}\n')):
            with self.assertRaises(PlatformError):
                list(client.stream("/sprites/bench/changefeed"))


class Handler(http.server.BaseHTTPRequestHandler):
    seen = []
    busy_once = False

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Handler.seen.append(
            (
                self.path,
                body,
                self.headers.get("Host"),
                self.headers.get("Authorization"),
            )
        )
        busy, Handler.busy_once = Handler.busy_once, False
        payload = b'{"code":"fork_source_busy","error":"x"}' if busy else b'{"ok":true}'
        self.send_response(409 if busy else 200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *a):
        pass


class SocketTransportTests(unittest.TestCase):
    """Real HTTP framing; only the unix-socket connect is redirected to loopback TCP."""

    def setUp(self):
        Handler.seen = []
        self.server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        port = self.server.server_address[1]

        def connect(conn):
            conn.sock = socket.create_connection(("127.0.0.1", port), conn.timeout)

        self.patcher = patch.object(UnixConnection, "connect", connect)
        self.patcher.start()

    def tearDown(self):
        self.patcher.stop()
        self.server.shutdown()
        self.server.server_close()

    def test_lifecycle_goes_to_control_route_without_token(self):
        fallback = FakeSprites()
        api = SocketSprites(fallback=fallback)
        Handler.busy_once = True
        with self.assertRaises(PlatformError) as caught:
            api.request(
                "POST", "/sprites/bench/fork", {"id": "c", "new_sprite_name": "lab"}
            )
        self.assertEqual(
            (caught.exception.status, caught.exception.reason),
            (409, "fork_source_busy"),
        )
        self.assertEqual(
            api.request(
                "POST", "/sprites/bench/fork", {"id": "c", "new_sprite_name": "lab"}
            ).body,
            {"ok": True},
        )
        self.assertEqual(
            Handler.seen[-1],
            (
                "/v1/sprites/bench/control/fork",
                {"checkpoint_id": "c", "new_sprite_name": "lab"},
                "sprite",
                None,
            ),
        )
        api.request(
            "GET", "/sprites/bench/policy/network"
        )  # non-lifecycle calls use the fallback
        self.assertEqual(fallback.calls, [("GET", "/sprites/bench/policy/network")])

    def test_unsupported_paths_never_reach_the_socket(self):
        with self.assertRaises(ValueError):
            SocketSprites().request("POST", "/tokens", {})
        self.assertEqual(Handler.seen, [])


if __name__ == "__main__":
    unittest.main()
