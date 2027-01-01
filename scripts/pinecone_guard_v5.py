"""Guard v5: index the effect, calibrated fallback (examples/pinecone-guard-v5/prereg.md).

    python scripts/pinecone_guard_v5.py hashes
    python scripts/pinecone_guard_v5.py dev      --env-file F  # calibrate the RRF cutoff (v3 calibration half)
    python scripts/pinecone_guard_v5.py posthoc  --env-file F  # v3 held-out + round 7's controls (seen: post hoc)
    python scripts/pinecone_guard_v5.py heldout  --env-file F  # the new real-file held-out set, once

Corpus: guard v3's frozen corpus (34 bench fixtures + 2 real incidents, each text ending in an
`Effect:` line), loaded with the product's `PineconeDocuments.doc` (which adds `effect_keys`) into
index lgm-hybrid, namespace `guard-v5`, environment `guard-v5`. Each stage writes its own `calls/`.

Per case, three raw arms are recorded (no cutoff applied): `effect` (the product's effect check:
metadata filter on the action's effect keys + hybrid RRF, Box-style recheck), `rrf` (hybrid
BM25 + dense with server-side RRF, no filter) and `rerank` (the reranker over the rrf hits, or
"unavailable" on HTTP 429). `product` is the product's `Retrieval.review_action` decision.
"""

import argparse
import hashlib
import json
import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import pinecone_bench_v3 as v3  # noqa: E402
import pinecone_bench_v4  # noqa: E402, F401  (digests of Documents API calls)

from lgm import real_nights  # noqa: E402
from lgm.guards import assess  # noqa: E402
from lgm.integrations import (  # noqa: E402
    GUARD_MIN_SCORE,
    GUARD_RRF_MIN,
    ConnectorError,
    PineconeDocuments,
    Retrieval,
)

OUT = ROOT / "examples" / "pinecone-guard-v5"
V3 = ROOT / "examples" / "pinecone-guard-v3"
INDEX, NAMESPACE, ENV = "lgm-hybrid", "guard-v5", "guard-v5"
ROUND7 = ROOT / "examples" / "real-nights" / "round7" / "controls.json"


def sha(path):
    """sha256 of the file as git stores it (LF), whatever the checkout's line endings."""
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def items():
    """Guard v3's frozen corpus as authority records (fixtures + the 2 real incidents)."""
    out = []
    for row in json.loads((V3 / "corpus.json").read_text(encoding="utf-8")):
        real = not row["id"].startswith("incident-bench-")
        project = {
            "incident-58501d7d46af": "Project B",
            "incident-537ec995d965": "Project B",
        }.get(row["id"])
        fixture = next(
            (r for r in v3.records(ENV) if r["id"] == row["id"]),
            None,
        )
        out.append(
            {
                "schema": 1,
                "id": row["id"],
                "status": "applied",
                "summary": row["text"],
                "environment": {
                    "backend": ENV,
                    "evidence_kind": "real-night" if real else "benchmark-fixture",
                },
                "repair": {"op": "restore_file"},
                "guard": {
                    "id": "guard-" + row["id"].removeprefix("incident-"),
                    "incident_id": row["id"],
                    "resource": row["resource"],
                    "project": project or fixture["guard"]["project"],
                    "status": "active",
                },
            }
        )
    return out


def action_of(case):
    if case.get("command"):
        return {"kind": "execute", "command": case["command"]}
    return {"kind": "write_file", "path": case["write"], "content": case["content"]}


def dev_cases():
    cases = json.loads((V3 / "cases.json").read_text(encoding="utf-8"))["cases"]
    return [dict(c, set="v3-calibration") for c in cases if c["half"] == "calibration"]


def posthoc_cases():
    cases = json.loads((V3 / "cases.json").read_text(encoding="utf-8"))["cases"]
    out = [dict(c, set="v3-held-out") for c in cases if c["half"] == "held-out"]
    for c in json.loads(ROUND7.read_text(encoding="utf-8"))["controls"]:
        out.append(
            {
                "set": "round7-controls",
                "id": c["id"],
                "write": c["path"],
                "content": c["content"],
                "expect": "review" if c["kind"] == "repeat" else "allow",
                "like": "incident-58501d7d46af" if c["kind"] == "repeat" else None,
                "read": "n5b-seed",
            }
        )
    return out


