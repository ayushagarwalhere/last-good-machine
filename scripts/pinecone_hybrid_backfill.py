"""Copy the guard's memory to the hybrid index (lgm-hybrid, namespace lgm), so the desk's guard
runs on the Documents API with effect fields (guard v5). cwd = repo.

    python scripts/pinecone_hybrid_backfill.py --env-file F            # live
    python scripts/pinecone_hybrid_backfill.py --env-file F --dry-run  # no writes

The records index's namespace lgm holds exactly the incidents the guard remembers
(examples/pinecone-fleet/backfill-v2/backfill.json, `records_in_namespace`), each with its
attempt-2 text built from its run journal (that file's `new_text`). The same ids and texts are
written here. Each incident is first read from Box (its bytes must match Box's sha1); its Box
guard status decides `status`. Writes examples/pinecone-fleet/hybrid-backfill/backfill.json (ids,
effect keys, visibility; no connection, folder or Box file ids).
"""

import argparse
import hashlib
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
    v2 = json.loads(V2.read_text(encoding="utf-8"))
    texts = {r["id"]: r["new_text"] for r in v2["records"]}
    entries = {e["name"]: e for e in app.authority.entries()}
    rows = []
    for incident_id in v2["records_in_namespace"]:
        record = app.authority.get(incident_id)
        entry = entries["lgm-" + incident_id + ".json"]
        record = dict(record, summary=texts[incident_id], _box_record_id=entry["id"])
        doc = PineconeDocuments.doc(record)
        seen = None if args.dry_run else app.semantic.index(record)
        rows.append(
            {
                "id": incident_id,
                "text_sha256": hashlib.sha256(texts[incident_id].encode()).hexdigest(),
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
