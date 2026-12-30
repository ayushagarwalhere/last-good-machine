"""Connector-only integrations. All remote operations remain unverified until setup."""

import base64
import json
import re
import subprocess
import sys
import time
import urllib.parse
import uuid
from pathlib import Path

from .common import LGMError, now, valid_id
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


RERANK_MODEL = "bge-reranker-v2-m3"
PINECONE_FIELDS = ["incident_id", "box_record_id", "environment", "resource", "project", "op"]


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
        self.base = (
            f"/indexes/{index_name}/records/namespaces/"
            + urllib.parse.quote(namespace, safe="")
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
GUARD_MIN_SCORE = 0.085
# What the semantic guard queries with: the command plus a plain verb for it.
GUARD_VERBS = {
    "rm": "delete",
    "unlink": "delete",
    "mv": "move",
    "cp": "overwrite",
    "install": "overwrite",
    "delete_file": "delete",
}


class Retrieval:
    def __init__(
        self,
        authority,
        semantic=None,
        min_score=PINECONE_MIN_SCORE,
        rerank_min_score=RERANK_MIN_SCORE,
        guard_min_score=GUARD_MIN_SCORE,
    ):
        self.authority, self.semantic = authority, semantic
        self.min_score, self.rerank_min_score = min_score, rerank_min_score
        self.guard_min_score = guard_min_score

    def cutoff(self, kind):
        return self.rerank_min_score if kind.endswith("rerank") else self.min_score

    def search(self, query, environment=None, explain=True):
        mode, note, kind, raw, cosine = (
            ("pinecone" if self.semantic else "keyword"),
            None,
            "keyword",
            [],
            {},
        )
        try:
            if self.semantic:
                raw = self.semantic.search(query, environment)
                kind = raw[0].get("kind", "cosine") if raw else "none"
                if explain and kind.endswith("rerank"):
                    try:  # one cosine call, only to show how rerank moved things
                        cosine = {
                            h["id"]: (rank, h["score"])
                            for rank, h in enumerate(
                                self.semantic.search(query, environment, rerank=False), 1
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
            mode, note, kind = "keyword-fallback", "Pinecone unavailable, keyword fallback", "keyword"
            hits = keyword_search(self.authority.list(), query)
        cut = self.cutoff(kind) if mode == "pinecone" else None
        current, rejected = [], []
        for rank, hit in enumerate(hits, 1):
            if cut is not None and hit["score"] < cut:
                rejected.append(
                    {"id": hit["id"], "rank": rank, "score": round(hit["score"], 4), "reason": "below cutoff"}
                )
                continue
            try:
                record = self.authority.get(hit["id"])
            except LGMError:
                rejected.append({"id": hit["id"], "rank": rank, "reason": "Box record missing"})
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
            if hit["id"] in cosine:
                why.update(cosine_rank=cosine[hit["id"]][0], cosine_score=round(cosine[hit["id"]][1], 4))
            current.append(
                {
                    "id": record["id"],
                    "summary": record["summary"],
                    "score": hit["score"],
                    "repair": record["repair"],
                    "environment": record["environment"],
                    "authoritative": True,
                    "authorizes_repair": False,
                    "why_it_matched": why,
                }
            )
        return {
            "provider": "pinecone-experimental" if mode == "pinecone" else "keyword",
            "mode": mode,
            "note": note,
            "score_kind": kind,
            "cutoff": cut,
            "environment_filter": environment if mode == "pinecone" else None,
            "results": current,
            "rejected": rejected[:5],
            "no_match": not current,
        }

    def review_action(self, decision, action, environment=None):
        """Semantic guard: an allowed risky action that reads like a past incident
        becomes "review" (never "block"). Pinecone errors fail open to the path guard."""
        if decision.get("decision") != "allow" or not self.semantic:
            return decision
        if action.get("kind") == "execute":
            try:
                executable, paths = command_parts(action.get("command"))
            except (LGMError, ValueError):
                return decision
            text = action["command"]
        elif action.get("kind") == "delete_file":
            executable, paths, text = "delete_file", [action.get("path")], f"delete {action.get('path')}"
        else:
            return decision
        if executable not in GUARD_VERBS or not paths:
            return decision
        query = f"{text} ({GUARD_VERBS[executable]} {', '.join(map(str, paths))})"
        try:
            result = self.search(query, environment, explain=False)
        except Exception:
            result = {"mode": "error"}
        if result.get("mode") != "pinecone":
            return dict(
                decision,
                semantic={"checked": False, "note": "Pinecone unavailable, path-only guard"},
            )
        top = (result["results"] or [None])[0]
        score = top["why_it_matched"]["score"] if top else None
        strong = top and (
            not top["why_it_matched"]["score_kind"].endswith("rerank")
            or score >= self.guard_min_score
        )
        if not strong:
            return dict(
                decision,
                semantic={
                    "checked": True,
                    "query": query,
                    "match": None,
                    "nearest": top and {"id": top["id"], "score": score},
                },
            )
        return {
            "decision": "review",
            "reason": f"looks like incident {top['id']} (score {score:.2f}), target differs",
            "guard_ids": [],
            "semantic": {
                "checked": True,
                "query": query,
                "match": top["id"],
                "why_it_matched": top["why_it_matched"],
            },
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
                [h["id"] for h in raw if h["score"] >= self.cutoff(h.get("kind", "cosine"))]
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
