#!/bin/sh
# Round 6: the pre-registered nights in plan order (docs/real-nights-plan.md, "Round 6").
# cwd = repo. Stops at the first repair held for the owner, at the spend cap, or at 07:00 IST.
# On the controller Sprite: LGM_ROUND_HOME=sprite, started by the Sprites automation "round6".
PY=${PY:-python3}
OUT=${LGM_NIGHTS_OUT:?set LGM_NIGHTS_OUT}
mkdir -p "$OUT"
i=0
for n in disk-full installer ci-tidy boot shared-deps disk-full installer ci-tidy boot shared-deps; do
  i=$((i + 1))
  if [ -f "$OUT/HELD" ]; then echo "round 6: stop, a repair waits for the owner"; break; fi
  if ! "$PY" -c "import datetime as d,sys; t=d.datetime.now(d.timezone(d.timedelta(hours=5,minutes=30))); sys.exit(0 if t.hour < 7 or t.hour >= 20 else 1)"; then
    echo "round 6: stop, 07:00 IST"; break
  fi
  echo "round 6: night $i $n start $(date -u +%H:%M:%SZ)"
  "$PY" scripts/round6/night.py "$n" "$i" builtin >> "$OUT/round.log" 2>&1
  echo "round 6: night $i $n exit $? $(date -u +%H:%M:%SZ)"
done
echo "round 6: done $(date -u +%H:%M:%SZ)"
