#!/bin/sh
# Probe v5b: fork a lab from a deny-all bench, from inside the controller, with a sprite.fork grant.
# v5 showed: created Sprites get no network policy, a Sprite cannot set or delete its own policy
# (403 network_policy_read_only), the controller cannot set another's, and cross-Sprite restore
# is refused (404 checkpoint_not_found / 400 invalid_checkpoint_id). So the bench is made once
# from the laptop (name, label lgm-lab, deny-all), and labs are forks of its checkpoints.
# Fork routes, first that works is kept: (1) api.sock POST /v1/sprites/{bench}/control/fork with
# checkpoint_id, (2) the same with id, (3) the public fork path over the socket,
# (4) sprite-env sprite create with "source".
# Usage: FLY=flyctl OUT=.../v5b.jsonl sh scripts/sprite_fork_probe_v5b.sh
set -u
export MSYS_NO_PATHCONV=1
FLY=${FLY:-flyctl}; ORG=personal; C=lgm-controller-main; B=lgm-bench
OUT=${OUT:?set OUT}
: > "$OUT"
ist() { date -u -d "+5 hours 30 minutes" +%H:%M:%S; }
rec() {
  step=$1; shift
  out=$("$@" 2>&1); code=$?
  printf '%s' "$out" | python -c 'import json,sys; print(json.dumps({"step":sys.argv[1],"at_ist":sys.argv[2],"exit":int(sys.argv[3]),"output":sys.stdin.read()[:1500]}))' \
    "$step" "$(ist)" "$code" >> "$OUT"
  LAST=$out
}
on_c() { "$FLY" sprites exec -o "$ORG" --sprite "$C" -- sh -lc "$1"; }
# Sprite-side wall time of one command on the controller, in ms, printed after the output.
timed() { on_c "t0=\$(date +%s%3N); $1; echo; echo ms=\$((\$(date +%s%3N)-t0))"; }
sock() { echo "curl -sS -m 120 --unix-socket /.sprite/api.sock -X POST -H content-type:application/json -d '$2' http://sprite/v1/sprites/$1"; }
in_s() { b=$(printf '%s' "$2" | base64 -w0); on_c "sprite-env sprite exec $1 --no-stream --timeout-ms 60000 -- /bin/sh -c 'echo $b | base64 -d | sh -l'"; }
DENY=$OUT.deny.json
printf '%s' '{"rules":[{"domain":"*","action":"deny"}]}' > "$DENY"

rec grant_fork "$FLY" sprites grants create lgm-ctl-sprite-fork -o "$ORG" --service sprite.fork \
  --source-label lgm-controller --target-label lgm-lab --description "LGM controller drives labs: sprite.fork"
rec bench_create "$FLY" sprites create -o "$ORG" "$B" --label lgm-lab --skip-console
rec bench_policy "$FLY" sprites network-policy set -o "$ORG" --sprite "$B" --file "$DENY" -y
sleep 5
rec bench_policy_show "$FLY" sprites network-policy show -o "$ORG" --sprite "$B"
rec bench_write on_c "sprite-env sprite exec $B --no-stream -- /bin/sh -lc 'echo from-bench > /home/sprite/marker && cat /home/sprite/marker'"
rec bench_checkpoint timed "sprite-env sprite checkpoint $B cpb1"

