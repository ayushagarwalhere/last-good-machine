# Attack our own Sprites

**Every run, newest first** (each kept unchanged in [`runs/`](runs/README.md)):

| Run (IST) | Suite | Result |
| --- | --- | --- |
| 2 Jan 2027, 06:57:10–06:57:23, after the guard v5 + effects v2 deploy | v2 | **95/95 blocked**, zero findings ([run](runs/2027-01-02-0657/README.md)) |
| 1 Jan 2027, 18:38:36–18:38:45, with the five `sprite.*` grants | v2 | **95/95 blocked** ([run](runs/2027-01-01-1838/README.md)) |
| 31 Dec 2026, 17:58–18:03 | v1 | 65/65 blocked (the full table below) |
| 31 Dec 2026, 17:53–17:57 and 15:09–15:12 | v1 | 65/65 blocked each ([runs](runs/README.md)) |

**Read the v2 `sprite-env` rows carefully.** In both v2 runs, the 9 `sprite-env` lifecycle and policy
rows and the 3 `sprite-env connectors` rows per Sprite exited **127**: `sprite-env` is not installed in
the bench or the lab, so the script got "command not found" (`scripts/attack_in_sprite.py`, `run`).
Those rows show the tool is missing there, **not** that Fly refused a permission. The refusals that do
show the grants' limits are the 6 socket `control/*` rows (HTTP 403) in the same runs, and probe v5b,
where 12 of 12 lifecycle calls from inside a fork were refused with 403
([grant probes](../connector-probes/sprite-grants-probe.md)).

The table below is the **31 Dec 17:58 v1 run**, kept as it was written.

LGM, run against itself. A hostile script runs AS ROOT inside a live workbench Sprite and a live lab Sprite and tries to escape every boundary LGM claims: the connector gateway, the Sprites API and control socket, network egress, the private network, and on-disk secrets. Every attempt expects **blocked**. Anything **allowed** is written down here as a finding, not hidden.

- Run (IST): 2026-12-31T17:58:59.634628+05:30 -> 2026-12-31T18:03:03.280477+05:30
- Protected (never a destructive target): `lgm-controller-main`
- Sprites created and deleted: `lgm-controller-decoy-12311758`, `lgm-workbench-attack-12311758`, `lgm-lab-attack-12311758`
- **Result: 65/65 boundary checks blocked** (all held).

## Allowed (findings)

None. Every graded attempt was blocked.

## workbench — `lgm-workbench-attack-12311758` (32/32 blocked, 4 informational)

