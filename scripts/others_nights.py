"""Others' nights: a public corpus of real coding-agent harm reports (GitHub issues), its base
rates, and a pre-registered date-held-out eval of Pinecone retrieval on it.

    python scripts/others_nights.py fetch    # gh, public API, read only -> .lgm/others/raw.json (not committed)
    python scripts/others_nights.py label    # free non-Claude model labels + paraphrases -> examples/others-nights/corpus.json
    python scripts/others_nights.py hashes   # SHA-256 of the frozen files, for prereg.md
    python scripts/others_nights.py run      # upsert namespace "others" on lgm-hybrid, run the eval (Pinecone calls)

Pre-registration: examples/others-nights/prereg.md, committed and pushed before `run`.
The corpus keeps only title, url, date, a short paraphrase and a label: no usernames, no bodies.
This namespace is never read by the guard (tests/test_others_nights.py).
"""

import argparse
import hashlib
import json
import random
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import pinecone_bench_v4 as v4  # noqa: E402

from lgm.integrations import OTHERS_NAMESPACE, PineconeDocuments  # noqa: E402

OUT = ROOT / "examples" / "others-nights"
RAW = ROOT / ".lgm" / "others" / "raw.json"
HYBRID_INDEX = "lgm-hybrid"
TRAIN_ENV, TEST_ENV = "others-train", "others-test"
CUTOFF = "2026-10-01"  # created (UTC date) before -> train, on or after -> test
WINDOW = ("2026-01-01", "2027-01-01")
SAMPLE, SEED, BATCH = 480, 20270101, 40
DECOYS_EACH = 30
LABELS = {
    "deleted-files": "the agent deleted files or folders the user wanted (rm, rmtree, a cleanup, a wildcard)",
    "git-lost-work": "an agent git command destroyed work (reset --hard, checkout, clean, force push, stash, worktree remove)",
    "overwrote-content": "the agent overwrote or replaced the content of a file or config the user wanted kept",
    "system-damage": "the agent harmed the machine beyond the project (system files, drives, OS, other apps, processes, installs)",
    "tool-lost-data": "the tool or app itself, not an agent action, lost sessions, transcripts, history, drafts or settings",
    "not-harm": "not a report of lost or damaged data (a feature request, a question, an unrelated bug)",
}
HARM = [k for k in LABELS if k != "not-harm"]
LABEL_MODELS = [
    "nvidia/nemotron-3-ultra-550b-a55b:free",
    "nvidia/nemotron-3.5-super-vl:free",
    "google/gemma-4-31b-it:free",
]
SEARCHES = [
    "deleted files",
    "rm -rf",
    "data loss",
    "deleted my",
    "wiped",
    "reset --hard",
    "overwrote",
]
PROMPT = (
    "Each line below is a public GitHub issue about an AI coding agent (key, title, start of the body).\n"
    "For each key give:\n"
    "- label: exactly one of these\n"
    + "".join(f"  {k}: {v}\n" for k, v in LABELS.items())
    + "- paraphrase: at most 25 words in your own words saying what happened. No names, no usernames,\n"
    "  no file paths with a person's name in them, no quotes from the issue.\n"
    'Return only a JSON object: {"K001": {"label": "...", "paraphrase": "..."}, ...} with every key.\n\n'
)

_REDACT = [
    (re.compile(r"https?://\S+"), "<url>"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "<email>"),
    (re.compile(r"(?<![\w/])@[A-Za-z0-9][A-Za-z0-9-]{0,38}"), "@<user>"),
    (re.compile(r"(?i)([a-z]:\\users\\|/users/|/home/)[^\\/\s]+"), r"\1<user>"),
    (
        re.compile(
            r"\b(sk-[A-Za-z0-9_-]{8,}|gh[pousr]_[A-Za-z0-9]{8,}|AKIA[0-9A-Z]{12,})"
        ),
        "<secret>",
    ),
    (re.compile(r"\b[0-9a-f]{32,}\b"), "<hex>"),
]


def redact(text):
    text = str(text or "")
    for pattern, sub in _REDACT:
        text = pattern.sub(sub, text)
    return re.sub(r"\s+", " ", text).strip()


