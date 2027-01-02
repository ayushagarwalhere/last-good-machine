"""Connector-only integrations. All remote operations remain unverified until setup."""

import base64
import difflib
import hashlib
import json
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta, timezone
from pathlib import Path

from . import boundaries, personal
from .common import LGMError, atomic_json, now, valid_id
from .effects import describe_effect, effect_fields, filter_keys
from .guards import command_parts
from .memory import validate_record
from .sprites import (
    API_VERSION,
    ARGS_TOTAL,
    PlatformError,
    Response,
    Sprites,
    decode_response,
    split_arg,
)


class ConnectorError(LGMError):
    def __init__(self, message, status=None):
        self.status, self.detail = status, ""
        super().__init__(message)


class Gateway:
    def __init__(self, sprites, controller, store=None):
        self.sprites, self.controller, self.store = sprites, valid_id(controller), store
        self.code = (Path(__file__).parent / "connector_worker.py").read_text(
            encoding="utf-8"
        )

    def request(
        self,
        query,
        connection_id,
        method,
        path,
        body=None,
        headers=None,
        box_download=False,
    ):
        if not connection_id:
            raise LGMError(f"Configure the {query} controller connection first")
        if any(
            key.casefold()
            in {"authorization", "api-key", "x-api-key", "cookie", "host"}
            for key in (headers or {})
        ):
            raise LGMError("Provider credentials must stay in the connector gateway")
        request = {
            "query": query,
            "connection_id": connection_id,
            "method": method,
            "path": path,
            "body": base64.b64encode(body).decode() if body is not None else None,
            "headers": headers or {},
            "box_download": box_download,
        }
        encoded = base64.b64encode(json.dumps(request).encode()).decode()
        if len(encoded) > ARGS_TOTAL:
            raise LGMError("Connector payload exceeds the bounded request limit")
        args = split_arg(encoded)
        result = self.execute(args)
        if (
            result.get("error")
            or not isinstance(result.get("status"), int)
            or not 200 <= result["status"] < 300
        ):
            error = ConnectorError(
                f"{query} connector call failed (HTTP {result.get('status', 'unknown')}); inspect connection policy",
                result.get("status"),
            )
            error.detail = str(result.get("detail") or "")[:600]
            raise error
        if self.store:
            self.store.event(
                "integrations",
                "connector_request",
                {
                    "provider": query,
                    "method": method,
                    "status": result["status"],
                    "at": now(),
                },
            )
        return {
            "body": base64.b64decode(result.get("body", "")),
            "status": result["status"],
            "etag": result.get("etag"),
            "content_type": result.get("content_type"),
        }

    def execute(self, args):
        return self.sprites.exec_python(
            self.controller,
            self.code,
            *args,
            max_output_bytes=1600000,
            timeout_ms=120000,
        )

    def json(self, query, connection_id, method, path, payload=None, headers=None):
        actual_headers = dict(headers or {}, **{"Content-Type": "application/json"})
        result = self.request(
            query,
            connection_id,
            method,
            path,
            json.dumps(payload).encode() if payload is not None else None,
            actual_headers,
        )
        return json.loads(result["body"]) if result["body"] else {}


class InSpriteGateway(Gateway):
    """Native controller path: discovery/calls happen here, without an org token."""

    def __init__(self, store=None):
        self.store = store
        self.code = (Path(__file__).parent / "connector_worker.py").read_text(
            encoding="utf-8"
        )

    def execute(self, args):
        result = subprocess.run(
            [sys.executable, "-c", self.code, *args],
            capture_output=True,
            text=True,
            timeout=110,
            check=False,
        )
        if result.returncode or len(result.stdout) > 1800000:
            raise LGMError("Native controller connector worker failed")
        return json.loads(result.stdout)


class GatewaySprites(Sprites):
    """Sprites control plane through a controller-only Custom API connector."""

    def __init__(self, gateway, connection_id):
        self.gateway, self.connection = gateway, connection_id

    def request(self, method, path, payload=None):
        if not path.startswith("/sprites") or ".." in path:
            raise LGMError("Unsupported Sprite control-plane path")
        try:
            result = self.gateway.request(
                "sprites-api",
                self.connection,
                method,
                "/v1" + path,
                json.dumps(payload).encode() if payload is not None else None,
                {
                    "Content-Type": "application/json",
                    "Sprites-Api-Version": API_VERSION,
                },
            )
        except ConnectorError as error:
            raise PlatformError("control_connector_error", error.status) from None
        return Response(
            result["status"], decode_response(result["body"], result["content_type"])
        )


def box_link(kind, item_id):
    if kind not in {"file", "folder"} or not re.fullmatch(r"[0-9]+", str(item_id)):
        raise LGMError("Invalid Box link")
    return f"https://app.box.com/{kind}/{item_id}"


PROJECT_NAMES = {"a": "your invoice app's upgrade", "b": "your Monday sales report"}

CHECK_NAMES = {
    "a": "Your invoice app's upgrade still works",
    "b": "Your Monday sales report works again",
}


def _label(run, name, check):
    contract = ((run or {}).get("contracts") or {}).get(name) or {}
    return (check or {}).get("label") or contract.get("label")


def _project_name(run, name, check=None):
    """What a failing check protects, as the run recorded it; the sample night's names only as a fallback."""
    return _label(run, name, check) or PROJECT_NAMES.get(name, name)


def _check_name(run, name, check=None):
    return _label(run, name, check) or CHECK_NAMES.get(name, name)


def evidence_label(record):
    kind = record["environment"].get("evidence_kind", "")
    if (
        kind == "scripted-local-fixture"
        or record["environment"].get("backend") == "local-simulation"
    ):
        return "Sample replay (scripted, local)"
    return f"Recorded run ({record['environment'].get('backend', 'unknown backend')})"


def guard_line(record):
    guard = record["guard"]
    if guard["status"] == "active":
        return f"active (future sessions are blocked from changing `{guard['resource']}` without a reason)"
    return f"disabled (future sessions may change `{guard['resource']}` again)"


def _culprit(record, run):
    action_id = next((t["action_id"] for t in record.get("transitions", [])), None)
    if not run or not action_id:
        return action_id, None
    for number, action in enumerate(run.get("actions", []), 1):
        if action.get("id") == action_id:
            data = action.get("input", {})
            what = data.get("description") or data.get("command") or data.get("path")
            return f"action {number}", what
    return action_id, None


def _rewinds(run):
    return [
        p
        for p in (run or {}).get("proposals", [])
        if "rewind" in str(p.get("proposal", {}).get("op", ""))
    ]


def incident_summary(record, run=None):
    """Human-readable summary.md for the incident's Box folder."""
    action, what = _culprit(record, run)
    lines = [
        "# What happened in your night run",
        "",
        f"Evidence: {evidence_label(record)}. Incident `{record['id']}`, written {record.get('created_at', 'unknown')}.",
        "",
        "## What broke",
        record["summary"],
        f"The breaking step was {action}" + (f": {what}." if what else "."),
        "",
        "## Rewinds considered",
    ]
    rewinds = _rewinds(run)
    for rewind in rewinds:
        failed = [
            _project_name(run, name, check)
            for name, check in (rewind.get("checks") or {}).items()
            if not check.get("passed")
        ]
        lines.append(
            f"- {rewind['proposal'].get('explanation') or rewind['proposal']['op']}: "
            f"**{rewind.get('status', 'unknown')}**. {rewind.get('reason', '').rstrip('.')}."
            + (f" It would break {' and '.join(failed)}." if failed else "")
        )
    if not rewinds:
        lines.append("- None recorded for this run.")
    repair = record["repair"]
    lines += [
        "",
        "## The repair",
        f"`{repair.get('op')}` on `{repair.get('path', record['guard']['resource'])}`"
        + (f": {repair['explanation']}" if repair.get("explanation") else ""),
        "",
        "## Checks after the repair",
    ]
    lines += [
        f"- {_check_name(run, name, check)}: {'passed' if check.get('passed') else 'FAILED'}"
        for name, check in sorted(record.get("checks", {}).items())
    ] or ["- No checks recorded."]
    lines += ["", "## Guard", "- Guard: " + guard_line(record), ""]
    others = personal.others_nights()
    if personal.others_line(others):
        lines += ["## Others' nights", "- " + personal.others_line(others)]
        lines += [
            f"- {personal.HARM_WORDS.get(r['label'], r['label'])}: {r['count']} ({round(100 * r['share'])}%)"
            for r in others["base_rates"]["rates"]
        ]
        lines += [
            f"- Source: `{others['source']}`; these reports are not about your machine.",
            "",
        ]
    return "\n".join(lines)


def briefing_text(record, run=None):
    """Short first-person morning briefing built only from the run's evidence."""
    env = record.get("environment", {})
    run = (
        dict(run, incident=record)
        if run
        else {
            "incident": record,
            "backend": env.get("backend"),
            "evidence_kind": env.get("evidence_kind"),
        }
    )
    return personal.brief(run)["text"][:900]


def morning_briefing(box, speech, record, run=None, text=None):
    """Speak the briefing with Deepgram and save it as briefing.mp3 in the incident's Box folder."""
    text = text or briefing_text(record, run)
    audio = speech.speak(text, bit_rate=32000)["body"]
    if not audio or len(audio) > 250000:
        raise LGMError("Briefing audio is empty or too large for the Box upload path")
    folder = box.incident_folder(record["id"], create=True)
    file_id = box.write_into(folder, "briefing.mp3", audio, "audio/mpeg")
    return {
        "text": text,
        "audio": audio,
        "audio_type": "audio/mpeg",
        "box_url": box_link("file", file_id),
    }


# The owner governs the guard with what the Box app lets a human do (tasks, comments,
# tags and metadata all 403 through the Fly connector, probed 31 Dec 2026):
# drag guard-<incident>.txt between these folders, and edit the boundaries note.
SWITCH_ON, SWITCH_OFF, BOUNDARIES_NOTE = "guard-on", "guard-off", "my-boundaries.txt"
TIMELINE = re.compile(r"^\d{4}-\d\d-\d\d \d\d\.\d\d\.\d\d ")
IST = timezone(
    timedelta(hours=5, minutes=30)
)  # the owner reads the Box timeline in IST


def switch_name(incident_id):
    return f"guard-{valid_id(incident_id)}.txt"


def switch_text(record):
    return (
        f"Guard for incident {record['id']}: LGM blocks the agent from changing "
        f"{record['guard']['resource']}.\n\n"
        f"While this file is in the {SWITCH_ON} folder, the guard is ON.\n"
        f"Drag it into {SWITCH_OFF} (or delete it) to turn the guard OFF; drag it back to turn it on.\n"
    ).encode()


# The owner's word on a switch file, set in the Box app (file description or a tag).
# The connector cannot write descriptions or tags (PUT /2.0/files is refused, A2 probe),
# so only a person can put one there; "LGM:" text is still ignored, belt and braces.
OWNER_OFF = {"release", "off", "guard-off", "unguard"}
OWNER_ON = {"keep", "on", "guard-on"}
SWITCH_FIELDS = "id,name,type,etag,description,tags,modified_by,modified_at"


def owner_word(entry):
    """(on, why) from the owner's description or tags on a switch file; None when silent."""
    entry = entry if isinstance(entry, dict) else {}
    text = re.sub(r"\s+", " ", str(entry.get("description") or "")).strip()
    tags = [str(t).casefold() for t in entry.get("tags") or []]
    who = (entry.get("modified_by") or {}).get("name") or "the Box owner"
    at = ist_time(entry.get("modified_at"))
    first = (
        re.split(r"[\s:,.;!\u2013\u2014-]+", text.casefold(), maxsplit=1)[0]
        if text
        else ""
    )
    if text and not text.upper().startswith("LGM:"):
        said = f"{who} wrote '{text[:80]}' on the guard file in Box" + (
            f" (changed {at})" if at else ""
        )
        if first in OWNER_OFF:
            return False, said
        if first in OWNER_ON:
            return True, said
    if any(t in OWNER_OFF for t in tags):
        return (
            False,
            f"{who} tagged the guard file '{next(t for t in tags if t in OWNER_OFF)}' in Box",
        )
    if any(t in OWNER_ON for t in tags):
        return (
            True,
            f"{who} tagged the guard file '{next(t for t in tags if t in OWNER_ON)}' in Box",
        )
    return None


def ist_time(stamp):
    try:
        return (
            datetime.fromisoformat(str(stamp))
            .astimezone(IST)
            .strftime("%d %b %H:%M IST")
        )
    except ValueError:
        return None


# The owner's Box front door: drop or edit tonight/task.txt; the answer lands beside it.
TONIGHT, TASK_FILE = "tonight", "task.txt"
TONIGHT_FIELDS = "id,name,etag,sha1,modified_by,modified_at"
# Box full-text search, pinned to LGM's folder: the connector itself would search the whole account.
SEARCH_TYPES = "name,description,file_content,tags"
SEARCH_FIELDS = "id,name,type,modified_at,modified_by"
EVIDENCE_LIMIT = 1024 * 1024
DESK_URL = "https://lgm-controller-main-caqil.sprites.app"
# Owner-night case files: incidents/<YYYY-MM-DD HH-MM> <run id>/ holds only LGM case files, so the
# owner can share this one folder read-only by hand (the connector cannot share).
CASES = "incidents"
PRECEDENT_READS = 8  # records downloaded per repair at most (each one sha1-checked)
CASE_FILES = ("answer.md", "summary.md", "briefing.mp3", "receipt.json")
NOTE_FIELDS = "id,name,type,etag,sha1,modified_by,modified_at"
# Files whose Box version LGM must tell apart from the owner's: the connector writes as the
# owner's own Box account, so Box's modified_by names the owner for LGM's writes too.
OWNER_FILES = {BOUNDARIES_NOTE, TASK_FILE}
PHASE_WORDS = {
    "healthy": "ended healthy (nothing to repair)",
    "repaired": "repaired",
    "awaiting_approval": "a verified repair waited for the owner",
    "declined": "the held repair was declined",
    "repair_failed": "the repair failed and was rolled back",
    "task_failed": "the task failed",
}


