#!/usr/bin/env bash
# Nov 2: the retest of results/training/air_retest_rule.txt (written and committed first): the carpet chasm and the
# trained water bar, 3 more runs each for air_10m and navigate_v7, one at a time, under the hang guard.
# Ports: evaluations 5784, chasm 5787.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
PY=${PY:-/c/Python312/python}
source experiments/guard.sh
WATER_TRAIN="flipper neptune flipper_tsunami water_walking_boots lava_waders"
log "air retest: start"
for m in air_10m navigate_v7; do
    for r in 2 3 4; do
        guarded $OUT/${m}_chasm_air_r$r.log "$PY" -m navigate.chasm --run $m --planner-gear --planner-safe-ground --planner-body \
            --tag air16_r$r --repeats 16 --port 5787 --loadouts rocket wings carpet spectre > $OUT/${m}_chasm_air_r$r.log 2>&1 \
            || log "$m chasm r$r failed"
    done
    for r in 2 3 4; do
        for l in $WATER_TRAIN; do
            guarded $OUT/${m}_air.log "$PY" -m navigate.evaluate --run $m --tag air_w_${l}_r$r --planner-body --port 5784 \
                --worlds gym_09 eval_01 eval_02 --loadout $l --tagged special --per-band 32 >> $OUT/${m}_air.log 2>&1 \
                || log "$m air_w_${l}_r$r failed"
        done
    done
done
log "done air retest"
