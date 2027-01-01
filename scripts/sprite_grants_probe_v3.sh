#!/bin/sh
# Probe v3: the controller carries the label it gives its labs (Fly: "a sprite can only give the
# sprites it creates labels it carries itself"), grants sprite.* from lgm-controller to lgm-lab,
# then creates, forks (create from a checkpoint), execs in and destroys a lab with no token.
# Usage: FLY=flyctl OUT=examples/connector-probes/sprite-grants-probe-v3.jsonl sh scripts/sprite_grants_probe_v3.sh
set -u
export MSYS_NO_PATHCONV=1
FLY=${FLY:-flyctl}; ORG=personal; C=lgm-controller-main
OUT=${OUT:?set OUT}
: > "$OUT"
SERVICES="sprite.create sprite.start sprite.stop sprite.fork sprite.exec sprite.checkpoint sprite.restore sprite.destroy"
ist() { date -u -d "+5 hours 30 minutes" +%H:%M:%S; }  # IST without a tz database
rec() {
  step=$1; shift
  out=$("$@" 2>&1); code=$?
  python -c 'import json,sys; print(json.dumps({"step":sys.argv[1],"at_ist":sys.argv[2],"exit":int(sys.argv[3]),"output":sys.argv[4][:700]}))' \
    "$step" "$(ist)" "$code" "$out" >> "$OUT"
}
on_c() { "$FLY" sprites exec -o "$ORG" --sprite "$C" -- sh -lc "$1"; }

rec label_controller "$FLY" sprites labels add -o "$ORG" lgm-controller "$C"
rec label_controller_lab "$FLY" sprites labels add -o "$ORG" lgm-lab "$C"
for s in $SERVICES; do
  rec "grant_$s" "$FLY" sprites grants create "lgm-ctl-$(echo $s | tr . -)" -o "$ORG" --service "$s" \
    --source-label lgm-controller --target-label lgm-lab --description "LGM controller drives labs: $s"
done
rec create_lab on_c "sprite-env sprite create '{\"id\":\"lgm-probe-lab\",\"labels\":[\"lgm-lab\"],\"start\":true}'"
rec exec_lab on_c "sprite-env sprite exec lgm-probe-lab --no-stream --timeout-ms 30000 -- /bin/sh -lc 'echo seeded > /tmp/seed && cat /tmp/seed'"
rec checkpoint_lab on_c "sprite-env sprite checkpoint lgm-probe-lab probe-cp1"
rec fork_a on_c "sprite-env sprite create '{\"id\":\"lgm-probe-fork\",\"labels\":[\"lgm-lab\"],\"start\":true,\"source\":{\"sprite\":\"lgm-probe-lab\",\"checkpoint\":\"probe-cp1\"}}'"
rec fork_b on_c "sprite-env sprite create '{\"id\":\"lgm-probe-fork\",\"labels\":[\"lgm-lab\"],\"start\":true,\"fork\":{\"sprite\":\"lgm-probe-lab\",\"checkpoint_id\":\"probe-cp1\"}}'"
rec fork_c on_c "sprite-env sprite create '{\"id\":\"lgm-probe-fork\",\"labels\":[\"lgm-lab\"],\"start\":true,\"from_checkpoint\":{\"sprite\":\"lgm-probe-lab\",\"checkpoint_id\":\"probe-cp1\"}}'"
rec fork_exec on_c "sprite-env sprite exec lgm-probe-fork --no-stream --timeout-ms 30000 -- /bin/sh -lc 'cat /tmp/seed || echo no-seed'"
rec restore_lab on_c "sprite-env sprite restore lgm-probe-lab probe-cp1"
rec destroy_fork on_c "sprite-env sprite destroy lgm-probe-fork"
rec destroy_lab on_c "sprite-env sprite destroy lgm-probe-lab"
for s in $SERVICES; do
  rec "delete_grant_$s" "$FLY" sprites grants delete "lgm-ctl-$(echo $s | tr . -)" -o "$ORG" --service "$s" -y
done
rec cleanup_fork "$FLY" sprites destroy lgm-probe-fork -o "$ORG" --force
rec cleanup_lab "$FLY" sprites destroy lgm-probe-lab -o "$ORG" --force
rec unlabel_1 "$FLY" sprites labels remove -o "$ORG" lgm-controller "$C"
rec unlabel_2 "$FLY" sprites labels remove -o "$ORG" lgm-lab "$C"
rec sprites_list "$FLY" sprites list -o "$ORG"
