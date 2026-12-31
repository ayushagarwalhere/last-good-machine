#!/bin/bash
export PYTHONIOENCODING=utf-8
# LGM_WORKTREE: a checkout of this repo with .env; LGM_NIGHTS_OUT: output folder (as in common_drv.py)
DRV=$(cd "$(dirname "$0")" && pwd)
O=${LGM_NIGHTS_OUT:-$DRV}
export LGM_NIGHTS_OUT=$O
cd "${LGM_WORKTREE:?set LGM_WORKTREE}"
for r in 1 2 3 4 5; do
  [ -f "$O"/STOP ] && exit 0
  timeout 2400 python "$DRV/night.py" shared-deps $r builtin-isolate > "$O"/shared-deps-builtin-isolate-$r.stdout 2>&1
  grep "done\|declined\|applied\|journal\|second session done" "$O"/shared-deps-builtin-isolate-$r.stdout | cut -c1-300
done
