#!/usr/bin/env bash
# Oct 31: held-out generalization batch (navigate.gear_measure NEW: equipment never worn in training, described to the
# policy only by its measured numbers). For each model: the main routes (--per-band 32, 128 per world) and the routes only
# the new gear plans (gap sets for the wings with more reach, hook sets for the hook combinations, climb sets for claws
# with wings), and the chasm test (8 repeats). Review: Angel Wings show the policy a jump feature 2.7 times the trained
# maximum (wings_hermes and claws_wings are known numbers in new combinations), so the wings rows also run the Fledgling
# Wings' own gap and height sets (_j18g15, _h18), paired with hook_20m's pb_g_wings and pb_h_wings: Angel Wings are
# strictly better, so a drop there is the features breaking the policy, not the routes. navigate_v6 cannot fire a hook:
# it skips the hook-only sets and hook chasms. hook_claws reuses _k6g5r18, chosen against a planner with neither hooks
# nor climbing: some of those routes may be climbable, so its score is not the hook's alone.
# Evaluation servers take 1.1-1.7 GB each (Oct 31: two of hook_special_20m's servers failed to start beside four other
# queues): every launch waits for 4.5 GB free. Run from Training with TML_TRAIN_SAVE_DIR set. Learner ports 5794, 5795.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
PY=${PY:-/c/Python312/python}
MODELS=${MODELS:-"hook_20m navigate_v6"}
NEW="angel wings_hermes angel_hermes claws_wings hook_wings hook_rocket hook_claws hook_carpet"
wait_ram() { until [ "$(awk '/MemFree/ {print $2}' /proc/meminfo)" -gt 4500000 ]; do sleep 30; done; }
ev() {  # run tag args...
    local r=$1 tag=$2; shift 2
    wait_ram
    "$PY" -m navigate.evaluate --run $r --tag $tag --planner-body --port 5794 "$@" >> $OUT/${r}_newgear.log 2>&1 || log "$r $tag failed"
}
gap_of() { "$PY" -c "from navigate.env import LOADOUT_ROWS as R; r = R['$1']; print(f\"_j{r['jump_tiles']}g{r['air_gap_tiles']}\")"; }
climb_of() { "$PY" -c "from navigate.env import LOADOUT_ROWS as R; r = R['$1']; print(f\"_c{r['jump_tiles']}g{r['air_gap_tiles']}\")"; }
hook_of() { "$PY" -c "from navigate.env import hook_suffix; print(hook_suffix('$1'))"; }
until grep -qE "done newgear data" $OUT/queue.log; do sleep 60; done
# main routes of jump 53 need <world>_reach.json["53"] (env.loadout_scenarios)
wait_ram
"$PY" -m navigate.reach_sets --worlds eval_01 eval_02 gym_02 --add-missing --planner-safe-ground --port 7959 >> $OUT/newgear_sets.log 2>&1 \
    || { log "newgear reach sets failed"; exit 1; }
log "newgear eval: start ($MODELS)"
for m in $MODELS; do
    for l in $NEW; do ev $m ng_gear_$l --loadout $l --per-band 32; done
    for l in angel wings_hermes angel_hermes; do ev $m ng_g_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set $(gap_of $l); done
    for l in angel wings_hermes claws_wings; do
        ev $m ng_gw_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set _j18g15
        ev $m ng_hw_$l --loadout $l --set _h18
    done
    ev $m ng_c_claws_wings --worlds eval_01 eval_02 gym_02 --loadout claws_wings --set $(climb_of claws_wings)
    chasm_loadouts="angel wings_hermes angel_hermes claws_wings"
    if [ $m != navigate_v6 ]; then
        for l in hook_wings hook_rocket hook_claws hook_carpet; do
            ev $m ng_k_$l --worlds eval_01 eval_02 gym_02 gym_06 --loadout $l --set $(hook_of $l)
        done
        chasm_loadouts="$chasm_loadouts hook_wings hook_rocket hook_carpet"
    fi
    wait_ram
    "$PY" -m navigate.chasm --run $m --planner-gear --planner-safe-ground --planner-body --tag ng --repeats 8 --port 5795 \
        --loadouts $chasm_loadouts > $OUT/${m}_chasm_ng.log 2>&1 || log "$m chasm (newgear) failed"
done
log "done newgear eval"
# rerun: hook_special_20m's Topaz Hook set failed at 09:52 (two servers did not start: RAM)
until grep -qE "done special" $OUT/queue.log; do sleep 60; done
wait_ram
"$PY" -m navigate.evaluate --run hook_special_20m --tag hk_k_topaz_hook --planner-body --port 5794 --worlds eval_01 eval_02 gym_02 gym_06 \
    --loadout topaz_hook --set $(hook_of topaz_hook) >> $OUT/hook_special_20m_special.log 2>&1 || log "hook_special_20m hk_k_topaz_hook (rerun) failed"
log "done topaz rerun"
