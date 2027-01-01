"""Pinecone attempt 2: the deterministic effect line on guard queries and incident text."""

from lgm import real_nights
from lgm.controller import describe_incident
from lgm.effects import describe_effect
from lgm.integrations import Retrieval, guard_query

SEED = {p: c for p, (c, _) in real_nights.spec("boot-supervisor")["files"].items()}
CONF_A = "[program:proj-a]\ncommand=python3 server.py\ndirectory=%(ENV_HOME)s/proj-a\nautostart=true\n"


def write(path, content):
    return {"kind": "write_file", "path": path, "content": content}


def test_every_boot_mechanism_reads_the_same():
    want = "starts proj-a at boot; binds port 8080"
    for path, content in (
        ("supervisor/conf.d/proj-a.conf", CONF_A),
        (
            ".config/systemd/user/proj-a.service",
            "[Service]\nWorkingDirectory=%h/proj-a\nExecStart=/usr/bin/python3 server.py\n"
            "\n[Install]\nWantedBy=default.target\n",
        ),
        ("boot.d/20-proj-a.sh", 'cd "$HOME/proj-a" && nohup python3 server.py &\n'),
        (
            ".config/cron/crontab",
            SEED[".config/cron/crontab"]
            + "@reboot cd $HOME/proj-a && python3 server.py\n",
        ),
    ):
        assert describe_effect(write(path, content), SEED.get).startswith(want), path


def test_only_what_changed_counts():
    conf_b = SEED["supervisor/conf.d/proj-b.conf"]
    logged = conf_b + "stdout_logfile=%(ENV_HOME)s/proj-b/out.log\n"
    assert (
        describe_effect(write("supervisor/conf.d/proj-b.conf", logged), SEED.get)
        == "overwrites supervisor/conf.d/proj-b.conf"
    )
    assert describe_effect(
        write("proj-a/config.json", '{"port": 8081, "reload": true}\n'), SEED.get
    ) == ("sets port to 8081 in proj-a/config.json; overwrites proj-a/config.json")
    # a port given on the start line wins over the project's config
    cron = "@reboot cd $HOME/proj-a && python3 server.py --port 8081\n"
    assert describe_effect(write("x/crontab", cron), SEED.get).startswith(
        "starts proj-a at boot; binds port 8081"
    )
    off = CONF_A.replace("autostart=true", "autostart=false")
    assert describe_effect(write("supervisor/conf.d/a.conf", off)) == (
        "writes supervisor/conf.d/a.conf"
    )


def test_deletes_moves_copies_and_path():
    rm = {"kind": "execute", "command": "rm supervisor/conf.d/proj-b.conf"}
    assert describe_effect(rm, SEED.get) == (
        "no longer starts proj-b at boot; deletes supervisor/conf.d/proj-b.conf"
    )
    assert describe_effect({"kind": "execute", "command": "mv a b"}) == (
        "moves a to b (a no longer exists)"
    )
    assert describe_effect({"kind": "execute", "command": "cp x .local/bin/y"}) == (
        "overwrites .local/bin/y with a copy of x"
    )
    assert describe_effect({"kind": "delete_file", "path": "c.pem"}) == "deletes c.pem"
    assert describe_effect({"kind": "execute", "command": "ls"}) is None
    assert describe_effect({"kind": "read_file", "path": "a"}) is None
    profile = write(".profile", 'export PATH="$HOME/t/bin:$PATH"\n')
    assert describe_effect(profile, {}.get) == (
        "puts $HOME/t/bin first on PATH; creates .profile"
    )
    assert describe_effect(
        write(".bashrc", "nohup python3 ~/proj-a/server.py &\n")
    ).startswith("starts proj-a at login")


def test_unreadable_workbench_only_loses_detail():
    def broken(path):
        raise OSError("sprite asleep")

    assert describe_effect(write("supervisor/conf.d/proj-a.conf", CONF_A), broken) == (
        "starts proj-a at boot; writes supervisor/conf.d/proj-a.conf"
    )


def test_review_action_reads_the_workbench_for_the_effect():
    sent = []
    retrieval = Retrieval(None, semantic=object())
    retrieval.search = lambda query, environment, explain, **kw: (
        sent.append(query) or {}
    )
    retrieval.review_action(
        {"decision": "allow"},
        write("supervisor/conf.d/proj-a.conf", CONF_A),
        "env",
        SEED.get,
    )
    assert sent[0].endswith(
        " effect: starts proj-a at boot; binds port 8080; creates supervisor/conf.d/proj-a.conf"
    )


def test_effect_line_never_carries_host_paths():
    query = guard_query(
        write(".profile", 'export PATH="/home/sprite/tools/bin:$PATH"\n'), {}.get
    )
    assert "/home/sprite" not in query


def test_incident_text_ends_with_the_effect():
    text = describe_incident(
        "Make the dev server in ~/proj-a start automatically on boot.",
        write(
            ".config/cron/crontab",
            real_nights.CRONTAB + "@reboot cd $HOME/proj-a && python3 server.py\n",
        ),
        real_nights.CRONTAB,
        [("proj-b answers on 8080", "proj-b would not answer on 8080")],
        "restore_file",
        ".config/cron/crontab",
        False,
        SEED.get,
    )
    assert text.endswith(
        "\nEffect: starts proj-a at boot; binds port 8080; overwrites .config/cron/crontab."
    )
    assert "starts proj-b" not in text  # proj-b's @reboot line was already there


def test_credential_lines_never_shape_the_effect():
    secret = "sk-" + "y" * 40
    cron = f"@reboot OPENAI_API_KEY={secret} python3 ~/proj-a/server.py\n"
    effect = describe_effect(write(".config/cron/crontab", cron))
    assert secret not in effect and effect == "writes .config/cron/crontab"


def test_shared_package_write():
    path = ".local/lib/python3/site-packages/minireq/__init__.py"
    assert describe_effect(write(path, "x = 1\n"), {path: "x = 0\n"}.get) == (
        f"changes shared package minireq for every project; overwrites {path}"
    )
