# Sprite-to-Sprite control through service grants (probes, 1 Jan 2027, 15:30–15:59 IST)

Question: with service grants by label, can `sprite-env sprite ...` run inside `lgm-controller-main`
(no token on the Sprite) create, exec in, checkpoint, restore and destroy another Sprite?

Written from `fly sprites grants --help` and `sprite-env sprite --help` only. Every step and its
output (org name, org id, connector ids and billing links redacted) is in the `.jsonl` next to each probe.

**Answer: yes.** With grants named `sprite.<action>` from label `lgm-controller` to label `lgm-lab`,
and the controller carrying both labels, the controller created a lab Sprite, ran a command in it,
checkpointed it, restored it (the file went back to its checkpointed content), stopped it and
destroyed it, all without a token on the Sprite (probe v4).

| Probe | Script | Receipt | What it showed |
| --- | --- | --- | --- |
| v1, 15:30 | [`sprite_grants_probe.sh`](../../scripts/sprite_grants_probe.sh) at commit c1749b9 | [`sprite-grants-probe.jsonl`](sprite-grants-probe.jsonl) | Grants named `restore`, `checkpoint`, `create`, `fork`, `exec`, `destroy` (no `sprite.` prefix) are accepted by flyctl but authorize nothing: every `sprite-env sprite` call **403** |
| v2, 15:49 | [`sprite_grants_probe.sh`](../../scripts/sprite_grants_probe.sh) | [`-v2.jsonl`](sprite-grants-probe-v2.jsonl) | With `sprite.*` names: **exec, checkpoint, restore and destroy of a flyctl-created target worked**. `create` **403 `labels_not_held`**: "a sprite can only give the sprites it creates labels it carries itself" |
| v3, 15:52 | [`sprite_grants_probe_v3.sh`](../../scripts/sprite_grants_probe_v3.sh) | [`-v3.jsonl`](sprite-grants-probe-v3.jsonl) | Controller also carries `lgm-lab`: **create accepted**. The API ignores a requested `id` and assigns a name, so the follow-up calls by the requested id were 404 and two labs were left running; both were destroyed from the laptop at about 16:05 and `sprites list` confirmed. A create with a `source` checkpoint was accepted but made a fresh Sprite (`fork_depth` 0): there is **no fork** through `sprite-env` (its help lists create/start/stop/exec/checkpoint/restore/destroy only). Extra creates hit the free plan's 3-Sprite limit (402) |
| v4, 15:56 | [`sprite_grants_probe_v4.sh`](../../scripts/sprite_grants_probe_v4.sh) | [`-v4.jsonl`](sprite-grants-probe-v4.jsonl) | Lab addressed by its returned name: create → exec (`seeded`) → checkpoint → exec (`dirty`) → restore → exec (`seeded`) → stop → destroy, **all exit 0**. Grants deleted, labels removed, `sprites list` shows only `lgm-controller-main` |

Least-privilege grants the controller needs to run a night (source label `lgm-controller`, target
label `lgm-lab`; the controller also carries `lgm-lab` so it may give it to what it creates):

| Grant | Why |
| --- | --- |
| `sprite.create` | make the workbench and the lab Sprites |
| `sprite.exec` | run the agent's tool calls and the lab tests |
| `sprite.checkpoint` | checkpoint after every action |
| `sprite.restore` | put a Sprite back on a checkpoint (repair, lab reset) |
| `sprite.stop`, `sprite.start` | sleep labs between bisect steps |
| `sprite.destroy` | delete every lab when the night ends |

Not granted: `sprite.fork`, since `sprite-env` has no fork call. Not yet shown: restoring one
Sprite's checkpoint onto a *different* Sprite, which is what a lab "fork" of the workbench needs;
v4 only restored a Sprite to its own checkpoint. No lab gets any grant, so a lab cannot reach the
controller or another lab.

This replaces the earlier reading (v1) that service grants only open service ports; v1 used the
wrong service names. The older socket probe ([`../sprite-socket-probe/`](../sprite-socket-probe/README.md))
used `/.sprite/api.sock` without grants and is still correct for that route.
