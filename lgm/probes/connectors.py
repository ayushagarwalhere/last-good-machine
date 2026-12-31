"""Discover gateways in the calling Sprite; never expose provider credentials/PII."""

import json
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request


def discover(*args):
    process = subprocess.run(
        ["sprite-env", "connectors", *args],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    if process.returncode:
        raise RuntimeError("connector_discovery_failed")
    return json.loads(process.stdout)


def is_memory_connector(connection):
    if (
        not isinstance(connection, dict)
        or not isinstance(connection.get("provider"), str)
        or not connection["provider"]
    ):
        raise RuntimeError("unknown_connector_shape")
    provider = connection["provider"].casefold()
    return "box" in provider or "pinecone" in provider


class NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


mode = sys.argv[1]
try:
    if mode == "isolation":
        listing = discover("list")
        connections = listing.get("connections")
        if not isinstance(connections, list):
            raise RuntimeError("unknown_connector_list_shape")
        print(
            json.dumps(
                {
                    "memory_connectors_accessible": any(
                        is_memory_connector(c) for c in connections
                    ),
                    "accessible_connector_count": len(connections),
                    "accessible_providers": sorted(
                        str(c.get("provider")) for c in connections
                    ),
                }
            )
        )
    elif mode == "box":
        found = discover("find", "box")
        match = found.get("match")
        if match != "connected":
            print(json.dumps({"match": match, "box_ok": False}))
        else:
            connector = found.get("connector", {})
            connection_id = connector.get("id")
            expected_id = sys.argv[2] if len(sys.argv) > 2 else ""
            candidates = found.get("candidates", [])
            if (expected_id and connection_id != expected_id) or (
                not expected_id and len(candidates) > 1
            ):
                print(json.dumps({"match": "ambiguous", "box_ok": False}))
            elif (
                not is_memory_connector(connector)
                or "box" not in str(connector.get("provider", "")).casefold()
            ):
                raise RuntimeError("unexpected_provider")
            else:
                gateway = connector.get("gateway_base_url", "")
                parsed = urllib.parse.urlsplit(gateway)
                # Only platform-provided HTTP(S) gateways, never userinfo/query/fragment.
                if (
                    parsed.scheme not in {"http", "https"}
                    or not parsed.hostname
                    or parsed.username
                    or parsed.password
                    or parsed.query
                    or parsed.fragment
                ):
                    raise RuntimeError("invalid_gateway_url")
                # Known Box endpoint; the platform supplies the gateway base, not a credential.
                path = (
                    "/users/me?fields=id,type"
                    if parsed.path.rstrip("/").endswith("/2.0")
                    else "/2.0/users/me?fields=id,type"
                )
                request = urllib.request.Request(gateway.rstrip("/") + path)
                opener = urllib.request.build_opener(NoRedirects())
                try:
                    with opener.open(request, timeout=15) as response:
                        profile = json.loads(response.read(65536))
                        print(
                            json.dumps(
                                {
                                    "match": match,
                                    "connection_id": connection_id,
                                    "http_status": response.status,
                                    "box_ok": response.status == 200
                                    and profile.get("type") == "user"
                                    and bool(profile.get("id")),
                                }
                            )
                        )
                except urllib.error.HTTPError as error:
                    error.close()
                    print(
                        json.dumps(
                            {"match": match, "http_status": error.code, "box_ok": False}
                        )
                    )
    else:
        raise RuntimeError("unknown_probe_mode")
except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired):
    # Do not print discovery payloads, OAuth links, provider bodies, or stderr.
    print(json.dumps({"probe_error": "connector_probe_failed"}))