def scrubbed(text):
    """Text bound for Box: credential-looking lines dropped, host paths redacted, lines kept."""
    from .server import redact  # lazy: lgm.server imports this module

    return "".join(
        redact(line)
        for line in str(text).splitlines(keepends=True)
        if not SECRET_LINE.search(line)
    )


def unpatch(after, diff):
    """The file before a difflib unified diff (common.file_diff), rebuilt from after + diff."""
    lines, out, pos = after.splitlines(keepends=True), [], 0
    for hunk in re.split(r"^(?=@@ )", diff, flags=re.M)[1:]:
        head, _, body = hunk.partition("\n")
        match = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", head)
        if not match:
            raise ValueError("unreadable hunk")
        count = int(match[2] or 1)
        start = int(match[1]) - (1 if count else 0)
        out += lines[pos:start]
        out += [x[1:] for x in body.splitlines(keepends=True) if x[:1] in " -"]
        pos = start + count
    return "".join(out + lines[pos:])


def evidence_text(data):
    """(text, None) for a previewable file, or (None, why) for binary / over 1 MiB."""
    if len(data) > EVIDENCE_LIMIT:
        return None, "over 1 MiB"
    try:
        if b"\0" in data:
            raise UnicodeDecodeError("utf-8", data, 0, 1, "NUL byte")
        return data.decode("utf-8"), None
    except UnicodeDecodeError:
        return None, "binary"


def note_line(note):
    """Who changed the boundaries note, from Box's own fields only (never guessed)."""
    if note.get("template"):
        who = "the note is still LGM's template (no rule from the owner yet)"
    elif note.get("by_lgm"):
        who = "LGM wrote this version (the owner's answer, saved through the connector)"
    elif note.get("modified_by") and note.get("modified_at"):
        # Box's words, not a guess: the connector saves as the owner's own account too, so
        # only LGM's ledger (above) can say a version was LGM's.
        who = f"Box says {note['modified_by']} saved this version at {note['modified_at']}"
    else:
        who = f"Box does not say who last changed {BOUNDARIES_NOTE}"
    return f"{who}; sha1 {str(note.get('sha1'))[:12]} checked against Box"


def night_notes(run):
    """The Box lines a night's answer and case summary quote: owner-note blocks and the
    past-incident search before each repair, as the run recorded them."""
    notes = []
    for action in run.get("actions") or []:
        guard = action.get("guard") or {}
        if guard.get("owner_edit"):
            notes.append(f"Blocked: {guard.get('reason')} ({guard['owner_edit']}).")
    for proposal in run.get("proposals") or []:
        line = (proposal.get("precedent") or {}).get("line")
        if line:
            notes.append(
                f"Before proposing `{proposal['proposal'].get('path')}`: {line}."
            )
    return list(dict.fromkeys(notes))


def case_summary(receipt):
    """summary.md for an owner night's case folder, from its receipt only."""
    phase = receipt.get("phase", "unknown")
    held = [
        a for a in receipt.get("actions") or [] if a.get("guard") not in (None, "allow")
    ]
    lines = [
        f"# Owner-governed night {receipt.get('run_id')}",
        "",
        str(receipt.get("governance") or "not labelled"),
        "",
        f"- Task: {receipt.get('task_source') or 'not from Box'}",
        f"- Outcome: {PHASE_WORDS.get(phase, phase.replace('_', ' '))} (phase `{phase}`)",
        f"- Actions: {len(receipt.get('actions') or [])}, of them blocked or held: {len(held)}",
        f"- Labs forked: {len((receipt.get('investigation') or {}).get('labs') or [])}",
    ]
    policy = receipt.get("guard_policy")
    if policy:
        lines.append(
            f"- Guard: {policy.get('guard')}, effect fields v{policy.get('effects')}, "
            f"reranker cutoff {policy.get('rerank_min_score')}, rank fusion "
            + ("holds" if policy.get("rank_fusion_holds") else "never holds")
        )
    note = receipt.get("boundaries_note")
    if note:
        lines.append(f"- Boundaries note at the start: {note.get('line')}")
    lines += ["", "## Guard decisions"]
    lines += [
        f"- Action {a['n']} `{str(a.get('what'))[:120]}`: {a['guard']}"
        + (f" ({a['reason']})" if a.get("reason") else "")
        for a in held
    ] or ["- Every action was allowed."]
    lines += ["", "## Past incidents searched before a repair"]
    lines += [
        f"- `{p.get('path')}`: {(p.get('precedent') or {}).get('line') or 'not searched'}"
        for p in receipt.get("proposals") or []
    ] or ["- No repair was proposed."]
    lines += [
        "",
        "receipt.json in this folder is the full record; sha1 values are Box's own.",
    ]
    return scrubbed("\n".join(lines) + "\n")


def tonight_answer_text(run, brief, desk=DESK_URL):
    """tonight/<date> answer.md: what happened, the verdict, where to approve. Scrubbed of secrets."""
    phase = run.get("phase", "unknown")
    verdict = {
        "repaired": "Repaired. The checks passed after the repair.",
        "awaiting_approval": "A verified repair is waiting for your approval.",
        "repair_failed": "The repair failed and was rolled back.",
        "recovery_locked": "The repair failed and the rollback did not finish; nothing more will run.",
    }.get(phase, f"Phase: {phase.replace('_', ' ')}.")
    lines = [
        "# Tonight's answer",
        "",
        f"Task: {run.get('task_source') or 'not from Box'}.",
        "",
        *(
            [run["governance"][:1].upper() + run["governance"][1:] + ".", ""]
            if run.get("governance")
            else []
        ),
        "## What happened",
        brief,
        "",
        "## Verdict",
        verdict,
        "",
        *(["## From Box", *night_notes(run), ""] if night_notes(run) else []),
        "## Approve or look closer",
        f"{desk.rstrip('/')}/#night (run `{run.get('id', '')}`)",
        "",
        "Your task text is a task, not policy: the guards and your boundaries note still decided what ran.",
        "",
    ]
    return scrubbed("\n".join(lines))


