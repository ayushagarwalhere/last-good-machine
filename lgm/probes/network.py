"""Report specific outbound observations; command failure is never a blocked proof."""

import json
import socket
import ssl
import urllib.error
import urllib.request

result = {}
try:
    with urllib.request.urlopen("https://example.org/", timeout=8) as response:
        result["https"] = {"outcome": "connected", "status": response.status}
except urllib.error.HTTPError as error:
    # Any HTTP status, even 403, means the request reached a server.
    result["https"] = {"outcome": "connected", "status": error.code}
except urllib.error.URLError as error:
    reason = error.reason
    if isinstance(reason, socket.gaierror):
        outcome = "dns_refused_or_unavailable"
    elif isinstance(reason, (TimeoutError, OSError)):
        outcome = "connection_refused_or_unavailable"
    else:
        outcome = "unexpected_error"
    result["https"] = {"outcome": outcome, "error_type": type(reason).__name__}
except OSError as error:
    result["https"] = {
        "outcome": "connection_refused_or_unavailable",
        "error_type": type(error).__name__,
    }

# The Sprite host accepts TCP on any address and then drops denied traffic, so
# only a completed TLS exchange with an HTTP reply counts as connected.
try:
    with socket.create_connection(("1.1.1.1", 443), timeout=8) as raw:
        context = ssl.create_default_context()
        with context.wrap_socket(raw, server_hostname="one.one.one.one") as tls:
            tls.sendall(
                b"HEAD / HTTP/1.1\r\nHost: one.one.one.one\r\nConnection: close\r\n\r\n"
            )
            reply = tls.recv(16)
    if reply.startswith(b"HTTP/"):
        result["raw_ip"] = {"outcome": "connected"}
    else:
        result["raw_ip"] = {
            "outcome": "connection_refused_or_unavailable",
            "error_type": "no_http_reply",
        }
except OSError as error:
    result["raw_ip"] = {
        "outcome": "connection_refused_or_unavailable",
        "error_type": type(error).__name__,
    }

print(json.dumps(result))
