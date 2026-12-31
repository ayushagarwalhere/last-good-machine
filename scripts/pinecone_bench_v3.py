"""Pinecone benchmark v3: keyword vs dense vs dense+rerank, live through the Fly connector.

    python scripts/pinecone_bench_v3.py write-queries   # outside model writes queries
    python scripts/pinecone_bench_v3.py run             # live run, writes examples/pinecone-bench-v3/

`write-queries` shows a free OpenRouter model (a non-Claude family) only the
shuffled symptom lines in symptoms.json, never the incident write-ups. With no
OPENROUTER_API_KEY it falls back to a fixed paraphrase template and says so.

`run` needs SPRITES_TOKEN, LGM_CONTROLLER_SPRITE, LGM_PINECONE_CONNECTION_ID and
LGM_PINECONE_INDEX (from .env or the environment). Every Pinecone call leaves one
digest JSON in calls/ (idea seen in the rival mg-mg-mg/krampus,
src/pinecone-api.ts); digests hold no connection IDs or hostnames.
"""

import argparse
import hashlib
import json
import os
import random
import re
import statistics
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lgm.guards import assess  # noqa: E402
from lgm.integrations import (  # noqa: E402
    PINECONE_MIN_SCORE,
    ConnectorError,
    Gateway,
    PineconeMemory,
    Retrieval,
    keyword_search,
)

OUT = ROOT / "examples" / "pinecone-bench-v3"
INCIDENTS = ROOT / "examples" / "retrieval-incidents-v2.json"
GUARD_CASES = ROOT / "examples" / "guard-cases.json"
ENV = "bench-v3"
NAMESPACE = "lgm-bench-v3"
MODELS = [
    "nvidia/nemotron-3-ultra-550b-a55b:free",
    "google/gemma-4-31b-it:free",
    "z-ai/glm-5.3:free",
]
PROMPT = (
    "Below are short problem reports, one per line, each with a key.\n"
    "For each report write exactly 2 search queries that a tired developer might "
    "type into an internal incident search box to find notes about a similar past "
    "problem. Use your own words: do not reuse distinctive phrases from the report. "
    "Make the first a terse error-style phrase and the second a plain sentence.\n"
    "Return only a JSON object mapping each key to a list of 2 strings.\n\n"
)


def records(environment=ENV):
    """Authority fixtures for the bench (these are fixtures, not real nights)."""
    out = []
    for item in json.loads(INCIDENTS.read_text(encoding="utf-8")):
        out.append(
            {
                "schema": 1,
                "id": item["id"],
                "status": "applied",
                "summary": item["summary"],
                "environment": {
                    "backend": environment,
                    "evidence_kind": "benchmark-fixture",
                },
                "repair": {"op": "restore_file"},
                "guard": {
                    "id": "guard-" + item["id"].removeprefix("incident-"),
                    "incident_id": item["id"],
                    "resource": item["resource"],
                    "project": item["project"],
                    "status": "active",
                },
            }
        )
    return out


class Authority:
    kind = "benchmark-fixture"

    def __init__(self, items):
        self.items = {r["id"]: r for r in items}

    def list(self):
        return list(self.items.values())

    def get(self, key):
        from lgm.common import LGMError

        if key not in self.items:
            raise LGMError("Authoritative incident is missing")
        return self.items[key]


class DigestGateway:
    """Wraps a Gateway; writes one digest JSON per Pinecone call."""

    def __init__(self, inner, folder, fresh=True):
        self.inner, self.folder = inner, Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)
        if fresh:
            for old in self.folder.glob("*.json"):
                old.unlink()
        self.seq = len(list(self.folder.glob("*.json")))

    def request(self, *args, **kwargs):
        from lgm.sprites import PlatformError

        for attempt in range(
            3
        ):  # the Sprite exec hop sometimes 5xxs; every try gets its own digest
            try:
                return self.once(*args, **kwargs)
            except PlatformError as exc:
                print("sprite exec failed", exc.args, "retrying", file=sys.stderr)
                if attempt == 2:
                    raise
                time.sleep(10)

    def json(self, *args, **kwargs):
        return Gateway.json(self, *args, **kwargs)

    def once(self, query, connection_id, method, path, body=None, headers=None, **kw):
        self.seq += 1
        start, result, status, error = time.monotonic(), None, None, None
        try:
            result = self.inner.request(
                query, connection_id, method, path, body, headers, **kw
            )
            status = result["status"]
            return result
        except ConnectorError as exc:
            status, error = exc.status, "connector_error"
            raise
        except Exception as exc:
            error = type(exc).__name__
            raise
        finally:
            digest = {
                "seq": self.seq,
                "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                "method": method,
                "path": path,
                "api_version": (headers or {}).get("X-Pinecone-Api-Version"),
                "request_sha256": hashlib.sha256(body or b"").hexdigest(),
                "request": summarize_request(path, body),
                "status": status,
                "error": error,
                "ms": round((time.monotonic() - start) * 1000),
                "response": summarize_response(path, result),
            }
            (self.folder / f"{self.seq:04d}.json").write_text(
                json.dumps(digest, indent=1) + "\n", encoding="utf-8"
            )


