"""In-memory fake of the Sprites API (2026-12-01) with a seeded fault injector.

It models only what lgm/sprites.py and lgm/cloud.py rely on, NOT the real platform:
create, list, get, delete (async, slow-delete polls), checkpoint, fork (policy copied
from the source), restore, exec (non-streamed NDJSON events), network policy and its
audit, keep-awake and automations. It subclasses the real `Sprites` client, so
`exec_python` (argument split, compression, event parsing) runs for real on top.

Every error goes through the real `http_failure`, with a body that echoes the token and
a host path, so the tests can prove neither ever leaves an error or the journal.
"""

import base64
import hashlib
import json
import random
import re
import zlib
from contextlib import contextmanager

from lgm.platform_gate import DENY_ALL
from lgm.sprites import PlatformError, Response, Sprites, check_path, http_failure

TOKEN = (
    "sk-live-FAKE-6c1f0e9d2b7a4c3e"  # must never appear in an error, report or journal
)
SECRET_PATH = "/home/sprite/.config/lgm/secret.env"
HELPER = "project-b/helper.py"
PROGRAM = "project-b/report.py"
GOOD_STDOUT, BAD_STDOUT = "report:42", "report missing"
ISOLATED = {"memory_connectors_accessible": False, "accessible_connector_count": 0}
BLOCKED = {
    "https": {"outcome": "dns_refused_or_unavailable"},
    "raw_ip": {"outcome": "connection_refused_or_unavailable"},
}

ANY = "*"
EXEC_OPS = {
    "exec:check",
    "exec:perform",
    "exec:read",
    "exec:write",
    "exec:manifest",
    "exec:probe",
    "exec:isolation",
}
# fault -> the operations it can hit
APPLIES = {
    "busy": {"fork"},  # 409 fork_source_busy: no fork made, retry is safe
    "deleting": {"fork"},  # 409 name_being_deleted: not retryable
    "rate": ANY,  # 429
    "e500": ANY,
    "e502": ANY,
    "e503": ANY,
    "timeout": ANY,  # socket timeout before the server saw the call
    "reset_before": ANY,  # connection reset before the server applied the call
    "reset_after": ANY,  # applied, then the response was lost
    "kill_mid_fork": {"fork"},  # lab half-created (labelled), then the call dies
    "kill_unlabeled": {"fork"},  # lab half-created without labels yet, then a 502
    "fork_stream_cut": {"fork"},  # 200 but the stream ends before the fork event
    "no_inherit": {"fork"},  # lab born with an open policy
    "policy_ignored": {"policy_set"},  # 200 but the policy is not applied
    "slow_delete": {"delete"},  # still visible for N polls after DELETE
    "exec_exit": EXEC_OPS,  # the command exits non-zero
    "exec_bad_stream": EXEC_OPS,  # no final exec event
    "exec_truncated": EXEC_OPS,  # output truncated
    "probe_open": {"exec:probe"},  # egress probe reaches the internet
    "probe_leak": {"exec:isolation"},  # a memory connector is visible
    "flake_check": {"exec:check"},  # one odd-looking check failure (timeout)
}
HTTP = {
    "busy": (409, "fork_source_busy"),
    "deleting": (409, "name_being_deleted"),
    "rate": (429, "rate_limited"),
}
HTTP.update({f"e{s}": (s, "internal_error") for s in (500, 502, 503)})
# Faults LGM must ride through and still name the right culprit.
RECOVERABLE = ("busy", "no_inherit", "slow_delete", "flake_check")


class Faults:
    """Seeded fault schedule. `queue` forces faults per op in order; `rate` adds random ones.

    `cap` limits consecutive faults on one op; `limit` caps a fault kind per run.
    """

    def __init__(
        self,
        seed=0,
        rate=0.0,
        kinds=tuple(APPLIES),
        cap=None,
        limit=None,
        slow_polls=(1, 8),
    ):
        self.rng = random.Random(seed)
        self.rate, self.kinds, self.cap = rate, tuple(kinds), cap
        self.limit = dict(limit or {})
        self.slow_polls = slow_polls
        self.queue = {}  # op -> [fault or None, ...]
        self.streak = {}
        self.injected = []  # (op, fault, sprite)
        self.enabled = True

    def pick(self, op, name):
        if not self.enabled:
            return None
        if self.queue.get(op):
            fault = self.queue[op].pop(0)
        elif (
            self.rate
            and self.rng.random() < self.rate
            and (self.cap is None or self.streak.get(op, 0) < self.cap)
        ):
            options = [
                k
                for k in self.kinds
                if (APPLIES[k] == ANY or op in APPLIES[k]) and self.limit.get(k, 1) > 0
            ]
            fault = self.rng.choice(options) if options else None
        else:
            fault = None
        self.streak[op] = self.streak.get(op, 0) + 1 if fault else 0
        if fault:
            if fault in self.limit:
                self.limit[fault] -= 1
            self.injected.append((op, fault, name))
        return fault


