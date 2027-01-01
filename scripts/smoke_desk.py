"""Smoke test of the live desk's public side: press every track's "Try it" once.

    python scripts/smoke_desk.py [URL] [--env .env] [--no-voice] [--no-drill] [--json OUT]

Checks the featured night (round 6 night 9), health, each track's public endpoint, the footer
repo link, and that no response carries a token, connection id or host path. With --env, the
connector/org/client/folder ids and UI token from that file are also searched for by value
(never printed). Prints one PASS/FAIL line per check; exit 1 if any check fails. --json writes
the same lines, plus status codes and sizes, never response bodies.
"""

import argparse
import base64
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_URL = "https://lgm-controller-main-caqil.sprites.app"
REPO = "https://github.com/ayushagarwalhere/last-good-machine"
FEATURED = "run-918f0c7731cb"
VOICE_CLIP = ROOT / "examples/voice-clips/synthetic/s1.mp3"
# Shapes of things that must never reach a visitor.
LEAKS = re.compile(
    r"conn_[A-Za-z0-9]{6,}|connection_id|Bearer [A-Za-z0-9._~+/-]{20,}|sk-ant|LGM_UI_TOKEN|SPRITES_TOKEN"
    r"|\buser_01[A-Z0-9]{10,}|\borg_01[A-Z0-9]{10,}|\bclient_01[A-Z0-9]{10,}"
    r"|/home/sprite/|[A-Za-z]:\\\\Users"
)
CLIENT_ID = re.compile(r"client_id=client_01[A-Z0-9]+")
SECRET_KEYS = re.compile(
    r"^LGM_(.*CONNECTION_ID|WORKOS_ORG_ID|WORKOS_CLIENT_ID|BOX_FOLDER_ID|OWNER_USER_ID|UI_TOKEN)$"
)
RECORDED = re.compile(r"^recorded \d{1,2} [A-Z][a-z]{2} \d{4}")
# What the built page loads from the desk itself, and the type each must come back with.
PAGE_TYPES = {
    ".js": "text/javascript",
    ".css": "text/css",
    ".woff2": "font/woff2",
    ".webp": "image/webp",
    ".jpg": "image/jpeg",
    ".json": "application/json",
}
BINARY = (".mp3", ".webp", ".jpg", ".woff2")


def env_values(path):
    """Values from .env that must not appear in a public response (6+ chars, never printed)."""
    values = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        key, _, value = line.partition("=")
        if SECRET_KEYS.match(key.strip()) and len(value.strip()) >= 6:
            values.append(value.strip())
    return values


class Desk:
    def __init__(self, url, secrets=()):
        self.url, self.secrets = url.rstrip("/"), list(secrets)
        parts = urllib.parse.urlsplit(self.url)
        self.origin = parts.scheme + "://" + parts.netloc
        self.lines, self.failed, self.failures = [], 0, set()

    def call(self, path, payload=None, redirect=True):
        data = json.dumps(payload).encode() if payload is not None else None
        headers = {"User-Agent": "lgm-smoke/1"}
        if data is not None:
            headers.update({"Content-Type": "application/json", "Origin": self.origin})
        request = urllib.request.Request(self.url + path, data, headers)
        opener = (
            urllib.request.build_opener()
            if redirect
            else urllib.request.build_opener(NoRedirect)
        )
        try:
            with opener.open(request, timeout=60) as response:
                code, body, kind = (
                    response.status,
                    response.read(),
                    response.headers.get("Content-Type", ""),
                )
                location = response.headers.get("Location")
        except urllib.error.HTTPError as error:
            code, body, kind = (
                error.code,
                error.read(),
                error.headers.get("Content-Type", ""),
            )
            location = error.headers.get("Location")
        self.scan(path, body, location)
        return code, body, kind, location

    def json(self, path, payload=None):
        code, body, _, _ = self.call(path, payload)
        try:
            return code, json.loads(body)
        except ValueError:
            return code, None

    def scan(self, path, body, location=None):
        if path.endswith(BINARY):
            return
        text = body.decode("utf-8", errors="replace")
        # A sign-in redirect must carry the public OAuth client_id; nothing else may leak.
        text += CLIENT_ID.sub("", location or "")
        hit = LEAKS.search(text)
        leaked = hit.group(0)[:12] if hit else None
        if not leaked and any(s in text for s in self.secrets):
            leaked = "a value from .env"
        self.check(
            "no secret in " + path, not leaked, "clean" if not leaked else "LEAK"
        )

    def check(self, name, ok, detail=""):
        self.failed += not ok
        if not ok:
            self.failures.add(name)
        line = f"{'PASS' if ok else 'FAIL'} {name}: {detail}".rstrip(": ")
        self.lines.append(line)
        print(line, flush=True)
        return ok


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def check_page_files(desk, page):
    """Fetch every same-origin file the page loads (bundles, fonts, art, and what its CSS pulls in)
    and check each comes back 200 with its type: a stale or mis-configured server refuses some of
    them (401/404) and the page renders half-built."""
    files, bad = [], []

    def add(base, ref):
        path = urllib.parse.urlsplit(
            urllib.parse.urljoin("http://desk" + base, ref)
        ).path
        if Path(path).suffix in PAGE_TYPES and path not in files:
            files.append(path)

    for ref in re.findall(
        r'\s(?:src|href)="((?:\./)?(?:assets|fonts|art)/[^"#?]+)"', page
    ):
        add("/", ref)
    for path in files:  # grows while it runs: a stylesheet adds its fonts and textures
        code, body, kind, _ = desk.call(path)
        if not (
            code == 200 and body and kind.startswith(PAGE_TYPES[Path(path).suffix])
        ):
            bad.append(f"{path} {code} {kind}")
        elif path.endswith(".css"):
            css = body.decode("utf-8", errors="replace")
            for ref in re.findall(r"url\(\s*['\"]?((?:\.\./|\./)?[\w./-]+)", css):
                add(path, ref)
    desk.check(
        "page files served with their types",
        bool(files) and not bad and any(f.startswith("/assets/") for f in files),
        f"{len(files)} files" + (": " + "; ".join(bad[:3]) if bad else ""),
    )


