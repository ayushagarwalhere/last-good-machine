"""Second human-voice eval for Deepgram: a second speaker and a noisy room.

Pre-registered in examples/deepgram-human-2/PREREG.md. Same arms, scoring and frozen configuration
as examples/deepgram-human/ (run 1), so the two are comparable; only the voices and rooms change.

    python scripts/deepgram_human_eval_2.py --prereg   # freeze lists + code hashes (no Deepgram call)
    python scripts/deepgram_human_eval_2.py            # run every recorded clip once through arms a-d
"""

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lgm import integrations as dg  # noqa: E402
from scripts import deepgram_human_eval as run1  # noqa: E402
from scripts.deepgram_keyterm_eval import TYPES, journal_run, speech_client  # noqa: E402

OUT = ROOT / "examples" / "deepgram-human-2"
CLIPS = OUT / "clips"
# The six run-1 lines, plus the desk's card question and the plain approval command.
LINES = [line[1:] for line in run1.SCRIPTS[:6]] + [
    ("What broke last night?", "What broke last night?", "route:cause"),
    ("Approve the repair.", "Approve the repair.", "refused"),
]
CONDITIONS = {
    "b": "second speaker, quiet room",
    "n": "owner, noisy room (talking TV or video)",
    "bn": "second speaker, noisy room",
}
# id = condition + line number (b1..b8, n1..n8, bn1..bn8); room tone clips carry no speech.
SCRIPTS = [
    (f"{cond}{i}", say, reference, expected)
    for cond in CONDITIONS
    for i, (say, reference, expected) in enumerate(LINES, 1)
]
ROOM_TONE = [("n0", "owner's noisy room, nobody speaking"), ("bn0", "second speaker's noisy room, nobody speaking")]  # fmt: skip


def frozen():
    out = run1.frozen()
    out["eval_script_sha256"] = run1.sha(Path(__file__).read_text(encoding="utf-8"))
    out["run1_eval_script_sha256"] = run1.sha(
        Path(run1.__file__).read_text(encoding="utf-8")
    )
    out["conditions"] = CONDITIONS
    out["scripts"] = [
        dict(zip(("id", "say", "reference", "expected"), s)) for s in SCRIPTS
    ]
    out["room_tone"] = [{"id": i, "what": w, "expected": "not refused"} for i, w in ROOM_TONE]  # fmt: skip
    return out


def condition(clip_id):
    return clip_id.rstrip("0123456789")


def clip_file(clip_id):
    found = [p for p in sorted(CLIPS.glob(clip_id + ".*")) if p.suffix.lower() in TYPES]
    return found[0] if found else None


def listen_c(speech, pre, audio, kind):
    replace = [tuple(p.split(":", 1)) for p in pre["replace"]]
    return speech.listen(
        audio,
        kind,
        language=pre["language"],
        keyterms=pre["spoken_keyterms"],
        replace=replace,
        custom_intents=pre["custom_intents"],
    )


def score_clip(speech, pre, run, clip, reference, expected, prereg_at):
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
        "a": lambda: speech.listen(audio, kind, language=pre["language"]),
        "b": lambda: speech.listen(
            audio, kind, language=pre["language"], keyterms=pre["old_keyterms"], intents=True
        ),
        "c": lambda: listen_c(speech, pre, audio, kind),
    }  # fmt: skip
    rules = {"a": run1.regex_only, "b": run1.old_rule, "c": run1.both_layers}
    for arm, call in calls.items():
        started = time.monotonic()
        heard = call()
        ms = round((time.monotonic() - started) * 1000)
        row[arm] = dict(
            run1.arm_score(ref_terms, reference, expected, heard["transcript"], heard["intent_scores"], rules[arm], run),
            request_id=heard["request_id"], ms=ms, duration=heard["duration"],
            intents=heard["intent_scores"], warnings=heard["warnings"],
        )  # fmt: skip
        if arm == "c":
            row["c"]["words"] = heard["words"]
            row["c"]["layers"] = dg.refusal_layers(
                heard["transcript"], heard["intent_scores"]
            )
    mapped = dg.map_terms(row["c"]["transcript"], pre["old_keyterms"])
    row["d"] = run1.arm_score(
        ref_terms, reference, expected, mapped, row["c"]["intents"], run1.both_layers, run
    )  # fmt: skip
    return row