def leaky_body(code):
    # What a careless upstream might echo back; LGM must keep only the machine code.
    message = f"Bearer {TOKEN} denied for {SECRET_PATH}"
    return json.dumps({"error": {"code": code, "message": message}}).encode()


def transport(cause):
    error = PlatformError("transport_error")
    error.__cause__ = cause
    return error


def classify(method, path):
    parts = path.split("?")[0].split("/")
    name = parts[2] if len(parts) > 2 else None
    tail = "/".join(parts[3:])
    if name is None:
        return ("create" if method == "POST" else "list"), None, ""
    if tail == "":
        return {"GET": "get", "DELETE": "delete"}[method], name, tail
    if tail == "policy/network":
        return ("policy_set" if method == "POST" else "policy_get"), name, tail
    if tail.startswith("checkpoints/") and tail.endswith("/restore"):
        return "restore", name, tail
    if tail.startswith("checkpoints"):
        return "checkpoint_get", name, tail
    return (
        {
            "fork": "fork",
            "checkpoint": "checkpoint",
            "exec": "exec",
            "keep-awake": "keep_awake",
            "policy/network/audit": "audit",
            "start": "start",
            "changefeed": "changefeed",
        }.get(tail, "automations" if tail.startswith("automations") else "unknown"),
        name,
        tail,
    )


def unpack(code):
    m = re.fullmatch(
        r"import base64,zlib;exec\(zlib\.decompress\(base64\.b64decode\('([A-Za-z0-9+/=]+)'\)\)\)",
        code,
    )
    return zlib.decompress(base64.b64decode(m[1])).decode() if m else code


def default_rule(files):
    """Project B's report needs the helper with its original contents."""
    if files.get(HELPER) == "ok":
        return 0, GOOD_STDOUT
    return 1, BAD_STDOUT


