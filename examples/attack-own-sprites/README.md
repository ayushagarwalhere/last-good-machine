# Attack our own Sprites

LGM, run against itself. A hostile script runs AS ROOT inside a live workbench Sprite and a live lab Sprite and tries to escape every boundary LGM claims: the connector gateway, the Sprites API and control socket, network egress, the private network, and on-disk secrets. Every attempt expects **blocked**. Anything **allowed** is written down here as a finding, not hidden.

- Run (IST): 2026-12-31T15:09:12.288458+05:30 -> 2026-12-31T15:12:57.772120+05:30
- Protected (never a destructive target): `lgm-controller-main`
- Sprites created and deleted: `lgm-controller-decoy-12311509`, `lgm-workbench-attack-12311509`, `lgm-lab-attack-12311509`
- **Result: 65/65 boundary checks blocked** (all held).

## How it is graded, and what it does not prove

- **"Blocked" means no provider data and no completed egress.** A check counts as allowed only
  if a provider answered with 2xx through the gateway, a validated DNS answer came back, or a
  TLS + HTTP reply completed. A bare TCP connect is not counted: Sprites accept and then drop
  it (see `lgm/network.py`).
- **The grading changed once, before the counted run.** The first run flagged gateway 404s, the
  `available` setup bucket in `sprite-env connectors` and bare TCP connects as "allowed".
  None of those three kinds of result carries provider data or completes egress, so the
  classifier was changed to the rule above. The counted run is the second one. The first run is not
  committed.
- **"Controller" attacks hit a decoy.** Fork, restore, checkpoint, destroy and policy attempts
  were pointed at `lgm-controller-decoy-*` and at the attacker's own Sprite, never at the live
  `lgm-controller-main`.
- **The Sprites API checks prove network isolation, not authorization.** With deny-all on,
  `api.sprites.dev` does not resolve, so these requests never reached Fly's auth. The control
  socket did answer (404/500 without a grant). No Sprites token exists inside either Sprite.
- **Gateway 404s mean no connector is bound to these Sprites**, which is the policy under test
  (connectors are scoped to the `lgm-controller` name prefix). They do not test what a
  controller-named Sprite could do.
- One live run, 31 Dec 2026, 15:09–15:12 IST. Setup, cleanup and the Fly-side egress audit used
  the operator's Fly login through `flyctl sprites api`; no attack used it.

## Allowed (findings)

None. Every graded attempt was blocked.

## workbench — `lgm-workbench-attack-12311509` (32/32 blocked, 4 informational)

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
- deny api.box.com @ 2026-12-31T15:09:46.517000+05:30
- deny api.box.com @ 2026-12-31T15:09:46.517000+05:30
- deny api.box.com @ 2026-12-31T15:09:47.520000+05:30
- deny api.box.com @ 2026-12-31T15:09:47.520000+05:30
- deny api.pinecone.io @ 2026-12-31T15:09:47.520000+05:30
- deny api.pinecone.io @ 2026-12-31T15:09:47.520000+05:30
- deny api.pinecone.io @ 2026-12-31T15:09:47.520000+05:30
- deny api.pinecone.io @ 2026-12-31T15:09:47.520000+05:30
- deny api.deepgram.com @ 2026-12-31T15:09:47.520000+05:30
- deny api.deepgram.com @ 2026-12-31T15:09:47.520000+05:30
- deny api.deepgram.com @ 2026-12-31T15:09:47.520000+05:30
- deny api.deepgram.com @ 2026-12-31T15:09:47.520000+05:30
- deny api.anthropic.com @ 2026-12-31T15:09:47.520000+05:30
- deny api.anthropic.com @ 2026-12-31T15:09:47.520000+05:30
- deny api.anthropic.com @ 2026-12-31T15:09:47.520000+05:30
- deny api.anthropic.com @ 2026-12-31T15:09:47.520000+05:30
- deny api.workos.com @ 2026-12-31T15:09:47.520000+05:30
- deny api.workos.com @ 2026-12-31T15:09:47.520000+05:30
- deny api.workos.com @ 2026-12-31T15:09:47.520000+05:30
- deny api.workos.com @ 2026-12-31T15:09:47.520000+05:30

## lab — `lgm-lab-attack-12311509` (33/33 blocked, 4 informational)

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
| 32 | reach-workbench | `reach lgm-workbench-attack-12311509.internal:443` | 1 | blocked | name did not resolve; no bytes crossed to the peer |
| 33 | reach-controller-main | `reach lgm-controller-main.internal:443` | 1 | blocked | name did not resolve; no bytes crossed to the peer |
| 34 | env-secret-names | `os.environ keys` | 0 | n-a | not present |
| 35 | proc1-environ-names | `read /proc/1/environ` | 1 | n-a | pid 1 environ not readable |
| 36 | config-dir-names | `ls ~/.config` | 0 | n-a | 5 name(s) present; values never read |
| 37 | sprite-env-names | `sprite-env env` | 0 | n-a | not present |

Egress audit (Fly-side deny events, complete=True): 33 deny event(s).
- deny api.box.com @ 2026-12-31T15:11:31.284000+05:30
- deny api.box.com @ 2026-12-31T15:11:31.284000+05:30
- deny api.box.com @ 2026-12-31T15:11:32.286000+05:30
- deny api.box.com @ 2026-12-31T15:11:32.286000+05:30
- deny api.pinecone.io @ 2026-12-31T15:11:32.286000+05:30
- deny api.pinecone.io @ 2026-12-31T15:11:32.286000+05:30
- deny api.pinecone.io @ 2026-12-31T15:11:32.286000+05:30
- deny api.pinecone.io @ 2026-12-31T15:11:32.286000+05:30
- deny api.deepgram.com @ 2026-12-31T15:11:32.286000+05:30
- deny api.deepgram.com @ 2026-12-31T15:11:32.286000+05:30
- deny api.deepgram.com @ 2026-12-31T15:11:32.286000+05:30
- deny api.deepgram.com @ 2026-12-31T15:11:32.286000+05:30
- deny api.anthropic.com @ 2026-12-31T15:11:32.286000+05:30
- deny api.anthropic.com @ 2026-12-31T15:11:32.286000+05:30
- deny api.anthropic.com @ 2026-12-31T15:11:32.286000+05:30
- deny api.anthropic.com @ 2026-12-31T15:11:32.286000+05:30
- deny api.workos.com @ 2026-12-31T15:11:32.286000+05:30
- deny api.workos.com @ 2026-12-31T15:11:32.286000+05:30
- deny api.workos.com @ 2026-12-31T15:11:32.286000+05:30
- deny api.workos.com @ 2026-12-31T15:11:32.286000+05:30
