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
    r"\b(?:python3?|node|npm|uvicorn|gunicorn|flask|nohup)\b|\bserver\.py\b"
)
DIR_HINT = re.compile(
    r"(?:\bcd\s+|directory\s*=\s*|WorkingDirectory\s*=\s*)[\"']?([^\s\"'&;]+)"
)
SCRIPT_HINT = re.compile(r"([^\s\"'=]+)/[\w.-]+\.(?:py|js|sh)\b")
PORT_FLAG = re.compile(r"(?:--port[= ]|-p\s+|\bPORT=|:)(\d{2,5})\b")
PORT_SETTING = re.compile(r"(?i)\b(\w*port)\b[\"']?\s*[:=]\s*[\"']?(\d{2,5})\b")
SHARED_PKG = re.compile(r"(?:site-packages|dist-packages|node_modules)/([\w.-]+)")
PATH_LINE = re.compile(r"\bPATH\s*=\s*[\"']?([^\"'\s]*)")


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

    if name == "crontab" or "/cron" in "/" + path:
        for line in content.splitlines():
            if line.strip().startswith("@reboot"):
                add(line, "boot")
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
        add(content, "boot")
    elif any("/" + d in "/" + path for d in BOOT_DIRS):
        for line in content.splitlines():
            if RUNS.search(line) and not line.lstrip().startswith("#"):
                add(line, "boot")
    elif name in LOGIN_FILES or name == "rc.local":
        for line in content.splitlines():
            if RUNS.search(line) and not line.lstrip().startswith("#"):
                add(line, "boot" if name == "rc.local" else "login")
    return found


def settings(path, content):
    """Port settings and PATH lines a file holds, as effect clauses."""
    if content is None:
        return set()
    out = set()
    for key, port in PORT_SETTING.findall(content):
        out.add(f"sets {key} to {port} in {path}")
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


def start_clauses(new, old, read):
    clauses = []
    old_keys = {(p, w) for p, w, _ in old}
    new_keys = {(p, w) for p, w, _ in new}
    for project, when, text in sorted(new):
        if (project, when) in old_keys:
            continue
        clause = f"starts {project} at {when}"
        m = PORT_FLAG.search(text.split("[program:")[0])
        port = m.group(1) if m else project_port(project, read)
        clauses.append(clause + (f"; binds port {port}" if port else ""))
    for project, when in sorted(old_keys - new_keys):
        clauses.append(f"no longer starts {project} at {when}")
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
