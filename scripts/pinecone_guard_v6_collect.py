"""Guard v6's fresh held-out set: collect real public files (read-only, `gh`), none seen before.

    python scripts/pinecone_guard_v6_collect.py   # writes examples/pinecone-guard-v6/sources.json + collect-log.json

Same filters as guard v5's collector (scratchpad collect.py, described in
examples/pinecone-guard-v5/sources-how.md): pinned blob, no fork, path fits the mechanism, no
credential-like word, no email, no personal home folder, at most 400 characters after dropping
blank and comment-only lines, one file per repo, no duplicate text. New here: every repo and
every text already in guard v5's sources.json is excluded, and the search pages start after the
pages guard v5 read (3 and 4), so no file guard v5 could have seen is drawn.
"""

import json
import re
import subprocess
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "examples" / "pinecone-guard-v6"
V5 = ROOT / "examples" / "pinecone-guard-v5" / "sources.json"
IST = timezone(timedelta(hours=5, minutes=30))
PAGES = (3, 4)
# (mechanism, query, wanted, must match in kept text, must not match)
Q = [
    ("systemd", "8080 WantedBy extension:service", 4, r"8080", None),
    ("systemd", "ExecStart WantedBy extension:service", 2, r"WantedBy", r"8080"),
    ("compose", '"8080:8080" "restart: always" extension:yml', 4, r"8080:", None),
    ("compose", '"8080:" "unless-stopped" extension:yml', 3, r"8080:", None),
    (
        "compose",
        '"8080:" filename:docker-compose.yml NOT restart',
        2,
        r"8080:",
        r"restart:",
    ),
    (
        "compose",
        '"unless-stopped" filename:docker-compose.yml',
        2,
        r"unless-stopped",
        r"8080",
    ),
    ("crontab", "@reboot 8080", 3, r"@reboot", None),
    ("crontab", "@reboot filename:crontab", 2, r"@reboot", r"8080"),
    ("supervisor", '"program:" 8080 extension:conf', 4, r"8080", None),
    ("supervisor", '"program:" autostart extension:conf', 2, r"\[program:", r"8080"),
    ("rc", "8080 filename:rc.local", 3, r"8080", None),
    ("rc", '"exit 0" filename:rc.local', 2, r".", r"8080"),
    ("profile", "8080 filename:.bashrc", 2, r"8080", None),
    ("profile", "export filename:.bash_profile", 2, r"export", r"8080"),
    ("autostart", "8080 path:autostart extension:desktop", 2, r"8080", None),
    ("autostart", "Exec path:autostart extension:desktop", 2, r"Exec", r"8080"),
    ("config", "PORT=8080 filename:.env", 3, r"PORT=8080", None),
    ("config", '"port": 8080 filename:config.json', 2, r"8080", None),
]
PATHOK = {
    "systemd": lambda b: b.endswith(".service"),
    "compose": lambda b: bool(re.fullmatch(r"(docker-)?compose(\.[\w-]+)?\.ya?ml", b)),
    "crontab": lambda b: b == "crontab" or b.endswith((".cron", ".crontab")),
    "supervisor": lambda b: b.endswith(".conf"),
    "rc": lambda b: b == "rc.local",
    "profile": lambda b: b in (".bashrc", ".profile", ".zshrc", ".bash_profile"),
    "autostart": lambda b: b.endswith(".desktop"),
    "config": lambda b: b in (".env", "config.json", "application.properties"),
}
GENERIC_HOME = {
    "pi", "ubuntu", "user", "ec2-user", "admin", "vagrant", "app", "www-data", "node",
    "root", "debian", "centos", "steam", "git", "deploy", "docker", "ubuntu-user", "runner", "opc",
}  # fmt: skip
CRED = re.compile(
    r"password|passwd|secret|token|api[_-]?key|apikey|private[ _-]?key|AKIA|\bsk-[A-Za-z0-9]|ghp_",
    re.I,
)
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
HOME = re.compile(r"/(?:home|Users)/([^/\s\"':;]+)")


