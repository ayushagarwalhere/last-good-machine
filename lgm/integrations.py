"""Connector-only integrations. All remote operations remain unverified until setup."""

import base64
import hashlib
import json
import re
import subprocess
import sys
import threading
import time
import urllib.parse
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .common import LGMError, now, valid_id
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
        self.status = status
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
            raise ConnectorError(
                f"{query} connector call failed (HTTP {result.get('status', 'unknown')}); inspect connection policy",
                result.get("status"),
            )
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


def evidence_label(record):
    kind = record["environment"].get("evidence_kind", "")
    if kind == "scripted-local-fixture" or record["environment"].get("backend") == "local-simulation":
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
            PROJECT_NAMES.get(name, name)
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
        f"- {CHECK_NAMES.get(name, name)}: {'passed' if check.get('passed') else 'FAILED'}"
        for name, check in sorted(record.get("checks", {}).items())
    ] or ["- No checks recorded."]
    lines += ["", "## Guard", "- Guard: " + guard_line(record), ""]
    return "\n".join(lines)


def briefing_text(record, run=None):
    """Short spoken morning briefing built only from the run's evidence."""
    action, what = _culprit(record, run)
    rewinds = _rewinds(run)
    checks = record.get("checks", {})
    passed = [PROJECT_NAMES.get(n, n) for n, c in sorted(checks.items()) if c.get("passed")]
    parts = [
        "Good morning. Here is your night run." if "Sample" not in evidence_label(record)
        else "Good morning. This is the sample replay, not a real night.",
        f"Your Monday sales report broke at {action}" + (f": {what}." if what else "."),
    ]
    if rewinds:
        parts.append(
            f"I tried {len(rewinds)} rewind{'s' if len(rewinds) > 1 else ''} and rejected "
            + ("it" if len(rewinds) == 1 else "both" if len(rewinds) == 2 else "them all")
            + ", because rewinding would throw away good work."
        )
    parts.append(
        "Instead I restored only the one file it damaged, "
        + record["guard"]["resource"].rsplit("/", 1)[-1] + "."
    )
    if passed:
        parts.append("After the repair, both checks passed: " + " works, and ".join(passed) + " works.")
    parts.append(
        "The guard is on, so tonight's session can't repeat it."
        if record["guard"]["status"] == "active"
        else "The guard is off."
    )
    return " ".join(parts)[:900]


def morning_briefing(box, speech, record, run=None):
    """Speak the briefing with Deepgram and save it as briefing.mp3 in the incident's Box folder."""
    text = briefing_text(record, run)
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