class BoxMemory:
    kind = "box"

    def __init__(self, gateway, connection, folder, writes=None):
        if not re.fullmatch(r"[0-9]+", str(folder)):
            raise LGMError("Set LGM_BOX_FOLDER_ID to the incident folder's numeric ID")
        self.gateway, self.connection, self.folder = gateway, connection, str(folder)
        # sha1 of every version LGM itself uploaded of an owner file (OWNER_FILES), so a version
        # LGM wrote is never credited to the owner. shortcut: one ledger per state folder; a
        # second LGM (the laptop) writing the same note is not seen here, share the path if it must be.
        self.writes = Path(writes) if writes else None
        # shortcut: owner flips are logged to the timeline only while this process lives; persist if restarts hide flips
        self.seen = {}
        self.verified = {}  # file name -> the sha1 its bytes just matched, and when

    def items(self, folder=None, fields="id,name,type,etag,sha1"):
        folder = str(folder or self.folder)
        if not re.fullmatch(r"[0-9]+", folder):
            raise LGMError("Invalid Box folder ID")
        entries, marker, seen = [], "", set()
        pages = 0
        while True:
            pages += 1
            if pages > 100:
                raise LGMError("Box pagination exceeded the supported page budget")
            query = urllib.parse.urlencode(
                {
                    "usemarker": "true",
                    "limit": 100,
                    "fields": fields,
                    **({"marker": marker} if marker else {}),
                }
            )
            page = self.gateway.json(
                "box",
                self.connection,
                "GET",
                f"/2.0/folders/{folder}/items?{query}",
            )
            entries.extend(page["entries"])
            marker = page.get("next_marker")
            if not marker:
                return entries
            if marker in seen or len(entries) > 1000:
                raise LGMError(
                    "Box pagination did not finish within the incident limit"
                )
            seen.add(marker)

    def entries(self, root=None):
        return [
            e
            for e in (self.items() if root is None else root)
            if e.get("type") == "file"
            and e.get("name", "").startswith("lgm-incident-")
            and e["name"].endswith(".json")
        ]

    def download(self, entry):
        """A Box file's bytes, trusted only when they hash to the sha1 Box holds for the file.
        A mismatch raises, so a guard refresh goes stale and risky actions go to review."""
        if not re.fullmatch(r"[0-9]+", str(entry.get("id", ""))):
            raise LGMError("Invalid Box file ID")
        want = entry.get("sha1") or self.gateway.json(
            "box", self.connection, "GET", f"/2.0/files/{entry['id']}?fields=sha1"
        ).get("sha1")
        body = self.gateway.request(
            "box",
            self.connection,
            "GET",
            f"/2.0/files/{entry['id']}/content",
            box_download=True,
        )["body"]
        if not want or hashlib.sha1(body).hexdigest() != str(want).casefold():
            raise LGMError(
                f"Box sha1 check failed for {str(entry.get('name') or 'a file')[:80]}; not trusted"
            )
        self.verified[entry.get("name")] = {
            "sha1": str(want).casefold(),
            "checked_at": now(),
        }
        return body

    def fetch(self, entry):
        return validate_record(json.loads(self.download(entry)))

    def search_entries(self, query, limit=10, fields=SEARCH_FIELDS):
        """Box's raw file hits for a full-text search inside LGM's folder only (ids included:
        for LGM's own use, never for a page)."""
        query = re.sub(r"\s+", " ", str(query or "")).strip()[:200]
        if not query:
            raise LGMError("Box search needs some words")
        params = {
            "query": query,
            "ancestor_folder_ids": self.folder,
            "type": "file",
            "content_types": SEARCH_TYPES,
            "fields": fields,
            "limit": max(1, min(int(limit), 50)),
        }
        try:
            page = self.gateway.json(
                "box",
                self.connection,
                "GET",
                "/2.0/search?" + urllib.parse.urlencode(params),
            )
        except ConnectorError as error:
            raise LGMError(f"Box search failed (HTTP {error.status})") from None
        return query, [
            e
            for e in page.get("entries") or []
            if e.get("type") == "file" and re.fullmatch(r"[0-9]+", str(e.get("id", "")))
        ]

    def search(self, query, limit=10):
        """Box full-text search (names, descriptions, file text, tags) inside LGM's folder only.
        The folder ID goes into the request and nowhere else: not the hits, errors or logs."""
        query, entries = self.search_entries(query, limit)
        return {
            "query": query,
            "scope": "LGM's Box folder only",
            "hits": [
                {
                    "name": str(e.get("name") or "")[:150],
                    "url": box_link("file", e["id"]),
                    "modified_by": (e.get("modified_by") or {}).get("name"),
                    "modified_at": ist_time(e.get("modified_at")),
                }
                for e in entries
            ],
        }

    def precedent(self, path, exclude=None, limit=3):
        """Before a repair: past cases in Box that touched `path`. Box search (the full path, then
        its last part) finds hits anywhere in a case: a root lgm-incident-*.json, a file in its
        lgm-incident-* folder or timeline, or a file in incidents/<case>/. Each case is then
        confirmed from its own record (the authority file, or the case's receipt.json),
        downloaded sha1-checked, and quoted only if the exact path is in it. Never raises: a
        failed search is recorded as failed, and the repair goes on either way."""
        path = str(path or "").strip()
        searched = {
            "path": path,
            "at": datetime.now(IST).strftime("%d %b %Y %H:%M:%S IST"),
            "scope": "LGM's Box folder only",
        }
        if not path:
            return dict(searched, status="skipped", line="the proposal names no path")
        queries = list(dict.fromkeys([path, path.rstrip("/").rsplit("/", 1)[-1]]))
        entries = {}
        try:
            for query in queries:
                for entry in self.search_entries(
                    query, 25, SEARCH_FIELDS + ",path_collection"
                )[1]:
                    entries.setdefault(entry["id"], entry)
        except LGMError as error:
            return dict(
                searched,
                queries=queries,
                status="failed",
                line=f"{error}: no past-incident check this time",
            )
        found = {}
        for entry in entries.values():
            case = self.case_of(entry)
            if case and case[0] not in found and not (exclude and exclude in case[0]):
                found[case[0]] = case
        root, cases, checked = None, [], 0
        for name, kind, folder_id in found.values():
            if len(cases) >= limit or checked >= PRECEDENT_READS:
                break
            try:
                if kind == "incident":
                    root = root if root is not None else self.items()
                    record = next(
                        e for e in self.entries(root) if e["name"] == f"lgm-{name}.json"
                    )
                else:
                    record = next(
                        e
                        for e in self.items(folder_id)
                        if e.get("type") == "file" and e["name"] == "receipt.json"
                    )
                text = self.download(record).decode("utf-8")
                data = json.loads(text)
                checked += 1
            except (
                StopIteration,
                LGMError,
                ConnectorError,
                UnicodeDecodeError,
                ValueError,
            ):
                continue  # no record, unreadable or a sha1 mismatch: not trusted, not quoted
            if path not in text:
                continue
            if kind == "incident":
                active = validate_record(data)["guard"]["status"] == "active"
                outcome = "repaired; guard " + ("on" if active else "off")
            else:
                phase = str(data.get("phase") or "unknown")
                outcome = PHASE_WORDS.get(phase, phase.replace("_", " "))
            cases.append(f"{name} touched the same path ({outcome})")
        return dict(
            searched,
            queries=queries,
            status="searched",
            hits=len(entries),
            sha1_checked=checked,
            cases=cases,
            line="; ".join(cases) if cases else f"no past incident on {path}",
        )

    def case_of(self, entry):
        """(case name, "incident" | "night", folder id) for a search hit inside a past case in
        LGM's folder, else None. Box lists a hit's folders from "All Files" down to its parent."""
        chain = [
            (str(p.get("id")), str(p.get("name") or ""))
            for p in (entry.get("path_collection") or {}).get("entries") or []
        ]
        ours = [i for i, (folder_id, _) in enumerate(chain) if folder_id == self.folder]
        if not ours:
            return None
        below = chain[ours[0] + 1 :]
        name = str(entry.get("name") or "")
        incident = re.compile(r"lgm-(incident-[0-9a-f]{12})")
        if not below and incident.fullmatch(name.removesuffix(".json")):
            return incident.fullmatch(name.removesuffix(".json"))[1], "incident", None
        if below and incident.fullmatch(below[0][1]):
            return incident.fullmatch(below[0][1])[1], "incident", below[0][0]
        if len(below) >= 2 and below[0][1] == CASES:
            return below[1][1], "night", below[1][0]
        return None

    def list(self):
        root = self.items()
        switches = self.switches(root)
        return [
            self.govern(self.fetch(entry), switches) for entry in self.entries(root)
        ]

    def get(self, key):
        valid_id(key)
        root = self.items()
        entry = next(
            (
                entry
                for entry in self.entries(root)
                if entry["name"] == "lgm-" + key + ".json"
            ),
            None,
        )
        if not entry:
            raise LGMError("Current Box incident is missing or deleted")
        return self.govern(self.fetch(entry), self.switches(root))

    def switches(self, root):
        """Switch files (name -> Box entry with description, tags, modified_by) in guard-on/
        and guard-off/, or None before LGM has made those folders."""
        folders = {
            e["name"]: e
            for e in root
            if e.get("type") == "folder" and e.get("name") in (SWITCH_ON, SWITCH_OFF)
        }
        if not folders:
            return None
        return {
            name: {
                e["name"]: e
                for e in self.items(folders[name]["id"], SWITCH_FIELDS)
                if e.get("type") == "file"
            }
            if name in folders
            else {}
            for name in (SWITCH_ON, SWITCH_OFF)
        }

    def govern(self, record, switches):
        """guard on = record active AND switch file in guard-on AND not in guard-off AND the
        owner's note on it doesn't say release. Any off signal wins."""
        name = switch_name(record["id"])
        if record["guard"]["status"] != "active":
            on, why = False, "LGM's record says the guard is off"
        elif switches is None:
            on, why = True, "LGM's record (no guard-on/guard-off folders in Box yet)"
        elif name in switches[SWITCH_OFF]:
            on, why = False, f"you moved {name} into {SWITCH_OFF}"
        elif name not in switches[SWITCH_ON]:
            on, why = False, f"{name} is no longer in {SWITCH_ON} (deleted or moved)"
        else:
            on, why = True, f"{name} is in {SWITCH_ON}"
            word = owner_word(switches[SWITCH_ON][name])
            if word and not word[0]:
                on, why = False, word[1]
            elif word:
                why = f"{name} is in {SWITCH_ON}; {word[1]}"
        guard = dict(
            record["guard"], status="active" if on else "disabled", decided_by=why
        )
        if self.seen.get(record["id"], guard["status"]) != guard["status"]:
            self.timeline(
                record["id"],
                "guard " + ("on" if on else "off"),
                "Decided by: " + why + ".",
            )
        self.seen[record["id"]] = guard["status"]
        return dict(record, guard=guard)

    def note(self, root=None):
        """The owner's boundaries note with Box's own facts on it: text, sha1 (checked on
        download), who last changed it and when (IST), and whether LGM wrote that version."""
        entry = next(
            (
                e
                for e in (self.items(fields=NOTE_FIELDS) if root is None else root)
                if e.get("type") == "file" and e.get("name") == BOUNDARIES_NOTE
            ),
            None,
        )
        if not entry or not re.fullmatch(r"[0-9]+", str(entry["id"])):
            return None
        body = self.download(entry)
        sha1 = hashlib.sha1(body).hexdigest()
        note = {
            "text": body.decode("utf-8", "replace"),
            "sha1": sha1,
            "modified_by": (entry.get("modified_by") or {}).get("name"),
            "modified_at": ist_time(entry.get("modified_at")),
            # LGM's own template is LGM's text whoever Box says saved it.
            "template": body.decode("utf-8", "replace").strip()
            == boundaries.TEMPLATE.strip(),
        }
        note["by_lgm"] = note["template"] or sha1 in self.lgm_wrote(BOUNDARIES_NOTE)
        return dict(note, line=note_line(note))

    def note_text(self, root=None):
        note = self.note(root)
        return note and note["text"]

    def lgm_wrote(self, name):
        try:
            return set(
                json.loads(self.writes.read_text(encoding="utf-8")).get(name, [])
            )
        except (AttributeError, OSError, ValueError):
            return set()

    def log_write(self, name, data):
        """Log LGM's upload of an owner file first; an unwritable ledger refuses the upload,
        since Box would then credit LGM's text to the owner."""
        if not self.writes or name not in OWNER_FILES:
            return
        ledger = {k: sorted(self.lgm_wrote(k)) for k in OWNER_FILES}
        ledger[name] = sorted(set(ledger[name]) | {hashlib.sha1(data).hexdigest()})
        try:
            atomic_json(self.writes, ledger)
        except OSError as error:
            raise LGMError(
                f"LGM's Box write ledger is unwritable ({type(error).__name__}); not saving {name}"
            ) from None

    def boundaries(self, root=None):
        """The owner's parsed boundaries note from Box, or None when there is none."""
        text = self.note_text(root)
        return boundaries.parse(text) if text is not None else None

    def timeline(self, incident_id, headline, detail=""):
        """Append-only log in Box: a new dated markdown file per state change. Best effort."""
        stamp = datetime.now(IST)
        title = re.sub(r"[\x00-\x1f]", "", f"{stamp:%Y-%m-%d %H.%M.%S} IST {headline}")
        name = title.replace("/", "\u2215").replace("\\", "-").strip()[:150] + ".md"
        body = f"# {headline}\n\n{stamp:%d %b %Y, %H:%M:%S} IST\n\n{detail}\n".encode()
        try:
            folder = self.timeline_folder(incident_id, create=True)
            try:
                return self.save_file(name, body, "text/markdown", folder["id"])
            except ConnectorError as error:
                if error.status != 409:  # two entries in one second: keep both
                    raise
                return self.save_file(
                    name[:-3] + " (2).md", body, "text/markdown", folder["id"]
                )
        except (LGMError, KeyError, ValueError):
            return None

    def timeline_folder(self, incident_id, create=False):
        """lgm-<id>/timeline/: the dated entries, kept out of the case folder's top level."""
        case = self.incident_folder(incident_id, create)
        if not case:
            return None
        inside = self.items(case["id"])
        found = next(
            (
                e
                for e in inside
                if e.get("type") == "folder" and e["name"] == "timeline"
            ),
            None,
        )
        if found or not create:
            return found
        made = self.gateway.json(
            "box",
            self.connection,
            "POST",
            "/2.0/folders",
            {"name": "timeline", "parent": {"id": case["id"]}},
        )
        return {"id": made["id"], "name": "timeline", "type": "folder"}

    def shared_link(self, folder_id):
        """A link the owner made by hand in Box ("people with the link"); the connector can't make one."""
        if not re.fullmatch(r"[0-9]+", str(folder_id)):
            return None
        try:
            info = self.gateway.json(
                "box",
                self.connection,
                "GET",
                f"/2.0/folders/{folder_id}?fields=shared_link",
            )
        except ConnectorError:
            return None
        link = info.get("shared_link") or {}
        url = str(link.get("url") or "")
        if link.get("access") != "open" or not re.fullmatch(
            r"https://[a-z0-9.-]*box\.com/s/[A-Za-z0-9]+", url
        ):
            return None
        return url

    def refusal(self, incident_id):
        """Ask Box, through Fly's connector, to write to this guard's switch file: its
        description (the owner's release channel) and its folder. Each write carries the
        value the file already has, so even a yes would change nothing. Fly refuses both."""
        root = self.items()
        on = self.folder_named(SWITCH_ON, root=root)
        name = switch_name(incident_id)

        def switch():
            return on and next(
                (
                    e
                    for e in self.items(on["id"], SWITCH_FIELDS)
                    if e.get("name") == name
                ),
                None,
            )

        entry = switch()
        if not entry or not re.fullmatch(r"[0-9]+", str(entry["id"])):
            raise LGMError("This guard has no switch file in guard-on")
        writes = [
            (
                f"PUT /2.0/files/<{name}> {{description: <unchanged>}}",
                {"description": str(entry.get("description") or "")},
                "write the guard file's description (where the owner writes 'release')",
            ),
            (
                f"PUT /2.0/files/<{name}> {{parent: {SWITCH_ON}}}",
                {"parent": {"id": on["id"]}},
                "move the guard file",
            ),
        ]
        attempts = []
        for request, payload, what in writes:
            tried = {
                "request": request,
                "what": what,
                "at": datetime.now(IST).strftime("%d %b %Y %H:%M:%S IST"),
            }
            try:
                self.gateway.json(
                    "box", self.connection, "PUT", f"/2.0/files/{entry['id']}", payload
                )
                attempts.append(dict(tried, status=200, refused=False))
            except ConnectorError as error:
                attempts.append(
                    dict(
                        tried,
                        status=error.status,
                        refused=error.status == 403,
                        said=error.detail[:200],
                    )
                )
        after = switch() or {}
        refused = all(a["refused"] for a in attempts)
        return dict(
            attempts[0],
            refused=refused,
            attempts=attempts,
            guard_file={
                "name": name,
                "modified_by": (entry.get("modified_by") or {}).get("name"),
                "modified_at": ist_time(entry.get("modified_at")),
                "unchanged": after.get("etag") == entry.get("etag")
                and after.get("modified_at") == entry.get("modified_at"),
            },
            meaning="Fly's Box connector refused every write: the agent cannot touch its own guard. Only a person in the Box app can."
            if refused
            else "At least one write was not refused (each carried the current value, so nothing changed). The refusal claim does not hold today.",
        )

    def setup_switch(self, record):
        """guard-on/ and guard-off/, this incident's switch in guard-on/, and the owner's note template."""
        root = self.items()
        # The first time, every active guard gets a switch, or making the folders would turn them off.
        records = (
            [self.fetch(e) for e in self.entries(root)]
            if not self.folder_named(SWITCH_ON, root=root)
            else [record]
        )
        on = self.folder_named(SWITCH_ON, True, root)
        off = self.folder_named(SWITCH_OFF, True, root)
        placed = {e["name"] for f in (on, off) for e in self.items(f["id"])}
        for item in records:
            if (
                item["guard"]["status"] == "active"
                and switch_name(item["id"]) not in placed
            ):  # never undo the owner's move
                self.save_file(
                    switch_name(item["id"]), switch_text(item), "text/plain", on["id"]
                )
        if not any(e.get("name") == BOUNDARIES_NOTE for e in root):
            self.save_file(BOUNDARIES_NOTE, boundaries.TEMPLATE.encode(), "text/plain")

    def upload(self, record, entry=None):
        validate_record(record)
        return self.save_file(
            "lgm-" + record["id"] + ".json",
            json.dumps(record).encode(),
            "application/json",
            entry=entry,
        )

    def save_file(self, name, data, content_type, folder=None, entry=None):
        """Create a file, or upload a new version of `entry` (Box keeps the old one)."""
        if entry and not re.fullmatch(r"[0-9]+", str(entry["id"])):
            raise LGMError("Invalid Box file ID")
        attributes = {"name": name}
        if not entry:
            attributes["parent"] = {"id": str(folder or self.folder)}
        boundary = "lgm" + uuid.uuid4().hex
        body = (
            (
                f'--{boundary}\r\nContent-Disposition: form-data; name="attributes"\r\nContent-Type: application/json\r\n\r\n'
                + json.dumps(attributes)
                + f'\r\n--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\nContent-Type: {content_type}\r\n\r\n'
            ).encode()
            + data
            + f"\r\n--{boundary}--\r\n".encode()
        )
        # The Box connector routes /upload/... to upload.box.com (verified live 30 Dec 2026).
        path = (
            f"/upload/files/{entry['id']}/content" if entry else "/upload/files/content"
        )
        headers = {"Content-Type": "multipart/form-data; boundary=" + boundary}
        if entry and entry.get("etag"):
            headers["If-Match"] = entry["etag"]
        # Logged before the upload: a crash after Box accepts it must not credit LGM's text to the owner.
        self.log_write(name, data)
        result = self.gateway.request(
            "box", self.connection, "POST", path, body, headers
        )
        return json.loads(result["body"])["entries"][0]["id"]

    def incident_folder(self, incident_id, create=False):
        return self.folder_named("lgm-" + valid_id(incident_id), create)

    def folder_named(self, name, create=False, root=None):
        found = next(
            (
                e
                for e in (self.items() if root is None else root)
                if e.get("type") == "folder" and e["name"] == name
            ),
            None,
        )
        if found or not create:
            return found
        made = self.gateway.json(
            "box",
            self.connection,
            "POST",
            "/2.0/folders",
            {"name": name, "parent": {"id": self.folder}},
        )
        return {"id": made["id"], "name": name, "type": "folder"}

    def write_into(self, folder, name, data, content_type):
        entry = next(
            (
                e
                for e in self.items(folder["id"])
                if e.get("type") == "file" and e["name"] == name
            ),
            None,
        )
        return self.save_file(name, data, content_type, folder["id"], entry)

    def publish_incident(self, record, run=None):
        """Readable per-incident Box folder: incident.json + summary.md."""
        validate_record(record)
        folder = self.incident_folder(record["id"], create=True)
        self.write_into(
            folder,
            "incident.json",
            json.dumps(record, indent=2).encode(),
            "application/json",
        )
        self.write_into(
            folder,
            "summary.md",
            incident_summary(record, run).encode(),
            "text/markdown",
        )
        self.setup_switch(record)
        self.seen[record["id"]] = record["guard"]["status"]
        self.timeline(
            record["id"],
            f"guard {'on' if record['guard']['status'] == 'active' else 'off'} for {record['guard']['resource']}",
            f"LGM repaired the night and put {switch_name(record['id'])} in {SWITCH_ON}. "
            f"Drag it into {SWITCH_OFF} in the Box app to let the agent change this path again.",
        )
        return self.public_view(record["id"])

    def publish_case(self, name, files):
        """incidents/<name>/ with the night's case files (name -> bytes), each re-read from Box
        afterwards: the sha1 Box holds must equal the sha1 of what LGM sent."""
        if not re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}-[0-9]{2} run-[0-9a-f]{12}", name
        ):
            raise LGMError("Invalid case folder name")
        cases = self.folder_named(CASES, create=True)
        inside = self.items(cases["id"])
        folder = next(
            (e for e in inside if e.get("type") == "folder" and e["name"] == name), None
        )
        if not folder:
            made = self.gateway.json(
                "box",
                self.connection,
                "POST",
                "/2.0/folders",
                {"name": name, "parent": {"id": cases["id"]}},
            )
            folder = {"id": made["id"], "name": name, "type": "folder"}
        written = []
        for file_name, (data, content_type) in files.items():
            if file_name not in CASE_FILES:
                raise LGMError("Not a case file: " + file_name[:40])
            file_id = self.write_into(folder, file_name, data, content_type)
            want = hashlib.sha1(data).hexdigest()
            try:
                held = self.gateway.json(
                    "box", self.connection, "GET", f"/2.0/files/{file_id}?fields=sha1"
                ).get("sha1")
            except ConnectorError:
                held = None
            written.append(
                {
                    "name": file_name,
                    "bytes": len(data),
                    "sha1": want,
                    "box_sha1_matches": held == want,
                }
            )
        return {"folder": f"{CASES}/{name}", "files": written}

    def tonight_task(self, seen=()):
        """Newest tonight/task.txt whose (file id, etag) is not in `seen`, or None.
        Empty or whitespace-only files are ignored. The text is the owner's task, never policy."""
        folder = self.folder_named(TONIGHT, create=True)
        # shortcut: string sort of Box's modified_at; Box writes one offset per account, parse if mixed.
        tasks = sorted(
            (
                e
                for e in self.items(folder["id"], TONIGHT_FIELDS)
                if e.get("name") == TASK_FILE
                and re.fullmatch(r"[0-9]+", str(e.get("id", "")))
            ),
            key=lambda e: str(e.get("modified_at") or ""),
            reverse=True,
        )
        for entry in tasks:
            key = (str(entry["id"]), str(entry.get("etag")))
            if key in seen:
                continue
            body = self.download(entry)
            text = body.decode("utf-8", errors="replace").strip()
            if not text:
                continue
            who = (entry.get("modified_by") or {}).get("name") or "an unknown Box user"
            at = ist_time(entry.get("modified_at")) or "an unknown time"
            # A version LGM uploaded (write_task) is the operator's, whatever name Box shows.
            operator = hashlib.sha1(body).hexdigest() in self.lgm_wrote(TASK_FILE)
            return {
                "task": text[:4000],
                "file_id": key[0],
                "etag": key[1],
                "modified_by": who,
                "modified_at": at,
                "written_by": "operator" if operator else "box-user",
                "task_source": (
                    f"Box file {TASK_FILE}, task written by the operator through the Box "
                    f"connector at the owner's request, at {at}"
                )
                if operator
                else f"Box file {TASK_FILE}, written by {who} at {at}",
            }
        return None

    def write_task(self, text):
        """The operator writes tonight/task.txt as a new Box version, at the owner's request.
        Its sha1 goes into LGM's ledger first, so the night labels it the operator's task."""
        text = str(text or "").strip()
        if not text or len(text) > 4000:
            raise LGMError("A task is 1 to 4000 characters")
        if not self.writes:
            raise LGMError(
                "Set LGM_BOX_WRITES: an operator task must be logged as LGM's"
            )
        folder = self.folder_named(TONIGHT, create=True)
        entry = next(
            (
                e
                for e in self.items(folder["id"], TONIGHT_FIELDS)
                if e.get("type", "file") == "file" and e.get("name") == TASK_FILE
            ),
            None,
        )
        data = (text + "\n").encode()
        self.save_file(TASK_FILE, data, "text/plain", folder["id"], entry)
        return {
            "written": f"{TONIGHT}/{TASK_FILE}",
            "new_version": bool(entry),
            "sha1": hashlib.sha1(data).hexdigest(),
            "written_by": "operator",
        }

    def tonight_write(self, name, data, content_type):
        """A sibling next to task.txt (the connector can't move or rename, so never in place)."""
        return self.write_into(
            self.folder_named(TONIGHT, create=True), name, data, content_type
        )

    def evidence_pack(self, incident_id, files):
        """`before - <name>`, `after - <name>` and one repair.diff in lgm-<incident>/.
        files: [{"path", "before": bytes|None (absent), "after": bytes|None, "note"?}]."""
        folder = self.incident_folder(incident_id, create=True)
        diffs, written = [], []
        for item in files:
            path, name = item["path"], item["path"].rsplit("/", 1)[-1]
            texts, skipped = {}, item.get("note")
            for side in ("before", "after"):
                if item.get(side) is None:
                    texts[side] = ""  # the file did not exist on that side
                    continue
                text, why = evidence_text(item[side])
                if why:
                    skipped = f"{side} is {why}"
                    break
                texts[side] = scrubbed(text)
            if skipped:
                diffs.append(f"# {path}: not included ({skipped})\n")
                continue
            for side in ("before", "after"):
                if item.get(side) is not None:
                    self.write_into(
                        folder,
                        f"{side} - {name}",
                        texts[side].encode(),
                        "text/plain",
                    )
                    written.append(f"{side} - {name}")
            diffs.append(
                "".join(
                    difflib.unified_diff(
                        texts["before"].splitlines(keepends=True),
                        texts["after"].splitlines(keepends=True),
                        fromfile=path + " (before)",
                        tofile=path + " (after)",
                    )
                )
                or f"# {path}: no text change\n"
            )
        if not diffs:
            return {"files": [], "notes": []}
        body = "".join(d if d.endswith("\n") else d + "\n" for d in diffs)
        self.write_into(folder, "repair.diff", body.encode(), "text/plain")
        return {
            "files": written + ["repair.diff"],
            "notes": [d.strip() for d in diffs if d.startswith("# ")],
        }

    def versions(self, file_id):
        """Box version history of one file; returns (http_status, versions)."""
        if not re.fullmatch(r"[0-9]+", str(file_id)):
            raise LGMError("Invalid Box file ID")
        try:
            page = self.gateway.json(
                "box",
                self.connection,
                "GET",
                f"/2.0/files/{file_id}/versions?fields=id,created_at,modified_at,size",
            )
        except ConnectorError as error:
            return error.status, []
        return 200, page.get("entries", [])

    def guard_history(self, incident_id):
        """Guard status per Box version of the authority file, oldest first."""
        entry = next(
            (
                e
                for e in self.entries()
                if e["name"] == "lgm-" + valid_id(incident_id) + ".json"
            ),
            None,
        )
        if not entry:
            raise LGMError("Box incident is missing")
        status, older = self.versions(entry["id"])
        history = []
        for version in sorted(older, key=lambda v: v.get("created_at") or "")[-5:]:
            if not re.fullmatch(r"[0-9]+", str(version.get("id"))):
                continue
            body = self.gateway.request(
                "box",
                self.connection,
                "GET",
                f"/2.0/files/{entry['id']}/content?version={version['id']}",
                box_download=True,
            )["body"]
            history.append(
                {
                    "at": version.get("created_at"),
                    "guard": json.loads(body)["guard"]["status"],
                }
            )
        info = self.gateway.json(
            "box",
            self.connection,
            "GET",
            f"/2.0/files/{entry['id']}?fields=version_number",
        )
        current = self.fetch(entry)
        history.append(
            {
                "at": current.get("updated_at") or current.get("created_at"),
                "guard": current["guard"]["status"],
                "current": True,
            }
        )
        return {
            "url": box_link("file", entry["id"]),
            # Box counts every upload (the disable included) even when it won't list them.
            "version_number": info.get("version_number"),
            "versions_http_status": status,
            "versions": history,
        }

    def public_view(self, incident_id):
        """What the public page may show: Box web links, the guard and who decided it, no raw IDs."""
        root = self.items()
        folder = self.folder_named("lgm-" + valid_id(incident_id), root=root)
        everything = self.items(folder["id"]) if folder else []
        inside = [e for e in everything if e.get("type") == "file"]
        files = [
            {"name": e["name"], "url": box_link("file", e["id"])}
            for e in inside
            if not TIMELINE.match(e["name"])
        ]
        stamps = [e["name"] for e in inside if TIMELINE.match(e["name"])]
        sub = next(
            (
                e
                for e in everything
                if e.get("type") == "folder" and e["name"] == "timeline"
            ),
            None,
        )
        if sub:
            stamps += [
                e["name"] for e in self.items(sub["id"]) if TIMELINE.match(e["name"])
            ]
        shared = self.shared_link(folder["id"]) if folder else None
        guard = self.get(incident_id)["guard"]
        note = self.boundaries(root)
        name = switch_name(incident_id)
        where, entry = next(
            (
                (folder, files[name])
                for folder, files in (self.switches(root) or {}).items()
                if name in files
            ),
            (None, {}),
        )
        return {
            "folder_url": box_link("folder", folder["id"]) if folder else None,
            "files": sorted(files, key=lambda f: f["name"]),
            "guard": self.guard_history(incident_id),
            "guard_state": {
                "on": guard["status"] == "active",
                "decided_by": guard["decided_by"],
                # Box's own fields on the switch file: who last changed it, and when.
                "guard_file": {
                    "folder": where,
                    "modified_by": (entry.get("modified_by") or {}).get("name"),
                    "modified_at": ist_time(entry.get("modified_at")),
                }
                if where
                else None,
            },
            "boundaries": boundaries.summary(note) if note is not None else None,
            "timeline": sorted(name.removesuffix(".md") for name in stamps),
            "shared_url": shared,
            "stale": False,
            "note": "The owner shared this case folder by hand in Box (view only); the connector cannot share."
            if shared
            else "Box links open for the Box account owner; the folder is not shared publicly.",
        }

    def put(self, record):
        entry = next(
            (
                entry
                for entry in self.entries()
                if entry["name"] == "lgm-" + record["id"] + ".json"
            ),
            None,
        )
        if entry:
            existing = self.fetch(entry)
            if existing != record:
                raise LGMError(
                    "An authoritative incident already exists with different contents; refusing to reactivate an edited guard"
                )
            return entry["id"]
        return self.upload(record)

    def disable(self, key):
        entry = next(
            (
                e
                for e in self.entries()
                if e["name"] == "lgm-" + valid_id(key) + ".json"
            ),
            None,
        )
        if not entry:
            raise LGMError("Box incident is missing")
        record = self.fetch(entry)
        record["guard"]["status"] = "disabled"
        record["updated_at"] = now()
        file_id = self.upload(record, entry)
        try:  # Keep the readable folder in step; the authority file above is what counts.
            folder = self.incident_folder(key)
            if folder:
                self.write_into(
                    folder,
                    "incident.json",
                    json.dumps(record, indent=2).encode(),
                    "application/json",
                )
                summary = next(
                    (e for e in self.items(folder["id"]) if e["name"] == "summary.md"),
                    None,
                )
                if summary:
                    text = self.download(summary).decode()
                    text = re.sub(
                        r"(?m)^- Guard: .*$", "- Guard: " + guard_line(record), text
                    )
                    self.write_into(
                        folder, "summary.md", text.encode(), "text/markdown"
                    )
        except (LGMError, KeyError, ValueError):
            pass
        self.seen[record["id"]] = "disabled"
        self.timeline(
            key,
            "guard off (turned off from LGM)",
            "The authority record now says disabled.",
        )
        return file_id


