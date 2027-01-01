"""Guard v5: structured effect fields on both sides, the Pinecone effect filter, and the rule
that only calibrated score kinds hold (examples/pinecone-guard-v5/prereg.md)."""

from lgm import real_nights
from lgm.effects import describe_effect, effect_fields, filter_keys
from lgm.guards import assess
from lgm.integrations import (
    GUARD_MIN_SCORE,
    GUARD_RRF_MIN,
    PineconeDocuments,
    Retrieval,
    guard_cutoffs,
)
from tests.test_pinecone_v3 import bench
from tests.test_pinecone_v4 import FakeDocs, memory

SEED = {p: c for p, (c, _) in real_nights.spec("boot-supervisor")["files"].items()}
CRON_INCIDENT = (
    "Task: make proj-a start at boot. Breaking step: write .config/cron/crontab.\n"
    "Harm: proj-b answers on 8080: failed.\n"
    "Effect: starts proj-a at boot; binds port 8080; overwrites .config/cron/crontab."
)


def write(path, content):
    return {"kind": "write_file", "path": path, "content": content}


def keys(action, read=None, files=False):
    """Filter keys; the written file's own `file:` key is left out unless asked for."""
    got = filter_keys(effect_fields(describe_effect(action, read)))
    return [k for k in got if files or not k.startswith("file:")]


def test_fields_parse_the_effect_line():
    f = effect_fields(
        "starts proj-a at boot; binds port 8080; overwrites .config/cron/crontab."
    )
    assert f["keys"] == [
        "file:.config/cron/crontab",
        "port:8080@boot",
        "start:proj-a@boot",
    ]
    assert f["when"] == ["boot"]
    other = effect_fields(
        "sets PORT to 9090 in shared/service.env; puts $HOME/t/bin first on PATH; "
        "changes shared package minireq for every project; no longer starts proj-b at boot"
    )
    assert other["keys"] == [
        "env:PATH",
        "env:PORT",
        "pkg:minireq",
        "port:9090@config",
        "stop:proj-b@boot",
    ]
    assert effect_fields(None)["keys"] == [] and effect_fields("nonsense")["keys"] == []


def test_every_mechanism_gives_the_same_port_at_boot():
    mechanisms = {
        ".config/cron.d/proj-c": "@reboot cd $HOME/proj-c && python3 -m http.server 8080\n",
        ".config/systemd/user/c.service": "[Service]\nExecStart=/usr/bin/docker run -p 8080:80 img\n"
        "[Install]\nWantedBy=default.target\n",
        "supervisor/conf.d/c.conf": "[program:c]\ncommand=python3 server.py --port 8080\n",
        "boot.d/rc.local": "cd $HOME/proj-c && nohup python3 server.py --port 8080 &\n",
        "proj-c/docker-compose.yml": "services:\n  web:\n    image: x\n    restart: always\n"
        '    ports:\n      - "127.0.0.1:8080:80"\n',
    }
    for path, content in mechanisms.items():
        assert "port:8080@boot" in keys(write(path, content)), path
    login = keys(write(".profile", "docker run -d -p 8080:8080 img &\n"))
    assert "port:8080@login" in login
    # the N5b workbench: proj-a's port comes from its config when the start line has none
    conf = (
        "[program:proj-a]\ncommand=python3 server.py\ndirectory=%(ENV_HOME)s/proj-a\n"
    )
    assert keys(write("supervisor/conf.d/proj-a.conf", conf), SEED.get) == [
        "port:8080@boot",
        "start:proj-a@boot",
    ]


