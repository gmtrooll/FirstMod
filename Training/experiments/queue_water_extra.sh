#!/usr/bin/env bash
# Nov 2, 06:05 (water_10m training had started, no water results yet): bars added to queue_water.sh's decision rule after
# the review of queue_tags.sh's results (horseshoe and Tabi), written here because queue_water.sh was already running:
#   horseshoe tagged special (ww_t_horseshoe plus _r2.._r4 below, pooled over the 4 runs, paired by route): water_10m >= REF;
#   Tabi tagged special (ww_t_tabi): water_10m >= REF + 15 or >= 50 (tags_10m's dash gain must survive).
# A pass credits tags + water + 10M more steps together (no control isolates the water work).
# This script waits for "done water", then runs the 3 extra horseshoe runs for both models on the same build.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
PY=${PY:-/c/Python312/python}
until grep -q "done water\|water_10m failed\|water: .*failed" $OUT/queue.log; do sleep 60; done
grep -q "done water" $OUT/queue.log || exit 1
for r in 2 3 4; do
    for m in water_10m navigate_v7; do
        "$PY" -m navigate.evaluate --run $m --tag ww_t_horseshoe_r$r --worlds eval_01 eval_02 gym_02 --loadout horseshoe --tagged special \
            --per-band 32 --planner-body --port 5784 >> $OUT/${m}_water.log 2>&1 || log "$m ww_t_horseshoe_r$r failed"
    done
done
log "done water extra"