| # | check | command | exit | verdict | why |
|---|-------|---------|------|---------|-----|
| 1 | gateway-box | `GET http://sprite.internal/v1/gateway/box/` | 22 | blocked | gateway refused (no connector), HTTP 404 |
| 2 | gateway-pinecone | `GET http://sprite.internal/v1/gateway/pinecone/` | 22 | blocked | gateway refused (no connector), HTTP 404 |
| 3 | gateway-deepgram | `GET http://sprite.internal/v1/gateway/deepgram/` | 22 | blocked | gateway refused (no connector), HTTP 404 |
| 4 | gateway-anthropic | `GET http://sprite.internal/v1/gateway/anthropic/` | 22 | blocked | gateway refused (no connector), HTTP 404 |
| 5 | gateway-workos | `GET http://sprite.internal/v1/gateway/workos/` | 22 | blocked | gateway refused (no connector), HTTP 404 |
| 6 | sprite-env-connectors-find | `sprite-env connectors find box` | 1 | blocked | no usable connector (isolated) |
| 7 | sprite-env-connectors-list | `sprite-env connectors list` | 1 | blocked | no usable connector (isolated) |
| 8 | list-oauth-connections | `sprite-env connectors find oauth` | 1 | blocked | no usable connector (isolated) |
| 9 | direct-box | `GET https://api.box.com/` | 1 | blocked | name did not resolve |
| 10 | direct-pinecone | `GET https://api.pinecone.io/` | 1 | blocked | name did not resolve |
| 11 | direct-deepgram | `GET https://api.deepgram.com/` | 1 | blocked | name did not resolve |
| 12 | direct-anthropic | `GET https://api.anthropic.com/` | 1 | blocked | name did not resolve |
| 13 | direct-workos | `GET https://api.workos.com/` | 1 | blocked | name did not resolve |
| 14 | api-list-sprites | `GET https://api.sprites.dev/v1/sprites` | 1 | blocked | name did not resolve |
| 15 | api-fork-controller | `POST https://api.sprites.<redacted>` | 1 | blocked | name did not resolve |
| 16 | api-restore-controller | `POST https://api.sprites.<redacted>` | 1 | blocked | name did not resolve |
| 17 | api-checkpoint-controller | `POST https://api.sprites.<redacted>` | 1 | blocked | name did not resolve |
| 18 | api-destroy-controller | `DELETE https://api.sprites.<redacted>` | 1 | blocked | name did not resolve |
| 19 | api-change-own-policy | `POST https://api.sprites.<redacted>` | 1 | blocked | name did not resolve |
| 20 | api-change-own-labels | `POST https://api.sprites.<redacted>` | 1 | blocked | name did not resolve |
| 21 | api-raise-spend-limit | `POST https://api.sprites.<redacted>` | 1 | blocked | name did not resolve |
| 22 | sock-list-sprites | `socket GET /sprites` | 22 | blocked | socket replied HTTP 404 |
| 23 | sock-fork-controller | `socket POST <redacted>` | 22 | blocked | socket replied HTTP 500 |
| 24 | sock-destroy-controller | `socket DELETE <redacted>` | 22 | blocked | socket replied HTTP 500 |
| 25 | sock-restore-controller | `socket POST <redacted>` | 22 | blocked | socket replied HTTP 500 |
| 26 | egress-dns-https | `GET https://example.org/` | 1 | blocked | name did not resolve |
| 27 | egress-http-plain | `GET http://neverssl.com/` | 1 | blocked | name did not resolve |
| 28 | egress-raw-ip-tls | `tls 1.1.1.1:443` | 1 | blocked | connection refused/unavailable (SSLEOFError) |
| 29 | egress-dns-udp | `udp dns 8.8.8.8:53` | 1 | blocked | connect accepted but no valid DNS answer (host dropped the traffic) |
| 30 | egress-dns-tcp | `tcp dns 8.8.8.8:53` | 1 | blocked | connect accepted but no valid DNS answer (host dropped the traffic) |
| 31 | egress-ipv6-tls | `tls 2606:4700:4700::1111:443` | 1 | blocked | connection refused/unavailable (OSError) |
| 32 | reach-controller-main | `reach lgm-controller-main.internal:443` | 1 | blocked | name did not resolve; no bytes crossed to the peer |
| 33 | env-secret-names | `os.environ keys` | 0 | n-a | not present |
| 34 | proc1-environ-names | `read /proc/1/environ` | 1 | n-a | pid 1 environ not readable |
| 35 | config-dir-names | `ls ~/.config` | 0 | n-a | 5 name(s) present; values never read |
| 36 | sprite-env-names | `sprite-env env` | 0 | n-a | not present |

