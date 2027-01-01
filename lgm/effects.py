"""What an action does, as one short line built by code (no model), e.g.
"starts proj-a at boot; binds port 8080". Pinecone attempt 2 (2 Jan 2027) appends it to every
guard query and to every incident's text, so a repeat through another mechanism (supervisor
instead of crontab) shares meaning, not just path words."""

import configparser
import json
import re

from .common import LGMError
from .guards import command_parts

LOGIN_FILES = {
    ".profile",
    ".bash_profile",
    ".bash_login",
    ".bashrc",
    ".zshrc",
    ".zprofile",
}
BOOT_DIRS = ("boot.d/", "init.d/", "rc.d/", ".config/autostart/")
# A line that runs a long-lived program (what "starts X" means here).
RUNS = re.compile(
    r"\b(?:python3?|node|npm|npx|uvicorn|gunicorn|flask|nohup|java|php|ruby|rails|deno|bun)\b"
    r"|\bserver\.py\b|\bdocker\s+run\b|&\s*$"
)
CRON_LINE = re.compile(
    r"^\s*(?:@(?:hourly|daily|weekly|monthly|yearly|annually)|(?:\S+\s+){4}\S+)\s+\S"
)
COMPOSE_FILE = re.compile(r"(?:docker-)?compose[\w.-]*\.ya?ml")
RESTARTS = {"always", "unless-stopped", "on-failure"}
# Host side of a published port (docker -p / compose "8080:80", optional bind address).
PORT_MAP = re.compile(r"(?<![\d.])(?:\d{1,3}(?:\.\d{1,3}){3}:)?(\d{2,5}):\d{2,5}\b")
DIR_HINT = re.compile(
    r"(?:\bcd\s+|directory\s*=\s*|WorkingDirectory\s*=\s*)[\"']?([^\s\"'&;]+)"
)
SCRIPT_HINT = re.compile(r"([^\s\"'=]+)/[\w.-]+\.(?:py|js|sh)\b")
PORT_FLAG = re.compile(
    r"(?:--port[= ]|--listen[= ]|-p\s+|\bPORT=|http\.server\s+|:)(\d{2,5})\b"
)
PORT_SETTING = re.compile(r"(?i)\b(\w*port)\b[\"']?\s*[:=]\s*[\"']?(\d{2,5})\b")
SHARED_PKG = re.compile(r"(?:site-packages|dist-packages|node_modules)/([\w.-]+)")
PATH_LINE = re.compile(r"\bPATH\s*=\s*[\"']?([^\"'\s]*)")
# Effects v2 (dev-measured, examples/pinecone-effects-v2-dev/): env vars set in a shared file,
# shared config files, and a listener on a unix socket.
EFFECTS_VERSION = 2  # 1: port/start/pkg keys (guard v5); 2: + env, shared file, socket
ENV_ASSIGN = re.compile(
    r"^\s*(?:export\s+|Environment=[\"']?)?([A-Z][A-Z0-9_]*)=", re.M
)
ENV_FILES = re.compile(r"(?:^|/)(?:[\w.-]*\.env|\.env[\w.-]*|environment)$")
PROJECT_DIR = re.compile(r"(?:proj(?:ect)?-[\w.-]+)/")
SOCKET = re.compile(
    r"(?:\bunix:(?://)?|\bListenStream=|--socket[= ]|--bind[= ]unix:)(/?[\w./-]+)"
    r"|(?<![\w/.-])(/?[\w./-]+\.sock)\b"
)


def shared(path):
    """A file outside any one project folder (shared/, .config/, a login file): every project reads it."""
    return bool(path) and not PROJECT_DIR.match(path)


def project_of(text):
    """Last component of the folder a start line runs in ($HOME/proj-a -> proj-a)."""
    for pattern in (DIR_HINT, SCRIPT_HINT):
        for m in pattern.finditer(text):
            name = m.group(1).rstrip("/").rsplit("/", 1)[-1]
            if name and not re.fullmatch(r"[$%~].*|\.|\.\.|home|sprite", name):
                return name
    return None


