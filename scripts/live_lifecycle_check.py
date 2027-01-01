"""Live checks for the Pinecone memory lifecycle and the Box owner controls, through the Fly connectors.

    python scripts/live_lifecycle_check.py pinecone   # examples/pinecone-lifecycle/
    python scripts/live_lifecycle_check.py box        # examples/box-owner-word/

pinecone: in namespace lifecycle-check of lgm-hybrid, index one bench fixture, wait until fetch
shows it, find it, retire it, show it is gone from a filtered search, record two owner
dismissals. One digest per call. Fixtures only, never a real incident.
box: read-only refresh of every guard (who decided, from the switch file's description/tags and
modified_by), the featured case folder's shared link, then ask Fly to move one guard's own
switch file (into the folder it is already in) and record the refusal. Output is redacted: no
Box ids, no connection ids, Box user names kept (they are the point: who decided).
"""

import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import pinecone_bench_v3 as v3  # noqa: E402
import pinecone_bench_v4  # noqa: E402,F401  (documents-API digest summaries)

from lgm.integrations import BoxMemory, Gateway, PineconeDocuments  # noqa: E402
from lgm.platform_gate import load_settings  # noqa: E402
from lgm.sprites import Sprites  # noqa: E402


def settings():
    s = load_settings(ROOT / ".env")
    for key in ("SPRITES_TOKEN", "LGM_CONTROLLER_SPRITE"):
        if not s.get(key):
            raise SystemExit(f"Set {key}")
    return s


def pinecone():
    s = settings()
    out = ROOT / "examples" / "pinecone-lifecycle"
    gateway = v3.DigestGateway(
        Gateway(Sprites(s["SPRITES_TOKEN"]), s["LGM_CONTROLLER_SPRITE"]), out / "calls"
    )
    docs = PineconeDocuments(
        gateway, s["LGM_PINECONE_CONNECTION_ID"], "lgm-hybrid", "lifecycle-check"
    )
    record = v3.records("lifecycle-check")[0]
    steps = {
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "fixture": record["id"],
    }
    steps["index"] = docs.index(record)
    query = "the weekly report helper command vanished after a cleanup"
    steps["found_before"] = [
        h["id"] for h in docs.search(query, "lifecycle-check", rerank=False)
    ]
    steps["retire"] = docs.retire(record["id"], "you moved guard-x.txt into guard-off")
    steps["found_after"] = [
        h["id"] for h in docs.search(query, "lifecycle-check", rerank=False)
    ]
    steps["dismissed"] = [docs.dismissed(record["id"]), docs.dismissed(record["id"])]
    steps["fetched"] = docs.fetch(
        [record["id"]], ("status", "retired_at", "verdicts_dismissed")
    )
    steps["read_after_write_log"] = docs.log
    steps["verdict"] = {
        "visible_after_every_write": all(e["visible"] for e in docs.log),
        "gone_from_search_after_retire": record["id"] in steps["found_before"]
        and record["id"] not in steps["found_after"],
    }
    (out / "result.json").write_text(
        json.dumps(steps, indent=1) + "\n", encoding="utf-8"
    )
    print(json.dumps(steps["verdict"]))


ID = re.compile(r"\b[0-9]{6,}\b")


def box():
    s = settings()
    out = ROOT / "examples" / "box-owner-word"
    out.mkdir(parents=True, exist_ok=True)
    memory = BoxMemory(
        Gateway(Sprites(s["SPRITES_TOKEN"]), s["LGM_CONTROLLER_SPRITE"]),
        s["LGM_BOX_CONNECTION_ID"],
        s["LGM_BOX_FOLDER_ID"],
    )
    records = memory.list()
    steps = {
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "guards": [
            {
                "incident_id": r["id"],
                "resource": r["guard"]["resource"],
                "status": r["guard"]["status"],
                "decided_by": r["guard"]["decided_by"],
            }
            for r in records
        ],
    }
    featured = sys.argv[2] if len(sys.argv) > 2 else None
    on = [r["id"] for r in records if r["guard"]["status"] == "active"]
    target = featured or (on[0] if on else None)
    if target:
        view = memory.public_view(target)
        steps["public_view"] = {
            k: view.get(k) for k in ("shared_url", "note", "guard_state", "timeline")
        }
    if on:
        steps["refusal"] = memory.refusal(on[0])
    text = ID.sub("<id>", json.dumps(steps, indent=1))
    for secret in (s.get("LGM_BOX_CONNECTION_ID"), s.get("LGM_BOX_FOLDER_ID")):
        if secret:
            text = text.replace(secret, "<redacted>")
    (out / f"refresh-{time.strftime('%H%M')}.json").write_text(
        text + "\n", encoding="utf-8"
    )
    print(text)


if __name__ == "__main__":
    {"pinecone": pinecone, "box": box}[sys.argv[1]]()
