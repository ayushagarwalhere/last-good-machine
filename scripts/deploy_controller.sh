#!/bin/sh
# Deploy (or redeploy) the incident desk to the controller Sprite.
# Local-sample mode only: no SPRITES_TOKEN or provider credential is copied.
# Usage: sh scripts/deploy_controller.sh [--reseed]
set -eu
# Stop Git Bash on Windows rewriting remote /home/... paths.
export MSYS_NO_PATHCONV=1

FLY=${FLY:-flyctl}
ORG=${LGM_FLY_ORG:-personal}
SPRITE=${LGM_CONTROLLER_SPRITE:-lgm-controller-main}
APP=/home/sprite/lgm
STATE=/home/sprite/lgm-controller-state
ENVFILE=/home/sprite/lgm-controller.env
RESEED=${1:-}

cd "$(dirname "$0")/.."
on_sprite() { "$FLY" sprites exec -o "$ORG" -s "$SPRITE" -- sh -c "$1"; }

if ! "$FLY" sprites info -o "$ORG" -s "$SPRITE" >/dev/null 2>&1; then
  "$FLY" sprites create -o "$ORG" "$SPRITE" --skip-console
fi
URL=$("$FLY" sprites url -o "$ORG" -s "$SPRITE" --json |
  sed -n 's/.*"url": *"\([^"]*\)".*/\1/p')
case "$URL" in https://*) ;; *) echo "no HTTPS Sprite URL: $URL" >&2; exit 1 ;; esac

# Code only: never .env, .lgm/ state, receipts or caches.
BUNDLE=.lgm/deploy-bundle.tgz
mkdir -p .lgm
tar --exclude=__pycache__ -czf "$BUNDLE" lgm pyproject.toml examples README.md
"$FLY" sprites file push -o "$ORG" -s "$SPRITE" "$BUNDLE" /home/sprite/lgm.tgz
rm -f "$BUNDLE"
on_sprite "rm -rf $APP.new && mkdir -p $APP.new && tar -xzf /home/sprite/lgm.tgz -C $APP.new && rm -rf $APP && mv $APP.new $APP && rm /home/sprite/lgm.tgz"

# Connector IDs are not credentials; the gateway holds the keys. Only Deepgram for now.
DEEPGRAM=$(sed -n 's/^LGM_DEEPGRAM_CONNECTION_ID=\([A-Za-z0-9_-]*\)$/\1/p' .env 2>/dev/null || true)

# UI token is generated on the Sprite, kept in a 0600 env file, never printed.
on_sprite "umask 077; T=\$(grep '^LGM_UI_TOKEN=' $ENVFILE 2>/dev/null | cut -d= -f2-); \
[ \${#T} -ge 32 ] || T=\$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))'); \
printf 'LGM_BACKEND=local\nLGM_CONTROLLER_LOCAL=1\nLGM_PUBLIC_ORIGIN=%s\nLGM_UI_TOKEN=%s\n' '$URL' \"\$T\" > $ENVFILE; \
[ -z '$DEEPGRAM' ] || printf 'LGM_DEEPGRAM_CONNECTION_ID=%s\n' '$DEEPGRAM' >> $ENVFILE"

# Seed the scripted local sample once (or again with --reseed).
if [ "$RESEED" = "--reseed" ]; then on_sprite "rm -rf $STATE"; fi
on_sprite "[ -d $STATE ] || (cd $APP && python3 -m lgm --state $STATE --env-file $ENVFILE demo >/dev/null && echo seeded)"

"$FLY" sprites services register -o "$ORG" -s "$SPRITE" http --port 8080 --cwd "$APP" \
  --description "Last Good Machine incident desk (local sample)" \
  -- python3 -m lgm --state "$STATE" --env-file "$ENVFILE" serve --host 0.0.0.0 --port 8080
"$FLY" sprites services restart -o "$ORG" -s "$SPRITE" http >/dev/null 2>&1 || true

echo "Deployed $SPRITE at $URL (URL auth unchanged)."
echo "UI token: $FLY sprites exec -o $ORG -s $SPRITE -- grep LGM_UI_TOKEN $ENVFILE"
