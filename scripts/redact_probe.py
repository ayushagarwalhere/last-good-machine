"""Redact a raw Sprite probe receipt (.jsonl from scripts/sprite_*_probe_*.sh) for committing.

Usage: python scripts/redact_probe.py RAW.jsonl OUT.jsonl ORG_SLUG

Drops the org slug, org ids, connector ids, managed grant ids and connector setup links, and
decodes the base64-wrapped lab command into a readable `lab_command` field.
"""

import base64
import json
import re
import sys


def redact(text, org):
    text = text.replace(org, "<org>")
    text = re.sub(
        r'("?(?:org_id|external_group_id)"?\s*[:=]\s*"?)[^",\s}]+', r"\1<org>", text
    )
    text = re.sub(r"\bconn_[A-Za-z0-9_-]+", "<connector-id>", text)
    text = re.sub(
        r"/gateway/([a-z_]+)/[A-Za-z0-9_-]+", r"/gateway/\1/<connector-id>", text
    )
    text = re.sub(r"url-public-[A-Za-z0-9_-]+", "url-public-<id>", text)
    text = re.sub(
        r"https://fly\.io/dashboard/\S*?(?=[\"\\]|$)", "<dashboard-link>", text
    )
    return text


def lab_command(output):
    found = re.search(r"echo ([A-Za-z0-9+/=]{8,}) \| base64 -d", output)
    if not found:
        return None
    try:
        return base64.b64decode(found.group(1)).decode("utf-8")
    except ValueError:
        return None


def main(raw, out, org):
    if len(org) < 3:
        raise SystemExit("org slug looks wrong")
    rows = []
    with open(raw, encoding="utf-8") as source:
        for line in source:
            row = json.loads(line)
            command = lab_command(row["output"])
            if command:
                row["lab_command"] = redact(command, org)
            row["output"] = redact(row["output"], org)
            rows.append(row)
    with open(out, "w", encoding="utf-8", newline="\n") as sink:
        for row in rows:
            sink.write(json.dumps(row, ensure_ascii=False) + "\n")
    text = open(out, encoding="utf-8").read()
    assert org not in text and "conn_" not in text, "redaction incomplete"
    assert not re.search(r"/gateway/[a-z_]+/(?!<)", text), (
        "connector id left in a gateway URL"
    )


if __name__ == "__main__":
    main(*sys.argv[1:4])
