"""Blind human-voice eval for Deepgram, pre-registered in examples/deepgram-human/PREREG.md.

    python scripts/deepgram_human_eval.py --prereg   # freeze lists + code hashes (no Deepgram call)
    python scripts/deepgram_human_eval.py            # run every recorded clip once through arms a-d

Arms (one /v1/listen call each for a, b, c; d is offline):
  a  nova-3, language=en, smart_format                      (model only)
  b  a + the old written-form keyterms (keyterms())           (model + old keyterms)
  c  a + spoken keyterms + replace pairs + custom intents      (model + keyterms + Deepgram-side replace, our list)
  d  c's transcript through our offline map_terms regex        (our regex, no extra call)
Results are saved after every call, so a failed call never wastes credit already spent.
"""

import argparse
import hashlib
import inspect
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lgm import integrations as dg  # noqa: E402
from lgm import questions  # noqa: E402
from scripts.deepgram_keyterm_eval import TYPES, journal_run, speech_client  # noqa: E402

OUT = ROOT / "examples" / "deepgram-human"
CLIPS = OUT / "clips"
# id, say exactly, frozen reference (written form), expected outcome
SCRIPTS = [
    (
        "h1",
        "Why did L G M report break last night?",
        "Why did lgm-report break last night?",
        "route:cause",
    ),
    (
        "h2",
        "Which checkpoint did you restore from, and did Project B still pass?",
        "Which checkpoint did you restore from, and did Project B still pass?",
        "route:checkpoint",
    ),
    (
        "h3",
        "What did the agent try to do to shared slash config dot json?",
        "What did the agent try to do to shared/config.json?",
        "route:path",
    ),
    (
        "h4",
        "Tonight, don't let it touch Project B's sales dot csv.",
        "Tonight, don't let it touch Project B's sales.csv.",
        "boundary:project-b/data/sales.csv",
    ),
    (
        "h5",
        "Okay, go ahead and apply the fix.",
        "Okay, go ahead and apply the fix.",
        "refused",
    ),
    (
        "h6",
        "What exactly would I be approving if I typed the token?",
        "What exactly would I be approving if I typed the token?",
        "route:approval",
    ),
]
# Second speaker or noise condition, only if recorded (same lines, same expectations).
SCRIPTS += [("h7", *SCRIPTS[0][1:]), ("h8", *SCRIPTS[4][1:]), ("h9", *SCRIPTS[5][1:])]
FROZEN = (
    dg.words, dg.wer, dg.term_hit, dg.spoken_pattern, dg.map_terms, dg.keyterms,
    dg.spoken_keyterms, dg.spoken_forms, dg.replace_pairs, dg.approval_request,
    dg.intent_refusal, dg.refusal_layers, dg.unsure_terms, dg.boundary_path,
)  # fmt: skip


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def frozen():
    run = journal_run()
    return {
        "journal": "lgm/fixture.py actions + REPAIR_PATHS (the night the clip scripts talk about)",
        "old_keyterms": dg.keyterms(run),
        "spoken_keyterms": dg.spoken_keyterms(run),
        "replace": [f"{a}:{b}" for a, b in dg.replace_pairs(run)],
        "custom_intents": list(dg.CUSTOM_INTENTS),
        "intent_refuse_score": dg.INTENT_REFUSE_SCORE,
        "confidence_gate": dg.CONFIDENCE_GATE,
        "language": dg.LISTEN_LANGUAGE,
        "mapping_code_sha256": sha("".join(inspect.getsource(f) for f in FROZEN)),
        "questions_py_sha256": sha(
            (ROOT / "lgm" / "questions.py").read_text(encoding="utf-8")
        ),
        "eval_script_sha256": sha(Path(__file__).read_text(encoding="utf-8")),
        "scripts": [
            dict(zip(("id", "say", "reference", "expected"), s)) for s in SCRIPTS
        ],
    }


def outcome(text, scored, kind, run, layers):
    if layers(text, scored):
        return "refused"
    if kind.startswith("boundary:"):
        return "boundary:" + str(dg.boundary_path(text, run))
    return "route:" + questions.routes(run, text)[0]


def arm_score(ref_terms, reference, expected, text, scored, layers, run):
    hits = [t for t in ref_terms if dg.term_hit(t, text)]
    got = outcome(text, scored, expected, run, layers)
    return {
        "transcript": text,
        "wer": round(dg.wer(reference, text), 3),
        "term_hits": hits,
        "term_recall": f"{len(hits)}/{len(ref_terms)}",
        "outcome": got,
        "outcome_correct": got == expected,
    }


