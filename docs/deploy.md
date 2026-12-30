# Deploy the incident desk to the controller Sprite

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

## Redeploy after code changes

Run the script again. Code is replaced, the token and journal are kept, and the
service restarts. Use `--reseed` only when the sample state itself must change.

## Access

- The URL stays private (`auth: sprite`, admins only). Check with
  `fly sprites url -o personal -s lgm-controller-main`.
- Get the UI token (prints it, so do this only on your own screen):
  `fly sprites exec -o personal -s lgm-controller-main -- grep LGM_UI_TOKEN /home/sprite/lgm-controller.env`
- Test through a tunnel: `fly sprites proxy -o personal -s lgm-controller-main 18080:8080`,
  then `curl -H "Host: <sprite URL host>" http://127.0.0.1:18080/api/session`.
  The server rejects any other Host header.
- Logs: `fly sprites services logs -o personal -s lgm-controller-main http --no-tail`.

## Public mode (for judges)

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
| ask | 240/h | 60/h |
| search, guard | 120/h | 30/h |
| voice | 60/day | 15/day |
| drill | 1 at a time, 6/h, 40/day | 3/h |

Over a limit the API answers 429 "Public demo limit reached...".

Settings (in `/home/sprite/lgm-controller.env`, set by the deploy script from
your shell): `LGM_PUBLIC_HOSTS`, `LGM_DRILL_OFF=1` (kill switch: drill off,
the recorded night still shows), `LGM_FEATURED_RUN` (run id to feature;
default is the newest run). Example: `LGM_DRILL_OFF=1 sh scripts/deploy_controller.sh`.

Crash recovery: when the server starts it marks any queued or running job
`incomplete` and releases leftover workbench leases, so a crash no longer
locks the desk. Ask, guard, search and voice answer straight away and never
wait behind a long job.

Leaked labs (cloud mode only): `python -m lgm cloud sweep-labs --older-than 10`
lists `lgm-lab-*` Sprites with an `lgm/owned/` label older than 10 minutes;
add `--delete` to delete them and confirm they are gone.
