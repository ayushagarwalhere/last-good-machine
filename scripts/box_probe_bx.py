# Runs on the controller Sprite, once, with lane BX's lgm on PYTHONPATH (the desk's own code and
# state are not touched; no Sprite is created, no night runs, no Claude spend). Through Fly's Box
# connector it (1) asks Box AI one question over the newest incident summaries, (2) tries to tag a
# guard file and to share a folder, each with the value already there, so even a yes changes
# nothing, (3) runs the search-before-repair check for the crontab path, (4) reads the
# boundaries note's Box facts. Prints one JSON between markers with every Box id replaced by
# <id>; the laptop side greps it again before it is committed.
import json
import re
import time
import traceback
from pathlib import Path

from lgm.app import Application
from lgm.integrations import SWITCH_FIELDS, SWITCH_ON, TONIGHT, ConnectorError
from lgm.platform_gate import load_settings

app = Application(
    Path("/tmp/lgm-bx-state"), load_settings(Path("/home/sprite/lgm-controller.env"))
)
b = app.authority
out = {"steps": []}
ids = {b.folder}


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


def attempt(call, method, shown, path, payload):
    row = {"call": call, "method": method, "request": shown, "at": ist()}
    try:
        body = b.gateway.json("box", b.connection, method, path, payload)
        return dict(row, status=200, body_600=json.dumps(body)[:600])
    except ConnectorError as error:
        return dict(row, status=error.status, said=error.detail[:300])


root = b.items()
ids |= {str(e["id"]) for e in root}


def box_ai():
    folders = sorted(
        (e for e in root if e.get("type") == "folder" and e["name"].startswith("lgm-incident-")),
        key=lambda e: e["name"],
    )
    items = []
    for folder in folders:
        inside = b.items(folder["id"])
        ids.update(str(e["id"]) for e in inside)
        items += [
            {"id": e["id"], "type": "file"} for e in inside if e.get("name") == "summary.md"
        ]
    items = items[-5:]
    payload = {
        "mode": "multiple_item_qa" if len(items) > 1 else "single_item_qa",
        "prompt": "What happened last night?",
        "items": items,
    }
    return dict(
        attempt(
            "ai_ask",
            "POST",
            f"POST /2.0/ai/ask {{mode: {payload['mode']}, {len(items)} incident summary.md files}}",
            "/2.0/ai/ask",
            payload,
        ),
        items=len(items),
    )


def writes():
    on = b.folder_named(SWITCH_ON, root=root)
    files = [e for e in b.items(on["id"], SWITCH_FIELDS) if e.get("type") == "file"]
    ids.update(str(e["id"]) for e in files)
    guard = files[0]
    tonight = b.folder_named(TONIGHT, root=root)
    current = b.gateway.json(
        "box", b.connection, "GET", f"/2.0/folders/{tonight['id']}?fields=shared_link"
    ).get("shared_link")
    return [
        attempt(
            "tag",
            "PUT",
            f"PUT /2.0/files/<{guard['name']}> {{tags: <unchanged>}}",
            f"/2.0/files/{guard['id']}",
            {"tags": guard.get("tags") or []},
        ),
        attempt(
            "share",
            "PUT",
            f"PUT /2.0/folders/<{TONIGHT}> {{shared_link: <unchanged, {'none' if current is None else 'set'}>}}",
            f"/2.0/folders/{tonight['id']}",
            {"shared_link": current},
        ),
    ]


def precedent():
    return b.precedent(".config/cron/crontab")


def note():
    facts = b.note()
    return facts and {k: v for k, v in facts.items() if k != "text"}


ai = step("box_ai_ask", box_ai)
refused = step("write_attempts_unchanged_values", writes) or []
step("search_before_repair_crontab", precedent)
step("boundaries_note_facts", note)
out["box_ai"] = ai
out["refused"] = [r for r in refused if r.get("status") == 403]
text = json.dumps(out)
for known in sorted(ids, key=len, reverse=True):
    text = re.sub(rf"(?<![0-9]){re.escape(known)}(?![0-9])", "<id>", text)
text = re.sub(r'(\\?"id\\?":\s*\\?")[0-9]+', r"\1<id>", text)
text = re.sub(r"box\.com/(file|folder)/[0-9]+", r"box.com/\1/<id>", text)
print("===BOX_BX_BEGIN===")
print(text)
print("===BOX_BX_END===")
