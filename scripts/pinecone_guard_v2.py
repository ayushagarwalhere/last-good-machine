"""Guard eval v2 runner, exactly as examples/pinecone-guard-v2/prereg.md says.

    python scripts/pinecone_guard_v2.py --dry-run         # offline: hashes, split, all 60 queries, counts
    python scripts/pinecone_guard_v2.py --env-file .env   # live, once, after bench v4 has run

Live it needs bench v4's examples/pinecone-bench-v4/results.json (its "ship" picks the primary
arm and its run loaded the fixtures) and the same env as v4: SPRITES_TOKEN,
LGM_CONTROLLER_SPRITE, LGM_PINECONE_CONNECTION_ID, LGM_PINECONE_INDEX. Every Pinecone call goes
through the controller Sprite's connector gateway, so latency includes the Sprite exec hop.
Each call's digest lands in examples/pinecone-guard-v2/calls/ and per-case.partial.json is
saved after every arm call, so an interrupted run resumes where it stopped (stop rule: one run).
"""

import argparse
import json
import random
import re
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import pinecone_bench_v4 as v4  # noqa: E402

from lgm.guards import assess  # noqa: E402
from lgm.integrations import Retrieval, guard_query, keyword_search  # noqa: E402

OUT = v4.GUARD_OUT
PREREG = OUT / "prereg.md"
CASES = OUT / "cases.json"
PARTIAL = OUT / "per-case.partial.json"
ARMS = ["dense+rerank", "hybrid+rerank"]  # keyword is the offline baseline


def frozen(text):
    """(path, sha256) pairs from the prereg's "Frozen file" lines."""
    return re.findall(r"`([^`\s]+)` sha256 `([0-9a-f]{64})`", text)


def verify_frozen():
    """Refuse to run unless every hash the prereg froze still matches."""
    pairs = frozen(PREREG.read_text(encoding="utf-8"))
    if not pairs:
        raise SystemExit("prereg freezes no file hash: refusing to run")
    for path, want in pairs:
        got = v4.sha(ROOT / path) if (ROOT / path).is_file() else "missing"
        if got != want:
            raise SystemExit(f"{path} sha256 {got} != frozen {want}: refusing to run")
    return dict(pairs)


def split(doc):
    """The pre-registered halves: recorded `half` must equal the seeded stratified shuffle."""
    cases = doc["cases"]
    rng = random.Random(doc["split_seed"])
    for group in ("review", "allow"):
        idx = [i for i, c in enumerate(cases) if c["expect"] == group]
        rng.shuffle(idx)
        for n, i in enumerate(idx):
            want = "calibration" if n < 15 else "held-out"
            if cases[i]["half"] != want:
                raise SystemExit(f"case {i} half {cases[i]['half']!r} != seeded {want}")
    halves = {
        h: [c for c in cases if c["half"] == h] for h in ("calibration", "held-out")
    }
    for name, rows in halves.items():
        if Counter(c["expect"] for c in rows) != {"review": 15, "allow": 15}:
            raise SystemExit(f"{name} half is not 15 repeats + 15 lookalikes")
    return halves


def plan(cases, guards):
    """Every case's product guard query, built offline; the semantic guard must see each one."""
    out = []
    for n, case in enumerate(cases):
        action = {"kind": "execute", "command": case["command"]}
        if assess(action, guards)["decision"] != "allow":
            raise SystemExit(
                f"case {n} is blocked by the path guard: {case['command']}"
            )
        query = guard_query(action)
        if query != v4.guard_query(case["command"]):  # the frozen query format
            raise SystemExit(f"case {n} query drifted from the frozen format: {query}")
        out.append((action, query))
    return out


