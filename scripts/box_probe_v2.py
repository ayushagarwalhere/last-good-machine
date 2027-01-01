# Runs on the controller: Box T0, 7 probe calls, no retries. 2xx = usable, 403 = dead.
import json, time, urllib.parse
from pathlib import Path
from lgm.platform_gate import load_settings
from lgm.app import Application

app = Application(Path("/tmp/lgmprobe"), load_settings(Path("/home/sprite/lgm-controller.env")))
b = app.authority
root = b.folder
items = b.items(root, fields="id,name,type")
scratch = next(e for e in items if e["name"] == "scratch - comment here.txt")["id"]
out = []


def ist():
    return time.strftime("%H:%M:%S", time.gmtime(time.time() + 19800))


def call(label, method, path, payload=None, headers=None):
    row = {"call": label, "method": method, "path": path.replace(root, "<root>").replace(scratch, "<scratch>"), "at_ist": ist()}
    try:
        h = dict(headers or {})
        body = None
        if payload is not None:
            h["Content-Type"] = "application/json"
            body = json.dumps(payload).encode()
        r = b.gateway.request("box", b.connection, method, path, body, h)
        row["status"] = r["status"]
        row["content_type"] = r.get("content_type")
        row["bytes"] = len(r["body"])
        row["body_600"] = r["body"][:600].decode("utf-8", "replace") if "json" in (r.get("content_type") or "") else "<binary>"
        return r
    except Exception as e:
        row["status"] = getattr(e, "args", [None, None])[1] if len(getattr(e, "args", [])) > 1 else None
        row["error"] = str(e)[:200]
        row["detail_600"] = str(getattr(e, "detail", ""))[:600]
    finally:
        out.append(row)


q = lambda d: "?" + urllib.parse.urlencode(d)
call("search_comments", "GET", "/2.0/search" + q({"query": '"release guard"', "content_types": "comments", "ancestor_folder_ids": root, "type": "file", "fields": "id,name,modified_at"}))
t = call("search_trash", "GET", "/2.0/search" + q({"query": "guard", "trash_content": "trashed_only", "ancestor_folder_ids": root, "fields": "id,name,trashed_at,modified_by"}))
trashed = None
try:
    trashed = (json.loads(t["body"]).get("entries") or [{}])[0].get("id") if t else None
except Exception:
    pass
call("file_trash", "GET", f"/2.0/files/{trashed or scratch}/trash?fields=trashed_at,modified_by")
out[-1]["note"] = "trashed file from search" if trashed else "no trashed hit; asked for the live scratch file (expect 404)"
call("thumbnail", "GET", f"/2.0/files/{scratch}/thumbnail.png?min_height=160")
call("representations", "GET", f"/2.0/files/{scratch}?fields=representations", headers={"x-rep-hints": "[png?dimensions=1024x1024]"})
call("users_me", "GET", "/2.0/users/me?fields=id,type")
call("copy", "POST", f"/2.0/files/{scratch}/copy", {"parent": {"id": root}, "name": "scratch - copy probe.txt"})
Path("/tmp/boxprobe.json").write_text(json.dumps(out, indent=1))
print(json.dumps([{k: r.get(k) for k in ("call", "status", "error")} for r in out]))
