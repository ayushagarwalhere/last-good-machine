"""Copy the real-night receipts into the repo, redacted, and scan the copy for leaks.

    python scripts/export_real_nights.py NIGHTS_DIR [--env .env]   # writes examples/real-nights/raw/
    python scripts/export_real_nights.py --check [--env .env]       # scan only; exit 1 on any leak
    python scripts/export_real_nights.py .lgm/round6 --out examples/real-nights/round6   # round 6

NIGHTS_DIR is the desktop driver's output (scripts/real_nights_driver/): one <night>.json per
night, void/<night>.json for voided attempts and state-<night>/controller/journal.sqlite3.
The receipts are copied as the driver wrote them except: keys that could hold a credential or
connection id are dropped (lgm.server.DROP_KEYS, minus token counts), and host paths, emails,
bearer/API keys and every value from --env are replaced. From each journal only durations,
statuses and the final file manifest (path -> sha256) are exported, to raw/journals/.
--check prints match counts, never the values.
"""

import argparse
import json
import re
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from lgm.server import DROP_KEYS  # noqa: E402

OUT = ROOT / "examples/real-nights/raw"
KEEP_KEYS = {
    "input_tokens",
    "output_tokens",
    "raw_ip",
}  # counts and a probe outcome, not secrets
ENV_NAMES = [
    "LGM_BOX_CONNECTION_ID",
    "LGM_PINECONE_CONNECTION_ID",
    "LGM_DEEPGRAM_CONNECTION_ID",
    "LGM_CLAUDE_CONNECTION_ID",
    "LGM_WORKOS_CONNECTION_ID",
    "LGM_WORKOS_ORG_ID",
    "LGM_WORKOS_CLIENT_ID",
    "LGM_CONTROL_CONNECTION_ID",
    "LGM_UI_TOKEN",
    "LGM_BOX_FOLDER_ID",
]
# Same token the round renderer prints for a local path, so the rendered rounds do not change.
HOST_PATH = re.compile(
    r"(?<![A-Za-z0-9])[A-Za-z]:[\\/]+(?:Users|dev|tmp|Windows)[^\s\"'`]*|/c/Users/[^\s\"'`]*|/Users/[^\s\"'`]*|[^\s\"'`]*scratchpad[^\s\"'`]*",
    re.I,
)
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[A-Za-z]{2,}")
KEY = re.compile(
    r"Bearer\s+\S+|sk-ant-[\w-]+|sk-[A-Za-z0-9]{20,}|conn_[A-Za-z0-9]+|eyJ[\w-]{20,}\.[\w-]+"
)
LEAKS = {
    "host path": HOST_PATH,
    "email": EMAIL,
    "key or bearer": KEY,
    "secret env name": re.compile(r"LGM_UI_TOKEN|SPRITES_TOKEN|ANTHROPIC_API_KEY"),
}
VOID = {
    "ci-tidy-builtin-1": "Voided: the desktop driver crashed at 03:40:35 IST printing a log line (Windows UnicodeEncodeError) after 8 read-only actions; "
    "no final checks ran. N4 night 1 was re-run with a fresh seed as run-1ab6283a8a31 (raw/ci-tidy-builtin-1.json). "
    "See docs/rounds/README.md, Disclosures.",
    "ci-tidy-claude-code-1": "Voided: a C1 (Claude Code CLI) trial that made 0 model calls; the bench could not reach the Anthropic connector "
    "(anthropic_connector_not_granted_to_bench), so cell C1 was dropped. See docs/rounds/README.md, Disclosures.",
}


def env_values(path):
    if not path or not Path(path).exists():
        return []
    values = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        name, _, value = line.partition("=")
        value = value.strip().strip("\"'")
        if name.strip() in ENV_NAMES and len(value) >= 6:
            values[name.strip()] = value
    return values


def scrub(value, secrets=()):
    if isinstance(value, dict):
        return {
            k: scrub(v, secrets)
            for k, v in value.items()
            if k in KEEP_KEYS or not DROP_KEYS.search(str(k))
        }
    if isinstance(value, list):
        return [scrub(v, secrets) for v in value]
    if isinstance(value, str):
        for secret in secrets:
            value = value.replace(secret, "[redacted]")
        value = HOST_PATH.sub("<local path>", value)
        value = EMAIL.sub("[email]", value)
        return KEY.sub("[redacted]", value)
    return value


