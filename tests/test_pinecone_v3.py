import json
import re
import sys
from pathlib import Path

import pytest

from lgm.guards import assess
from lgm.integrations import ConnectorError, Gateway, PineconeMemory, Retrieval

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import pinecone_bench_v3 as bench  # noqa: E402


def words(text):
    return set(re.findall(r"[a-z0-9]+", text.casefold()))


class FakePinecone:
    """Records API behind the gateway interface. Scores are word overlap."""

    def __init__(self, integrated=True, standalone=True, down=False):
        self.rows, self.calls = {}, []
        self.integrated, self.standalone, self.down = integrated, standalone, down

    def json(self, *args, **kwargs):
        return Gateway.json(self, *args, **kwargs)

    def request(self, query, connection, method, path, body=None, headers=None, **kw):
        self.calls.append(path)
        if self.down:
            raise ConnectorError("down", 502)
        if path.endswith("/upsert"):
            for line in body.decode().splitlines():
                row = json.loads(line)
                self.rows[row["_id"]] = row
            return {"body": b"", "status": 201}
        data = json.loads(body)
        if path == "/rerank":
            if not self.standalone:
                raise ConnectorError("no rerank", 403)
            q = words(data["query"])
            scored = [
                {"index": i, "score": len(q & words(d["text"])) / max(len(q), 1)}
                for i, d in enumerate(data["documents"])
            ]
            return self.ok({"data": scored})
        if "rerank" in data and not self.integrated:
            raise ConnectorError("unsupported", 400)
        q = words(data["query"]["inputs"]["text"])
        env = (data["query"].get("filter") or {}).get("environment", {}).get("$eq")
        hits = []
        for row in self.rows.values():
            if env and row["environment"] != env:
                continue
            overlap = len(q & words(row["chunk_text"])) / max(len(q), 1)
            score = overlap if "rerank" in data else 0.2 + overlap / 4
            hits.append({"_id": row["_id"], "_score": score, "fields": row})
        hits.sort(key=lambda h: -h["_score"])
        top = data["rerank"]["top_n"] if "rerank" in data else data["query"]["top_k"]
        return self.ok({"result": {"hits": hits[:top]}})

    @staticmethod
    def ok(payload):
        return {"body": json.dumps(payload).encode(), "status": 200}


def library(gateway):
    memory = PineconeMemory(gateway, "conn", "lgm-incidents", "lgm-bench-v3")
    items = bench.records()
    memory.upsert([PineconeMemory.row(r) for r in items])
    return memory, bench.Authority(items)


def test_upsert_carries_resource_project_op_and_search_pushes_filter_and_rerank():
    gateway = FakePinecone()
    memory, _ = library(gateway)
    row = gateway.rows["incident-bench-helper"]
    assert row["resource"] == ".local/bin/lgm-report"
    assert row["project"] == "Project B" and row["op"] == "restore_file"
    hits = memory.search("lgm-report helper deleted", "bench-v3")
    assert hits[0]["id"] == "incident-bench-helper"
    assert hits[0]["kind"] == "integrated-rerank"
    assert memory.search("lgm-report helper deleted", "elsewhere") == []


def test_rerank_falls_back_to_standalone_then_cosine():
    memory, _ = library(FakePinecone(integrated=False))
    assert (
        memory.search("certificate verification", "bench-v3")[0]["kind"]
        == "standalone-rerank"
    )
    memory, _ = library(FakePinecone(integrated=False, standalone=False))
    hits = memory.search("certificate verification", "bench-v3")
    assert hits[0]["kind"] == "cosine-fallback"
    # cosine-fallback scores are judged by the cosine cutoff, not the rerank one
    assert Retrieval(None, memory).cutoff(hits[0]["kind"]) == 0.25


def test_uncalibrated_score_never_holds_when_the_reranker_is_down():
    """Round 9: 2 of 3 holds were false alarms on cosine-fallback (reranker HTTP 429). Guard v5's
    rule: a score kind without a calibrated cutoff never holds, however high it is."""
    memory, authority = library(FakePinecone(integrated=False, standalone=False))
    retrieval = Retrieval(authority, memory)
    guards = [r["guard"] for r in authority.list()]
    action = {"kind": "execute", "command": "rm shared/certs/root-ca.pem"}
    decision = retrieval.review_action(assess(action, guards), action, "bench-v3")
    assert decision["decision"] == "allow"
    assert decision["semantic"]["nearest"]["score_kind"] == "cosine-fallback"
    assert (
        decision["semantic"]["note"] == "uncalibrated cosine-fallback score, so no hold"
    )
    for kind in ("cosine", "cosine-fallback", "bm25", "keyword", "none"):
        assert retrieval.guard_cutoff(kind) is None


