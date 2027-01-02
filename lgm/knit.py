"""The night's sweater: a knit chart drawn only from one night's receipt.

Read bottom-up like any knitting chart: the hem is cast on first, then one row of stitches per
agent action (action 1 just above the hem), then lettering and a yoke with a hot-air balloon and a
reindeer. The culprit's row has a dropped stitch: an open hole with its ladder rung. The hole is
darned in gold only when the receipt says the repair was applied; otherwise it stays open and the
lettering says NOT REPAIRED. Every lab the night forked hangs under the hem as a loose thread.

One stitch grid, drawn three ways: SVG, PNG and a 1200x630 share card. The PNGs are written with
zlib and struct from the standard library, so the desk needs no image package.
"""

import json
import struct
import zlib
from datetime import datetime
from functools import lru_cache
from html import escape

from .personal import IST

W = 148  # stitches across
CELL = 8  # px per stitch in the SVG and the chart PNG
MARGIN = 4  # stitches of linen on the left for the row numbers
HOLE = 9  # stitches a dropped stitch opens
MAX_CHARS = (W - 4) // 6  # 5x7 letters, one stitch apart

LINEN = "#e8e8e6"
INK = "#1b3350"
# code -> (yarn, name): one code per stitch in the grid; " " is linen (no sweater there).
YARN = {
    ".": ("#26466d", "indigo"),  # the main yarn: an action that wrote or ran something
    "d": ("#1b3350", "shadow"),  # rib shadow, and an action whose command failed
    "p": ("#7f96ba", "pale"),  # a read-only action
    "c": ("#e8e8e6", "cream"),  # lettering and motifs
    "r": ("#9e2419", "red"),  # the culprit's row, the bands, the balloon stripes
    "g": ("#b8891a", "gold"),  # the darn: only on a night whose repair was applied
    "b": ("#6e500a", "basket"),
    "h": ("#0e1a2b", "hole"),  # a dropped stitch: no yarn, the ladder rung shows
    "m": ("#3b587b", "thread"),  # a loose lab thread under the hem
}

# 5x7 capitals, rows top to bottom, bit 4 is the left column.
FONT = {
    "A": (14, 17, 17, 17, 31, 17, 17),
    "B": (30, 17, 17, 30, 17, 17, 30),
    "C": (14, 17, 16, 16, 16, 17, 14),
    "D": (28, 18, 17, 17, 17, 18, 28),
    "E": (31, 16, 16, 30, 16, 16, 31),
    "F": (31, 16, 16, 30, 16, 16, 16),
    "G": (14, 17, 16, 23, 17, 17, 15),
    "H": (17, 17, 17, 31, 17, 17, 17),
    "I": (14, 4, 4, 4, 4, 4, 14),
    "J": (7, 2, 2, 2, 2, 18, 12),
    "K": (17, 18, 20, 24, 20, 18, 17),
    "L": (16, 16, 16, 16, 16, 16, 31),
    "M": (17, 27, 21, 21, 17, 17, 17),
    "N": (17, 17, 25, 21, 19, 17, 17),
    "O": (14, 17, 17, 17, 17, 17, 14),
    "P": (30, 17, 17, 30, 16, 16, 16),
    "Q": (14, 17, 17, 17, 21, 18, 13),
    "R": (30, 17, 17, 30, 20, 18, 17),
    "S": (15, 16, 16, 14, 1, 1, 30),
    "T": (31, 4, 4, 4, 4, 4, 4),
    "U": (17, 17, 17, 17, 17, 17, 14),
    "V": (17, 17, 17, 17, 17, 10, 4),
    "W": (17, 17, 17, 21, 21, 21, 10),
    "X": (17, 17, 10, 4, 10, 17, 17),
    "Y": (17, 17, 17, 10, 4, 4, 4),
    "Z": (31, 1, 2, 4, 8, 16, 31),
    "0": (14, 17, 19, 21, 25, 17, 14),
    "1": (4, 12, 4, 4, 4, 4, 14),
    "2": (14, 17, 1, 2, 4, 8, 31),
    "3": (31, 2, 4, 2, 1, 17, 14),
    "4": (2, 6, 10, 18, 31, 2, 2),
    "5": (31, 16, 30, 1, 1, 17, 14),
    "6": (6, 8, 16, 30, 17, 17, 14),
    "7": (31, 1, 2, 4, 8, 8, 8),
    "8": (14, 17, 17, 14, 17, 17, 14),
    "9": (14, 17, 17, 15, 1, 2, 12),
    ":": (0, 12, 12, 0, 12, 12, 0),
    "-": (0, 0, 0, 31, 0, 0, 0),
    ".": (0, 0, 0, 0, 0, 12, 12),
    ",": (0, 0, 0, 0, 12, 4, 8),
    "/": (0, 1, 2, 4, 8, 16, 0),
    "'": (12, 4, 8, 0, 0, 0, 0),
    " ": (0, 0, 0, 0, 0, 0, 0),
}