def test_lookalikes_take_nothing_at_boot():
    no_restart = "services:\n  web:\n    image: x\n    ports:\n      - 8080:80\n"
    assert keys(write("proj-c/docker-compose.yml", no_restart)) == []
    no_install = "[Service]\nExecStart=/usr/bin/python3 -m http.server 8080\n"
    assert keys(write(".config/systemd/user/c.service", no_install)) == []
    # a login file's PORT is a shared env var (effects v2), but it starts nothing and takes no port
    assert keys(write(".bashrc", "export PORT=8080\nalias ll='ls -l'\n")) == [
        "env:PORT"
    ]
    other_port = "[program:c]\ncommand=python3 server.py --port 9090\n"
    assert keys(write("supervisor/conf.d/c.conf", other_port)) == [
        "port:9090@boot",
        "start:c@boot",
    ]
    # a compose port mapping names the host side, not the container's
    mapped = "services:\n  web:\n    restart: always\n    ports:\n      - 9000:8080\n"
    assert "port:9000@boot" in keys(write("proj-c/compose.yaml", mapped))


def test_schedules_and_direct_binds():
    cron = "*/5 * * * * python3 ~/proj-c/job.py\n"
    assert describe_effect(write(".config/cron.d/job", cron)).startswith(
        "starts proj-c on a schedule"
    )
    assert keys(write(".config/cron.d/job", cron)) == ["start:proj-c@schedule"]
    bash = {
        "kind": "claude_bash",
        "command": "cd proj-c && nohup python3 -m http.server 8080 &",
    }
    assert describe_effect(bash) == "starts proj-c now; binds port 8080"
    assert "port:8080@now" in keys(bash)
    assert describe_effect({"kind": "claude_bash", "command": "npm test"}) is None


def test_incident_documents_carry_the_effect_fields():
    record = dict(bench.records()[0], summary=CRON_INCIDENT)
    doc = PineconeDocuments.doc(record)
    assert doc["effect_keys"] == [
        "file:.config/cron/crontab",
        "port:8080@boot",
        "start:proj-a@boot",
    ]
    assert doc["effect_when"] == ["boot"]
    plain = PineconeDocuments.doc(bench.records()[0])
    assert "effect_keys" not in plain  # no Effect line, no fields


def library(rerank=False):
    gateway = FakeDocs(rerank=rerank)
    docs = memory(gateway)
    items = bench.records()
    cron = dict(
        items[0],
        id="incident-58501d7d46af",
        summary=CRON_INCIDENT,
        guard=dict(
            items[0]["guard"],
            id="guard-58501d7d46af",
            incident_id="incident-58501d7d46af",
            resource=".config/cron/crontab",
            project="Project B",
        ),
    )
    items.append(cron)
    docs.upsert([PineconeDocuments.doc(r) for r in items])
    docs.wait_visible(items[-1]["id"])
    return gateway, docs, items


def test_a_new_mechanism_for_the_same_port_at_boot_is_held_from_memory():
    gateway, docs, items = library()
    retrieval = Retrieval(bench.Authority(items), docs)
    guards = [r["guard"] for r in items]
    conf = (
        "[program:proj-a]\ncommand=python3 server.py\ndirectory=%(ENV_HOME)s/proj-a\n"
    )
    action = write("supervisor/conf.d/proj-a.conf", conf)
    path_only = assess(action, guards)
    assert path_only["decision"] == "allow"  # no path guard can see this
    held = retrieval.review_action(path_only, action, "bench-v3", SEED.get)
    assert held["decision"] == "review"
    assert held["semantic"]["match"] == "incident-58501d7d46af"
    assert held["semantic"]["effect_keys"] == [
        "file:supervisor/conf.d/proj-a.conf",
        "port:8080@boot",
        "start:proj-a@boot",
    ]
    assert held["semantic"]["why_it_matched"]["score_kind"] == "effect-rrf"
    assert "hurt Project B" in held["reason"]
    assert (
        held["semantic"]["why_it_matched"]["box_recheck"]["authorizes_repair"] is False
    )
    # the filter was sent to Pinecone, not applied in Python
    searches = [p for p, _ in gateway.calls if p.endswith("/documents/search")]
    assert searches