def test_why_it_matched_shows_both_ranks_cutoff_rejects_and_box_recheck():
    memory, authority = library(FakePinecone())
    authority.items["incident-bench-cert"]["guard"]["status"] = "disabled"
    result = Retrieval(authority, memory, rerank_min_score=0.3).search(
        "shared certs removed so https certificate verification failed", "bench-v3"
    )
    assert result["mode"] == "pinecone" and result["score_kind"] == "integrated-rerank"
    assert result["cutoff"] == 0.3
    assert {
        "id": "incident-bench-cert",
        "rank": 1,
        "reason": "guard not active",
    } in result["rejected"]
    why = result["results"][0]["why_it_matched"]
    assert {"cosine_rank", "cosine_score", "rank", "score", "cutoff"} <= set(why)
    assert why["box_recheck"]["authorizes_repair"] is False
    assert all(r["authorizes_repair"] is False for r in result["results"])
    assert any(r["reason"] == "below cutoff" for r in result["rejected"])


def test_semantic_guard_reviews_reworded_repeat_never_blocks_and_fails_open():
    memory, authority = library(FakePinecone())
    # the fake rerank scores word overlap (the effect line dilutes it), so these mechanics
    # tests keep the old 12-case guard cutoff and a lower fake search cutoff
    retrieval = Retrieval(
        authority, memory, rerank_min_score=0.4, guard_min_score=0.085
    )
    guards = [r["guard"] for r in authority.list()]
    action = {"kind": "execute", "command": "rm shared/certs/root-ca.pem"}
    path_only = assess(action, guards)
    assert path_only["decision"] == "allow"
    decision = retrieval.review_action(path_only, action, "bench-v3")
    assert decision["decision"] == "review"
    assert "looks like incident incident-bench-cert" in decision["reason"]
    assert "target differs" in decision["reason"]
    harmless = {"kind": "execute", "command": "rm project-a/coverage.xml"}
    assert (
        retrieval.review_action(assess(harmless, guards), harmless, "bench-v3")[
            "decision"
        ]
        == "allow"
    )
    blocked = {"kind": "execute", "command": "rm shared/certs/ca.pem"}
    assert (
        retrieval.review_action(assess(blocked, guards), blocked, "bench-v3")[
            "decision"
        ]
        == "block"
    )
    down = Retrieval(
        authority, PineconeMemory(FakePinecone(down=True), "c", "lgm-incidents")
    )
    failed = down.review_action(path_only, action, "bench-v3")
    assert failed["decision"] == "allow"
    assert failed["semantic"] == {
        "checked": False,
        "note": "Pinecone unavailable, path-only guard",
    }


def test_controller_uses_semantic_guard(tmp_path):
    from lgm.app import Application

    app = Application(tmp_path)
    assert app.controller.retrieval is app.retrieval
    assert app.try_guard("rm project-a/coverage.xml")["decision"] == "allow"


def test_bench_scoring_and_digests(tmp_path):
    rows = [
        {
            "n": 0,
            "expected": ["a"],
            "dense": [["a", 0.4]],
            "rerank": [["a", 0.9]],
            "keyword": [["b", 2]],
            "dense_ms": 10,
            "rerank_ms": 20,
            "keyword_ms": 0,
            "set": "x",
        },
        {
            "n": 1,
            "expected": [],
            "dense": [["a", 0.3]],
            "rerank": [["a", 0.01]],
            "keyword": [],
            "dense_ms": 30,
            "rerank_ms": 40,
            "keyword_ms": 0,
            "set": "x",
        },
    ]
    m = bench.metrics(rows, "rerank", 0.5)
    assert (m["recall@1"], m["decoy_rejected"], m["mrr"]) == (1, 1, 1.0)
    assert bench.metrics(rows, "keyword", None)["recall@5"] == 0
    cal = bench.calibrate(rows, "rerank")
    assert 0.0 <= cal["best_range"][0] <= cal["chosen"] <= cal["best_range"][1]
    gateway = bench.DigestGateway(FakePinecone(), tmp_path)
    memory, _ = library(gateway)
    memory.search("helper", "bench-v3")
    digests = sorted(tmp_path.glob("*.json"))
    assert len(digests) == 2
    last = json.loads(digests[-1].read_text())
    assert last["request"]["rerank"] == "bge-reranker-v2-m3"
    assert last["request"]["filter"] == {"environment": {"$eq": "bench-v3"}}
    assert "conn" not in digests[-1].read_text()


