"""Guard v6: a fresh held-out test of the guard as shipped (examples/pinecone-guard-v6/prereg.md).

    python scripts/pinecone_guard_v6.py label              # free non-Claude model labels sources.json
    python scripts/pinecone_guard_v6.py build              # seeded draw -> cases.json
    python scripts/pinecone_guard_v6.py hashes
    python scripts/pinecone_guard_v6.py heldout --env-file F   # once, after prereg.md is pushed

Same question, prompt, placement and corpus as guard v5 (scripts/pinecone_guard_v5_cases.py,
scripts/pinecone_guard_v5.py), on files guard v5 never saw. The primary arm is the product's
`Retrieval.review_action` with the shipped cutoffs (reranker 0.825 when it answers, rank fusion
never holds: GUARD_RRF_MIN = None). Namespace `guard-v6` of lgm-hybrid.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import pinecone_guard_v5 as g  # noqa: E402
import pinecone_guard_v5_cases as c  # noqa: E402

OUT = ROOT / "examples" / "pinecone-guard-v6"
c.OUT, c.SOURCES, c.LABELS, c.CASES = (
    OUT,
    OUT / "sources.json",
    OUT / "labels.json",
    OUT / "cases.json",
)
c.DRAW_SEED = 20270104
g.OUT, g.NAMESPACE = OUT, "guard-v6"


def heldout(env_file):
    prereg = (OUT / "prereg.md").read_text(encoding="utf-8")
    if "## Hashes" not in prereg:
        raise SystemExit("push prereg.md with its hashes first")
    if (OUT / "heldout-results.json").exists():
        raise SystemExit("already run once: the held-out set is never rerun")
    from lgm.platform_gate import load_settings

    cases = [
        dict(x, set="v6-real-files")
        for x in json.loads(c.CASES.read_text(encoding="utf-8"))["cases"]
    ]
    cutoffs = (g.GUARD_MIN_SCORE, g.GUARD_RRF_MIN)
    rows, meta = g.stage("heldout", cases, load_settings(env_file), cutoffs)
    shipped = g.rates(
        rows,
        lambda r: (
            r["product"]["match"] if r["product"]["decision"] == "review" else None
        ),
    )
    summary = {
        "v6 real files, shipped guard (primary)": dict(
            shipped, rule="product review_action"
        ),
        "v6 real files, effect check only": dict(
            g.rates(rows, lambda r: r["effect"][0]), rule="effect filter match"
        ),
    }
    passed = (
        shipped["caught"] * 100 >= 85 * shipped["repeats"]
        and shipped["false_review"] <= 1
    )
    g.write(
        "heldout",
        rows,
        dict(
            meta,
            cutoffs={"rerank": cutoffs[0], "rrf": cutoffs[1]},
            post_hoc=False,
            target="caught >= 85% of repeats and false reviews <= 1",
            passed=passed,
            summary=summary,
        ),
    )
    (OUT / "heldout-table.md").write_text(g.table(summary) + "\n", encoding="utf-8")
    print(g.table(summary), "\nPASS" if passed else "\nTARGET MISSED")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["label", "build", "hashes", "heldout"])
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    args = parser.parse_args()
    if args.command == "heldout":
        return heldout(args.env_file)
    if args.command == "hashes":
        for p in (
            c.SOURCES,
            c.LABELS,
            c.CASES,
            Path(__file__),
            ROOT / "scripts" / "pinecone_guard_v6_collect.py",
            ROOT / "scripts" / "pinecone_guard_v5_cases.py",
            ROOT / "scripts" / "pinecone_guard_v5.py",
            ROOT / "examples" / "pinecone-guard-v3" / "corpus.json",
            ROOT / "lgm" / "effects.py",
            ROOT / "lgm" / "integrations.py",
        ):
            print(p.relative_to(ROOT).as_posix(), g.sha(p))
        return
    {"label": c.label, "build": c.build}[args.command]()


if __name__ == "__main__":
    main()
