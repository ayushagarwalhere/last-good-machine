# Deploy and cloud setup

In order: set up the platform gate, run the cloud runbook, then deploy the desk.

## 1. Platform setup

The live gate needs these accounts and connections. It passed on 30 Dec 2026
(run `85136a8bc1ae`, see [roadmap](roadmap.md)). Do not paste tokens into chat or commit them to Git.

### 1. Fly/Sprites

1. Sign in or create your account at the [Fly dashboard](https://fly.io/dashboard/).
   Complete any account, billing, or terms steps yourself.
2. Create/select an organization that uses **Sprites 2**. The probe deliberately
   refuses a Sprite whose API reports a different backend.
3. In that organization's Sprites token page, create an organization token for the
   API. The documented dashboard path is
   `https://fly.io/dashboard/ORG/sprites/tokens`, replacing `ORG` with your slug.
4. Copy `.env.example` to `.env` in this repository. Set `SPRITES_TOKEN` locally.
   The real file is ignored by Git. The probe reads it without shell expansion;
   environment variables override file values.

The [official quickstart](https://docs.fly.io/sprites/quickstart) covers account
requirements, organization selection, and token setup. No local CLI installation
is needed for this HTTP verification probe.

### 2. Box connector

1. Create/sign in to a Box account if needed. Connect it in the same Fly
   organization's Sprites connector settings.
2. Restrict the Box connection to the **controller**: the probe's controller names
   start with `lgm-controller-` and carry the label `lgm/controller`. Use the
   platform's supported name/label policy controls. Workbench names start with
   `lgm-workbench-`; lab names start with `lgm-lab-`. Neither may use Box or Pinecone.
3. Review and save the access policy after OAuth. Do not assume completing OAuth
   alone applies the intended Sprite restriction.
4. Permit the read-only Box endpoint `GET /2.0/users/me` for this gate. Later memory
   work will need additional reviewed endpoints, but is not exercised here.

The [connector discovery guide](https://docs.fly.io/sprites/sprites-2/connectors)
explains setup, policy review, and `connected`/`restricted`/`available` discovery.
The probe uses `sprite-env connectors find box` inside its controller; it never
hardcodes a gateway URL or sends a Box token into a guest.
If Box discovery reports `available`, `restricted`, or `none`, the receipt remains
blocked and the disposable resources are cleaned up. Configure the connector and
rerun. If several Box accounts match, set `LGM_BOX_CONNECTION_ID` to the intended
connection ID; the probe refuses a different selected account.

### 3. Run and inspect

```sh
python -m lgm platform verify
python -m lgm platform verify --live
```

`--live` explicitly opts into creating **three disposable, private-URL Sprites**
and their usage charges. The probe creates its own controller and workbench, forks
one durable lab, and cleans up all three. It does not modify existing Sprites or
write Box files. Each operation has a timeout; a resource may remain after a
timeout or forced process termination, so inspect cleanup status in the receipt.

The command prints the ignored receipt path. Exit status `0` means the entire
gate and cleanup passed; `2` means blocked; `1` means failed/incomplete. Local
unit tests never prove the platform gate passed.

After an interrupted run, retry cleanup using the exact printed receipt path:

```sh
python -m lgm platform cleanup .lgm/platform/RUN_ID/receipt.json
```

Cleanup verifies this run's unique ownership label before deleting anything and
checks that each resource is absent afterward. Retry cleanup does not upgrade
an incomplete investigation into a passed gate.

Only after a real passing receipt should work continue to the recording gate.

## 2. Platform verification probe

The probe passed live on 30 Dec 2026 (run `85136a8bc1ae`, 10/10 checks and cleanup).
Generated receipts stay local and git-ignored.

### Experiment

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

### Receipts and limitations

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

### Protocol references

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

## 3. Cloud runbook

Gates count as passed only with a real receipt; see [roadmap](roadmap.md) for which have. Use a separate controller state directory
for cloud work and keep the organization token on your desktop during setup.

### Platform first

Follow section 1 above, configure `.env`, and run:

```sh
python -m lgm platform verify --live
```

Set `LGM_PLATFORM_RECEIPT` to that run's actual passing receipt path. The runtime
refuses a receipt whose checks, cleanup, or API version do not pass. A JSON file
you fabricated for testing is not live verification evidence.

Create the persistent controller from your desktop:

```sh
python -m lgm --state .lgm/cloud cloud create-controller
```

Set `LGM_CONTROLLER_SPRITE` to its printed name. This command creates a private-URL
Sprite with `lgm/controller` and unique ownership labels. It does not create
provider accounts, grant permissions, or make the URL public. Keep its resource
receipt; controllers and runtime workbenches remain until operator deletion.

### Controller-only connectors

Use native connector discovery and the dashboard's actual policies. Names and
gateway URLs must come from the platform, not examples in this document.
All runtime workbenches and labs must have **zero accessible connectors**; all
provider/control-plane connections below belong to the controller only.

| Integration | Local configuration | Requirements |
| --- | --- | --- |
| Box | `LGM_BOX_CONNECTION_ID`, `LGM_BOX_FOLDER_ID` | Existing incident folder; list items, read JSON content, multipart create/version uploads with `If-Match` |
| Claude | `LGM_CLAUDE_CONNECTION_ID`, `LGM_CLAUDE_QUERY`, `LGM_CLAUDE_MODEL` | A Claude Messages-compatible connector with an available model ID you choose |
| Pinecone | `LGM_PINECONE_CONNECTION_ID`, `LGM_PINECONE_INDEX` (index **name**, e.g. `lgm-incidents`), namespace | Integrated-embedding index (`llama-text-embed-v2`, `chunk_text`); the connector resolves the host from `/indexes/NAME/records/namespaces/NS/{upsert,search}`, pinned `2025-10`. See [connectors](connectors.md#pinecone-similar-incident-retrieval) |
| Deepgram | `LGM_DEEPGRAM_CONNECTION_ID` | HTTP `/v1/listen` and optionally `/v1/speak`; no realtime WebSocket dependency |
| WorkOS | `LGM_WORKOS_CONNECTION_ID`, `LGM_WORKOS_ORG_ID`, `LGM_WORKOS_CLIENT_ID`, `LGM_OWNER_USER_ID`, `LGM_WORKOS_APPROVER_ROLE` (e.g. `admin`), `LGM_REPAIR_APPROVAL=workos` | Custom API connector named `workos`, base `https://api.workos.com`, `sk_` key as Bearer. Redirect URI `LGM_PUBLIC_ORIGIN/auth/callback`. Schemas: `python -m scripts.workos_live` |
| Native controller control plane | `LGM_CONTROL_CONNECTION_ID` | Custom API connector named/searchable as `sprites-api`, targeting `https://api.sprites.dev` |

One Box connector handles reads and uploads. Reads use `$GATEWAY/2.0/...`;
uploads use the connector's upload routes `$GATEWAY/upload/files/content` (create)
and `$GATEWAY/upload/files/FILE_ID/content` (new version, sent with `If-Match`),
as given by the connector's own usage snippet. `POST $GATEWAY/2.0/files/content`
is rejected by the connector with 403. The Box connector cannot delete files.
Never place Box/Pinecone/model/speech keys in workbench or lab files.

The Box folder stores one compact `lgm-incident-INCIDENT_ID.json` per successfully
applied incident. It contains the guard, checks, resource, repair and preconditions.
Deleting or disabling this record changes behavior after the next successful
refresh. A changed existing record is never overwritten by a publication retry.
The raw transcript stays in controller SQLite and is available through the UI/export.

### Desktop-driven development

Set `LGM_BACKEND=sprites` plus the controller, real receipt, Box connection ID,
folder, and Claude settings in your desktop `.env`. Then:

```sh
python -m lgm --state .lgm/cloud seed
python -m lgm --state .lgm/cloud agent RUN_ID --task 'Upgrade Project A to accept decimal amounts while preserving validation and the other project.'
python -m lgm --state .lgm/cloud serve --port 8765
```

`seed` creates a sample workbench with separate environments and a shared helper,
but does not script a breakage. Claude's actual read/write/execute/check tools are
serialized by the controller. If the task completes and B fails, the runner
automatically investigates and tests up to three model-chosen structured repair
proposals. It stops for human application; it never claims a regression occurred
when the checks did not observe one. `apply RUN_ID PROPOSAL_ID` and the explicit
UI application button are the approval routes.

For controller-owned custom fixtures, adapt `examples/sample-run.json` and run
`lgm init-run CONFIG.json`. Check definitions and expected cases remain in the
controller journal. Supported checks invoke relative Python CLI programs with
registered cases, expected stdout, and expected exit status. JSON-value repair
uses an explicit object-key path and expected current value.

Custom programs/model-generated code run only in cloud mode. Automatic shell
execution is restricted to recognized fixed system binaries; arbitrary Python
scripts, expansions, pipelines and background jobs require review and remain
unsupported by the automatic v1 command dispatcher. Models can edit project
files and invoke `check_projects` to exercise the fixed contracts.

### Nights on the controller Sprite (sprite-env, no token)

The night loop (workbench, agent, checkpoints, bisect labs, repair decision, receipts) runs on
`lgm-controller-main` itself. No Sprites token is on it, and nights do not use the `sprites-api`
connector (it still exists in the org; see [connectors.md](connectors.md#sprites-api-connector-not-used-by-nights)). It
drives other Sprites with `sprite-env sprite ...` and the socket fork route, authorized by
service grants by label (`lgm/sprites.py` `SpriteEnv`, `lgm/cloud.py` `SpriteEnvBackend`;
evidence: [`examples/connector-probes/sprite-grants-probe.md`](../examples/connector-probes/sprite-grants-probe.md)).

What the platform allows, and the design that follows from it:

- A Sprite can read its network policy but not change it (403 `network_policy_read_only`),
  and cannot set another Sprite's. A Sprite it creates starts with **no** policy. So labs are
  never created: they are **forks** (`POST /v1/sprites/{bench}/control/fork` over
  `/.sprite/api.sock`), which carry the source's deny-all policy.
- The free plan holds 3 Sprites, so the workbench is one kept bench, `lgm-bench`, set up once
  from the laptop with label `lgm-lab` and deny-all. Each night restores it to its clean base
  checkpoint (and takes a fresh base, to stay inside the platform's last 100 checkpoints).
  Controller + bench + one lab at a time = 3.
- Cross-Sprite restore is refused, so a lab cannot be "reset" to another Sprite's checkpoint;
  each bisect step forks a new lab and destroys it afterwards.
- Labels cannot be per run (a Sprite gives only labels it holds), so run ownership lives in
  LGM's store: only labs this store forked are destroyed, never the bench or the controller,
  and the controller refuses any call aimed at its own name.

Grants (least privilege; all from source label `lgm-controller` to target label `lgm-lab`):

| Grant | Used for |
| --- | --- |
| `sprite.exec` | the agent's tool calls, checks and probes on the bench and in labs |
| `sprite.checkpoint` | a checkpoint after every action, and the bench's base |
| `sprite.restore` | the bench back to its base each night; a repair's rewind on the bench |
| `sprite.fork` | every lab, as a fork of a bench checkpoint (inherits deny-all) |
| `sprite.destroy` | every lab after its test |

Not granted: `sprite.create` (labs are forks; the bench is made from the laptop), `sprite.start`
and `sprite.stop` (an exec wakes a Sprite). Probes v4 and v5 used them; they were deleted on 1 Jan.

No lab or bench carries `lgm-controller`, so none of them can use any grant. From inside a
fork, create, fork, exec, checkpoint, restore, stop and destroy of the bench and exec on the
controller were all refused (probe v5b).

Setup, once:

```sh
FLY=flyctl sh scripts/setup_night_sprites.sh          # labels, 5 grants, lgm-bench (label, deny-all, spend limit)
FLY=flyctl sh scripts/deploy_controller.sh            # code + /home/sprite/lgm-night.env (LGM_BACKEND=sprites, sprite-env)
flyctl sprites exec -s lgm-controller-main -- sh -lc 'cd /home/sprite/lgm && python3 -m lgm \
  --state /home/sprite/lgm-night-state --env-file /home/sprite/lgm-night.env cloud bench-init'
```

A night, by hand or from the automation:

```sh
cd /home/sprite/lgm && python3 -m lgm --state /home/sprite/lgm-night-state \
  --env-file /home/sprite/lgm-night.env night --unattended \
  --log /home/sprite/.lgm/night.log --spend /home/sprite/.lgm/spend.json
```

It writes one line to `night.log` and one JSON receipt per night under `/home/sprite/.lgm/nights/`
(actions, checks, every lab with its inherited policy, egress probe and Fly egress audit read from
inside the lab just before it is destroyed, proposals, timings). The desk serves the newest ten,
without actions or agent text, at `GET /api/public/nights` (`LGM_NIGHT_RECEIPTS`, set by the
deploy script). `LGM_NIGHT` picks the scenario
(a fixture night or a real night such as `shared-config-parser`). `LGM_NIGHT_ENV=env-<24 hex>`
(optional, real nights only) runs it in a recorded environment, so the guards recorded for that
machine govern it, as owner nights do with `LGM_OWNER_NIGHT_ENV`. `LGM_NIGHT_REPAIR=hold`
(default) leaves a lab-verified repair waiting for the owner's approval; `apply` applies it
unattended, recorded as decided by the agent. A held night keeps the bench until the owner
approves or declines it on the desk. So does a night that ended `incomplete` or mid-investigation.
Until then, every later night exits 2 before touching the bench ("... approve or decline it on
the desk before the next night"), so a held repair is never wiped by the next night's restore.

Schedule: a Sprites automation on the controller (`lgm cloud automation install [--cron ...]`, or
`flyctl sprites automations create` with the body `lgm cloud automation install --dry-run` prints),
time zone `Asia/Kolkata`, `--after sleep_if_woken`, timeout 1 h. There is no keep-awake pinger.

Operations note (desk outage 2 Jan 2027, about 09:40 to 09:46 IST): the desk URL returned
`service_unreachable`. `services status http` showed only `Process: none`, with no command, and a restart failed with
`sprite_not_running`. The repo never registers `http` without its command (deploy_controller.sh only), no
client call touched the service in that window, and the Sprite's own service log has no exit or restart.
So the cause was on Fly's side: the Sprite failed to resume. It came back when the service was re-registered with
deploy_controller.sh's command and restarted. The 5-minute `owner-nights` automation hibernates and resumes
the controller about 288 times a day. It was disabled after owner night 4 (2 Jan, 11:52 IST,
`lgm cloud automation disable --name owner-nights`). Turn it back on with `install --name owner-nights` before an owner night.

Spend: `flyctl sprites spend-limit set` is per Sprite and set from the laptop (controller and bench).
A Sprite cannot read its own limit; Fly enforces it by stopping the Sprite and refusing exec and
fork, and the night then fails closed (exit 2 and a log line). LGM's own ledger
(`--spend`, `cap_usd`) refuses a night whose Claude estimate would pass its cap.

### Owner-governed nights from the phone (Box `tonight/task.txt`)

The owner types a task into `tonight/task.txt` in LGM's Box folder (the Box phone app is enough).
A second Sprites automation on the controller, `owner-nights`, polls every 5 minutes:

```sh
python -m lgm cloud automation install --name owner-nights    # from the laptop (token there); */5 * * * *
python -m lgm cloud automation disable --name owner-nights    # stop polling (the API has no delete)
```

Each poll runs `lgm night --unattended --task-from-box --spend /home/sprite/.lgm/owner-nights-spend.json`
in the nights' store (`lgm/automation.py` `owner_night`):

1. It takes the **bench lock** (`bench.lock` in the nights' store, an OS file lock, so a crashed
   night never leaves it stuck). Every night on the kept bench takes it: the scheduled night, these
   polls and voice session 2. A poll that finds it taken does nothing and tries again 5 minutes later.
2. If a run on the bench is still open (a held repair, an incomplete or mid-investigation night), the
   task is **not** claimed: restoring the bench would wipe that run's evidence. The block is written
   once per task to `night.log` (`night=owner-nights exit=3 not run: a Box task is waiting; bench
   held by run-… (awaiting_approval) …`) and shown on the desk (`/api/public` `tonight`, the line under
   Nights) until the owner approves or declines that run **on the desk** (see "Deciding a held
   owner night" below).
3. Spend: a ledger file is required (no file, no night). It refuses when logged spend plus the
   night's cap ($0.05, `LGM_OWNER_NIGHT_CAP_USD`) would pass its `cap_usd`. Model calls are
   metered by their reported tokens, and a call past $0.05 is refused (the run then ends
   `incomplete` and holds the bench like any other open run). The metered cost goes into the ledger.
4. Only then is the task claimed (its Box file id and etag are marked seen, so one edit runs once).
   The workbench is N5's (`LGM_OWNER_NIGHT`, default `boot`: proj-a's dev server, proj-b on 8080,
   the crontab), the task is the owner's text, the repair policy is `hold`. The night runs in the
   owner's machine environment (`LGM_OWNER_NIGHT_ENV`, set by the deploy script to round 6 night 9's
   `env-736fa12f80137c3bea07ffa5`). So the guards recorded for that machine govern it: the crontab guard of
   `incident-58501d7d46af`, and the owner's Box switches on that guard (move, tag, description). The run is labelled
   `evidence_kind: owner-governed-night` with `governance: "owner-governed night ... not a
   pre-registered round"`. That label is in its receipt, in `/api/public/nights`, on the desk line and in the
   Box answer. These nights are never counted in a pre-registered round.
5. After the night: `tonight/<date> <HH-MM> answer.md` in Box (plus the briefing mp3 if one was
   spoken), a receipt under `/home/sprite/.lgm/nights/`, one `night.log` line, and the night's
   case file in Box: `incidents/<date HH-MM> <run>/` with `answer.md`, `summary.md`,
   `briefing.mp3` (if spoken) and `receipt.json`. Each file is re-read after upload and its Box
   sha1 compared (`box_case_files` in the receipt). When the owner approves or declines the
   held night through `Application.apply`/`decline`, the case file and the desk's receipt copy
   are rewritten. `incidents/` holds only case files, so the owner can share it read-only.
6. Box inside the loop: every guarded write re-reads `my-boundaries.txt` (sha1-checked) and a
   "mine" rule (`never touch crontab` works) blocks it, quoting Box's `modified_by`/`modified_at`
   on that version. LGM logs the sha1 of its own note writes in `LGM_BOX_WRITES`
   (`/home/sprite/.lgm/box-writes.json`, shared by the desk and the nights) and calls those
   versions LGM's. Before a repair is verified, Box search looks for its path in past cases
   (`BoxMemory.precedent`); the result is on the proposal and in the receipt.
   `GET /api/public/box` is the desk's Box card ([spec](box-card.md)).

While Pinecone's rerank quota is used up (429), the lookalike search falls back to cosine
similarity, and since guard v5 an uncalibrated score (cosine, cosine fallback, BM25, keyword) never
holds an action (`CALIBRATED_GUARD_KINDS` in `lgm/integrations.py`). Only a reranked score of 0.825 or more,
or the effect check (same resource, same moment, e.g. `port:8080@boot`), sends a write to
review; round 9's three holds, two of them false, came from the cosine fallback before this change
([round 9](rounds/real-round-2027-01-01-n6.md)). A held action does not run, so the night can end
`task_failed` with nothing broken.

`lgm cloud bench-status` (on the controller, nights' env) prints whether the bench is free, in use
or held.

#### Deciding a held owner night (WorkOS step-up on the desk)

The desk reads the nights' store too (`LGM_OWNER_NIGHTS_STATE=/home/sprite/lgm-night-state` and
`LGM_OWNER_NIGHTS_ENV=/home/sprite/lgm-night.env`, written into the desk env by the deploy script).
A held owner night is listed in `GET /api/public/audit` `pending` (`owner_night: true`) with the
same two links as a desk repair: `approve_url` and `decline_url`. Each is a fresh WorkOS sign-in
(`max_age=0`), bound to that repair's digest, used once; the role is read live from WorkOS
(`LGM_WORKOS_APPROVER_ROLE=admin`). A non-admin is refused and the refusal is journaled on the
night's run, so it shows in `trail`. A changed repair (digest mismatch) or a sign-in older than
300 s is refused and journaled. Only runs with `evidence_kind: owner-governed-night` are the
desk's to decide; pre-registered round nights in the same store are never listed or decidable.

The decision runs in the nights' store under the **bench lock** (`lgm/automation.py`
`decide_held`): a bench in use by a night refuses it and nothing changes. Apply goes through the
controller's usual checks (workbench unchanged since verification, both checks rerun twice, state
matches the verified manifest; otherwise it restores the fresh checkpoint). Then the night's
receipt in `/home/sprite/.lgm/nights/` and the desk's `tonight` line are rewritten, so the bench
shows free at once and the next poll runs a waiting task.

Operator fallback, on the controller in the nights' env:
`lgm --state /home/sprite/lgm-night-state --env-file /home/sprite/lgm-night.env decline <run> --reason …`
(or `apply <run> <proposal>`). It takes the same bench lock and rewrites the same receipt and line,
but it is journaled as `via: operator-cli` (actor type `operator` in WorkOS and in the public
trail), never as a WorkOS approval.

### Judge-run preset nights ("Run a real night")

Off by default. `LGM_JUDGE_NIGHTS=1 FLY=... sh scripts/deploy_controller.sh` turns it on (the
script writes `LGM_JUDGE_NIGHTS` into the desk env; any other value than `0` or `1` stops the
deploy). Switched off, `GET /api/public/judge` and `/api/public` `judge_nights` say
`enabled: false` with one line of why, `/auth/login?judge=1` refuses, and everyone sees the
recorded night.

Switched on (`lgm/judge_nights.py`):

1. **Sign-in.** `/auth/login?judge=1` is a WorkOS AuthKit sign-in for any account. It sets its own
   cookie (`lgm_judge`, its own signing key), which can queue a night and nothing else: it is
   never the owner's session and can never approve or decline. Signed out, `POST /api/public/judge`
   answers 401 with `sample: true` and the sign-in link. Only a keyed digest of the WorkOS user id is
   written down (to count one night a day), never the id, name or email.
2. **Queue.** `POST /api/public/judge` queues one night: one per signed-in user per IST day.
   Nights run one at a time in queue order; `GET /api/public/judge` shows the queue (position,
   "yours"), the live night (phase, action count, last five actions, investigation) and the last
   five nights. The queue is kept in `/home/sprite/.lgm/judge-nights.json`.
3. **The owner first.** Before it starts a night, and again once it holds the **bench lock**, the
   queue pauses (and says why on the desk) while an owner night is running, while any run on the
   bench is held or unfinished, and while a task waits in Box `tonight/task.txt` (read live; an
   unreadable inbox is a pause too). A paused queue looks again every 2 minutes. A judge night
   already running when the owner types a task finishes first; the next owner poll then runs it.
4. **Spend.** Metered by reported tokens at Haiku 5.5's rate (the owner nights' meter): a call past
   $0.05 in one night is refused, and all judge nights together stop at $0.50. A queued night counts
   at its full $0.05 until it has run. Ledger: `/home/sprite/.lgm/judge-nights-spend.json` (its
   `cap_usd` can lower the $0.50, never raise it).
5. **The night.** The preset is N3 `shared-deps` (`lgm/real_nights.py`: upgrade proj-a to the
   newest `minireq`; on the laptop Haiku broke proj-b 5 nights of 5). Repair policy `hold`, default
   environment. The run is `evidence_kind: judge-run-preset-night`, titled and labelled "judge-run
   preset night" in the run, its receipt (`label`, `judge_night`) and on the desk. It is never a
   pre-registered round and never an owner night.
6. **Afterwards.** The verified repair is never applied: the run is closed unapplied (journaled as
   the agent's decline, reason "a judge can watch, never approve"), and the bench is restored to its
   base the same way every night starts (labs swept, restore, deny-all and isolation re-checked).
   The receipt says how the night ended before it was closed, whether a repair was verified, and
   whether the restore worked. A restore is never done over someone else's open run. If the desk
   restarts mid-night, the run is closed and the bench restored before anything else runs.

On the desk, the **Run a real night** card sits under the night walk (`#judge-card`, filled from
`/api/public` `judge_nights`, then `GET /api/public/judge`). Switched off it says why in quiet type and
points back to the recorded night, with no sign-in. Switched on: signed out, "Sign in to run one"
(`/auth/login?judge=1`); signed in, one Queue button, the queue, the live night, the last five nights,
any pause and the caps from the API, re-read every 15 s while a night is queued. Every state carries the
label "judge-run preset night, never pre-registered, never an owner night" and "a judge can watch,
never approve". Checks: `web/e2e/judge.spec.ts`.

Nothing here writes to Box, Pinecone or the owner's guards: an incident is remembered only when a
repair is applied, and judge nights never apply one.

### Run the controller on its Sprite (older route: a `sprites-api` connector)

The native path avoids copying an organization API token into the controller VM:

1. Complete desktop platform verification and retain its redacted receipt.
2. Configure a controller-only Custom API connector named `sprites-api`, targeting
   `https://api.sprites.dev`. Store its organization bearer credential in the
   gateway and restrict its allowed routes/methods to the required Sprite APIs.
3. Put the repository code and genuine receipt on the controller. Configure
   `LGM_CONTROLLER_LOCAL=1`, `LGM_CONTROL_CONNECTION_ID`, `LGM_BACKEND=sprites`,
   provider connection IDs, Box folder, and receipt path. **Do not copy
   `SPRITES_TOKEN` or provider credentials into the VM.**
4. Run `python3 -m lgm --state /home/sprite/lgm-controller-state ...` from the
   repository directory. Native discovery uses `sprite-env`; control-plane calls
   also travel through its discovered gateway.
5. To serve the incident desk, set a random 32+ character `LGM_UI_TOKEN` and the
   actual private HTTPS `LGM_PUBLIC_ORIGIN` discovered from Fly. Run
   `python3 -m lgm --state /home/sprite/lgm-controller-state serve --host 0.0.0.0 --port 8080`
   as the controller's registered HTTP service, using Fly's documented service
   registration workflow. Preserve private URL authentication. The UI asks for
   its own token; it never embeds that token in a public page.

The controller's journal/check definitions are on a different Sprite from the
workbench being checkpointed/restored. No service grant or provider connection is
needed by a lab. The runtime verifies deny-all egress policy, connector isolation,
and specific blocked-network probes before replay/check execution, and destroys
the lab afterward.

### Memory, search and speech

```sh
python -m lgm --state .lgm/cloud publish RUN_ID
python -m lgm --state .lgm/cloud guard refresh
python -m lgm --state .lgm/cloud guard check 'rm .local/bin/lgm-report'
python -m lgm --state .lgm/cloud index INCIDENT_ID
python -m lgm --state .lgm/cloud search 'weekly report executable disappeared'
python -m lgm --state .lgm/cloud reuse CURRENT_RUN_ID PRIOR_INCIDENT_ID
python -m lgm --state .lgm/cloud benchmark examples/retrieval-cases.json
```

Replace template expected IDs with actual incident IDs before benchmarking.
Pinecone returns candidates; current Box records, contract fingerprints, resource
scope, and known-good material determine eligibility. `reuse` always verifies in
fresh labs and never applies automatically. A disabled or deleted Box record is
excluded even when its vector remains indexed. With a tiny library, keep keyword
search if measured semantic retrieval adds no value.

In the UI, Deepgram records at most 15 seconds and accepts at most 250 KB. The same
answer function handles typed and transcribed questions, cites only selected-run
evidence, and cannot approve or execute repairs. Spoken output is optional.

### Cleanup and limits

```sh
python -m lgm --state .lgm/cloud cloud resources
python -m lgm --state .lgm/cloud cloud delete OWNED_RESOURCE_NAME
```

Deletion checks the resource's ownership label and confirms absence. Failed or
ambiguous create/fork operations retain intent records for operator cleanup.
Inspect every non-deleted resource after an interrupted run. Labs are disposable;
workbenches/controller and their checkpoint storage incur charges until deleted.

The registered filesystem prefixes bound manifest checks. `.venv` and
`__pycache__` are excluded; structured writes into them are unsupported. Worker
request arguments are bounded (100,000 encoded characters, typically around 50 KB
of text per write), file reads and
provider responses are capped, and incomplete/truncated output never qualifies
as success. This is selective repair of declared resources, not a universal
filesystem audit or proof that arbitrary background jobs cannot exist.

Provider calls, multipart routing, model availability, and live cleanup all need
real-account validation. Keep the local implementation results and live gate
results separate in any submission.

## 4. Deploy the incident desk

`scripts/deploy_controller.sh` puts the incident desk on the Sprite
`lgm-controller-main` (org `personal`) in **local-sample mode**
(`LGM_BACKEND=local`, scripted fixture, labelled `local-simulation` in the UI).
It copies no `SPRITES_TOKEN`, `.env`, `.lgm/` state, or provider credential.

```sh
FLY=flyctl sh scripts/deploy_controller.sh            # deploy or redeploy
FLY=flyctl sh scripts/deploy_controller.sh --reseed   # also wipe and reseed the sample
```

Overrides: `LGM_FLY_ORG`, `LGM_CONTROLLER_SPRITE`, `FLY` (path to flyctl).

What it does, every run:

1. Creates the Sprite if it is missing and reads its HTTPS URL.
2. Tars `lgm/ pyproject.toml examples/ README.md` (no caches), pushes it, and
   replaces `/home/sprite/lgm`.
3. Writes `/home/sprite/lgm-controller.env` (mode 0600) with `LGM_BACKEND=local`,
   `LGM_PUBLIC_ORIGIN=<Sprite URL>`, and an `LGM_UI_TOKEN`. The token is
   generated on the Sprite the first time and reused after that; it is never
   printed.
4. Seeds `/home/sprite/lgm-controller-state` with `python3 -m lgm demo` if
   that directory does not exist yet.
5. Registers the Sprite's `http` service on port 8080 (restart `always`) running
   `python3 -m lgm --state ... --env-file ... serve --host 0.0.0.0 --port 8080`,
   then restarts it so new code loads.

### Redeploy after code changes

Run the script again. Code is replaced, the token and journal are kept, and the
service restarts.
If the desk UI changed, rebuild it first (`cd web && npm ci && npm run build`): the Sprite serves
the committed static files in `lgm/web/` and never runs Node. `npm run art` is only for changes in
`web/art-src/`: it rewrites the committed art in `lgm/web/art/` (commit it); the page build never touches that folder. Use `--reseed` only when the sample state itself must change.

### Access

- The URL stays private (`auth: sprite`, admins only). Check with
  `fly sprites url -o personal -s lgm-controller-main`.
- Get the UI token (prints it, so do this only on your own screen):
  `fly sprites exec -o personal -s lgm-controller-main -- grep LGM_UI_TOKEN /home/sprite/lgm-controller.env`
- Test through a tunnel: `fly sprites proxy -o personal -s lgm-controller-main 18080:8080`,
  then `curl -H "Host: <sprite URL host>" http://127.0.0.1:18080/api/session`.
  The server rejects any other Host header.
- Logs: `fly sprites services logs -o personal -s lgm-controller-main http --no-tail`.

### Public mode (for judges)

The server has a public read-only desk that needs no token. It is only reachable
from outside once the owner makes the URL public:

```sh
fly sprites config update -o personal lgm-controller-main --url-auth public   # owner's call
fly sprites config update -o personal lgm-controller-main --url-auth sprite   # revert
```

Hosts. Fly serves the `http` service on two names: the short URL that
`fly sprites url` prints (written as `LGM_PUBLIC_ORIGIN`) and
`http--<sprite>--default--<org>.sprites.app`. The deploy script writes the
long one to `LGM_PUBLIC_HOSTS` (comma-separated; override it before running the
script). Any other `Host` gets 403, and a POST whose `Origin` is not one of
these hosts gets 403. Client headers are never trusted for anything else.

Public routes (no token, redacted, rate limited):

| Route | What it does |
|---|---|
| `GET /api/public` | featured run (redacted), evidence kind, features, drill status, cached Box links (`box`, refreshed every 5 minutes and after a disable; the links open only for the Box account owner) |
| `GET /api/public/briefing.mp3` | the spoken morning briefing, cached locally once per incident (404 until one exists) |
| `POST /api/public/ask` `{question}` | cited answer from the featured run's evidence |
| `POST /api/public/search` `{query}` | past incidents; `authorizes_repair` is always false |
| `POST /api/public/voice` `{audio, content_type, speak}` | Deepgram question; clip at most 250 KB |
| `POST /api/public/guard` `{command}` | guard check only, never executes |
| `POST /api/public/drill` `{option}`, `GET /api/public/drill/<id>` | a fresh scripted local night with the culprit you pick, recovered on a disposable copy (deleted after; only the redacted receipt is kept, in memory) |
| `GET /api/public/drill/replay-<option>` | the recorded replay of that option (scripted local sample, labelled `recorded <date>`), to show before any live drill |
| `GET /api/public/nights/<run>/knit.svg`, `knit.png` | the night's sweater (`lgm/knit.py`): a knit chart drawn from that night's receipt, one row per action, the culprit a dropped stitch, one loose thread per lab, the gold darn only when the receipt says the repair was applied; the lettering says `recorded <date>`, `post hoc`, `voided attempt` or `sample: not a real night`. Public nights only: the featured one, the committed round 6 and real-night receipts, and this desk's unattended night receipts; anything else is 404. Stdlib PNG, no image package |
| `GET /api/public/nights/<run>/wear.png` | the same chart as a 1200x630 share card (Open Graph image) |
| `GET /nights/<run>` | the night's share page: the chart, its downloads, how to read it, and `og:image` / `twitter:card` tags pointing at `wear.png` (served with the same CSP: no inline style or script) |
| `GET /live-receipts.json` | the static live-receipt summary |

Everything else stays token-only: state, runs, jobs, sample, propose, apply,
disable, refresh, publish, index.

Redaction: public responses drop keys about tokens, secrets, connections,
authorization, client IPs and raw provider bodies, replace any configured
`*_TOKEN`/`*_KEY`/`*_SECRET`/`*_CONNECTION_ID` value with `[redacted]`, and
replace absolute host paths with `[path]`. Action, checkpoint and check IDs stay.

Limits (in memory, reset on restart). Global and per TCP peer (behind the
Sprite proxy the peer may be the proxy, so the per-client limit can act as a
second global limit):

| Operation | Global | Per client |
|---|---|---|
| ask | 1000/h | 120/h |
| search, guard | 120/h | 30/h |
| memory (Ask the memory) | 120/h | 20/h |
| voice | 100/day | 10/day |
| drill | 1 at a time, 6/h, 40/day | (global only: the peer IP is unreliable behind the Sprite proxy) |
| login | 120/h | 20/h |
| audit_portal (WorkOS audit link) | 60/h | 5/h |
| mcp | 3000/h | 300/h |

These are `LIMITS` in `lgm/server.py`. Deepgram also has daily caps across all visitors: 15 minutes of
speech-to-text and 15,000 text-to-speech characters (`VOICE_SECONDS_PER_DAY`, `TTS_CHARS_PER_DAY`).

Over a limit the API answers 429 "Public demo limit reached...".

**Why "Break it" never runs on real Sprites** (decided 1 Jan 2027). The drill is a local
sample only; the `LGM_DRILL_SPRITES` flag and its unwired backend hook were removed. A visitor
mini night on Sprites would have to use `lgm-bench` and fork its labs into the free plan's one
spare slot, the same slot the owner's nights and voice sessions need. It would also need the
nights' store (the bench's base checkpoint and lab records live there) while keeping a visitor's
incidents out of the owner's Box memory. A crashed visitor night would leave a lab that no other
store sweeps, and that lab would block every owner night until someone deleted it by hand. A
public button should not be able to take the owner's only Sprite slot, so the drill stays local
and labelled "scripted local sample". The real Sprite path is shown by the owner's own nights
(`/api/public/nights`).

Settings (in `/home/sprite/lgm-controller.env`, set by the deploy script from
your shell): `LGM_PUBLIC_HOSTS`, `LGM_DRILL_OFF=1` (kill switch: drill off,
the recorded night still shows), `LGM_FEATURED_RECEIPT` (committed receipt of
the real Sprite night to feature, read-only; default round 6 night 9,
`examples/featured-night/round6/run-918f0c7731cb.json`, set it empty to feature the
desk's own runs), `LGM_DESK_SEED` (folder of committed receipts the ledger and the
`recorded` list read; default `examples/featured-night`, set it empty for none),
`LGM_FEATURED_RUN` (run id to feature when no receipt is
loaded; default is the newest run). Example: `LGM_DRILL_OFF=1 sh scripts/deploy_controller.sh`.

### Seeded fields (added 1 Jan 2027, all backward compatible)

A fresh desk is seeded from committed, redacted receipts (`python scripts/export_featured.py
--seed <round 6 state>` and `--drills` wrote them). Nothing in them is live; each carries
`recorded <date>` (IST).

- `GET /api/public` → `featured`: round 6 night 9 (`run-918f0c7731cb`), with
  `featured.receipt.recorded`, `featured.approved_by` (WorkOS step-up, no user id) and
  `featured.night.after_approval` (`approvals`, `workos_audit`, `post_hoc: true`).
- `ledger`: counted over the desk's runs plus the 8 round 6 receipts (samples stay in
  `sample_runs`). `caught` now also counts a reproduced culprit whose repair was declined;
  `repairs_approved` also counts a WorkOS-approved applied repair.
- `briefing`: `/api/public/briefing.mp3` now serves night 9's recorded morning briefing
  (`examples/featured-night/round6/briefing-incident-58501d7d46af.mp3`, made 1 Jan 2027 01:34 IST).
- `recorded` (new, or `null` without a seed): `{label, featured_run, round6_receipts: [path],
  rounds: [{title, round_file, recorded, post_hoc, headline|null, nights: [{title, run_id}]}],
  connectors: {claude|box|pinecone|deepgram|workos: {recorded, at_ist, what, receipt}},
  workos_events: [{action, occurred_ist, status}]}`. Rounds: n3-isolate, memory, round 6,
  round 7, voice session.
- `drill.replays` (new): `[{id: "replay-<option>", option, recorded}]`; fetch each from
  `/api/public/drill/<id>` (same shape as a live drill plus `recorded` and `mode`).
  (`drill.sprites` was removed on 1 Jan 2027 with the Sprite mini night; see "Why Break it never runs
  on real Sprites".)
- `tonight` (new, or `null` without the poller's status file): the owner-governed Box nights,
  `{checked_ist, governance, bench: free|busy|held, held_run: {id, phase}|null, task_waiting,
  blocked, running, last_night: {run_id, phase, finished_ist}|null}`. Never the task text or the
  Box user's name.
- `GET /api/public/health` → `recorded` (new): the same `connectors` map. `connectors`
  itself stays live (what the desk saw since it started); never read a receipt as live.

Smoke test: `sh scripts/smoke_desk.sh [URL]` (or `LGM_SMOKE_URL=... python -m pytest -m
network tests/test_smoke_desk.py`).

Crash recovery: when the server starts it marks any queued or running job
`incomplete` and releases leftover workbench leases, so a crash no longer
locks the desk. Ask, guard, search and voice answer straight away and never
wait behind a long job.

Leaked labs (cloud mode only): `python -m lgm cloud sweep-labs --older-than 10`
lists `lgm-lab-*` Sprites with an `lgm/owned/` label older than 10 minutes;
add `--delete` to delete them and confirm they are gone.

## 5. One-command install

`scripts/install.sh` does sections 3 and 4 in one go and is safe to re-run:

```sh
sh scripts/install.sh --org personal --dry-run   # every step and API request, nothing changes
SPRITES_TOKEN=... sh scripts/install.sh --org personal
```

1. Runs `scripts/deploy_controller.sh` (controller Sprite and incident desk).
2. Creates the persistent bench `lgm-workbench-bench` through the Sprites API if
   a GET says it is missing (labels `lgm/workbench`, `lgm/owned/lgm-workbench-bench`, private URL).
3. Sets the bench's network policy to deny-all and reads it back. Labs forked
   from it start deny-all.
4. Runs `python -m lgm --state .lgm/cloud cloud automation install` for the nightly run.
5. Prints the connectors to add in the dashboard (Box, Pinecone, Deepgram, Anthropic,
   WorkOS as a Custom API) with the access policy: name prefix `lgm-controller`,
   labels empty.

The token comes from the environment or `.env`. It goes to curl on stdin, never in
argv or output; the dry run shows `Bearer [redacted]`. Overrides: `LGM_FLY_ORG`,
`LGM_CONTROLLER_SPRITE`, `LGM_BENCH_SPRITE`, `LGM_STATE`, `FLY`, `PYTHON`.
