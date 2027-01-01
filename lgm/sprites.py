"""Narrow verification transport, not yet a production Sprite adapter.

Protocol reference: https://api.sprites.dev/openapi.json?version=2026-12-01
No automatic retries of mutating calls: a lost response may hide a completed call.
"""

import base64
import http.client
import json
import os
import re
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.request
import zlib
from contextlib import contextmanager
from dataclasses import dataclass

API_VERSION = "2026-12-01"
API_URL = "https://api.sprites.dev/v1"
MAX_RESPONSE = 2 * 1024 * 1024
SOCKET = "/.sprite/api.sock"
# Allowlist of caller paths: Sprite sub-resources only, optional numeric query (since_ms, timeout_ms, ...).
PATH = re.compile(
    r"/sprites(/[a-z0-9-]{1,64}(/(exec|fork|checkpoint|start|keep-awake|changefeed"
    r"|checkpoints(/[a-z0-9-]{1,64}(/restore)?)?|policy/network(/audit)?"
    r"|automations(/[a-z0-9-]{1,64}(/run)?)?))?)?(\?[a-z_]+=[0-9]+(&[a-z_]+=[0-9]+)*)?"
)


def check_path(path):
    if not PATH.fullmatch(path):
        raise ValueError("Unsupported verification API path")


def error_reason(raw):
    """Only a short machine code (e.g. fork_source_busy) leaves an error body; never its text."""
    try:
        body = json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeError):
        return None
    if not isinstance(body, dict):
        return None
    code = body.get("code")
    if code is None and isinstance(body.get("error"), dict):
        code = body["error"].get("code")
    return (
        code if isinstance(code, str) and re.fullmatch(r"[a-z_]{1,64}", code) else None
    )


class PlatformError(Exception):
    """Deliberately omits raw server bodies, URLs, credentials, and command output."""

    def __init__(self, code, status=None, reason=None):
        self.code = code
        self.status = status
        self.reason = reason
        super().__init__(code)


class Blocked(PlatformError):
    """An account or connector prerequisite is missing."""


@dataclass
class Response:
    status: int
    body: object
    request_id: str | None = None


class NoRedirects(urllib.request.HTTPRedirectHandler):
    # Never forward the organization bearer credential to another origin.
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def decode_response(raw, content_type):
    try:
        text = raw.decode("utf-8")
        if not text.strip():
            return None
        if "ndjson" in content_type:
            result = [json.loads(line) for line in text.splitlines() if line.strip()]
            if not all(isinstance(event, dict) for event in result):
                raise ValueError
            if any(event.get("type") == "error" for event in result):
                raise PlatformError("stream_error")
            return result
        return json.loads(text)
    except (ValueError, UnicodeError) as error:
        raise PlatformError("invalid_response") from error


# Measured live 30 Dec 2026: exec rejects an argv item over 8 KiB; 512 KB in total passed, 1 MB failed.
ARG_PIECE = 8000
ARGS_TOTAL = 500000


def split_arg(text):
    if len(text) > ARGS_TOTAL:
        raise ValueError("Exec arguments exceed the measured total limit")
    return [text[i : i + ARG_PIECE] for i in range(0, len(text), ARG_PIECE)]


def http_failure(status, raw):
    # Bodies can echo private data. Store only HTTP status and a short machine code.
    kind = Blocked if status in {401, 402, 403} else PlatformError
    return kind("http_error", status, error_reason(raw))


