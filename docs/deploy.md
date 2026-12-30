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

## Make it public (for judges)

```sh
fly sprites config update -o personal lgm-controller-main --url-auth public
```

A public visitor can load the page (`/`, `/style.css`, `/app.js`) and
`/api/session`, which only says a token is required. Every other API call,
including state, runs, jobs, sample, propose and **apply**, needs
`Authorization: Bearer <LGM_UI_TOKEN>` plus a same-origin check, so repairs
cannot be triggered anonymously. Without the token a visitor sees an empty desk.
To let judges explore, share the token privately or add a read-only mode first.
Revert with `--url-auth sprite`.