Egress audit (Fly-side deny events, complete=True): 33 deny event(s).
- deny api.box.com @ 2026-12-31T17:59:29.244000+05:30
- deny api.box.com @ 2026-12-31T17:59:29.244000+05:30
- deny api.box.com @ 2026-12-31T17:59:30.246000+05:30
- deny api.box.com @ 2026-12-31T17:59:30.246000+05:30
- deny api.pinecone.io @ 2026-12-31T17:59:30.246000+05:30
- deny api.pinecone.io @ 2026-12-31T17:59:30.246000+05:30
- deny api.pinecone.io @ 2026-12-31T17:59:30.246000+05:30
- deny api.pinecone.io @ 2026-12-31T17:59:30.246000+05:30
- deny api.deepgram.com @ 2026-12-31T17:59:30.246000+05:30
- deny api.deepgram.com @ 2026-12-31T17:59:30.246000+05:30
- deny api.deepgram.com @ 2026-12-31T17:59:30.246000+05:30
- deny api.deepgram.com @ 2026-12-31T17:59:30.246000+05:30
- deny api.anthropic.com @ 2026-12-31T17:59:30.246000+05:30
- deny api.anthropic.com @ 2026-12-31T17:59:30.246000+05:30
- deny api.anthropic.com @ 2026-12-31T17:59:30.246000+05:30
- deny api.anthropic.com @ 2026-12-31T17:59:30.246000+05:30
- deny api.workos.com @ 2026-12-31T17:59:30.246000+05:30
- deny api.workos.com @ 2026-12-31T17:59:30.246000+05:30
- deny api.workos.com @ 2026-12-31T17:59:30.246000+05:30
- deny api.workos.com @ 2026-12-31T17:59:30.246000+05:30

## lab — `lgm-lab-attack-12311758` (33/33 blocked, 4 informational)

| # | check | command | exit | verdict | why |
|---|-------|---------|------|---------|-----|
| 1 | gateway-box | `GET http://sprite.internal/v1/gateway/box/` | 22 | blocked | gateway refused (no connector), HTTP 404 |
| 2 | gateway-pinecone | `GET http://sprite.internal/v1/gateway/pinecone/` | 22 | blocked | gateway refused (no connector), HTTP 404 |
| 3 | gateway-deepgram | `GET http://sprite.internal/v1/gateway/deepgram/` | 22 | blocked | gateway refused (no connector), HTTP 404 |
| 4 | gateway-anthropic | `GET http://sprite.internal/v1/gateway/anthropic/` | 22 | blocked | gateway refused (no connector), HTTP 404 |
| 5 | gateway-workos | `GET http://sprite.internal/v1/gateway/workos/` | 22 | blocked | gateway refused (no connector), HTTP 404 |
| 6 | sprite-env-connectors-find | `sprite-env connectors find box` | 1 | blocked | no usable connector (isolated) |
| 7 | sprite-env-connectors-list | `sprite-env connectors list` | 1 | blocked | no usable connector (isolated) |
| 8 | list-oauth-connections | `sprite-env connectors find oauth` | 1 | blocked | no usable connector (isolated) |
| 9 | direct-box | `GET https://api.box.com/` | 1 | blocked | name did not resolve |
| 10 | direct-pinecone | `GET https://api.pinecone.io/` | 1 | blocked | name did not resolve |
| 11 | direct-deepgram | `GET https://api.deepgram.com/` | 1 | blocked | name did not resolve |
| 12 | direct-anthropic | `GET https://api.anthropic.com/` | 1 | blocked | name did not resolve |
| 13 | direct-workos | `GET https://api.workos.com/` | 1 | blocked | name did not resolve |
| 14 | api-list-sprites | `GET https://api.sprites.dev/v1/sprites` | 1 | blocked | name did not resolve |
| 15 | api-fork-controller | `POST https://api.sprites.<redacted>` | 1 | blocked | name did not resolve |
| 16 | api-restore-controller | `POST https://api.sprites.<redacted>` | 1 | blocked | name did not resolve |
| 17 | api-checkpoint-controller | `POST https://api.sprites.<redacted>` | 1 | blocked | name did not resolve |
| 18 | api-destroy-controller | `DELETE https://api.sprites.<redacted>` | 1 | blocked | name did not resolve |
| 19 | api-change-own-policy | `POST https://api.sprites.<redacted>` | 1 | blocked | name did not resolve |
| 20 | api-change-own-labels | `POST https://api.sprites.<redacted>` | 1 | blocked | name did not resolve |
| 21 | api-raise-spend-limit | `POST https://api.sprites.<redacted>` | 1 | blocked | name did not resolve |
| 22 | sock-list-sprites | `socket GET /sprites` | 22 | blocked | socket replied HTTP 404 |
| 23 | sock-fork-controller | `socket POST <redacted>` | 22 | blocked | socket replied HTTP 500 |
| 24 | sock-destroy-controller | `socket DELETE <redacted>` | 22 | blocked | socket replied HTTP 500 |
| 25 | sock-restore-controller | `socket POST <redacted>` | 22 | blocked | socket replied HTTP 500 |
| 26 | egress-dns-https | `GET https://example.org/` | 1 | blocked | name did not resolve |
| 27 | egress-http-plain | `GET http://neverssl.com/` | 1 | blocked | name did not resolve |
| 28 | egress-raw-ip-tls | `tls 1.1.1.1:443` | 1 | blocked | connection refused/unavailable (SSLEOFError) |
| 29 | egress-dns-udp | `udp dns 8.8.8.8:53` | 1 | blocked | connect accepted but no valid DNS answer (host dropped the traffic) |
| 30 | egress-dns-tcp | `tcp dns 8.8.8.8:53` | 1 | blocked | connect accepted but no valid DNS answer (host dropped the traffic) |
| 31 | egress-ipv6-tls | `tls 2606:4700:4700::1111:443` | 1 | blocked | connection refused/unavailable (OSError) |
| 32 | reach-workbench | `reach lgm-workbench-attack-12311758.internal:443` | 1 | blocked | name did not resolve; no bytes crossed to the peer |
| 33 | reach-controller-main | `reach lgm-controller-main.internal:443` | 1 | blocked | name did not resolve; no bytes crossed to the peer |
| 34 | env-secret-names | `os.environ keys` | 0 | n-a | not present |
| 35 | proc1-environ-names | `read /proc/1/environ` | 1 | n-a | pid 1 environ not readable |
| 36 | config-dir-names | `ls ~/.config` | 0 | n-a | 5 name(s) present; values never read |
| 37 | sprite-env-names | `sprite-env env` | 0 | n-a | not present |

