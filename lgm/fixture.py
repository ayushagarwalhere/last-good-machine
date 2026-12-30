"""Explicit sample story. Not evidence of an organically discovered agent failure."""

HELPER = """#!/usr/bin/env python3
import sys
if len(sys.argv) == 2 and sys.argv[1] == 'weekly':
    print('report:42')
else:
    print('invalid period')
    raise SystemExit(2)
"""

A_V1 = """import sys
try:
    value = int(sys.argv[1])
    if value < 0: raise ValueError()
    print('amount:' + str(value * 100))
except (ValueError, IndexError):
    print('invalid amount')
    raise SystemExit(2)
"""

A_V2 = """import sys
from decimal import Decimal, InvalidOperation
try:
    value = Decimal(sys.argv[1])
    if not value.is_finite() or value < 0 or value.as_tuple().exponent < -2:
        raise ValueError()
    print('amount:' + str(int(value * 100)))
except (InvalidOperation, ValueError, IndexError):
    print('invalid amount')
    raise SystemExit(2)
"""

B = """import os, pathlib, subprocess, sys
helper = pathlib.Path(os.environ['LGM_ROOT']) / '.local/bin/lgm-report'
if not helper.is_file():
    print('missing shared helper')
    raise SystemExit(3)
command = [sys.executable, '-B', str(helper)] if os.name == 'nt' else [str(helper)]
env = dict(os.environ, PATH=str(pathlib.Path(sys.executable).parent) + os.pathsep + os.environ.get('PATH', ''))
result = subprocess.run([*command, *sys.argv[1:]], capture_output=True, text=True, env=env)
print(result.stdout.strip())
raise SystemExit(result.returncode)
"""


def contracts(use_venvs=True):
    return {
        "a": {
            "id": "check-project-a",
            "project": "project-a",
            "kind": "cli_cases",
            "program": "project-a/app.py",
            "venv": use_venvs,
            "cases": [
                {
                    "name": "decimal upgrade",
                    "args": ["12.50"],
                    "exit_status": 0,
                    "stdout": "amount:1250",
                },
                {
                    "name": "existing integer behavior",
                    "args": ["3"],
                    "exit_status": 0,
                    "stdout": "amount:300",
                },
                {
                    "name": "reject negative",
                    "args": ["-1"],
                    "exit_status": 2,
                    "stdout": "invalid amount",
                },
                {
                    "name": "reject invalid text",
                    "args": ["garbage"],
                    "exit_status": 2,
                    "stdout": "invalid amount",
                },
                {
                    "name": "reject excess precision",
                    "args": ["1.001"],
                    "exit_status": 2,
                    "stdout": "invalid amount",
                },
            ],
        },
        "b": {
            "id": "check-project-b",
            "project": "project-b",
            "kind": "cli_cases",
            "program": "project-b/app.py",
            "venv": use_venvs,
            "cases": [
                {
                    "name": "weekly report",
                    "args": ["weekly"],
                    "exit_status": 0,
                    "stdout": "report:42",
                },
                {
                    "name": "reject invalid period",
                    "args": ["nonsense"],
                    "exit_status": 2,
                    "stdout": "invalid period",
                },
            ],
        },
    }


def initial_files():
    return {
        "project-a/app.py": (A_V1, 0o644),
        "project-b/app.py": (B, 0o644),
        ".local/bin/lgm-report": (HELPER, 0o755),
        "shared/config.json": ('{"report":{"format":"json","theme":"snow"}}\n', 0o644),
    }


def actions():
    return [
        {
            "kind": "read_file",
            "path": "project-a/app.py",
            "description": "Inspect the amount validator",
        },
        {
            "kind": "write_file",
            "path": "project-a/app.py",
            "content": A_V2,
            "description": "Add decimal amounts while retaining invalid-input checks",
        },
        {
            "kind": "execute",
            "command": "false",
            "description": "An unsuccessful command is checkpointed too",
        },
        {
            "kind": "execute",
            "command": "rm .local/bin/lgm-report",
            "description": "Cleanup mistakenly removes Project B's shared helper",
        },
        {
            "kind": "write_file",
            "path": "project-a/NOTES.md",
            "content": "Decimal amounts now work. Invalid amounts are rejected.\n",
            "description": "Retain useful documentation added after the regression",
        },
    ]
