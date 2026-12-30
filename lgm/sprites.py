"""Narrow verification transport, not yet a production Sprite adapter.

Protocol reference: https://api.sprites.dev/openapi.json?version=2026-12-01
No automatic retries of mutating calls: a lost response may hide a completed call.
"""

import base64
import json
import zlib
import urllib.error
import urllib.request
from dataclasses import dataclass

API_VERSION = "2026-12-01"
API_URL = "https://api.sprites.dev/v1"
MAX_RESPONSE = 2 * 1024 * 1024


class PlatformError(Exception):
    """Deliberately omits raw server bodies, URLs, credentials, and command output."""

    def __init__(self, code, status=None):
        self.code = code
        self.status = status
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


class Sprites:
    def __init__(self, token):
        self._token = token
        self._opener = urllib.request.build_opener(NoRedirects())

    def request(self, method, path, payload=None):
        if not path.startswith("/sprites") or "?" in path or ".." in path:
            raise ValueError("Unsupported verification API path")
        data = None if payload is None else json.dumps(payload).encode()
        request = urllib.request.Request(
            API_URL + path,
            data=data,
            method=method,
            headers={
                "Authorization": "Bearer " + self._token,
                "Sprites-Api-Version": API_VERSION,
                "Content-Type": "application/json",
                "Accept": "application/json, application/x-ndjson",
                "User-Agent": "last-good-machine-platform-gate/0.1",
            },
        )
        try:
            with self._opener.open(request, timeout=120) as response:
                raw = response.read(MAX_RESPONSE + 1)
                if len(raw) > MAX_RESPONSE:
                    raise PlatformError("response_too_large")
                return Response(
                    response.status,
                    decode_response(raw, response.headers.get("Content-Type", "")),
                    response.headers.get("X-Request-Id"),
                )
        except urllib.error.HTTPError as error:
            # Bodies can echo private data. Store only HTTP status.
            error.close()
            kind = Blocked if error.code in {401, 402, 403} else PlatformError
            raise kind("http_error", error.code) from None
        except (OSError, urllib.error.URLError) as error:
            raise PlatformError("transport_error") from error

    def exec_python(self, name, code, *args, max_output_bytes=65536, timeout_ms=45000):
        if any(arg == "" for arg in args):
            # The live API answers an empty argv item with an invalid_argv error event.
            raise ValueError("Empty exec argument")
        if len(code) > ARG_PIECE:
            # The code is one argv item too; ship it compressed when over the 8 KiB limit.
            packed = base64.b64encode(zlib.compress(code.encode(), 9)).decode()
            code = f"import base64,zlib;exec(zlib.decompress(base64.b64decode('{packed}')))"
            if len(code) > ARG_PIECE:
                raise ValueError("Exec code exceeds the per-argument limit even compressed")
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
