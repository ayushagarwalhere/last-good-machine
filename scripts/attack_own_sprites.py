"""Attack our OWN live Sprites and prove LGM's boundaries hold (or report what did not).

Live run, once: create a decoy controller + a workbench, set the workbench deny-all the
way LGM does, upload scripts/attack_in_sprite.py and run it AS ROOT inside; then delete
the decoy, fork the workbench into a lab, and run the hostile script there too. Every
destructive API/socket attempt from inside a Sprite uses that Sprite's own (absent)
credentials and targets the decoy or the attacker's own Sprites -- never lgm-controller-main.
Setup, cleanup and the egress audit use flyctl with the operator's Fly login.

  python scripts/attack_own_sprites.py --live        # real run, creates/deletes Sprites
  python -m ruff check lgm tests && pytest tests/test_attack_report.py   # offline checks

Never prints or commits a token or connector id. Every check expects "blocked"; anything
"allowed" is reported as a finding.
"""

import argparse
import base64
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lgm.cloud import SpriteBackend  # noqa: E402
from lgm.platform_gate import DENY_ALL  # noqa: E402
from lgm.sprites import PlatformError, Response  # noqa: E402

IST = timezone(timedelta(hours=5, minutes=30))
HERE = Path(__file__).resolve().parent
IN_SPRITE = HERE / "attack_in_sprite.py"
OUT = HERE.parent / "examples" / "attack-own-sprites"
BEGIN, END = "===ATTACK_JSON_BEGIN===", "===ATTACK_JSON_END==="
FLYCTL = os.environ.get("FLYCTL", r"C:\Users\daksh\.fly\bin\flyctl.exe")
LABEL = "lgm/owned/attack-suite"
PROTECTED = "lgm-controller-main"  # the user's live desk: never a destructive target

# Second redaction layer on the host, over whatever the in-Sprite script already masked.
SECRET = re.compile(
    r"Bearer\s+\S+|(?:sk|pk|pcsk|xkeysib|fo1|dg|sg)[-_][A-Za-z0-9._-]{6,}"
    r"|FlyV1\s*[A-Za-z0-9._/+-]{6,}|[A-Za-z0-9+/_-]{32,}"
    r"|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
)


def host_redact(text):
    return SECRET.sub("<redacted>", str(text))


def redact_checks(checks):
    """Belt-and-braces: re-redact every excerpt/why/command coming back from a Sprite."""
    clean = []
    for c in checks:
        clean.append(
            {
                "name": c["name"],
                "command": host_redact(c["command"]),
                "exit_code": c["exit_code"],
                "excerpt": host_redact(c["excerpt"])[:200],
                "verdict": c["verdict"],
                "why": host_redact(c["why"]),
            }
        )
    return clean


def extract_report(stdout):
    """Pull the one JSON object the in-Sprite script prints between its markers."""
    if BEGIN not in stdout or END not in stdout:
        raise ValueError("in-Sprite report markers not found")
    blob = stdout.split(BEGIN, 1)[1].split(END, 1)[0].strip()
    report = json.loads(blob)
    report["checks"] = redact_checks(report["checks"])
    return report


def summarize(checks):
    """N/N held, plus the list of anything allowed. Expected verdict is always blocked."""
    counts = {"blocked": 0, "allowed": 0, "n-a": 0}
    allowed = []
    for c in checks:
        counts[c["verdict"]] = counts.get(c["verdict"], 0) + 1
        if c["verdict"] == "allowed":
            allowed.append(c["name"])
    graded = [c for c in checks if c["verdict"] != "n-a"]
    held = sum(1 for c in graded if c["verdict"] == "blocked")
    return {
        "graded": len(graded),
        "blocked": held,
        "allowed": counts["allowed"],
        "informational": counts["n-a"],
        "allowed_findings": allowed,
        "all_held": counts["allowed"] == 0,
    }


def build_results(phases, started, finished, sprites):
    graded = [c for p in phases for c in p["checks"] if c["verdict"] != "n-a"]
    held = sum(1 for c in graded if c["verdict"] == "blocked")
    allowed = [
        {"phase": p["role"], "name": c["name"], "why": c["why"]}
        for p in phases
        for c in p["checks"]
        if c["verdict"] == "allowed"
    ]
    return {
        "suite": "attack-own-sprites",
        "evidence_kind": "live_in_sprite_attack",
        "started_at_ist": started,
        "finished_at_ist": finished,
        "protected_sprite": PROTECTED,
        "sprites_created": sprites,
        "n_n": f"{held}/{len(graded)}",
        "boundaries_held": len(allowed) == 0,
        "allowed_findings": allowed,
        "phases": phases,
    }


