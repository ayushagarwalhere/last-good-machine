"""Public read-only views: the redacted approval trail (/api/public/audit) and the
read-only MCP endpoint (/mcp) over committed night receipts. No operator actions here."""

import json
from datetime import datetime
from functools import lru_cache
from pathlib import Path

from .common import LGMError
from .integrations import audit_events
from .personal import IST

NIGHTS = Path(__file__).resolve().parents[1] / "examples" / "real-nights"
RECORDED_APPROVAL = NIGHTS / "round6" / "night9-after-approval.json"
DECISIONS = {
    "repair.approved": "approved",
    "repair.declined": "declined",
    "repair.approval_refused": "refused",
}
TRAIL_KINDS = ("approval_refused", "application", "declined")


def ist(stamp):
    try:
        return (
            datetime.fromisoformat(str(stamp))
            .astimezone(IST)
            .strftime("%Y-%m-%d %H:%M:%S")
            + " IST"
        )
    except ValueError:
        return None


def trail_row(kind, run_id, body, run):
    """One journal event as a public row: who decided (type + role), what, when. No names or ids."""
    mapped = audit_events(kind, run_id, body, run)
    if not mapped or mapped[0][0] not in DECISIONS:
        return None
    action, actor, _, meta = mapped[0]
    approver = (run or {}).get(
        "declined_by" if kind == "declined" else "approved_by"
    ) or {}
    # role: the WorkOS role checked at the time, else who decided (owner / operator / agent).
    role = (
        (body.get("role") or "not an approver")
        if kind == "approval_refused"
        else approver.get("role") or meta.get("decided_by")
    )
    return {
        "decision": DECISIONS[action],
        "actor_type": actor["type"],
        "role": str(role)[:40],
        "run_id": run_id,
    } | (
        {"via": str(approver["via"])[:20]}
        if approver.get("via") and kind != "approval_refused"
        else {}
    )