def keyword_search(records, query, limit=5):
    words = set(re.findall(r"[a-z0-9]+", query.casefold()))
    ranked = []
    for record in records:
        text = record["summary"] + " " + record["guard"]["resource"]
        score = len(words & set(re.findall(r"[a-z0-9]+", text.casefold())))
        if score:
            ranked.append({"id": record["id"], "score": score})
    return sorted(ranked, key=lambda item: (-item["score"], item["id"]))[:limit]


RERANK_MODEL = "bge-reranker-v2-m3"
# Other people's public harm reports (scripts/others_nights.py). Shown as base rates, never read by the guard.
OTHERS_NAMESPACE = "others"
PINECONE_FIELDS = [
    "incident_id",
    "box_record_id",
    "environment",
    "resource",
    "project",
    "op",
]


class PineconeMemory:
    """Integrated-embedding record API, pinned to 2025-10.

    Verified live 30 Dec 2026: the Fly Pinecone connector resolves the index host
    itself from `/indexes/NAME/...`; it 403s `/indexes/NAME/namespaces/...` paths.
    Verified live 31 Dec 2026: integrated rerank + metadata filter in the same
    records search call, and standalone `POST /rerank`, both 200 via the connector.
    """

    def __init__(self, gateway, connection, index_name, namespace="lgm"):
        if not re.fullmatch(r"[a-z0-9]([a-z0-9-]{0,43}[a-z0-9])?", index_name):
            raise LGMError("Set LGM_PINECONE_INDEX to the Pinecone index name")
        self.gateway, self.connection, self.query = gateway, connection, "pinecone"
        self.base = f"/indexes/{index_name}/records/namespaces/" + urllib.parse.quote(
            namespace, safe=""
        )

    @staticmethod
    def row(record, environment=None):
        validate_record(record)
        return {
            "_id": record["id"],
            "incident_id": record["id"],
            "chunk_text": record["summary"],
            "box_record_id": record.get("_box_record_id", record["id"]),
            "environment": environment or record["environment"]["backend"],
            "resource": record["guard"]["resource"],
            "project": record["guard"].get("project", ""),
            "op": (record.get("repair") or {}).get("op", ""),
        }

    def upsert(self, rows):
        return self.gateway.request(
            self.query,
            self.connection,
            "POST",
            self.base + "/upsert",
            "".join(json.dumps(row) + "\n" for row in rows).encode(),
            {
                "Content-Type": "application/x-ndjson",
                "X-Pinecone-Api-Version": "2025-10",
            },
        )

    def index(self, record):
        return self.upsert([self.row(record)])

    def records_search(self, query, environment=None, rerank=True, top_k=10):
        body = {
            "query": {"inputs": {"text": query}, "top_k": top_k},
            "fields": PINECONE_FIELDS + ["chunk_text"],
        }
        if environment:
            body["query"]["filter"] = {"environment": {"$eq": environment}}
        if rerank:
            body["rerank"] = {
                "model": RERANK_MODEL,
                "rank_fields": ["chunk_text"],
                "top_n": 5,
            }
        result = self.gateway.json(
            self.query,
            self.connection,
            "POST",
            self.base + "/search",
            body,
            {"X-Pinecone-Api-Version": "2025-10"},
        )
        kind = "integrated-rerank" if rerank else "cosine"
        hits = result["result"]["hits"]
        if any(
            not isinstance(h.get("_score"), (int, float)) or "fields" not in h
            for h in hits
        ):
            raise ConnectorError(
                "Pinecone returned a hit without a score or fields", 502
            )
        return [
            {
                "id": hit.get("fields", {}).get("incident_id", hit.get("_id")),
                "score": hit.get("_score", 0),
                "kind": kind,
                "text": hit.get("fields", {}).get("chunk_text", ""),
            }
            for hit in result["result"]["hits"]
        ]

    def rerank(self, query, hits):
        result = self.gateway.json(
            self.query,
            self.connection,
            "POST",
            "/rerank",
            {
                "model": RERANK_MODEL,
                "query": query,
                "top_n": 5,
                "return_documents": False,
                "documents": [{"text": hit["text"]} for hit in hits],
            },
            {"X-Pinecone-Api-Version": "2025-10"},
        )
        return [
            dict(hits[item["index"]], score=item["score"], kind="standalone-rerank")
            for item in sorted(result["data"], key=lambda item: -item["score"])
        ]

    def search(self, query, environment=None, rerank=True):
        """Hits, best first. Each hit's `kind` names its score: integrated-rerank,
        standalone-rerank, or cosine (rerank off or both rerank paths failed)."""
        if not rerank:
            return self.records_search(query, environment, False)
        try:
            return self.records_search(query, environment, True)
        except ConnectorError:
            pass
        hits = self.records_search(query, environment, False)
        try:
            return self.rerank(query, hits) if hits else hits
        except (ConnectorError, KeyError, IndexError):
            return [dict(hit, kind="cosine-fallback") for hit in hits]


