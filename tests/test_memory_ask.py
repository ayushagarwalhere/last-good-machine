"""Ask the memory: read-only, top 3, each hit reread from Box with its sha1 checked, capped and
rate-limited, nothing secret in the answer (docs/memory-card.md)."""

import hashlib
import json
from unittest.mock import patch

from lgm import server as server_module
from lgm.integrations import BoxMemory, Retrieval
from tests.test_pinecone_v3 import bench
from tests.test_server_public import PublicDesk

EFFECT = (
    "\nEffect: starts proj-a at boot; binds port 8080; overwrites .config/cron/crontab."
)


class FakeBox:
    """Box as the connector shows it: folder items with sha1, file bytes by id."""

    def __init__(self, records, corrupt=()):
        self.files = {}
        for n, r in enumerate(records, 1):
            body = json.dumps(r).encode()
            self.files[str(n)] = (f"lgm-{r['id']}.json", body, r["id"] in corrupt)

    def json(self, query, connection, method, path, payload=None, headers=None):
        assert "/items" in path, path
        return {
            "entries": [
                {
                    "type": "file",
                    "id": i,
                    "name": name,
                    "etag": "1",
                    "sha1": hashlib.sha1(b"x" if bad else body).hexdigest(),
                }
                for i, (name, body, bad) in self.files.items()
            ]
        }

    def request(self, query, connection, method, path, body=None, headers=None, **kw):
        file_id = path.split("/")[3]
        return {"body": self.files[file_id][1], "status": 200}


class FakeMemory:
    """Pinecone's hits (ids and rerank scores, best first); Box decides what is shown."""

    def __init__(self, records):
        self.ids = [r["id"] for r in records]

    def search(self, query, environment=None, rerank=True):
        return [
            {"id": i, "score": 0.9 - n / 10, "kind": "hybrid-rerank", "text": ""}
            for n, i in enumerate(self.ids)
        ]


def box_app(app, corrupt=()):
    records = bench.records("local-simulation")[:4]
    records[0]["summary"] += EFFECT
    box = BoxMemory(FakeBox(records, corrupt), "conn-secret-9", "98765432101")
    box.switches = lambda root: None
    box.govern = lambda record, switches: record
    app.authority = box
    app.retrieval = Retrieval(box, FakeMemory(records), rerank_min_score=0.0)
    return records


class AskTheMemory(PublicDesk):
    def test_top_three_each_checked_against_box_sha1(self):
        records = box_app(self.app)
        result = self.app.ask_memory("lgm-report helper deleted from local bin")
        assert len(result["results"]) == 3  # 4 hits, top 3 shown
        first = result["results"][0]
        assert first["incident"] == records[0]["id"]
        want = hashlib.sha1(json.dumps(records[0]).encode()).hexdigest()
        assert first["box_check"]["sha1"] == want and first["box_check"]["sha1_ok"]
        assert first["effect"].startswith("starts proj-a at boot")
        assert result["authorizes_repair"] is False

    def test_a_hit_whose_box_bytes_do_not_match_is_not_shown(self):
        records = box_app(self.app, corrupt={"incident-bench-helper"})
        result = self.app.ask_memory("lgm-report helper deleted from local bin")
        assert records[0]["id"] not in [r["incident"] for r in result["results"]]

    def test_incidents_from_other_workbenches_are_shown(self):
        records = bench.records("sprites-experimental")[:4]
        records[0]["summary"] += EFFECT
        box = BoxMemory(FakeBox(records), "conn-secret-9", "98765432101")
        box.switches = lambda root: None
        box.govern = lambda record, switches: record
        self.app.authority = box
        self.app.retrieval = Retrieval(box, FakeMemory(records), rerank_min_score=0.0)
        result = self.app.ask_memory("lgm-report helper deleted from local bin")
        assert result["results"][0]["incident"] == records[0]["id"]
        code, body = self.request(
            "POST", "/api/public/search", {"query": "lgm-report helper deleted"}
        )
        assert code == 200, body
        found = json.loads(body)
        assert found["environment_filter"] is None
        assert records[0]["id"] in [r["id"] for r in found["results"]]

    def test_http_is_capped_limited_and_leaks_nothing(self):
        box_app(self.app)
        code, body = self.request(
            "POST", "/api/public/memory", {"query": "report helper deleted"}
        )
        assert code == 200, body
        text = body.decode()
        for secret in ("conn-secret-9", "98765432101", "namespace", "_box_record_id"):
            assert secret not in text, secret
        long = {"query": "x" * (server_module.MEMORY_QUERY_MAX + 1)}
        assert self.request("POST", "/api/public/memory", long)[0] == 400
        assert self.request("POST", "/api/public/memory", {"query": " "})[0] == 400
        with patch.dict(server_module.LIMITS, {"memory": [("client", 1, 3600)]}):
            self.request("POST", "/api/public/memory", {"query": "a"})
            code, _ = self.request("POST", "/api/public/memory", {"query": "b"})
        assert code == 429