class BoxMemory:
    kind = "box-experimental"

    def __init__(self, gateway, connection, folder):
        if not re.fullmatch(r"[0-9]+", str(folder)):
            raise LGMError("Set LGM_BOX_FOLDER_ID to the incident folder's numeric ID")
        self.gateway, self.connection, self.folder = gateway, connection, str(folder)

    def items(self, folder=None):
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
                    "fields": "id,name,type,etag",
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

    def entries(self):
        return [
            e
            for e in self.items()
            if e.get("type") == "file"
            and e.get("name", "").startswith("lgm-incident-")
            and e["name"].endswith(".json")
        ]

    def fetch(self, entry):
        if not re.fullmatch(r"[0-9]+", str(entry["id"])):
            raise LGMError("Invalid Box file ID")
        response = self.gateway.request(
            "box",
            self.connection,
            "GET",
            f"/2.0/files/{entry['id']}/content",
            box_download=True,
        )
        return validate_record(json.loads(response["body"]))

    def list(self):
        return [self.fetch(entry) for entry in self.entries()]

    def get(self, key):
        valid_id(key)
        entry = next(
            (
                entry
                for entry in self.entries()
                if entry["name"] == "lgm-" + key + ".json"
            ),
            None,
        )
        if not entry:
            raise LGMError("Current Box incident is missing or deleted")
        return self.fetch(entry)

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
            f'--{boundary}\r\nContent-Disposition: form-data; name="attributes"\r\nContent-Type: application/json\r\n\r\n'
            + json.dumps(attributes)
            + f'\r\n--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{name}"\r\nContent-Type: {content_type}\r\n\r\n'
        ).encode() + data + f"\r\n--{boundary}--\r\n".encode()
        # The Box connector routes /upload/... to upload.box.com (verified live 30 Dec 2026).
        path = (
            f"/upload/files/{entry['id']}/content" if entry else "/upload/files/content"
        )
        headers = {"Content-Type": "multipart/form-data; boundary=" + boundary}
        if entry and entry.get("etag"):
            headers["If-Match"] = entry["etag"]
        result = self.gateway.request(
            "box", self.connection, "POST", path, body, headers
        )
        return json.loads(result["body"])["entries"][0]["id"]

    def incident_folder(self, incident_id, create=False):
        name = "lgm-" + valid_id(incident_id)
        found = next(
            (e for e in self.items() if e.get("type") == "folder" and e["name"] == name),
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
            (e for e in self.items(folder["id"]) if e.get("type") == "file" and e["name"] == name),
            None,
        )
        return self.save_file(name, data, content_type, folder["id"], entry)

    def publish_incident(self, record, run=None):
        """Readable per-incident Box folder: incident.json + summary.md."""
        validate_record(record)
        folder = self.incident_folder(record["id"], create=True)
        self.write_into(
            folder, "incident.json", json.dumps(record, indent=2).encode(), "application/json"
        )
        self.write_into(
            folder, "summary.md", incident_summary(record, run).encode(), "text/markdown"
        )
        return self.public_view(record["id"])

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
            (e for e in self.entries() if e["name"] == "lgm-" + valid_id(incident_id) + ".json"),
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
            "box", self.connection, "GET", f"/2.0/files/{entry['id']}?fields=version_number"
        )
        current = self.fetch(entry)
        history.append(
            {"at": current.get("updated_at") or current.get("created_at"), "guard": current["guard"]["status"], "current": True}
        )
        return {
            "url": box_link("file", entry["id"]),
            # Box counts every upload (the disable included) even when it won't list them.
            "version_number": info.get("version_number"),
            "versions_http_status": status,
            "versions": history,
        }

    def public_view(self, incident_id):
        """What the public page may show: Box web links and guard history, no raw IDs."""
        folder = self.incident_folder(incident_id)
        files = (
            [
                {"name": e["name"], "url": box_link("file", e["id"])}
                for e in self.items(folder["id"])
                if e.get("type") == "file"
            ]
            if folder
            else []
        )
        return {
            "folder_url": box_link("folder", folder["id"]) if folder else None,
            "files": sorted(files, key=lambda f: f["name"]),
            "guard": self.guard_history(incident_id),
            "note": "Box links open for the Box account owner; the folder is not shared publicly.",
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
                    folder, "incident.json", json.dumps(record, indent=2).encode(), "application/json"
                )
                summary = next(
                    (e for e in self.items(folder["id"]) if e["name"] == "summary.md"), None
                )
                if summary:
                    text = self.gateway.request(
                        "box", self.connection, "GET",
                        f"/2.0/files/{summary['id']}/content", box_download=True,
                    )["body"].decode()
                    text = re.sub(r"(?m)^- Guard: .*$", "- Guard: " + guard_line(record), text)
                    self.write_into(folder, "summary.md", text.encode(), "text/markdown")
        except (LGMError, KeyError, ValueError):
            pass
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


