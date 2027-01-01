"""`lgm doctor`: read-only checks that a new machine can run LGM, each with a plain fix."""

import json
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

from .integrations import DESK_URL


def find_flyctl(settings):
    home = Path.home() / ".fly" / "bin"
    for candidate in (
        settings.get("FLY"),
        shutil.which("flyctl"),
        shutil.which("fly"),
        str(home / "flyctl.exe"),
        str(home / "flyctl"),
    ):
        if candidate and Path(candidate).is_file():
            return candidate
    return None


def fetch_json(url):
    request = urllib.request.Request(url, headers={"User-Agent": "lgm-doctor"})
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.loads(response.read())


def check(name, ok, detail, fix=None):
    return {"check": name, "ok": ok, "detail": detail, "fix": None if ok else fix}


def diagnose(state, settings, run=subprocess.run, fetch=fetch_json, version=None):
    version = version or sys.version_info
    results = [
        check(
            "python",
            tuple(version[:2]) >= (3, 11),
            "Python " + ".".join(map(str, version[:3])),
            "Install Python 3.11 or newer, then reinstall: pipx install --force git+https://github.com/ayushagarwalhere/last-good-machine",
        )
    ]
    fly = find_flyctl(settings)
    results.append(
        check(
            "flyctl",
            bool(fly),
            "found" if fly else "not found on PATH or in ~/.fly/bin",
            "Install flyctl: https://fly.io/docs/flyctl/install/ (or set FLY=<path to flyctl>)",
        )
    )
    if fly:
        try:
            done = run(
                [fly, "auth", "whoami"], capture_output=True, text=True, timeout=30
            )
            signed_in = done.returncode == 0
        except (OSError, subprocess.SubprocessError):
            signed_in = False
        # Never print whoami's output: it is the account email.
        results.append(
            check(
                "fly login",
                signed_in,
                "signed in" if signed_in else "not signed in",
                f'Run "{fly}" auth login',
            )
        )
    desk = (settings.get("LGM_DESK_URL") or DESK_URL).rstrip("/")
    try:
        health = fetch(desk + "/api/public/health")
        connectors = health.get("connectors") or {}
        broken = sorted(k for k, v in connectors.items() if v.get("ok") is False)
        detail = ", ".join(
            f"{k} {'ok' if v.get('ok') else 'unused' if v.get('ok') is None else 'failing'}"
            for k, v in sorted(connectors.items())
        )
        results.append(
            check(
                "connectors (via the controller)",
                not broken,
                detail or "the desk reports no connectors",
                "These connectors failed their last call on the controller: "
                + ", ".join(broken)
                + ". Reconnect them on the controller Sprite, then reload "
                + desk
                + "/api/public/health",
            )
        )
    except Exception as error:  # any network or JSON failure is one failed check
        results.append(
            check(
                "connectors (via the controller)",
                False,
                "desk unreachable: " + type(error).__name__,
                f"Open {desk} in a browser (a sleeping Sprite takes a few seconds to wake), or set LGM_DESK_URL",
            )
        )
    state = Path(state)
    try:
        state.mkdir(parents=True, exist_ok=True)
        probe = state / ".lgm-doctor"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        results.append(check("state dir", True, str(state.resolve())))
    except OSError as error:
        results.append(
            check(
                "state dir",
                False,
                f"{state} is not writable ({type(error).__name__})",
                "Pass a writable folder: lgm --state <folder> doctor",
            )
        )
    return results


def report(results, out=print):
    for r in results:
        out(("ok   " if r["ok"] else "FAIL ") + r["check"] + ": " + r["detail"])
        if r["fix"]:
            out("     fix: " + r["fix"])
    failed = sum(not r["ok"] for r in results)
    out("All checks passed." if not failed else f"{failed} check(s) need a fix.")
    return 1 if failed else 0
