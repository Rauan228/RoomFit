#!/usr/bin/env bash
# Shared Blender launcher for parallel catalog agents.
# At most 3 Blender processes run at once (RAM: 15 GB machine), 4 threads each.
# GPU renders additionally take /tmp/roomfit-gpu.lock: prefix with GPU=1.
# Usage: [GPU=1] asset_factory/catalog_v2/run_blender.sh -b -P script.py -- args...
set -euo pipefail
slot=""
while [[ -z $slot ]]; do
  for i in 1 2 3; do
    exec {fd}>"/tmp/roomfit-blender-slot-$i.lock"
    if flock -n "$fd"; then slot=$i; break; fi
    exec {fd}>&-
  done
  [[ -z $slot ]] && sleep 2
done
run() { nice -n 10 blender --python-exit-code 1 -t 4 "$@"; }
if [[ ${GPU:-0} == 1 ]]; then
  flock /tmp/roomfit-gpu.lock bash -c "$(declare -f run); run \"\$@\"" _ "$@"
else
  run "$@"
fi