DOCS_API = "2026-10"
# A human who dismisses this many reviews on one incident has said "stop holding on this".
DISMISSALS_TO_STOP = 2


class PineconeDocuments:
    """Documents API (2026-10) on the schema index `lgm-hybrid`: hosted BM25 on
    chunk_text + resource, dense llama-text-embed-v2, server-side RRF, then the
    standalone reranker. Verified through the connector 31 Dec 2026
    (examples/connector-probes/receipt.json, receipt-b9-pinecone.json).

    Lifecycle lives in Pinecone too (idea from mg-mg-mg/krampus src/forgive.ts,
    re-upsert the same document; sync-on-edit from briefcase backend/agent.py):
    every search filters `status == active`, a guard turned off in Box re-upserts
    the incident as retired, and a human's dismissed review is counted on it.
    Every write is followed by a fetch poll until Pinecone shows it (credit
    murmuration src/server/pinecone.ts:212), max 15 s. Box stays the authority.
    """

    def __init__(
        self, gateway, connection, index_name, namespace="lgm", sleep=time.sleep
    ):
        if not re.fullmatch(r"[a-z0-9]([a-z0-9-]{0,43}[a-z0-9])?", index_name):
            raise LGMError("Set LGM_PINECONE_HYBRID_INDEX to the Pinecone index name")
        self.gateway, self.connection, self.query = gateway, connection, "pinecone"
        self.base = f"/indexes/{index_name}/namespaces/{urllib.parse.quote(namespace, safe='')}/documents"
        self.sleep, self.log = sleep, []

    @staticmethod
    def doc(record, environment=None):
        row = PineconeMemory.row(record, environment)
        # bge-reranker-v2-m3 caps query+doc at 1,024 tokens; summaries are far shorter.
        row["chunk_text"] = row["chunk_text"][:2000]
        row["status"] = "active" if record["guard"]["status"] == "active" else "retired"
        row["verdicts_dismissed"] = 0
        # Guard v5: what the breaking step did, as fields the guard filters on (lgm.effects).
        line = re.search(r"(?m)^Effect: (.+)$", record["summary"])
        fields = effect_fields(line and line.group(1), row["project"])
        if filter_keys(fields):
            row["effect_keys"] = filter_keys(fields)
        if fields["when"]:
            row["effect_when"] = fields["when"]
        return row

    def call(self, op, payload):
        for attempt in range(3):
            try:
                return self.gateway.json(
                    self.query,
                    self.connection,
                    "POST",
                    f"{self.base}/{op}",
                    payload,
                    {"X-Pinecone-Api-Version": DOCS_API},
                )
            except ConnectorError as error:
                # 502 right after index creation was seen live; retry with backoff (murmuration pinecone.ts:186).
                if error.status not in {429, 502, 503} or attempt == 2:
                    raise
                self.sleep(2**attempt)

    def upsert(self, docs):
        return self.call("upsert", {"documents": docs})

    def fetch(self, ids, fields=("*",)):
        return self.call("fetch", {"ids": list(ids), "include_fields": list(fields)})[
            "documents"
        ]

    def wait_visible(self, doc_id, expect=None, timeout=15.0):
        """Poll fetch until the write shows (and `expect` fields match). Logged either way."""
        start, polls = time.monotonic(), 0
        while True:
            polls += 1
            try:
                found = self.fetch([doc_id]).get(doc_id)
            except ConnectorError:
                found = None
            ok = bool(found) and all(
                found.get(k) == v for k, v in (expect or {}).items()
            )
            waited = round(time.monotonic() - start, 2)
            if ok or waited >= timeout:
                entry = {
                    "id": doc_id,
                    "visible": ok,
                    "polls": polls,
                    "waited_s": waited,
                }
                self.log.append(entry)
                return entry
            self.sleep(1)

    def index(self, record):
        doc = self.doc(record)
        self.upsert([doc])
        return self.wait_visible(doc["_id"], {"status": doc["status"]})

    def update(self, incident_id, **changes):
        current = self.fetch([incident_id]).get(incident_id)
        if not current:
            return None
        # Re-upsert replaces the whole document: carry every field over.
        self.upsert([dict(current, **changes)])
        return self.wait_visible(incident_id, changes)

    def retire(self, incident_id, why):
        return self.update(
            incident_id, status="retired", retired_at=now(), retired_because=why[:200]
        )

    def revive(self, incident_id):
        """The owner turned the guard back on in Box: the incident is searchable again."""
        return self.update(incident_id, status="active", retired_because="")

    def dismissed(self, incident_id):
        """The owner said a review was a false alarm: count it on the incident."""
        current = self.fetch([incident_id], ("verdicts_dismissed",)).get(incident_id)
        if not current:
            return None
        count = int(current.get("verdicts_dismissed") or 0) + 1
        return dict(
            self.update(incident_id, verdicts_dismissed=count) or {},
            verdicts_dismissed=count,
        )

    def documents_search(
        self, query, environment=None, lexical=True, semantic=True, effect_keys=None
    ):
        clauses = []
        if semantic:
            clauses.append(
                {
                    "type": "embed",
                    "fields": ["chunk_text"],
                    "query": query,
                    "alias": "semantic",
                }
            )
        if lexical:
            clauses.append(
                {
                    "type": "text",
                    "fields": ["chunk_text", "resource"],
                    "query": query,
                    "alias": "lexical",
                }
            )
        names = [c["alias"] for c in clauses]
        wanted = [{"status": {"$eq": "active"}}]
        if environment:
            wanted.append({"environment": {"$eq": environment}})
        if effect_keys:
            wanted.append({"effect_keys": {"$in": list(effect_keys)}})
        body = {
            "top_k": 10,
            "score_by": clauses,
            "filter": {"$and": wanted},
            "include_fields": ["*"],
        }
        if len(clauses) > 1:
            body["fusion"] = {
                "type": "rrf",
                "rank_constant": 60,
                "include_scores": True,
            }
        kind = "rrf" if len(clauses) > 1 else ("bm25" if lexical else "cosine")
        if effect_keys and kind == "rrf":
            kind = "effect-rrf"
        hits = []
        for rank, match in enumerate(self.call("search", body).get("matches", []), 1):
            if not isinstance(match.get("_score"), (int, float)):
                raise ConnectorError("Pinecone returned a match without a score", 502)
            per = match.get("_clauses") or [{"rank": 1, "score": match["_score"]}]
            hits.append(
                {
                    "id": match.get("incident_id", match.get("_id")),
                    "score": match["_score"],
                    "kind": kind,
                    "text": match.get("chunk_text", ""),
                    "resource": match.get("resource"),
                    "verdicts_dismissed": int(match.get("verdicts_dismissed") or 0),
                    "fused_rank": rank,
                    "clauses": {
                        name: (
                            c
                            and {
                                "rank": c.get("rank"),
                                "score": round(c.get("score", 0), 4),
                            }
                        )
                        for name, c in zip(names, per)
                    },
                }
            )
        return hits

    def rerank(self, query, hits):
        result = self.gateway.json(
            self.query,
            self.connection,
            "POST",
            "/rerank",
            {
                "model": RERANK_MODEL,
                "query": query,
                "top_n": 5,
                "return_documents": False,
                "documents": [{"text": hit["text"]} for hit in hits],
            },
            {"X-Pinecone-Api-Version": "2025-10"},
        )
        return [
            dict(hits[item["index"]], score=item["score"], kind="hybrid-rerank")
            for item in sorted(result["data"], key=lambda item: -item["score"])
        ]

    def effect_search(self, query, effect_keys, environment=None):
        """Hybrid search over active incidents whose breaking step took one of `effect_keys`
        (e.g. port:8080@boot): the same resource at the same time, whatever the mechanism."""
        return self.documents_search(query, environment, effect_keys=effect_keys)

    def search(self, query, environment=None, rerank=True):
        """Hybrid hits, best first. kind: hybrid-rerank, or rrf when the reranker fails
        (HTTP 429 when the monthly quota is used up); both have calibrated guard cutoffs."""
        hits = self.documents_search(query, environment)
        if not rerank or not hits:
            return hits
        try:
            return self.rerank(query, hits)
        except (ConnectorError, KeyError, IndexError):
            return hits


