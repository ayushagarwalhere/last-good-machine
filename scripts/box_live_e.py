# Runs on the controller Sprite, once, with this branch's lgm on PYTHONPATH (the desk's own
# code and state are not touched). Box lane E live receipts: sha1 checks, scoped search, the
# tonight inbox, the evidence pack, and the refusal card on the real guard file. No Sprite is
# created and no night runs. Prints one JSON between markers; the laptop side redacts IDs.
import json
import time
import traceback
import urllib.parse
from pathlib import Path

from lgm.app import Application
from lgm.integrations import (
    BOUNDARIES_NOTE,
    SWITCH_ON,
    TASK_FILE,
    TONIGHT,
    tonight_answer_text,
)
from lgm.platform_gate import load_settings

app = Application(
    Path("/tmp/lgm-e-state"), load_settings(Path("/home/sprite/lgm-controller.env"))
)
b = app.authority
out = {"steps": []}


def ist():
    return time.strftime("%d %b %Y %H:%M:%S IST", time.gmtime(time.time() + 19800))


def step(name, fn):
    row = {"step": name, "at_ist": ist()}
    try:
        row["result"] = fn()
        row["ok"] = True
    except Exception as error:
        row["ok"] = False
        row["error"] = f"{type(error).__name__}: {str(error)[:300]}"
        row["trace_tail"] = traceback.format_exc().splitlines()[-3:]
    out["steps"].append(row)
    return row.get("result")


root = b.items()


def sha1_checks():
    rows = []
    trusted = [
        e
        for e in root
        if e.get("type") == "file"
        and (
            e["name"] == BOUNDARIES_NOTE
            or (e["name"].startswith("lgm-incident-") and e["name"].endswith(".json"))
        )
    ]
    for e in trusted:
        row = {"name": e["name"], "sha1_listed": bool(e.get("sha1"))}
        try:
            row["bytes"] = len(b.download(e))
            row["verified"] = True
        except Exception as error:
            row["verified"] = False
            row["error"] = str(error)[:200]
        rows.append(row)
    return rows


step("sha1_on_trusted_files", sha1_checks)


def search():
    rows = {}
    for q in ("guard", "crontab"):
        scoped = b.search(q)
        whole = b.gateway.json(  # once, for comparison only: what the connector allows
            "box",
            b.connection,
            "GET",
            "/2.0/search?"
            + urllib.parse.urlencode(
                {"query": q, "type": "file", "fields": "id", "limit": 1}
            ),
        )
        rows[q] = {
            "scoped_hits": len(scoped["hits"]),
            "scoped_names": sorted({h["name"] for h in scoped["hits"]})[:10],
            "whole_account_total_count": whole.get("total_count"),
        }
    return rows


step("scoped_full_text_search", search)

tonight = b.folder_named(TONIGHT, create=True)
existing = [
    e
    for e in b.items(tonight["id"], "id,name,etag,sha1,size")
    if e.get("name") == TASK_FILE
]
made_probe = False


def write_task():
    global made_probe
    if existing and any(e.get("size") for e in existing):
        return {"note": "an owner task.txt already exists with content; left as it is"}
    b.save_file(
        TASK_FILE,
        b"LGM lane E probe, 1 Jan 2027: no night runs from this text.\n",
        "text/plain",
        tonight["id"],
        existing[0] if existing else None,
    )
    made_probe = True
    return {
        "note": "probe task.txt written through the connector (the owner's Box account); not the owner's phone"
    }


step("tonight_write_probe_task", write_task)
step("tonight_check_peek", lambda: app.tonight_task())
step("tonight_check_claim", lambda: app.tonight_task(claim=True))
step("tonight_check_again_is_null", lambda: app.tonight_task())


def answer():
    run = {
        "id": "probe-no-night",
        "phase": "probe",
        "task_source": "Box file task.txt (lane E probe text, no night ran)",
    }
    text = tonight_answer_text(
        run,
        "No night ran. This file checks that the morning answer lands next to task.txt.",
    )
    name = "2027-01-01 answer (probe, no night).md"
    b.tonight_write(name, text.encode(), "text/markdown")
    back = next(
        e for e in b.items(tonight["id"], "id,name,etag,sha1") if e["name"] == name
    )
    return {
        "written": name,
        "read_back_sha1_verified": b.download(back) == text.encode(),
    }


step("tonight_answer_sibling", answer)

if made_probe:  # empty it again, so no later check ever treats the probe text as a task

    def blank():
        entry = next(
            e
            for e in b.items(tonight["id"], "id,name,etag,sha1")
            if e["name"] == TASK_FILE
        )
        b.save_file(TASK_FILE, b"", "text/plain", entry=entry)
        return {
            "task_txt": "emptied (empty files are ignored)",
            "peek": app.tonight_task(),
        }

    step("tonight_blank_probe_task", blank)

BEFORE = b"# m h dom mon dow command\n0 3 * * * /home/sprite/proj-a/bin/restart\n"
AFTER = (
    b"# m h dom mon dow command\n0 3 * * * /home/sprite/proj-a/bin/restart --graceful\n"
)


def evidence():
    result = b.evidence_pack(
        "probe-evidence",
        [{"path": ".config/cron/crontab", "before": BEFORE, "after": AFTER}],
    )
    folder = b.incident_folder("probe-evidence")
    back = {}
    for e in b.items(folder["id"]):
        if e.get("type") == "file":
            back[e["name"]] = len(b.download(e))
    return {"pack": result, "read_back_sha1_verified_bytes": back}


step("evidence_pack", evidence)


def refusal():
    on = b.folder_named(SWITCH_ON, root=root)
    names = sorted(e["name"] for e in b.items(on["id"]) if e.get("type") == "file")
    pick = "guard-incident-58501d7d46af.txt"
    name = pick if pick in names else names[0]
    card = b.refusal(name.removeprefix("guard-").removesuffix(".txt"))
    Path("/tmp/lgm-e-refusal.json").write_text(json.dumps(card))
    return dict(card, incident=name.removeprefix("guard-").removesuffix(".txt"))


step("refusal_card_real_guard_file", refusal)
print("===BOX_E_BEGIN===")
print(json.dumps(out))
print("===BOX_E_END===")
