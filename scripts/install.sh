#!/bin/sh
# One-command install of Last Good Machine on Fly Sprites. Safe to re-run.
#
#   SPRITES_TOKEN=... sh scripts/install.sh --org personal
#   sh scripts/install.sh --org personal --dry-run     # print every step and request, change nothing
#
# Steps:
#   1. controller Sprite + app      (scripts/deploy_controller.sh: create if missing, push code, restart)
#   2. persistent bench Sprite      (Sprites API: create only if missing; labels lgm/workbench, private URL)
#   3. bench deny-all egress        (POST policy, then read it back; forks inherit it)
#   4. nightly automation           (python -m lgm cloud automation install)
#   5. connectors to add by hand    (printed: the dashboard holds every provider key)
#
# Needs: flyctl logged in to the org, curl, python3. SPRITES_TOKEN from the
# environment or .env (read as text, never executed, never printed).
# Overrides: LGM_FLY_ORG, LGM_CONTROLLER_SPRITE, LGM_BENCH_SPRITE, LGM_STATE, FLY, PYTHON.
set -eu
export MSYS_NO_PATHCONV=1

DRY=0
ORG=${LGM_FLY_ORG:-}
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) DRY=1 ;;
    --org) [ $# -ge 2 ] || { echo "--org needs a value" >&2; exit 2; }; ORG=$2; shift ;;
    --org=*) ORG=${1#--org=} ;;
    -h|--help) sed -n '2,17p' "$0"; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
  shift
done
ORG=${ORG:-personal}
CONTROLLER=${LGM_CONTROLLER_SPRITE:-lgm-controller-main}
BENCH=${LGM_BENCH_SPRITE:-lgm-workbench-bench}
STATE=${LGM_STATE:-.lgm/cloud}
API=https://api.sprites.dev/v1
API_VERSION=2026-12-01
DENY_ALL='{"rules":[{"domain":"*","action":"deny"}]}'
for value in "$ORG" "$CONTROLLER" "$BENCH"; do
  case "$value" in ''|*[!a-z0-9-]*) echo "bad org/Sprite name: $value" >&2; exit 2 ;; esac
done
case "$BENCH" in lgm-workbench-*) ;; *) echo "bench must start with lgm-workbench- (connector policy)" >&2; exit 2 ;; esac

cd "$(dirname "$0")/.."
TOKEN=${SPRITES_TOKEN:-}
if [ -z "$TOKEN" ] && [ -f .env ]; then
  TOKEN=$(sed -n 's/^SPRITES_TOKEN=//p' .env | tail -n 1 | tr -d '\r"'"'")
fi
if [ -z "$TOKEN" ] && [ "$DRY" = 0 ]; then
  echo "Set SPRITES_TOKEN (environment or .env)" >&2; exit 2
fi
PY=${PYTHON:-}
if [ -z "$PY" ]; then
  if command -v python3 >/dev/null 2>&1 && python3 -c 'import sys' >/dev/null 2>&1; then PY=python3; else PY=python; fi
fi

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT INT TERM
step() { printf '\n== %s\n' "$*"; }
say() { printf '%s\n' "$*"; }

# api METHOD PATH [JSON]: sets STATUS and leaves the body in $TMP/body. Token goes to
# curl on stdin as a config line, so it is never in argv, output or the dry-run log.
api() {
  if [ "$DRY" = 1 ]; then
    say "+ $1 $API$2  (Authorization: Bearer [redacted], Sprites-Api-Version: $API_VERSION)${3:+  body: $3}"
    STATUS=dry
    return 0
  fi
  set -- "$@" ""
  STATUS=$(printf 'header = "Authorization: Bearer %s"\n' "$TOKEN" | curl -sS -K - -o "$TMP/body" -w '%{http_code}' \
    -X "$1" -H "Sprites-Api-Version: $API_VERSION" -H 'Content-Type: application/json' \
    -H 'Accept: application/json' ${3:+--data "$3"} "$API$2") || STATUS=000
}

say "Last Good Machine installer: org $ORG, controller $CONTROLLER, bench $BENCH$( [ "$DRY" = 1 ] && echo ' (dry run: nothing changes)')"
say "SPRITES_TOKEN: $( [ -n "$TOKEN" ] && echo set || echo 'missing (needed for a real run)')"

step "1/5 Controller Sprite and app (scripts/deploy_controller.sh)"
if [ "$DRY" = 1 ]; then
  # A printing stand-in for flyctl: shows each call deploy_controller.sh would make.
  mkdir "$TMP/bin"
  cat > "$TMP/bin/flyctl" <<'EOF'
