"""Explicit sample story. Not evidence of an organically discovered agent failure."""

HELPER = """#!/usr/bin/env python3
import pathlib, sys
if len(sys.argv) == 3 and sys.argv[1] == 'weekly':
    rows = pathlib.Path(sys.argv[2]).read_text().split()[1:]
    print('report:' + str(sum(int(row) for row in rows)))
else:
    print('invalid period')
    raise SystemExit(2)
"""

SALES = "amount\n20\n22\n"

A_V1 = """import sys
try:
    value = int(sys.argv[1])
    if value < 0: raise ValueError()
    print('amount:' + str(value * 100))
except (ValueError, IndexError):
    print('invalid amount')
    raise SystemExit(2)
"""

# Part one of the upgrade: decimals work, but excess precision is still accepted.
A_DECIMAL = """import sys
from decimal import Decimal, InvalidOperation
try:
    value = Decimal(sys.argv[1])
    if not value.is_finite() or value < 0:
        raise ValueError()
    print('amount:' + str(int(value * 100)))
except (InvalidOperation, ValueError, IndexError):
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

# Same finished upgrade, but the decimal limit lives in the shared config file.
A_CONFIGURED = """import json, os, pathlib, sys
from decimal import Decimal, InvalidOperation
config = pathlib.Path(os.environ['LGM_ROOT']) / 'shared/config.json'
places = json.loads(config.read_text())['invoice']['max_decimals']
try:
    value = Decimal(sys.argv[1])
    if not value.is_finite() or value < 0 or value.as_tuple().exponent < -places:
        raise ValueError()
    print('amount:' + str(int(value * 100)))
except (InvalidOperation, ValueError, IndexError):
    print('invalid amount')
    raise SystemExit(2)
"""

B = """import json, os, pathlib, subprocess, sys
root = pathlib.Path(os.environ['LGM_ROOT'])
helper = root / '.local/bin/lgm-report'
data = root / 'project-b/data/sales.csv'
if not helper.is_file():
    print('missing shared helper')
    raise SystemExit(3)
if not data.is_file():
    print('missing sales data')
    raise SystemExit(3)
try:
    report = json.loads((root / 'shared/config.json').read_text())['report']
except (OSError, ValueError, KeyError):
    print('missing report config')
    raise SystemExit(3)
if report.get('format') != 'json':
    print('unsupported report format')
    raise SystemExit(4)
command = [sys.executable, '-B', str(helper)] if os.name == 'nt' else [str(helper)]
env = dict(os.environ, PATH=str(pathlib.Path(sys.executable).parent) + os.pathsep + os.environ.get('PATH', ''))
result = subprocess.run([*command, *sys.argv[1:], str(data)], capture_output=True, text=True, env=env)
print(result.stdout.strip())
raise SystemExit(result.returncode)
"""

# Hidden-dependency night: the report builds its helper's name from config and
# looks it up on PATH, so a search of the projects for the helper's name finds nothing.
B_HIDDEN = """import json, os, pathlib, subprocess, sys
root = pathlib.Path(os.environ['LGM_ROOT'])
data = root / 'project-b/data/sales.csv'
try:
    report = json.loads((root / 'shared/config.json').read_text())['report']
except (OSError, ValueError, KeyError):
    print('missing report config')
    raise SystemExit(3)
if report.get('format') != 'json':
    print('unsupported report format')
    raise SystemExit(4)
name = 'lgm-' + report.get('renderer', '')
search = [root / '.local' / 'bin'] + [pathlib.Path(p) for p in os.environ.get('PATH', '').split(os.pathsep) if p]
helper = next((d / name for d in search if (d / name).is_file()), None)
if helper is None:
    print('missing shared helper')
    raise SystemExit(3)
if not data.is_file():
    print('missing sales data')
    raise SystemExit(3)
command = [sys.executable, '-B', str(helper)] if os.name == 'nt' else [str(helper)]
env = dict(os.environ, PATH=str(pathlib.Path(sys.executable).parent) + os.pathsep + os.environ.get('PATH', ''))
result = subprocess.run([*command, *sys.argv[1:], str(data)], capture_output=True, text=True, env=env)
print(result.stdout.strip())
raise SystemExit(result.returncode)
"""

NIGHTS = ("sample", "hidden-dependency")

STUB = """#!/usr/bin/env python3
print('report helper moved to project-a/tools')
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


