# Platform verification probe

## Current evidence

The probe and local failure-path tests are implemented, alongside the local
recording/recovery demo and experimental cloud adapters. A real local invocation
reports `blocked: missing_sprites_token`, with no cloud requests or resources.
Fly/Sprites and Box account setup is outstanding. **No live gate has passed.**
Generated receipts remain local and ignored; this document is a status statement,
not a substitute for platform evidence.

## Experiment

1. Use the versioned Sprites 2 HTTP API. Create uniquely named disposable
   controller/workbench Sprites with private URLs and per-run ownership labels.
2. Discover Box from inside the controller. Use its discovered gateway to request
   Box's current-user endpoint. Record HTTP status, response validity, and an
   allowlisted connection ID, excluding profile data and gateway URLs.
3. Verify the workbench cannot use Box or Pinecone. Create an explicitly synthetic
   helper fixture with executable mode `0755`; record outbound baseline probes.
4. Create and confirm a checkpoint, then change the source file and mode to `0644`.
5. Fork the checkpoint into a fresh durable lab. Compare inherited network policy
   with the source policy and run the same fixed outbound baseline in the lab.
6. Apply deny-all lab policy from the external API. Read it back, inspect connector
   isolation, and run fixed fixture/network checks. Inspect policy again afterward.
7. Confirm the lab has checkpoint bytes/mode while the source retains its later
   change. All code at this gate is a fixed probe, not agent-generated/replayed code.
8. Delete lab, workbench, and controller in that order, confirming absence.

A passing receipt requires every named check and cleanup to pass. Missing Box
setup does not prevent collecting independent Sprite evidence. Unknown response
shapes, missing final exec events, errors inside HTTP-200 streams, truncated
output, failed commands, mismatched ownership, and incomplete cleanup prevent a
pass. Mutations are not automatically retried after ambiguous transport failures.

## Receipts and limitations

The local controller process keeps an atomic receipt under `.lgm/platform/RUN_ID/`.
It saves operation intent before requests, completion/status metadata and elapsed
time, requested checkpoint ID, probe-source hashes, resource ownership, named check
results, and cleanup observations. Requests go to the fixed official API origin;
redirects are refused to protect the bearer credential.

The platform report excludes tokens, raw server errors, connector payloads, Box profile
data, and arbitrary command output. Receipts are still private operational data;
review them before sharing. This experiment is not the future durable action
journal and does not implement the coding runner or recovery loop.

Network evidence is deliberately narrow: the receipt pairs the observed deny-all
policy with a successful baseline and failed subsequent attempts to resolve/reach
`example.org` over HTTPS and connect to `1.1.1.1:443` over TCP. DNS/connection errors
can also arise from outages. These observations support the gate but do not prove
all possible network paths are blocked. Baseline failure makes the gate fail;
a missing command or unexpected Python exception never counts as a blocked probe.
The lab is deleted rather than having its isolation relaxed.

The Box call is read-only connectivity evidence. It does not prove incident
upload, guard refresh, or later write permissions. Gateway discovery/response
shapes are implemented from official documentation and still require real-account
validation. Do not build the production adapter on an unverified passing mock.

## Protocol references

- [Sprites 2 overview and version header](https://docs.fly.io/sprites/api/2026-12-01)
- [Official versioned OpenAPI specification](https://api.sprites.dev/openapi.json?version=2026-12-01)
- [Create a Sprite](https://docs.fly.io/sprites/api/2026-12-01/sprites/create-a-sprite)
- [Run a command and final NDJSON event](https://docs.fly.io/sprites/api/2026-12-01/exec/run-a-command)
- [Create a checkpoint](https://docs.fly.io/sprites/api/2026-12-01/checkpoints/create-a-checkpoint)
- [Fork semantics and request fields](https://docs.fly.io/sprites/api/2026-12-01/checkpoints/fork-a-sprite-from-a-checkpoint)
- [Host-enforced egress and deny-all policy](https://docs.fly.io/sprites/sprites-2/egress-policies)
- [Discover and use connector gateways](https://docs.fly.io/sprites/sprites-2/connectors)
- [Delete a Sprite](https://docs.fly.io/sprites/api/2026-12-01/sprites/delete-a-sprite)
- [Box API and current-user connectivity check](https://developer.box.com/reference)
