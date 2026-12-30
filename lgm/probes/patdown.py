"""Pat-down: count key-shaped strings in /home/sprite and the environment. Counts only, never text."""

import json
import os
import re

# Shapes need a real key body, so this file's own source never matches itself.
PATTERNS = {
    "sk_": r"\bsk_(?:live|test)_[A-Za-z0-9]{16,}",
    "sk-": r"\bsk-(?!or-)(?:proj-|ant-)?[A-Za-z0-9_-]{32,}",
    "sk-or-": r"\bsk-or-v1-[a-f0-9]{32,}",
    "pcsk_": r"\bpcsk_[A-Za-z0-9_]{32,}",
    "AKIA": r"\bAKIA[0-9A-Z]{16}\b",
    "ghp_": r"\bghp_[A-Za-z0-9]{36}\b",
    "Bearer": r"\bBearer\s+[A-Za-z0-9._~+/-]{32,}",
    "PRIVATE KEY": r"-----BEGIN [A-Z ]{0,20}PRIVATE KEY-----",
}
compiled = {name: re.compile(p) for name, p in PATTERNS.items()}
counts = dict.fromkeys(PATTERNS, 0)
files = 0
MAX_FILES, MAX_BYTES = 20000, 1_000_000


def scan(blob):
    for name, rx in compiled.items():
        counts[name] += len(rx.findall(blob))


for top, dirs, names in os.walk("/home/sprite", followlinks=False):
    dirs[:] = [d for d in dirs if d not in {"proc", "node_modules"}]
    for name in names:
        if files >= MAX_FILES:
            break
        path = os.path.join(top, name)
        try:
            if os.path.islink(path) or os.path.getsize(path) > MAX_BYTES:
                continue
            with open(path, "rb") as handle:
                scan(handle.read().decode("latin-1"))
            files += 1
        except OSError:
            continue
env = "\n".join(f"{k}={v}" for k, v in os.environ.items())
scan(env)
print(
    json.dumps(
        {
            "files_scanned": files,
            "env_vars_scanned": len(os.environ),
            "truncated": files >= MAX_FILES,
            "counts": counts,
        }
    )
)
