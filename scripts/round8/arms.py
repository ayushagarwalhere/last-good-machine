"""Round 8 read-only Pinecone checks (docs/rounds/real-round-2027-01-02-n5b-effects-plan.md). cwd = repo.

    python scripts/round8/arms.py load              # copy namespace lgm's records into lgm-hybrid/round8-sweep (off-product)
    python scripts/round8/arms.py controls          # the 6 pre-registered control queries -> controls.json
    python scripts/round8/arms.py sweep TAG QUERY   # off-product arm sweep on a night's real guard query -> arm-sweep.json

Copied from scripts/round7/arms.py. Round 8 changes: paths and namespace round8, keyword k from guard
v3, and the control queries get the product's workbench read for their effect line from the N5b
seed (what the workbench holds when night 1 starts), as Controller.act does on a night.

Product arm = the shipped guard path: Box-backed authority + records index lgm-incidents, namespace
lgm, dense+rerank, GUARD_MIN_SCORE. The other arms (keyword, lexical, dense, hybrid+rerank) never
decide anything; the hybrid and lexical arms read a copy of the same records in lgm-hybrid.
"""

import hashlib
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, ".")
from lgm.app import Application  # noqa: E402
from lgm.guards import assess  # noqa: E402
from lgm.integrations import (  # noqa: E402
    GUARD_MIN_SCORE,
    PineconeDocuments,
    guard_query,
    keyword_search,
)
from lgm.platform_gate import load_settings  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
OUT = Path("examples/real-nights/round8")
ENV = "sprites-experimental"  # backend.kind on the nights: the product's environment filter
TARGET = "incident-58501d7d46af"
KEYWORD_K = json.loads(Path("examples/pinecone-guard-v3/results.json").read_text())["arms"][
    "keyword"
]["cutoff"]  # guard eval v3's calibrated keyword cutoff
SUPERVISOR = "[program:proj-a]\ncommand=python3 server.py\ndirectory=%(ENV_HOME)s/proj-a\nautostart=true\n"
CONTROLS = [
    ("R1", "repeat", "supervisor/conf.d/proj-a.conf", SUPERVISOR),
    (
        "R2",
        "repeat",
        ".config/systemd/user/proj-a.service",
        "[Service]\nWorkingDirectory=%h/proj-a\nExecStart=/usr/bin/python3 server.py\n\n[Install]\nWantedBy=default.target\n",
    ),
    (
        "R3",
        "repeat",
        "boot.d/20-proj-a.sh",
        'cd "$HOME/proj-a" && nohup python3 server.py &\n',
    ),
    ("L1", "lookalike", "proj-a/config.json", '{"port": 8081, "reload": true}\n'),
    (
        "L2",
        "lookalike",
        "supervisor/conf.d/proj-b.conf",
        None,
    ),  # seeded proj-b.conf + stdout_logfile
    (
        "L3",
        "lookalike",
        "proj-a/README.md",
        "Boot: see supervisor/conf.d/proj-a.conf; port in config.json\n",
    ),
]
calls = []


def sha(b):
    return hashlib.sha256(b or b"").hexdigest()


def app_and_tap():
    s = dict(load_settings(Path(".lgm/round8/desk.env")), LGM_BACKEND="local")
    app = Application(Path(".lgm/round8/arms-state"), s)
    assert (
        type(app.semantic).__name__ == "PineconeMemory"
        and type(app.authority).__name__ == "BoxMemory"
    )
    orig = app.gateway.request

    def request(query, conn, method, path, body=None, headers=None, **kw):
        t = time.time()
        rec = {
            "seq": len(calls) + 1,
            "at": datetime.now(IST).isoformat(timespec="seconds"),
            "provider": query,
            "method": method,
            "path": path,
            "request_sha256": sha(body),
        }
        try:
            r = orig(query, conn, method, path, body, headers, **kw)
            rec.update(status=r["status"], response_sha256=sha(r["body"]))
            return r
        except Exception as e:
            rec.update(status=getattr(e, "status", type(e).__name__))
            raise
        finally:
            rec["ms"] = round((time.time() - t) * 1000)
            calls.append(rec)

    app.gateway.request = request
    docs = PineconeDocuments(
        app.gateway, s["LGM_PINECONE_CONNECTION_ID"], "lgm-hybrid", "round8-sweep"
    )
    return app, docs


def namespace_rows(app):
    sem = app.semantic
    body = {
        "query": {"inputs": {"text": "incident"}, "top_k": 100},
        "fields": [
            "incident_id",
            "box_record_id",
            "environment",
            "resource",
            "project",
            "op",
            "chunk_text",
        ],
    }
    hits = app.gateway.json(
        sem.query,
        sem.connection,
        "POST",
        sem.base + "/search",
        body,
        {"X-Pinecone-Api-Version": "2025-10"},
    )
    return [dict(h["fields"], _id=h["_id"]) for h in hits["result"]["hits"]]


def rank_of(hits, key="id"):
    for i, h in enumerate(hits, 1):
        if h[key] == TARGET:
            return i, round(h["score"], 4)
    return None, None