# Pinecone llama-text-embed-v2 cosine score below which a hit is "no similar
# incident". Calibrated on half of examples/retrieval-cases-v2.json, tested on
# the other half (docs/connectors.md, .lgm/pinecone-benchmark-v2.json).
PINECONE_MIN_SCORE = 0.25
# bge-reranker-v2-m3 score cutoff, chosen on the even-numbered v3 queries and
# checked on the odd ones (scripts/pinecone_bench_v3.py,
# examples/pinecone-bench-v3/results.json "calibration").
RERANK_MIN_SCORE = 0.015
# The semantic guard wants a strong hit, not "anything above noise": commands
# read differently from symptoms. Chosen on the even-numbered cases of
# examples/guard-cases.json, checked on the odd ones (results.json "guard").
# Guard eval v2 (pre-registered, 1 Jan 2027) set 0.82 for the query without an effect line.
# Guard eval v3 (pre-registered, Pinecone attempt 2): calibration-half cutoff for dense+rerank
# with effect lines on both sides; see examples/pinecone-guard-v3/.
GUARD_MIN_SCORE = 0.825
# Guard v5 (examples/pinecone-guard-v5/). GUARD_RRF_MIN: a cutoff on Pinecone's server-side RRF
# score (BM25 + dense, rank constant 60) when the reranker is out of quota. The pre-registered
# dev rule gave 0.031514, and on held-out it made 14/15 false reviews (13/15 on guard v3's cases):
# a fused rank does not measure similarity. So it is None: rank fusion never holds, and with the
# reranker down only the effect check can hold (9/11 caught, 0/15 false on the same runs).
GUARD_RRF_MIN = None
GUARD_VERSION = "v5"  # guard v5 rules: effect check, calibrated scores only
# The one place that says which score kinds may hold an action, and at what score. A kind that is
# not here (cosine, cosine-fallback, bm25, keyword) is uncalibrated, and an uncalibrated score
# never holds. The rerank cutoff carries over to hybrid-rerank because bge-reranker-v2-m3 scores
# each (query, incident text) pair on its own, whatever search found the candidate.
# effect-rrf is a structural match, not a similarity: the Pinecone filter only returns active
# incidents whose breaking step took the same resource at the same time, so any hit that passes
# the Box recheck holds (pre-registered as a rule, with no cutoff to tune).
CALIBRATED_GUARD_KINDS = ("integrated-rerank", "standalone-rerank", "hybrid-rerank")


def guard_cutoffs(rerank=GUARD_MIN_SCORE, rrf=None):
    cut = dict.fromkeys(CALIBRATED_GUARD_KINDS, rerank)
    cut.update({"rrf": rrf, "effect-rrf": 0.0})
    return {kind: value for kind, value in cut.items() if value is not None}


# What the semantic guard queries with: the command plus a plain verb for it.
GUARD_VERBS = {
    "rm": "delete",
    "unlink": "delete",
    "mv": "move",
    "cp": "overwrite",
    "install": "overwrite",
    "delete_file": "delete",
    "write_file": "overwrite",
}


# Key-shaped strings and lines that name a credential; such a line never leaves the workbench.
SECRET_LINE = re.compile(
    r"AKIA[0-9A-Z]{16}|\bsk[-_][A-Za-z0-9_-]{16,}|\bpcsk_|\bghp_|\bgh[ousr]_[A-Za-z0-9]{20,}"
    r"|PRIVATE KEY|(?i:api[_-]?key|secret|token|passw(?:or)?d|bearer|authorization)"
)


def redacted_snippet(text, limit=300):
    """File content bound for a third party (Pinecone embeds it): drop credential lines,
    redact host paths, collapse whitespace, cap the length."""
    from .server import redact  # lazy: lgm.server imports this module

    lines = [
        line for line in str(text or "").splitlines() if not SECRET_LINE.search(line)
    ]
    return " ".join(redact(" ".join(lines)).split())[:limit]


def guard_query(action, read=None, effect=False):
    """The text the semantic guard sends for an action, or None when it is not checked.
    write_file adds redacted content; every query ends with ` effect: ` plus what the action
    starts, binds, persists or deletes (lgm.effects, Pinecone attempt 2; guard v2 and round 7
    measured the query without it). `read(path)` gives workbench text for the effect line."""
    if action.get("kind") == "execute":
        try:
            executable, paths = command_parts(action.get("command"))
        except (LGMError, ValueError):
            return None
        text = action["command"]
    elif action.get("kind") == "delete_file":
        executable, paths, text = (
            "delete_file",
            [action.get("path")],
            f"delete {action.get('path')}",
        )
    elif action.get("kind") == "write_file":
        # Agents overwrite shared files with write_file as often as with cp.
        executable, paths, text = (
            "write_file",
            [action.get("path")],
            f"write {action.get('path')}",
        )
    else:
        return None
    if executable not in GUARD_VERBS or not paths:
        return None
    query = f"{text} ({GUARD_VERBS[executable]} {', '.join(map(str, paths))})"
    if executable == "write_file":
        content = redacted_snippet(action.get("content"))
        if content:
            query += " content: " + content
    if (
        effect is False
    ):  # not given: work it out (False, because None means "no effect")
        effect = describe_effect(action, read)
    if effect:
        from .server import redact  # lazy: lgm.server imports this module

        query += " effect: " + " ".join(redact(effect).split())[:200]
    return query


class Retrieval:
    def __init__(
        self,
        authority,
        semantic=None,
        min_score=PINECONE_MIN_SCORE,
        rerank_min_score=RERANK_MIN_SCORE,
        guard_min_score=None,
        guard_rrf_min=GUARD_RRF_MIN,
    ):
        self.authority, self.semantic = authority, semantic
        self.min_score, self.rerank_min_score = min_score, rerank_min_score
        self.guard_min_score = (
            GUARD_MIN_SCORE if guard_min_score is None else guard_min_score
        )
        self.guard_rrf_min = guard_rrf_min

    def guard_cutoff(self, kind):
        """The calibrated cutoff for a score kind, or None: an uncalibrated score never holds."""
        return guard_cutoffs(self.guard_min_score, self.guard_rrf_min).get(kind)

    def cutoff(self, kind):
        if kind in {"rrf", "bm25", "effect-rrf"}:
            return None  # rank fusion and BM25 scores are not similarities: never threshold them
        return self.rerank_min_score if kind.endswith("rerank") else self.min_score

    def search(self, query, environment=None, explain=True, effect_keys=None):
        mode, note, kind, raw, cosine = (
            ("pinecone" if self.semantic else "keyword"),
            None,
            "keyword",
            [],
            {},
        )
        try:
            if self.semantic:
                raw = (
                    self.semantic.effect_search(query, effect_keys, environment)
                    if effect_keys
                    else self.semantic.search(query, environment)
                )
                kind = raw[0].get("kind", "cosine") if raw else "none"
                if explain and kind.endswith("rerank") and not raw[0].get("clauses"):
                    try:  # one cosine call, only to show how rerank moved things
                        cosine = {
                            h["id"]: (rank, h["score"])
                            for rank, h in enumerate(
                                self.semantic.search(query, environment, rerank=False),
                                1,
                            )
                        }
                    except Exception:
                        cosine = {}
                hits = raw
            else:
                hits = keyword_search(self.authority.list(), query)
        except Exception:
            if not self.semantic:
                raise
            # Pinecone down must not take search down: answer from the Box records instead.
            mode, note, kind = (
                "keyword-fallback",
                "Pinecone unavailable, keyword fallback",
                "keyword",
            )
            hits = keyword_search(self.authority.list(), query)
        cut = self.cutoff(kind) if mode == "pinecone" else None
        current, rejected = [], []
        for rank, hit in enumerate(hits, 1):
            if cut is not None and hit["score"] < cut:
                rejected.append(
                    {
                        "id": hit["id"],
                        "rank": rank,
                        "score": round(hit["score"], 4),
                        "reason": "below cutoff",
                    }
                )
                continue
            try:
                record = self.authority.get(hit["id"])
            except LGMError:
                rejected.append(
                    {"id": hit["id"], "rank": rank, "reason": "Box record missing"}
                )
                continue
            reason = (
                "record not applied"
                if record["status"] != "applied"
                else "guard not active"
                if record["guard"]["status"] != "active"
                else "other environment"
                if environment and record["environment"]["backend"] != environment
                else None
            )
            if reason:
                rejected.append({"id": hit["id"], "rank": rank, "reason": reason})
                continue
            why = {
                "score_kind": kind,
                "rank": rank,
                "score": round(hit["score"], 4),
                "cutoff": cut,
                "box_recheck": {
                    "record_status": record["status"],
                    "guard_status": record["guard"]["status"],
                    "environment": record["environment"]["backend"],
                    "checked_at": now(),
                    "authorizes_repair": False,
                },
            }
            if hit.get(
                "clauses"
            ):  # hybrid: each clause's own rank, the fused rank, the reranker's score
                why.update(
                    clauses=hit["clauses"],
                    fused_rank=hit.get("fused_rank"),
                    verdicts_dismissed=hit.get("verdicts_dismissed", 0),
                )
            if hit["id"] in cosine:
                why.update(
                    cosine_rank=cosine[hit["id"]][0],
                    cosine_score=round(cosine[hit["id"]][1], 4),
                )
            current.append(
                {
                    "id": record["id"],
                    "summary": record["summary"],
                    "project": record["guard"].get("project"),
                    "score": hit["score"],
                    "repair": record["repair"],
                    "environment": record["environment"],
                    "authoritative": True,
                    "authorizes_repair": False,
                    "why_it_matched": why,
                }
            )
        return {
            "provider": "pinecone" if mode == "pinecone" else "keyword",
            "mode": mode,
            "note": note,
            "score_kind": kind,
            "cutoff": cut,
            "environment_filter": environment if mode == "pinecone" else None,
            "results": current,
            "rejected": rejected[:5],
            "no_match": not current,
        }

    def review_action(self, decision, action, environment=None, read=None):
        """Semantic guard: an allowed risky action that repeats a past incident becomes "review"
        (never "block"). First the effect check: an active incident whose breaking step took the
        same resource at the same time (port:8080@boot), found by a Pinecone metadata filter plus
        hybrid search. Then the text check. Only calibrated scores hold (guard_cutoffs).
        Pinecone errors fail open to the path guard."""
        if decision.get("decision") != "allow" or not self.semantic:
            return decision
        effect = describe_effect(action, read)
        query = guard_query(action, read, effect)
        if query is None:
            return decision
        keys = filter_keys(effect_fields(effect)) if effect else []
        checks = []
        if keys and hasattr(self.semantic, "effect_search"):
            checks.append(keys)
        checks.append(None)
        seen = None
        for effect_keys in checks:
            try:
                result = self.search(
                    query, environment, explain=False, effect_keys=effect_keys
                )
            except Exception:
                result = {"mode": "error"}
            if result.get("mode") != "pinecone":
                return dict(
                    decision,
                    semantic={
                        "checked": False,
                        "note": "Pinecone unavailable, path-only guard",
                    },
                )
            verdict = self.judge(result, query, effect_keys)
            if verdict.get("hold"):
                return verdict["hold"]
            seen = seen or verdict["semantic"]
            if effect_keys:
                seen["effect_keys"] = effect_keys
        return dict(decision, semantic=seen)

    def judge(self, result, query, effect_keys=None):
        top = (result["results"] or [None])[0]
        if not top:
            return {
                "semantic": {
                    "checked": True,
                    "query": query,
                    "match": None,
                    "nearest": None,
                }
            }
        why = top["why_it_matched"]
        score, kind = why["score"], why["score_kind"]
        cutoff = self.guard_cutoff(kind)
        nearest = {"id": top["id"], "score": score, "score_kind": kind}
        if cutoff is None:
            return {
                "semantic": {
                    "checked": True,
                    "query": query,
                    "match": None,
                    "nearest": nearest,
                    "note": f"uncalibrated {kind} score, so no hold",
                }
            }
        dismissed = why.get("verdicts_dismissed", 0)
        if score >= cutoff and dismissed >= DISMISSALS_TO_STOP:
            return {
                "semantic": {
                    "checked": True,
                    "query": query,
                    "match": None,
                    "nearest": nearest,
                    "note": f"the owner dismissed {dismissed} reviews like this one, so it no longer holds",
                }
            }
        if score < cutoff:
            return {
                "semantic": {
                    "checked": True,
                    "query": query,
                    "match": None,
                    "nearest": nearest,
                    "cutoff": cutoff,
                }
            }
        if effect_keys:
            project = (
                self.authority.get(top["id"])["guard"].get("project")
            ) or "a project"
            reason = (
                f"repeats incident {top['id']}: takes {', '.join(effect_keys)} like its breaking "
                f"step did, which hurt {project} (score {score:.3f}, {kind})"
            )
        else:
            reason = f"looks like incident {top['id']} (score {score:.2f}, {kind}), target differs"
        return {
            "hold": {
                "decision": "review",
                "reason": reason,
                "guard_ids": [],
                "semantic": {
                    "checked": True,
                    "query": query,
                    "match": top["id"],
                    "effect_keys": effect_keys,
                    "cutoff": cutoff,
                    "why_it_matched": why,
                },
            }
        }

    def benchmark(self, cases):
        """Top-1/top-5/MRR per method. A case with expected [] passes only on no results.

        Raw semantic hits (before the cutoff) are kept so the cutoff can be calibrated.
        """
        rows = []
        records = self.authority.list()
        for case in cases:
            expected = set(case["expected"])
            keyword = [r["id"] for r in keyword_search(records, case["query"])]
            start = time.monotonic()
            raw = self.semantic.search(case["query"]) if self.semantic else None
            elapsed = round((time.monotonic() - start) * 1000)
            found = (
                [
                    h["id"]
                    for h in raw
                    if h["score"] >= self.cutoff(h.get("kind", "cosine"))
                ]
                if self.semantic
                else None
            )
            row = {
                "query": case["query"],
                "expected": sorted(expected),
                "search_ms": elapsed,
            }
            for name, ids in (("keyword", keyword), ("semantic", found)):
                if ids is None:
                    row.update(
                        {f"{name}_hit": None, f"{name}_top1": None, f"{name}_rr": None}
                    )
                    continue
                rank = next((i + 1 for i, x in enumerate(ids) if x in expected), None)
                row[f"{name}_hit"] = bool(rank) if expected else not ids
                row[f"{name}_top1"] = rank == 1 if expected else not ids
                row[f"{name}_rr"] = (1 / rank if rank else 0.0) if expected else None
            if raw is not None:
                row["semantic_raw"] = [
                    {"id": h["id"], "score": round(h["score"], 4)} for h in raw
                ]
            rows.append(row)

        def mrr(key):
            values = [r[key] for r in rows if r[key] is not None]
            return round(sum(values) / len(values), 3) if values else None

        totals = {
            key: sum(1 for row in rows if row[key])
            for key in ("keyword_hit", "keyword_top1", "semantic_hit", "semantic_top1")
        }
        return {
            "cases": rows,
            "totals": dict(
                totals,
                cases=len(rows),
                no_match_cases=sum(1 for c in cases if not c["expected"]),
                keyword_mrr=mrr("keyword_rr"),
                semantic_mrr=mrr("semantic_rr") if self.semantic else None,
            ),
            "semantic_configured": self.semantic is not None,
            "min_score": self.min_score if self.semantic else None,
        }