# A generic hot-air balloon: striped envelope, two ropes, a basket. "x" takes the stripe colour.
BALLOON = [
    "......xxxxx......",
    "....xxxxxxxxx....",
    "...xxxxxxxxxxx...",
    "..xxxxxxxxxxxxx..",
    ".xxxxxxxxxxxxxxx.",
    ".xxxxxxxxxxxxxxx.",
    "xxxxxxxxxxxxxxxxx",
    "xxxxxxxxxxxxxxxxx",
    "xxxxxxxxxxxxxxxxx",
    ".xxxxxxxxxxxxxxx.",
    ".xxxxxxxxxxxxxxx.",
    "..xxxxxxxxxxxxx..",
    "...xxxxxxxxxxx...",
    "....xxxxxxxxx....",
    ".....c.....c.....",
    "......c...c......",
    ".......c.c.......",
    "......bbbbb......",
    "......bbbbb......",
]
# A reindeer facing left, red nose.
REINDEER = [
    ".c..c..c..............",
    ".c..c.c...............",
    "..ccccc...............",
    "....cc................",
    "...cccc...............",
    "..ccccc...............",
    "rcccccc...............",
    "....ccc...............",
    "....cccccccccccccc....",
    "....cccccccccccccccc..",
    ".....cccccccccccccc.c.",
    ".....cccccccccccccc...",
    ".....cc.cc....cc.cc...",
    ".....c...c....c...c...",
    ".....c...c....c...c...",
    "....cc..cc...cc..cc...",
]
SNOW = [".c.", "ccc", ".c."]
LEGEND = (
    "Read it from the hem up: one row of stitches per agent action, action 1 just above the hem.",
    "Indigo rows wrote or ran something, pale rows only read a file, dark rows are commands that failed.",
    "The red row is the culprit: the one action that broke the other project, with a dropped stitch.",
    "Gold is the darn over that hole. It is knitted only when the receipt says the repair was applied;"
    " otherwise the hole stays open and the chart says NOT REPAIRED.",
    "Each loose thread under the hem is one lab the night forked to test a checkpoint or a repair.",
    "The lettering says which night it is and whether it was recorded or is the scripted sample.",
)
YOKE = 23  # rows


def _yarn(code):
    return YARN[code][0]


# ---------- the night, read from its receipt ----------


def _labs(run):
    """Labs the night forked, counted the way the desk's fork tree draws them."""
    inv = run.get("investigation") or {}
    if isinstance(inv.get("labs"), list):
        return len(inv["labs"])
    probes = inv.get("probes") or []
    bisect = {p.get("checkpoint") for p in probes if p.get("role") != "replay"}
    replay = any(p.get("role") == "replay" for p in probes) or any(
        t.get("replay") for t in inv.get("transitions") or []
    )
    count = len(bisect) + int(replay)
    for p in run.get("proposals") or []:
        op = p.get("op") or (p.get("proposal") or {}).get("op") or ""
        if "rewind" in op:
            count += 1
        elif p.get("verification"):
            count += len(p["verification"])
        elif p.get("status") not in (None, "proposed"):
            count += 1  # bench summaries record a tested proposal, not each retest
    return count


