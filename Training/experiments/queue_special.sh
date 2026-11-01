#!/usr/bin/env bash
# Oct 31: special-route practice. navigate_v6 crosses no wings chasm 20 or wider: it releases jump in the glide after the
# wing time is spent (navigate.glide_probe: holding on crosses 28, letting go 19), and in 10M steps its wings saw about 90
# wide-chasm episodes (a loadout's height, gap, climb and hook sets are a few percent of its routes). hook_special_20m =
# queue_hook.sh's recipe (seed 4) + --special 0.3 (that share of the episodes left after categories and detours, about
# 15% of all, on the loadout's gap, climb and hook routes in the chosen band) + weights wings 4, rocket boots 2, carpet 2
# (review: wings were 1/44 of the loadout weight; at 0% on wide chasms PPO needs successes to learn from); hook_20m is its
# control. Decision rule (before the results): keep both if wings win >= 50% at width 20 and >= 25% at 24 in the
# 16-repeat chasm test (navigate_v6: 0%), and the 1,024 sets and the bend set drop no more than 2 points against
# hook_20m (the standard error of a difference there is about 1.3); gym_02 flight-set differences under 12 points are noise. Run from Training with
# the same TML_TRAIN_SAVE_DIR as queue_hook.sh. Learner ports 5689/5786 (queue_hook.sh's evaluations use 5784).
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
PY=${PY:-/c/Python312/python}
"$PY" -c "import gymnasium, torch" || { log "special: $PY lacks gymnasium or torch"; exit 1; }
TRAIN="none,tsunami,cloud,sandstorm,fart,balloon,cloud_balloon,hermes,tsunami_hermes,balloon_hermes,cloud_fart,sandstorm_cloud,tsunami_fart_cloud,balloon_tsunami_sandstorm_cloud,rocket,wings,carpet,tsunami_rocket,horseshoe,aglet_anklet,tabi,claws,claws_tsunami,hook,hook_tsunami"
RUN=hook_special_20m
CTRL=hook_20m

log "special: start $RUN"
"$PY" -m navigate.train --run $RUN --worlds train_01 train_02 train_03 train_04 train_05 train_06 train_07 train_08 train_09 \
    train_10 train_11 train_12 gym_01 gym_05 --bots 16 --seed 4 --steps 20000000 --bf16 --overlap --micro-batch 2048 --target-kl 0.03 \
    --recurrent --obs grid=fovea,visibility=exposed,near=1,los=1,gear=1,hook=1 --hook --special 0.3 --detour 0.3 --categories 0.3 \
    --category-gear --height --gap --planner-gear --planner-safe-ground --planner-body --loadouts $TRAIN \
    --loadout-weights tsunami:5,none:6,claws:2,claws_tsunami:2,hook:5,hook_tsunami:5,wings:4,rocket:2,carpet:2 \
    --init-from navigate_v6 --port 5689 > $OUT/$RUN.log 2>&1 || { log "$RUN failed"; exit 1; }
log "special: evaluations"
ev() {  # run tag args...
    local r=$1 tag=$2; shift 2
    "$PY" -m navigate.evaluate --run $r --tag $tag --planner-body --port 5786 "$@" >> $OUT/${r}_special.log 2>&1 || log "$r $tag failed"
}
gap_of() { "$PY" -c "from navigate.env import LOADOUT_ROWS as R; r = R['$1']; print(f\"_j{r['jump_tiles']}g{r['air_gap_tiles']}\")"; }
hook_of() { "$PY" -c "from navigate.env import hook_suffix; print(hook_suffix('$1'))"; }
for m in $RUN $CTRL; do
    "$PY" -m navigate.chasm --run $m --planner-gear --planner-safe-ground --planner-body --tag pb_new16 --repeats 16 \
        --loadouts rocket wings carpet spectre > $OUT/${m}_chasm_special.log 2>&1 || log "$m chasm failed"
done
# queue_hook.sh made these for $CTRL; here for $RUN
for l in hook hook_tsunami topaz_hook sapphire_tsunami; do ev $RUN hk_k_$l --worlds eval_01 eval_02 gym_02 gym_06 --loadout $l --set $(hook_of $l); done
ev $RUN pb_big --per-band 128
ev $RUN pb_bignone --loadout none --per-band 128
ev $RUN pb_bend --set _bend
for l in tsunami wings rocket carpet spectre; do ev $RUN pb_g_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set $(gap_of $l); done
ev $RUN pb_c_claws --worlds eval_01 eval_02 gym_02 --loadout claws --set _c6g5
# height sets and the held-out jump items, both models
for pair in wings:18 rocket:30 spectre:30 sandstorm_balloon_hermes:36 bundle:59; do
    for m in $RUN $CTRL; do ev $m pb_h_${pair%%:*} --loadout ${pair%%:*} --set _h${pair##*:}; done
done
for l in bundle frogleg sandstorm_balloon_hermes; do
    for m in $RUN $CTRL; do ev $m pb_g_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set $(gap_of $l); done
done
log "done special"
