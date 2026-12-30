"""Run on the bench through Sprites exec: install the hooks, or run one Claude Code step.

One step = write the controller's decision for the deferred call, then run
`claude -p` (first prompt or --resume) until Claude Code defers the next
machine-changing call or ends the turn, then drain the PostToolUse spool.
stdlib only; prints one JSON object and always exits 0.
"""

import base64
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
STATE = HOME / ".lgm" / "cc"
SETTINGS = HOME / ".claude" / "settings.json"
WATCHED = [SETTINGS, STATE / "gate.py", STATE / "record.py"]
# Tools that would act outside the journal: subagents and the (deny-all) web.
DISALLOWED = ["WebFetch", "WebSearch", "Agent", "Task"]
KEEP = (
    "type",
    "subtype",
    "is_error",
    "stop_reason",
    "session_id",
    "deferred_tool_use",
    "num_turns",
    "total_cost_usd",
    "usage",
    "duration_ms",
)


def digest():
    return hashlib.sha256(
        b"".join(p.read_bytes() if p.exists() else b"-" for p in WATCHED)
    ).hexdigest()


def gateway(request):
    found = json.loads(
        subprocess.run(
            ["sprite-env", "connectors", "find", request["query"]],
            capture_output=True,
            text=True,
            timeout=12,
            check=True,
        ).stdout
    )
    connector = found.get("connector") or {}
    if (
        found.get("match") != "connected"
        or connector.get("id") != request["connection_id"]
    ):
        raise ValueError("anthropic_connector_not_granted_to_bench")
    return connector["gateway_base_url"]


try:
    request = json.loads(base64.b64decode("".join(sys.argv[1:])))
    if request["op"] == "install":
        for rel, text in request["files"].items():
            target = HOME / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8")
        (STATE / "decisions").mkdir(parents=True, exist_ok=True)
        (STATE / "spool.jsonl").write_text("", encoding="utf-8")
        output = {"home": str(HOME), "digest": digest()}
    elif request["op"] == "step":
        decision = request.get("decision")
        if decision:
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", decision["id"]):
                raise ValueError("bad_tool_use_id")
            (STATE / "decisions" / (decision["id"] + ".json")).write_text(
                json.dumps(decision), encoding="utf-8"
            )
        env = dict(os.environ)
        # The connector gateway holds the Anthropic key; the bench never sees it.
        env["ANTHROPIC_BASE_URL"] = gateway(request)
        env["ANTHROPIC_API_KEY"] = "lgm-gateway-injects-the-credential"
        argv = [
            "claude",
            "-p",
            "--output-format",
            "json",
            "--model",
            request["model"],
            "--max-budget-usd",
            str(request["budget_usd"]),
        ]
        if request.get("session_id"):
            # Resume with no prompt: a prompt would make Claude skip the deferred call.
            argv += ["--resume", request["session_id"]]
        argv += ["--disallowedTools", *DISALLOWED]
        process = subprocess.run(
            argv,
            input=request.get("prompt") or "",
            cwd=HOME,
            env=env,
            capture_output=True,
            text=True,
            timeout=request["timeout_s"],
        )
        lines = [x for x in process.stdout.splitlines() if x.strip()]
        result = json.loads(lines[-1]) if lines else {}
        if isinstance(result, list):  # verbose json output is a message array
            result = next(
                (m for m in reversed(result) if m.get("type") == "result"), {}
            )
        spool = STATE / "spool.jsonl"
        records = [
            json.loads(x)
            for x in spool.read_text(encoding="utf-8").splitlines()
            if x.strip()
        ]
        spool.write_text("", encoding="utf-8")
        output = {
            "exit_code": process.returncode,
            "result": {k: result[k] for k in KEEP if k in result},
            "text": str(result.get("result", ""))[:2000],
            "stderr": process.stderr[-1000:] if not result else "",
            "spool": records,
            "digest": digest(),
        }
    else:
        raise ValueError("unknown_op")
except Exception as error:
    output = {"bench_error": type(error).__name__ + ": " + str(error)[:300]}
print(json.dumps(output))
