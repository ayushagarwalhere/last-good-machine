#!/bin/sh
# One-time laptop setup so nights run on the controller Sprite with no token on it.
# Written from `fly sprites grants|labels|create|network-policy|spend-limit --help`.
# Idempotent: an existing grant, label or bench is reported and left as it is.
#   1. labels: the controller carries lgm-controller (grant source) and lgm-lab (so the labs it
#      forks may carry lgm-lab too; a Sprite can only give labels it holds);
#   2. the 5 least-privilege grants, source label lgm-controller -> target label lgm-lab;
#   3. the kept bench lgm-bench: label lgm-lab, deny-all network policy (a Sprite cannot set
#      any policy, so this must come from here), a monthly spend limit;
#   4. on the controller: `lgm cloud bench-init` takes the bench's clean base checkpoint.
# Usage: FLY=flyctl sh scripts/setup_night_sprites.sh
# Must be run from the laptop: grants cannot be created from inside a Sprite.
set -u
export MSYS_NO_PATHCONV=1
FLY=${FLY:-flyctl}; ORG=${LGM_FLY_ORG:-personal}
C=${LGM_CONTROLLER_SPRITE:-lgm-controller-main}; B=${LGM_BENCH_SPRITE:-lgm-bench}
BENCH_LIMIT=${LGM_BENCH_SPEND_LIMIT_USD:-1.00}
# Only what a night uses: labs are forks (no create), exec wakes a Sprite (no start/stop).
SERVICES="sprite.exec sprite.checkpoint sprite.restore sprite.fork sprite.destroy"
fail=0
step() { echo "+ $*"; "$@" || { echo "  (failed or already in place: $*)"; fail=1; }; }

step "$FLY" sprites labels add -o "$ORG" lgm-controller "$C"
step "$FLY" sprites labels add -o "$ORG" lgm-lab "$C"
existing=$("$FLY" sprites grants list -o "$ORG" 2>/dev/null)
for s in $SERVICES; do
  id="lgm-ctl-$(echo "$s" | tr . -)"
  case "$existing" in *"$id"*) echo "= grant $id exists"; continue ;; esac
  step "$FLY" sprites grants create "$id" -o "$ORG" --service "$s" \
    --source-label lgm-controller --target-label lgm-lab --description "LGM controller drives labs: $s"
done

if "$FLY" sprites info -o "$ORG" -s "$B" >/dev/null 2>&1; then
  echo "= bench $B exists"
else
  step "$FLY" sprites create -o "$ORG" "$B" --label lgm-lab --skip-console
fi
# From stdin: a Windows flyctl cannot read a Git Bash /tmp path.
echo "+ $FLY sprites network-policy set -o $ORG -s $B --file - -y  (deny *)"
printf '%s' '{"rules":[{"domain":"*","action":"deny"}]}' |
  "$FLY" sprites network-policy set -o "$ORG" -s "$B" --file - -y || fail=1
step "$FLY" sprites spend-limit set -o "$ORG" -s "$B" "$BENCH_LIMIT"
step "$FLY" sprites network-policy show -o "$ORG" -s "$B"

echo "Next, after deploy_controller.sh: on the controller run"
echo "  cd /home/sprite/lgm && python3 -m lgm --state /home/sprite/lgm-night-state --env-file /home/sprite/lgm-night.env cloud bench-init"
exit $fail