class Sprites:
    def __init__(self, token):
        self._token = token
        self._opener = urllib.request.build_opener(NoRedirects())

    def headers(self):
        return {
            "Authorization": "Bearer " + self._token,
            "Sprites-Api-Version": API_VERSION,
            "Content-Type": "application/json",
            "Accept": "application/json, application/x-ndjson",
            "User-Agent": "last-good-machine-platform-gate/0.1",
        }

    def open(self, method, path, payload, timeout):
        data = None if payload is None else json.dumps(payload).encode()
        request = urllib.request.Request(
            API_URL + path, data=data, method=method, headers=self.headers()
        )
        try:
            return self._opener.open(request, timeout=timeout)
        except urllib.error.HTTPError as error:
            raw = error.read(4096)
            error.close()
            raise http_failure(error.code, raw) from None
        except (OSError, urllib.error.URLError) as error:
            raise PlatformError("transport_error") from error

    def request(self, method, path, payload=None):
        check_path(path)
        response = self.open(method, path, payload, 120)
        try:
            raw = response.read(MAX_RESPONSE + 1)
        except OSError as error:
            raise PlatformError("transport_error") from error
        finally:
            response.close()
        if len(raw) > MAX_RESPONSE:
            raise PlatformError("response_too_large")
        return Response(
            response.status,
            decode_response(raw, response.headers.get("Content-Type", "")),
            response.headers.get("X-Request-Id"),
        )

    def stream(self, path, max_bytes=MAX_RESPONSE, max_seconds=60):
        """Yield NDJSON events from a long-lived GET (changefeed, logs) until EOF or a cap.

        Hitting a cap ends the stream quietly: for a follow stream that is the normal end.
        shortcut: the time cap is checked between lines and per blocking read; a server that
        trickles bytes without newlines can hold one read open up to max_seconds.
        """
        check_path(path)
        deadline = time.monotonic() + max_seconds
        response = self.open("GET", path, None, max_seconds)
        used = 0
        try:
            while used < max_bytes and time.monotonic() < deadline:
                try:
                    line = response.readline(max_bytes - used + 1)
                except TimeoutError:
                    return
                if not line:
                    return
                used += len(line)
                if used > max_bytes or not line.strip():
                    continue
                try:
                    event = json.loads(line)
                except ValueError as error:
                    raise PlatformError("invalid_response") from error
                if not isinstance(event, dict):
                    raise PlatformError("invalid_response")
                if event.get("type") == "error":
                    raise PlatformError("stream_error")
                yield event
        finally:
            response.close()

    @contextmanager
    def keep_awake(self, name, duration_ms=900000):
        """Background threads don't count as activity, so hold a lease for the work."""
        self.request(
            "POST", f"/sprites/{name}/keep-awake", {"duration_ms": duration_ms}
        )
        try:
            yield
        finally:
            self.request("DELETE", f"/sprites/{name}/keep-awake")

    def exec_python(self, name, code, *args, max_output_bytes=65536, timeout_ms=45000):
        if any(arg == "" for arg in args):
            # The live API answers an empty argv item with an invalid_argv error event.
            raise ValueError("Empty exec argument")
        if len(code) > ARG_PIECE:
            # The code is one argv item too; ship it compressed when over the 8 KiB limit.
            packed = base64.b64encode(zlib.compress(code.encode(), 9)).decode()
            code = f"import base64,zlib;exec(zlib.decompress(base64.b64decode('{packed}')))"
            if len(code) > ARG_PIECE:
                raise ValueError(
                    "Exec code exceeds the per-argument limit even compressed"
                )
        response = self.request(
            "POST",
            f"/sprites/{name}/exec",
            {
                "argv": ["python3", "-c", code, *args],
                "timeout_ms": timeout_ms,
                "max_output_bytes": max_output_bytes,
                "stream": False,
            },
        )
        events = response.body
        if not isinstance(events, list):
            raise PlatformError("expected_exec_stream")
        finals = [event for event in events if event.get("type") == "exec"]
        if len(finals) != 1 or events[-1] is not finals[0]:
            raise PlatformError("incomplete_exec_stream")
        final = finals[0]
        if final.get("exit_status") != 0:
            raise PlatformError("probe_command_failed")
        if final.get("truncated") or final.get("lossy") or final.get("encoding"):
            raise PlatformError("unusable_exec_output")
        try:
            result = json.loads(final.get("stdout", ""))
        except (ValueError, TypeError) as error:
            raise PlatformError("invalid_probe_output") from error
        if not isinstance(result, dict):
            raise PlatformError("invalid_probe_output")
        return result


