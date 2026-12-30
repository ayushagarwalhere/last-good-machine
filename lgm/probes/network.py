"""Report specific outbound observations; command failure is never a blocked proof."""

import json
import socket
import urllib.error
import urllib.request

result = {}
try:
    with urllib.request.urlopen("https://example.org/", timeout=8) as response:
        result["https"] = {"outcome": "connected", "status": response.status}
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

try:
    with socket.create_connection(("1.1.1.1", 443), timeout=8):
        result["raw_ip"] = {"outcome": "connected"}
except OSError as error:
    result["raw_ip"] = {
        "outcome": "connection_refused_or_unavailable",
        "error_type": type(error).__name__,
    }

print(json.dumps(result))
