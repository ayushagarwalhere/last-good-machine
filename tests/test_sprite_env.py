"""SpriteEnv (sprite-env on the controller, no token) and SpriteEnvBackend (kept bench, forked labs).

The fake below models only what probes v4, v5 and v5b showed (examples/connector-probes/):
exec --no-stream prints one exec event and exits 0 even when the command fails; a refused call
exits non-zero with `bridge request failed status=NNN body={...}`; a Sprite can read but not
change its network policy; forks copy the source checkpoint's files and the source's policy.
"""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from lgm.cloud import SpriteEnvBackend
from lgm.common import LGMError
from lgm.platform_gate import DENY_ALL
from lgm.sprites import Blocked, PlatformError, SpriteEnv
from lgm.store import Store

CONTROLLER = "lgm-controller-main"
BENCH = "lgm-bench"
ISOLATED = {
    "memory_connectors_accessible": False,
    "accessible_connector_count": 0,
    "accessible_providers": [],
}
BLOCKED = {
    "https": {"outcome": "dns_refused_or_unavailable"},
    "raw_ip": {"outcome": "connection_refused_or_unavailable"},
}


def bridge(status, code):
    body = json.dumps({"error": {"code": code, "message": "x"}})
    return f"sprite-env: bridge request failed status={status} body={body}"


class FakeSpriteEnv:
    """subprocess.run stand-in for the sprite-env binary, plus the socket fork route."""

    def __init__(self):
        self.sprites = {
            CONTROLLER: {"policy": {"rules": []}},
            BENCH: {"policy": DENY_ALL},
        }
        self.checkpoints = {}  # (sprite, id) -> True
        self.calls = []
        self.forks = []
        self.fail_exec = set()

    def done(self, code, out="", err=""):
        return subprocess.CompletedProcess([], code, out, err)

    def __call__(self, argv, capture_output, text, timeout):
        assert argv[0] == "sprite-env" and capture_output and text and timeout > 0
        args = argv[1:]
        self.calls.append(args)
        if args == ["info"]:
            return self.done(0, json.dumps({"name": CONTROLLER}))
        if args[:1] == ["keep-awake"]:
            return self.done(0, "keep-awake held for 15m0s\n")
        op, name = args[1], args[2]
        if name not in self.sprites:
            return self.done(1, err=bridge(404, "sprite_not_found"))
        if op == "exec":
            inner = args[args.index("--") + 1 :]
            return self.done(0, json.dumps(self.run_inside(name, inner)))
        if op == "checkpoint":
            self.checkpoints[(name, args[3])] = True
            return self.done(
                0, json.dumps({"id": f"cp:vol:{args[3]}", "type": "checkpoint"})
            )
        if op == "restore":
            if (name, args[3]) not in self.checkpoints:
                return self.done(1, err=bridge(404, "checkpoint_not_found"))
            return self.done(0, json.dumps({"type": "restore"}))
        if op == "destroy":
            del self.sprites[name]
            return self.done(0, json.dumps({"name": name, "status": "deleting"}))
        raise AssertionError(args)

    def run_inside(self, name, inner):
        event = {"type": "exec", "exit_status": 0, "stderr": "", "truncated": False}
        if name in self.fail_exec:
            return {**event, "exit_status": 1, "stdout": ""}
        if inner[:3] == ["sprite-env", "policy", "network"]:
            if inner[3] == "get":
                return {**event, "stdout": json.dumps(self.sprites[name]["policy"])}
            if inner[3] == "audit":
                lines = [
                    {"type": "egress", "decision": "deny", "authority": "example.org"},
                    {"type": "egress_audit_status", "status": "complete"},
                ]
                return {**event, "stdout": "\n".join(json.dumps(x) for x in lines)}
        if inner == ["true"]:
            return {**event, "stdout": ""}
        if inner[:2] == ["python3", "-c"]:
            code, rest = inner[2], inner[3:]
            if rest == ["isolation"]:
                out = ISOLATED
            elif "example.org" in code:
                out = BLOCKED
            else:
                out = {}
            return {**event, "stdout": json.dumps(out)}
        raise AssertionError(inner)

    def control(self, sprite, action, body):
        assert action == "fork"
        if sprite == CONTROLLER:
            raise AssertionError("fork of the controller reached the platform")
        if (sprite, body["checkpoint_id"]) not in self.checkpoints:
            raise PlatformError("http_error", 404, "checkpoint_not_found")
        self.forks.append((sprite, body["checkpoint_id"], body["new_sprite_name"]))
        self.sprites[body["new_sprite_name"]] = {
            "policy": self.sprites[sprite]["policy"]
        }
        return {"name": body["new_sprite_name"], "fork_depth": 1, "status": "stopped"}