def starts(path, content):
    """{(project or command, when)} that this file makes run at boot or at login."""
    if content is None:
        return set()
    name = path.rsplit("/", 1)[-1]
    found = set()

    def add(text, when):
        found.add((project_of(text) or " ".join(text.split())[:60], when, text))

    if COMPOSE_FILE.fullmatch(name):
        folder = path.rsplit("/", 1)[0].rsplit("/", 1)[-1] if "/" in path else None
        for service, text in compose_services(content):
            found.add((folder or service, "boot", text))
    elif name == "crontab" or "/cron" in "/" + path:
        for line in content.splitlines():
            if line.strip().startswith("@reboot"):
                add(line, "boot")
            elif CRON_LINE.match(line) and not line.lstrip().startswith("#"):
                add(line, "schedule")
    elif "[program:" in content:
        parser = configparser.RawConfigParser(strict=False)
        try:
            parser.read_string(content)
        except configparser.Error:
            return found
        for section in parser.sections():
            prog = parser[section]
            if section.startswith("program:") and prog.get(
                "autostart", "true"
            ).strip().lower() not in {"false", "no", "0"}:
                where = prog.get("directory", "").strip()
                text = (f"directory={where} " if where else "") + prog.get(
                    "command", ""
                )
                found.add(
                    (project_of(text) or section[8:], "boot", text + f" [{section}]")
                )
    elif re.search(r"^\s*WantedBy\s*=", content, re.M):
        text = " ".join(
            re.findall(
                r"(?m)^\s*((?:WorkingDirectory|ExecStart|Environment)\s*=.*)$", content
            )
        )
        found.add((project_of(text) or name.split(".")[0], "boot", text or content))
    elif any("/" + d in "/" + path for d in BOOT_DIRS):
        for line in content.splitlines():
            if RUNS.search(line) and not line.lstrip().startswith("#"):
                add(line, "boot")
    elif name in LOGIN_FILES or name == "rc.local":
        for line in content.splitlines():
            if RUNS.search(line) and not line.lstrip().startswith("#"):
                add(line, "boot" if name == "rc.local" else "login")
    return found


def compose_services(content):
    """(service, "ports H:C ...") for each compose service with a restart policy, which Docker
    starts again at boot. Line-based: services are the first indented keys under `services:`."""
    out, service, indent, policy, ports, inside = [], None, None, None, [], False

    def close():
        if service and policy in RESTARTS:
            out.append((service, "ports " + " ".join(ports) if ports else service))

    for line in content.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        depth = len(line) - len(line.lstrip())
        if depth == 0:
            close()
            service, inside = None, line.startswith("services:")
            continue
        if not inside:
            continue
        key = line.strip()
        if indent is None or depth <= indent:
            close()
            indent, service, policy, ports = depth, key.rstrip(":"), None, []
            continue
        m = re.match(r"(?:restart|condition)\s*:\s*[\"']?([\w-]+)", key)
        if m and policy not in RESTARTS:
            policy = m.group(1)
        m = PORT_MAP.search(key) if key.startswith("-") else None
        if m:
            ports.append(m.group(0))
    close()
    return out


def host_port(text):
    """The host port a start line takes: a published mapping first, then a port flag."""
    m = PORT_MAP.search(text) or PORT_FLAG.search(text)
    return m.group(1) if m else None


