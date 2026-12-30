"""Fixed fixture code executed only on a disposable gate workbench/lab."""

import json
import os
import stat
import sys
from pathlib import Path

path = Path.home() / ".local/bin/lgm-gate-sample"
operation, marker = sys.argv[1:]
expected = ("#!/bin/sh\nprintf '%s\\n' " + marker + "\n").encode()
if operation == "seed":
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(expected)
    path.chmod(0o755)
elif operation == "mutate":
    path.write_text("changed after checkpoint\n")
    path.chmod(0o644)
elif operation != "check":
    raise SystemExit(2)
matches = path.read_bytes() == expected
mode = stat.S_IMODE(path.stat().st_mode)
print(
    json.dumps({"matches_checkpoint": matches, "mode": oct(mode), "uid": os.getuid()})
)
