#!/usr/bin/env bash
# Oct 31: the rest of queue_v7.sh after v7cand failed its chasm bars (carpet 0.25 at 32 and about 0 from 40; wings 0 at
# 24). Kept: the quiet hook reruns (_q) of all three models (hook_special_20m against hook_20m is still open; v7cand's
# show whether the restored hook weight recovers the hook routes), hook_special_20m's hook main sets and scorecard, and
# v7cand's wings and carpet gap sets. Dropped: v7cand's other sets and scorecard. Waits for the evaluation queue_v7.sh
# left running (PID in $1). Run from Training with TML_TRAIN_SAVE_DIR set; evaluations on port 5784, one at a time.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
PY=${PY:-/c/Python312/python}
while tasklist //FI "PID eq $1" 2>/dev/null | grep -qi python; do sleep 20; done
log "v7b: evaluations"
ev() {  # run tag args... (skips tags already evaluated)
    local r=$1 tag=$2; shift 2
    [ -f $OUT/$r/eval_$tag.json ] && return 0
    "$PY" -m navigate.evaluate --run $r --tag $tag --planner-body --port 5784 "$@" >> $OUT/${r}_v7.log 2>&1 || log "$r $tag failed"
}
hook_of() { "$PY" -c "from navigate.env import hook_suffix; print(hook_suffix('$1'))"; }
gap_of() { "$PY" -c "from navigate.env import LOADOUT_ROWS as R; r = R['$1']; print(f\"_j{r['jump_tiles']}g{r['air_gap_tiles']}\")"; }
for l in hook hook_tsunami topaz_hook sapphire_tsunami; do
    for m in v7cand hook_special_20m hook_20m; do ev $m hk_k_${l}_q --worlds eval_01 eval_02 gym_02 gym_06 --loadout $l --set $(hook_of $l); done
    ev hook_special_20m hk_gear_$l --loadout $l --per-band 32
done
for l in wings carpet; do ev v7cand pb_g_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set $(gap_of $l); done
log "v7b: scorecard"
mkdir -p $OUT/hook_special_20m/pre_scorecard && cp $OUT/hook_special_20m/eval_pb_*.json $OUT/hook_special_20m/pre_scorecard/
RUN=hook_special_20m bash experiments/queue_hook_scorecard.sh
log "done v7b"
