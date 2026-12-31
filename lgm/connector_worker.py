"""Run only in the controller Sprite. Gateways are discovered, never assembled."""

import base64
import json
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request


class NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


try:
    request = json.loads(base64.b64decode("".join(sys.argv[1:])))
    discovery = subprocess.run(
        ["sprite-env", "connectors", "find", request["query"]],
        capture_output=True,
        text=True,
        timeout=12,
        check=False,
    )
    if discovery.returncode:
        raise ValueError("discovery_failed")
    found = json.loads(discovery.stdout)
    if found.get("match") != "connected":
        raise ValueError("connector_not_connected")
    connector = found["connector"]
    if (
        not request.get("connection_id")
        or connector.get("id") != request["connection_id"]
    ):
        raise ValueError("connection_id_mismatch")
    base = connector["gateway_base_url"]
    parts = urllib.parse.urlsplit(base)
    if (
        parts.scheme not in {"http", "https"}
        or not parts.hostname
        or parts.username
        or parts.password
        or parts.query
        or parts.fragment
    ):
        raise ValueError("invalid_gateway")
    path = request["path"]
    if (
        not path.startswith("/")
        or path.startswith("//")
        or ".." in urllib.parse.unquote(path).split("/")
    ):
        raise ValueError("invalid_provider_path")
    headers = request.get("headers", {})
    if any(
        k.casefold() in {"authorization", "api-key", "x-api-key", "cookie", "host"}
        for k in headers
    ):
        raise ValueError("credentials_must_stay_in_gateway")
    body = (
        base64.b64decode(request["body"]) if request.get("body") is not None else None
    )
    url = base.rstrip("/") + path
    opener = urllib.request.build_opener(NoRedirects())
    req = urllib.request.Request(
        url, data=body, method=request["method"], headers=headers
    )
    try:
        response = opener.open(req, timeout=90)
    except urllib.error.HTTPError as error:
        if request.get("box_download") and error.code in {301, 302, 303, 307, 308}:
            location = error.headers.get("Location", "")
            target = urllib.parse.urlsplit(location)
            error.close()
            if (
                target.scheme != "https"
                or not target.hostname
                or not (
                    target.hostname.endswith(".boxcloud.com")
                    or target.hostname.endswith(".box.com")
                )
                or target.username
                or target.password
            ):
                raise ValueError("unsafe_box_download_redirect")
            # The signed Box download URL gets NO gateway/provider credential.
            response = opener.open(urllib.request.Request(location), timeout=30)
        else:
            status = error.code
            # The refusal's reason (Fly gateway text or the provider's JSON), capped; it names who refused.
            detail = error.read(600).decode("utf-8", "replace")
            error.close()
            print(
                json.dumps(
                    {"status": status, "error": "provider_http_error", "detail": detail}
                )
            )
            raise SystemExit(0)
    with response:
        content = response.read(1048577)
        if len(content) > 1048576:
            raise ValueError("provider_response_too_large")
        print(
            json.dumps(
                {
                    "status": response.status,
                    "body": base64.b64encode(content).decode(),
                    "etag": response.headers.get("ETag"),
                    "content_type": response.headers.get(
                        "Content-Type", "application/octet-stream"
                    ),
                }
            )
        )
except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
    print(json.dumps({"error": "connector_request_failed"}))
