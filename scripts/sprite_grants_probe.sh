#!/bin/sh
# Probe: can lgm-controller-main drive another Sprite with `sprite-env sprite ...` (no token)
# once service grants by label allow it? Written from `fly sprites grants --help` and
# `sprite-env sprite --help` (1 Jan 2027). Output: one line per step in $OUT (JSON lines).
# Usage: FLY=flyctl OUT=examples/connector-probes/sprite-grants-probe.jsonl sh scripts/sprite_grants_probe.sh
set -u
export MSYS_NO_PATHCONV=1
FLY=${FLY:-flyctl}; ORG=personal; C=lgm-controller-main; T=lgm-probe-target
OUT=${OUT:?set OUT}
: > "$OUT"
ist() { date -u -d "+5 hours 30 minutes" +%H:%M:%S; }  # IST without a tz database
rec() { # rec STEP CMD... : run, keep exit code and the first 600 bytes of output
  step=$1; shift
  out=$("$@" 2>&1); code=$?
  python -c 'import json,sys; print(json.dumps({"step":sys.argv[1],"at_ist":sys.argv[2],"exit":int(sys.argv[3]),"output":sys.argv[4][:600]}))' \
    "$step" "$(ist)" "$code" "$out" >> "$OUT"
}
on_c() { "$FLY" sprites exec -o "$ORG" --sprite "$C" -- sh -lc "$1"; }

rec labels_controller "$FLY" sprites labels add -o "$ORG" lgm-controller "$C"
rec create_target "$FLY" sprites create -o "$ORG" "$T" --label lgm-probe-target --skip-console
for s in ${SERVICES:-sprite.restore sprite.checkpoint sprite.create sprite.fork sprite.exec sprite.destroy}; do
  rec "grant_$s" "$FLY" sprites grants create "lgm-probe-$(echo $s | tr . -)" -o "$ORG" --service "$s" \
    --source-label lgm-controller --target-label lgm-probe-target --description "LGM probe: $s"
done
rec grants_list "$FLY" sprites grants list -o "$ORG"
rec env_info on_c 'sprite-env info'
rec env_discover on_c 'sprite-env discover'
rec env_sprite_help on_c 'sprite-env sprite --help'
rec env_policy_help on_c 'sprite-env policy help'
rec env_exec on_c "sprite-env sprite exec $T --no-stream --timeout-ms 20000 -- /bin/sh -lc 'echo probe-ok'"
rec env_checkpoint on_c "sprite-env sprite checkpoint $T lgm-probe-cp1"
rec env_restore on_c "sprite-env sprite restore $T lgm-probe-cp1"
rec env_create on_c "sprite-env sprite create '{\"id\":\"lgm-probe-fork\",\"labels\":[\"lgm-probe-target\"],\"start\":true}'"
rec env_destroy on_c "sprite-env sprite destroy $T"
rec internal_http on_c "curl -s -m 8 -o /dev/null -w %{http_code} http://exec--$T.sprite.internal/ || true"
# Clean up: grants, probe Sprites, controller label.
for s in ${SERVICES:-sprite.restore sprite.checkpoint sprite.create sprite.fork sprite.exec sprite.destroy}; do
  rec "delete_grant_$s" "$FLY" sprites grants delete "lgm-probe-$(echo $s | tr . -)" -o "$ORG" --service "$s" -y
done
rec destroy_target "$FLY" sprites destroy "$T" -o "$ORG" --force
rec destroy_fork "$FLY" sprites destroy lgm-probe-fork -o "$ORG" --force
rec labels_controller_remove "$FLY" sprites labels remove -o "$ORG" lgm-controller "$C"
rec sprites_list "$FLY" sprites list -o "$ORG"
