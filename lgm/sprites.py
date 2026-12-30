"""Narrow verification transport, not yet a production Sprite adapter.

Protocol reference: https://api.sprites.dev/openapi.json?version=2026-12-01
No automatic retries of mutating calls: a lost response may hide a completed call.
"""

import base64
import http.client
import json
import os
import re
import socket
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
