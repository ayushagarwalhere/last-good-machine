#!/bin/sh
# Deploy (or redeploy) the incident desk to the controller Sprite.
# No SPRITES_TOKEN or provider credential is ever copied. The desk runs the local sample unless
# LGM_DESK_BACKEND=sprites and .env names the controller-only sprites-api connector
# (LGM_CONTROL_CONNECTION_ID); then the desk can act on real Sprites (round 6 approvals).
# Usage: sh scripts/deploy_controller.sh [--reseed]
# LGM_DRY_RUN=1 skips local file writes (install.sh --dry-run also swaps FLY for a printer).
set -eu
# Stop Git Bash on Windows rewriting remote /home/... paths.
export MSYS_NO_PATHCONV=1

FLY=${FLY:-flyctl}
ORG=${LGM_FLY_ORG:-personal}
SPRITE=${LGM_CONTROLLER_SPRITE:-lgm-controller-main}
APP=/home/sprite/lgm
STATE=${LGM_DESK_STATE:-/home/sprite/lgm-controller-state}
ENVFILE=/home/sprite/lgm-controller.env
# The desk and its nights log LGM's own writes to the owner's Box note in one file, so neither
# credits the other's write to the owner (lgm/integrations.py BoxMemory.writes).
BOX_WRITES=/home/sprite/.lgm/box-writes.json
RESEED=${1:-}

cd "$(dirname "$0")/.."
on_sprite() { "$FLY" sprites exec -o "$ORG" -s "$SPRITE" -- sh -c "$1"; }

if ! "$FLY" sprites info -o "$ORG" -s "$SPRITE" >/dev/null 2>&1; then
  "$FLY" sprites create -o "$ORG" "$SPRITE" --skip-console
fi
URL=$("$FLY" sprites url -o "$ORG" -s "$SPRITE" --json |
  sed -n 's/.*"url": *"\([^"]*\)".*/\1/p')
case "$URL" in https://*) ;; *) echo "no HTTPS Sprite URL: $URL" >&2; exit 1 ;; esac
# Fly serves the http service on the short URL above and on SERVICE--SPRITE--default--ORG.
HOSTS=${LGM_PUBLIC_HOSTS:-http--$SPRITE--default--$ORG.sprites.app}
DRILL_OFF=${LGM_DRILL_OFF:-0}
# Judge-run preset nights (lgm/judge_nights.py): off unless LGM_JUDGE_NIGHTS=1 at deploy time.
JUDGE_NIGHTS=${LGM_JUDGE_NIGHTS:-0}
case "$JUDGE_NIGHTS" in 0|1) ;; *) echo "LGM_JUDGE_NIGHTS must be 0 or 1" >&2; exit 1 ;; esac
FEATURED=${LGM_FEATURED_RUN:-}
BACKEND=local
if [ "${LGM_DESK_BACKEND:-local}" = sprites ]; then
  grep -Eq '^LGM_CONTROL_CONNECTION_ID=[A-Za-z0-9_.-]+$' .env 2>/dev/null || { echo "LGM_DESK_BACKEND=sprites needs LGM_CONTROL_CONNECTION_ID (the sprites-api connector) in .env" >&2; exit 1; }
  BACKEND=sprites