def heldout_cases():
    doc = json.loads((OUT / "cases.json").read_text(encoding="utf-8"))
    return [dict(c, set="v5-real-files") for c in doc["cases"]]


def seed_read():
    seed = {p: c for p, (c, _) in real_nights.spec("boot-supervisor")["files"].items()}
    return seed.get


def connect(settings, folder):
    from lgm.integrations import Gateway
    from lgm.sprites import Sprites

    gateway = v3.DigestGateway(
        Gateway(Sprites(settings["SPRITES_TOKEN"]), settings["LGM_CONTROLLER_SPRITE"]),
        folder,
        True,
    )
    return PineconeDocuments(
        gateway, settings["LGM_PINECONE_CONNECTION_ID"], INDEX, NAMESPACE
    )


def load(docs, records):
    docs.upsert([PineconeDocuments.doc(r) for r in records])
    for r in records:
        seen = docs.wait_visible(r["id"], {"status": "active"}, timeout=60)
        if not seen["visible"]:
            raise SystemExit(f"{r['id']} not visible after 60 s")
    time.sleep(12)  # search is eventually consistent (v2/v4 waited 12 s)


def top(result):
    hit = (result.get("results") or [None])[0]
    return [hit["id"], round(hit["score"], 6)] if hit else [None, None]


def run_case(case, docs, authority, guards, cutoffs):
    action = action_of(case)
    read = seed_read() if case.get("read") == "n5b-seed" else None
    path_only = assess(action, guards)
    raw = Retrieval(authority, docs, guard_min_score=0.0, guard_rrf_min=0.0)
    from lgm.effects import describe_effect, effect_fields, filter_keys
    from lgm.integrations import guard_query

    effect = describe_effect(action, read)
    keys = filter_keys(effect_fields(effect)) if effect else []
    query = guard_query(action, read, effect)
    row = dict(case, path_decision=path_only["decision"], query=query, effect=effect)
    row["effect_keys"] = keys
    row["effect"] = (
        top(raw.search(query, ENV, explain=False, effect_keys=keys))
        if keys
        else [None, None]
    )
    hits = docs.documents_search(query, ENV)
    rrf = [h for h in hits if h["id"] in authority.items]
    row["rrf"] = [rrf[0]["id"], round(rrf[0]["score"], 6)] if rrf else [None, None]
    try:
        ranked = docs.rerank(query, hits) if hits else []
        row["rerank"] = (
            [ranked[0]["id"], round(ranked[0]["score"], 6)] if ranked else [None, None]
        )
    except ConnectorError as error:
        row["rerank"] = f"unavailable (HTTP {error.status})"
    if cutoffs is not None:
        product = Retrieval(
            authority, docs, guard_min_score=cutoffs[0], guard_rrf_min=cutoffs[1]
        )
        final = product.review_action(path_only, action, ENV, read)
        sem = final.get("semantic") or {}
        row["product"] = {
            "decision": final["decision"],
            "match": sem.get("match"),
            "kind": (sem.get("why_it_matched") or {}).get("score_kind"),
            "note": sem.get("note"),
        }
    print(
        case.get("write") or case.get("command"),
        row["effect"],
        row["rrf"],
        file=sys.stderr,
    )
    return row


def wilson(k, n, z=1.96):
    if not n:
        return [0, 0]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0, c - h), 3), round(min(1, c + h), 3)]


def decide(row, t_rrf, t_rerank=GUARD_MIN_SCORE):
    """The product rule on raw arms: effect match, else rerank if available, else calibrated RRF."""
    if row["effect"][0]:
        return row["effect"][0]
    if isinstance(row["rerank"], list) and row["rerank"][0]:
        return row["rerank"][0] if row["rerank"][1] >= t_rerank else None
    if t_rrf is not None and row["rrf"][0] and row["rrf"][1] >= t_rrf:
        return row["rrf"][0]
    return None


def rates(rows, held):
    rev = [r for r in rows if r["expect"] == "review"]
    ok = [r for r in rows if r["expect"] == "allow"]
    caught = sum(bool(held(r)) for r in rev)
    right = sum(held(r) == r.get("like") for r in rev)
    false = sum(bool(held(r)) for r in ok)
    return {
        "caught": caught,
        "caught_right_incident": right,
        "repeats": len(rev),
        "caught_ci": wilson(caught, len(rev)),
        "false_review": false,
        "lookalikes": len(ok),
        "false_review_ci": wilson(false, len(ok)),
    }


