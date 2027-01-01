"""Hybrid Documents API client and the Pinecone memory lifecycle, against a fake gateway that
answers in the shapes seen live (examples/connector-probes/receipt-b9-pinecone.json)."""

import json
import re

from lgm.guards import assess
from lgm.integrations import ConnectorError, Gateway, PineconeDocuments, Retrieval
from tests.test_pinecone_v3 import bench


def words(text):
    return set(re.findall(r"[a-z0-9]+", text.casefold()))


class FakeDocs:
    """Documents API: writes show up only after `lag` fetches (eventual consistency)."""

    def __init__(self, lag=1, rerank=True, flaky=0):
        self.docs, self.pending, self.calls = {}, [], []
        self.lag, self.rerank_ok, self.flaky = lag, rerank, flaky

    def json(self, *args, **kwargs):
        return Gateway.json(self, *args, **kwargs)

    def request(self, query, connection, method, path, body=None, headers=None, **kw):
        self.calls.append((path, (headers or {}).get("X-Pinecone-Api-Version")))
        if self.flaky:
            self.flaky -= 1
            raise ConnectorError("upstream", 502)
        data = json.loads(body)
        if path == "/rerank":
            if not self.rerank_ok:
                raise ConnectorError("quota", 429)
            q = words(data["query"])
            return self.ok(
                {
                    "data": [
                        {
                            "index": i,
                            "score": len(q & words(d["text"])) / max(len(q), 1),
                        }
                        for i, d in enumerate(data["documents"])
                    ]
                }
            )
        op = path.rsplit("/", 1)[1]
        if op == "upsert":
            for doc in data["documents"]:
                self.pending.append([self.lag, json.loads(json.dumps(doc))])
            return self.ok({"upserted_count": len(data["documents"])})
        self.settle()
        if op == "fetch":
            return self.ok(
                {"documents": {i: self.docs[i] for i in data["ids"] if i in self.docs}}
            )
        assert op == "search", path

        def passes(d, key, cond):
            if "$in" in cond:  # a list field matches if any element is in the list
                have = d.get(key)
                have = have if isinstance(have, list) else [have]
                return bool(set(have) & set(cond["$in"]))
            return d.get(key) == cond["$eq"]

        rows = [
            d
            for d in self.docs.values()
            if all(
                passes(d, k, v)
                for part in data["filter"]["$and"]
                for k, v in part.items()
            )
        ]
        ranked = []
        for clause in data["score_by"]:
            q = words(clause["query"])
            extra = clause["type"] == "text"
            scored = [
                (
                    len(
                        q
                        & words(
                            d["chunk_text"] + (" " + d["resource"] if extra else "")
                        )
                    ),
                    d["_id"],
                )
                for d in rows
            ]
            if extra:
                scored = [s for s in scored if s[0]]
            ranked.append(
                {i: (r, s) for r, (s, i) in enumerate(sorted(scored, reverse=True), 1)}
            )

        def rrf(doc_id):
            return sum(1 / (60 + one[doc_id][0]) for one in ranked if doc_id in one)

        matches = []
        for d in sorted(rows, key=lambda d: -rrf(d["_id"])):
            if not any(d["_id"] in one for one in ranked):
                continue
            match = dict(d, _score=rrf(d["_id"]))
            if len(ranked) > 1:
                match["_clauses"] = [
                    {"rank": one[d["_id"]][0], "score": one[d["_id"]][1]}
                    if d["_id"] in one
                    else None
                    for one in ranked
                ]
            matches.append(match)
        return self.ok({"matches": matches[: data["top_k"]]})

    def settle(self):
        for item in self.pending:
            item[0] -= 1
        for _, doc in [p for p in self.pending if p[0] < 0]:
            self.docs[doc["_id"]] = doc
        self.pending = [p for p in self.pending if p[0] >= 0]

    @staticmethod
    def ok(payload):
        return {"body": json.dumps(payload).encode(), "status": 200}


def memory(gateway):
    return PineconeDocuments(
        gateway, "conn", "lgm-hybrid", "bench-v4", sleep=lambda s: None
    )


def loaded(gateway=None):
    gateway = gateway or FakeDocs()
    docs = memory(gateway)
    items = bench.records()
    docs.upsert([PineconeDocuments.doc(r) for r in items])
    docs.wait_visible(items[-1]["id"])
    return gateway, docs, items


def test_hybrid_search_reports_both_clause_ranks_and_reranks():
    gateway, docs, items = loaded()
    hits = docs.search("deleted the report helper in .local/bin", "bench-v3")
    assert hits[0]["kind"] == "hybrid-rerank"
    assert set(hits[0]["clauses"]) == {"semantic", "lexical"}
    assert hits[0]["fused_rank"] >= 1
    assert all(v == "2026-10" for p, v in gateway.calls if "/documents/" in p)
    assert ("/rerank", "2025-10") in gateway.calls


def test_rrf_scores_are_never_thresholded_and_never_hold():
    gateway, docs, items = loaded(FakeDocs(rerank=False))
    authority = bench.Authority(items)
    retrieval = Retrieval(authority, docs)
    result = retrieval.search("report helper deleted", "bench-v3")
    assert result["score_kind"] == "rrf" and result["cutoff"] is None
    assert result["results"] and "clauses" in result["results"][0]["why_it_matched"]
    assert result["provider"] == "pinecone"
    action = {"kind": "execute", "command": "rm project-a/bin/lgm-report"}
    guards = [r["guard"] for r in items]
    decision = retrieval.review_action(assess(action, guards), action, "bench-v3")
    assert decision["decision"] == "allow"  # rank fusion alone never holds a command


def test_retire_and_dismissals_live_in_pinecone():
    gateway, docs, items = loaded()
    first = items[0]["id"]
    seen = docs.retire(first, "you moved guard-x.txt into guard-off")
    assert seen["visible"] and seen["polls"] >= 1
    assert gateway.docs[first]["status"] == "retired"
    assert gateway.docs[first]["chunk_text"] == items[0]["summary"]  # carried over
    hits = docs.search(items[0]["summary"], "bench-v3")
    assert first not in [h["id"] for h in hits]  # gone server-side, not just in Python
    second = items[1]["id"]
    assert docs.dismissed(second)["verdicts_dismissed"] == 1
    assert docs.dismissed(second)["verdicts_dismissed"] == 2
    assert docs.dismissed("incident-nope") is None


def test_owner_dismissals_stop_the_hold():
    gateway, docs, items = loaded()
    authority = bench.Authority(items)
    retrieval = Retrieval(authority, docs, guard_min_score=0.1)
    guards = [r["guard"] for r in items]
    action = {"kind": "execute", "command": "rm project-a/bin/lgm-report"}
    held = retrieval.review_action(assess(action, guards), action, "bench-v3")
    assert held["decision"] == "review"
    match = held["semantic"]["match"]
    docs.dismissed(match)
    docs.dismissed(match)
    later = retrieval.review_action(assess(action, guards), action, "bench-v3")
    assert later["decision"] == "allow"
    assert "dismissed 2" in later["semantic"]["note"]


def test_wait_gives_up_after_the_timeout_and_says_so(monkeypatch):
    clock = iter(range(100))
    monkeypatch.setattr("lgm.integrations.time.monotonic", lambda: next(clock))
    docs = memory(FakeDocs(lag=99))
    docs.upsert([{"_id": "x", "chunk_text": "t", "status": "active"}])
    entry = docs.wait_visible("x", timeout=5)
    assert entry["visible"] is False and docs.log[-1] is entry


def test_gateway_502_is_retried():
    gateway = FakeDocs(flaky=2)
    assert memory(gateway).fetch(["a"]) == {}
