# Experimental cloud runbook

This code has not been tested against a live organization. Do not mark any cloud
gate passed until real receipts exist. Use a separate controller state directory
for cloud work and keep the organization token on your desktop during setup.

## Platform first

Follow `platform-setup.md`, configure `.env`, and run:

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

## Controller-only connectors

Use native connector discovery and the dashboard's actual policies. Names and
gateway URLs must come from the platform, not examples in this document.
All runtime workbenches and labs must have **zero accessible connectors**; all
provider/control-plane connections below belong to the controller only.

| Integration | Local configuration | Requirements |
| --- | --- | --- |
| Box reads | `LGM_BOX_CONNECTION_ID`, `LGM_BOX_FOLDER_ID` | Existing incident folder; list folder items and read current JSON file content |
| Box uploads | `LGM_BOX_UPLOAD_CONNECTION_ID`, `LGM_BOX_UPLOAD_QUERY` | A discovered gateway targeting the upload host, supporting multipart create/version and conditional updates |
| Claude | `LGM_CLAUDE_CONNECTION_ID`, `LGM_CLAUDE_QUERY`, `LGM_CLAUDE_MODEL` | A Claude Messages-compatible connector with an available model ID you choose |
| Pinecone | `LGM_PINECONE_CONNECTION_ID`, `LGM_PINECONE_INDEX`, namespace | Existing legacy integrated-embedding record index mapped to `chunk_text`; index-host discovery and pinned `2025-10` record API |
| Deepgram | `LGM_DEEPGRAM_CONNECTION_ID` | HTTP `/v1/listen` and optionally `/v1/speak`; no realtime WebSocket dependency |
| Native controller control plane | `LGM_CONTROL_CONNECTION_ID` | Custom API connector named/searchable as `sprites-api`, targeting `https://api.sprites.dev` |

Box's read and upload APIs use different hosts. Do not assume a gateway for
`api.box.com` forwards upload requests to `upload.box.com`. Discover the upload
host connection. If the platform's Box connector does not provide that routing,
configure an appropriate Custom API connector targeting **the root**
`https://upload.box.com`, with credentials stored in the gateway. The client uses
the documented `/api/2.0/files/.../content` multipart paths. This account-specific
routing must be verified; the code fails closed when it is unavailable.
Never place Box/Pinecone/model/speech keys in workbench or lab files.

The Box folder stores one compact `lgm-incident-INCIDENT_ID.json` per successfully
applied incident. It contains the guard, checks, resource, repair and preconditions.
Deleting or disabling this record changes behavior after the next successful
refresh. A changed existing record is never overwritten by a publication retry.
The raw transcript stays in controller SQLite and is available through the UI/export.

## Desktop-driven development

Set `LGM_BACKEND=sprites` plus the controller, real receipt, Box read/upload IDs,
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

## Run the controller on its Sprite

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

## Memory, search and speech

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

In the UI, Deepgram records at most 15 seconds and accepts at most 500 KB. The same
answer function handles typed and transcribed questions, cites only selected-run
evidence, and cannot approve or execute repairs. Spoken output is optional.

## Cleanup and limits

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
