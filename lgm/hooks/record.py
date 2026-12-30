"""Claude Code PostToolUse/PostToolUseFailure hook on the bench. stdlib only.

Appends one line per executed tool call to a local spool. The bench is
deny-all, so nothing is sent anywhere; the controller drains the spool
through Sprites exec right after the call (see lgm/claude_code.py).
"""

import json
import sys
from datetime import UTC, datetime
from pathlib import Path

STATE = Path(__file__).resolve().parent

try:
    event = json.load(sys.stdin)
    response = event.get("tool_response", event.get("error"))
    line = {
        "tool_use_id": event.get("tool_use_id"),
        "tool_name": event.get("tool_name"),
        "tool_input": json.dumps(event.get("tool_input"))[:4000],
        "response": (response if isinstance(response, str) else json.dumps(response))[
            :8000
        ],
        "failed": event.get("hook_event_name") == "PostToolUseFailure"
        or isinstance(response, str),
        "cwd": event.get("cwd"),
        "session_id": event.get("session_id"),
        "duration_ms": event.get("duration_ms"),
        "at": datetime.now(UTC).isoformat(),
    }
    with open(STATE / "spool.jsonl", "a", encoding="utf-8") as spool:
        spool.write(json.dumps(line) + "\n")
except Exception as error:
    # Non-blocking: the controller sees the missing line and records exit 1.
    print("LGM record failed: " + type(error).__name__, file=sys.stderr)
    sys.exit(1)