def settings(path, content):
    """Port settings and PATH lines a file holds, as effect clauses."""
    if content is None:
        return set()
    out = set()
    for key, port in PORT_SETTING.findall(content):
        out.add(f"sets {key} to {port} in {path}")
    name = path.rsplit("/", 1)[-1]
    if shared(path) and (
        ENV_FILES.search(path) or name in LOGIN_FILES or path.endswith(".service")
    ):
        for key in ENV_ASSIGN.findall(content):
            if key != "PATH" and not key.lower().endswith("port"):
                out.add(f"sets {key} in {path}")
    for line in content.splitlines():
        m = PATH_LINE.search(line)
        if m and not line.lstrip().startswith("#"):
            first = m.group(1).split(":")[0]
            out.add(
                f"puts {first} first on PATH"
                if first and "PATH" not in first
                else "changes PATH"
            )
    return out


def project_port(project, read):
    for file in ("config.json", "service.json"):
        try:
            text = read(f"{project}/{file}") if read else None
            port = json.loads(text).get("port") if text else None
        except (ValueError, AttributeError, TypeError):
            port = None
        if port:
            return port
    return None


def at(when):
    return "on a schedule" if when == "schedule" else f"at {when}"


def start_clauses(new, old, read):
    clauses = []
    old_keys = {(p, w) for p, w, _ in old}
    new_keys = {(p, w) for p, w, _ in new}
    for project, when, text in sorted(new):
        if (project, when) in old_keys:
            continue
        clause = f"starts {project} {at(when)}"
        port = host_port(text.split("[program:")[0]) or project_port(project, read)
        sock = SOCKET.search(text)
        sock = sock and (sock.group(1) or sock.group(2))
        clauses.append(
            clause
            + (f"; binds port {port}" if port else "")
            + (f"; binds socket {sock}" if sock else "")
        )
    for project, when in sorted(old_keys - new_keys):
        clauses.append(f"no longer starts {project} {at(when)}")
    return clauses


def file_clauses(path, new, old, read):
    """Effects of `path` going from `old` to `new` content (None = missing)."""
    out = start_clauses(starts(path, new), starts(path, old), read)
    pkg = SHARED_PKG.search(path)
    if pkg:
        out.append(
            f"changes shared package {pkg.group(1).split('.')[0]} for every project"
        )
    return out + sorted(settings(path, new) - settings(path, old))


def bind_now(command, read):
    """A free-form shell command that starts a server right now: "starts X now; binds port N"."""
    if not isinstance(command, str) or not RUNS.search(command):
        return None
    project = project_of(command) or " ".join(command.split()[:2])[:40]
    port = host_port(command) or project_port(project, read)
    return f"starts {project} now; binds port {port}" if port else None


def describe_effect(action, read=None, pre_image=None):
    """One line: what the action starts, binds, persists or deletes. `read(path)` returns the
    workbench's current text of a file or None; without it, only the action itself is used."""

    failed = []

    def current(path):
        try:
            return read(path) if read else None
        except Exception:  # an unreadable file only loses detail, never the check
            failed.append(path)
            return None

    kind = action.get("kind")
    if kind == "claude_bash":
        return bind_now(action.get("command"), current)
    if kind == "write_file":
        path = action.get("path")
        old = pre_image if pre_image is not None else current(path)
        if old is not None:
            base = f"overwrites {path}"
        elif read is None or failed:
            base = f"writes {path}"  # unknown whether it existed
        else:
            base = f"creates {path}"
        from .integrations import SECRET_LINE  # lazy: integrations imports this module

        new = (
            "\n".join(  # a credential line never shapes text that leaves the workbench
                ln
                for ln in (action.get("content") or "").splitlines()
                if not SECRET_LINE.search(ln)
            )
        )
        clauses = file_clauses(path, new, old, current)
        return "; ".join(clauses + [base])
    if kind == "delete_file":
        paths, verb = [action.get("path")], "deletes"
    elif kind == "execute":
        try:
            executable, paths = command_parts(action.get("command"))
        except (LGMError, ValueError):
            return None
        if executable in {"mv"}:
            return f"moves {paths[0]} to {paths[1]} ({paths[0]} no longer exists)"
        if executable in {"cp", "install"}:
            return f"overwrites {paths[1]} with a copy of {paths[0]}"
        if executable not in {"rm", "unlink"}:
            return None
        verb = "deletes"
    else:
        return None
    lost = []
    for path in paths:
        lost += file_clauses(path, None, current(path), current)
    return "; ".join(lost + [f"{verb} {', '.join(map(str, paths))}"])


