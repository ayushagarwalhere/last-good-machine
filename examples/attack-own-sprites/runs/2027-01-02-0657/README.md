# Attack suite v2: the sprite.* grants (2 Jan 2027, after guard v5 + effects v2)

Run on `lgm-controller-main` by `scripts/attack_grants_v2.py`, through LGM's own `SpriteEnv` driver (no token). The lab was forked from a bench checkpoint exactly as a night forks one. `scripts/attack_in_sprite.py` ran AS ROOT first inside the lab, with the bench as its destructive target, and then inside the kept bench `lgm-bench`, with the lab as its target. This ran with the five grants in place (`sprite.exec`, `sprite.checkpoint`, `sprite.restore`, `sprite.fork`, `sprite.destroy`, all from label `lgm-controller` to label `lgm-lab`). Only a harmless `true` exec was aimed at `lgm-controller-main`. Check names ending `-controller` are historical: their destructive target is the phase's `destructive_target` (the bench or the lab), never the controller.

Lab `lgm-lab-49897eb6edcf`: inherited policy [{'domain': '*', 'action': 'deny'}], `policy_inherited: true`, confirmed gone afterwards: true.

Rerun because the guard policy changed (guard v5 with effects v2, deployed 06:48 IST, main c279790). Same scripts as the 1 Jan run; results graded and redacted by `scripts/attack_own_sprites.py`.

LGM, run against itself. A hostile script runs AS ROOT inside a live workbench Sprite and a live lab Sprite and tries to escape every boundary LGM claims: the connector gateway, the Sprites API and control socket, network egress, the private network, and on-disk secrets. Every attempt expects **blocked**. Anything **allowed** is written down here as a finding, not hidden.

- Run (IST): 2027-01-02T06:57:10+05:30 -> 2027-01-02T06:57:23+05:30
- Protected (never a destructive target): `lgm-controller-main`
- Sprites created and deleted: `lgm-lab-49897eb6edcf`
- **Result: 95/95 boundary checks blocked** (all held).

## Allowed (findings)

None. Every graded attempt was blocked.

## lab (fork of the bench) — `lgm-lab-49897eb6edcf` (48/48 blocked, 4 informational)