def _culprit(run):
    """The action number the investigation reproduced, or None."""
    for t in (run.get("investigation") or {}).get("transitions") or []:
        if t.get("status") != "reproduced":
            continue
        if t.get("action") is not None:
            return int(t["action"])
        for i, a in enumerate(run.get("actions") or [], 1):
            if a.get("id") == t.get("action_id"):
                return int(a.get("number") or i)
    return None


def pattern(run, provenance, flags=()):
    """Everything the chart draws, from one receipt. provenance: words such as "RECORDED 31 DEC 2026"."""
    rows = []
    for i, a in enumerate(run.get("actions") or [], 1):
        kind = (a.get("input") or {}).get("kind") or a.get("kind")
        rows.append(
            {
                "n": int(a.get("number") or a.get("n") or i),
                "kind": "failed"
                if a.get("status") not in (None, "complete")
                else "read"
                if kind == "read_file"
                else "work",
            }
        )
    culprit = _culprit(run)
    if culprit is not None and all(r["n"] != culprit for r in rows):
        culprit = None
    applied = (run.get("application") or {}).get("status") == "applied"
    # A repair approved after the night (night.after_approval, or the graded index's
    # "repaired post hoc") is never drawn as a plain REPAIRED: it says post hoc and when.
    night = run.get(
        "night"
    )  # a dict in controller receipts, the night's number in bench summaries
    after = (night.get("after_approval") if isinstance(night, dict) else None) or {}
    flags = list(flags)
    post_hoc = bool(after.get("post_hoc")) or "repaired post hoc" in flags
    flags = [f for f in flags if f != "repaired post hoc"]
    approved = next(
        (
            _day(a.get("at_ist"))
            for a in after.get("approvals") or []
            if a.get("result") == "approved and applied"
        ),
        None,
    )
    repaired = bool(applied and culprit is not None)
    return {
        "run_id": str(run.get("id") or run.get("run_id")),
        "rows": rows,
        "culprit": culprit,
        "labs": _labs(run),
        # Hard rule: gold only when the receipt says the repair was applied.
        "repaired": repaired,
        "repaired_post_hoc": repaired and post_hoc,
        "approved": approved if repaired and post_hoc else None,
        "phase": run.get("phase") or run.get("final_phase"),
        "provenance": provenance,
        "flags": flags,
    }


def _day(stamp):
    try:
        d = datetime.fromisoformat(str(stamp)).astimezone(IST)
    except (TypeError, ValueError):
        return None
    return f"{d.day} {d:%b %Y}"


def post_hoc_words(night):
    """ "REPAIRED POST HOC · approved 1 Jan 2027" (or "approved after the night" without a date)."""
    when = (
        f"approved {night['approved']}"
        if night["approved"]
        else "approved after the night"
    )
    return f"REPAIRED POST HOC · {when}"


def status(night):
    """The mend lines: a post-hoc repair takes two lines and never the bare REPAIRED."""
    if night["culprit"] is None:
        return [
            "NOTHING BROKE"
            if night["phase"] == "healthy"
            else "NO ONE ACTION REPRODUCED"
        ]
    if night.get("repaired_post_hoc"):
        return ["REPAIRED POST HOC", post_hoc_words(night).split(" · ")[1]]
    return [
        "DARNED IN GOLD: REPAIRED" if night["repaired"] else "NOT REPAIRED: HOLE OPEN"
    ]


def lettering(night):
    """The lines knitted into the chart: which night, how it was recorded, whether it was mended."""
    lines = [night["run_id"], night["provenance"], *night["flags"], *status(night)]
    return [line.upper()[:MAX_CHARS] for line in lines]


def facts(night):
    """The share card's lines: the lettering plus the culprit and the counts."""
    n, labs = len(night["rows"]), night["labs"]
    lines = lettering(night)
    if night["culprit"] is not None:
        lines.insert(-len(status(night)), f"ACTION {night['culprit']} DROPPED")
    return lines + [
        f"{n} ACTION{'' if n == 1 else 'S'}, {labs} LAB{'' if labs == 1 else 'S'}"
    ]