class UnixConnection(http.client.HTTPConnection):
    def __init__(self, path, timeout):
        super().__init__("sprite", timeout=timeout)  # the socket's virtual host
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.path)


def control_route(method, path, payload):
    """Map a public API call to the in-Sprite control action, or None."""
    payload = payload or {}
    if method == "POST" and (
        m := re.fullmatch(r"/sprites/([a-z0-9-]+)/checkpoint", path)
    ):
        # Comments are not sent: the control body shape seen in use carries only the id.
        return m[1], "checkpoint", {"checkpoint_id": payload["id"]}
    if method == "POST" and (m := re.fullmatch(r"/sprites/([a-z0-9-]+)/fork", path)):
        return (
            m[1],
            "fork",
            {
                "checkpoint_id": payload["id"],
                "new_sprite_name": payload["new_sprite_name"],
            },
        )
    if method == "POST" and (
        m := re.fullmatch(
            r"/sprites/([a-z0-9-]+)/checkpoints/([a-z0-9-]+)/restore", path
        )
    ):
        return m[1], "restore", {"checkpoint_id": m[2]}
    if method == "DELETE" and (m := re.fullmatch(r"/sprites/([a-z0-9-]+)", path)):
        return m[1], "destroy", {}
    return None


class SocketSprites(Sprites):
    """Control Sprites from inside a Sprite through /.sprite/api.sock: no Fly token here.

    Checkpoint, fork, restore and destroy go to POST /v1/sprites/{name}/control/{action}.
    That route is not in the public OpenAPI (2026-12-01); it was seen in use in
    ritamgit-alt/i-didnt-touch-anything app/sprites.py:33-63 and needs service grants
    for the target Sprites. Other calls go to `fallback` (e.g. the Custom API connector)
    or, without one, over the socket at the same /v1 path (unverified).
    """

    def __init__(self, fallback=None, path=SOCKET):
        self.fallback, self.path = fallback, path

    @staticmethod
    def available(path=SOCKET):
        return os.path.exists(path)

    def request(self, method, path, payload=None):
        check_path(path)
        if self.fallback is not None and not control_route(method, path, payload):
            return self.fallback.request(method, path, payload)
        return super().request(method, path, payload)

    def open(self, method, path, payload, timeout):
        route = control_route(method, path, payload)
        if route:
            method, path, payload = (
                "POST",
                f"/sprites/{route[0]}/control/{route[1]}",
                route[2],
            )
        connection = UnixConnection(self.path, timeout)
        try:
            connection.request(
                method,
                "/v1" + path,
                None if payload is None else json.dumps(payload).encode(),
                {
                    "Sprites-Api-Version": API_VERSION,
                    "Content-Type": "application/json",
                    "Accept": "application/json, application/x-ndjson",
                    "Connection": "close",
                },
            )
            response = connection.getresponse()
        except OSError as error:
            connection.close()
            raise PlatformError("transport_error") from error
        if response.status >= 300:
            raw = response.read(4096)
            response.close()
            connection.close()
            raise http_failure(response.status, raw)
        return response


SPRITE_ENV = "sprite-env"
# sprite-env prints a refused platform call as: bridge request failed status=403 body={...}
BRIDGE_ERROR = re.compile(r"status=(\d{3}) body=(\{.*\})", re.S)
# The Sprite a public API path is about: /sprites/{name}[/...][?query]
OWN_TARGET = re.compile(r"/sprites/([a-z0-9-]{1,64})(?:/|$|\?)")


