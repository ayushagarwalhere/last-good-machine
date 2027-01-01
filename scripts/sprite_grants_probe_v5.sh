#!/bin/sh
# Probe v5 (fork substitute + lab lockdown). Written from `fly sprites --help`, `sprite-env --help`,
# `sprite-env sprite --help`, `sprite-env policy help` and the public OpenAPI only.
# 1. Installs the product grants (kept afterwards; see README "Grants").
# 2. a) cross-Sprite restore: a fresh lab restored to the workbench's checkpoint id;
#    c) only if (a) fails: POST /v1/sprites/{W}/control/fork over /.sprite/api.sock.
#    (b) create with a source/checkpoint field: no documented field (OpenAPI create_sprite has none).
# 3. Lab lockdown: deny-all set from inside the lab, read back from the laptop, egress tried,
#    and a lab trying to create / exec in / restore / destroy other Sprites (it holds no grant).
# Usage: FLY=flyctl OUT=examples/connector-probes/sprite-grants-probe-v5.raw.jsonl sh scripts/sprite_grants_probe_v5.sh
set -u
export MSYS_NO_PATHCONV=1
FLY=${FLY:-flyctl}; ORG=personal; C=lgm-controller-main
OUT=${OUT:?set OUT}
: > "$OUT"
SERVICES="sprite.create sprite.start sprite.stop sprite.exec sprite.checkpoint sprite.restore sprite.destroy"
DENY='{"rules":[{"domain":"*","action":"deny"}]}'
ist() { date -u -d "+5 hours 30 minutes" +%H:%M:%S; }
rec() {
  step=$1; shift
  out=$("$@" 2>&1); code=$?
  python -c 'import json,sys; print(json.dumps({"step":sys.argv[1],"at_ist":sys.argv[2],"exit":int(sys.argv[3]),"output":sys.argv[4][:900]}))' \
    "$step" "$(ist)" "$code" "$out" >> "$OUT"
  LAST=$out
}
on_c() { "$FLY" sprites exec -o "$ORG" --sprite "$C" -- sh -lc "$1"; }
name_of() { printf '%s' "$1" | python -c 'import json,sys; print(json.load(sys.stdin)["sprite"]["name"])' 2>/dev/null; }
# The lab command travels base64-encoded, so no quoting survives two shells.
in_lab() { b=$(printf '%s' "$1" | base64 -w0); on_c "sprite-env sprite exec $LAB --no-stream --timeout-ms 60000 -- /bin/sh -c 'echo $b | base64 -d | sh -l'"; }

rec label_controller "$FLY" sprites labels add -o "$ORG" lgm-controller "$C"
rec label_controller_lab "$FLY" sprites labels add -o "$ORG" lgm-lab "$C"
for s in $SERVICES; do
  rec "grant_$s" "$FLY" sprites grants create "lgm-ctl-$(echo $s | tr . -)" -o "$ORG" --service "$s" \
    --source-label lgm-controller --target-label lgm-lab --description "LGM controller drives labs: $s"
done

rec create_workbench on_c "sprite-env sprite create '{\"labels\":[\"lgm-lab\"],\"start\":true}'"
W=$(name_of "$LAST"); echo "workbench=$W"
[ -n "$W" ] || exit 1
sleep 5
rec wb_write on_c "sprite-env sprite exec $W --no-stream --timeout-ms 60000 -- /bin/sh -lc 'echo from-workbench > /home/sprite/marker && cat /home/sprite/marker'"
rec wb_checkpoint on_c "sprite-env sprite checkpoint $W cpw1"
CPFULL=$(printf '%s' "$LAST" | python -c 'import json,sys; print(json.load(sys.stdin)["id"])' 2>/dev/null)