fi
case "$STATE" in /home/sprite/*) ;; *) echo "bad LGM_DESK_STATE" >&2; exit 1 ;; esac
case "$STATE" in *[!A-Za-z0-9/._-]*) echo "bad LGM_DESK_STATE" >&2; exit 1 ;; esac
case "$HOSTS$DRILL_OFF$FEATURED" in *[!A-Za-z0-9.,-]*) echo "bad LGM_PUBLIC_HOSTS/LGM_DRILL_OFF" >&2; exit 1 ;; esac

# Code only: never .env, .lgm/ state, receipts or caches.
BUNDLE=.lgm/deploy-bundle.tgz
if [ "${LGM_DRY_RUN:-0}" = 1 ]; then
  echo "+ tar --exclude=__pycache__ -czf $BUNDLE lgm pyproject.toml examples README.md scripts/round6 scripts/voice_night" >&2
else
  mkdir -p .lgm
  tar --exclude=__pycache__ -czf "$BUNDLE" lgm pyproject.toml examples README.md scripts/round6 scripts/voice_night
fi
"$FLY" sprites file push -o "$ORG" -s "$SPRITE" "$BUNDLE" /home/sprite/lgm.tgz
[ "${LGM_DRY_RUN:-0}" = 1 ] || rm -f "$BUNDLE"
on_sprite "rm -rf $APP.new && mkdir -p $APP.new && tar -xzf /home/sprite/lgm.tgz -C $APP.new && rm -rf $APP && mv $APP.new $APP && rm /home/sprite/lgm.tgz"

# Connector IDs, folder and index names only; the gateway holds every key.
# LGM_PINECONE_HYBRID_INDEX (guard v5): the guard runs on the Documents API index, where each
# incident carries effect fields for the metadata filter (examples/pinecone-guard-v5/prereg.md).
# Fill that index first (scripts/pinecone_hybrid_backfill.py), or the guard finds no incidents.
IDS=$(grep -E '^LGM_(DEEPGRAM_CONNECTION_ID|BOX_CONNECTION_ID|BOX_FOLDER_ID|PINECONE_CONNECTION_ID|PINECONE_INDEX|PINECONE_HYBRID_INDEX|PINECONE_NAMESPACE|WORKOS_ORG_ID|WORKOS_CLIENT_ID|WORKOS_CONNECTION_ID|OWNER_USER_ID|WORKOS_APPROVER_ROLE|REPAIR_APPROVAL|CLAUDE_CONNECTION_ID|CLAUDE_MODEL|CONTROL_CONNECTION_ID)=[A-Za-z0-9_.-]+$' .env 2>/dev/null | tr '\n' ' ' || true)

# UI token is generated on the Sprite, kept in a 0600 env file, never printed.
on_sprite "umask 077; T=\$(grep '^LGM_UI_TOKEN=' $ENVFILE 2>/dev/null | cut -d= -f2-); \
[ \${#T} -ge 32 ] || T=\$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))'); \
printf 'LGM_BACKEND=%s\nLGM_CONTROLLER_LOCAL=1\nLGM_PUBLIC_ORIGIN=%s\nLGM_PUBLIC_HOSTS=%s\nLGM_DRILL_OFF=%s\nLGM_UI_TOKEN=%s\n' '$BACKEND' '$URL' '$HOSTS' '$DRILL_OFF' \"\$T\" > $ENVFILE; \
for kv in $IDS; do printf '%s\n' \"\$kv\" >> $ENVFILE; done; \
printf 'LGM_NIGHT_RECEIPTS=/home/sprite/.lgm/nights\nLGM_OWNER_NIGHTS_STATUS=/home/sprite/.lgm/owner-nights.json\nLGM_BOX_WRITES=%s\n' '$BOX_WRITES' >> $ENVFILE; \
printf 'LGM_OWNER_NIGHTS_STATE=/home/sprite/lgm-night-state\nLGM_OWNER_NIGHTS_ENV=/home/sprite/lgm-night.env\n' >> $ENVFILE; \
printf 'LGM_JUDGE_NIGHTS=%s\n' '$JUDGE_NIGHTS' >> $ENVFILE; \
[ -z '$FEATURED' ] || printf 'LGM_FEATURED_RUN=%s\n' '$FEATURED' >> $ENVFILE"

# Nights run on this Sprite with their own env and state (lgm/automation.py): the sprite-env
# driver (no token) drives the kept bench and its forked labs. Same connector IDs as the desk,
# minus the sprites-api control-plane connector (nights never use it) and the desk model.
NIGHT_ENV=/home/sprite/lgm-night.env
BENCH=${LGM_BENCH_SPRITE:-lgm-bench}
NIGHT=${LGM_NIGHT:-shared-config-parser}
NIGHT_MODEL=${LGM_NIGHT_MODEL:-claude-haiku-5-5}
NIGHT_REPAIR=${LGM_NIGHT_REPAIR:-hold}
NIGHT_ESTIMATE=${LGM_NIGHT_ESTIMATE_USD:-0.05}
# Owner-governed Box nights run in the owner's machine environment: round 6 night 9's, so the guard
# of incident-58501d7d46af (the crontab) and the owner's Box switches on it govern them.
OWNER_ENV=${LGM_OWNER_NIGHT_ENV:-env-736fa12f80137c3bea07ffa5}
case "$BENCH$NIGHT$NIGHT_MODEL$NIGHT_REPAIR$NIGHT_ESTIMATE$OWNER_ENV" in *[!A-Za-z0-9.-]*) echo "bad night settings" >&2; exit 1 ;; esac
on_sprite "umask 077; \
printf 'LGM_BACKEND=sprites\nLGM_CONTROLLER_LOCAL=1\nLGM_SPRITE_DRIVER=sprite-env\nLGM_CONTROLLER_SPRITE=%s\nLGM_BENCH_SPRITE=%s\n' '$SPRITE' '$BENCH' > $NIGHT_ENV; \
for kv in $IDS; do case \"\$kv\" in LGM_CONTROL_CONNECTION_ID=*|LGM_CLAUDE_MODEL=*) continue ;; esac; printf '%s\n' \"\$kv\" >> $NIGHT_ENV; done; \
printf 'LGM_CLAUDE_MODEL=%s\nLGM_NIGHT=%s\nLGM_NIGHT_REPAIR=%s\nLGM_NIGHT_ESTIMATE_USD=%s\nLGM_OWNER_NIGHT_ENV=%s\n' '$NIGHT_MODEL' '$NIGHT' '$NIGHT_REPAIR' '$NIGHT_ESTIMATE' '$OWNER_ENV' >> $NIGHT_ENV; \
printf 'LGM_NIGHT_RECEIPTS=/home/sprite/.lgm/nights\nLGM_OWNER_NIGHTS_STATUS=/home/sprite/.lgm/owner-nights.json\nLGM_BOX_WRITES=%s\n' '$BOX_WRITES' >> $NIGHT_ENV"

# Cloud mode reads the passed platform receipt (statuses and probe digests, no credential).
if [ "$BACKEND" = sprites ]; then
  RECEIPT=${LGM_PLATFORM_RECEIPT_FILE:?set LGM_PLATFORM_RECEIPT_FILE to the passed platform receipt}
  on_sprite "mkdir -p /home/sprite/.lgm"
  "$FLY" sprites file push -o "$ORG" -s "$SPRITE" "$RECEIPT" /home/sprite/.lgm/platform-receipt.json
  on_sprite "grep -q '^LGM_PLATFORM_RECEIPT=' $ENVFILE || printf 'LGM_PLATFORM_RECEIPT=/home/sprite/.lgm/platform-receipt.json\n' >> $ENVFILE"
fi

# Seed the scripted local sample once (or again with --reseed).
if [ "$RESEED" = "--reseed" ]; then on_sprite "rm -rf $STATE"; fi
[ "$BACKEND" = sprites ] || on_sprite "[ -d $STATE ] || (cd $APP && python3 -m lgm --state $STATE --env-file $ENVFILE demo >/dev/null && echo seeded)"

"$FLY" sprites services register -o "$ORG" -s "$SPRITE" http --port 8080 --cwd "$APP" \
  --description "Last Good Machine incident desk ($BACKEND)" \
  -- python3 -m lgm --state "$STATE" --env-file "$ENVFILE" serve --host 0.0.0.0 --port 8080
"$FLY" sprites services restart -o "$ORG" -s "$SPRITE" http >/dev/null 2>&1 || true

echo "Deployed $SPRITE at $URL (URL auth unchanged). Hosts: $URL, $HOSTS. Drill off: $DRILL_OFF. Judge nights: $JUDGE_NIGHTS."
echo "UI token: $FLY sprites exec -o $ORG -s $SPRITE -- grep LGM_UI_TOKEN $ENVFILE"