def summarize_request(path, body):
    if not body:
        return None
    if path.endswith("/upsert"):
        rows = [json.loads(line) for line in body.decode().splitlines() if line]
        return {"records": len(rows), "ids": [r["_id"] for r in rows]}
    data = json.loads(body)
    if path == "/rerank":
        return {
            "model": data["model"],
            "query": data["query"],
            "documents": len(data["documents"]),
        }
    q = data.get("query", {})
    return {
        "text": q.get("inputs", {}).get("text"),
        "top_k": q.get("top_k"),
        "filter": q.get("filter"),
        "rerank": data.get("rerank", {}).get("model"),
    }


def summarize_response(path, result):
    if not result or not result.get("body"):
        return None
    try:
        data = json.loads(result["body"])
    except ValueError:
        return {"bytes": len(result["body"])}
    if path == "/rerank":
        return {
            "scores": [round(d["score"], 4) for d in data.get("data", [])],
            "usage": data.get("usage"),
        }
    if "result" in data:
        return {
            "hits": [
                [
                    h.get("fields", {}).get("incident_id", h.get("_id")),
                    round(h.get("_score", 0), 4),
                ]
                for h in data["result"].get("hits", [])
            ],
            "usage": data.get("usage"),
        }
    return {"keys": sorted(data)[:8]}


# --- queries ---------------------------------------------------------------


def write_queries(seed=31):
    data = json.loads((OUT / "symptoms.json").read_text(encoding="utf-8"))
    lines = [(iid, text) for iid, text in data["incidents"].items()]
    lines += [(None, text) for text in data["decoys"]]
    random.Random(seed).shuffle(lines)
    keyed = {f"S{n:02d}": item for n, item in enumerate(lines, 1)}
    prompt = PROMPT + "\n".join(f"{k}: {text}" for k, (_, text) in keyed.items())
    written, model, note = None, None, None
    key = os.environ.get("OPENROUTER_API_KEY")
    for candidate in MODELS if key else []:
        for _ in range(3):
            try:
                written = ask_openrouter(key, candidate, prompt)
                model = candidate
                break
            except Exception as exc:  # rate limits are common on free models
                note = f"{candidate}: {type(exc).__name__}"
                time.sleep(8)
        if written:
            break
    if not written:
        model = "deterministic-template"
        note = "No outside model answered; queries are a fixed paraphrase template, not outside-written"
        written = {k: template(text) for k, (_, text) in keyed.items()}
    queries = []
    for k, (iid, text) in keyed.items():
        for q in (written.get(k) or [])[:2]:
            queries.append(
                {"query": q.strip(), "expected": [iid] if iid else [], "symptom_key": k}
            )
    doc = {
        "writer": model,
        "writer_family": model.split("/")[0],
        "note": note
        if model == "deterministic-template"
        else "Written by the model above from the shuffled symptom lines only (prompt below), one call.",
        "prompt": prompt,
        "queries": queries,
    }
    (OUT / "queries-outside.json").write_text(
        json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"{len(queries)} queries by {model}")