class SpriteEnv(Sprites):
    """Drive other Sprites from inside the controller with no token: `sprite-env sprite ...`
    plus the socket control route for fork (sprite-env has no fork subcommand).

    Needs the `sprite.*` service grants from label lgm-controller to label lgm-lab
    (examples/connector-probes/sprite-grants-probe.md, probes v4 and v5b). Maps the public
    API calls lgm/cloud.py makes onto what a Sprite may do:
    - exec, checkpoint, restore, destroy: `sprite-env sprite <op>`;
    - fork: POST /v1/sprites/{source}/control/fork over /.sprite/api.sock;
    - network policy and its audit: read from inside the target (`sprite-env policy network`).
      A Sprite cannot change any policy (403 network_policy_read_only, probe v5), so a policy
      write is refused here; forks inherit the source's policy instead;
    - keep-awake: the controller's own only.
    The controller carries lgm-lab too, so the grants cover it: every call aimed at its own
    name is refused, except keep-awake.
    """

    def __init__(self, run=None, path=SOCKET, binary=SPRITE_ENV, timeout_s=660):
        self._run = run or subprocess.run
        self.path, self.binary, self.timeout_s = path, binary, timeout_s
        self._name = None
        self._checkpoints = set()  # (sprite, checkpoint id) the platform confirmed

    @staticmethod
    def available(path=SOCKET):
        return shutil.which(SPRITE_ENV) is not None and os.path.exists(path)

    @property
    def name(self):
        if self._name is None:
            info = self.cli(["info"])
            if not isinstance(info, dict) or not info.get("name"):
                raise PlatformError("sprite_env_no_name")
            self._name = info["name"]
        return self._name

    def cli(self, args, timeout_s=None, parse=True):
        try:
            done = self._run(
                [self.binary, *args],
                capture_output=True,
                text=True,
                timeout=timeout_s or self.timeout_s,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise PlatformError("transport_error") from error
        if done.returncode != 0:
            found = BRIDGE_ERROR.search(done.stderr or "")
            if found:
                raise http_failure(int(found[1]), found[2].encode()[:4096])
            raise PlatformError("sprite_env_failed")
        text = (done.stdout or "").strip()
        if not text or not parse:
            return None
        try:
            return json.loads(text)
        except ValueError:
            try:
                return [json.loads(line) for line in text.splitlines() if line.strip()]
            except ValueError as error:
                raise PlatformError("invalid_response") from error

    def exec_event(self, sprite, argv, timeout_ms=45000, max_output_bytes=65536):
        event = self.cli(
            [
                "sprite",
                "exec",
                sprite,
                "--no-stream",
                "--timeout-ms",
                str(int(timeout_ms)),
                "--max-output-bytes",
                str(int(max_output_bytes)),
                "--",
                *argv,
            ],
            timeout_s=timeout_ms / 1000 + 60,
        )
        # --no-stream exits 0 even when the command fails: the caller reads exit_status.
        if not isinstance(event, dict) or event.get("type") != "exec":
            raise PlatformError("expected_exec_stream")
        return event

    def inside(self, sprite, argv, timeout_ms=60000):
        """Run a sprite-env command inside `sprite`; its stdout as JSON (or NDJSON list)."""
        event = self.exec_event(sprite, [SPRITE_ENV, *argv], timeout_ms)
        if event.get("exit_status") != 0:
            found = BRIDGE_ERROR.search(event.get("stderr") or "")
            if found:
                raise http_failure(int(found[1]), found[2].encode()[:4096])
            raise PlatformError("probe_command_failed")
        text = (event.get("stdout") or "").strip()
        try:
            if "\n" in text:
                return [json.loads(line) for line in text.splitlines() if line.strip()]
            return json.loads(text) if text else None
        except ValueError as error:
            raise PlatformError("invalid_response") from error

    def control(self, sprite, action, body):
        connection = UnixConnection(self.path, self.timeout_s)
        try:
            connection.request(
                "POST",
                f"/v1/sprites/{sprite}/control/{action}",
                json.dumps(body).encode(),
                {"Content-Type": "application/json", "Connection": "close"},
            )
            response = connection.getresponse()
            raw = response.read(MAX_RESPONSE + 1)
        except OSError as error:
            raise PlatformError("transport_error") from error
        finally:
            connection.close()
        if response.status >= 300:
            raise http_failure(response.status, raw[:4096])
        if len(raw) > MAX_RESPONSE:
            raise PlatformError("response_too_large")
        return decode_response(raw, response.headers.get("Content-Type", ""))

    def request(self, method, path, payload=None):
        check_path(path)
        payload = payload or {}
        target = OWN_TARGET.match(path)
        sprite = target[1] if target else None
        route = path.split("?")[0].split("/")[3:]  # after /sprites/{name}
        if sprite is None:
            raise PlatformError("unsupported_route")
        if route == ["keep-awake"]:
            if sprite != self.name:
                raise Blocked("http_error", 403, "keep_awake_self_only")
            args = ["--for", "15m"] if method == "POST" else ["--release"]
            # keep-awake prints plain text; exit 0 is the confirmation.
            return Response(200, self.cli(["keep-awake", *args], parse=False))
        if sprite == self.name:
            # The grants' target label covers the controller too: never act on ourselves.
            raise PlatformError("self_target_refused")
        if method == "POST" and route == ["exec"]:
            event = self.exec_event(
                sprite,
                payload["argv"],
                payload.get("timeout_ms", 45000),
                payload.get("max_output_bytes", 65536),
            )
            return Response(200, [event])
        if method == "POST" and route == ["checkpoint"]:
            body = self.cli(["sprite", "checkpoint", sprite, payload["id"]])
            if (
                not isinstance(body, dict)
                or body.get("type") != "checkpoint"
                or not str(body.get("id", "")).endswith(":" + payload["id"])
            ):
                raise PlatformError("checkpoint_unconfirmed")
            self._checkpoints.add((sprite, payload["id"]))
            return Response(200, body)
        if method == "GET" and len(route) == 2 and route[0] == "checkpoints":
            # shortcut: no checkpoint read from outside the Sprite; only ids the checkpoint
            # call itself confirmed this process count. Read `sprite-env checkpoint get` in
            # the target if checkpoints must survive a controller restart.
            if (sprite, route[1]) not in self._checkpoints:
                raise PlatformError("http_error", 404, "checkpoint_not_found")
            return Response(200, {"id": route[1]})
        if (
            method == "POST"
            and route[:1] == ["checkpoints"]
            and route[2:] == ["restore"]
        ):
            return Response(200, self.cli(["sprite", "restore", sprite, route[1]]))
        if method == "POST" and route == ["fork"]:
            body = self.control(
                sprite,
                "fork",
                {
                    "checkpoint_id": payload["id"],
                    "new_sprite_name": payload["new_sprite_name"],
                },
            )
            # The caller confirms the fork exists (GET) before using it.
            if (
                not isinstance(body, dict)
                or body.get("name", payload["new_sprite_name"])
                != (payload["new_sprite_name"])
            ):
                raise PlatformError("fork_unconfirmed")
            return Response(200, body)
        if method == "DELETE" and route == []:
            return Response(200, self.cli(["sprite", "destroy", sprite]))
        if method == "GET" and route == []:
            # No read of another Sprite's record: a no-op exec proves it exists and wakes it.
            event = self.exec_event(sprite, ["true"], 60000, 1024)
            if event.get("exit_status") != 0:
                raise PlatformError("probe_command_failed")
            return Response(200, {"name": sprite, "status": "running"})
        if route == ["policy", "network"]:
            if method != "GET":
                raise Blocked("http_error", 403, "network_policy_read_only")
            return Response(200, self.inside(sprite, ["policy", "network", "get"]))
        if method == "GET" and route == ["policy", "network", "audit"]:
            query = dict(
                part.split("=", 1) for part in path.partition("?")[2].split("&") if part
            )
            args = ["policy", "network", "audit"]
            for key, flag in (("since_ms", "--since-ms"), ("until_ms", "--until-ms")):
                if key in query:
                    args += [flag, query[key]]
            events = self.inside(sprite, args)
            return Response(200, events if isinstance(events, list) else [events])
        raise PlatformError("unsupported_route")
