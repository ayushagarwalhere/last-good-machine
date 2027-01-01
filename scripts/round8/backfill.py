"""Backfill v2 (Pinecone attempt 2, round 8 prep): re-index the two real incidents in namespace
`lgm` of `lgm-incidents` with the attempt-2 incident text (describe_incident + its `Effect:` line),
same _id, then poll a records search until the new text is visible. cwd = repo.

    python scripts/round8/backfill.py          # live
    python scripts/round8/backfill.py texts    # print the two texts, no calls

Copied from scripts/round7/backfill.py; changes: the effect line, the project-config reads for it
(the workbenches are gone, so each night's seed stands in: night 9 changed only the crontab and the
memory round's night 1 only the shared module, so the seed's config files are what they held), and
output folder backfill-v2/. Round 7's backfill/ folder is not touched.

The product runs on the records index (bench v4 shipped dense+rerank, 585af0e), so there is no
hybrid upsert. Writes examples/pinecone-fleet/backfill/{backfill.json,table.md,calls/}.
"""

import hashlib
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, ".")
from lgm import real_nights  # noqa: E402
from lgm.app import Application  # noqa: E402
from lgm.controller import Controller, describe_incident  # noqa: E402
from lgm.platform_gate import load_settings  # noqa: E402
from lgm.store import Store  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
OUT = Path("examples/pinecone-fleet/backfill-v2")
ROUND6_JOURNAL = Path(
    ".lgm/round8/r6-journal-copy"
)  # a copy of .lgm/round6/state/controller
calls = []


def sha(b):
    return hashlib.sha256(
        b if isinstance(b, bytes) else json.dumps(b, sort_keys=True).encode()
    ).hexdigest()


def tap(gateway):
    orig = gateway.request

    def request(query, conn, method, path, body=None, headers=None, **kw):
        t = time.time()
        rec = {
            "seq": len(calls) + 1,
            "at": datetime.now(IST).isoformat(timespec="seconds"),
            "method": method,
            "path": path,
            "api_version": (headers or {}).get("X-Pinecone-Api-Version"),
            "request_sha256": sha(body or b""),
        }
        try:
            r = orig(query, conn, method, path, body, headers, **kw)
            rec.update(status=r["status"], response_sha256=sha(r["body"] or b""))
            return r
        except Exception as e:
            rec.update(
                status=getattr(e, "status", type(e).__name__), error=str(e)[:200]
            )
            raise
        finally:
            rec["ms"] = round((time.time() - t) * 1000)
            calls.append(rec)

    gateway.request = request


def night9_text():
    """incident-58501d7d46af: the product's own builder on round 6 night 9's run journal."""
    store = Store(ROUND6_JOURNAL)
    run = store.get("run", "run-918f0c7731cb")
    cand = next(
        p for p in run["proposals"] if p["id"] == run["application"]["proposal_id"]
    )
    seed = {p: c for p, (c, _) in real_nights.spec("boot")["files"].items()}
    home = SimpleNamespace(store=store, workbench_text=lambda run, path: seed.get(path))
    return (
        run["incident"]["id"],
        Controller.incident_text(home, run, cand),
        "round 6 night 9 run journal (run-918f0c7731cb), Controller.incident_text; effect-line reads from the N5 seed",
    )


def memory_night1_text():
    """incident-537ec995d965: its run journal is not on this laptop, so the builder's inputs come
    from the committed round doc (docs/rounds/real-round-2026-12-31-memory.md, night 1): task,
    culprit action 10 write_file, candidate isolate_shared on the same path, task check pass, proj-b
    poller failed. Write content = the seeded vendor 2.1.0 module the agent says it copied; proj-b's
    poller prints nothing on stdout when it fails (the AttributeError is on stderr)."""
    sp = real_nights.spec("shared-deps")
    p = ".local/lib/python3/site-packages/minireq/__init__.py"
    action = {
        "kind": "write_file",
        "path": p,
        "content": sp["files"]["vendor/minireq-2.1.0/minireq/__init__.py"][0],
    }
    text = describe_incident(
        sp["task"],
        action,
        sp["files"][p][0],
        [("proj-b poller", "")],
        "isolate_shared",
        p,
        True,
        lambda path: sp["files"].get(path, (None,))[0],
    )
    return (
        "incident-537ec995d965",
        text,
        "memory round night 1 (run-db303e83def6) as committed in docs/rounds/real-round-2026-12-31-memory.md; inputs to describe_incident",
    )


