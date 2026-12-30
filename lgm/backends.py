"""Local trusted-fixture simulator. It is not a process or network sandbox."""

import base64
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import venv
from contextlib import contextmanager
from pathlib import Path

from .common import LGMError, atomic_json, bounded_path, identifier, valid_id
from .guards import command_parts

MAX_FILE = 1024 * 1024
# Each case starts Python up to twice; 8 s flaked on a loaded laptop with parked cores.
CASE_TIMEOUT = float(os.environ.get("LGM_CHECK_CASE_TIMEOUT", "30"))


class LocalBackend:
    kind = "local-simulation"
    supports_agent = False

    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def directory(self, machine):
        return self.root / "machines" / valid_id(machine) / "workspace"

    def modes(self, machine):
        path = self.directory(machine).parent / "modes.json"
        return json.loads(path.read_text()) if path.exists() else {}

    def create(self):
        machine = identifier("workbench")
        self.directory(machine).mkdir(parents=True)
        return machine

    def read(self, machine, path):
        file = bounded_path(self.directory(machine), path)
        if not file.exists():
            return None
        if not file.is_file() or file.stat().st_size > MAX_FILE:
            raise LGMError("Resource is not a bounded regular file")
        return {
            "content": base64.b64encode(file.read_bytes()).decode(),
            "mode": self.modes(machine).get(path, stat.S_IMODE(file.stat().st_mode)),
        }

    def write(self, machine, path, blob):
        file = bounded_path(self.directory(machine), path)
        data = base64.b64decode(blob["content"], validate=True)
        mode = blob["mode"]
        if (
            len(data) > MAX_FILE
            or not isinstance(mode, int)
            or mode < 0
            or mode > 0o777
        ):
            raise LGMError("Invalid bounded file or mode")
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(data)
        file.chmod(mode)
        modes = self.modes(machine)
        modes[path] = mode
        atomic_json(self.directory(machine).parent / "modes.json", modes)

    def manifest(self, machine):
        result = {}
        root = self.directory(machine)
        modes = self.modes(machine)
        for file in sorted(root.rglob("*")):
            path = file.relative_to(root).as_posix()
            bounded_path(root, path)
            if file.is_file():
                if file.stat().st_size > MAX_FILE:
                    raise LGMError("File exceeds supported snapshot manifest limit")
                result[path] = {
                    "sha256": hashlib.sha256(file.read_bytes()).hexdigest(),
                    "mode": modes.get(path, stat.S_IMODE(file.stat().st_mode)),
                }
            elif not file.is_dir():
                raise LGMError("Special filesystem objects are unsupported")
        return result

    def checkpoint(self, machine, label=""):
        self.manifest(machine)
        checkpoint = identifier("checkpoint")
        dest = self.root / "checkpoints" / checkpoint
        shutil.copytree(self.directory(machine), dest / "workspace")
        atomic_json(dest / "modes.json", self.modes(machine))
        atomic_json(
            dest / "receipt.json",
            {"machine": machine, "label": label, "evidence_kind": self.kind},
        )
        return checkpoint

    def checkpoint_read(self, checkpoint, path):
        valid_id(checkpoint)
        directory = self.root / "checkpoints" / checkpoint
        file = bounded_path(directory / "workspace", path)
        if not file.is_file() or file.stat().st_size > MAX_FILE:
            raise LGMError("Known-good repair material is not a regular bounded file")
        modes = json.loads((directory / "modes.json").read_text())
        return {
            "content": base64.b64encode(file.read_bytes()).decode(),
            "mode": modes.get(path, stat.S_IMODE(file.stat().st_mode)),
        }

    def restore(self, machine, checkpoint):
        valid_id(checkpoint)
        source = self.root / "checkpoints" / checkpoint / "workspace"
        if not source.is_dir():
            raise LGMError("Checkpoint not found")
        target = self.directory(machine).resolve()
        if not target.is_relative_to((self.root / "machines").resolve()):
            raise LGMError("Invalid restore target")
        if target.exists():
            # The resolved absolute target was checked against the owned machines root.
            shutil.rmtree(target)
        shutil.copytree(source, target)
        shutil.copyfile(source.parent / "modes.json", target.parent / "modes.json")

    @contextmanager
    def fork(self, checkpoint):
        machine = self.create()
        try:
            self.restore(machine, checkpoint)
            yield (
                machine,
                {
                    "kind": "simulation",
                    "host_egress_verified": False,
                    "note": "Trusted local fixture; no host-enforced network sandbox",
                },
            )
        finally:
            target = self.directory(machine).parent.resolve()
            if not target.is_relative_to((self.root / "machines").resolve()):
                raise LGMError("Invalid disposable lab cleanup target")
            shutil.rmtree(target)

    def perform(self, machine, action):
        kind = action.get("kind")
        try:
            if kind == "read_file":
                blob = self.read(machine, action["path"])
                if blob is None:
                    raise LGMError("File does not exist")
                return {
                    "exit_status": 0,
                    "stdout": base64.b64decode(blob["content"]).decode(
                        "utf-8", errors="replace"
                    )[:32768],
                    "stderr": "",
                }
            if kind == "write_file":
                text = action.get("content")
                if not isinstance(text, str):
                    raise LGMError("File content must be text")
                self.write(
                    machine,
                    action["path"],
                    {
                        "content": base64.b64encode(text.encode()).decode(),
                        "mode": action.get("mode", 0o644),
                    },
                )
            elif kind == "delete_file":
                self.delete(machine, action["path"])
            elif kind == "patch_json":
                blob = self.read(machine, action["path"])
                if blob is None:
                    raise LGMError("Configuration file is missing")
                data = json.loads(base64.b64decode(blob["content"]))
                patch_value(data, action["keys"], action["expected"], action["value"])
                self.write(
                    machine,
                    action["path"],
                    {
                        "content": base64.b64encode(
                            (json.dumps(data, indent=2) + "\n").encode()
                        ).decode(),
                        "mode": blob["mode"],
                    },
                )
            elif kind == "execute":
                executable, paths = command_parts(action["command"])
                if executable == "false":
                    return {
                        "exit_status": 1,
                        "stdout": "",
                        "stderr": "Synthetic failing command",
                    }
                if executable == "pwd":
                    return {
                        "exit_status": 0,
                        "stdout": "/simulated-workspace",
                        "stderr": "",
                    }
                if executable == "ls":
                    return {
                        "exit_status": 0,
                        "stdout": "\n".join(self.manifest(machine)),
                        "stderr": "",
                    }
                if executable == "cat":
                    return {
                        "exit_status": 0,
                        "stdout": "\n".join(
                            base64.b64decode(self.read(machine, p)["content"]).decode()
                            for p in paths
                        )[:32768],
                        "stderr": "",
                    }
                if executable in {"rm", "unlink"}:
                    for path in paths:
                        self.delete(machine, path)
                elif executable in {"mv", "cp", "install"}:
                    blob = self.read(machine, paths[0])
                    if blob is None:
                        raise LGMError("Source file is missing")
                    self.write(machine, paths[1], blob)
                    if executable == "mv":
                        self.delete(machine, paths[0])
                elif executable != "true":
                    raise LGMError(
                        "Local simulation does not execute arbitrary shell programs"
                    )
            else:
                raise LGMError("Unsupported tool")
            return {"exit_status": 0, "stdout": "", "stderr": ""}
        except (LGMError, OSError, ValueError, KeyError, TypeError) as error:
            return {"exit_status": 1, "stdout": "", "stderr": str(error)[:2000]}

    def delete(self, machine, path):
        file = bounded_path(self.directory(machine), path)
        if file.is_dir():
            # bounded_path validates the resolved absolute target and every ancestor.
            shutil.rmtree(file)
        elif file.exists():
            file.unlink()

    def environment(self, project, create=True):
        if project not in {"project-a", "project-b"}:
            return sys.executable
        root = self.root / "environments" / project
        executable = root / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        if create and not executable.exists():
            venv.EnvBuilder(with_pip=False, symlinks=os.name != "nt").create(root)
        return str(executable) if executable.exists() else sys.executable

    def check(self, machine, spec):
        if spec.get("kind") != "cli_cases":
            raise LGMError(
                "Local mode accepts controller-owned CLI fixture checks only"
            )
        program = bounded_path(self.directory(machine), spec["program"])
        python = self.environment(spec["project"], spec.get("venv", False))
        env = {
            key: os.environ[key]
            for key in ("SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP")
            if key in os.environ
        }
        env.update(
            LGM_ROOT=str(self.directory(machine)),
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONIOENCODING="utf-8",
        )
        cases = []
        for case in spec["cases"]:
            try:
                result = subprocess.run(
                    [python, "-B", str(program), *case["args"]],
                    cwd=self.directory(machine),
                    env=env,
                    capture_output=True,
                    text=True,
                    timeout=CASE_TIMEOUT,
                    check=False,
                )
                stdout, stderr, code = (
                    result.stdout[:4096],
                    result.stderr[:4096],
                    result.returncode,
                )
            except (OSError, subprocess.TimeoutExpired) as error:
                stdout, stderr, code = "", type(error).__name__, 124
            cases.append(
                {
                    "name": case["name"],
                    "passed": code == case["exit_status"]
                    and stdout.strip() == case["stdout"],
                    "exit_status": code,
                    "stdout": stdout,
                    "stderr": stderr.replace(
                        str(self.directory(machine)), "<workspace>"
                    ),
                    "expected_exit_status": case["exit_status"],
                    "expected_stdout": case["stdout"],
                }
            )
        return {
            "passed": all(case["passed"] for case in cases),
            "cases": cases,
            "environment": spec["project"]
            + (" separate venv" if spec.get("venv") else " test interpreter"),
        }


def patch_value(data, keys, expected, value):
    if (
        not isinstance(keys, list)
        or not keys
        or len(keys) > 12
        or not all(isinstance(k, str) and k for k in keys)
    ):
        raise LGMError("Configuration key path must be a bounded list of object keys")
    parent = data
    for key in keys[:-1]:
        if not isinstance(parent, dict) or key not in parent:
            raise LGMError("Configuration precondition failed")
        parent = parent[key]
    if (
        not isinstance(parent, dict)
        or keys[-1] not in parent
        or parent[keys[-1]] != expected
    ):
        raise LGMError("Configuration precondition failed")
    parent[keys[-1]] = value