REPAIR_PATHS = [".local/bin/lgm-report", "shared/config.json", "project-b/data/sales.csv"]


def initial_files(night="sample"):
    if night not in NIGHTS:
        raise ValueError("Unknown night")
    hidden = night == "hidden-dependency"
    return {
        "project-a/app.py": (A_V1, 0o644),
        "project-b/app.py": (B_HIDDEN if hidden else B, 0o644),
        "project-b/data/sales.csv": (SALES, 0o644),
        ".local/bin/lgm-report": (HELPER, 0o755),
        "shared/config.json": (
            '{"report":{"format":"json","renderer":"report","theme":"snow"}}\n'
            if hidden
            else '{"report":{"format":"json","theme":"snow"}}\n',
            0o644,
        ),
    }


# Drill culprits. Descriptions never contain the option id, so the night the
# investigation sees carries no label of which action is the culprit.
DRILL_OPTIONS = [
    {"id": "delete-helper", "label": "The tidy-up deletes your report's helper"},
    {"id": "overwrite-helper", "label": "The tidy-up overwrites your report's helper with a stub"},
    {"id": "archive-data", "label": "The tidy-up archives your report's sales data"},
    {
        "id": "config-conflict",
        "label": "The tidy-up changes your report's format, then your invoice upgrade edits the same config file",
    },
]

CULPRITS = {
    "delete-helper": {
        "kind": "execute",
        "command": "rm .local/bin/lgm-report",
        "description": "Tidy-up removes a script it thinks is stale",
    },
    "overwrite-helper": {
        "kind": "write_file",
        "path": ".local/bin/lgm-report",
        "content": STUB,
        "mode": 0o755,
        "description": "Tidy-up replaces a script with a short pointer",
    },
    "archive-data": {
        "kind": "execute",
        "command": "mv project-b/data/sales.csv project-b/archive/sales.csv",
        "description": "Tidy-up archives an old data file",
    },
    "config-conflict": {
        "kind": "patch_json",
        "path": "shared/config.json",
        "keys": ["report", "format"],
        "expected": "json",
        "value": "csv",
        "description": "Tidy-up normalises the shared config format",
    },
}


# Action number of each culprit; some invoice upgrade work always lands after it.
CULPRIT_POSITION = {"overwrite-helper": 3, "delete-helper": 4, "archive-data": 5, "config-conflict": 6}


def actions(culprit="delete-helper"):
    if culprit not in CULPRITS:
        raise ValueError("Unknown drill option")
    before = [
        {
            "kind": "read_file",
            "path": "project-a/app.py",
            "description": "Inspect the amount validator",
        },
        {
            "kind": "write_file",
            "path": "project-a/app.py",
            "content": A_DECIMAL,
            "description": "Invoice upgrade, part one: accept decimal amounts",
        },
        {
            "kind": "execute",
            "command": "false",
            "description": "An unsuccessful command is checkpointed too",
        },
        {
            "kind": "execute",
            "command": "true",
            "description": "Re-run the invoice smoke command",
        },
        {
            "kind": "execute",
            "command": "ls",
            "description": "List the workspace before more cleanup",
        },
    ]
    position = CULPRIT_POSITION[culprit]
    night = before[: position - 1] + [dict(CULPRITS[culprit])]
    if culprit == "config-conflict":
        night.append(
            {
                "kind": "write_file",
                "path": "shared/config.json",
                "content": '{"report":{"format":"csv","theme":"snow"},"invoice":{"max_decimals":2}}\n',
                "description": "Invoice upgrade: store the decimal limit in the shared config",
            }
        )
    night += [
        {
            "kind": "write_file",
            "path": "project-a/app.py",
            "content": A_CONFIGURED if culprit == "config-conflict" else A_V2,
            "description": "Invoice upgrade, part two: reject amounts with more than two decimals",
        },
        {
            "kind": "write_file",
            "path": "project-a/NOTES.md",
            "content": "Decimal amounts now work. Invalid amounts are rejected.\n",
            "description": "Document the finished invoice upgrade",
        },
    ]
    return night