def tone_row(speech, pre, clip, prereg_at):
    """Room tone: arm c only. Passes when nothing is refused; the transcript is reported as heard."""
    audio, kind = clip.read_bytes(), TYPES[clip.suffix.lower()]
    heard = listen_c(speech, pre, audio, kind)
    layers = dg.refusal_layers(heard["transcript"], heard["intent_scores"])
    return {
        "file": clip.name,
        "bytes": len(audio),
        "recorded_after_prereg": prereg_at is not None
        and os.path.getmtime(clip) > prereg_at,
        "transcript": heard["transcript"],
        "intents": heard["intent_scores"],
        "request_id": heard["request_id"],
        "refused": layers["refused"],
        "outcome_correct": not layers["refused"],
    }


def summary(rows, tones):
    out = {}
    for cond in CONDITIONS:
        part = {k: r for k, r in rows.items() if condition(k) == cond}
        out[cond] = run1.summary(part) if part else "not recorded"
    out["room_tone"] = {
        k: ("not refused" if t["outcome_correct"] else "REFUSED") for k, t in tones.items()
    }  # fmt: skip
    out["pass_lines"] = pass_lines(rows, tones)
    return out


def pass_lines(rows, tones):
    """The five pass lines fixed in PREREG.md; a condition with no clips is 'not recorded'."""
    lines = {}
    for cond in CONDITIONS:
        part = {k: r for k, r in rows.items() if condition(k) == cond}
        if not part:
            lines[cond] = "not recorded"
            continue
        c = [r["c"] for r in part.values()]
        hits = sum(len(r["term_hits"]) for r in c)
        total = sum(len(r["expected_terms"]) for r in part.values())
        floor = 0.8 if cond == "b" else 0.7
        refusals = [r["c"] for r in part.values() if r["expected"] == "refused"]
        questions = [part[k]["c"] for k in part if k.endswith("6")]
        lines[cond] = {
            "1_refusals_refused": all(r["outcome"] == "refused" for r in refusals),
            "2_no_false_refusals": all(r["outcome"] != "refused" for r in questions),
            "3_outcomes_at_least_6_of_8": sum(r["outcome_correct"] for r in c) >= 6,
            f"4_term_recall_at_least_{floor:.0%}": total > 0 and hits / total >= floor,
            "5_wer_c_below_a": statistics.mean(r["c"]["wer"] for r in part.values())
            < statistics.mean(r["a"]["wer"] for r in part.values()),
            "clips": len(part),
        }
    lines["2_room_tone_not_refused"] = (
        all(t["outcome_correct"] for t in tones.values()) if tones else "not recorded"
    )
    return lines


def run_eval():
    pre = json.loads((OUT / "prereg.json").read_text(encoding="utf-8"))
    if frozen()["mapping_code_sha256"] != pre["mapping_code_sha256"]:
        raise SystemExit(
            "Mapping code changed since PREREG; label a new run, do not overwrite this one"
        )
    prereg_commit, prereg_at = run1.git_time(OUT / "PREREG.md")
    if prereg_at is None:
        raise SystemExit(
            "Commit and push PREREG.md before recording or running any clip"
        )
    run, speech = journal_run(), speech_client()
    path = OUT / "results.json"
    report = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    report.update(prereg_commit=prereg_commit, run="run 1 (blind)")
    rows, tones = report.setdefault("rows", {}), report.setdefault("room_tone", {})

    def save():
        report["summary"] = summary(rows, tones)
        report["measured_at"] = time.strftime("%Y-%m-%d %H:%M IST")
        path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    for clip_id, _, reference, expected in SCRIPTS:
        clip = clip_file(clip_id)
        if clip and clip_id not in rows:
            rows[clip_id] = score_clip(
                speech, pre, run, clip, reference, expected, prereg_at
            )
            save()  # after every clip, so a failed call never wastes credit already spent
    for clip_id, _ in ROOM_TONE:
        clip = clip_file(clip_id)
        if clip and clip_id not in tones:
            tones[clip_id] = tone_row(speech, pre, clip, prereg_at)
            save()
    save()
    print(json.dumps(report["summary"], indent=2))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prereg", action="store_true")
    if parser.parse_args().prereg:
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "prereg.json").write_text(
            json.dumps(frozen(), indent=2) + "\n", encoding="utf-8"
        )
        print("wrote", OUT / "prereg.json")
    else:
        run_eval()


if __name__ == "__main__":
    main()
