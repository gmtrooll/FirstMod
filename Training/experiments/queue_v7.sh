#!/usr/bin/env bash
# Oct 31: navigate_v7 candidate (review of hook_special_20m vs hook_20m). v7cand = hook_special_20m + 15M steps, seed 5,
# the same flags (--special 0.3), the runway gym gym_07 as a 15th world (long run-ups into wide chasms:
# queue_runway_data.sh; hook_special_20m flies its carpet from the start of a long run-up and runs out of flight time),
# and the hook loadouts' share restored (hook 6, hook_tsunami 6: about 23%; special's flight weights had cut it from 10/44
# to 10/49) with wings 4, rocket boots 2, carpet 5 (review: gym_07's carpet crossings that force saving flight time are
# about 18% of its crossings; at carpet 3 they would be under 0.1% of episodes).
# Decision rule (before the results; every comparison on this build, evaluations one at a time on a quiet machine):
# promote v7cand to navigate_v7 if all hold:
#   carpet chasm (16 repeats) >= 0.9 at every width 28-72; wings chasm >= 0.75 at 20 and at 24; wings gym_02 gap set >= 55;
#   hook routes on the gyms (all four hook loadouts, quiet reruns _q) no more than 2 points below hook_20m's;
#   1,024 and bend sets within 1.5 of hook_20m, 256 gear sets within 3, height sets within 3 of navigate_v6;
#   carpet natural gap set >= 75.5.
# If only the carpet bar fails, hook_special_20m stays the candidate. The quiet window also reruns the hook routes of
# hook_20m and hook_special_20m (their earlier runs shared the machine with other queues) and runs hook_special_20m's
# missing sets (hook main sets, the whole scorecard). Run from Training with TML_TRAIN_SAVE_DIR set. Ports: learner 5691,
# evaluations 5784, chasm 5787, handmade 5789.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
PY=${PY:-/c/Python312/python}
"$PY" -c "import gymnasium, torch" || { log "v7: $PY lacks gymnasium or torch"; exit 1; }
TRAIN="none,tsunami,cloud,sandstorm,fart,balloon,cloud_balloon,hermes,tsunami_hermes,balloon_hermes,cloud_fart,sandstorm_cloud,tsunami_fart_cloud,balloon_tsunami_sandstorm_cloud,rocket,wings,carpet,tsunami_rocket,horseshoe,aglet_anklet,tabi,claws,claws_tsunami,hook,hook_tsunami"
RUN=${RUN:-v7cand}
STEPS=${STEPS:-15000000}
# the runway data (lines logged after this queue started: an earlier runway attempt failed), and nothing else running
# (15 training servers fill the RAM)
START=$(wc -l < $OUT/queue.log)
since() { tail -n +$((START + 1)) $OUT/queue.log; }
until since | grep -qE "done runway data|runway .*failed|runway sets incomplete"; do sleep 60; done
since | grep -q "done runway data" || { log "v7: no runway data"; exit 1; }
until grep -qE "done topaz rerun" $OUT/queue.log; do sleep 60; done

log "v7: start $RUN"
"$PY" -m navigate.train --run $RUN --worlds train_01 train_02 train_03 train_04 train_05 train_06 train_07 train_08 train_09 \
    train_10 train_11 train_12 gym_01 gym_05 gym_07 --bots 16 --seed 5 --steps $STEPS --bf16 --overlap --micro-batch 2048 --target-kl 0.03 \
    --recurrent --obs grid=fovea,visibility=exposed,near=1,los=1,gear=1,hook=1 --hook --special 0.3 --detour 0.3 --categories 0.3 \
    --category-gear --height --gap --planner-gear --planner-safe-ground --planner-body --loadouts $TRAIN \
    --loadout-weights tsunami:5,none:6,claws:2,claws_tsunami:2,hook:6,hook_tsunami:6,wings:4,rocket:2,carpet:5 \
    --init-from hook_special_20m --port 5691 > $OUT/$RUN.log 2>&1 || { log "$RUN failed"; exit 1; }
log "v7: evaluations (decision sets)"
ev() {  # run tag args...
    local r=$1 tag=$2; shift 2
    "$PY" -m navigate.evaluate --run $r --tag $tag --planner-body --port 5784 "$@" >> $OUT/${r}_v7.log 2>&1 || log "$r $tag failed"
}
hook_of() { "$PY" -c "from navigate.env import hook_suffix; print(hook_suffix('$1'))"; }
gap_of() { "$PY" -c "from navigate.env import LOADOUT_ROWS as R; r = R['$1']; print(f\"_j{r['jump_tiles']}g{r['air_gap_tiles']}\")"; }
"$PY" -m navigate.chasm --run $RUN --planner-gear --planner-safe-ground --planner-body --tag pb_new16 --repeats 16 \
    --loadouts rocket wings carpet spectre > $OUT/${RUN}_chasm_v7.log 2>&1 || log "$RUN chasm failed"
for l in hook hook_tsunami topaz_hook sapphire_tsunami; do
    for m in $RUN hook_special_20m hook_20m; do ev $m hk_k_${l}_q --worlds eval_01 eval_02 gym_02 gym_06 --loadout $l --set $(hook_of $l); done
    for m in $RUN hook_special_20m; do ev $m hk_gear_$l --loadout $l --per-band 32; done
done
ev $RUN pb_big --per-band 128
ev $RUN pb_bignone --loadout none --per-band 128
ev $RUN pb_bend --set _bend
for l in tsunami wings rocket carpet spectre; do ev $RUN pb_g_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set $(gap_of $l); done
ev $RUN pb_c_claws --worlds eval_01 eval_02 gym_02 --loadout claws --set _c6g5
log "v7: scorecards"
# the scorecard reruns some pb_* tags: keep the earlier runs (hook_special_20m's ran beside other queues)
for m in $RUN hook_special_20m; do mkdir -p $OUT/$m/pre_scorecard && cp $OUT/$m/eval_pb_*.json $OUT/$m/pre_scorecard/; done
RUN=$RUN bash experiments/queue_hook_scorecard.sh
RUN=hook_special_20m bash experiments/queue_hook_scorecard.sh
log "done v7"