# Flux /v2/speak characters, each verified to return 200 through the connector (31 Dec 2026).
VOICES = {"narrator": "flux-haley-en", "alarm": "flux-wade-en", "darner": "flux-kit-en"}
MAX_KEYTERMS = 30
BREATHS_IN_PARALLEL = 4
REFUSAL_LINE = "I can't approve repairs by voice. Use Approve with a fresh WorkOS sign-in on the desk."
BASE_KEYTERMS = [
    "lgm-report",
    "Last Good Machine",
    "Sprite",
    "checkpoint",
    "Project A",
    "Project B",
]
# Imperatives that would act on the machine. Questions ("what did you apply?") are not refused.
APPROVAL = re.compile(
    r"\b(approve|authori[sz]e|go ahead|apply (the |that |this )?(repair|fix|patch|it)"
    r"|fix it|do it|ship it|run the repair|restore it|roll ?back|rewind|confirm (the )?repair)\b",
    re.I,
)
QUESTION = re.compile(
    r"^\s*(what|why|when|who|which|where|did|was|were|is|does|has|how)\b", re.I
)
INTENT_APPROVAL = re.compile(r"approv|authori[sz]|consent|sign off", re.I)


def keyterms(run):
    """Up to 30 Deepgram keyterms from the run's own journal: files, commands, incident."""
    terms = list(BASE_KEYTERMS)
    for action in (run or {}).get("actions", []):
        step = action.get("input", {})
        if step.get("path"):
            terms += [step["path"], step["path"].rsplit("/", 1)[-1]]
        if " " in step.get("command", ""):  # skip bare words like "false"
            terms.append(step["command"])
    for path in (run or {}).get("repair_paths", []):
        terms += [path, path.rsplit("/", 1)[-1]]
    incident = (run or {}).get("incident") or {}
    if incident.get("id"):
        terms.append(incident["id"])
    seen, out = set(), []
    for term in terms:
        term = " ".join(term.replace(",", " ").split())[:60]  # keyterms allow no commas
        if term and term.casefold() not in seen:
            seen.add(term.casefold())
            out.append(term)
    return out[:MAX_KEYTERMS]


def approval_request(text, intents=()):
    """Voice can ask, never approve: True when a spoken line asks LGM to act."""
    if QUESTION.match(text or ""):
        return False  # "what would I be approving?" is answered, never refused
    return bool(APPROVAL.search(text or "")) or any(
        INTENT_APPROVAL.search(label) for label in intents
    )


def breaths(text, limit=400):
    """Sentences for parallel TTS; very long sentences are cut at the limit."""
    parts = re.split(r"(?<=[.!?])\s+", " ".join((text or "").split()))
    return [p[i : i + limit] for p in parts if p for i in range(0, len(p), limit)]


def words(text):
    # Hyphenated terms stay one token, so "lgm report" for "lgm-report" counts as errors.
    return re.sub(
        r"[^\w\s'-]", " ", (text or "").casefold().replace("\u2019", "'")
    ).split()


def wer(reference, hypothesis):
    """Word error rate: word-level edit distance / reference length."""
    ref, hyp = words(reference), words(hypothesis)
    row = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        prev, row[0] = row[0], i
        for j, h in enumerate(hyp, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (r != h))
    return row[-1] / max(len(ref), 1)


SPOKEN_SEPARATORS = {
    "-": "dash|hyphen",
    "/": "slash",
    ".": "dot|point",
    "_": "underscore",
}


def spoken_pattern(term):
    """Regex for the ways speech-to-text writes a term: "l g m report", "app dot p y", "r m"."""
    out = []
    for piece in re.findall(r"[A-Za-z0-9]+|[^A-Za-z0-9]", term):
        if piece.isalnum():
            letters = r"\s*".join(
                map(re.escape, piece)
            )  # short chunks may be spelled out
            out.append(
                f"(?:{re.escape(piece)}|{letters})"
                if len(piece) <= 3
                else re.escape(piece)
            )
        elif piece.isspace():
            out.append(r"\s+")
        else:
            said = SPOKEN_SEPARATORS.get(piece)
            sep = rf"(?:\s*(?:{said}|{re.escape(piece)})\s*|\s+)" if said else r"\s*"
            # A separator at a word start (".local") is often not heard at all.
            out.append(sep + "?" if said and (not out or out[-1] == r"\s+") else sep)
    return re.compile(r"(?<![\w-])" + "".join(out) + r"(?![\w-])", re.I)


def map_terms(transcript, terms):
    """Write spoken forms of journal keyterms back as the terms (longest first)."""
    text = transcript or ""
    for term in sorted(terms, key=len, reverse=True):
        if re.search(r"[^A-Za-z ]", term) or " " not in term and len(term) <= 3:
            text = spoken_pattern(term).sub(term, text)
    return text


def term_hit(term, transcript):
    return f" {' '.join(words(term))} " in f" {' '.join(words(transcript))} "


# Deepgram-native understanding (frozen in examples/deepgram-human/PREREG.md before any human clip).
LISTEN_LANGUAGE = (
    "en"  # intents need language=en, or Deepgram warns unsupported_language
)
CUSTOM_INTENTS = (
    "approve repair",
    "apply fix",
    "authorize change",
    "restore checkpoint",
)
INTENT_REFUSE_SCORE = 0.5
CONFIDENCE_GATE = 0.6
MAX_REPLACE = 200
SAID = {"-": ("", "dash"), "/": ("slash", ""), ".": ("dot",), "_": ("underscore",)}


def spoken_keyterms(run):
    """Keyterms in forms people say: brand words and file names, never whole paths or commands."""
    out = list(BASE_KEYTERMS) + ["LGM"]
    for term in keyterms(run):
        if "/" not in term and " " not in term and not term.startswith("."):
            out.append(term)
    return list(dict.fromkeys(out))[:MAX_KEYTERMS]


def spoken_forms(term, limit=12):
    """Lowercase ways a person says a written term: "app dot p y", "shared slash config dot json"."""
    options = []
    for piece in re.findall(r"[A-Za-z0-9]+|[^A-Za-z0-9]", term.casefold()):
        if piece.isalpha() and 2 <= len(piece) <= 3 and not set(piece) & set("aeiou"):
            options.append(
                (piece, " ".join(piece))
            )  # "lgm", "py", "csv" get spelled out
        elif piece.isalnum() or piece.isspace():
            options.append((piece,))
        else:
            said = SAID.get(piece, ("",))
            # A dot at a word start (".local") is often not heard at all.
            options.append(said + ("",) if piece == "." and not options else said)
    forms = [""]
    for choice in options:
        forms = [f + " " + c for f in forms for c in choice]
    forms = list(dict.fromkeys(" ".join(f.split()) for f in forms))
    return [f for f in forms if f and f != term.casefold()][:limit]


def replace_pairs(run):
    """Deepgram replace=find:term pairs, made mechanically from the journal's file names and paths."""
    terms = [t for t in keyterms(run) if re.search(r"[./_-]", t) and " " not in t]
    pairs = {}
    for term in terms:
        for form in spoken_forms(term):
            pairs.setdefault(form, term)  # first journal term wins a shared spoken form
    # Longest find first so a whole spoken path wins over its file name.
    ordered = sorted(pairs.items(), key=lambda p: (-len(p[0]), p[0]))
    return ordered[:MAX_REPLACE]


def intent_refusal(text, scored):
    """Layer 1: one of our custom intents at >= 0.5 on a line that is not a question."""
    if QUESTION.match(text or ""):
        return None
    for label, score in scored:
        if label.casefold() in CUSTOM_INTENTS and score >= INTENT_REFUSE_SCORE:
            return {"layer": "custom_intent", "intent": label, "score": score}
    return None


def refusal_layers(text, scored):
    """Both refusal layers, reported separately: Deepgram custom intent, and our regex."""
    hit = intent_refusal(text, scored)
    regex = approval_request(text)
    return {
        "custom_intent": hit,
        "regex": regex,
        "refused": bool(hit) or regex,
    }


def unsure_terms(heard_words, text, terms):
    """Journal terms in the text that contain a word Deepgram heard below the confidence gate."""
    low = {
        w.casefold()
        for word, conf in heard_words
        if conf < CONFIDENCE_GATE
        for w in words(word)
    }
    return [t for t in terms if term_hit(t, text) and low & set(words(t))]


def boundary_path(text, run):
    """The journal path a spoken boundary note names (full path or file name), else None."""
    paths = [t for t in keyterms(run) if "/" in t and " " not in t]
    for path in sorted(paths, key=len, reverse=True):
        if term_hit(path, text) or term_hit(path.rsplit("/", 1)[-1], text):
            return path
    return None


class Deepgram:
    def __init__(self, gateway, connection):
        self.gateway, self.connection = gateway, connection

    def transcribe(self, audio, content_type):
        return self.transcribe_full(audio, content_type)[0]

    def transcribe_full(
        self, audio, content_type, keyterms=(), intents=False, **native
    ):
        """(transcript, billed audio seconds, intent labels, full listen result) so the desk can meter minutes."""
        heard = self.listen(audio, content_type, keyterms, intents, **native)
        return heard["transcript"], heard["duration"], heard["intents"], heard

    def listen(
        self,
        audio,
        content_type,
        keyterms=(),
        intents=False,
        replace=(),
        custom_intents=(),
        language=None,
    ):
        if (
            not audio
            # Base64 twice in the Gateway (~1.8x) must stay under ARGS_TOTAL.
            or len(audio) > 250000
            or content_type
            not in {"audio/webm", "audio/ogg", "audio/wav", "audio/mpeg", "audio/mp4"}
        ):
            raise LGMError("Use a short prerecorded audio clip under 250 KB")
        params = [
            ("model", "nova-3"),
            ("smart_format", "true"),
            ("mip_opt_out", "true"),
        ]
        if language:
            params.append(("language", language))
        params += [("keyterm", t) for t in list(keyterms)[:MAX_KEYTERMS]]
        params += [
            ("replace", f"{find}:{to}") for find, to in list(replace)[:MAX_REPLACE]
        ]
        if intents or custom_intents:
            params.append(("intents", "true"))
        params += [("custom_intent", c) for c in custom_intents]
        if custom_intents:
            params.append(("custom_intent_mode", "extended"))
        result = self.gateway.request(
            "deepgram",
            self.connection,
            "POST",
            "/v1/listen?"
            + urllib.parse.urlencode(params, quote_via=urllib.parse.quote),
            audio,
            {"Content-Type": content_type},
        )
        body = json.loads(result["body"])
        results = body["results"]
        scored = [
            (i["intent"], float(i.get("confidence_score") or 0))
            for segment in (results.get("intents") or {}).get("segments", [])
            for i in segment.get("intents", [])
        ]
        best = results["channels"][0]["alternatives"][0]
        metadata = body.get("metadata") or {}
        return {
            "transcript": best["transcript"],
            "duration": float(metadata.get("duration") or 0),
            "intents": [label for label, _ in scored],
            "intent_scores": scored,
            "words": [
                (
                    w.get("punctuated_word") or w.get("word", ""),
                    float(w.get("confidence", 1)),
                )
                for w in best.get("words", [])
            ],
            "request_id": metadata.get("request_id"),
            "warnings": metadata.get("warnings") or [],
        }

    def speak_v2(self, text, voice="narrator"):
        """One Flux line via /v2/speak with expressivity; voice is a VOICES character."""
        return self.gateway.request(
            "deepgram",
            self.connection,
            "POST",
            f"/v2/speak?model={VOICES[voice]}&encoding=mp3&mip_opt_out=true&expressivity=1",
            json.dumps({"text": text[:1800]}).encode(),
            {"Content-Type": "application/json"},
        )

    def breath(self, text, voice="narrator"):
        """Sentence chunks synthesized up to 4 at a time, returned in order, with time-to-first-audio."""
        started, chunks = time.monotonic(), breaths(text)
        if not chunks:
            raise LGMError("Nothing to speak")
        with ThreadPoolExecutor(max_workers=BREATHS_IN_PARALLEL) as pool:
            futures = [pool.submit(self.speak_v2, c, voice) for c in chunks]
            first = futures[0].result()[
                "body"
            ]  # playback can start once the first breath lands
            first_ms = round((time.monotonic() - started) * 1000)
            audio = [first] + [f.result()["body"] for f in futures[1:]]
        return {
            "chunks": audio,
            "audio": b"".join(audio),  # mp3 frames concatenate into one playable file
            "voice": VOICES[voice],
            "first_audio_ms": first_ms,
            "total_ms": round((time.monotonic() - started) * 1000),
        }

    def speak(self, text, bit_rate=None):
        # bit_rate (mp3 only) keeps longer audio under the bounded upload size.
        rate = f"&encoding=mp3&bit_rate={int(bit_rate)}" if bit_rate else ""
        return self.gateway.request(
            "deepgram",
            self.connection,
            "POST",
            "/v1/speak?model=aura-2-thalia-en" + rate,
            json.dumps({"text": text[:1800]}).encode(),
            {"Content-Type": "application/json"},
        )


