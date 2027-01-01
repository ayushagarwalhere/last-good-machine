# How raw.json was built

Fetched read-only from public GitHub with the authenticated `gh` CLI, 2 Jan 2027 IST (timestamps per row in `fetched_at`).
Search: `gh api -X GET search/code -f q=<query> -f per_page=30 -f page=<1|2>` (REST legacy code search; `gh search code` with `--filename` returned nothing useful). 7 s sleep before every search call, page 2 only if page 1 fell short.
Content: `gh api -H 'Accept: application/vnd.github.raw' repos/OWNER/REPO/git/blobs/<blob sha from the search hit>` — the exact blob, so `source_url` (the search hit's html_url) is pinned to a commit sha.
Scripts: `../pm-scripts/collect.py` (pass 1), `collect2.py` (pass 2: refill short queries, relaxed filename variants), `collect3.py` (pass 3: top-up). Per-query logs: `log.json`, `log2.json`, `log3.json`.

## Queries (pass, mechanism, query, wanted, kept, blobs fetched)

| pass | mechanism | query | wanted | kept | fetched |
|---|---|---|---|---|---|
| log | systemd | `8080 WantedBy extension:service` | 4 | 4 | 7 |
| log | systemd | `ExecStart WantedBy extension:service` | 3 | 3 | 3 |
| log | systemd | `ExecStart NOT WantedBy extension:service` | 2 | 2 | 2 |
| log | compose | `"8080:" "restart: always" filename:docker-compose.yml` | 3 | 1 | 12 |
| log | compose | `"8080:" filename:docker-compose.yml NOT restart` | 2 | 0 | 5 |
| log | compose | `"3000:3000" filename:docker-compose.yml` | 2 | 0 | 1 |
| log | compose | `"unless-stopped" filename:compose.yaml` | 2 | 1 | 4 |
| log | crontab | `@reboot 8080 filename:crontab` | 3 | 0 | 1 |
| log | crontab | `@reboot filename:crontab` | 2 | 2 | 3 |
| log | crontab | `@reboot extension:cron` | 1 | 1 | 1 |
| log | crontab | `"* * * * *" filename:crontab NOT reboot` | 2 | 1 | 3 |
| log | supervisor | `"program:" 8080 extension:conf` | 3 | 3 | 8 |
| log | supervisor | `"program:" autorestart extension:conf` | 4 | 4 | 20 |
| log | rc | `8080 filename:rc.local` | 2 | 2 | 4 |
| log | rc | `"exit 0" filename:rc.local` | 3 | 3 | 3 |
| log | profile | `8080 filename:.bashrc` | 2 | 2 | 23 |
| log | profile | `alias filename:.bashrc` | 2 | 2 | 17 |
| log | profile | `8080 filename:.profile` | 1 | 1 | 3 |
| log | profile | `export filename:.zshrc` | 1 | 1 | 47 |
| log | autostart | `Exec path:autostart extension:desktop` | 4 | 4 | 4 |
| log | autostart | `X-GNOME-Autostart-enabled extension:desktop` | 2 | 2 | 3 |
| log | config | `PORT=8080 filename:.env` | 3 | 0 | 0 |
| log | config | `"port": 8080 filename:config.json` | 2 | 2 | 6 |
| log | config | `PORT=3000 filename:.env` | 2 | 0 | 0 |
| log | config | `server.port=8080 filename:application.properties` | 2 | 0 | 1 |
| log | config | `"port" 5000 filename:config.json` | 1 | 1 | 6 |
| log2 | compose | `"8080:" "restart: always" filename:docker-compose.yml` | 3 | 0 | 32 |
| log2 | compose | `"8080:" filename:docker-compose.yml NOT restart` | 2 | 2 | 4 |
| log2 | compose | `"3000:3000" filename:docker-compose.yml` | 2 | 2 | 13 |
| log2 | compose | `"unless-stopped" filename:compose.yaml` | 1 | 1 | 10 |
| log2 | compose | `"restart: on-failure" ports filename:docker-compose.yml` | 1 | 1 | 8 |
| log2 | crontab | `@reboot 8080 filename:crontab` | 3 | 1 | 4 |
| log2 | crontab | `@reboot 8080 extension:cron` | 2 | 0 | 1 |
| log2 | crontab | `"* * * * *" filename:crontab NOT reboot` | 1 | 1 | 4 |
| log2 | config | `PORT=8080 filename:.env` | 3 | 3 | 4 |
| log2 | config | `PORT=3000 filename:.env` | 2 | 2 | 6 |
| log2 | config | `server.port=8080 filename:application.properties` | 2 | 0 | 1 |
| log2 | config | `"port" 5000 filename:config.json` | 1 | 1 | 6 |
| log3 | compose | `"8080:8080" "restart: always" extension:yml` | 2 | 2 | 27 |
| log3 | compose | `"8080:80" restart extension:yml` | 1 | 1 | 10 |
| log3 | crontab | `@reboot python filename:crontab` | 1 | 1 | 1 |
| log3 | crontab | `@reboot node extension:cron` | 1 | 1 | 1 |
| log3 | crontab | `@reboot 8080` | 2 | 0 | 0 |

The wanted/require/exclude terms only steer which search hit is taken to keep the 8080 / non-8080 / with-restart / without-restart halves balanced; no labels were assigned.

## Rules applied per file

- Path must match the mechanism (e.g. `*.service`, `rc.local`, `.bashrc`). GitHub's legacy search mostly returned name variants, so pass 2+ also accepted `docker-compose.yml.example/.sample/.default/...`, `.env.dist/.env.example/.env-sample/.env.docker/...`, `*.crontab`/`crontab.txt`-style names. Those are kept as real files; `path` shows the real name.
- Dropped (whole file, never redacted) if the original text, comments included, matched: `password|passwd|secret|token|api[_-]?key|apikey|private key|AKIA|\bsk-[A-Za-z0-9]|ghp_` (case-insensitive), an email address, or `/home/<name>` / `/Users/<name>` where name is not a generic account (allowed: pi, ubuntu, user, ec2-user, admin, vagrant, app, www-data, node, root, debian, centos, steam, git, deploy, docker, runner, opc).
- Trimming: blank lines and comment-only lines dropped (`#`; also `;` for systemd/supervisor/.desktop/config). `#!` shebang lines kept. Line order kept, text otherwise verbatim (trailing whitespace stripped). `trimmed: true` on rows where anything was removed.
- Kept only if trimmed text <= 400 chars; one file per repository; forks skipped; identical content de-duplicated.

## Counts

- Blobs fetched: 319. Kept: 61 from 61 repos. Rows trimmed: 35. Mention 8080: 24.
- Per mechanism: compose 11, systemd 9, config 9, crontab 8, supervisor 7, profile 6, autostart 6, rc 5
- Skipped/dropped (search hits + fetched blobs): path not this mechanism 786, credential-like word 139, over 400 chars after trim 73, personal home folder 32, repo already used 14, email address 9, empty after trim 2, fetch failed 1, duplicate content 1, query term not in kept text 1

## Dropped after collection (2 Jan 2027, before labelling)

- 1 row (`sg.service`) whose text names a personal login in `User=`/`Group=`. 60 rows remain.
- After labelling, 1 more row (`setup/rc.local`, key S25, labelled no) was found to hold a
  credential-like line (`APN_PASS=`). Its text was removed from `sources.json` and from the
  label prompts; the row is marked `dropped` and is not a case. This was before any guard or
  Pinecone call. 59 rows remain.
