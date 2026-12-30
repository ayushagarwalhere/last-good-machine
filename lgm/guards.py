"""Conservative supported-form guards. Opaque commands require human review."""

import shlex

from .common import LGMError, relative_path


def command_parts(command):
    if not isinstance(command, str) or not command.strip() or len(command) > 8192:
        raise LGMError("Invalid command")
    if any(c in command for c in ";&|`$<>\n\r\\"):
        raise LGMError("Opaque shell syntax requires review")
    parts = shlex.split(command)
    if not parts:
        raise LGMError("Empty command")
    executable = parts[0].rsplit("/", 1)[-1]
    if parts[0] not in {executable, "/bin/" + executable, "/usr/bin/" + executable}:
        raise LGMError("Custom executable paths require review")
    args = parts[1:]
    if executable in {"true", "false", "pwd", "ls"} and not args:
        return executable, []
    if executable in {"rm", "unlink", "cat"}:
        paths = []
        for arg in args:
            if arg == "--":
                continue
            if arg.startswith("-"):
                if executable != "rm" or any(c not in "rfv" for c in arg[1:]):
                    raise LGMError("Unsupported command option")
                continue
            if any(c in arg for c in "*?[]{}"):
                raise LGMError("Glob expansion requires review")
            paths.append(relative_path(arg))
        if not paths:
            raise LGMError("Command needs a resource path")
        return executable, paths
    if (
        executable in {"mv", "cp", "install"}
        and len(args) == 2
        and not any(a.startswith("-") for a in args)
    ):
        return executable, [relative_path(a) for a in args]
    raise LGMError("Opaque command requires review")


# Claude Code Bash is free-form shell: allowed unless it names a guarded path.
ROOT = "."  # stands for "the whole home": matches every guard
HOME_PREFIXES = ("~/", "$HOME/", "${HOME}/", "/home/sprite/")
DESTRUCTIVE = {
    "rm",
    "rmdir",
    "mv",
    "shred",
    "truncate",
    "chmod",
    "chown",
    "dd",
    "find",
    "rsync",
    "git",
}


def shell_paths(command):
    if not isinstance(command, str) or not command.strip() or len(command) > 8192:
        raise LGMError("Invalid command")
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    tokens = list(lexer)  # ValueError on unbalanced quotes -> review
    paths, roots = [], False
    for token in tokens:
        for prefix in HOME_PREFIXES:
            token = token.removeprefix(prefix)
        token = (
            token.removeprefix("./")
            .split("*")[0]
            .split("?")[0]
            .split("[")[0]
            .rstrip("/")
        )
        if token in {"", ".", "~", "$HOME", "${HOME}", "/", "/home/sprite"}:
            roots = True
            continue
        try:
            paths.append(relative_path(token))
        except LGMError:
            continue
    if roots and DESTRUCTIVE & {t.rsplit("/", 1)[-1] for t in tokens}:
        paths.append(ROOT)
    return paths


def targets(action):
    kind = action.get("kind")
    if kind == "claude_bash":
        return shell_paths(action.get("command"))
    if kind in {"read_file", "check_projects", "run_tests"}:
        return []
    if kind in {"write_file", "delete_file", "patch_json"}:
        return [relative_path(action.get("path"))]
    if kind == "execute":
        executable, paths = command_parts(action.get("command"))
        if executable in {"true", "false", "pwd", "ls", "cat"}:
            return []
        if executable == "cp" or executable == "install":
            return paths[1:]
        return paths
    raise LGMError("Unsupported action kind")


def assess(action, guards, refresh_ok=True, environment_id=None):
    try:
        paths = targets(action)
    except (LGMError, ValueError, TypeError) as error:
        return {"decision": "review", "reason": str(error), "guard_ids": []}
    if not refresh_ok and action.get("kind") != "read_file":
        return {
            "decision": "review",
            "reason": "Memory refresh failed; current guard state is unknown",
            "guard_ids": [],
        }
    matching = []
    for guard in guards:
        if (
            environment_id
            and guard.get("environment_id")
            and guard["environment_id"] != environment_id
        ):
            continue
        if guard.get("status") != "active":
            continue
        resource = relative_path(guard["resource"])
        if any(
            path in {resource, ROOT}
            or path.startswith(resource + "/")
            or resource.startswith(path + "/")
            for path in paths
        ):
            matching.append(guard)
    if matching:
        return {
            "decision": "block",
            "reason": "; ".join(
                f"{g['project']} uses {g['resource']} (incident {g['incident_id']})"
                for g in matching
            ),
            "guard_ids": [g["id"] for g in matching],
        }
    return {
        "decision": "allow",
        "reason": "Supported operation; no active guard matched",
        "guard_ids": [],
    }
