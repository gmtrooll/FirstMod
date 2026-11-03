#!/bin/bash
# E2 measurement before its pre-registration (docs/Oracle Plan.md: "the rebuild rate N is fixed in the
# pre-registration after measuring build time and the honest arm's steps/s"): short fine-tunes of the frozen Navigate's
# recipe from navigate_v8 (not results: throughput only), true field and honest N = 4, 8, 16; env_stats (ms per honest
# build, builds per decision) read from one server of each run. Hooks install (the honest code is not in the pinned
# Train build). Day work: one run at a time, guarded.
cd "$(dirname "$0")/../.."
export TML_TRAIN_SAVE_DIR="C:\Users\User\Documents\My Games\Terraria\tModLoader-Hooks"
OUT=results/training; PY=${PY:-/c/Python312/python}; STEPS=${STEPS:-400000}
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
source Training/experiments/guard.sh
cd Training
OUT=../$OUT
mapfile -t A < <("$PY" -m navigate.recipe navigate_v8 --seed 31 | tr -d '\r')
[ ${#A[@]} -gt 10 ] || { log "e2 measure: recipe failed"; exit 1; }
for n in 0 4 8 16; do
    run=e2m_h$n
    rm -rf $OUT/$run
    log "e2 measure: $run ($STEPS steps)"
    ( sleep 240; "$PY" - > $OUT/$run.stats.json 2>&1 <<PYEOF
import json, sys
sys.path.insert(0, "../tools")
from terraria_mcp.bridge import BridgeClient
out = {}
for port in range(7878, 7910):
    try:
        c = BridgeClient(port); c.connect(); out[port] = c.call("env_stats"); c.close()
    except Exception as e:
        pass
print(json.dumps(out, indent=1))
PYEOF
    ) &
    guarded_train $run $STEPS navigate_v8 "${A[@]}" --honest $n --port 5694
    log "e2 measure: $run exit $? ($(tail -1 $OUT/$run/progress.csv | cut -d, -f2,4))"
    wait
done
log "e2 measure: done"