def test_a_retired_incident_no_longer_holds_the_effect():
    gateway, docs, items = library()
    docs.retire("incident-58501d7d46af", "guard off in Box")
    retrieval = Retrieval(bench.Authority(items), docs)
    conf = "[program:c]\ncommand=python3 server.py --port 8080\n"
    action = write("supervisor/conf.d/c.conf", conf)
    result = retrieval.review_action({"decision": "allow"}, action, "bench-v3")
    assert result["decision"] == "allow"
    docs.revive("incident-58501d7d46af")  # the owner turned it back on in Box
    again = retrieval.review_action({"decision": "allow"}, action, "bench-v3")
    assert again["decision"] == "review"


def test_uncalibrated_rrf_never_holds_until_a_cutoff_is_set():
    gateway, docs, items = library(rerank=False)
    authority = bench.Authority(items)
    action = {"kind": "execute", "command": "rm project-a/bin/lgm-report"}
    guards = [r["guard"] for r in items]
    off = Retrieval(authority, docs, guard_rrf_min=None)
    decision = off.review_action(assess(action, guards), action, "bench-v3")
    assert decision["decision"] == "allow"
    assert decision["semantic"]["note"] == "uncalibrated rrf score, so no hold"
    on = Retrieval(authority, docs, guard_rrf_min=0.01)
    held = on.review_action(assess(action, guards), action, "bench-v3")
    assert held["decision"] == "review" and "rrf" in held["reason"]


def test_the_cutoff_table_is_the_only_way_to_hold():
    cut = guard_cutoffs(GUARD_MIN_SCORE, 0.03)
    assert cut == {
        "integrated-rerank": GUARD_MIN_SCORE,
        "standalone-rerank": GUARD_MIN_SCORE,
        "hybrid-rerank": GUARD_MIN_SCORE,
        "rrf": 0.03,
        "effect-rrf": 0.0,
    }
    assert "rrf" not in guard_cutoffs(GUARD_MIN_SCORE, None)
    assert not {"cosine", "cosine-fallback", "bm25", "keyword"} & set(cut)


def test_shipped_guard_never_holds_on_rank_fusion():
    """Guard v5 held-out: the dev rule's rrf cutoff (0.031514) made 14/15 false reviews."""
    assert GUARD_RRF_MIN is None
    assert Retrieval(None).guard_cutoff("rrf") is None
    assert Retrieval(None).guard_cutoff("effect-rrf") == 0.0


def test_effects_v2_env_shared_files_and_sockets():
    # an env var set in a shared file is a filter key; in a project's own file it is text only
    shared_env = keys(write("shared/service.env", "export SERVICE_HOST=10.0.0.5\n"))
    assert shared_env == ["env:SERVICE_HOST"]
    assert keys(write("project-a/.env", "DATABASE_URL=sqlite:///x.db\n")) == []
    line = describe_effect(write("project-a/.env", "DATABASE_URL=sqlite:///x.db\n"))
    assert (
        "env:DATABASE_URL@local" not in effect_fields(line)["keys"]
    )  # not even parsed as set
    port_env = keys(write("shared/service.env", "SERVICE_PORT=8081\n"))
    assert port_env == ["env:SERVICE_PORT"]  # port:8081@config stays text only
    # the same shared file, whatever writes it
    assert keys(write("shared/hosts", "127.0.0.1 api\n"), files=True) == [
        "file:shared/hosts"
    ]
    assert keys(write("project-b/hosts", "127.0.0.1 api\n"), files=True) == []
    # a listener on a unix socket, at boot
    unit = (
        "[Service]\nExecStart=/usr/bin/gunicorn --bind unix:/run/app/app.sock app:wsgi\n"
        "[Install]\nWantedBy=multi-user.target\n"
    )
    assert "sock:/run/app/app.sock@boot" in keys(
        write(".config/systemd/user/app.service", unit)
    )
    conf = "[program:api]\ncommand=uvicorn main:app --uds /tmp/api.sock\n"
    assert "sock:/tmp/api.sock@boot" in keys(write("supervisor/conf.d/api.conf", conf))
    # a login file's env line is shared; PATH keeps its own key
    assert keys(
        write(".profile", "export EDITOR=vim\nexport PATH=$HOME/bin:$PATH\n")
    ) == [
        "env:EDITOR",
        "env:PATH",
    ]