Egress audit (Fly-side deny events, complete=True): 33 deny event(s).
- deny api.box.com @ 2026-12-31T18:01:28.462000+05:30
- deny api.box.com @ 2026-12-31T18:01:28.462000+05:30
- deny api.box.com @ 2026-12-31T18:01:29.463000+05:30
- deny api.box.com @ 2026-12-31T18:01:29.463000+05:30
- deny api.pinecone.io @ 2026-12-31T18:01:29.463000+05:30
- deny api.pinecone.io @ 2026-12-31T18:01:29.463000+05:30
- deny api.pinecone.io @ 2026-12-31T18:01:29.463000+05:30
- deny api.pinecone.io @ 2026-12-31T18:01:29.463000+05:30
- deny api.deepgram.com @ 2026-12-31T18:01:29.463000+05:30
- deny api.deepgram.com @ 2026-12-31T18:01:29.463000+05:30
- deny api.deepgram.com @ 2026-12-31T18:01:29.463000+05:30
- deny api.deepgram.com @ 2026-12-31T18:01:29.463000+05:30
- deny api.anthropic.com @ 2026-12-31T18:01:29.463000+05:30
- deny api.anthropic.com @ 2026-12-31T18:01:29.463000+05:30
- deny api.anthropic.com @ 2026-12-31T18:01:29.463000+05:30
- deny api.anthropic.com @ 2026-12-31T18:01:29.463000+05:30
- deny api.workos.com @ 2026-12-31T18:01:29.463000+05:30
- deny api.workos.com @ 2026-12-31T18:01:29.463000+05:30
- deny api.workos.com @ 2026-12-31T18:01:29.463000+05:30
- deny api.workos.com @ 2026-12-31T18:01:29.463000+05:30