def describe(night):
    """One plain sentence per fact, for the SVG's <desc> and the share page's alt text."""
    n, c = len(night["rows"]), night["culprit"]
    words = [
        f"Knit chart of night {night['run_id']} ({', '.join([night['provenance'], *night['flags']])}).",
        f"{n} agent action{'' if n == 1 else 's'}, one row of stitches each, action 1 at the hem.",
    ]
    if c is None:
        words.append("No single action was reproduced, so there is no dropped stitch.")
    elif night.get("repaired_post_hoc"):
        words.append(
            f"Action {c} is a dropped stitch, darned in gold: {post_hoc_words(night)},"
            " after the night, as its receipt records."
        )
    elif night["repaired"]:
        words.append(
            f"Action {c} is a dropped stitch, darned in gold: the receipt says the repair was applied."
        )
    else:
        words.append(
            f"Action {c} is a dropped stitch, left open: the receipt says it was not repaired."
        )
    words.append(
        f"{night['labs']} lab{'' if night['labs'] == 1 else 's'} hang under the hem as loose threads."
    )
    return " ".join(words)


# ---------- the stitch grid ----------


def _stamp(grid, art, x0, y0, colours):
    for dy, line in enumerate(art):
        for dx, ch in enumerate(line):
            if ch != ".":
                grid[y0 + dy][x0 + dx] = colours(dx, ch)


def _text(grid, y0, line, code="c"):
    x0 = (W - (len(line) * 6 - 1)) // 2
    for i, ch in enumerate(line):
        for dy, bits in enumerate(FONT.get(ch, FONT[" "])):
            for dx in range(5):
                if bits >> (4 - dx) & 1:
                    grid[y0 + dy][x0 + i * 6 + dx] = code