class PineconeMemory:
    """Integrated-embedding record API, pinned to 2025-10.

    Verified live 30 Dec 2026: the Fly Pinecone connector resolves the index host
    itself from `/indexes/NAME/...`; it 403s `/indexes/NAME/namespaces/...` paths.
    """

    def __init__(self, gateway, connection, index_name, namespace="lgm"):
        if not re.fullmatch(r"[a-z0-9]([a-z0-9-]{0,43}[a-z0-9])?", index_name):
            raise LGMError("Set LGM_PINECONE_INDEX to the Pinecone index name")
        self.gateway, self.connection, self.query = gateway, connection, "pinecone"
        self.base = (
            f"/indexes/{index_name}/records/namespaces/"
            + urllib.parse.quote(namespace, safe="")
        )

    def index(self, record):
        validate_record(record)
        text = {
            "_id": record["id"],
            "incident_id": record["id"],
            "chunk_text": record["summary"],
            "box_record_id": record.get("_box_record_id", record["id"]),
            "environment": record["environment"]["backend"],
        }
        return self.gateway.request(
            self.query,
            self.connection,
            "POST",
            self.base + "/upsert",
            (json.dumps(text) + "\n").encode(),
            {
                "Content-Type": "application/x-ndjson",
                "X-Pinecone-Api-Version": "2025-10",
            },
        )

    def search(self, query):
        result = self.gateway.json(
            self.query,
            self.connection,
            "POST",
            self.base + "/search",
            {
                "query": {"inputs": {"text": query}, "top_k": 5},
                "fields": ["incident_id", "box_record_id", "environment"],
            },
            {"X-Pinecone-Api-Version": "2025-10"},
        )
        return [
            {
                "id": hit["fields"].get("incident_id", hit.get("_id")),
                "score": hit.get("_score", 0),
            }
            for hit in result["result"]["hits"]
        ]


# Pinecone llama-text-embed-v2 cosine score below which a hit is "no similar
# incident". Calibrated on half of examples/retrieval-cases-v2.json, tested on
# the other half (docs/connectors.md, .lgm/pinecone-benchmark-v2.json).
PINECONE_MIN_SCORE = 0.25


class Retrieval:
    def __init__(self, authority, semantic=None, min_score=PINECONE_MIN_SCORE):
        self.authority, self.semantic, self.min_score = authority, semantic, min_score

    def search(self, query, environment=None):
        mode, note = ("pinecone" if self.semantic else "keyword"), None
        try:
            hits = (
                [h for h in self.semantic.search(query) if h["score"] >= self.min_score]
                if self.semantic
                else keyword_search(self.authority.list(), query)
            )
        except Exception:
            if not self.semantic:
                raise
            # Pinecone down must not take search down: answer from the Box records instead.
            mode, note = "keyword-fallback", "Pinecone unavailable, keyword fallback"
            hits = keyword_search(self.authority.list(), query)
        current = []
        for hit in hits:
            try:
                record = self.authority.get(hit["id"])
            except LGMError:
                continue
            if (
                record["status"] != "applied"
                or record["guard"]["status"] != "active"
                or (environment and record["environment"]["backend"] != environment)
            ):
                continue
            current.append(
                {
                    "id": record["id"],
                    "summary": record["summary"],
                    "score": hit["score"],
                    "repair": record["repair"],
                    "environment": record["environment"],
                    "authoritative": True,
                    "authorizes_repair": False,
                }
            )
        return {
            "provider": "pinecone-experimental" if mode == "pinecone" else "keyword",
            "mode": mode,
            "note": note,
            "results": current,
            "no_match": not current,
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
                [h["id"] for h in raw if h["score"] >= self.min_score]
                if self.semantic
                else None
            )
            row = {"query": case["query"], "expected": sorted(expected), "search_ms": elapsed}
            for name, ids in (("keyword", keyword), ("semantic", found)):
                if ids is None:
                    row.update({f"{name}_hit": None, f"{name}_top1": None, f"{name}_rr": None})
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


