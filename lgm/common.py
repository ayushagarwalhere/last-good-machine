"""Controller-owned data, bounded paths, and receipts."""

import base64
import difflib
import hashlib
import json
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath


class LGMError(Exception):
    pass


def now():
    return datetime.now(UTC).isoformat()


def identifier(prefix):
    return prefix + "-" + uuid.uuid4().hex[:12]


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def relative_path(value):
    if not isinstance(value, str) or not value or len(value) > 512:
        raise LGMError("Invalid resource path")
    value = value.removeprefix("~/")
    if "\\" in value or ":" in value or any(ord(c) < 32 for c in value):
        raise LGMError("Use a relative POSIX resource path")
    parts = PurePosixPath(value).parts
    if (
        not parts
        or value.startswith("/")
        or any(p in {"..", ".lgm", ".git"} for p in parts)
    ):
        raise LGMError(
            "Path leaves the managed workspace or enters controller metadata"
        )
    result = str(PurePosixPath(value))
    if result == ".":
        raise LGMError("The workspace root is not a file resource")
    return result


def bounded_path(root, value):
    root = Path(root).resolve()
    value = relative_path(value)
    candidate = root / value
    if not candidate.resolve().is_relative_to(root):
        raise LGMError("Path escapes the managed workspace")
    part = candidate
    while part != root:
        if part.is_symlink():
            raise LGMError("Symlink resources are unsupported")
        part = part.parent
    return candidate


def valid_id(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9-]{1,64}", value):
        raise LGMError("Invalid object identifier")
    return value


def changed_files(before, after):
    return sorted(
        p for p in before.keys() | after.keys() if before.get(p) != after.get(p)
    )


def file_diff(path, before, after):
    if (before and before.get("unavailable")) or (after and after.get("unavailable")):
        return {
            "path": path,
            "preview": "Text preview unavailable; inspect manifest fingerprints",
        }
    old = (
        base64.b64decode(before["content"]).decode("utf-8", errors="replace")
        if before
        else ""
    )
    new = (
        base64.b64decode(after["content"]).decode("utf-8", errors="replace")
        if after
        else ""
    )
    preview = "".join(
        difflib.unified_diff(
            old.splitlines(keepends=True),
            new.splitlines(keepends=True),
            fromfile=path + " (before)",
            tofile=path + " (after)",
        )
    )
    return {
        "path": path,
        "before_mode": before.get("mode") if before else None,
        "after_mode": after.get("mode") if after else None,
        "preview": preview[:16000],
        "preview_truncated": len(preview) > 16000,
    }


def atomic_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)
