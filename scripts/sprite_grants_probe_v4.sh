#!/bin/sh
# Probe v4: same grants as v3, but address the created lab by the name the API returns
# (v3 used the requested id, which the API ignored, so every follow-up call was a 404).
# Usage: FLY=flyctl OUT=examples/connector-probes/sprite-grants-probe-v4.jsonl sh scripts/sprite_grants_probe_v4.sh
set -u
export MSYS_NO_PATHCONV=1
FLY=${FLY:-flyctl}; ORG=personal; C=lgm-controller-main
OUT=${OUT:?set OUT}
: > "$OUT"
SERVICES="sprite.create sprite.start sprite.stop sprite.exec sprite.checkpoint sprite.restore sprite.destroy"
ist() { date -u -d "+5 hours 30 minutes" +%H:%M:%S; }
rec() {
  step=$1; shift
  out=$("$@" 2>&1); code=$?
  python -c 'import json,sys; print(json.dumps({"step":sys.argv[1],"at_ist":sys.argv[2],"exit":int(sys.argv[3]),"output":sys.argv[4][:700]}))' \
    "$step" "$(ist)" "$code" "$out" >> "$OUT"
  LAST=$out
}
on_c() { "$FLY" sprites exec -o "$ORG" --sprite "$C" -- sh -lc "$1"; }

rec label_controller "$FLY" sprites labels add -o "$ORG" lgm-controller "$C"
rec label_controller_lab "$FLY" sprites labels add -o "$ORG" lgm-lab "$C"
for s in $SERVICES; do
  rec "grant_$s" "$FLY" sprites grants create "lgm-ctl-$(echo $s | tr . -)" -o "$ORG" --service "$s" \
    --source-label lgm-controller --target-label lgm-lab --description "LGM controller drives labs: $s"
done
rec create_lab on_c "sprite-env sprite create '{\"labels\":[\"lgm-lab\"],\"start\":true}'"
LAB=$(printf '%s' "$LAST" | python -c 'import json,sys; print(json.load(sys.stdin)["sprite"]["name"])' 2>/dev/null)
echo "lab=$LAB"
if [ -n "$LAB" ]; then
  sleep 5
  rec exec_lab on_c "sprite-env sprite exec $LAB --no-stream --timeout-ms 60000 -- /bin/sh -lc 'echo seeded > /tmp/seed && cat /tmp/seed'"
  rec checkpoint_lab on_c "sprite-env sprite checkpoint $LAB probe-cp1"
  rec dirty_lab on_c "sprite-env sprite exec $LAB --no-stream --timeout-ms 60000 -- /bin/sh -lc 'echo dirty > /tmp/seed && cat /tmp/seed'"
  rec restore_lab on_c "sprite-env sprite restore $LAB probe-cp1"
  sleep 5
  rec exec_after_restore on_c "sprite-env sprite exec $LAB --no-stream --timeout-ms 60000 -- /bin/sh -lc 'cat /tmp/seed'"
  rec stop_lab on_c "sprite-env sprite stop $LAB"
  rec destroy_lab on_c "sprite-env sprite destroy $LAB"
fi
for s in $SERVICES; do
  rec "delete_grant_$s" "$FLY" sprites grants delete "lgm-ctl-$(echo $s | tr . -)" -o "$ORG" --service "$s" -y
done
rec unlabel_1 "$FLY" sprites labels remove -o "$ORG" lgm-controller "$C"
rec unlabel_2 "$FLY" sprites labels remove -o "$ORG" lgm-lab "$C"
rec sprites_list "$FLY" sprites list -o "$ORG"