class Deepgram:
    def __init__(self, gateway, connection):
        self.gateway, self.connection = gateway, connection

    def transcribe(self, audio, content_type):
        return self.transcribe_full(audio, content_type)[0]

    def transcribe_full(self, audio, content_type):
        """(transcript, audio seconds Deepgram billed) so the public desk can meter minutes."""
        if (
            not audio
            # Base64 twice in the Gateway (~1.8x) must stay under ARGS_TOTAL.
            or len(audio) > 250000
            or content_type
            not in {"audio/webm", "audio/ogg", "audio/wav", "audio/mpeg", "audio/mp4"}
        ):
            raise LGMError("Use a short prerecorded audio clip under 250 KB")
        result = self.gateway.request(
            "deepgram",
            self.connection,
            "POST",
            "/v1/listen?model=nova-3&smart_format=true&mip_opt_out=true",
            audio,
            {"Content-Type": content_type},
        )
        body = json.loads(result["body"])
        transcript = body["results"]["channels"][0]["alternatives"][0]["transcript"]
        return transcript, float((body.get("metadata") or {}).get("duration") or 0)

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
}
AUDIT_METADATA = ("run_id", "detail", "status", "count")
AGENT = {"id": "lgm-controller", "type": "agent", "name": "Last Good Machine"}


def pkce_pair():
    verifier = base64.urlsafe_b64encode(uuid.uuid4().bytes + uuid.uuid4().bytes).rstrip(b"=").decode()
    verifier += uuid.uuid4().hex  # 43 + 32 chars, inside RFC 7636's 43..128
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    return verifier, challenge.rstrip(b"=").decode()


def audit_events(kind, run_id, body, run=None):
    """Map a controller journal event to WorkOS audit events: [(action, actor, target, metadata)]."""
    body = body if isinstance(body, dict) else {}
    meta = {"run_id": run_id}
    if kind in {"investigation", "rewind_preview"}:
        forks = body.get("tests_used") if kind == "investigation" else len(body.get("verification") or []) or 1
        return [("checkpoint.forked", AGENT, {"id": body.get("id") or run_id, "type": "checkpoint"},
                 dict(meta, detail=kind, status=str(body.get("status")), count=str(forks)))]
    if kind == "action_not_executed" and body.get("status") == "blocked":
        return [("guard.blocked", AGENT, {"id": body.get("id") or run_id, "type": "guard"},
                 dict(meta, detail=str((body.get("input") or {}).get("command") or (body.get("input") or {}).get("path"))[:400]))]
    if kind == "fresh_session_guard" and (body.get("guard") or {}).get("decision") == "block":
        action = body.get("action") or {}
        return [("guard.blocked", AGENT, {"id": run_id + "-night-two", "type": "guard"},
                 dict(meta, detail=str(action.get("command"))[:400], status="fresh_session"))]
    if kind == "repair_proposal":
        return [("repair.proposed", AGENT, {"id": body.get("id") or run_id, "type": "repair"},
                 dict(meta, detail=str((body.get("proposal") or {}).get("op")), status=str(body.get("status"))))]
    approver = (run or {}).get("declined_by" if kind == "declined" else "approved_by") or {}
    actor = {
        "id": approver.get("user_id") or "operator-token",
        "type": "user" if approver.get("user_id") else "operator",
        "name": approver.get("name") or "Operator",
    }
    if kind == "application" and body.get("status") == "applied":
        return [("repair.approved", actor, {"id": body.get("proposal_id") or run_id, "type": "repair"},
                 dict(meta, detail="applied", status=approver.get("via") or "token"))]
    if kind == "declined":
        return [("repair.declined", actor, {"id": run_id, "type": "run"},
                 dict(meta, detail=str(body.get("reason"))[:400]))]
    return []


def journal_time(body):
    """The journal's own timestamp, so a replayed emit has the same body (WorkOS dedupes on key + body)."""
    body = body if isinstance(body, dict) else {}
    for key in ("finished_at", "created_at", "started_at", "at"):
        try:
            moment = datetime.fromisoformat(str(body[key])).astimezone(timezone.utc)
            return moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond // 1000:03d}Z"
        except (KeyError, ValueError):
            continue
    return None