def client(fake):
    api = SpriteEnv(run=fake, path="/nonexistent.sock")
    api.control = fake.control
    return api


class SpriteEnvClientTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeSpriteEnv()
        self.api = client(self.fake)

    def test_exec_python_reads_exit_status_not_the_cli_exit_code(self):
        self.assertEqual(self.api.exec_python(BENCH, "print('{}')"), {})
        self.fake.fail_exec.add(BENCH)
        with self.assertRaises(PlatformError) as caught:
            self.api.exec_python(BENCH, "print('{}')")
        self.assertEqual(caught.exception.code, "probe_command_failed")

    def test_exec_argv_carries_limits_and_no_token(self):
        self.api.exec_python(BENCH, "print('{}')", "a", timeout_ms=5000)
        argv = self.fake.calls[-1]
        self.assertEqual(argv[:4], ["sprite", "exec", BENCH, "--no-stream"])
        self.assertIn("--max-output-bytes", argv)
        self.assertEqual(argv[argv.index("--timeout-ms") + 1], "5000")
        self.assertNotIn("token", " ".join(argv).lower())

    def test_refused_call_becomes_blocked_with_only_the_machine_code(self):
        with self.assertRaises(PlatformError) as caught:
            self.api.request("POST", "/sprites/nope/checkpoints/cp1/restore", {})
        self.assertEqual(
            (caught.exception.status, caught.exception.reason),
            (404, "sprite_not_found"),
        )
        self.fake.sprites["nope"] = {"policy": DENY_ALL}
        with self.assertRaises(PlatformError) as caught:
            self.api.request("POST", "/sprites/nope/checkpoints/cp1/restore", {})
        self.assertEqual(caught.exception.reason, "checkpoint_not_found")
        self.assertNotIn("message", str(caught.exception))

    def test_controller_never_targets_itself(self):
        for method, path, body in [
            (
                "POST",
                f"/sprites/{CONTROLLER}/fork",
                {"id": "c", "new_sprite_name": "x"},
            ),
            ("POST", f"/sprites/{CONTROLLER}/checkpoints/c/restore", {}),
            ("DELETE", f"/sprites/{CONTROLLER}", None),
            ("POST", f"/sprites/{CONTROLLER}/checkpoint", {"id": "c"}),
            ("POST", f"/sprites/{CONTROLLER}/exec", {"argv": ["true"]}),
        ]:
            before = len(self.fake.calls)
            with self.assertRaises(PlatformError) as caught:
                self.api.request(method, path, body)
            self.assertEqual(caught.exception.code, "self_target_refused")
            # Only the one-time `info` lookup may run; nothing reaches the platform.
            self.assertTrue(all(c == ["info"] for c in self.fake.calls[before:]))
        self.assertEqual(self.fake.forks, [])

    def test_policy_is_read_inside_and_never_written(self):
        body = self.api.request("GET", f"/sprites/{BENCH}/policy/network").body
        self.assertEqual(body, DENY_ALL)
        with self.assertRaises(Blocked) as caught:
            self.api.request("POST", f"/sprites/{BENCH}/policy/network", DENY_ALL)
        self.assertEqual(caught.exception.reason, "network_policy_read_only")

    def test_checkpoint_is_confirmed_only_by_the_platform_answer(self):
        with self.assertRaises(PlatformError):
            self.api.request("GET", f"/sprites/{BENCH}/checkpoints/cp1")
        self.api.request("POST", f"/sprites/{BENCH}/checkpoint", {"id": "cp1"})
        self.assertEqual(
            self.api.request("GET", f"/sprites/{BENCH}/checkpoints/cp1").body,
            {"id": "cp1"},
        )

    def test_keep_awake_is_for_the_controller_only(self):
        self.api.request("POST", f"/sprites/{CONTROLLER}/keep-awake", {})
        self.assertEqual(self.fake.calls[-1], ["keep-awake", "--for", "15m"])
        self.api.request("DELETE", f"/sprites/{CONTROLLER}/keep-awake")
        self.assertEqual(self.fake.calls[-1], ["keep-awake", "--release"])
        with self.assertRaises(PlatformError):
            self.api.request("POST", f"/sprites/{BENCH}/keep-awake", {})

    def test_audit_query_maps_to_flags(self):
        events = self.api.request(
            "GET", f"/sprites/{BENCH}/policy/network/audit?since_ms=5&until_ms=9"
        ).body
        self.assertEqual(events[-1]["status"], "complete")
        inner = self.fake.calls[-1][self.fake.calls[-1].index("--") + 1 :]
        self.assertEqual(inner[-4:], ["--since-ms", "5", "--until-ms", "9"])

    def test_timeout_and_missing_binary_are_transport_errors(self):
        def timeout(*a, **k):
            raise subprocess.TimeoutExpired("sprite-env", 1)

        def missing(*a, **k):
            raise FileNotFoundError("sprite-env")

        for run in (timeout, missing):
            with self.assertRaises(PlatformError) as caught:
                SpriteEnv(run=run).cli(["info"])
            self.assertEqual(caught.exception.code, "transport_error")


class SpriteEnvBackendTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name))
        self.fake = FakeSpriteEnv()
        self.backend = SpriteEnvBackend(
            self.store, ["project-a", "project-b"], client(self.fake)
        )
        self.backend.controller = CONTROLLER

    def test_a_night_needs_bench_init_first(self):
        with self.assertRaises(LGMError):
            self.backend.create()

    def test_bench_init_refuses_a_bench_without_deny_all(self):
        self.fake.sprites[BENCH]["policy"] = {"rules": []}
        with self.assertRaises(LGMError):
            self.backend.bench_init()

    def test_night_restores_the_bench_and_rebases(self):
        first = self.backend.bench_init()
        machine = self.backend.create()
        self.assertEqual(machine, BENCH)
        restores = [c for c in self.fake.calls if c[:2] == ["sprite", "restore"]]
        self.assertEqual(restores, [["sprite", "restore", BENCH, first]])
        base = self.store.get("cloud-bench", BENCH)
        self.assertEqual(base["previous"], first)
        self.assertNotEqual(base["base"], first)

    def test_lab_is_a_fork_with_inherited_deny_all_and_its_audit(self):
        self.backend.bench_init()
        self.backend.create()
        checkpoint = self.backend.checkpoint(BENCH, "after action 1")
        with self.backend.fork(checkpoint) as (lab, evidence):
            self.assertTrue(lab.startswith("lgm-lab-"))
            self.assertTrue(evidence["policy_inherited"])
            self.assertIn(lab, self.fake.sprites)
        self.assertNotIn(lab, self.fake.sprites)
        self.assertEqual(self.fake.forks[-1][:2], (BENCH, checkpoint))
        audit = evidence["egress_audit"]
        self.assertEqual(audit["read_from"], "inside-lab")
        self.assertTrue(audit["complete"])
        self.assertEqual(audit["denied"][0]["domain"], "example.org")
        self.assertEqual(self.store.get("cloud-resource", lab)["status"], "deleted")

    def test_lab_without_inherited_policy_is_refused_and_destroyed(self):
        self.backend.bench_init()
        checkpoint = self.backend.checkpoint(BENCH, "x")
        self.fake.sprites[BENCH]["policy"] = {"rules": []}  # changed after bench_init
        with self.assertRaises(PlatformError):
            with self.backend.fork(checkpoint):
                self.fail("lab code must not run")
        self.assertEqual([n for n in self.fake.sprites if n.startswith("lgm-lab-")], [])

    def test_only_labs_this_store_forked_are_ever_destroyed(self):
        before = len(self.fake.calls)
        self.backend.delete_owned(BENCH)  # kept: a no-op
        self.assertEqual(len(self.fake.calls), before)
        with self.assertRaises(LGMError):
            self.backend.delete_owned(CONTROLLER)
        self.fake.sprites["lgm-lab-stranger"] = {"policy": DENY_ALL}
        with self.assertRaises(LGMError):
            self.backend.delete_owned("lgm-lab-stranger")
        self.assertIn("lgm-lab-stranger", self.fake.sprites)
        self.assertIn(CONTROLLER, self.fake.sprites)

    def test_leaked_lab_is_swept_before_the_next_night(self):
        self.backend.bench_init()
        self.fake.sprites["lgm-lab-leaked"] = {"policy": DENY_ALL}
        self.store.put(
            "cloud-resource",
            "lgm-lab-leaked",
            {
                "name": "lgm-lab-leaked",
                "source": BENCH,
                "role": "lab",
                "status": "created",
            },
        )
        self.backend.create()
        self.assertNotIn("lgm-lab-leaked", self.fake.sprites)


class WiringTests(unittest.TestCase):
    def test_controller_uses_sprite_env_without_any_control_connector(self):
        from lgm.app import Application

        with tempfile.TemporaryDirectory() as tmp:
            app = Application(
                Path(tmp),
                {
                    "LGM_CONTROLLER_LOCAL": "1",
                    "LGM_BACKEND": "sprites",
                    "LGM_SPRITE_DRIVER": "sprite-env",
                    "LGM_CONTROLLER_SPRITE": CONTROLLER,
                    "LGM_BOX_CONNECTION_ID": "box-test",
                    "LGM_BOX_FOLDER_ID": "123",
                },
            )
            self.assertIsInstance(app.backend, SpriteEnvBackend)
            self.assertEqual(app.backend.driver, "controller-sprite")
            self.assertEqual(app.backend.controller, CONTROLLER)


if __name__ == "__main__":
    unittest.main()