#!/bin/sh
echo "+ flyctl $*" >&2
case "$2" in
  info) echo "  (dry run: treating the Sprite as missing, so the create call below is shown)" >&2; exit 1 ;;
  url) printf '{"url": "https://%s.sprites.app"}\n' "SPRITE-URL" ;;
esac
exit 0
EOF
  chmod +x "$TMP/bin/flyctl"
  PATH="$TMP/bin:$PATH" FLY=flyctl LGM_DRY_RUN=1 LGM_FLY_ORG="$ORG" LGM_CONTROLLER_SPRITE="$CONTROLLER" \
    sh scripts/deploy_controller.sh 2>&1 | sed 's/^/  /'
else
  LGM_FLY_ORG="$ORG" LGM_CONTROLLER_SPRITE="$CONTROLLER" sh scripts/deploy_controller.sh
fi

step "2/5 Persistent bench Sprite $BENCH"
api GET "/sprites/$BENCH"
case "$STATUS" in
  dry) api POST /sprites "{\"name\":\"$BENCH\",\"labels\":[\"lgm/workbench\",\"lgm/owned/$BENCH\"],\"url_settings\":{\"auth\":\"sprite\"}}"
       say "  (the POST runs only when the GET answers 404)" ;;
  200) say "  exists, kept as is" ;;
  404) api POST /sprites "{\"name\":\"$BENCH\",\"labels\":[\"lgm/workbench\",\"lgm/owned/$BENCH\"],\"url_settings\":{\"auth\":\"sprite\"}}"
       case "$STATUS" in 2??) say "  created" ;; *) echo "bench create failed: HTTP $STATUS" >&2; exit 1 ;; esac ;;
  *) echo "bench lookup failed: HTTP $STATUS" >&2; exit 1 ;;
esac

step "3/5 Bench egress: deny-all (labs forked from it are born deny-all)"
api POST "/sprites/$BENCH/policy/network" "$DENY_ALL"
case "$STATUS" in dry|2??) ;; *) echo "policy apply failed: HTTP $STATUS" >&2; exit 1 ;; esac
api GET "/sprites/$BENCH/policy/network"
if [ "$STATUS" != dry ]; then
  if [ "$(tr -d ' \n\r' < "$TMP/body")" = "$DENY_ALL" ]; then say "  read back: deny-all"; else echo "deny-all not confirmed on read-back" >&2; exit 1; fi
fi

step "4/5 Nightly automation"
if [ "$DRY" = 1 ]; then
  say "+ $PY -m lgm --state $STATE cloud automation install   (SPRITES_TOKEN from the environment, not argv)"
else
  SPRITES_TOKEN=$TOKEN LGM_FLY_ORG="$ORG" LGM_CONTROLLER_SPRITE="$CONTROLLER" LGM_BENCH_SPRITE="$BENCH" \
    "$PY" -m lgm --state "$STATE" cloud automation install
fi

step "5/5 Connectors to add in the Fly dashboard (Sprites > Connectors > Add connector)"
cat <<EOF
  https://fly.io/dashboard/$ORG/sprites/connectors
  Access policy for EVERY connector below:
    Name prefix: lgm-controller      Labels: (leave empty)
  so only $CONTROLLER can use them; $BENCH and lgm-lab-* get none.

  | Connector            | Type                  | What to enter                                              | .env after saving              |
  |----------------------|-----------------------|------------------------------------------------------------|--------------------------------|
  | Box                  | Box (OAuth)           | sign in; pick the incident folder                          | LGM_BOX_CONNECTION_ID, LGM_BOX_FOLDER_ID |
  | Pinecone             | Pinecone              | API key; index lgm-incidents (llama-text-embed-v2)         | LGM_PINECONE_CONNECTION_ID, LGM_PINECONE_INDEX |
  | Deepgram             | Deepgram              | API key                                                    | LGM_DEEPGRAM_CONNECTION_ID     |
  | Anthropic            | Anthropic             | API key; model claude-haiku-5-5                            | LGM_CLAUDE_CONNECTION_ID, LGM_CLAUDE_MODEL |
  | WorkOS               | Custom API            | Base URL https://api.workos.com, Header, prefix Bearer,    | LGM_WORKOS_CONNECTION_ID       |
  |                      |                       | token = WorkOS secret key, test URL                        |                                |
  |                      |                       | https://api.workos.com/organizations                       |                                |
  | sprites-api (option) | Custom API            | Base URL https://api.sprites.dev, Header, prefix Bearer,   | LGM_CONTROL_CONNECTION_ID      |
  |                      |                       | token = org Sprites token (only for native cloud mode)     |                                |

  Keys go into the dashboard only, never into .env, chat or Git. Then redeploy:
    sh scripts/install.sh --org $ORG
EOF
say ""
say "Done$( [ "$DRY" = 1 ] && echo ' (dry run: nothing was changed)')."