class WorkOS:
    def __init__(self, gateway, connection, organization_id, client_id=None, count_file=None, query="workos"):
        self.gateway, self.connection, self.query = gateway, connection, query
        self.organization_id, self.client_id = organization_id, client_id
        self.count_file = Path(count_file) if count_file else None
        self.lock = threading.Lock()
        self.runner = None  # set to an executor's submit; None runs inline (tests, CLI)

    def call(self, method, path, payload=None, headers=None):
        return self.gateway.json(self.query, self.connection, method, path, payload, headers)

    def create_schemas(self):
        meta = {"type": "object", "properties": {k: TEXT for k in AUDIT_METADATA}}
        return {
            action: self.call(
                "POST",
                f"/audit_logs/actions/{action}/schemas",
                {"targets": [{"type": target}], "metadata": meta},
            ).get("version")
            for action, target in AUDIT_SCHEMAS.items()
        }

    @staticmethod
    def idempotency_key(run_id, action, target_id):
        return hashlib.sha256(f"{run_id}|{action}|{target_id}".encode()).hexdigest()

    def emit(self, action, actor, targets, metadata, occurred_at=None):
        if action not in AUDIT_SCHEMAS:
            raise LGMError("Unknown audit action")
        meta = {k: str(v)[:500] for k, v in (metadata or {}).items() if k in AUDIT_METADATA and v is not None}
        at = occurred_at or time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())
        self.call(
            "POST",
            "/audit_logs/events",
            {
                "organization_id": self.organization_id,
                "event": {
                    "action": action,
                    "occurred_at": at,
                    "version": 1,
                    "actor": actor,
                    "targets": targets,
                    "context": {"location": "fly-sprite", "user_agent": "last-good-machine"},
                    "metadata": meta,
                },
            },
            {"Idempotency-Key": self.idempotency_key(meta.get("run_id", ""), action, targets[0]["id"])},
        )
        self.count(at)
        return {"action": action, "occurred_at": at}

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
        events = audit_events(kind, run_id, body, store.get("run", run_id) if kind in {"application", "declined"} else None) if run_id else []
        for action, actor, target, meta in events:
            def send(action=action, actor=actor, target=target, meta=meta, at=journal_time(body)):
                try:
                    receipt = self.emit(action, actor, [target], meta, at)
                    store.event(run_id, "workos_audit", dict(receipt, status="sent"))
                except Exception as error:
                    store.event(run_id, "workos_audit", {"action": action, "status": "failed", "error": type(error).__name__, "at": now()})
            if self.runner:
                self.runner(send)
            else:
                send()

    def export(self, days=30, wait=30):
        end = time.time()
        stamp = lambda t: time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(t))
        made = self.call("POST", "/audit_logs/exports", {
            "organization_id": self.organization_id,
            "range_start": stamp(end - min(days, 30) * 86400),
            "range_end": stamp(end),
        })
        result = made
        for _ in range(max(1, wait // 2)):
            if result.get("state") != "pending":
                break
            time.sleep(2)
            result = self.call("GET", "/audit_logs/exports/" + urllib.parse.quote(made["id"], safe=""))
        return {"state": result.get("state"), "url": result.get("url"), "created_at": made.get("created_at")}

    def authorize_url(self, redirect_uri, state, challenge):
        return WORKOS_BASE + "/user_management/authorize?" + urllib.parse.urlencode({
            "client_id": self.client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "provider": "authkit",
            "state": state,
        })

    def authenticate(self, code, verifier):
        result = self.call("POST", "/user_management/authenticate", {
            "client_id": self.client_id,
            "grant_type": "authorization_code",
            "code": code,
            "code_verifier": verifier,
        })
        user = result.get("user") or {}
        if not isinstance(user.get("id"), str):
            raise LGMError("WorkOS returned no user")
        return {"id": user["id"], "first_name": user.get("first_name") or user.get("email", "").split("@")[0] or "Owner"}
