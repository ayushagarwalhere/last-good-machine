"""The 9 SYNTHETIC clips once through the Deepgram-native call (arm c of the human eval).

    python scripts/deepgram_native_synthetic.py

Machine voices read back by Deepgram STT: circular, so never a headline. This checks the request shape
(language=en, spoken keyterms, replace, custom intents), logs request ids, and looks at why s3 came back cut off.
"""

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from lgm import integrations as dg  # noqa: E402
from scripts.deepgram_keyterm_eval import (  # noqa: E402
    SYNTHETIC,
    journal_run,
    speech_client,
)

OUT = ROOT / "examples" / "deepgram-native"


def main():
    run, speech = journal_run(), speech_client()
    terms, pairs = dg.spoken_keyterms(run), dg.replace_pairs(run)
    old = json.loads(
        (ROOT / "examples/deepgram-keyterms/results.json").read_text(encoding="utf-8")
    )
    before = {r["id"]: r for r in old["rows"]}
    rows = []
    for clip_id, how, reference in SYNTHETIC:
        path = ROOT / "examples/voice-clips/synthetic" / f"{clip_id}.mp3"
        started = time.monotonic()
        heard = speech.listen(
            path.read_bytes(), "audio/mpeg", terms, replace=pairs,
            custom_intents=dg.CUSTOM_INTENTS, language=dg.LISTEN_LANGUAGE,
        )  # fmt: skip
        ms = round((time.monotonic() - started) * 1000)
        text = heard["transcript"]
        ref_terms = [t for t in terms if dg.term_hit(t, reference)]
        rows.append(
            {
                "id": clip_id,
                "reference": reference,
                "transcript": text,
                "wer": round(dg.wer(reference, text), 3),
                "wer_old_keyterms_arm": before[clip_id]["with_keyterms"]["wer"],
                "term_recall": f"{sum(dg.term_hit(t, text) for t in ref_terms)}/{len(ref_terms)}",
                "refusal": dg.refusal_layers(text, heard["intent_scores"]),
                "intents": heard["intent_scores"],
                "low_confidence": [
                    w for w, c in heard["words"] if c < dg.CONFIDENCE_GATE
                ],
                "request_id": heard["request_id"],
                "deepgram_duration_s": heard["duration"],
                "file_bytes": path.stat().st_size,
                "ms": ms,
                "warnings": heard["warnings"],
            }
        )
    OUT.mkdir(parents=True, exist_ok=True)
    report = {
        "measured_at": time.strftime("%Y-%m-%d %H:%M IST"),
        "source": "SYNTHETIC",
        "rows": rows,
    }
    (OUT / "results.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    lines = [
        "# Deepgram-native call on the 9 synthetic clips (SYNTHETIC, circular: machine voice read by machine STT)",
        "",
        f"Measured {report['measured_at']} through the Fly Deepgram connector. One call per clip:",
        "`/v1/listen?model=nova-3&language=en&smart_format=true&mip_opt_out=true` + spoken keyterms + `replace=` pairs",
        "made by code from the journal + `intents=true` + 4 `custom_intent`s (`custom_intent_mode=extended`).",
        'The replace list is ours, applied by Deepgram; this is not "Deepgram understood it". Not a headline: see',
        "[the human eval](../deepgram-human/PREREG.md) for the blind, pre-registered test.",
        "",
        "| Clip | Reference | Transcript | WER | WER old keyterm arm | Terms | Refused (layer) | Request id |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        layer = (
            "custom intent"
            if r["refusal"]["custom_intent"]
            else "regex"
            if r["refusal"]["regex"]
            else "no"
        )
        lines.append(
            f"| {r['id']} | {r['reference']} | {r['transcript']} | {r['wer']} | {r['wer_old_keyterms_arm']} | "
            f"{r['term_recall']} | {layer} | `{(r['request_id'] or '')[:8]}…` |"
        )
    n = len(rows)
    lines += [
        "",
        f"Mean WER {round(sum(r['wer'] for r in rows) / n, 3)} (old keyterm arm "
        f"{round(sum(r['wer_old_keyterms_arm'] for r in rows) / n, 3)}). Calls: {n}.",
    ]
    (OUT / "README.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