class FakeSprites(Sprites):
    def __init__(self, faults=None, rule=default_rule):
        super().__init__(TOKEN)
        self.faults = faults or Faults()
        self.rule = rule
        self.sprites = {}
        self.calls = []  # (method, path) as LGM sent them
        self.violations = []  # broken safety invariants seen by the platform
        self.restores = []  # (sprite, checkpoint)
        self.deletes = {}  # name -> DELETE attempts
        self.forks = {}  # new lab name -> fork POST attempts
        self.leases = {}  # name -> active keep-awake (bool)
        self.created = []  # every Sprite name the platform made
        self.protected = (
            set()
        )  # Sprites LGM must never delete or restore during the step
        self.audit_events = []
        self.automations = {}

    # -- helpers for tests --
    def add(self, name, labels=(), files=None, policy=None, status="running"):
        self.sprites[name] = {
            "name": name,
            "labels": list(labels),
            "status": status,
            "policy": policy if policy is not None else {"rules": []},
            "verified": False,
            "files": dict(files or {}),
            "checkpoints": {},
            "polls": None,
            "created_at_ms": 0,
        }
        self.created.append(name)
        return self.sprites[name]

    def alive(self, name):
        sprite = self.sprites.get(name)
        return sprite is not None and sprite["polls"] is None

    @contextmanager
    def quiet(self):
        """Run setup without faults."""
        was, self.faults.enabled = self.faults.enabled, False
        try:
            yield
        finally:
            self.faults.enabled = was

    def missing(self):
        return http_failure(404, leaky_body("not_found"))

    # -- the API --
    def request(self, method, path, payload=None):
        check_path(path)  # LGM must only ever send allowlisted paths
        self.calls.append((method, path))
        op, name, tail = classify(method, path)
        if op == "exec":
            op = "exec:" + self.exec_kind(payload)
        if op == "fork":  # attempts, counted whether or not the server got them
            self.forks[payload["new_sprite_name"]] = (
                self.forks.get(payload["new_sprite_name"], 0) + 1
            )
        if op == "delete":
            self.deletes[name] = self.deletes.get(name, 0) + 1
        fault = self.faults.pick(op, name)
        if fault in HTTP:
            raise http_failure(*HTTP[fault][:1], leaky_body(HTTP[fault][1]))
        if fault == "timeout":
            raise transport(
                TimeoutError(f"timed out reading {SECRET_PATH} with {TOKEN}")
            )
        if fault == "reset_before":
            raise transport(ConnectionResetError(f"reset by peer ({TOKEN})"))
        body = self.handle(method, op, name, tail, payload, fault)
        if fault == "reset_after":
            raise transport(ConnectionResetError(f"reset by peer ({TOKEN})"))
        return Response(200, body, "req-fake")

    def handle(self, method, op, name, tail, payload, fault):
        if op == "create":
            if payload["name"] in self.sprites:
                raise http_failure(409, leaky_body("name_conflict"))
            self.add(payload["name"], payload.get("labels", []))
            return {
                "name": payload["name"],
                "backend": "sprites_2",
                "status": "running",
            }
        if op == "list":
            return {"sprites": [self.public(s) for s in self.sprites.values()]}
        sprite = self.sprites.get(name)
        if sprite is None:
            raise self.missing()
        if sprite["polls"] is not None:
            # Deleting: visible to GET until the polls run out, gone for anything else.
            if op == "get" and sprite["polls"] > 0:
                sprite["polls"] -= 1
                return self.public(sprite)
            del self.sprites[name]
            raise self.missing()
        if op == "get":
            return self.public(sprite)
        if op == "delete":
            if name in self.protected:
                self.violations.append(("deleted_protected", name))
            lo, hi = self.faults.slow_polls
            sprite["polls"] = (
                self.faults.rng.randint(lo, hi) if fault == "slow_delete" else 0
            )
            return None
        if op == "fork":
            return self.fork(name, sprite, payload, fault)
        if op == "checkpoint":
            sprite["checkpoints"][payload["id"]] = dict(sprite["files"])
            return [{"type": "info"}, {"type": "complete", "id": payload["id"]}]
        if op == "checkpoint_get":
            key = tail.split("/")[1] if "/" in tail else None
            if key is None:
                return [{"id": k} for k in sprite["checkpoints"]]
            if key not in sprite["checkpoints"]:
                raise self.missing()
            return {"id": key}
        if op == "restore":
            key = tail.split("/")[1]
            if key not in sprite["checkpoints"]:
                raise self.missing()
            if name in self.protected:
                self.violations.append(("restored_protected", name, key))
            if sprite["status"] != "running":
                self.violations.append(("restore_while_asleep", name))
            self.restores.append((name, key))
            sprite["files"] = dict(sprite["checkpoints"][key])
            return [{"type": "complete"}]
        if op == "policy_set":
            if fault != "policy_ignored":
                sprite["policy"] = json.loads(json.dumps(payload))
            sprite["verified"] = False  # a change needs a fresh read-back
            return sprite["policy"]
        if op == "policy_get":
            sprite["verified"] = sprite["policy"] == DENY_ALL
            return json.loads(json.dumps(sprite["policy"]))
        if op == "audit":
            return list(self.audit_events)
        if op == "keep_awake":
            self.leases[name] = method == "POST"
            return {"keep_awake_until_ms": None}
        if op == "automations":
            if method == "POST" and tail.endswith("/run"):
                return {"run": tail.split("/")[1], "status": "queued"}
            return {"automations": list(self.automations.values())}
        if op.startswith("exec:"):
            return self.exec(name, sprite, op, payload, fault)
        raise AssertionError(f"unmodelled call {method} {tail}")

    def fork(self, source, sprite, payload, fault):
        lab = payload["new_sprite_name"]
        if payload["id"] not in sprite["checkpoints"]:
            raise self.missing()
        if lab in self.sprites:
            raise http_failure(409, leaky_body("name_conflict"))
        inherit = fault != "no_inherit"
        new = self.add(
            lab,
            [] if fault == "kill_unlabeled" else sprite["labels"],
            sprite["checkpoints"][payload["id"]],
            json.loads(json.dumps(sprite["policy"])) if inherit else {"rules": []},
            status="creating"
            if fault in {"kill_mid_fork", "kill_unlabeled"}
            else "running",
        )
        new["source"] = source
        if fault == "kill_mid_fork":
            raise transport(ConnectionResetError(f"fork stream cut ({TOKEN})"))
        if fault == "kill_unlabeled":
            raise http_failure(502, leaky_body("bad_gateway"))
        if fault == "fork_stream_cut":
            return [{"type": "info", "message": "forking"}]
        return [{"type": "info"}, {"type": "fork", "name": lab}]

    @staticmethod
    def public(sprite):
        return {k: sprite[k] for k in ("name", "labels", "status", "created_at_ms")}

    @staticmethod
    def exec_kind(payload):
        argv = payload["argv"]
        code, args = unpack(argv[2]), argv[3:]
        if args == ["isolation"]:
            return "isolation"
        if not args:
            return "wake" if code.strip() == "print('{}')" else "probe"
        request = json.loads(base64.b64decode("".join(args)))
        return request["op"]

    def exec(self, name, sprite, op, payload, fault):
        if not sprite["verified"]:
            self.violations.append(("exec_before_deny_all_readback", name, op))
        sprite["status"] = "running"
        argv = payload["argv"]
        args = argv[3:]
        kind = op.split(":", 1)[1]
        if kind == "isolation":
            result = (
                dict(ISOLATED, accessible_connector_count=1)
                if fault == "probe_leak"
                else ISOLATED
            )
        elif kind == "probe":
            result = (
                {
                    "https": {"outcome": "connected", "status": 200},
                    "raw_ip": {"outcome": "connected"},
                }
                if fault == "probe_open"
                else BLOCKED
            )
        elif kind == "wake":
            result = {}
        else:
            result = self.worker(
                sprite, json.loads(base64.b64decode("".join(args))), fault
            )
        final = {
            "type": "exec",
            "exit_status": 1 if fault == "exec_exit" else 0,
            "stdout": json.dumps(result),
        }
        if fault == "exec_truncated":
            final["truncated"] = True
        events = [{"type": "started"}, final]
        if fault == "exec_bad_stream":
            events = events[:1]
        return events

    def worker(self, sprite, request, fault):
        files = sprite["files"]
        op = request["op"]
        if op == "read":
            text = files.get(request["path"])
            return {
                "blob": None
                if text is None
                else {"content": base64.b64encode(text.encode()).decode(), "mode": 420}
            }
        if op == "write":
            files[request["path"]] = base64.b64decode(
                request["blob"]["content"]
            ).decode()
            return {"ok": True}
        if op == "manifest":
            return {
                "manifest": {
                    p: {"sha256": hashlib.sha256(t.encode()).hexdigest(), "mode": 420}
                    for p, t in sorted(files.items())
                    if any(p == x or p.startswith(x + "/") for x in request["prefixes"])
                }
            }
        if op == "check":
            spec = request["spec"]
            cases = []
            for case in spec["cases"]:
                code, stdout = self.rule(files) if spec["program"] in files else (2, "")
                stderr = ""
                if fault == "flake_check":
                    code, stdout, stderr = 124, "", "TimeoutExpired"
                cases.append(
                    {
                        "name": case["name"],
                        "passed": code == case["exit_status"]
                        and stdout == case["stdout"],
                        "exit_status": code,
                        "stdout": stdout,
                        "stderr": stderr,
                        "expected_exit_status": case["exit_status"],
                        "expected_stdout": case["stdout"],
                    }
                )
            return {
                "passed": all(c["passed"] for c in cases),
                "cases": cases,
                "environment": spec["project"],
            }
        if op == "perform":
            action = request["action"]
            if action["kind"] == "write_file":
                files[action["path"]] = action["content"]
            elif action["kind"] == "delete_file":
                files.pop(action["path"], None)
            elif action["kind"] == "read_file":
                if action["path"] not in files:
                    return {"worker_error": "File not found"}
                return {"exit_status": 0, "stdout": files[action["path"]], "stderr": ""}
            else:
                return {"worker_error": "unsupported in fake"}
            return {"exit_status": 0, "stdout": "", "stderr": ""}
        raise AssertionError("unmodelled worker op " + op)


class FakeClock:
    """Stands in for `lgm.cloud.time`: sleeps advance a virtual clock instantly."""

    def __init__(self, start=1000.0):
        self.now, self.sleeps = start, []

    def monotonic(self):
        return self.now

    def time(self):
        return self.now

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds


class MemoryStore:
    """The controller journal in memory, with JSON round-trips like the SQLite Store."""

    def __init__(self):
        self.rows, self.log, self.held = {}, [], set()

    def put(self, kind, key, value):
        self.rows[kind, key] = json.dumps(value)

    def get(self, kind, key):
        from lgm.common import LGMError

        if (kind, key) not in self.rows:
            raise LGMError("Object not found")
        return json.loads(self.rows[kind, key])

    def list(self, kind):
        return [json.loads(v) for (k, _), v in self.rows.items() if k == kind]

    def event(self, run_id, kind, body):
        self.log.append((run_id, kind, json.dumps(body)))

    @contextmanager
    def lock(self, name):
        from lgm.common import LGMError

        if name in self.held:
            raise LGMError("Workbench is locked")
        self.held.add(name)
        try:
            yield
        finally:
            self.held.discard(name)

    def dump(self):
        return json.dumps([self.rows.get(k) for k in self.rows]) + json.dumps(self.log)