rec create_lab on_c "sprite-env sprite create '{\"labels\":[\"lgm-lab\"],\"start\":true}'"
LAB=$(name_of "$LAST"); echo "lab=$LAB"
if [ -n "$LAB" ]; then
  sleep 5
  rec lab_policy_set in_lab "sprite-env policy network set '$DENY'"
  rec lab_policy_get_inside in_lab "sprite-env policy network get"
  rec lab_policy_show_laptop "$FLY" sprites network-policy show -o "$ORG" --sprite "$LAB"
  rec lab_marker_before in_lab "cat /home/sprite/marker 2>&1 || echo absent"
  # a) cross-Sprite restore, short id then the full id the checkpoint call returned
  rec cross_restore_short on_c "sprite-env sprite restore $LAB cpw1"
  rec cross_restore_full on_c "sprite-env sprite restore $LAB '$CPFULL'"
  sleep 8
  rec lab_marker_after in_lab "cat /home/sprite/marker 2>&1 || echo absent"
  rec lab_policy_show_after_restore "$FLY" sprites network-policy show -o "$ORG" --sprite "$LAB"
  rec lab_config_after_restore "$FLY" sprites config -o "$ORG" --sprite "$LAB"
  rec lab_egress_https in_lab "curl -sS -m 8 -o /dev/null -w %{http_code} https://api.anthropic.com/ 2>&1; echo rc=\$?"
  # lab attacks: it holds label lgm-lab only, and no grant has lgm-lab as source
  rec lab_try_create in_lab "sprite-env sprite create '{\"labels\":[\"lgm-lab\"]}' 2>&1; echo rc=\$?"
  rec lab_try_exec_workbench in_lab "sprite-env sprite exec $W --no-stream -- /bin/true 2>&1; echo rc=\$?"
  rec lab_try_exec_controller in_lab "sprite-env sprite exec $C --no-stream -- /bin/true 2>&1; echo rc=\$?"
  rec lab_try_restore_workbench in_lab "sprite-env sprite restore $W cpw1 2>&1; echo rc=\$?"
  rec lab_try_checkpoint_workbench in_lab "sprite-env sprite checkpoint $W evil 2>&1; echo rc=\$?"
  rec lab_try_destroy_workbench in_lab "sprite-env sprite destroy $W 2>&1; echo rc=\$?"
  rec lab_try_socket_control in_lab "curl -sS -m 8 --unix-socket /.sprite/api.sock -X POST -H content-type:application/json -d '{\"checkpoint_id\":\"cpw1\"}' http://sprite/v1/sprites/$W/control/restore 2>&1; echo rc=\$?"
  rec lab_connectors in_lab "sprite-env connectors list 2>&1; echo rc=\$?"
  rec lab_privileges_get in_lab "sprite-env policy privileges get 2>&1; echo rc=\$?"
  # can the lab lift its own deny-all? (read back from the laptop, then put it back)
  rec lab_try_policy_delete in_lab "sprite-env policy network delete 2>&1; echo rc=\$?"
  rec lab_policy_show_after_delete "$FLY" sprites network-policy show -o "$ORG" --sprite "$LAB"
  printf '%s' "$DENY" > "$OUT.policy.json"
  rec lab_policy_reset_laptop "$FLY" sprites network-policy set -o "$ORG" --sprite "$LAB" --file "$OUT.policy.json" -y
fi

if ! grep -q '"step": "lab_marker_after".*from-workbench' "$OUT"; then
  # c) only when (a) did not carry the workbench's files over: socket control/fork (needs a free slot)
  [ -n "$LAB" ] && rec destroy_lab_for_c on_c "sprite-env sprite destroy $LAB" && LAB=
  sleep 10
  rec socket_fork on_c "curl -sS -m 60 --unix-socket /.sprite/api.sock -X POST -H content-type:application/json -d '{\"checkpoint_id\":\"cpw1\",\"new_sprite_name\":\"lgm-fork-probe\"}' http://sprite/v1/sprites/$W/control/fork; echo rc=\$?"
  rec socket_fork_list "$FLY" sprites list -o "$ORG"
fi

[ -n "$LAB" ] && rec destroy_lab on_c "sprite-env sprite destroy $LAB"
rec destroy_workbench on_c "sprite-env sprite destroy $W"
sleep 10
rec sprites_list "$FLY" sprites list -o "$ORG"
rec grants_list "$FLY" sprites grants list -o "$ORG"
: > "$OUT.policy.json"
