"""Fixed controller-supplied filesystem/check worker executed in a Sprite.

No credentials, imports from the editable workspace, or controller state.
"""

import base64
import hashlib
import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
from pathlib import Path, PurePosixPath

request = json.loads(base64.b64decode("".join(sys.argv[1:])))
root = Path.home()


def path(value):
    p = PurePosixPath(value)
    if (
        not value
        or value.startswith("/")
        or ".." in p.parts
        or any(part in {".git", ".lgm", ".fly", ".ssh"} for part in p.parts)
        or "\\" in value
        or ":" in value
    ):
        raise ValueError("Invalid managed path")
    candidate = root / p
    if not candidate.resolve().is_relative_to(root):
        raise ValueError("Path escapes managed home")
    current = candidate
    while current != root:
        if current.is_symlink():
            raise ValueError("Symlink resource unsupported")
        current = current.parent
    return candidate


def read(value):
    file = path(value)
    if not file.exists():
        return None
    if not file.is_file() or file.stat().st_size > 1048576:
        raise ValueError("Not a bounded regular file")
    return {
        "content": base64.b64encode(file.read_bytes()).decode(),
        "mode": stat.S_IMODE(file.stat().st_mode),
    }


def write(value, blob):
    file = path(value)
    data = base64.b64decode(blob["content"], validate=True)
    if (
        len(data) > 1048576
        or not isinstance(blob["mode"], int)
        or not 0 <= blob["mode"] <= 0o777
    ):
        raise ValueError("Invalid file")
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(data)
    file.chmod(blob["mode"])


def delete(value):
    target = path(value)
    if target.is_dir():
        shutil.rmtree(target)
    elif target.exists():
        target.unlink()


def manifest(prefixes):
    result = {}
    for prefix in prefixes:
        start = path(prefix)
        files = [start] if start.is_file() else start.rglob("*")
        for file in files:
            if ".venv" in file.relative_to(root).parts or "__pycache__" in file.parts:
                continue
            key = file.relative_to(root).as_posix()
            path(key)
            if file.is_file():
                if file.stat().st_size > 1048576 or len(result) >= 1024:
                    raise ValueError("Manifest exceeds bounded scope")
                result[key] = {
                    "sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
                    "mode": stat.S_IMODE(file.stat().st_mode),
                }
    return result


try:
    op = request["op"]
    if op == "read":
        output = {"blob": read(request["path"])}
    elif op == "write":
        write(request["path"], request["blob"])
        output = {"ok": True}
    elif op == "manifest":
        output = {"manifest": manifest(request["prefixes"])}
    elif op == "check":
        spec = request["spec"]
        program = path(spec["program"])
        path(spec["project"])
        executable = root / spec["project"] / ".venv/bin/python"
        python = str(executable) if executable.is_file() else sys.executable
        cases = []
        for case in spec["cases"]:
            try:
                env = {
                    "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                    "HOME": str(root),
                    "LGM_ROOT": str(root),
                    "PYTHONDONTWRITEBYTECODE": "1",
                }
                proc = subprocess.run(
                    [python, "-B", str(program), *case["args"]],
                    cwd=root,
                    env=env,
                    timeout=min(max(float(request.get("case_timeout", 30)), 1), 120),
                    capture_output=True,
                    text=True,
                    check=False,
                )
                code, stdout, stderr = (
                    proc.returncode,
                    proc.stdout[:4096],
                    proc.stderr[:4096],
                )
            except subprocess.TimeoutExpired:
                code, stdout, stderr = 124, "", "TimeoutExpired"
            cases.append(
                {
                    "name": case["name"],
                    "passed": code == case["exit_status"]
                    and stdout.strip() == case["stdout"],
                    "exit_status": code,
                    "stdout": stdout,
                    "stderr": stderr.replace(str(root), "<workspace>"),
                    "expected_exit_status": case["exit_status"],
                    "expected_stdout": case["stdout"],
                }
            )
        output = {
            "passed": all(c["passed"] for c in cases),
            "cases": cases,
            "environment": spec["project"],
        }
    elif op == "perform":
        action = request["action"]
        kind = action["kind"]
        if kind == "write_file":
            write(
                action["path"],
                {
                    "content": base64.b64encode(action["content"].encode()).decode(),
                    "mode": action.get("mode", 0o644),
                },
            )
            output = {"exit_status": 0, "stdout": "", "stderr": ""}
        elif kind == "read_file":
            blob = read(action["path"])
            if blob is None:
                raise ValueError("File not found")
            text = base64.b64decode(blob["content"]).decode("utf-8", errors="replace")
            output = {
                "exit_status": 0,
                "stdout": text[:32768],
                "stderr": "",
                "truncated": len(text) > 32768,
            }
        elif kind == "delete_file":
            delete(action["path"])
            output = {"exit_status": 0, "stdout": "", "stderr": ""}
        elif kind == "patch_json":
            blob = read(action["path"])
            document = json.loads(base64.b64decode(blob["content"]))
            parent = document
            keys = action["keys"]
            if not keys or not all(isinstance(k, str) for k in keys):
                raise ValueError("Invalid config keys")
            for key in keys[:-1]:
                parent = parent[key]
            if parent[keys[-1]] != action["expected"]:
                raise ValueError("Config precondition failed")
            parent[keys[-1]] = action["value"]
            write(
                action["path"],
                {
                    "content": base64.b64encode(
                        (json.dumps(document, indent=2) + "\n").encode()
                    ).decode(),
                    "mode": blob["mode"],
                },
            )
            output = {"exit_status": 0, "stdout": "", "stderr": ""}
        elif kind == "execute":
            # The controller guard classifies shell forms first. No shell expansion
            # or shell process is used, including for human-reviewed opaque argv.
            argv = shlex.split(action["command"])
            executable = argv[0].rsplit("/", 1)[-1]
            if executable not in {
                "rm",
                "unlink",
                "cat",
                "true",
                "false",
                "pwd",
                "ls",
                "mv",
                "cp",
                "install",
            } or argv[0] not in {
                executable,
                "/bin/" + executable,
                "/usr/bin/" + executable,
            }:
                raise ValueError(
                    "Executable needs explicit review and is unsupported by v1"
                )
            argv[0] = shutil.which(executable, path="/usr/bin:/bin")
            if argv[0] is None:
                raise ValueError("Supported executable is unavailable")
            proc = subprocess.run(
                argv,
                cwd=root,
                env={
                    "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                    "HOME": str(root),
                    "LGM_ROOT": str(root),
                },
                timeout=30,
                capture_output=True,
                text=True,
                check=False,
            )
            output = {
                "exit_status": proc.returncode,
                "stdout": proc.stdout[:32768],
                "stderr": proc.stderr[:32768],
                "truncated": len(proc.stdout) > 32768 or len(proc.stderr) > 32768,
            }
        else:
            raise ValueError("Unsupported operation")
    elif op == "environments":
        for name in ("project-a", "project-b"):
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "venv",
                    "--without-pip",
                    str(path(name + "/.venv")),
                ],
                timeout=30,
                capture_output=True,
                check=False,
            )
            if proc.returncode:
                raise ValueError("Environment setup failed")
        output = {"ok": True}
    else:
        raise ValueError("Unsupported worker request")
    print(json.dumps(output))
except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
    print(
        json.dumps(
            {
                "worker_error": type(error).__name__,
                "exit_status": 1,
                "stdout": "",
                "stderr": "Managed operation failed",
            }
        )
    )
