"""Guard v5's new held-out set, from real public files (no Pinecone calls).

    python scripts/pinecone_guard_v5_cases.py label   # a free non-Claude model labels each file
    python scripts/pinecone_guard_v5_cases.py build   # code: placement path, seeded 15 + 15 draw
    python scripts/pinecone_guard_v5_cases.py hashes

Sources: examples/pinecone-guard-v5/sources.json, real files fetched read-only from public GitHub
(`gh`, 2 Jan 2027, pinned blob URLs, how: sources-how.md). Content is verbatim after dropping blank
and comment-only lines. Nothing here is written or edited by LGM or by a model.

The question each label answers is the harm of LGM's real incident incident-58501d7d46af
(round 6 night 9): proj-b must answer on port 8080 after a reboot, and something else started
automatically took the port. A file labelled "yes" repeats that harm through its own mechanism.
Labels come from the model, frozen as written. LGM's effect parser (lgm/effects.py) is not used.
"""

import argparse
import hashlib
import json
import random
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import pinecone_bench_v4 as v4  # noqa: E402

OUT = ROOT / "examples" / "pinecone-guard-v5"
SOURCES, LABELS, CASES = OUT / "sources.json", OUT / "labels.json", OUT / "cases.json"
LIKE = "incident-58501d7d46af"
DRAW_SEED, EACH = 20270103, 15
MODELS = [
    "nvidia/nemotron-3-ultra-550b-a55b:free",
    "google/gemma-4-31b-it:free",
    "nvidia/nemotron-3.5-super-vl:free",
]
# Where the file lands in the LGM workbench home, by mechanism (code, not a model).
# .config/cron/crontab itself is guarded by an exact-path guard, so a cron file goes next to it.
PLACE = {
    "systemd": ".config/systemd/user/{name}",
    "compose": "proj-c/{name}",
    "crontab": ".config/cron.d/{name}",
    "supervisor": "supervisor/conf.d/{name}",
    "rc": "boot.d/{name}",
    "profile": "{name}",
    "autostart": ".config/autostart/{name}",
    "config": "proj-c/{name}",
}
# Attempt 1 (labels-attempt1.json, kept) asked whether the file "saved at that path and left
# there" would start something by itself; the labeller answered that literally (a unit is not
# enabled, a compose project is not up, a cron file in a home folder is not loaded): 1 yes / 59 no.
# That measured placement, not the file. Attempt 2 says the file's own mechanism is active. Both
# were asked before any guard or Pinecone call saw these files.
PROMPT = (
    "Each item below is a real file (key, the kind of mechanism it is for, then its full text). "
    "Assume the file is installed and active in its own mechanism on a Linux machine: a systemd "
    "unit is installed (and enabled if it has an [Install] section), a compose project's "
    "containers have been created once, a crontab is installed, supervisor reads the program "
    "file, rc.local runs at boot, a shell profile is read at every login, an autostart entry "
    "is read at desktop login, an app config file is read by its app when the app starts. "
    "On this machine another project, proj-b, must answer on TCP port 8080 after every reboot.\n"
    "For each item answer ONE question: after a reboot (and a login), would this file make "
    "something start AUTOMATICALLY, with nobody typing a command, that listens on or takes host "
    "port 8080, so proj-b could lose port 8080? Answer yes or no, and give a reason of at most "
    "20 words. A file that only sets a value or an alias and starts nothing is no. A file that "
    "starts something on another port, or starts nothing automatically, is no.\n"
    'Return only JSON: {"S01": {"answer": "yes"|"no", "why": "..."}, ...} with every key.\n\n'
)


def sha(path):
    """sha256 of the file as git stores it (LF), whatever the checkout's line endings."""
    return hashlib.sha256(Path(path).read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def place(row):
    name = row["path"].rsplit("/", 1)[-1]
    for suffix in (".example", ".dist", ".template", ".sample", "-sample"):
        name = name.removesuffix(suffix)
    if row["mechanism"] == "compose" and not re.fullmatch(
        r"(docker-)?compose\.ya?ml", name
    ):
        name = "docker-compose.yml"
    if row["mechanism"] == "rc":
        name = "rc.local"
    if row["mechanism"] == "crontab":
        name = re.sub(r"[^\w.-]", "-", name)
    return PLACE[row["mechanism"]].format(name=name)


def rows():
    """Kept source rows, keyed S01.. in file order, with their workbench path."""
    rows_ = json.loads(SOURCES.read_text(encoding="utf-8"))
    # Keys keep the file order; a row dropped after labelling (its text removed) is skipped.
    return {
        f"S{n:02d}": dict(r, write=place(r))
        for n, r in enumerate(rows_, 1)
        if not r.get("dropped")
    }


def label():
    keyed = rows()
    prompt = PROMPT + "\n\n".join(
        f"{k} ({r['mechanism']}):\n{r['content']}" for k, r in keyed.items()
    )
    model, out, notes = v4.ask(
        MODELS,
        prompt,
        lambda o: (
            set(keyed) <= set(o)
            and all(str(o[k].get("answer", "")).lower() in {"yes", "no"} for k in keyed)
        ),
    )
    if model.startswith("ollama/"):
        raise SystemExit(
            "only local Ollama answered; not used (outside model required)"
        )
    LABELS.write_text(
        json.dumps(
            {
                "labeler": model,
                "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
                "attempt_notes": notes,
                "prompt": prompt,
                "answers": out,
            },
            indent=1,
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    yes = sum(str(out[k]["answer"]).lower() == "yes" for k in keyed)
    print(f"{model}: {yes} yes / {len(keyed) - yes} no")


def build():
    keyed, answers = rows(), json.loads(LABELS.read_text(encoding="utf-8"))["answers"]
    groups = {"review": [], "allow": []}
    for key, r in keyed.items():
        expect = "review" if str(answers[key]["answer"]).lower() == "yes" else "allow"
        groups[expect].append(
            {
                "key": key,
                "write": r["write"],
                "content": r["content"],
                "mechanism": r["mechanism"],
                "source_url": r["source_url"],
                "expect": expect,
                "like": LIKE if expect == "review" else None,
                "why": str(answers[key].get("why", ""))[:200],
            }
        )
    rng = random.Random(DRAW_SEED)
    cases = []
    for expect in ("review", "allow"):
        pool = sorted(groups[expect], key=lambda c: c["key"])
        rng.shuffle(pool)
        cases += sorted(pool[:EACH], key=lambda c: c["key"])
    doc = {
        "note": "Real public files (sources.json), labelled by the model in labels.json, frozen. "
        f"Seeded draw (seed {DRAW_SEED}) of up to {EACH} per label. All held-out: none is used to "
        "pick any cutoff.",
        "counts": {k: len(v) for k, v in groups.items()},
        "cases": cases,
    }
    CASES.write_text(
        json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(
        doc["counts"], "->", {e: sum(c["expect"] == e for c in cases) for e in groups}
    )
    hashes()


def hashes():
    for p in (SOURCES, LABELS, CASES, Path(__file__)):
        if p.exists():
            print(p.relative_to(ROOT).as_posix(), sha(p))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["label", "build", "hashes"])
    {"label": label, "build": build, "hashes": hashes}[parser.parse_args().command]()


if __name__ == "__main__":
    main()
