# Sprite-to-Sprite control through service grants (probes, 1 Jan 2027, 15:30–16:15 IST)

Question: with service grants by label, can `sprite-env sprite ...` run inside `lgm-controller-main`
(no token on the Sprite) create, exec in, checkpoint, restore and destroy another Sprite?

Written from `fly sprites grants --help` and `sprite-env sprite --help` only. Every step and its
output (org name, org id, connector ids and billing links redacted) is in the `.jsonl` next to each probe.

**Answer: yes, including fork.** With grants named `sprite.<action>` from label `lgm-controller` to
label `lgm-lab`, and the controller carrying both labels, the controller created a lab Sprite, ran a
command in it, checkpointed it, restored it, stopped it and destroyed it, all without a token on the
Sprite (probe v4). With a `sprite.fork` grant added, the controller **forked** a deny-all bench's
checkpoint into a lab through `POST /v1/sprites/{bench}/control/fork` on `/.sprite/api.sock`, and
forked that fork again (depth 2); both forks had the bench's files, label and deny-all policy (probe v5b).

**What LGM uses:** forks. The bench `lgm-bench` is made once from the laptop (label `lgm-lab`,
deny-all policy, because a Sprite cannot set any policy itself). Every night the controller restores it
to a clean base checkpoint, and every lab is a fork of one of its checkpoints, so it is born deny-all.
Created labs are **not** used as sandboxes: v5 showed they start with no policy and nothing on a Sprite
can give them one.

| Probe | Script | Receipt | What it showed |
| --- | --- | --- | --- |
| v1, 15:30 | [`sprite_grants_probe.sh`](../../scripts/sprite_grants_probe.sh) at commit c1749b9 | [`sprite-grants-probe.jsonl`](sprite-grants-probe.jsonl) | Grants named `restore`, `checkpoint`, `create`, `fork`, `exec`, `destroy` (no `sprite.` prefix) are accepted by flyctl but authorize nothing: every `sprite-env sprite` call **403** |
| v2, 15:49 | [`sprite_grants_probe.sh`](../../scripts/sprite_grants_probe.sh) | [`-v2.jsonl`](sprite-grants-probe-v2.jsonl) | With `sprite.*` names: **exec, checkpoint, restore and destroy of a flyctl-created target worked**. `create` **403 `labels_not_held`**: "a sprite can only give the sprites it creates labels it carries itself" |
| v3, 15:52 | [`sprite_grants_probe_v3.sh`](../../scripts/sprite_grants_probe_v3.sh) | [`-v3.jsonl`](sprite-grants-probe-v3.jsonl) | Controller also carries `lgm-lab`: **create accepted**. The API ignores a requested `id` and assigns a name, so the follow-up calls by the requested id were 404 and two labs were left running; both were destroyed from the laptop at about 16:05 and `sprites list` confirmed. A create with a `source` checkpoint was accepted but made a fresh Sprite (`fork_depth` 0). We read that as "no fork"; that was overclaimed: a fork route was **not yet found** (v3 also aimed its follow-up calls at a lab id that did not exist). v5b found it. Extra creates hit the free plan's 3-Sprite limit (402) |
| v4, 15:56 | [`sprite_grants_probe_v4.sh`](../../scripts/sprite_grants_probe_v4.sh) | [`-v4.jsonl`](sprite-grants-probe-v4.jsonl) | Lab addressed by its returned name: create → exec (`seeded`) → checkpoint → exec (`dirty`) → restore → exec (`seeded`) → stop → destroy, **all exit 0**. Grants deleted, labels removed, `sprites list` shows only `lgm-controller-main` |
| v5, 16:06 | [`sprite_grants_probe_v5.sh`](../../scripts/sprite_grants_probe_v5.sh) | [`-v5.jsonl`](sprite-grants-probe-v5.jsonl) | Grants recreated (and kept). A **created** lab has **no network policy** (laptop: "can reach the internet"; `curl https://api.anthropic.com/` answered 404, so it got there). Setting or deleting its policy from inside: **403 `network_policy_read_only`**. **Cross-Sprite restore refused**: the workbench's checkpoint on the lab answered 404 `checkpoint_not_found` (short id) and 400 `invalid_checkpoint_id` (full id); the lab kept its own files. From inside the lab: create, exec on the workbench, exec on the controller, checkpoint, restore and destroy of the workbench, and the socket control route: **all 403**. Socket `control/fork` from the controller: 403, because no `sprite.fork` grant existed yet |
| v5b, 16:11 | [`sprite_fork_probe_v5b.sh`](../../scripts/sprite_fork_probe_v5b.sh) | [`sprite-fork-probe-v5b.jsonl`](sprite-fork-probe-v5b.jsonl) | `sprite.fork` grant added. Bench `lgm-bench` made from the laptop with label `lgm-lab` and deny-all. From inside the controller, `POST /v1/sprites/lgm-bench/control/fork` `{"checkpoint_id","new_sprite_name"}` over the socket **made the fork** `lgm-lab-p1` (`fork_depth` 1, root `lgm-bench`, label `lgm-lab`, policy deny `*`, the bench's file). From the fork: DNS for `api.anthropic.com` refused (curl exit 6), and Fly's egress audit for the fork lists the denied lookups. From the fork, 9 `sprite-env` calls (create; exec on the bench and the controller; checkpoint, restore, stop, destroy of the bench; policy delete and policy set) and 5 socket control calls (fork, restore, destroy, exec on the bench; exec on the controller): **all refused**, 403 `forbidden` or 403 `network_policy_read_only`. Fork of the fork (`lgm-lab-p2`, after the bench was destroyed to free the third slot): deny-all and the bench's file carried over. All probe Sprites destroyed; `sprites list` shows only `lgm-controller-main` |

In the in-lab rows the `exit` field is the outer `sprite-env sprite exec --no-stream`, which exits 0 even when the inner command fails; the inner result is the `rc=` line and `exit_status` in `output`. `lab_command` is the decoded command that ran inside the lab.

Grants the probes used: `sprite.create`, `start`, `stop`, `exec`, `checkpoint`, `restore`,
`destroy` (v4, v5), plus `sprite.fork` (v5b). The product keeps only the five a night uses
(`exec`, `checkpoint`, `restore`, `fork`, `destroy`); `create`, `start` and `stop` were deleted
on 1 Jan at about 16:45 IST. The final table is in the [README](../../README.md#grants-who-may-do-what-to-whom)
and [docs/deploy.md](../../docs/deploy.md#nights-on-the-controller-sprite-sprite-env-no-token).

`sprite-env` itself has no fork subcommand; the fork goes through the socket control route. v3's
"no fork" reading was wrong: it targeted a lab id that did not exist. Cross-Sprite restore is
refused (v5). No lab gets any grant, so a lab cannot reach the controller or another lab (v5, v5b).
Because the controller carries `lgm-lab` too, the grants also cover the controller itself; LGM
refuses in code any call aimed at its own name (`tests/test_sprite_env.py`).

This replaces the earlier reading (v1) that service grants only open service ports; v1 used the
wrong service names. The older socket probe ([`../sprite-socket-probe/`](../sprite-socket-probe/README.md))
used `/.sprite/api.sock` without grants and is still correct for that route.