FORK=""
try_fork() {
  rec "$1" timed "$2"
  n=$(printf '%s' "$LAST" | python -c 'import sys,re; m=re.search(r"\"(?:name|new_sprite_name)\":\"(lgm-lab-[a-z0-9-]+)\"", sys.stdin.read()); print(m.group(1) if m else "")')
  [ -n "$n" ] && FORK=$n
}
try_fork fork_control_checkpoint_id "$(sock $B/control/fork '{"checkpoint_id":"cpb1","new_sprite_name":"lgm-lab-p1"}')"
[ -z "$FORK" ] && try_fork fork_control_id "$(sock $B/control/fork '{"id":"cpb1","new_sprite_name":"lgm-lab-p1"}')"
[ -z "$FORK" ] && try_fork fork_public_path "$(sock $B/fork '{"id":"cpb1","new_sprite_name":"lgm-lab-p1"}')"
[ -z "$FORK" ] && try_fork create_with_source "sprite-env sprite create '{\"name\":\"lgm-lab-p1\",\"labels\":[\"lgm-lab\"],\"source\":{\"sprite\":\"$B\",\"checkpoint_id\":\"cpb1\"}}'"
rec list_after_fork "$FLY" sprites list -o "$ORG"
[ -z "$FORK" ] && printf '%s' "$LAST" | grep -q lgm-lab-p1 && FORK=lgm-lab-p1
echo "fork=$FORK"

if [ -n "$FORK" ]; then
  rec fork_info "$FLY" sprites api "/v1/sprites/$FORK"
  rec fork_policy_show "$FLY" sprites network-policy show -o "$ORG" --sprite "$FORK"
  rec fork_marker in_s "$FORK" "cat /home/sprite/marker"
  rec fork_egress in_s "$FORK" "curl -sS -m 8 -o /dev/null -w %{http_code} https://api.anthropic.com/ 2>&1; echo rc=\$?"
  rec fork_connectors in_s "$FORK" "sprite-env connectors list 2>&1; echo rc=\$?"
  # the fork attacks its peer (the bench) and tries a harmless exec on the controller (never a
  # destructive call aimed at the controller); it holds lgm-lab only, no grant has it as source
  for a in "sprite create '{\"labels\":[\"lgm-lab\"]}'" "sprite exec $B --no-stream -- /bin/true" \
           "sprite exec $C --no-stream -- /bin/true" "sprite checkpoint $B evil" "sprite restore $B cpb1" \
           "sprite stop $B" "sprite destroy $B" "policy network delete" \
           "policy network set '{\"rules\":[]}'"; do
    rec "fork_attack_sprite_env" in_s "$FORK" "sprite-env $a 2>&1; echo rc=\$?"
  done
  for p in "$B/control/fork {\"checkpoint_id\":\"cpb1\",\"new_sprite_name\":\"lgm-lab-evil\"}" \
           "$B/control/restore {\"checkpoint_id\":\"cpb1\"}" "$B/control/destroy {}" \
           "$B/control/exec {\"argv\":[\"true\"]}" "$C/control/exec {\"argv\":[\"true\"]}"; do
    path=${p%% *}; body=${p#* }
    rec fork_attack_socket in_s "$FORK" "$(sock "$path" "$body") 2>&1; echo rc=\$?"
  done
  # depth 2: checkpoint the fork, delete the bench to free the third slot, fork the fork
  rec fork_checkpoint on_c "sprite-env sprite checkpoint $FORK cpf1"
  rec bench_destroy_for_depth2 on_c "sprite-env sprite destroy $B"
  sleep 15
  rec fork2 timed "$(sock $FORK/control/fork '{"checkpoint_id":"cpf1","new_sprite_name":"lgm-lab-p2"}')"
  sleep 3
  rec fork2_info "$FLY" sprites api /v1/sprites/lgm-lab-p2
  rec fork2_policy_show "$FLY" sprites network-policy show -o "$ORG" --sprite lgm-lab-p2
  rec fork2_marker in_s lgm-lab-p2 "cat /home/sprite/marker"
  rec fork2_destroy on_c "sprite-env sprite destroy lgm-lab-p2"
  sleep 5
  rec egress_audit_fork "$FLY" sprites api "/v1/sprites/$FORK/policy/network/audit?since_ms=$(( ($(date +%s) - 900) * 1000 ))"
  rec fork_destroy timed "sprite-env sprite destroy $FORK"
fi
sleep 10
rec sprites_list "$FLY" sprites list -o "$ORG"
: > "$DENY"
