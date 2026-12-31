#!/bin/bash
# usage: batch.sh ROUND_FROM ROUND_TO
export PYTHONIOENCODING=utf-8
# LGM_WORKTREE: a checkout of this repo with .env; LGM_NIGHTS_OUT: output folder (as in common_drv.py)
DRV=$(cd "$(dirname "$0")" && pwd)
O=${LGM_NIGHTS_OUT:-$DRV}
export LGM_NIGHTS_OUT=$O
cd "${LGM_WORKTREE:?set LGM_WORKTREE}"
for r in $(seq $1 $2); do
  for n in disk-full installer shared-deps ci-tidy boot; do
    [ -f "$O"/STOP ] && exit 0
    timeout 2400 python "$DRV/night.py" $n $r builtin > "$O"/$n-builtin-$r.stdout 2>&1
    grep "done\|runner returned\|declined\|applied\|second session done\|spend guard" "$O"/$n-builtin-$r.stdout | cut -c1-400
  done
done
# re-seed of the void ci-tidy night 1 (driver crashed on a non-ASCII log line)
[ "$3" = "redo" ] && [ ! -f "$O"/STOP ] && timeout 2400 python "$DRV/night.py" ci-tidy 1 builtin > "$O"/ci-tidy-builtin-1.stdout 2>&1 && grep "done" "$O"/ci-tidy-builtin-1.stdout | cut -c1-300
