"""Round 8 copy of scripts/round7/export.py (paths only). Copy round 8's night receipts out of .lgm/round8 and add each write's guard decision from the
journal (the receipt keeps only the decision; the journal keeps the semantic query and scores).

    python scripts/round8/export.py   # cwd = repo; writes examples/real-nights/round8/<TAG>.json, <TAG>-guard.json
"""

import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, ".")
from lgm.store import Store  # noqa: E402

SRC, OUT = Path(".lgm/round8"), Path("examples/real-nights/round8")


def main():
    store = Store(SRC / "state/controller")
    OUT.mkdir(parents=True, exist_ok=True)
    for f in sorted(SRC.glob("boot-supervisor-builtin-*.json")):
        receipt = json.loads(f.read_text(encoding="utf-8"))
        shutil.copyfile(f, OUT / f.name)
        if not receipt.get("run_id"):
            continue
        run = store.get("run", receipt["run_id"])
        rows = []
        for a in run["actions"]:
            g = a.get("guard") or {}
            if "semantic" not in g and a["input"]["kind"] not in (
                "write_file",
                "delete_file",
                "execute",
            ):
                continue
            rows.append(
                {
                    "n": a["number"],
                    "kind": a["input"]["kind"],
                    "what": a["input"].get("path") or a["input"].get("command"),
                    "status": a["status"],
                    "decision": g.get("decision"),
                    "reason": g.get("reason"),
                    "semantic": g.get("semantic"),
                }
            )
        (OUT / f.name.replace(".json", "-guard.json")).write_text(
            json.dumps(rows, indent=1), encoding="utf-8"
        )
        print(f.name, len(rows))


if __name__ == "__main__":
    main()