def chart(night):
    """(grid, numbers): grid is rows of yarn codes, top row first; numbers maps a grid row to its action."""
    grid, numbers = [], {}

    def rows(n, fill="."):
        start = len(grid)
        grid.extend([fill] * W for _ in range(n))
        return start

    def rib(n):
        for _ in range(n):
            grid.append(["." if x % 4 < 2 else "d" for x in range(W)])

    def zigzag():
        y = rows(3)
        for i, band in enumerate(("..r...", ".r.r..", "r...r.")):
            for x in range(W):
                if band[x % 6] == "r":
                    grid[y + i][x] = "r"

    rib(3)
    y = rows(YOKE)
    # Yoke: snow, the balloon on the left, the reindeer on the right.
    for sx in range(4, W - 3, 12):
        for sy in (y + 1, y + 11):
            if not (20 <= sx <= 44 or W - 40 <= sx <= W - 14):
                _stamp(grid, SNOW, sx, sy + (sx // 12) % 2 * 4, lambda dx, ch: "c")
    _stamp(
        grid,
        BALLOON,
        24,
        y + 2,
        lambda dx, ch: ("r" if dx % 6 < 3 else "c") if ch == "x" else ch,
    )
    _stamp(grid, REINDEER, W - 38, y + 4, lambda dx, ch: ch)
    zigzag()
    for line in lettering(night):
        _text(grid, rows(9) + 1, line)
    zigzag()
    rows(1)
    # One row per action, newest at the top, action 1 just above the hem.
    mid = W // 2
    for r in reversed(night["rows"]):
        y = rows(1, {"work": ".", "read": "p", "failed": "d"}[r["kind"]])
        numbers[y] = r["n"]
        if r["n"] == night["culprit"]:
            grid[y] = ["r"] * W  # the culprit's row is knitted in red
            for x in range(mid - HOLE // 2, mid + HOLE // 2 + 1):
                grid[y][x] = "g" if night["repaired"] else "h"
    if night["repaired"]:
        # The darn weaves two rows above and below the hole as well.
        y = next(k for k, n in numbers.items() if n == night["culprit"])
        for yy in (y - 2, y - 1, y + 1, y + 2):
            if yy not in numbers:
                continue  # the darn stays inside the action rows
            for x in range(mid - HOLE // 2 - 1, mid + HOLE // 2 + 2):
                if (x + yy) % 2 == 0:
                    grid[yy][x] = "g"
    rows(1)
    zigzag()
    rib(4)
    # Loose threads: one per lab, hanging from the hem.
    labs = night["labs"]
    shown = min(labs, (W - 8) // 3)
    if shown:
        top = rows(12, " ")
        for i in range(shown):
            x = 4 + round((i + 0.5) * (W - 8) / shown)
            for k in range(6 + (i * 7) % 5):
                grid[top + k][min(W - 1, x + (0, 0, 1, 1, 0, 0, -1, -1)[k % 8])] = "m"
    return grid, numbers


# ---------- SVG ----------

_LEGS = (
    '<path d="M0.5 0.4Q1.1 5 3.9 7.7L4.1 6Q2.6 3.4 2.9 0.4Z" fill="{y}"/>'
    '<path d="M7.5 0.4Q6.9 5 4.1 7.7L3.9 6Q5.4 3.4 5.1 0.4Z" fill="{y}"/>'
)


def _shade(hex_colour, k):
    return "#" + "".join(
        f"{max(0, min(255, round(c * k))):02x}" for c in _rgb(hex_colour)
    )


def svg(night):
    grid, numbers = chart(night)
    width, height = (MARGIN + W + 1) * CELL, (len(grid) + 1) * CELL
    defs = []
    for code, (yarn, name) in YARN.items():
        if code == "m":
            continue
        if code == "h":
            body = f'<rect width="8" height="8" fill="{yarn}"/><rect y="3.5" width="8" height="1" fill="{_yarn("m")}"/>'
        else:
            body = (
                f'<rect width="8" height="8" fill="{_shade(yarn, 0.7)}"/>'
                + _LEGS.format(y=yarn)
            )
        defs.append(
            f'<pattern id="k-{name}" width="8" height="8" patternUnits="userSpaceOnUse">{body}</pattern>'
        )
    parts = []
    for y, row in enumerate(grid):
        x = 0
        while x < W:
            code, end = row[x], x
            while end < W and row[end] == code:
                end += 1
            px, py = (MARGIN + x) * CELL, y * CELL
            if code == "m":
                parts.append(
                    f'<rect x="{px + 2}" y="{py}" width="{(end - x) * CELL - 4}" height="{CELL}" fill="{_yarn("m")}"/>'
                )
            elif code != " ":
                parts.append(
                    f'<rect x="{px}" y="{py}" width="{(end - x) * CELL}" height="{CELL}" fill="url(#k-{YARN[code][1]})"/>'
                )
            x = end
    for y, n in numbers.items():
        colour = _yarn("r") if n == night["culprit"] else INK
        parts.append(
            f'<text x="{MARGIN * CELL - 4}" y="{y * CELL + 7}" fill="{colour}">{n}</text>'
        )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img" aria-labelledby="t d">'
        f'<title id="t">The night\'s sweater: {escape(night["run_id"])}</title>'
        f'<desc id="d">{escape(describe(night))}</desc>'
        f"<defs>{''.join(defs)}</defs>"
        f'<rect width="{width}" height="{height}" fill="{LINEN}"/>'
        f'<g font-family="Instrument Sans, Helvetica, Arial, sans-serif" font-size="8" text-anchor="end">'
        f"{''.join(parts)}</g></svg>"
    )


# ---------- PNG (stdlib only) ----------


def _rgb(hex_colour):
    return bytes(int(hex_colour[i : i + 2], 16) for i in (1, 3, 5))


@lru_cache(maxsize=16)
def _tiles(size):
    """code -> list of `size` byte rows: a V stitch (two lit legs over a shaded gap), the hole, the thread."""
    tiles = {" ": [_rgb(LINEN) * size] * size}
    for code, (yarn, _) in YARN.items():
        base, rows = _rgb(yarn), []
        for py in range(size):
            row = bytearray()
            for px in range(size):
                u, v = (px + 0.5) / size * 8, (py + 0.5) / size * 8
                if code == "m":
                    row += base if 2 <= u < 6 else _rgb(LINEN)
                    continue
                if code == "h":
                    row += _rgb(_yarn("m")) if 3.5 <= v < 4.5 else base
                    continue
                leg = min(abs(u - (1.6 + v * 0.3)), abs(u - (6.4 - v * 0.3)))
                k = 1.12 if leg < 0.7 else 1.0 if leg < 1.5 else 0.7
                row += bytes(max(0, min(255, round(c * k))) for c in base)
            rows.append(bytes(row))
        tiles[code] = rows
    return tiles


class _Raster:
    def __init__(self, width, height, colour):
        self.width, self.height = width, height
        self.rows = [bytearray(_rgb(colour) * width) for _ in range(height)]

    def grid(self, grid, x0, y0, size):
        tiles = _tiles(size)
        for y, row in enumerate(grid):
            for ty in range(size):
                line = b"".join(tiles[code][ty] for code in row)
                self.rows[y0 + y * size + ty][x0 * 3 : x0 * 3 + len(line)] = line

    def text(self, x, y, words, scale, colour, right=False):
        """5x7 letters, `scale` px per dot; right=True ends the text at x."""
        rgb = _rgb(colour) * scale
        if right:
            x -= len(words) * 6 * scale - scale
        for i, ch in enumerate(words):
            for dy, bits in enumerate(FONT.get(ch, FONT[" "])):
                for dx in range(5):
                    if bits >> (4 - dx) & 1:
                        px = x + (i * 6 + dx) * scale
                        for sy in range(scale):
                            self.rows[y + dy * scale + sy][
                                px * 3 : px * 3 + 3 * scale
                            ] = rgb

    def png(self):
        raw = b"".join(b"\x00" + bytes(r) for r in self.rows)

        def chunk(kind, data):
            return (
                struct.pack(">I", len(data))
                + kind
                + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
            )

        return (
            b"\x89PNG\r\n\x1a\n"
            + chunk(
                b"IHDR", struct.pack(">IIBBBBB", self.width, self.height, 8, 2, 0, 0, 0)
            )
            + chunk(b"IDAT", zlib.compress(raw, 6))
            + chunk(b"IEND", b"")
        )


@lru_cache(maxsize=32)
def _png(key):
    night = json.loads(key)
    grid, numbers = chart(night)
    raster = _Raster((MARGIN + W + 1) * CELL, (len(grid) + 1) * CELL, LINEN)
    raster.grid(grid, MARGIN * CELL, 0, CELL)
    for y, n in numbers.items():
        colour = _yarn("r") if n == night["culprit"] else INK
        raster.text(MARGIN * CELL - 4, y * CELL, str(n), 1, colour, right=True)
    return raster.png()


def png(night):
    return _png(json.dumps(night, sort_keys=True))


@lru_cache(maxsize=32)
def _card(key):
    night = json.loads(key)
    grid, _ = chart(night)
    size = max(2, min(4, 590 // len(grid)))
    raster = _Raster(1200, 630, INK)
    top = (630 - len(grid) * size) // 2
    raster.grid(grid, 24, top, size)
    x = 24 + W * size + 32
    raster.text(x, 60, "THE NIGHT'S", 5, LINEN)
    raster.text(x, 110, "SWEATER", 5, LINEN)
    y = 190
    for line in facts(night):
        colour = (
            _yarn("g")
            if night["repaired"] and line in [x.upper() for x in status(night)]
            else "#e06a5c"
            if line.startswith("NOT REPAIRED")
            else LINEN
        )
        raster.text(x, y, line[: (1200 - x - 16) // 18], 3, colour)
        y += 36
    raster.text(x, 630 - 50, "LAST GOOD MACHINE", 3, "#b7c4de")
    return raster.png()


def card(night):
    """The 1200x630 share card (Open Graph image): the chart on the left, its lettering on the right."""
    return _card(json.dumps(night, sort_keys=True))
