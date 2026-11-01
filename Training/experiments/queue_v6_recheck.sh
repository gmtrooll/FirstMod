#!/usr/bin/env bash
# Oct 31 (review of hook_20m): navigate_v6's pb_g_carpet/rocket/spectre are the Oct 30 navigate_v6cand evaluations, made
# before the wall-rule fix, the lift rule and the hook edges; hook_20m's carpet gym_02 score went 76.7 -> 99.8. Rerun
# them with this (hooks) build under tags *_hk to separate the build from the training. Starts once hook_special_20m's
# training ends (RAM). Run from Training with the same TML_TRAIN_SAVE_DIR as queue_hook.sh. Learner port 5792.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
PY=${PY:-/c/Python312/python}
until grep -qE "special: evaluations|hook_special_20m failed" $OUT/queue.log; do sleep 60; done
log "v6 recheck: start"
gap_of() { "$PY" -c "from navigate.env import LOADOUT_ROWS as R; r = R['$1']; print(f\"_j{r['jump_tiles']}g{r['air_gap_tiles']}\")"; }
for l in carpet rocket spectre; do
    "$PY" -m navigate.evaluate --run navigate_v6 --tag pb_g_${l}_hk --planner-body --port 5792 --worlds eval_01 eval_02 gym_02 \
        --loadout $l --set $(gap_of $l) >> $OUT/navigate_v6_recheck.log 2>&1 || log "navigate_v6 pb_g_${l}_hk failed"
done
log "done v6 recheck"
