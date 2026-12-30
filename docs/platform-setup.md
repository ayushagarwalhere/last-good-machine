# Set up the platform gate

The probe is ready to run. The live gate is blocked until these accounts and
connections exist. Do not paste tokens into chat or commit them to Git.

## 1. Fly/Sprites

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

## 2. Box connector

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

## 3. Run and inspect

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
