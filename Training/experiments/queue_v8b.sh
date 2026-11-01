#!/usr/bin/env bash
# Nov 1: after queue_v8.sh, the held-out equipment test (queue_newgear_eval.sh's sets: equipment never worn in training)
# on v8cand_r, and the two sets that failed there on Oct 31 (servers did not start: RAM), so every reference is complete.
# Evaluations one at a time; each launch waits for 2.5 GB free (a server takes 1.1-1.7 GB; queue_newgear_eval.sh waited for
# 4.5 GB beside other queues). Run from Training with TML_TRAIN_SAVE_DIR set. Ports 5794, 5795.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
PY=${PY:-/c/Python312/python}
RUN=${RUN:-v8cand_r}
[ -n "${TML_TRAIN_SAVE_DIR:-}" ] || { log "v8b: TML_TRAIN_SAVE_DIR unset"; exit 1; }
NEW="angel wings_hermes angel_hermes claws_wings hook_wings hook_rocket hook_claws hook_carpet"
wait_ram() { until [ "$(awk '/MemFree/ {print $2}' /proc/meminfo)" -gt 2500000 ]; do sleep 30; done; }
ev() {  # run tag args...
    local r=$1 tag=$2; shift 2
    wait_ram
    "$PY" -m navigate.evaluate --run $r --tag $tag --planner-body --port 5794 "$@" >> $OUT/${r}_newgear.log 2>&1 || log "$r $tag failed"
}
gap_of() { "$PY" -c "from navigate.env import LOADOUT_ROWS as R; r = R['$1']; print(f\"_j{r['jump_tiles']}g{r['air_gap_tiles']}\")"; }
climb_of() { "$PY" -c "from navigate.env import LOADOUT_ROWS as R; r = R['$1']; print(f\"_c{r['jump_tiles']}g{r['air_gap_tiles']}\")"; }
hook_of() { "$PY" -c "from navigate.env import hook_suffix; print(hook_suffix('$1'))"; }
until grep -qE "done v8" $OUT/queue.log; do sleep 60; done
log "v8b: held-out equipment on $RUN"
for l in $NEW; do ev $RUN ng_gear_$l --loadout $l --per-band 32; done
for l in angel wings_hermes angel_hermes; do ev $RUN ng_g_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set $(gap_of $l); done
for l in angel wings_hermes claws_wings; do
    ev $RUN ng_gw_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set _j18g15
    ev $RUN ng_hw_$l --loadout $l --set _h18
done
ev $RUN ng_c_claws_wings --worlds eval_01 eval_02 gym_02 --loadout claws_wings --set $(climb_of claws_wings)
for l in hook_wings hook_rocket hook_claws hook_carpet; do
    ev $RUN ng_k_$l --worlds eval_01 eval_02 gym_02 gym_06 --loadout $l --set $(hook_of $l)
done
wait_ram
"$PY" -m navigate.chasm --run $RUN --planner-gear --planner-safe-ground --planner-body --tag ng --repeats 8 --port 5795 \
    --loadouts angel wings_hermes angel_hermes claws_wings hook_wings hook_rocket hook_carpet > $OUT/${RUN}_chasm_ng.log 2>&1 \
    || log "$RUN chasm (newgear) failed"
log "v8b: reruns"
ev hook_20m ng_gear_angel_hermes --loadout angel_hermes --per-band 32
ev navigate_v6 ng_gear_wings_hermes --loadout wings_hermes --per-band 32
log "done v8b"