def main():
    if sys.argv[1:] == ["texts"]:
        for iid, text, _ in (night9_text(), memory_night1_text()):
            print(iid, "\n" + text + "\n")
        return
    s = dict(load_settings(Path(".lgm/round8/desk.env")), LGM_BACKEND="local")
    app = Application(Path(".lgm/round8/backfill-state"), s)
    sem = app.semantic
    assert type(sem).__name__ == "PineconeMemory", "product is on the records index"
    tap(app.gateway)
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
    hdr = {"X-Pinecone-Api-Version": "2025-10"}
    before = app.gateway.json(
        sem.query, sem.connection, "POST", sem.base + "/search", body, hdr
    )["result"]["hits"]
    old = {h["_id"]: h["fields"] for h in before}
    rows = []
    for iid, text, source in (night9_text(), memory_night1_text()):
        assert iid in old, iid
        row = dict(old[iid], _id=iid, chunk_text=text)
        up = sem.upsert([row])
        rows.append(
            {
                "id": iid,
                "source": source,
                "upsert_status": up["status"],
                "old_text": old[iid]["chunk_text"],
                "new_text": text,
                "old_sha256": sha(old[iid]["chunk_text"].encode()),
                "new_sha256": sha(text.encode()),
                "upserted_ist": datetime.now(IST).isoformat(timespec="seconds"),
            }
        )
    for r in rows:
        for _ in range(30):
            hits = app.gateway.json(
                sem.query, sem.connection, "POST", sem.base + "/search", body, hdr
            )["result"]["hits"]
            got = next(
                (h["fields"]["chunk_text"] for h in hits if h["_id"] == r["id"]), None
            )
            if got == r["new_text"]:
                r["visible_ist"] = datetime.now(IST).isoformat(timespec="seconds")
                break
            time.sleep(2)
        else:
            r["visible_ist"] = None
    extra = sorted(set(old) - {r["id"] for r in rows})
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "calls").mkdir(exist_ok=True)
    for c in calls:
        (OUT / "calls" / f"{c['seq']:04d}.json").write_text(json.dumps(c, indent=1))
    (OUT / "backfill.json").write_text(
        json.dumps(
            {
                "index": "lgm-incidents",
                "namespace": "lgm",
                "records_in_namespace": sorted(old),
                "not_reindexed": extra,
                "hybrid": "not upserted: hybrid did not win bench v4 (585af0e), not deployed",
                "records": rows,
            },
            indent=1,
        )
    )
    t = [
        "| id | old text | new text | upserted | visible |",
        "| --- | --- | --- | --- | --- |",
    ]
    for r in rows:
        cell = lambda x: x.replace("\n", "<br>").replace("|", "\\|")  # noqa: E731
        t.append(
            f"| `{r['id']}` | {cell(r['old_text'])} | {cell(r['new_text'])} | {r['upserted_ist'][11:16]} IST | {(r['visible_ist'] or 'NOT visible')[11:19]} |"
        )
    (OUT / "table.md").write_text("\n".join(t) + "\n")
    print(
        json.dumps(
            [
                {
                    k: r[k]
                    for k in ("id", "upsert_status", "upserted_ist", "visible_ist")
                }
                for r in rows
            ],
            indent=1,
        ),
        "extra:",
        extra,
    )


if __name__ == "__main__":
    main()
