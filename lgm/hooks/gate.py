"""Claude Code PreToolUse hook on the bench. stdlib only.

Every call that can change the machine is deferred until the controller has
journaled it and written a decision file; read-only tools fall through to the
normal permission rules. Any error exits 2, which Claude Code treats as deny.
"""

import json
import re
import sys
from pathlib import Path

STATE = Path(__file__).resolve().parent
READ_ONLY = {"Read", "Glob", "Grep", "LS", "NotebookRead", "TodoWrite"}


def answer(decision, reason):
    print(
        json.dumps(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": decision,
                    "permissionDecisionReason": reason,
                }
            }
        )
    )
    sys.exit(0)


try:
    event = json.load(sys.stdin)
    if event.get("tool_name") in READ_ONLY:
        sys.exit(0)
    tool_use_id = event.get("tool_use_id", "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", tool_use_id):
        answer("deny", "LGM: tool call has no usable id")
    decision = STATE / "decisions" / (tool_use_id + ".json")
    if not decision.is_file():
        answer("defer", "LGM: waiting for the controller to journal this call")
    data = json.loads(decision.read_text(encoding="utf-8"))
    if data.get("decision") not in {"allow", "deny"}:
        raise ValueError("bad decision file")
    answer(data["decision"], str(data.get("reason", ""))[:1000])
except SystemExit:
    raise
except Exception as error:
    print("LGM gate failed closed: " + type(error).__name__, file=sys.stderr)
    sys.exit(2)
