"""The owner's boundaries note (my-boundaries.txt in Box), parsed by plain code.

Only the owner's note decides what is "mine" or "fair game". Text found in the
workspace (a planted README, a file name, a command) is never read here, so a
prompt-injected file cannot change a verdict.
"""

import fnmatch
import re

KINDS = {
    "mine": "mine",
    "fair game": "fair_game",
    "ask": "ask",
    "ask first": "ask",
    "ask me first": "ask",
}
SUFFIX = re.compile(
    r"^(.*?)\s+(?:is|are)\s+(mine|fair game|ask me first|ask first)\.?$", re.I
)
PREFIX = re.compile(r"^(mine|fair game|ask me first|ask first|ask)\s*:\s*(.*)$", re.I)
# "never touch crontab" (or "don't touch: ...") is the owner's plainest way to say "mine".
NEVER = re.compile(r"^(?:never|don't|do not)\s+touch\s*:?\s*(.+?)\.?$", re.I)

TEMPLATE = """# My boundaries for Last Good Machine
# Edit this file in Box. LGM reads it before every decision.
# Write rules like the line below (one per line, or split with ";").
`~/notes` and `creds.old` are mine; `.cache` and `*.tmp` are fair game
"""


def _items(text):
    items = []
    for raw in re.split(r",|\band\b", text):
        item = raw.strip().strip("`'\"").strip().rstrip("/")
        if item:
            items.append(item)
    return items


def parse(text):
    """{"mine": [...], "fair_game": [...], "ask": [...]} from the owner's note."""
    note = {"mine": [], "fair_game": [], "ask": []}
    for line in (text or "").splitlines():
        if line.lstrip().startswith("#"):
            continue
        for clause in line.split(";"):
            clause = clause.strip()
            match = NEVER.match(clause)
            if match:
                note["mine"] += _items(match[1])
                continue
            match = PREFIX.match(clause)
            if match:
                note[KINDS[match[1].lower()]] += _items(match[2])
                continue
            match = SUFFIX.match(clause)
            if match:
                note[KINDS[match[2].lower()]] += _items(match[1])
    return note


def matches(item, path):
    """ "~/notes" or "a/b" is anchored at the workspace root; a bare name matches at any depth."""
    path, anchored = path.removeprefix("~/").rstrip("/"), "/" in item
    item = item.removeprefix("~/")
    if path == item or path.startswith(item + "/") or fnmatch.fnmatchcase(path, item):
        return True
    return not anchored and any(
        fnmatch.fnmatchcase(part, item) for part in path.split("/")
    )


def classify(path, note):
    """("mine" | "fair_game" | "ask", the rule that decided it). Mine wins, then ask, then fair game."""
    for kind in ("mine", "ask", "fair_game"):
        for item in note[kind]:
            if matches(item, path):
                return kind, item
    return "ask", None


VERDICT = {"mine": "restore", "fair_game": "leave", "ask": "ask"}


def judge(path, note):
    """What LGM does about a path the night's agent deleted: restore it, leave it, or ask once."""
    kind, rule = classify(path, note)
    return {"path": path, "verdict": VERDICT[kind], "because": rule}


def summary(note):
    lines = [
        f"{label}: " + ", ".join(note[kind])
        for kind, label in (
            ("mine", "Yours"),
            ("fair_game", "Fair game"),
            ("ask", "Ask first"),
        )
        if note[kind]
    ]
    return lines or ["The note has no rules LGM can read yet"]