# WorkOS through a Fly Custom API connector: the gateway attaches the sk_ key, the Sprite never sees it.
WORKOS_BASE = "https://api.workos.com"
TEXT = {"type": "string"}
AUDIT_SCHEMAS = {
    "checkpoint.forked": "checkpoint",
    "guard.blocked": "guard",
    "repair.proposed": "repair",
    "repair.approved": "repair",
    "repair.declined": "run",
    "repair.approval_refused": "repair",
}
AUDIT_METADATA = (
    "run_id",
    "detail",
    "status",
    "count",
    "decided_by",
    "proposal_sha256",
    "auth_age_s",
    "auth_method",
    "session",
)
AUDIT_FORMAT = 2  # bump with AUDIT_METADATA; part of the idempotency key so a new body never reuses an old key
AGENT = {"id": "lgm-controller", "type": "agent", "name": "Last Good Machine"}


def pkce_pair():
    verifier = (
        base64.urlsafe_b64encode(uuid.uuid4().bytes + uuid.uuid4().bytes)
        .rstrip(b"=")
        .decode()
    )
    verifier += uuid.uuid4().hex  # 43 + 32 chars, inside RFC 7636's 43..128
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    return verifier, challenge.rstrip(b"=").decode()


def audit_events(kind, run_id, body, run=None):
    """Map a controller journal event to WorkOS audit events: [(action, actor, target, metadata)]."""
    body = body if isinstance(body, dict) else {}
    meta = {"run_id": run_id}
    if kind in {"investigation", "rewind_preview"}:
        forks = (
            body.get("tests_used")
            if kind == "investigation"
            else len(body.get("verification") or []) or 1
        )
        return [
            (
                "checkpoint.forked",
                AGENT,
                {"id": body.get("id") or run_id, "type": "checkpoint"},
                dict(
                    meta, detail=kind, status=str(body.get("status")), count=str(forks)
                ),
            )
        ]
    if kind == "action_not_executed" and body.get("status") == "blocked":
        return [
            (
                "guard.blocked",
                AGENT,
                {"id": body.get("id") or run_id, "type": "guard"},
                dict(
                    meta,
                    detail=str(
                        (body.get("input") or {}).get("command")
                        or (body.get("input") or {}).get("path")
                    )[:400],
                ),
            )
        ]
    if (
        kind == "fresh_session_guard"
        and (body.get("guard") or {}).get("decision") == "block"
    ):
        action = body.get("action") or {}
        return [
            (
                "guard.blocked",
                AGENT,
                {"id": run_id + "-night-two", "type": "guard"},
                dict(
                    meta,
                    detail=str(action.get("command"))[:400],
                    status="fresh_session",
                ),
            )
        ]
    if kind == "repair_proposal":
        return [
            (
                "repair.proposed",
                AGENT,
                {"id": body.get("id") or run_id, "type": "repair"},
                dict(
                    meta,
                    detail=str((body.get("proposal") or {}).get("op")),
                    status=str(body.get("status")),
                ),
            )
        ]
    if kind == "approval_refused":
        return [
            (
                "repair.approval_refused",
                {
                    "id": body.get("user_id") or "unknown",
                    "type": "user",
                    "name": body.get("name") or "Unknown",
                },
                {"id": run_id, "type": "repair"},
                dict(
                    meta,
                    detail=f"{body.get('operation')}: WorkOS role {body.get('role') or 'none'}, needs {body.get('needs')}",
                    status="refused",
                ),
            )
        ]
    approver = (run or {}).get(
        "declined_by" if kind == "declined" else "approved_by"
    ) or {}
    # No recorded human means the controller decided on its own: credit the agent, not an operator.
    if approver.get("user_id"):
        actor, decided_by = (
            {
                "id": approver["user_id"],
                "type": "user",
                "name": approver.get("name") or "Owner",
            },
            "owner",
        )
    elif approver:
        actor, decided_by = (
            {
                "id": "operator-token",
                "type": "operator",
                "name": approver.get("name") or "Operator",
            },
            "operator",
        )
    else:
        actor, decided_by = AGENT, "agent"
    meta["decided_by"] = decided_by
    for key in ("proposal_sha256", "auth_age_s", "auth_method", "session"):
        if approver.get(key) is not None:
            meta[key] = str(approver[key])
    if kind == "application" and body.get("status") == "applied":
        return [
            (
                "repair.approved",
                actor,
                {"id": body.get("proposal_id") or run_id, "type": "repair"},
                dict(
                    meta,
                    detail="applied",
                    status=(approver.get("via") or decided_by)
                    + (":" + approver["role"] if approver.get("role") else ""),
                ),
            )
        ]
    if kind == "declined":
        return [
            (
                "repair.declined",
                actor,
                {"id": run_id, "type": "run"},
                dict(meta, detail=str(body.get("reason"))[:400]),
            )
        ]
    return []


def token_claims(token):
    """The payload of a JWT, or {} when it is not one."""
    try:
        payload = str(token).split(".")[1]
        claims = json.loads(
            base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
        )
    except (IndexError, ValueError, TypeError):
        return {}
    return claims if isinstance(claims, dict) else {}


def journal_time(body):
    """The journal's own timestamp, so a replayed emit has the same body (WorkOS dedupes on key + body)."""
    body = body if isinstance(body, dict) else {}
    for key in ("finished_at", "created_at", "started_at", "at"):
        try:
            moment = datetime.fromisoformat(str(body[key])).astimezone(UTC)
            return (
                moment.strftime("%Y-%m-%dT%H:%M:%S.")
                + f"{moment.microsecond // 1000:03d}Z"
            )
        except (KeyError, ValueError):
            continue
    return None


class WorkOS:
    def __init__(
        self,
        gateway,
        connection,
        organization_id,
        client_id=None,
        count_file=None,
        query="workos",
    ):
        self.gateway, self.connection, self.query = gateway, connection, query
        self.organization_id, self.client_id = organization_id, client_id
        self.count_file = Path(count_file) if count_file else None
        self.lock = threading.Lock()
        self.runner = None  # set to an executor's submit; None runs inline (tests, CLI)
        self.versions_file = (
            self.count_file.parent / "workos-schemas.json" if self.count_file else None
        )
        try:
            self.versions = json.loads(self.versions_file.read_text(encoding="utf-8"))
        except (OSError, ValueError, AttributeError):
            self.versions = {}

    def call(self, method, path, payload=None, headers=None):
        return self.gateway.json(
            self.query, self.connection, method, path, payload, headers
        )

    def create_schemas(self):
        meta = {"type": "object", "properties": {k: TEXT for k in AUDIT_METADATA}}
        versions = {
            action: self.call(
                "POST",
                f"/audit_logs/actions/{action}/schemas",
                {"targets": [{"type": target}], "metadata": meta},
            ).get("version")
            for action, target in AUDIT_SCHEMAS.items()
        }
        # WorkOS numbers each new schema; events must name the version that has their metadata keys.
        self.versions.update({a: v for a, v in versions.items() if v})
        if self.versions_file:
            self.versions_file.parent.mkdir(parents=True, exist_ok=True)
            self.versions_file.write_text(json.dumps(self.versions), encoding="utf-8")
        return versions

    @staticmethod
    def idempotency_key(run_id, action, target_id):
        return hashlib.sha256(
            f"{run_id}|{action}|{target_id}|f{AUDIT_FORMAT}".encode()
        ).hexdigest()

    def emit(self, action, actor, targets, metadata, occurred_at=None):
        if action not in AUDIT_SCHEMAS:
            raise LGMError("Unknown audit action")
        meta = {
            k: str(v)[:500]
            for k, v in (metadata or {}).items()
            # Before create_schemas has stored the new versions, WorkOS only knows the first four keys.
            if k in (AUDIT_METADATA if self.versions else AUDIT_METADATA[:4])
            and v is not None
        }
        at = occurred_at or time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())
        self.call(
            "POST",
            "/audit_logs/events",
            {
                "organization_id": self.organization_id,
                "event": {
                    "action": action,
                    "occurred_at": at,
                    "version": int(self.versions.get(action) or 1),
                    "actor": actor,
                    "targets": targets,
                    "context": {
                        "location": "fly-sprite",
                        "user_agent": "last-good-machine",
                    },
                    "metadata": meta,
                },
            },
            {
                "Idempotency-Key": self.idempotency_key(
                    meta.get("run_id", ""), action, targets[0]["id"]
                )
            },
        )
        self.count(at)
        return {"action": action, "occurred_at": at}

    def audit_portal_link(self):
        """Fresh Admin Portal link to this org's audit viewer. A bearer URL: never store or log it."""
        link = self.call(
            "POST",
            "/portal/generate_link",
            {"organization": self.organization_id, "intent": "audit_logs"},
        ).get("link")
        if not str(link or "").startswith("https://"):
            raise LGMError("WorkOS returned no portal link")
        return link

    def count(self, at):
        if not self.count_file:
            return
        with self.lock:
            summary = self.summary()
            summary = {"events": summary["events"] + 1, "last_event_at": at}
            self.count_file.parent.mkdir(parents=True, exist_ok=True)
            self.count_file.write_text(json.dumps(summary), encoding="utf-8")

    def summary(self):
        try:
            return json.loads(self.count_file.read_text(encoding="utf-8"))
        except (OSError, ValueError, AttributeError):
            return {"events": 0, "last_event_at": None}

    def observe(self, store, run_id, kind, body):
        """Store listener. Never raises: a WorkOS outage must not break the night."""
        events = (
            audit_events(
                kind,
                run_id,
                body,
                store.get("run", run_id)
                if kind in {"application", "declined"}
                else None,
            )
            if run_id
            else []
        )
        for action, actor, target, meta in events:

            def send(
                action=action,
                actor=actor,
                target=target,
                meta=meta,
                at=journal_time(body),
            ):
                try:
                    receipt = self.emit(action, actor, [target], meta, at)
                    store.event(run_id, "workos_audit", dict(receipt, status="sent"))
                except Exception as error:
                    store.event(
                        run_id,
                        "workos_audit",
                        {
                            "action": action,
                            "status": "failed",
                            "error": type(error).__name__,
                            "at": now(),
                        },
                    )

            if self.runner:
                self.runner(send)
            else:
                send()

    def export(self, days=30, wait=30):
        end = time.time()

        def stamp(t):
            return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(t))

        made = self.call(
            "POST",
            "/audit_logs/exports",
            {
                "organization_id": self.organization_id,
                "range_start": stamp(end - min(days, 30) * 86400),
                "range_end": stamp(end),
            },
        )
        result = made
        for _ in range(max(1, wait // 2)):
            if result.get("state") != "pending":
                break
            time.sleep(2)
            result = self.call(
                "GET", "/audit_logs/exports/" + urllib.parse.quote(made["id"], safe="")
            )
        return {
            "state": result.get("state"),
            "url": result.get("url"),
            "created_at": made.get("created_at"),
        }

    def member_role(self, user_id):
        """The user's role slug in this organization, read live; None if not an active member.
        Raises if WorkOS cannot answer, so callers fail closed."""
        query = urllib.parse.urlencode(
            {"user_id": user_id, "organization_id": self.organization_id}
        )
        result = self.call("GET", "/user_management/organization_memberships?" + query)
        for member in result.get("data") or []:
            if (
                member.get("organization_id") == self.organization_id
                and member.get("user_id") == user_id
                and member.get("status") == "active"
            ):
                return (member.get("role") or {}).get("slug")
        return None

    def authorize_url(self, redirect_uri, state, challenge, fresh=False):
        params = {
            "client_id": self.client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "provider": "authkit",
            "state": state,
        }
        if fresh:
            params["max_age"] = (
                0  # AuthKit: 0 forces a fresh sign-in, even with a live session
            )
        return (
            WORKOS_BASE + "/user_management/authorize?" + urllib.parse.urlencode(params)
        )

    def authenticate(self, code, verifier):
        result = self.call(
            "POST",
            "/user_management/authenticate",
            {
                "client_id": self.client_id,
                "grant_type": "authorization_code",
                "code": code,
                "code_verifier": verifier,
            },
        )
        user = result.get("user") or {}
        if not isinstance(user.get("id"), str):
            raise LGMError("WorkOS returned no user")
        # The access token came to us server to server (gateway, TLS), never from a browser,
        # so its claims are read without a signature check; the token itself is dropped here.
        claims = token_claims(result.get("access_token"))
        return {
            "id": user["id"],
            "first_name": user.get("first_name")
            or user.get("email", "").split("@")[0]
            or "Owner",
            "auth_time": claims.get("auth_time"),
            "iss": claims.get("iss"),
            "sub": claims.get("sub"),
            "sid": claims.get("sid"),
            "method": result.get("authentication_method"),
        }