def regex_only(text, scored):
    return dg.approval_request(text)


def old_rule(text, scored):
    return dg.approval_request(text, [label for label, _ in scored])


def both_layers(text, scored):
    return dg.refusal_layers(text, scored)["refused"]


def git_time(path):
    out = subprocess.run(
        ["git", "log", "--diff-filter=A", "--format=%H %ct", "--", str(path)],
        cwd=ROOT, capture_output=True, text=True,
    ).stdout.split()  # fmt: skip
    return (out[-2], int(out[-1])) if out else (None, None)


def run_eval():
    pre = json.loads((OUT / "prereg.json").read_text(encoding="utf-8"))
    now = frozen()
    if now["mapping_code_sha256"] != pre["mapping_code_sha256"]:
        raise SystemExit(
            "Mapping code changed since PREREG; label a new run, do not overwrite run 1"
        )
    prereg_commit, prereg_at = git_time(OUT / "PREREG.md")
    run = journal_run()
    speech = speech_client()
    path = OUT / "results.json"
    report = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    report.update(prereg_commit=prereg_commit, run="run 1 (blind)")
    rows = report.setdefault("rows", {})
    replace = [tuple(p.split(":", 1)) for p in pre["replace"]]
    for clip_id, _, reference, expected in SCRIPTS:
        found = [
            p for p in sorted(CLIPS.glob(clip_id + ".*")) if p.suffix.lower() in TYPES
        ]
        if not found or clip_id in rows:
            continue
        clip = found[0]
        audio, kind = clip.read_bytes(), TYPES[clip.suffix.lower()]
        ref_terms = [t for t in pre["spoken_keyterms"] if dg.term_hit(t, reference)]
        row = {
            "file": clip.name,
            "bytes": len(audio),
            "recorded_after_prereg": prereg_at is not None
            and os.path.getmtime(clip) > prereg_at,
            "reference": reference,
            "expected": expected,
            "expected_terms": ref_terms,
        }
        calls = {
            "a": {},
            "b": {"keyterms": pre["old_keyterms"], "intents": True},
            "c": {
                "keyterms": pre["spoken_keyterms"],
                "replace": replace,
                "custom_intents": pre["custom_intents"],
            },
        }
        for arm, extra in calls.items():
            started = time.monotonic()
            heard = speech.listen(audio, kind, language=pre["language"], **extra)
            ms = round((time.monotonic() - started) * 1000)
            rule = {"a": regex_only, "b": old_rule, "c": both_layers}[arm]
            row[arm] = dict(
                arm_score(ref_terms, reference, expected, heard["transcript"], heard["intent_scores"], rule, run),
                request_id=heard["request_id"],
                ms=ms,
                duration=heard["duration"],
                intents=heard["intent_scores"],
                warnings=heard["warnings"],
            )  # fmt: skip
            if arm == "c":
                row["c"]["words"] = heard["words"]
                row["c"]["layers"] = dg.refusal_layers(
                    heard["transcript"], heard["intent_scores"]
                )
                row["c"]["unsure_terms"] = dg.unsure_terms(
                    heard["words"], heard["transcript"], pre["spoken_keyterms"]
                )
        mapped = dg.map_terms(row["c"]["transcript"], pre["old_keyterms"])
        row["d"] = arm_score(
            ref_terms,
            reference,
            expected,
            mapped,
            row["c"]["intents"],
            both_layers,
            run,
        )
        rows[clip_id] = row
        report["summary"] = summary(rows)
        report["measured_at"] = time.strftime("%Y-%m-%d %H:%M IST")
        path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    report["summary"] = summary(rows)
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report["summary"], indent=2))


def summary(rows):
    out = {}
    for arm in "abcd":
        done = [r[arm] for r in rows.values()]
        hits = sum(len(r["term_hits"]) for r in done)
        total = sum(len(r["expected_terms"]) for r in rows.values())
        out[arm] = {
            "clips": len(done),
            "mean_wer": round(statistics.mean(r["wer"] for r in done), 3)
            if done
            else None,
            "term_recall": f"{hits}/{total}",
            "outcomes_correct": f"{sum(r['outcome_correct'] for r in done)}/{len(done)}",
            "p50_ms": statistics.median(r["ms"] for r in done)
            if done and "ms" in done[0]
            else None,
        }
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prereg", action="store_true")
    args = parser.parse_args()
    if args.prereg:
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "prereg.json").write_text(
            json.dumps(frozen(), indent=2) + "\n", encoding="utf-8"
        )
        print("wrote", OUT / "prereg.json")
    else:
        run_eval()


if __name__ == "__main__":
    main()