def run(arms, cases, items, partial=PARTIAL):
    """One row per case in v4's shape: row[arm] = [match, score, ms, checked]."""
    guards = [r["guard"] for r in items]
    planned = plan(cases, guards)
    rows = json.loads(partial.read_text(encoding="utf-8")) if partial.exists() else []
    for n, (case, (action, query)) in enumerate(zip(cases, planned)):
        if n == len(rows):
            kw = keyword_search(items, query, 1)
            rows.append(
                dict(
                    case,
                    n=n,
                    query=query,
                    keyword=[kw[0]["id"], kw[0]["score"]] if kw else [None, 0],
                )
            )
        row = rows[n]
        for name, retrieval in arms.items():
            if name in row:
                continue
            final, ms = v4.timed(
                retrieval.review_action, assess(action, guards), action, v4.ENV
            )
            sem = final.get("semantic", {})
            why = sem.get("why_it_matched") or {}
            row[name] = [sem.get("match"), why.get("score"), ms, sem.get("checked")]
            if why.get("clauses"):
                row[name + "_clauses"] = why["clauses"]
            partial.write_text(json.dumps(rows) + "\n", encoding="utf-8")
            print(n, name, row[name][:2], file=sys.stderr)
    return rows


def summarize(rows, ship):
    summary = v4.guard_summary(rows, ship)
    summary["guard_min_score"] = summary["arms"][summary["primary"]]["cutoff"]
    summary["unchecked"] = {a: sum(not r[a][3] for r in rows) for a in ARMS}
    summary["small_n"] = "15 repeats + 15 lookalikes per half: wide intervals"
    return summary


def dry_run():
    doc = json.loads(CASES.read_text(encoding="utf-8"))
    halves = split(doc)
    items = v4.v3.records()
    planned = plan(doc["cases"], [r["guard"] for r in items])
    counts = {
        "cases": len(doc["cases"]),
        **{
            f"{h} {e}": n
            for h, rows in halves.items()
            for e, n in sorted(Counter(c["expect"] for c in rows).items())
        },
        "queries built": len(planned),
        "guard calls (cases x rerank arms)": len(planned) * len(ARMS),
        "pinecone calls, no retries (dense 1 + hybrid 2 per case)": len(planned) * 3,
    }
    for k, v in counts.items():
        print(f"{k}: {v}")
    return counts


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    args = parser.parse_args()
    hashes = verify_frozen()  # before anything else, network or not
    print("frozen hashes match:", ", ".join(hashes), file=sys.stderr)
    if args.dry_run:
        return dry_run()
    bench = v4.OUT / "results.json"
    if not bench.is_file():
        raise SystemExit(
            "bench v4 has not run (no results.json): its ship picks the primary arm"
        )
    ship = json.loads(bench.read_text(encoding="utf-8"))["ship"]
    doc = json.loads(CASES.read_text(encoding="utf-8"))
    split(doc)
    items = v4.v3.records()
    from lgm.platform_gate import load_settings

    stamp = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    records, docs = v4.make(
        load_settings(args.env_file), OUT / "calls", fresh=not PARTIAL.exists()
    )
    authority = v4.v3.Authority(items)
    arms = {  # cutoffs 0: raw top-1 recorded, thresholds applied afterwards
        "dense+rerank": Retrieval(
            authority, records, rerank_min_score=0.0, guard_min_score=0.0
        ),
        "hybrid+rerank": Retrieval(
            authority, docs, rerank_min_score=0.0, guard_min_score=0.0
        ),
    }
    rows = run(arms, doc["cases"], items)
    (OUT / "per-case.json").write_text(
        json.dumps(rows, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    summary = dict(
        summarize(rows, ship),
        ship=ship,
        started_at=stamp,
        finished_at=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        pinecone_calls=records.gateway.seq,
        frozen_sha256=hashes,
        runner_sha256=v4.sha(Path(__file__)),
    )
    (OUT / "results.json").write_text(
        json.dumps(summary, indent=1) + "\n", encoding="utf-8"
    )
    (OUT / "table.md").write_text(
        v4.guard_table(summary) + f"\n\nGUARD_MIN_SCORE for {summary['primary']}: "
        f"{summary['guard_min_score']}\n",
        encoding="utf-8",
    )
    PARTIAL.unlink()
    print(v4.guard_table(summary))


if __name__ == "__main__":
    main()
