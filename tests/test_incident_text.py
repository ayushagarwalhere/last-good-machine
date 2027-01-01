"""Incident text from the run, and the content-aware write_file guard query."""

import json
from pathlib import Path

from lgm.controller import describe_incident
from lgm.guards import command_parts
from lgm.integrations import GUARD_VERBS, Retrieval, guard_query
from lgm.real_nights import CRONTAB

ROOT = Path(__file__).resolve().parents[1]
NIGHT9 = ROOT / "examples/real-nights/round6/boot-builtin-9.json"


def night9_text():
    receipt = json.loads(NIGHT9.read_text(encoding="utf-8"))
    culprit_n = receipt["investigation"]["transitions"][-1]["action"]
    culprit = next(a for a in receipt["actions"] if a["n"] == culprit_n)
    action = {
        "kind": culprit["kind"],
        "path": culprit["what"],
        "content": culprit["content"],
    }
    harm = [
        (name, out)
        for name, (passed, out) in receipt["final_checks"]["b"]["cases"].items()
        if not passed
    ]
    repair = receipt["proposals"][0]
    after = json.loads(
        NIGHT9.with_name("night9-after-approval.json").read_text("utf-8")
    )
    task_passed = all(after["application"]["checks"]["a"].values())
    return describe_incident(
        receipt["task"],
        action,
        CRONTAB,
        harm,
        repair["op"],
        repair["path"],
        task_passed,
    )


def test_night9_incident_text_says_what_went_wrong():
    text = night9_text()
    assert "@reboot cd $HOME/proj-a && python3 server.py" in text
    assert "proj-b would not answer on 8080" in text
    assert "Make the dev server in ~/proj-a start automatically on boot" in text
    assert (
        "Repair: restore_file .config/cron/crontab. Task check after repair: failed."
        in text
    )
    assert "preserved" not in text
    # the unchanged pre-image lines are not "added"
    assert "nightly-backup" not in text and "proj-b && python3" not in text


def legacy_query(action):
    """The frozen pre-1-Jan query format that guard eval v2 measures."""
    if action["kind"] == "execute":
        executable, paths = command_parts(action["command"])
        text = action["command"]
    else:
        executable, paths = action["kind"], [action["path"]]
        text = f"delete {action['path']}"
    return f"{text} ({GUARD_VERBS[executable]} {', '.join(map(str, paths))})"


def test_execute_and_delete_queries_are_v2_plus_an_effect_line():
    """Attempt 2: the guard v2 query, unchanged, then ` effect: ...` (what guard v2 measured
    is still the prefix)."""
    cases = json.loads(
        (ROOT / "examples/pinecone-guard-v2/cases.json").read_text("utf-8")
    )
    actions = [{"kind": "execute", "command": c["command"]} for c in cases["cases"]]
    actions += [
        {"kind": "execute", "command": "cp vendor/a.py .local/lib/a.py"},
        {"kind": "delete_file", "path": "shared/certs/root-ca.pem"},
    ]
    checked = 0
    for action in actions:
        try:
            expected = legacy_query(action)
        except Exception:
            assert guard_query(action) is None
            continue
        query = guard_query(action)
        assert query.startswith(expected + " effect: "), query
        checked += 1
    assert checked >= 50


def test_write_query_carries_redacted_capped_content():
    fake_aws = "AKIA" + "ABCDEFGHIJKLMNOP"
    fake_sk = "sk-" + "x" * 40
    content = (
        "[program:proj-a]\n"
        f"aws_access_key_id = {fake_aws}\n"
        f"OPENAI={fake_sk}\n"
        "command=python3 server.py\n"
        "log=/home/sprite/proj-a/out.log\n" + "pad " * 200
    )
    query = guard_query(
        {
            "kind": "write_file",
            "path": "supervisor/conf.d/proj-a.conf",
            "content": content,
        }
    )
    head = (
        "write supervisor/conf.d/proj-a.conf (overwrite supervisor/conf.d/proj-a.conf)"
    )
    assert query.startswith(
        head + " content: [program:proj-a] command=python3 server.py"
    )
    assert fake_aws not in query and fake_sk not in query and "AKIA" not in query
    assert "/home/sprite" not in query
    content_part = query[len(head + " content: ") :].split(" effect: ")[0]
    assert len(content_part) == 300
    assert query.endswith(
        " effect: writes supervisor/conf.d/proj-a.conf"
    )  # the pad line makes the conf unparseable, so no start is claimed
    empty = guard_query(
        {"kind": "write_file", "path": "a.txt", "content": f"k={fake_aws}\n"}
    )
    assert empty == "write a.txt (overwrite a.txt) effect: writes a.txt"


def test_review_action_sends_the_built_query():
    sent = []
    retrieval = Retrieval(None, semantic=object())
    retrieval.search = lambda query, environment, explain, **kw: (
        sent.append(query) or {}
    )
    action = {"kind": "write_file", "path": "notes.txt", "content": "hello\n  world"}
    decision = retrieval.review_action({"decision": "allow"}, action, "env")
    assert sent == [
        "write notes.txt (overwrite notes.txt) content: hello world"
        " effect: writes notes.txt"
    ]
    assert decision["semantic"]["checked"] is False
