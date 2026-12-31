"""One-off live check: create the audit schemas, emit one test event per action, read them back
via an export, and save a redacted receipt (status, counts, action names, times; no IDs)."""

import csv
import io
import json
import sys
import time
import urllib.request
from pathlib import Path

from lgm.integrations import AUDIT_SCHEMAS, Gateway, InSpriteGateway, WorkOS
from lgm.platform_gate import load_settings
from lgm.sprites import Sprites


def main(
    env=".env", out="examples/workos/receipt.json", controller="lgm-controller-main"
):
    s = load_settings(Path(env))
    gateway = (
        InSpriteGateway()  # run inside the controller Sprite
        if s.get("LGM_CONTROLLER_LOCAL") == "1"
        else Gateway(
            Sprites(s["SPRITES_TOKEN"]), s.get("LGM_CONTROLLER_SPRITE") or controller
        )
    )
    statuses = []
    original = gateway.request

    def request(*args, **kwargs):
        result = original(*args, **kwargs)
        statuses.append(
            result["status"]
        )  # the real provider status, as the gateway returned it
        return result

    gateway.request = request
    w = WorkOS(
        gateway,
        s["LGM_WORKOS_CONNECTION_ID"],
        s["LGM_WORKOS_ORG_ID"],
        s.get("LGM_WORKOS_CLIENT_ID"),
    )
    receipt = {
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "via": "fly-custom-api-connector",
    }
    versions = w.create_schemas()
    receipt["schemas"] = {
        a: {"status": code, "version": v}
        for (a, v), code in zip(versions.items(), statuses)
    }
    run = "live-receipt-" + time.strftime("%Y%m%d%H%M%S")
    emitted = []
    for action, target in AUDIT_SCHEMAS.items():
        actor = {"id": "lgm-controller", "type": "agent", "name": "Last Good Machine"}
        e = w.emit(
            action,
            actor,
            [{"id": f"{run}-{target}", "type": target}],
            {"run_id": run, "detail": "live receipt test event"},
        )
        emitted.append(
            {"action": action, "status": statuses[-1], "occurred_at": e["occurred_at"]}
        )
    # Same idempotency key again: WorkOS must return the original response, not a duplicate.
    first = next(e for e in emitted if e["action"] == "repair.proposed")
    w.emit(
        "repair.proposed",
        {"id": "lgm-controller", "type": "agent", "name": "Last Good Machine"},
        [{"id": f"{run}-repair", "type": "repair"}],
        {"run_id": run, "detail": "live receipt test event"},
        occurred_at=first["occurred_at"],
    )
    receipt["events"] = emitted
    receipt["idempotent_retry"] = {
        "action": "repair.proposed",
        "status": statuses[-1],
        "note": "re-sent with the same Idempotency-Key and body; the export must still hold 1 row",
    }
    export = w.export(days=1, wait=60)
    receipt["export"] = {
        "state": export["state"],
        "create_status": statuses[len(AUDIT_SCHEMAS) * 2 + 1],
        "poll_statuses": sorted(set(statuses[len(AUDIT_SCHEMAS) * 2 + 2 :])),
    }
    if export.get("url"):
        # The CSV URL is a short-lived signed link with no credential; fetch it, keep only counts.
        with urllib.request.urlopen(export["url"], timeout=30) as r:
            rows = list(csv.DictReader(io.StringIO(r.read().decode("utf-8"))))
        mine = [row for row in rows if run in json.dumps(row)]
        receipt["export"].update(
            rows_total=len(rows),
            rows_from_this_receipt=len(mine),
            actions_found={
                a: sum(1 for row in mine if row.get("action") == a)
                for a in AUDIT_SCHEMAS
            },
            columns=sorted(rows[0].keys()) if rows else [],
        )
    receipt["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main(*sys.argv[1:])