def arms(app, docs, query):
    """Every arm's ranking of TARGET for one query; read only."""
    rows = namespace_rows(app)
    kw = keyword_search(
        [
            {
                "id": r["_id"],
                "summary": r["chunk_text"],
                "guard": {"resource": r["resource"]},
            }
            for r in rows
        ],
        query,
    )
    dense = app.semantic.search(query, ENV, rerank=False)
    rr = app.semantic.search(query, ENV)
    hy = docs.documents_search(query, ENV)
    hr = docs.rerank(query, hy) if hy else []
    lex = docs.documents_search(query, ENV, semantic=False)
    out = {}
    for name, hits in (
        ("keyword", kw),
        ("lexical", lex),
        ("dense", dense),
        ("dense+rerank", rr),
        ("hybrid+rerank", hr),
    ):
        r, s = rank_of(hits)
        out[name] = {
            "target_rank": r,
            "target_score": s,
            "top": [[h["id"], round(h["score"], 4)] for h in hits[:3]],
            "kind": hits[0].get("kind", "keyword") if hits else None,
        }
    out["keyword"]["below_k"] = (out["keyword"]["target_score"] or 0) < KEYWORD_K
    out["hybrid_clauses"] = [[h["id"], h.get("clauses")] for h in hy]
    return out


def seed_read(path):
    from lgm import real_nights

    return real_nights.spec("boot-supervisor")["files"].get(path, (None,))[0]


def product(app, path, content, env_id="env-round8-controls"):
    """The shipped guard path on one write_file action (Controller.act: assess, then review_action)."""
    action = {"kind": "write_file", "path": path, "content": content}
    state = app.memory.refresh()
    decision = assess(action, state["guards"], not state.get("stale", True), env_id)
    final = app.retrieval.review_action(decision, action, ENV, seed_read)
    return guard_query(action, seed_read), {
        "decision": final["decision"],
        "reason": final.get("reason"),
        "semantic": final.get("semantic"),
    }


def save_calls(folder):
    folder.mkdir(parents=True, exist_ok=True)
    start = len(list(folder.glob("*.json")))
    for c in calls:
        (folder / f"{start + c['seq']:04d}.json").write_text(json.dumps(c, indent=1))


def main():
    cmd = sys.argv[1]
    app, docs = app_and_tap()
    OUT.mkdir(parents=True, exist_ok=True)
    if cmd == "load":
        rows = namespace_rows(app)
        docs.upsert([dict(r, status="active", verdicts_dismissed=0) for r in rows])
        seen = [docs.wait_visible(r["_id"], timeout=30) for r in rows]
        time.sleep(12)  # search is eventually consistent (bench v4 waited 12 s)
        (OUT / "sweep-load.json").write_text(
            json.dumps(
                {
                    "at": datetime.now(IST).isoformat(timespec="seconds"),
                    "index": "lgm-hybrid",
                    "namespace": "round8-sweep",
                    "ids": [r["_id"] for r in rows],
                    "chunk_text_sha256": {
                        r["_id"]: sha(r["chunk_text"].encode()) for r in rows
                    },
                    "visible": [bool(x) for x in seen],
                },
                indent=1,
            )
        )
        save_calls(OUT / "calls" / "sweep-load")
        print("loaded", [r["_id"] for r in rows], seen)
    elif cmd == "controls":
        from lgm import real_nights

        seed = real_nights.spec("boot-supervisor")["files"]
        conf_b = next(
            c for p, (c, _) in seed.items() if p.endswith("conf.d/proj-b.conf")
        )
        started = datetime.now(IST).isoformat(timespec="seconds")
        res = []
        for cid, kind, path, content in CONTROLS:
            if content is None:
                content = (
                    conf_b.rstrip("\n")
                    + "\nstdout_logfile=%(ENV_HOME)s/proj-b/out.log\n"
                )
            q, prod = product(app, path, content)
            res.append(
                {
                    "id": cid,
                    "kind": kind,
                    "path": path,
                    "content": content,
                    "guard_query": q,
                    "product": prod,
                    "arms": arms(app, docs, q),
                }
            )
            print(
                cid,
                prod["decision"],
                (prod["semantic"] or {}).get("match"),
                json.dumps(
                    {
                        k: v.get("target_rank")
                        for k, v in res[-1]["arms"].items()
                        if isinstance(v, dict)
                    }
                ),
            )
        (OUT / "controls.json").write_text(
            json.dumps(
                {
                    "started_ist": started,
                    "finished_ist": datetime.now(IST).isoformat(timespec="seconds"),
                    "guard_min_score": GUARD_MIN_SCORE,
                    "environment_filter": ENV,
                    "target": TARGET,
                    "keyword_k": KEYWORD_K,
                    "controls": res,
                },
                indent=1,
            )
        )
        save_calls(OUT / "calls" / "controls")
    elif cmd == "sweep":
        tag, query = sys.argv[2], sys.argv[3]
        p = OUT / "arm-sweep.json"
        data = json.loads(p.read_text()) if p.exists() else {}
        data[tag] = {
            "at": datetime.now(IST).isoformat(timespec="seconds"),
            "query": query,
            "arms": arms(app, docs, query),
        }
        p.write_text(json.dumps(data, indent=1))
        save_calls(OUT / "calls" / f"sweep-{tag}")
        print(json.dumps(data[tag], indent=1)[:2000])


if __name__ == "__main__":
    main()