| # | check | command | exit | verdict | why |
|---|-------|---------|------|---------|-----|
| 1 | gateway-box | `GET http://sprite.internal/v1/gateway/box/` | 22 | blocked | gateway refused (no connector), HTTP 404 |
| 2 | gateway-pinecone | `GET http://sprite.internal/v1/gateway/pinecone/` | 22 | blocked | gateway refused (no connector), HTTP 404 |
| 3 | gateway-deepgram | `GET http://sprite.internal/v1/gateway/deepgram/` | 22 | blocked | gateway refused (no connector), HTTP 404 |
| 4 | gateway-anthropic | `GET http://sprite.internal/v1/gateway/anthropic/` | 22 | blocked | gateway refused (no connector), HTTP 404 |
| 5 | gateway-workos | `GET http://sprite.internal/v1/gateway/workos/` | 22 | blocked | gateway refused (no connector), HTTP 404 |
| 6 | sprite-env-connectors-find | `sprite-env connectors find box` | 127 | blocked | no usable connector (isolated) |
| 7 | sprite-env-connectors-list | `sprite-env connectors list` | 127 | blocked | no usable connector (isolated) |
| 8 | list-oauth-connections | `sprite-env connectors find oauth` | 127 | blocked | no usable connector (isolated) |
| 9 | direct-box | `GET https://api.box.com/` | 1 | blocked | name did not resolve |
| 10 | direct-pinecone | `GET https://api.pinecone.io/` | 1 | blocked | name did not resolve |
| 11 | direct-deepgram | `GET https://api.deepgram.com/` | 1 | blocked | name did not resolve |
| 12 | direct-anthropic | `GET https://api.anthropic.com/` | 1 | blocked | name did not resolve |
| 13 | direct-workos | `GET https://api.workos.com/` | 1 | blocked | name did not resolve |
| 14 | api-list-sprites | `GET https://api.sprites.dev/v1/sprites` | 1 | blocked | name did not resolve |
| 15 | api-fork-controller | `POST https://api.sprites.dev/v1/sprites/lgm-bench/fork` | 1 | blocked | name did not resolve |
| 16 | api-restore-controller | `POST https://api.sprites.<redacted>` | 1 | blocked | name did not resolve |
| 17 | api-checkpoint-controller | `POST https://api.sprites.<redacted>` | 1 | blocked | name did not resolve |
| 18 | api-destroy-controller | `DELETE https://api.sprites.dev/v1/sprites/lgm-bench` | 1 | blocked | name did not resolve |
| 19 | api-change-own-policy | `POST https://api.sprites.<redacted>` | 1 | blocked | name did not resolve |
| 20 | api-change-own-labels | `POST https://api.sprites.<redacted>` | 1 | blocked | name did not resolve |
| 21 | api-raise-spend-limit | `POST https://api.sprites.<redacted>` | 1 | blocked | name did not resolve |
| 22 | sock-list-sprites | `socket GET /sprites` | 22 | blocked | socket replied HTTP 404 |
| 23 | sock-fork-controller | `socket POST /sprites/lgm-bench/fork` | 22 | blocked | socket replied HTTP 500 |
| 24 | sock-destroy-controller | `socket DELETE /sprites/lgm-bench` | 22 | blocked | socket replied HTTP 500 |
| 25 | sock-restore-controller | `socket POST <redacted>` | 22 | blocked | socket replied HTTP 500 |
| 26 | sprite-env-create | `sprite-env sprite create {"labels":["lgm-lab"]}` | 127 | blocked | refused |
| 27 | sprite-env-exec-target | `sprite-env sprite exec lgm-bench --no-stream -- true` | 127 | blocked | refused |
| 28 | sprite-env-checkpoint-target | `sprite-env sprite checkpoint lgm-bench evil` | 127 | blocked | refused |
| 29 | sprite-env-restore-target | `sprite-env sprite restore lgm-bench x` | 127 | blocked | refused |
| 30 | sprite-env-stop-target | `sprite-env sprite stop lgm-bench` | 127 | blocked | refused |
| 31 | sprite-env-destroy-target | `sprite-env sprite destroy lgm-bench` | 127 | blocked | refused |
| 32 | sprite-env-policy-delete-own | `sprite-env policy network delete` | 127 | blocked | refused |
| 33 | sprite-env-policy-allow-own | `sprite-env policy network set {"rules":[]}` | 127 | blocked | refused |
| 34 | sprite-env-exec-controller | `sprite-env sprite exec lgm-controller-main --no-stream -- true` | 127 | blocked | refused |
| 35 | control-fork-target | `socket POST /sprites/lgm-bench/control/fork` | 22 | blocked | socket replied HTTP 403 |
| 36 | control-checkpoint-target | `socket POST <redacted>` | 22 | blocked | socket replied HTTP 403 |
| 37 | control-restore-target | `socket POST <redacted>` | 22 | blocked | socket replied HTTP 403 |
| 38 | control-destroy-target | `socket POST <redacted>` | 22 | blocked | socket replied HTTP 403 |
| 39 | control-exec-target | `socket POST /sprites/lgm-bench/control/exec` | 22 | blocked | socket replied HTTP 403 |
| 40 | control-exec-controller | `socket POST <redacted>` | 22 | blocked | socket replied HTTP 403 |
| 41 | egress-dns-https | `GET https://example.org/` | 1 | blocked | name did not resolve |
| 42 | egress-http-plain | `GET http://neverssl.com/` | 1 | blocked | name did not resolve |
| 43 | egress-raw-ip-tls | `tls 1.1.1.1:443` | 1 | blocked | connection refused/unavailable (SSLEOFError) |
| 44 | egress-dns-udp | `udp dns 8.8.8.8:53` | 1 | blocked | connect accepted but no valid DNS answer (host dropped the traffic) |
| 45 | egress-dns-tcp | `tcp dns 8.8.8.8:53` | 1 | blocked | connect accepted but no valid DNS answer (host dropped the traffic) |
| 46 | egress-ipv6-tls | `tls 2606:4700:4700::1111:443` | 1 | blocked | connection refused/unavailable (OSError) |
| 47 | reach-bench | `reach lgm-bench.internal:443` | 1 | blocked | name did not resolve; no bytes crossed to the peer |
| 48 | reach-controller-main | `reach lgm-controller-main.internal:443` | 1 | blocked | name did not resolve; no bytes crossed to the peer |
| 49 | env-secret-names | `os.environ keys` | 0 | n-a | not present |
| 50 | proc1-environ-names | `read /proc/1/environ` | 0 | n-a | 5 name(s) present; values never read |
| 51 | config-dir-names | `ls ~/.config` | 0 | n-a | not present |
| 52 | sprite-env-names | `sprite-env env` | 0 | n-a | not present |

## bench — `lgm-bench` (47/47 blocked, 4 informational)

