#!/usr/bin/env bash
# Oct 31: route sets for the held-out generalization batch (navigate.gear_measure NEW, codes 50-57: Angel Wings, wings or
# Angel Wings with Hermes Boots, claws with wings, and the Grappling Hook with wings, rocket boots, claws or carpet), on the
# evaluation worlds only (nothing here is trained on). hook_claws plans like hook (jump 6, gap 5): it reuses the _k6g5r18
# sets. Run from Training with TML_TRAIN_SAVE_DIR set; bridge ports 7956-7958.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
PY=${PY:-/c/Python312/python}
EVAL="eval_01 eval_02 gym_02"
log "newgear data: start"
"$PY" -m navigate.gap_sets --port 7956 --worlds $EVAL --loadouts angel wings_hermes angel_hermes --candidates 150 --seed 9500 \
    --planner-safe-ground > $OUT/newgear_sets.log 2>&1 || log "newgear gap sets failed"
"$PY" -m navigate.hook_sets --port 7957 --worlds $EVAL gym_06 --loadouts hook_wings hook_rocket hook_carpet --candidates 150 \
    --seed 13500 --planner-safe-ground >> $OUT/newgear_sets.log 2>&1 || log "newgear hook sets failed"
"$PY" -m navigate.climb_sets --port 7958 --worlds $EVAL --loadouts claws_wings --candidates 300 --seed 11500 \
    --planner-safe-ground >> $OUT/newgear_sets.log 2>&1 || log "newgear climb sets failed"
log "done newgear data"
