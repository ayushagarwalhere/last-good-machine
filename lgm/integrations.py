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


class BoxMemory:
    kind = "box-experimental"

    def __init__(self, gateway, connection, folder):
        if not re.fullmatch(r"[0-9]+", str(folder)):
            raise LGMError("Set LGM_BOX_FOLDER_ID to the incident folder's numeric ID")
        self.gateway, self.connection, self.folder = gateway, connection, str(folder)

    def entries(self):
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
                f"/2.0/folders/{self.folder}/items?{query}",
            )
            entries.extend(
                e
                for e in page["entries"]
                if e.get("type") == "file"
                and e.get("name", "").startswith("lgm-incident-")
                and e["name"].endswith(".json")
            )
            marker = page.get("next_marker")
            if not marker:
                return entries
            if marker in seen or len(entries) > 1000:
                raise LGMError(
                    "Box pagination did not finish within the incident limit"
                )
            seen.add(marker)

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
        boundary = "lgm" + uuid.uuid4().hex
        attributes = {"name": "lgm-" + record["id"] + ".json"}
        if not entry:
            attributes["parent"] = {"id": self.folder}
        body = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="attributes"\r\nContent-Type: application/json\r\n\r\n'
            + json.dumps(attributes)
            + f'\r\n--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="incident.json"\r\nContent-Type: application/json\r\n\r\n'
            + json.dumps(record)
            + f"\r\n--{boundary}--\r\n"
        ).encode()
        if entry and not re.fullmatch(r"[0-9]+", str(entry["id"])):
            raise LGMError("Invalid Box file ID")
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
        return self.upload(record, entry)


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


class Retrieval:
    def __init__(self, authority, semantic=None):
        self.authority, self.semantic = authority, semantic

    def search(self, query, environment=None):
        hits = (
            self.semantic.search(query)
            if self.semantic
            else keyword_search(self.authority.list(), query)
        )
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
            "provider": "pinecone-experimental" if self.semantic else "keyword",
            "results": current,
        }

    def benchmark(self, cases):
        rows = []
        records = self.authority.list()
        for case in cases:
            expected = set(case["expected"])
            keyword = keyword_search(records, case["query"])
            start = time.monotonic()
            semantic = self.search(case["query"])
            found = semantic["results"] if self.semantic else None
            rows.append(
                {
                    "query": case["query"],
                    "keyword_hit": bool(expected & {r["id"] for r in keyword}),
                    "semantic_hit": bool(expected & {r["id"] for r in found})
                    if self.semantic
                    else None,
                    # Top-5 over a tiny library is near-trivial; top-1 is the real test.
                    "keyword_top1": bool(keyword) and keyword[0]["id"] in expected,
                    "semantic_top1": bool(found) and found[0]["id"] in expected
                    if self.semantic
                    else None,
                    "search_ms": round((time.monotonic() - start) * 1000),
                }
            )
        totals = {
            key: sum(1 for row in rows if row[key])
            for key in ("keyword_hit", "keyword_top1", "semantic_hit", "semantic_top1")
        }
        return {
            "cases": rows,
            "totals": dict(totals, cases=len(rows)),
            "semantic_configured": self.semantic is not None,
            "recommendation": "Measure on a labeled library before expanding semantic retrieval",
        }


class Deepgram:
    def __init__(self, gateway, connection):
        self.gateway, self.connection = gateway, connection

    def transcribe(self, audio, content_type):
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
            "/v1/listen?model=nova-3&smart_format=true",
            audio,
            {"Content-Type": content_type},
        )
        return json.loads(result["body"])["results"]["channels"][0]["alternatives"][0][
            "transcript"
        ]

    def speak(self, text):
        return self.gateway.request(
            "deepgram",
            self.connection,
            "POST",
            "/v1/speak?model=aura-2-thalia-en",
            json.dumps({"text": text[:1800]}).encode(),
            {"Content-Type": "application/json"},
        )