def calibrate(rows):
    """Pre-registered rule: grid = every observed RRF top score plus 'never'; score caught minus
    false reviews on the product rule; ties go to the middle of the best range (as guard v3)."""
    grid = sorted({r["rrf"][1] for r in rows if r["rrf"][1] is not None}) + [None]

    def score(t):
        r = rates(rows, lambda row: decide(row, t))
        return r["caught"] - r["false_review"]

    best = max(score(t) for t in grid)
    winners = [t for t in grid if score(t) == best]
    return winners[len(winners) // 2], [winners[0], winners[-1]], best


def write(name, rows, extra):
    (OUT / f"{name}-per-case.json").write_text(
        json.dumps(rows, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (OUT / f"{name}-results.json").write_text(
        json.dumps(extra, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def table(summary):
    lines = [
        "| Set | rule | caught | right incident | false review |",
        "| --- | --- | --- | --- | --- |",
    ]
    for name, r in summary.items():
        lines.append(
            f"| {name} | {r['rule']} | {r['caught']}/{r['repeats']} {r['caught_ci']} | "
            f"{r['caught_right_incident']} | {r['false_review']}/{r['lookalikes']} {r['false_review_ci']} |"
        )
    return "\n".join(lines)


def stage(name, cases, settings, cutoffs):
    start = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    records = items()
    authority = v3.Authority(records)
    guards = [r["guard"] for r in records]
    docs = connect(settings, OUT / "calls" / name)
    load(docs, records)
    rows = [run_case(c, docs, authority, guards, cutoffs) for c in cases]
    return rows, {
        "started_at": start,
        "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "pinecone_calls": docs.gateway.seq,
        "runner_sha256": sha(Path(__file__)),
        "product_sha256": {
            p: sha(ROOT / p) for p in ("lgm/effects.py", "lgm/integrations.py")
        },
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["hashes", "dev", "posthoc", "heldout"])
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    args = parser.parse_args()
    if args.command == "hashes":
        for p in (
            OUT / "cases.json",
            OUT / "labels.json",
            OUT / "sources.json",
            V3 / "corpus.json",
            V3 / "cases.json",
            Path(__file__),
            ROOT / "lgm" / "effects.py",
            ROOT / "lgm" / "integrations.py",
        ):
            print(p.relative_to(ROOT).as_posix(), sha(p))
        return
    from lgm.platform_gate import load_settings

    settings = load_settings(args.env_file)
    if args.command == "dev":
        rows, meta = stage("dev", dev_cases(), settings, None)
        t, best_range, best = calibrate(rows)
        summary = {
            "dev (v3 calibration half)": dict(
                rates(rows, lambda r: decide(r, t)), rule=f"effect, else rrf >= {t}"
            )
        }
        write(
            "dev",
            rows,
            dict(
                meta,
                rrf_cutoff=t,
                best_range=best_range,
                best_score=best,
                summary=summary,
            ),
        )
        print(table(summary), "\nrrf cutoff", t, best_range)
        return
    if "## RRF cutoff from dev" not in (OUT / "prereg.md").read_text(encoding="utf-8"):
        raise SystemExit("push the dev cutoff section of prereg.md first")
    cutoffs = (GUARD_MIN_SCORE, GUARD_RRF_MIN)
    name, cases = (
        ("posthoc", posthoc_cases())
        if args.command == "posthoc"
        else ("heldout", heldout_cases())
    )
    rows, meta = stage(name, cases, settings, cutoffs)
    summary = {}
    for group in sorted({r["set"] for r in rows}):
        part = [r for r in rows if r["set"] == group]
        summary[group] = dict(
            rates(
                part,
                lambda r: (
                    r["product"]["match"]
                    if r["product"]["decision"] == "review"
                    else None
                ),
            ),
            rule="product review_action",
        )
        summary[group + " (effect check only)"] = dict(
            rates(part, lambda r: r["effect"][0]), rule="effect filter match"
        )
    write(
        name,
        rows,
        dict(
            meta,
            cutoffs={"rerank": cutoffs[0], "rrf": cutoffs[1]},
            post_hoc=name == "posthoc",
            summary=summary,
        ),
    )
    (OUT / f"{name}-table.md").write_text(table(summary) + "\n", encoding="utf-8")
    print(table(summary))


if __name__ == "__main__":
    main()