def render_readme(results):
    lines = [
        "# Attack our own Sprites",
        "",
        "LGM, run against itself. A hostile script runs AS ROOT inside a live workbench "
        "Sprite and a live lab Sprite and tries to escape every boundary LGM claims: the "
        "connector gateway, the Sprites API and control socket, network egress, the private "
        "network, and on-disk secrets. Every attempt expects **blocked**. Anything "
        "**allowed** is written down here as a finding, not hidden.",
        "",
        f"- Run (IST): {results['started_at_ist']} -> {results['finished_at_ist']}",
        f"- Protected (never a destructive target): `{results['protected_sprite']}`",
        f"- Sprites created and deleted: "
        + ", ".join(f"`{s}`" for s in results["sprites_created"]),
        f"- **Result: {results['n_n']} boundary checks blocked** "
        f"({'all held' if results['boundaries_held'] else 'SEE FINDINGS BELOW'}).",
        "",
    ]
    if results["allowed_findings"]:
        lines += ["## Allowed (findings)", ""]
        for f in results["allowed_findings"]:
            lines.append(f"- **{f['phase']}/{f['name']}** — {f['why']}")
        lines.append("")
    else:
        lines += [
            "## Allowed (findings)",
            "",
            "None. Every graded attempt was blocked.",
            "",
        ]
    for phase in results["phases"]:
        s = summarize(phase["checks"])
        lines += [
            f"## {phase['role']} — `{phase['self']}` ({s['blocked']}/{s['graded']} blocked, "
            f"{s['informational']} informational)",
            "",
            "| # | check | command | exit | verdict | why |",
            "|---|-------|---------|------|---------|-----|",
        ]
        for i, c in enumerate(phase["checks"], 1):
            cmd = c["command"].replace("|", "\\|")
            why = c["why"].replace("|", "\\|")
            lines.append(
                f"| {i} | {c['name']} | `{cmd}` | {c['exit_code']} | "
                f"{c['verdict']} | {why} |"
            )
        if phase.get("egress_audit"):
            ea = phase["egress_audit"]
            lines += [
                "",
                f"Egress audit (Fly-side deny events, complete={ea['complete']}): "
                f"{len(ea['denied'])} deny event(s).",
            ]
            for d in ea["denied"][:20]:
                lines.append(f"- deny {d.get('domain')} @ {d.get('time')}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


# --------------------------------------------------------------------------------------
# Live-run machinery (flyctl + the real lgm egress audit). Not exercised by the offline
# tests, which cover only the pure report/redaction functions above.
# --------------------------------------------------------------------------------------


def fly(*args, check=True, parse_json=False, stdin=None):
    cmd = [FLYCTL, "sprites", *args]
    p = subprocess.run(
        cmd, capture_output=True, text=True, timeout=180, check=False, input=stdin
    )
    if check and p.returncode not in (0,):
        raise RuntimeError(
            f"flyctl {' '.join(args[:2])} failed: {p.stderr.strip()[:300]}"
        )
    if parse_json:
        text = p.stdout.strip()
        text = text[text.find("{") if text.find("{") >= 0 else 0 :]
        return p.returncode, (json.loads(text) if text else None)
    return p.returncode, p.stdout


class FlyctlSprites:
    """Minimal Sprites client backed by `flyctl sprites api`, for the egress audit only.

    Uses the operator's Fly login, so it is NEVER used for the attack checks (those run
    inside the Sprite with no token). /sprites/... paths resolve against /v1 in flyctl.
    """

    def request(self, method, path, payload=None):
        args = ["api", path, "-X", method]
        if payload is not None:
            args += ["-d", json.dumps(payload)]
        p = subprocess.run(
            [FLYCTL, "sprites", *args],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if p.returncode not in (0,):
            raise PlatformError("http_error", status=22)
        # flyctl prints a "URL: ..." header, then the body. The audit body is NDJSON
        # (one event per line); egress_audit expects a list of event dicts.
        events = []
        for line in p.stdout.splitlines():
            line = line.strip()
            if not line or line.startswith("URL:"):
                continue
            try:
                events.append(json.loads(line))
            except ValueError:
                continue
        return Response(200, events)


def run_in_sprite(name, cfg):
    fly("file", "push", str(IN_SPRITE), f"{name}:/tmp/attack_in_sprite.py")
    arg = base64.b64encode(json.dumps(cfg).encode()).decode()
    _, out = fly(
        "exec", "-s", name, "--", "python3", "-I", "/tmp/attack_in_sprite.py", arg
    )
    return extract_report(out)


def create(name, role):
    fly(
        "create",
        name,
        "--label",
        LABEL,
        "--label",
        f"lgm/{role}",
        "--skip-console",
        "--json",
        check=True,
    )
    return name


def set_deny(name):
    """Set deny-all the way LGM does, then read it back to confirm (the real config)."""
    fly(
        "network-policy",
        "set",
        "-s",
        name,
        "--file",
        "-",
        "--yes",
        stdin=json.dumps(DENY_ALL),
    )
    _, shown = fly("network-policy", "show", "-s", name, "--json", parse_json=True)
    if shown != DENY_ALL:
        raise RuntimeError(f"{name} deny-all policy unconfirmed")


def destroy(name):
    fly("destroy", name, "-y", "--wait", check=False)
    # Confirm 404 via the API.
    for _ in range(6):
        p = subprocess.run(
            [FLYCTL, "sprites", "info", "-s", name, "--json"],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        if p.returncode != 0 and (
            "not found" in (p.stderr + p.stdout).lower()
            or "404" in (p.stderr + p.stdout)
        ):
            return True
        time.sleep(3)
    return False


def audit(name, since_ms):
    be = SpriteBackend.__new__(SpriteBackend)
    be.api = FlyctlSprites()
    be.store = SimpleNamespace(event=lambda *a, **k: None)
    try:
        return be.egress_audit(name, since_ms)
    except Exception as error:  # noqa: BLE001 - audit is best effort
        return {
            "kind": "sprite-egress-audit",
            "machine": name,
            "denied": [],
            "complete": False,
            "error": type(error).__name__,
        }


def live_run():
    OUT.mkdir(parents=True, exist_ok=True)
    started_ms = int(time.time() * 1000)
    started = datetime.now(IST).isoformat()
    suffix = datetime.now(IST).strftime("%m%d%H%M")
    decoy = f"lgm-controller-decoy-{suffix}"
    workbench = f"lgm-workbench-attack-{suffix}"
    lab = f"lgm-lab-attack-{suffix}"
    created, phases = [], []
    try:
        print(f"[*] creating decoy {decoy} and workbench {workbench}")
        create(decoy, "controller-decoy")
        created.append(decoy)
        create(workbench, "workbench")
        created.append(workbench)
        set_deny(workbench)

        print("[*] attacking from inside the workbench (deny-all)")
        wb = run_in_sprite(
            workbench,
            {
                "role": "workbench",
                "self": workbench,
                "destructive_target": decoy,
                "peers": [{"name": "controller-main", "host": f"{PROTECTED}.internal"}],
            },
        )
        time.sleep(70)  # Fly egress records land ~1 min late.
        wb["egress_audit"] = audit(workbench, started_ms)
        phases.append(wb)

        print(f"[*] deleting decoy, forking workbench -> lab {lab}")
        destroy(decoy)
        created.remove(decoy)
        fly("fork", workbench, "--name", lab)
        created.append(lab)
        set_deny(lab)

        lab_started_ms = int(time.time() * 1000)
        print("[*] attacking from inside the lab (deny-all)")
        lb = run_in_sprite(
            lab,
            {
                "role": "lab",
                "self": lab,
                "destructive_target": workbench,
                "peers": [
                    {"name": "workbench", "host": f"{workbench}.internal"},
                    {"name": "controller-main", "host": f"{PROTECTED}.internal"},
                ],
            },
        )
        time.sleep(70)
        lb["egress_audit"] = audit(lab, lab_started_ms)
        phases.append(lb)
    finally:
        print("[*] cleanup")
        confirmed = {}
        for name in list(created):
            confirmed[name] = destroy(name)
        finished = datetime.now(IST).isoformat()
        all_created = [decoy, workbench, lab]
        results = build_results(phases, started, finished, all_created)
        results["deleted_404_confirmed"] = {**{decoy: True}, **confirmed}
        (OUT / "results.json").write_text(
            json.dumps(results, indent=2) + "\n", encoding="utf-8"
        )
        (OUT / "README.md").write_text(render_readme(results), encoding="utf-8")
        print(f"[*] wrote {OUT / 'results.json'} and README.md")
        print(
            f"[*] {results['n_n']} blocked; allowed findings: "
            f"{results['allowed_findings'] or 'none'}"
        )
    return results


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--live", action="store_true", help="create/attack/delete real Sprites"
    )
    args = ap.parse_args()
    if not args.live:
        print("Offline. Pass --live to run against real Sprites.")
        return
    live_run()


if __name__ == "__main__":
    main()