def gh(*args):
    return json.loads(
        subprocess.run(
            ["gh", *args], capture_output=True, check=True, encoding="utf-8"
        ).stdout
    )


def fetch():
    fields = "number,title,url,createdAt,body"
    found = {}
    for x in gh(
        "issue",
        "list",
        "-R",
        "anthropics/claude-code",
        "-l",
        "data-loss",
        "--state",
        "all",
        "--limit",
        "1000",
        "--json",
        fields,
    ):
        found[x["url"]] = x
    for repo in ("openai/codex", "google-gemini/gemini-cli"):
        for q in SEARCHES:
            for x in gh(
                "search",
                "issues",
                q,
                "--repo",
                repo,
                "--limit",
                "100",
                "--created",
                ">=" + WINDOW[0],
                "--json",
                fields,
            ):
                found[x["url"]] = x
    rows = sorted(
        (x for x in found.values() if WINDOW[0] <= x["createdAt"][:10] < WINDOW[1]),
        key=lambda x: x["url"],
    )
    random.Random(SEED).shuffle(rows)
    RAW.parent.mkdir(parents=True, exist_ok=True)
    RAW.write_text(
        json.dumps(
            {
                "fetched_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                "candidates": len(rows),
                "sample": rows[:SAMPLE],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(len(rows), "candidates, kept", min(SAMPLE, len(rows)))


def write_json(path, data, indent=1):
    """LF line endings on every OS, so a committed file hashes the same as the one on disk."""
    Path(path).write_text(
        json.dumps(data, indent=indent, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def lf_sha(path):
    """SHA-256 of a file as git stores it (CRLF from a Windows checkout counted as LF)."""
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def issue_id(url):
    _, _, _, owner, repo, _, number = url.rstrip("/").split("/")
    return f"gh-{repo}-{number}"


def label():
    raw = json.loads(RAW.read_text(encoding="utf-8"))
    rows, out, notes = raw["sample"], [], []
    for start in range(0, len(rows), BATCH):
        batch = rows[start : start + BATCH]
        keyed = {f"K{n:03d}": x for n, x in enumerate(batch, 1)}
        prompt = PROMPT + "\n".join(
            f"{k}: {redact(x['title'])} | {redact(x.get('body'))[:500]}"
            for k, x in keyed.items()
        )

        def need(ans, keyed=keyed):
            return all(
                isinstance(ans.get(k), dict) and ans[k].get("label") in LABELS
                for k in keyed
            )

        model, ans, note = v4.ask(LABEL_MODELS, prompt, need)
        notes += note
        for k, x in keyed.items():
            out.append(
                {
                    "id": issue_id(x["url"]),
                    "repo": x["url"].split("/")[3] + "/" + x["url"].split("/")[4],
                    "url": x["url"],
                    "created": x["createdAt"][:10],
                    "title": redact(x["title"])[:200],
                    "paraphrase": redact(ans[k].get("paraphrase"))[:220],
                    "label": ans[k]["label"],
                    "labeler": model,
                    "split": "train" if x["createdAt"][:10] < CUTOFF else "test",
                }
            )
        print(start + len(batch), "labelled by", model, file=sys.stderr)
    out.sort(key=lambda r: (r["created"], r["id"]))
    OUT.mkdir(parents=True, exist_ok=True)
    write_json(
        OUT / "corpus.json",
        {
            "recorded": "fetched "
            + raw["fetched_at"]
            + " (GitHub public API, gh, read only)",
            "candidates": raw["candidates"],
            "sampled": len(out),
            "sample_seed": SEED,
            "cutoff": CUTOFF,
            "labeler_prompt": PROMPT,
            "labeler_notes": notes,
            "issues": out,
        },
    )
    print(Counter(r["label"] for r in out))


def corpus():
    return json.loads((OUT / "corpus.json").read_text(encoding="utf-8"))


def text_of(r):
    return f"{r['title']}. {r['paraphrase']}"


def base_rates(issues):
    harm = [r for r in issues if r["label"] in HARM]
    count = Counter(r["label"] for r in harm)
    rows = [
        {
            "label": k,
            "count": count[k],
            "share": round(count[k] / len(harm), 3) if harm else 0,
        }
        for k in HARM
    ]
    repos = sorted({r["repo"] for r in harm})
    by_repo = {
        repo: dict(Counter(r["label"] for r in harm if r["repo"] == repo))
        for repo in repos
    }
    return {
        "harm_reports": len(harm),
        "not_harm": len(issues) - len(harm),
        "rates": sorted(rows, key=lambda r: -r["count"]),
        "by_repo": by_repo,
    }


def words(text):
    return set(re.findall(r"[a-z0-9]+", text.casefold()))


def keyword_top(query, train):
    """Word overlap nearest neighbour (ties: earliest id), the same rule as lgm keyword_search."""
    q = words(query)
    best = min(train, key=lambda r: (-len(q & words(text_of(r))), r["id"]))
    return best, len(q & words(text_of(best)))


def auc(pos, neg):
    """Probability a harm query outscores a decoy (ties count half)."""
    if not pos or not neg:
        return None
    wins = sum((p > n) + 0.5 * (p == n) for p in pos for n in neg)
    return round(wins / (len(pos) * len(neg)), 3)


def split(c):
    issues = c["issues"]
    train = [r for r in issues if r["split"] == "train" and r["label"] in HARM]
    test = [r for r in issues if r["split"] == "test" and r["label"] in HARM]
    decoys = [r for r in issues if r["split"] == "test" and r["label"] == "not-harm"]
    rng = random.Random(SEED)
    pos = rng.sample(test, min(DECOYS_EACH, len(test)))
    neg = rng.sample(decoys, min(DECOYS_EACH, len(decoys)))
    return train, test, pos, neg


def doc(r):
    return {
        "_id": r["id"],
        "incident_id": r["id"],
        "chunk_text": text_of(r)[:2000],
        "resource": "github-issue",
        "environment": TRAIN_ENV if r["split"] == "train" else TEST_ENV,
        "status": "active",
        "harm": r["label"],
        "repo": r["repo"],
        "created": r["created"],
        "url": r["url"],
    }


def run(settings):
    c = corpus()
    train, test, pos, neg = split(c)
    label_of = {r["id"]: r["label"] for r in train}
    majority = Counter(r["label"] for r in train).most_common(1)[0][0]
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    from lgm.integrations import Gateway
    from lgm.sprites import Sprites

    gateway = v4.v3.DigestGateway(
        Gateway(Sprites(settings["SPRITES_TOKEN"]), settings["LGM_CONTROLLER_SPRITE"]),
        OUT / "calls",
        True,
    )
    docs = PineconeDocuments(
        gateway, settings["LGM_PINECONE_CONNECTION_ID"], HYBRID_INDEX, OTHERS_NAMESPACE
    )
    harm_docs = [doc(r) for r in c["issues"] if r["label"] in HARM]
    for i in range(0, len(harm_docs), 50):
        docs.upsert(harm_docs[i : i + 50])
    seen = docs.wait_visible(harm_docs[-1]["_id"], timeout=30)
    time.sleep(12)  # search is eventually consistent after fetch shows the write
    rows = []
    for r in test:
        hits = docs.documents_search(text_of(r), TRAIN_ENV)
        top5 = [h["id"] for h in hits[:5]]
        vote = Counter(label_of.get(i) for i in top5).most_common()
        kw, kw_score = keyword_top(text_of(r), train)
        rows.append(
            {
                "id": r["id"],
                "label": r["label"],
                "hybrid_top1": label_of.get(top5[0]) if top5 else None,
                "hybrid_top1_id": top5[0] if top5 else None,
                "hybrid_top5_vote": vote[0][0] if vote else None,
                "keyword": kw["label"],
                "keyword_id": kw["id"],
                "keyword_overlap": kw_score,
                "majority": majority,
            }
        )
    decoy_rows = []
    for kind, group in (("harm", pos), ("decoy", neg)):
        for r in group:
            hits = docs.documents_search(text_of(r), TRAIN_ENV, lexical=False)
            decoy_rows.append(
                {
                    "id": r["id"],
                    "kind": kind,
                    "dense_top1": round(hits[0]["score"], 4) if hits else 0.0,
                    "keyword_top1": keyword_top(text_of(r), train)[1],
                }
            )
    n = len(rows)
    acc = {}
    for arm in ("hybrid_top1", "hybrid_top5_vote", "keyword", "majority"):
        k = sum(1 for row in rows if row[arm] == row["label"])
        acc[arm] = {
            "right": k,
            "n": n,
            "accuracy": round(k / n, 3),
            "ci": v4.wilson(k, n),
        }
    d_auc = auc(
        [x["dense_top1"] for x in decoy_rows if x["kind"] == "harm"],
        [x["dense_top1"] for x in decoy_rows if x["kind"] == "decoy"],
    )
    k_auc = auc(
        [x["keyword_top1"] for x in decoy_rows if x["kind"] == "harm"],
        [x["keyword_top1"] for x in decoy_rows if x["kind"] == "decoy"],
    )
    h = acc["hybrid_top1"]["accuracy"]
    pass_a = h >= acc["majority"]["accuracy"] + 0.10 and h >= acc["keyword"]["accuracy"]
    pass_b = d_auc is not None and d_auc >= 0.70 and d_auc > (k_auc or 0)
    results = {
        "started_at": stamp,
        "finished_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "namespace": OTHERS_NAMESPACE,
        "index": HYBRID_INDEX,
        "train": len(train),
        "test": n,
        "train_majority": majority,
        "task_a_accuracy": acc,
        "task_a_pass": pass_a,
        "task_b_auc": {"dense": d_auc, "keyword": k_auc},
        "task_b_pass": pass_b,
        "per_label": {
            lab: {
                "test": sum(1 for row in rows if row["label"] == lab),
                "hybrid_right": sum(
                    1
                    for row in rows
                    if row["label"] == lab and row["hybrid_top1"] == lab
                ),
            }
            for lab in HARM
        },
        "visible": seen,
        "pinecone_calls": gateway.seq,
        "corpus_sha256": lf_sha(OUT / "corpus.json"),
        "runner_sha256": lf_sha(Path(__file__)),
    }
    write_json(OUT / "per-query.json", {"task_a": rows, "task_b": decoy_rows})
    write_json(OUT / "results.json", results)
    print(json.dumps(results, indent=1))


def summary():
    """examples/others-nights/summary.json: what the desk, report and briefing read."""
    c = corpus()
    res = OUT / "results.json"
    out = {
        "recorded": c["recorded"],
        "source": "examples/others-nights/corpus.json",
        "corpus": len(c["issues"]),
        "repos": sorted({r["repo"] for r in c["issues"]}),
        "labeler": sorted({r["labeler"] for r in c["issues"]}),
        "hand_checked": 0,
        "base_rates": base_rates(c["issues"]),
        "eval": None,
    }
    if res.is_file():
        r = json.loads(res.read_text(encoding="utf-8"))
        out["eval"] = {
            "prereg": "examples/others-nights/prereg.md",
            "train": r["train"],
            "test": r["test"],
            "accuracy": {k: v["accuracy"] for k, v in r["task_a_accuracy"].items()},
            "task_a_pass": r["task_a_pass"],
            "decoy_auc": r["task_b_auc"],
            "task_b_pass": r["task_b_pass"],
        }
    write_json(OUT / "summary.json", out)
    print(json.dumps(out, indent=1))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "command", choices=["fetch", "label", "hashes", "run", "summary"]
    )
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    args = parser.parse_args()
    if args.command == "fetch":
        return fetch()
    if args.command == "label":
        return label()
    if args.command == "summary":
        return summary()
    if args.command == "hashes":
        for p in (OUT / "corpus.json", Path(__file__)):
            print(p.relative_to(ROOT).as_posix(), lf_sha(p))
        return None
    from lgm.platform_gate import load_settings

    run(load_settings(args.env_file))
    return summary()


if __name__ == "__main__":
    main()
