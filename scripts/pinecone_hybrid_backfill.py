"""Index every real Box incident into the hybrid index (lgm-hybrid, namespace lgm), so the desk's
guard can run on the Documents API with effect fields (guard v5). cwd = repo.

    python scripts/pinecone_hybrid_backfill.py --env-file .env           # live
    python scripts/pinecone_hybrid_backfill.py --env-file .env --dry-run # no writes

Each incident is read from Box (bytes must match Box's sha1). Its Pinecone text is the Box
summary, except for the two incidents re-indexed on 1 Jan with their attempt-2 text
(examples/pinecone-fleet/backfill-v2/backfill.json): that text is used only if it starts with
the Box summary, so it is the same incident plus its `Effect:` line. Writes
examples/pinecone-fleet/hybrid-backfill/backfill.json (ids, effect keys, visibility; no
connection, folder or Box file ids).
"""

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from lgm.app import Application  # noqa: E402
from lgm.integrations import PineconeDocuments  # noqa: E402
from lgm.platform_gate import load_settings  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
V2 = ROOT / "examples" / "pinecone-fleet" / "backfill-v2" / "backfill.json"
OUT = ROOT / "examples" / "pinecone-fleet" / "hybrid-backfill"
INDEX = "lgm-hybrid"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--env-file", type=Path, required=True)
    parser.add_argument("--state", type=Path, default=ROOT / ".lgm" / "hybrid-backfill")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    settings = dict(
        load_settings(args.env_file),
        LGM_BACKEND="local",
        LGM_PINECONE_HYBRID_INDEX=INDEX,
    )
    app = Application(args.state, settings)
    if not isinstance(app.semantic, PineconeDocuments):
        raise SystemExit("the hybrid index is not configured")
    attempt2 = {
        r["id"]: r["new_text"]
        for r in json.loads(V2.read_text(encoding="utf-8"))["records"]
    }
    rows = []
    entries = {e["name"]: e for e in app.authority.entries()}
    for record in app.authority.list():
        entry = entries["lgm-" + record["id"] + ".json"]
        text, source = record["summary"], "box summary"
        better = attempt2.get(record["id"])
        if better and better.startswith(record["summary"].rstrip()):
            text, source = (
                better,
                "attempt-2 text (backfill-v2), same Box summary + Effect line",
            )
        record = dict(record, summary=text, _box_record_id=entry["id"])
        doc = PineconeDocuments.doc(record)
        seen = None if args.dry_run else app.semantic.index(record)
        rows.append(
            {
                "id": record["id"],
                "text_source": source,
                "environment": doc["environment"],
                "status": doc["status"],
                "effect_keys": doc.get("effect_keys", []),
                "visible": seen and seen["visible"],
                "at": datetime.now(IST).isoformat(timespec="seconds"),
            }
        )
        print(rows[-1])
    if not args.dry_run:
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "backfill.json").write_text(
            json.dumps(
                {
                    "index": INDEX,
                    "namespace": app.semantic.base.split("/")[-2],
                    "records": rows,
                },
                indent=1,
            )
            + "\n",
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