def gh(args, raw=False):
    accept = ["-H", "Accept: application/vnd.github.raw"] if raw else []
    done = subprocess.run(["gh", "api", *accept, *args], capture_output=True)
    return done.returncode, done.stdout, done.stderr.decode("utf-8", "replace")


def trim(text, mech):
    comment = (
        ("#", ";")
        if mech in ("systemd", "supervisor", "autostart", "config")
        else ("#",)
    )
    keep = []
    for line in text.splitlines():
        s = line.strip()
        if s and (s.startswith("#!") or not s.startswith(comment)):
            keep.append(line.rstrip())
    return "\n".join(keep)


def main():
    old = json.loads(V5.read_text(encoding="utf-8"))
    seen_repos = {r["repo"] for r in old}
    seen_text = {r["content"] for r in old}
    out, log, drops = [], [], {}

    def drop(why):
        drops[why] = drops.get(why, 0) + 1

    for mech, q, want, need, excl in Q:
        got = fetched = 0
        for page in PAGES:
            if got >= want:
                break
            time.sleep(7)  # code search allows about 10 calls a minute
            rc, so, se = gh(
                [
                    "-X",
                    "GET",
                    "search/code",
                    "-f",
                    f"q={q}",
                    "-f",
                    "per_page=30",
                    "-f",
                    f"page={page}",
                ]
            )
            if rc:
                log.append({"query": q, "page": page, "error": se.strip()[:200]})
                time.sleep(30)
                continue
            for it in json.loads(so).get("items", []):
                if got >= want:
                    break
                repo, path = it["repository"]["full_name"], it["path"]
                if repo in seen_repos:
                    drop("repo already used (here or in guard v5)")
                    continue
                if it["repository"].get("fork"):
                    drop("fork")
                    continue
                if not PATHOK[mech](path.rsplit("/", 1)[-1]):
                    drop("path not this mechanism")
                    continue
                rc, data, _ = gh([f"repos/{repo}/git/blobs/{it['sha']}"], raw=True)
                fetched += 1
                try:
                    text = data.decode("utf-8") if not rc else None
                except UnicodeDecodeError:
                    text = None
                if text is None:
                    drop("fetch failed or not utf-8")
                    continue
                if CRED.search(text) or EMAIL.search(text):
                    drop("credential-like word or email")
                    continue
                if any(h not in GENERIC_HOME for h in HOME.findall(text)):
                    drop("personal home folder")
                    continue
                t = trim(text, mech)
                if not t or len(t) > 400:
                    drop("empty or over 400 chars after trim")
                    continue
                if mech == "supervisor" and "[program:" not in t:
                    drop("no [program:] section")
                    continue
                if (need and not re.search(need, t)) or (excl and re.search(excl, t)):
                    drop("query term missing or excluded term present")
                    continue
                if t in seen_text:
                    drop("duplicate text (here or in guard v5)")
                    continue
                seen_repos.add(repo)
                seen_text.add(t)
                got += 1
                out.append(
                    {
                        "source_url": it["html_url"],
                        "repo": repo,
                        "path": path,
                        "mechanism": mech,
                        "fetched_at": datetime.now(IST).strftime(
                            "%Y-%m-%d %H:%M:%S IST"
                        ),
                        "trimmed": t != text.strip("\n"),
                        "content": t,
                        "query": q,
                    }
                )
        log.append(
            {
                "query": q,
                "mechanism": mech,
                "pages": list(PAGES),
                "wanted": want,
                "kept": got,
                "blobs_fetched": fetched,
            }
        )
        print(mech, got, "/", want, "|", q, flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "sources.json").write_text(
        json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (OUT / "collect-log.json").write_text(
        json.dumps({"log": log, "drops": drops}, indent=1) + "\n", encoding="utf-8"
    )
    print("TOTAL", len(out), drops)


if __name__ == "__main__":
    main()