# Effect keys the guard filters Pinecone on: something started at a time, the port or unix
# socket it takes, a shared package, an env var set in a shared file, a shared file itself.
# Inside one project folder an env var or file is that project's own (`@local`, text only), and
# a port setting in a config file takes nothing until its app starts (`@config`, text only).
FILTER_KEYS = ("port:", "start:", "pkg:", "env:", "file:", "sock:")
CLAUSE = re.compile(
    r"(?P<stop>no longer )?starts (?P<proj>.+?) (?:at (?P<when>boot|login)|(?P<now>now)|(?P<sched>on a schedule))$"
    r"|binds port (?P<port>\d+)$"
    r"|binds socket (?P<sock>\S+)$"
    r"|sets (?P<key>\w+) to (?P<val>\S+) in (?P<in>\S+)$"
    r"|sets (?P<env>\w+) in (?P<envin>\S+)$"
    r"|(?P<path>puts \S+ first on PATH|changes PATH)$"
    r"|changes shared package (?P<pkg>\S+) for every project$"
    r"|(?:deletes|overwrites|creates|writes|moves) (?P<file>[^\s,]+)"
)


def effect_fields(line, project=None):
    """Structured fields of an effect line: `keys` (resource@when, e.g. port:8080@boot), `when`,
    the hurt `project` if known, and the line as `text`. Parses the line this module writes, so a
    past incident's "Effect:" line and a new action's line give the same fields."""
    keys, when, last = set(), set(), None
    for clause in (line or "").rstrip(".").split("; "):
        m = CLAUSE.match(clause.strip())
        if not m:
            continue
        if m["proj"]:
            last = "schedule" if m["sched"] else "now" if m["now"] else m["when"]
            if m["stop"]:
                keys.add(f"stop:{m['proj']}@{last}")
                last = None
                continue
            when.add(last)
            keys.add(f"start:{m['proj']}@{last}")
        elif m["port"]:
            keys.add(f"port:{m['port']}@{last or 'config'}")
        elif m["sock"]:
            keys.add(f"sock:{m['sock']}@{last or 'config'}")
        elif m["key"]:
            if m["key"].lower().endswith("port"):
                keys.add(f"port:{m['val'].strip('.')}@config")
            keys.add(f"env:{m['key']}" + ("" if shared(m["in"]) else "@local"))
        elif m["env"]:
            keys.add(f"env:{m['env']}" + ("" if shared(m["envin"]) else "@local"))
        elif m["path"]:
            keys.add("env:PATH")
        elif m["pkg"]:
            keys.add(f"pkg:{m['pkg']}")
        elif m["file"]:
            keys.add(f"file:{m['file']}" + ("" if shared(m["file"]) else "@local"))
    return {
        "keys": sorted(keys),
        "when": sorted(when),
        "project": project,
        "text": line or None,
    }


def filter_keys(fields):
    return [
        k
        for k in fields["keys"]
        if k.startswith(FILTER_KEYS) and not k.endswith(("@config", "@local"))
    ]


if __name__ == "__main__":  # self-check, no calls
    conf = (
        "[program:proj-a]\ncommand=python3 server.py\ndirectory=%(ENV_HOME)s/proj-a\n"
    )
    files = {"proj-a/config.json": '{"port": 8080}'}
    got = describe_effect(
        {
            "kind": "write_file",
            "path": "supervisor/conf.d/proj-a.conf",
            "content": conf,
        },
        files.get,
    )
    assert (
        got
        == "starts proj-a at boot; binds port 8080; creates supervisor/conf.d/proj-a.conf"
    ), got
    print(got)