@pytest.mark.parametrize("name", ["queries-github.json", "queries-outside.json"])
def test_committed_query_sets_are_labelled(name):
    data = json.loads(
        (ROOT / "examples" / "pinecone-bench-v3" / name).read_text(encoding="utf-8")
    )
    ids = {r["id"] for r in bench.records()}
    for q in data["queries"]:
        assert set(q["expected"]) <= ids
        if name == "queries-github.json":
            assert q["source"].startswith("https://github.com/")
    cases = json.loads(
        (ROOT / "examples" / "guard-cases.json").read_text(encoding="utf-8")
    )["cases"]
    assert sum(c["expect"] == "review" for c in cases) >= 10
    assert sum(c["expect"] == "allow" for c in cases) >= 10


def test_semantic_guard_checks_write_file_like_cp():
    memory, authority = library(FakePinecone())
    # the fake rerank scores word overlap (the effect line dilutes it), so these mechanics
    # tests keep the old 12-case guard cutoff and a lower fake search cutoff
    retrieval = Retrieval(
        authority, memory, rerank_min_score=0.4, guard_min_score=0.085
    )
    guards = [r["guard"] for r in authority.list()]
    # Empty content: the fake rerank scores word overlap, so content words would dilute it.
    action = {"kind": "write_file", "path": "shared/certs/root-ca.pem", "content": ""}
    decision = retrieval.review_action(assess(action, guards), action, "bench-v3")
    assert decision["decision"] == "review"
    assert decision["semantic"]["query"].startswith("write shared/certs/root-ca.pem")
    harmless = {"kind": "write_file", "path": "project-a/coverage.xml", "content": "x"}
    assert (
        retrieval.review_action(assess(harmless, guards), harmless, "bench-v3")[
            "decision"
        ]
        == "allow"
    )


def test_published_incident_is_indexed_so_the_next_night_is_reviewed(tmp_path):
    # Root cause of the N3-isolate misses: nights published to Box but never upserted to Pinecone.
    from lgm.app import Application
    from lgm.integrations import BoxMemory
    from lgm.memory import MemoryManager
    from tests.test_box_governance import OwnerBox

    app = Application(tmp_path)
    box = BoxMemory(OwnerBox(), "conn", "7")
    app.authority = app.retrieval.authority = box
    app.memory = app.controller.memory = MemoryManager(app.store, box)
    pinecone = FakePinecone()
    app.semantic = app.retrieval.semantic = PineconeMemory(
        pinecone, "c", "lgm-incidents"
    )
    app.retrieval.guard_min_score = 0.085  # fake rerank scores; see above
    run = app.sample(use_venvs=False, full=True)
    assert run["pinecone_index"]["status"] == "indexed"
    incident = run["incident"]
    assert pinecone.rows[incident["id"]]["environment"] == app.backend.kind
    action = {
        "kind": "write_file",
        "path": incident["guard"]["resource"],
        "content": "",
    }
    later = app.retrieval.review_action({"decision": "allow"}, action, app.backend.kind)
    assert (
        later["decision"] == "review" and later["semantic"]["match"] == incident["id"]
    )


def test_index_failure_is_recorded_and_never_breaks_publish(tmp_path):
    from lgm.app import Application
    from lgm.integrations import BoxMemory
    from lgm.memory import MemoryManager
    from tests.test_box_governance import OwnerBox

    app = Application(tmp_path)
    box = BoxMemory(OwnerBox(), "conn", "7")
    app.authority = app.retrieval.authority = box
    app.memory = app.controller.memory = MemoryManager(app.store, box)
    app.semantic = PineconeMemory(FakePinecone(down=True), "c", "lgm-incidents")
    run = app.sample(use_venvs=False, full=True)
    assert run["box_folder"] == "published"
    assert run["pinecone_index"]["status"] == "failed"


def test_product_guard_cutoff_is_the_guard_v3_calibration():
    import json
    from pathlib import Path

    from lgm.integrations import GUARD_MIN_SCORE

    v3 = Path(__file__).resolve().parents[1] / "examples/pinecone-guard-v3/results.json"
    chosen = json.loads(v3.read_text(encoding="utf-8"))["product_cutoff"]
    assert GUARD_MIN_SCORE == chosen == 0.825
    assert Retrieval(None).guard_min_score == 0.825