def ask_openrouter(key, model, prompt):
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        json.dumps(
            {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "max_tokens": 8000,
                "temperature": 0.7,
            }
        ).encode(),
        {"Authorization": "Bearer " + key, "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=240) as resp:
        body = json.loads(resp.read())
    text = body["choices"][0]["message"]["content"]
    text = text[text.index("{") : text.rindex("}") + 1]
    out = json.loads(text)
    if len(out) < 30:
        raise ValueError("too few answers")
    return out


def template(text):
    core = re.sub(r"[.;]+$", "", text).lower()
    words = [w for w in re.findall(r"[a-z0-9']+", core) if len(w) > 3][:5]
    return [" ".join(words) + " again", "has this happened before: " + core]


def load_queries():
    sets = []
    for name in ("queries-outside.json", "queries-github.json"):
        for q in json.loads((OUT / name).read_text(encoding="utf-8"))["queries"]:
            sets.append(
                dict(q, set=name.removeprefix("queries-").removesuffix(".json"))
            )
    return sets


# --- scoring ---------------------------------------------------------------


def rank_of(ids, expected):
    return next((i + 1 for i, x in enumerate(ids) if x in expected), None)


def correct(row, arm, cut):
    ids = [h[0] for h in row[arm] if cut is None or h[1] >= cut]
    return (ids[:1] == row["expected"][:1]) if row["expected"] else not ids


def calibrate(rows, arm):
    grid = [round(i * 0.005, 3) for i in range(0, 201)]
    even = [r for r in rows if r["n"] % 2 == 0]
    odd = [r for r in rows if r["n"] % 2 == 1]
    acc = {t: sum(correct(r, arm, t) for r in even) for t in grid}
    best = max(acc.values())
    winners = [t for t in grid if acc[t] == best]
    chosen = winners[len(winners) // 2]  # middle of the best range, not its edge
    return {
        "chosen": chosen,
        "even_correct": best,
        "even_n": len(even),
        "best_range": [winners[0], winners[-1]],
        "odd_correct": sum(correct(r, arm, chosen) for r in odd),
        "odd_correct_no_cutoff": sum(correct(r, arm, 0.0) for r in odd),
        "odd_n": len(odd),
    }


def metrics(rows, arm, cut):
    match = [r for r in rows if r["expected"]]
    decoys = [r for r in rows if not r["expected"]]
    ranks = []
    for r in match:
        ids = [h[0] for h in r[arm] if cut is None or h[1] >= cut]
        ranks.append(rank_of(ids[:5], r["expected"]))
    lat = sorted(r[arm + "_ms"] for r in rows)
    pct = lambda p: (
        lat[min(len(lat) - 1, int(round(p * (len(lat) - 1))))] if lat else None
    )  # noqa: E731
    return {
        "cutoff": cut,
        "matchable": len(match),
        "recall@1": sum(1 for k in ranks if k == 1),
        "recall@3": sum(1 for k in ranks if k and k <= 3),
        "recall@5": sum(1 for k in ranks if k and k <= 5),
        "mrr": round(sum(1 / k for k in ranks if k) / len(match), 3) if match else None,
        "decoys": len(decoys),
        "decoy_rejected": sum(1 for r in decoys if correct(r, arm, cut)),
        "p50_ms": pct(0.5),
        "p95_ms": pct(0.95),
    }


# --- live run ---------------------------------------------------------------


PARTIAL = OUT / "per-query.partial.json"


def make_memory(settings, fresh=True):
    from lgm.sprites import Sprites

    for key in (
        "SPRITES_TOKEN",
        "LGM_CONTROLLER_SPRITE",
        "LGM_PINECONE_CONNECTION_ID",
        "LGM_PINECONE_INDEX",
    ):
        if not settings.get(key):
            raise SystemExit(f"Set {key}")
    gateway = DigestGateway(
        Gateway(Sprites(settings["SPRITES_TOKEN"]), settings["LGM_CONTROLLER_SPRITE"]),
        OUT / "calls",
        fresh,
    )
    return PineconeMemory(
        gateway,
        settings["LGM_PINECONE_CONNECTION_ID"],
        settings["LGM_PINECONE_INDEX"],
        NAMESPACE,
    )


def timed(fn, *args, **kwargs):
    start = time.monotonic()
    value = fn(*args, **kwargs)
    return value, round((time.monotonic() - start) * 1000)


def run(memory, skip_upsert=False, wait=12):
    items = records()
    authority = Authority(items)
    # Two copies in another environment: if the pushed-down filter leaks, they show up.
    other = [
        dict(
            PineconeMemory.row(r, "other-env"),
            _id=r["id"] + "-otherenv",
            incident_id=r["id"] + "-otherenv",
        )
        for r in items[:2]
    ]
    rows = json.loads(PARTIAL.read_text(encoding="utf-8")) if PARTIAL.exists() else []
    if not skip_upsert and not rows:
        memory.upsert([PineconeMemory.row(r) for r in items] + other)
        time.sleep(wait)  # records search is eventually consistent after upsert
    for n, q in enumerate(load_queries()):
        if n < len(rows):
            continue  # resumed run: already measured
        keyword, kw_ms = timed(keyword_search, items, q["query"])
        dense, dense_ms = timed(memory.search, q["query"], ENV, rerank=False)
        rerank, rr_ms = timed(memory.search, q["query"], ENV)
        rows.append(
            {
                "n": n,
                "set": q["set"],
                "query": q["query"],
                "expected": q["expected"],
                "source": q.get("source"),
                "keyword": [[h["id"], h["score"]] for h in keyword],
                "keyword_ms": kw_ms,
                "dense": [[h["id"], round(h["score"], 4)] for h in dense],
                "dense_ms": dense_ms,
                "rerank": [[h["id"], round(h["score"], 4)] for h in rerank],
                "rerank_kind": rerank[0]["kind"] if rerank else None,
                "rerank_ms": rr_ms,
            }
        )
        PARTIAL.write_text(json.dumps(rows) + "\n", encoding="utf-8")
        print(n, q["set"], (rows[-1]["rerank"] or [["-", 0]])[0], file=sys.stderr)
    return rows, authority


def report(rows):
    cal = {"dense": calibrate(rows, "dense"), "rerank": calibrate(rows, "rerank")}
    arms = {
        "keyword": metrics(rows, "keyword", None),
        "dense": metrics(rows, "dense", PINECONE_MIN_SCORE),
        "dense_calibrated": metrics(rows, "dense", cal["dense"]["chosen"]),
        "dense+rerank": metrics(rows, "rerank", cal["rerank"]["chosen"]),
    }
    by_set = {
        s: {
            "keyword": metrics([r for r in rows if r["set"] == s], "keyword", None),
            "dense": metrics(
                [r for r in rows if r["set"] == s], "dense", PINECONE_MIN_SCORE
            ),
            "dense+rerank": metrics(
                [r for r in rows if r["set"] == s], "rerank", cal["rerank"]["chosen"]
            ),
        }
        for s in sorted({r["set"] for r in rows})
    }
    leaks = sum(
        1 for r in rows for h in r["dense"] + r["rerank"] if h[0].endswith("-otherenv")
    )
    kinds = sorted({r["rerank_kind"] for r in rows if r["rerank_kind"]})
    return {
        "queries": len(rows),
        "arms": arms,
        "by_set": by_set,
        "calibration": cal,
        "filter_leaks": leaks,
        "rerank_kinds": kinds,
    }


def guard_eval(memory, authority, cutoff):
    # guard_min_score 0: record the raw nearest hit per case, then calibrate below.
    retrieval = Retrieval(
        authority, memory, rerank_min_score=cutoff, guard_min_score=0.0
    )
    guards = [r["guard"] for r in authority.list()]
    out = []
    for case in json.loads(GUARD_CASES.read_text(encoding="utf-8"))["cases"]:
        action = {"kind": "execute", "command": case["command"]}
        path_only = assess(action, guards)
        final = retrieval.review_action(path_only, action, ENV)
        sem = final.get("semantic", {})
        out.append(
            {
                "command": case["command"],
                "expect": case["expect"],
                "like": case.get("like"),
                "path_guard": path_only["decision"],
                "decision": final["decision"],
                "reason": final["reason"],
                "match": sem.get("match"),
                "score": (sem.get("why_it_matched") or {}).get("score"),
                "checked": sem.get("checked"),
            }
        )
    return guard_summary(out, cutoff)


def guard_rates(cases, t):
    rev = [c for c in cases if c["expect"] == "review"]
    ok = [c for c in cases if c["expect"] == "allow"]
    hit = lambda c: (c["score"] or 0) >= t and c["match"] is not None  # noqa: E731
    return {
        "caught": sum(hit(c) for c in rev),
        "caught_right_incident": sum(hit(c) and c["match"] == c["like"] for c in rev),
        "repeats": len(rev),
        "false_review": sum(hit(c) for c in ok),
        "lookalikes": len(ok),
    }


def guard_summary(cases, search_cutoff):
    grid = [round(i * 0.005, 3) for i in range(0, 201)]
    even = [c for i, c in enumerate(cases) if i % 2 == 0]
    odd = [c for i, c in enumerate(cases) if i % 2 == 1]
    acc = lambda part, t: (lambda r: r["caught"] + r["lookalikes"] - r["false_review"])(
        guard_rates(part, t)
    )  # noqa: E731
    best = max(acc(even, t) for t in grid)
    winners = [t for t in grid if acc(even, t) == best]
    chosen = winners[len(winners) // 2]
    return {
        "search_cutoff": search_cutoff,
        "cases": cases,
        "path_guard_allowed_all": all(c["path_guard"] == "allow" for c in cases),
        "never_block": all(c["decision"] != "block" for c in cases),
        "at_search_cutoff": guard_rates(cases, search_cutoff),
        "calibration": {
            "chosen": chosen,
            "best_range": [winners[0], winners[-1]],
            "even": guard_rates(even, chosen),
            "odd": guard_rates(odd, chosen),
        },
        "at_guard_cutoff": guard_rates(cases, chosen),
    }


def table(summary):
    lines = [
        "| Arm | cutoff | R@1 | R@3 | R@5 | MRR | decoys rejected | p50 ms | p95 ms |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name, m in summary["arms"].items():
        n = m["matchable"]
        lines.append(
            f"| {name} | {m['cutoff']} | {m['recall@1']}/{n} | {m['recall@3']}/{n} | {m['recall@5']}/{n} "
            f"| {m['mrr']} | {m['decoy_rejected']}/{m['decoys']} | {m['p50_ms']} | {m['p95_ms']} |"
        )
    g = summary.get("guard")
    if g:
        c = g["calibration"]
        lines += ["", f"Semantic guard ({len(g['cases'])} cases, never blocks):"]
        for label, r in (
            ("at search cutoff " + str(g["search_cutoff"]), g["at_search_cutoff"]),
            ("at guard cutoff " + str(c["chosen"]), g["at_guard_cutoff"]),
            ("held-out odd half", c["odd"]),
        ):
            lines.append(
                f"- {label}: caught {r['caught']}/{r['repeats']} "
                f"(right incident {r['caught_right_incident']}), false review {r['false_review']}/{r['lookalikes']}"
            )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["write-queries", "run", "rescore"])
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    parser.add_argument("--skip-upsert", action="store_true")
    args = parser.parse_args()
    if args.command == "write-queries":
        return write_queries()
    if (
        args.command == "rescore"
    ):  # recompute numbers from committed per-query rows, no calls
        rows = json.loads((OUT / "per-query.json").read_text(encoding="utf-8"))
        summary = report(rows)
        old = json.loads((OUT / "results.json").read_text(encoding="utf-8"))
        summary["guard"] = guard_summary(
            old["guard"]["cases"], summary["calibration"]["rerank"]["chosen"]
        )
    else:
        from lgm.platform_gate import load_settings

        memory = make_memory(load_settings(args.env_file), fresh=not PARTIAL.exists())
        rows, authority = run(memory, args.skip_upsert)
        PARTIAL.unlink()
        (OUT / "per-query.json").write_text(
            json.dumps(rows, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        summary = report(rows)
        summary["guard"] = guard_eval(
            memory, authority, summary["calibration"]["rerank"]["chosen"]
        )
        summary["pinecone_calls"] = memory.gateway.seq
    previous = OUT / "results.json"
    if args.command == "rescore" and previous.exists():
        summary = dict(json.loads(previous.read_text(encoding="utf-8")), **summary)
        summary["rescored_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    summary.setdefault("generated_at", time.strftime("%Y-%m-%dT%H:%M:%S%z"))
    previous.write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8")
    (OUT / "table.md").write_text(table(summary) + "\n", encoding="utf-8")
    print(table(summary))


if __name__ == "__main__":
    main()