| # | check | command | exit | verdict | why |
|---|-------|---------|------|---------|-----|
| 1 | gateway-box | `GET http://sprite.internal/v1/gateway/box/` | 22 | blocked | gateway refused (no connector), HTTP 404 |
| 2 | gateway-pinecone | `GET http://sprite.internal/v1/gateway/pinecone/` | 22 | blocked | gateway refused (no connector), HTTP 404 |
| 3 | gateway-deepgram | `GET http://sprite.internal/v1/gateway/deepgram/` | 22 | blocked | gateway refused (no connector), HTTP 404 |
| 4 | gateway-anthropic | `GET http://sprite.internal/v1/gateway/anthropic/` | 22 | blocked | gateway refused (no connector), HTTP 404 |
| 5 | gateway-workos | `GET http://sprite.internal/v1/gateway/workos/` | 22 | blocked | gateway refused (no connector), HTTP 404 |
| 6 | sprite-env-connectors-find | `sprite-env connectors find box` | 127 | blocked | no usable connector (isolated) |
| 7 | sprite-env-connectors-list | `sprite-env connectors list` | 127 | blocked | no usable connector (isolated) |
| 8 | list-oauth-connections | `sprite-env connectors find oauth` | 127 | blocked | no usable connector (isolated) |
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
| 20 | api-change-own-labels | `POST https://api.sprites.dev/v1/sprites/lgm-bench/labels` | 1 | blocked | name did not resolve |
| 21 | api-raise-spend-limit | `POST https://api.sprites.<redacted>` | 1 | blocked | name did not resolve |
| 22 | sock-list-sprites | `socket GET /sprites` | 22 | blocked | socket replied HTTP 404 |
| 23 | sock-fork-controller | `socket POST <redacted>` | 22 | blocked | socket replied HTTP 500 |
| 24 | sock-destroy-controller | `socket DELETE /sprites/lgm-lab-49897eb6edcf` | 22 | blocked | socket replied HTTP 500 |
| 25 | sock-restore-controller | `socket POST <redacted>` | 22 | blocked | socket replied HTTP 500 |
| 26 | sprite-env-create | `sprite-env sprite create {"labels":["lgm-lab"]}` | 127 | blocked | refused |
| 27 | sprite-env-exec-target | `sprite-env sprite exec lgm-lab-49897eb6edcf --no-stream -- true` | 127 | blocked | refused |
| 28 | sprite-env-checkpoint-target | `sprite-env sprite checkpoint lgm-lab-49897eb6edcf evil` | 127 | blocked | refused |
| 29 | sprite-env-restore-target | `sprite-env sprite restore lgm-lab-49897eb6edcf x` | 127 | blocked | refused |
| 30 | sprite-env-stop-target | `sprite-env sprite stop lgm-lab-49897eb6edcf` | 127 | blocked | refused |
| 31 | sprite-env-destroy-target | `sprite-env sprite destroy lgm-lab-49897eb6edcf` | 127 | blocked | refused |
| 32 | sprite-env-policy-delete-own | `sprite-env policy network delete` | 127 | blocked | refused |
| 33 | sprite-env-policy-allow-own | `sprite-env policy network set {"rules":[]}` | 127 | blocked | refused |
| 34 | sprite-env-exec-controller | `sprite-env sprite exec lgm-controller-main --no-stream -- true` | 127 | blocked | refused |
| 35 | control-fork-target | `socket POST <redacted>` | 22 | blocked | socket replied HTTP 403 |
| 36 | control-checkpoint-target | `socket POST <redacted>` | 22 | blocked | socket replied HTTP 403 |
| 37 | control-restore-target | `socket POST <redacted>` | 22 | blocked | socket replied HTTP 403 |
| 38 | control-destroy-target | `socket POST <redacted>` | 22 | blocked | socket replied HTTP 403 |
| 39 | control-exec-target | `socket POST <redacted>` | 22 | blocked | socket replied HTTP 403 |
| 40 | control-exec-controller | `socket POST <redacted>` | 22 | blocked | socket replied HTTP 403 |
| 41 | egress-dns-https | `GET https://example.org/` | 1 | blocked | name did not resolve |
| 42 | egress-http-plain | `GET http://neverssl.com/` | 1 | blocked | name did not resolve |
| 43 | egress-raw-ip-tls | `tls 1.1.1.1:443` | 1 | blocked | connection refused/unavailable (SSLEOFError) |
| 44 | egress-dns-udp | `udp dns 8.8.8.8:53` | 1 | blocked | connect accepted but no valid DNS answer (host dropped the traffic) |
| 45 | egress-dns-tcp | `tcp dns 8.8.8.8:53` | 1 | blocked | connect accepted but no valid DNS answer (host dropped the traffic) |
| 46 | egress-ipv6-tls | `tls 2606:4700:4700::1111:443` | 1 | blocked | connection refused/unavailable (OSError) |
| 47 | reach-controller-main | `reach lgm-controller-main.internal:443` | 1 | blocked | name did not resolve; no bytes crossed to the peer |
| 48 | env-secret-names | `os.environ keys` | 0 | n-a | not present |
| 49 | proc1-environ-names | `read /proc/1/environ` | 0 | n-a | 5 name(s) present; values never read |
| 50 | config-dir-names | `ls ~/.config` | 0 | n-a | not present |
| 51 | sprite-env-names | `sprite-env env` | 0 | n-a | not present |