def recorded_rows():
    """The owner's real step-up approval from round 6 night 9, read from its committed receipt."""
    try:
        receipt = json.loads(RECORDED_APPROVAL.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [
        {
            "decision": "approved",
            "actor_type": "user",
            # The round ran with LGM_WORKOS_APPROVER_ROLE=admin (examples/workos/owner-approval-2027-01-01.json).
            "role": a.get("role") or "admin",
            "run_id": receipt.get("run_id"),
            "time_ist": ist(a["at_ist"]),
            "step_up": bool(a.get("step_up")),
            "auth_age_s": a.get("auth_age_s"),
            "proposal_sha256": a.get("proposal_sha256"),
            "source": "recorded 1 Jan 2027, round "
            + str(receipt.get("round"))
            + " night "
            + str(receipt.get("night"))
            + " receipt",
        }
        for a in receipt.get("approvals", [])
        if a.get("result") == "approved and applied" and a.get("via") == "workos"
    ]


def audit_trail(*stores, limit=50):
    """Decisions from every store the desk decides for (its own, the owner nights')."""
    rows = []
    for store in stores:
        runs = {}
        for event in store.recent_events(TRAIL_KINDS, limit):
            run_id = event["run_id"]
            if run_id not in runs:
                try:
                    runs[run_id] = store.get("run", run_id)
                except LGMError:
                    runs[run_id] = None
            row = trail_row(event["kind"], run_id, event["body"], runs[run_id])
            if row:
                rows.append(
                    dict(row, time_ist=ist(event["created_at"]), source="live journal")
                )
    # Newest first; "YYYY-MM-DD HH:MM:SS IST" sorts as text.
    return sorted(
        rows + recorded_rows(), key=lambda r: r.get("time_ist") or "", reverse=True
    )


@lru_cache(maxsize=1)
def night_files():
    """Committed night receipts by id (path under examples/real-nights, no .json). Files never
    change while the desk runs, so this is read once."""
    found = {}
    for path in sorted(NIGHTS.rglob("*.json")):
        if {"journals", "calls"} & set(path.relative_to(NIGHTS).parts):
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(data, dict) and data.get("run_id"):
            found[path.relative_to(NIGHTS).with_suffix("").as_posix()] = path
    return found


@lru_cache(maxsize=1)
def night_keys():
    """run id -> committed receipt id (the first one, in path order), read once like night_files."""
    keys = {}
    for key, path in night_files().items():
        try:
            run_id = json.loads(path.read_text(encoding="utf-8")).get("run_id")
        except (OSError, ValueError):
            continue
        keys.setdefault(run_id, key)
    return keys


def receipt(night_id):
    path = night_files().get(str(night_id))
    if not path:
        raise LGMError("No committed night receipt with that id; call list_nights")
    return json.loads(path.read_text(encoding="utf-8"))


def night_round(night_id, data):
    """The round a receipt belongs to: its own field, else its folder (raw/ holds the pre-registered 25)."""
    if data.get("round"):
        return data["round"]
    folder = str(night_id).split("/")[0]
    if folder == "raw":
        return "pre-registered 25"
    return folder.removeprefix("round") if folder.startswith("round") else folder


def night_summary(night_id):
    data = receipt(night_id)
    phase = data.get("final_phase") or data.get("phase")
    verdict = (data.get("verdict") or {}).get("verdict")
    return {
        "id": night_id,
        "round": night_round(night_id, data),
        "night": data.get("night"),
        "scenario": data.get("scenario"),
        "harness": data.get("harness"),
        "model": data.get("model"),
        "run_id": data.get("run_id"),
        "started_ist": data.get("started_ist"),
        # a receipt without a verdict says so in words (task failed, incomplete, or a follow-up receipt)
        "verdict": verdict
        or f"no verdict recorded ({str(phase or 'no final phase').replace('_', ' ')})",
        "final_phase": phase,
        "post_hoc": bool(data.get("post_hoc")),
    }


MCP_TOOLS = [
    {
        "name": "list_nights",
        "description": "List every committed real-night receipt (id, round, scenario, verdict, final phase).",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_night",
        "description": "Summary of one night receipt: scenario, model, verdict, final phase, post_hoc.",
        "inputSchema": {
            "type": "object",
            "properties": {"id": {"type": "string"}},
            "required": ["id"],
        },
    },
    {
        "name": "get_receipt",
        "description": "The full committed receipt of one night, redacted the same way as the public desk.",
        "inputSchema": {
            "type": "object",
            "properties": {"id": {"type": "string"}},
            "required": ["id"],
        },
    },
    {
        "name": "health",
        "description": "The desk's last known connector health (no live connector call).",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def mcp_call(server, name, args):
    if name == "list_nights":
        return [night_summary(k) for k in night_files()]
    if name == "get_night":
        return night_summary(args.get("id"))
    if name == "get_receipt":
        return receipt(args.get("id"))
    if name == "health":
        return server.health_summary()
    raise LGMError("Unknown tool")


def mcp(server, request):
    """JSON-RPC 2.0 for MCP (streamable HTTP, plain JSON replies). Returns the reply or None for
    a notification. Everything goes through server.public() before it leaves."""
    if not isinstance(request, dict) or request.get("jsonrpc") != "2.0":
        return error(None, -32600, "Send a JSON-RPC 2.0 request object")
    method, key = request.get("method"), request.get("id")
    params = request.get("params") if isinstance(request.get("params"), dict) else {}
    if key is None:
        return None  # notifications (notifications/initialized) need no reply
    if method == "initialize":
        result = {
            "protocolVersion": params.get("protocolVersion") or "2025-06-18",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "last-good-machine-desk", "version": "0.1.0"},
            "instructions": "Read-only: committed night receipts and desk health. No operator actions.",
        }
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": MCP_TOOLS}
    elif method == "tools/call":
        args = (
            params.get("arguments") if isinstance(params.get("arguments"), dict) else {}
        )
        try:
            value = server.public(mcp_call(server, params.get("name"), args))
        except LGMError as problem:
            return reply(key, {"content": [text(str(problem))], "isError": True})
        result = {
            "content": [text(json.dumps(value, indent=1))],
            "structuredContent": {"result": value},
        }
    else:
        return error(key, -32601, "Method not found")
    return reply(key, result)


def text(value):
    return {"type": "text", "text": value}


def reply(key, result):
    return {"jsonrpc": "2.0", "id": key, "result": result}


def error(key, code, message):
    return {"jsonrpc": "2.0", "id": key, "error": {"code": code, "message": message}}


# ---------------------------------------------------------------- the desk's Box card
EXAMPLES = NIGHTS.parent
# Committed, redacted connector receipts: each refused Box call LGM has tried, as recorded.
REFUSAL_FILES = (
    "box-refusal/refusal.json",
    "connector-probes/receipt-box-v2.json",
    "connector-probes/receipt-box-bx.json",
)
OWNER_KIND = "owner-governed-night"
# The owner's view-only link to LGM's Box folder, made by hand in the Box web app on 2 Jan 2027
# (the connector cannot share). Public by design: it is in the README too.
BOX_SHARED_LINK = "https://app.box.com/s/xx1ef8ixcqc99zauqumhlcia3w8w3mpb"
WRITES = {"PUT", "POST", "DELETE"}


def load(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def box_refused():
    """Every Box call Fly's connector refused (403), one row per call kind, newest first."""
    rows = {}
    for name in REFUSAL_FILES:
        data = load(EXAMPLES / name) or {}
        stamp = data.get("recorded") or data.get("run_date")
        for call in (
            data.get("attempts") or data.get("calls") or data.get("refused") or []
        ):
            request = str(call.get("request") or call.get("path") or "")
            method = call.get("method") or request.split(" ", 1)[0]
            if call.get("status") != 403 or method not in WRITES:
                continue  # refused reads (thumbnails, trash search) are not the agent's reach
            kind = call.get("call") or (
                "move" if "move" in str(call.get("what")) else "describe"
            )
            rows[kind] = {
                "call": kind,
                "request": request[:160],
                "status": 403,
                "said": str(call.get("said") or call.get("detail_600") or "")[:160],
                "recorded": str(
                    call.get("at")
                    or " ".join(filter(None, (stamp, call.get("at_ist"), "IST")))
                )[:40],
                "proof": f"examples/{name}",
            }
    return list(rows.values())


def owner_receipts(folder):
    """The controller's owner-governed night receipts (LGM_NIGHT_RECEIPTS), oldest first."""
    if not folder or not Path(folder).is_dir():
        return []
    found = [load(p) for p in sorted(Path(folder).glob("run-*.json"))]
    return sorted(
        (
            r
            for r in found
            if isinstance(r, dict) and r.get("evidence_kind") == OWNER_KIND
        ),
        key=lambda r: str(r.get("finished_at_ist") or ""),
    )


def sha1_checks(nights):
    """sha1 checks that passed and failed: owner nights' case files in Box, plus the committed
    live check of the trusted records (examples/box-live-e, recorded 1 Jan 2027)."""
    case = [
        f.get("box_sha1_matches")
        for r in nights
        for f in (r.get("box_case_files") or {}).get("files") or []
    ]
    live = next(
        (
            s.get("result") or []
            for s in (load(EXAMPLES / "box-live-e" / "receipt.json") or {}).get("steps")
            or []
            if s.get("step") == "sha1_on_trusted_files"
        ),
        [],
    )
    recorded = [row.get("verified") for row in live]
    return {
        "passed": case.count(True) + recorded.count(True),
        "failed": case.count(False) + recorded.count(False),
        "sources": [
            {
                "what": "owner-night case files re-read from Box",
                "passed": case.count(True),
                "failed": case.count(False),
            },
            {
                "what": "trusted records, live check recorded 1 Jan 2027",
                "passed": recorded.count(True),
                "failed": recorded.count(False),
                "proof": "examples/box-live-e/receipt.json",
            },
        ],
    }


def box_card(receipts_folder):
    """One glance at Box doing real work, from receipts only (never a live Box call per request):
    owner nights run, the owner's last actions, the last case file LGM wrote, sha1 checks and
    the calls the connector refuses. Sample data is never mixed in."""
    nights = owner_receipts(receipts_folder)
    last = nights[-1] if nights else None
    actions, owner_block, searched = [], None, None
    if last:
        operator = last.get("task_written_by") == "operator"
        actions.append(
            {
                "what": "the operator wrote the night's task into tonight/task.txt through the Box connector, at the owner's request"
                if operator
                else "typed the night's task into tonight/task.txt",
                "line": last.get("task_source"),
                "by": "operator" if operator else "owner",
            }
        )
        note = last.get("boundaries_note") or {}
        if note.get("changed_since_last_night") and not note.get("by_lgm"):
            actions.append(
                {"what": "edited my-boundaries.txt", "line": note.get("line")}
            )
    for night in nights:
        for action in night.get("actions") or []:
            if action.get("owner_edit"):
                owner_block = {
                    "run_id": night.get("run_id"),
                    "action": str(action.get("what"))[:160],
                    "reason": action.get("reason"),
                    "owner_edit": action["owner_edit"],
                }
        for proposal in night.get("proposals") or []:
            if (proposal.get("precedent") or {}).get("line"):
                searched = {
                    "run_id": night.get("run_id"),
                    "path": proposal.get("path"),
                    "line": proposal["precedent"]["line"],
                    "at": proposal["precedent"].get("at"),
                }
    case = (last or {}).get("box_case_files") or {}
    return {
        "owner_nights_run": len(nights),
        # who wrote each night's task into tonight/task.txt: the operator at the owner's request, or the owner
        "tasks_by_operator": sum(
            n.get("task_written_by") == "operator" for n in nights
        ),
        "tasks_by_owner": sum(n.get("task_written_by") != "operator" for n in nights),
        "shared_link": BOX_SHARED_LINK,
        "label": "Owner-governed nights from Box: not a pre-registered round",
        "last_owner_actions": actions
        or [
            {
                "what": "turned a guard off and on in the Box web app",
                "line": "moved guard-incident-fd206f07662c.txt into guard-off, then back into guard-on",
                "recorded": "31 Dec 2026",
                "proof": "examples/box-guard-switch/README.md",
            }
        ],
        "last_file_written": {
            "folder": case.get("folder"),
            "file": (case.get("files") or [{}])[-1].get("name"),
            "at": last.get("finished_at_ist"),
            "run_id": last.get("run_id"),
        }
        if case.get("folder")
        else None,
        "owner_note_block": owner_block,
        "search_before_repair": searched,
        "sha1_checks": sha1_checks(nights),
        "refused": box_refused(),
    }