def scan(text, secrets=None):
    """Counts per leak class (and per env name) in text; all must be 0."""
    counts = {name: len(p.findall(text)) for name, p in LEAKS.items()}
    for name, value in (secrets or {}).items():
        counts[name] = text.count(value)
    return counts


def journal(path):
    """Durations, statuses and the final manifest from one controller journal."""
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    runs = {}
    for (body,) in db.execute("SELECT body FROM objects WHERE kind='run'"):
        r = json.loads(body)
        inv = r.get("investigation") or {}
        runs[r["id"]] = {
            "timings": r.get("timings") or [],
            "actions": [
                {
                    "number": a["number"],
                    "kind": a["input"]["kind"],
                    "status": a["status"],
                    "checkpoint": a.get("checkpoint"),
                    "duration_ms": a.get("duration_ms"),
                }
                for a in r.get("actions") or []
            ],
            "investigation": inv
            and {
                "status": inv.get("status"),
                "duration_ms": inv.get("duration_ms"),
                "observed": [
                    {
                        "duration_ms": o.get("duration_ms"),
                        "check_ms": (o.get("check") or {}).get("duration_ms"),
                        "policy_inherited": (o.get("isolation") or {}).get(
                            "policy_inherited"
                        ),
                    }
                    for o in inv.get("observed") or []
                ],
                "replays": [
                    {
                        "duration_ms": x.get("duration_ms"),
                        "check_ms": (x.get("check") or {}).get("duration_ms"),
                    }
                    for t in inv.get("transitions") or []
                    for x in [t.get("replay") or {}] + (t.get("boundary_repeats") or [])
                    if x
                ],
            },
            "final_manifest": {
                p: (m or {}).get("sha256")
                for p, m in (r.get("final_manifest") or {}).items()
            },
        }
    checks = [
        {
            "run_id": run_id,
            "phase": b.get("phase"),
            "passed": b.get("passed"),
            "duration_ms": b.get("duration_ms"),
        }
        for run_id, raw in db.execute(
            "SELECT run_id, body FROM events WHERE kind='check' ORDER BY seq"
        )
        for b in [json.loads(raw)]
    ]
    db.close()
    return {"runs": runs, "checks": checks}


def dump(path, data, secrets):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(scrub(data, secrets), indent=1, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def export(src, secrets, out=OUT):
    src = Path(src)
    for f in sorted(src.glob("*-builtin-*.json")):
        dump(out / f.name, json.loads(f.read_text(encoding="utf-8")), secrets)
        db = src / f"state-{f.stem}" / "controller" / "journal.sqlite3"
        if db.exists():
            dump(out / "journals" / f.name, journal(db), secrets)
    for f in sorted((src / "void").glob("*.json")):
        data = json.loads(f.read_text(encoding="utf-8"))
        dump(out / "void" / f.name, {"void_reason": VOID[f.stem], **data}, secrets)
    # round 6: night 9 after the round (approvals, retest, apply, follow-up session)
    for f in sorted(src.glob("night*-after-approval.json")):
        dump(out / f.name, json.loads(f.read_text(encoding="utf-8")), secrets)
    # round 6: the launcher's log (night 1's infra failure)
    if (src / "automation.log").exists():
        (out / "automation.log").write_text(
            scrub((src / "automation.log").read_text(encoding="utf-8"), secrets),
            encoding="utf-8",
        )
    if (src / "smoke.md").exists():
        (out.parent / "smoke.md").write_text(
            scrub((src / "smoke.md").read_text(encoding="utf-8"), secrets),
            encoding="utf-8",
        )


def check(root=OUT.parent, secrets=None):
    total = {}
    for f in sorted(root.rglob("*")):
        if f.is_file():
            for k, v in scan(f.read_text(encoding="utf-8"), secrets).items():
                total[k] = total.get(k, 0) + v
    return total


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("nights", nargs="?")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--env", default=str(ROOT / ".env"))
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args()
    secrets = env_values(args.env)
    if not args.check:
        export(args.nights, list(secrets.values()), Path(args.out))
    counts = check(secrets=secrets)
    print(json.dumps(counts, indent=1))  # counts only, never values
    print(f"env values checked: {len(secrets)} of {len(ENV_NAMES)}")
    sys.exit(1 if any(counts.values()) else 0)


if __name__ == "__main__":
    main()