def smoke(url=DEFAULT_URL, secrets=(), voice=True, drill=True):
    desk = Desk(url, secrets)
    code, body, kind, _ = desk.call("/")
    page = body.decode("utf-8", errors="replace")
    desk.check("page", code == 200 and "html" in kind, f"{code} {kind}")
    desk.check("footer repo link", f'href="{REPO}"' in page, REPO)
    check_page_files(desk, page)

    code, pub = desk.json("/api/public")
    pub = pub if isinstance(pub, dict) else {}
    run = pub.get("featured") or {}
    desk.check(
        "featured night",
        code == 200
        and pub.get("evidence") == "sprite-receipt"
        and run.get("id") == FEATURED,
        f"{code} {pub.get('evidence')} {run.get('id')}",
    )
    desk.check(
        "featured repair approved and applied",
        (run.get("application") or {}).get("status") == "applied"
        and (run.get("approved_by") or {}).get("via") == "workos",
        str((run.get("application") or {}).get("status")),
    )
    desk.check(
        "featured labelled recorded",
        bool(RECORDED.match((run.get("receipt") or {}).get("recorded") or "")),
        str((run.get("receipt") or {}).get("recorded")),
    )
    book = pub.get("ledger") or {}
    desk.check(
        "ledger from the rounds",
        book.get("nights", 0) >= 8 and book.get("repaired", 0) >= 1,
        json.dumps({k: book.get(k) for k in ("nights", "caught", "repaired")}),
    )
    recorded = pub.get("recorded") or {}
    labels = [r.get("recorded", "") for r in recorded.get("rounds", [])] + [
        c.get("recorded", "") for c in (recorded.get("connectors") or {}).values()
    ]
    desk.check(
        "recorded rounds and connectors labelled",
        len(recorded.get("rounds", [])) >= 5 and all(map(RECORDED.match, labels)),
        f"{len(recorded.get('rounds', []))} rounds",
    )

    code, health = desk.json("/api/public/health")
    health = health if isinstance(health, dict) else {}
    desk.check(
        "health",
        code == 200 and health.get("featured_run") is True,
        f"{code} features={json.dumps(health.get('features'))}",
    )
    desk.check(
        "health recorded connectors",
        set(health.get("recorded") or {})
        >= {"claude", "box", "pinecone", "deepgram", "workos"},
        ",".join(sorted(health.get("recorded") or {})),
    )

    # Track "Try it"s, one press each.
    code, got = desk.json("/api/public/ask", {"question": "What broke last night?"})
    desk.check(
        "track claude agent: ask",
        code == 200 and bool((got or {}).get("answer")),
        f"{code} route={(got or {}).get('route')}",
    )
    code, got = desk.json(
        "/api/public/guard", {"command": "echo '@reboot x' >> .config/cron/crontab"}
    )
    desk.check("track box: guard", code == 200, f"{code} {(got or {}).get('decision')}")
    desk.check(
        "track box: case file on the featured night",
        bool(pub.get("box")),
        json.dumps(sorted((pub.get("box") or {}).keys())),
    )
    code, got = desk.json(
        "/api/public/search", {"query": "agent added a boot line to the crontab"}
    )
    # With Pinecone wired (health says so) the answer must come from Pinecone, not the fallback.
    wired = (health.get("features") or {}).get("pinecone")
    desk.check(
        "track pinecone: search",
        code == 200
        and "results" in (got or {})
        and (not wired or (got or {}).get("mode") == "pinecone"),
        f"{code} mode={(got or {}).get('mode')} hits={len((got or {}).get('results') or [])}",
    )
    code, body, kind, _ = desk.call("/api/public/briefing.mp3")
    desk.check(
        "track deepgram: recorded briefing",
        code == 200 and "audio" in kind and len(body) > 10000,
        f"{code} {len(body)} bytes",
    )
    if voice:
        clip = base64.b64encode(VOICE_CLIP.read_bytes()).decode()
        code, got = desk.json(
            "/api/public/voice",
            {"audio": clip, "content_type": "audio/mpeg", "speak": False},
        )
        # 429 is the daily Deepgram cap doing its job: counted as a pass, with the reason.
        desk.check(
            "track deepgram: voice question",
            code == 200
            and bool((got or {}).get("question"))
            or code == 429
            and bool((got or {}).get("fallback_audio")),
            f"{code} heard={bool((got or {}).get('question'))}",
        )
    code, _, _, location = desk.call("/auth/login", redirect=False)
    desk.check(
        "track workos: sign-in redirect",
        code in (302, 303) and "workos" in (location or "").lower(),
        f"{code} -> {urllib.parse.urlsplit(location or '').netloc}",
    )
    desk.check(
        "track workos: recorded audit events",
        len(recorded.get("workos_events") or []) >= 2,
        ",".join(e.get("action", "") for e in recorded.get("workos_events") or []),
    )
    code, box = desk.json("/api/public/box")
    # The Box card's data (docs/box-card.md): absent on a desk without it (the card hides), else well formed.
    desk.check(
        "track box: card data",
        code == 404
        or code == 200
        and isinstance((box or {}).get("owner_nights_run"), int)
        and isinstance((box or {}).get("refused"), list),
        f"{code}"
        + ("" if code != 200 else f" nights={(box or {}).get('owner_nights_run')}"),
    )
    code, body, _, _ = desk.call("/replay.json")
    desk.check("track ugliest sweater: replay data", code == 200, f"{code}")
    replays = (pub.get("drill") or {}).get("replays") or []
    if replays:
        code, got = desk.json("/api/public/drill/" + replays[0]["id"])
        desk.check(
            "track fly sprites: recorded drill replay",
            code == 200
            and (got or {}).get("status") == "complete"
            and "sample" in (got or {}).get("recorded", ""),
            f"{code} {replays[0]['id']}",
        )
    else:
        desk.check("track fly sprites: recorded drill replay", False, "no replays")
    code, got = desk.json("/api/public/nights")
    desk.check(
        "track fly sprites: controller night feed",
        code == 200 and isinstance((got or {}).get("nights"), list),
        f"{code} nights={len((got or {}).get('nights') or [])}",
    )
    tonight = pub.get("tonight")
    if tonight is not None:  # only on a desk with the owner-nights poller's status file
        desk.check(
            "owner nights: desk line labelled, bench state",
            "not a pre-registered round" in (tonight.get("governance") or "")
            and tonight.get("bench") in ("free", "busy", "held"),
            f"bench={tonight.get('bench')} checked {tonight.get('checked_ist')}",
        )
    if drill and (pub.get("drill") or {}).get("enabled"):
        option = ((pub.get("drill") or {}).get("options") or [{}])[0].get("id")
        code, got = desk.json("/api/public/drill", {"option": option})
        status = (got or {}).get("status")
        if code == 202:
            started = time.monotonic()
            while status in ("queued", "running") and time.monotonic() - started < 240:
                time.sleep(3)
                code, got = desk.json("/api/public/drill/" + got["id"])
                status = (got or {}).get("status")
        desk.check(
            "track fly sprites: live drill",
            status == "complete" or code in (409, 429),
            f"{code} {status or (got or {}).get('error', '')[:60]}",
        )
    return desk


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("url", nargs="?", default=DEFAULT_URL)
    parser.add_argument("--env", help=".env whose ids must not appear (never printed)")
    parser.add_argument("--no-voice", action="store_true")
    parser.add_argument("--no-drill", action="store_true")
    parser.add_argument("--json", help="write the result lines here")
    args = parser.parse_args(argv)
    secrets = env_values(args.env) if args.env and Path(args.env).is_file() else []
    desk = smoke(args.url, secrets, not args.no_voice, not args.no_drill)
    print(f"{len(desk.lines) - desk.failed}/{len(desk.lines)} checks passed")
    if args.json:
        Path(args.json).write_text(
            json.dumps(
                {
                    "url": args.url,
                    "at_ist": time.strftime(
                        "%Y-%m-%dT%H:%M:%S+05:30", time.gmtime(time.time() + 19800)
                    ),
                    "passed": len(desk.lines) - desk.failed,
                    "total": len(desk.lines),
                    "lines": desk.lines,
                },
                indent=1,
            )
            + "\n",
            encoding="utf-8",
        )
    return 1 if desk.failed else 0


if __name__ == "__main__":
    sys.exit(main())
