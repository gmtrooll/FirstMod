#!/usr/bin/env bash
# Nov 1: second seed of navigate_v7's recipe (queue_v8.sh: hook_20m + 20M steps, --special 0.3, gym_07's far-start
# crossings with --special-world gym_07:0.9 on two servers, loadout weights as there), seed 8, 20M steps in one piece
# (navigate_v7 = v8cand_r ran as 10M + 10M with a fresh optimizer after a PC restart). The question: is navigate_v7 a
# reliable recipe or a lucky seed. Uses gym_07's sets as they are (queue_v8.sh's data step is not repeated: it would
# overwrite results/training/v7cand/gym_07_sets). Evaluated on the sets of queue_v8.sh's decision rule except the full
# scorecard (gear and height sets, about an hour): the chasm test (16 repeats), the four hook _q sets, wings and carpet gap
# sets, the 1,024 Tsunami / no gear and bend sets. No promotion decision rides on it: it is reported next to v8cand_r
# with the same bars. Run from the hooks worktree's Training with TML_TRAIN_SAVE_DIR=.../tModLoader-Hooks, as v8cand_r (hook_20m/model.pt
# is there, not in git).
# Ports: learner 5693, evaluations 5785, chasm 5788.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
PY=${PY:-/c/Python312/python}
case "${TML_TRAIN_SAVE_DIR:-}" in */tModLoader-Hooks) ;; *) log "v8 s2: TML_TRAIN_SAVE_DIR is not tModLoader-Hooks"; exit 1;; esac
RUN=${RUN:-v8cand_s2}
TRAIN="none,tsunami,cloud,sandstorm,fart,balloon,cloud_balloon,hermes,tsunami_hermes,balloon_hermes,cloud_fart,sandstorm_cloud,tsunami_fart_cloud,balloon_tsunami_sandstorm_cloud,rocket,wings,carpet,tsunami_rocket,horseshoe,aglet_anklet,tabi,claws,claws_tsunami,hook,hook_tsunami"
log "v8 s2: start $RUN (from hook_20m, 20000000 steps, seed 8)"
"$PY" -m navigate.train --run $RUN --worlds train_01 train_02 train_03 train_04 train_05 train_06 train_07 train_08 train_09 \
    train_10 train_11 gym_01 gym_05 gym_07 gym_07 --bots 16 --seed 8 --steps 20000000 --bf16 --overlap --micro-batch 2048 --target-kl 0.03 \
    --recurrent --obs grid=fovea,visibility=exposed,near=1,los=1,gear=1,hook=1 --hook --special 0.3 --special-world gym_07:0.9 \
    --detour 0.3 --categories 0.3 --category-gear --height --gap --planner-gear --planner-safe-ground --planner-body --loadouts $TRAIN \
    --loadout-weights tsunami:5,none:6,claws:2,claws_tsunami:2,hook:6,hook_tsunami:6,wings:6,rocket:2,carpet:4 \
    --init-from hook_20m --port 5693 > $OUT/$RUN.log 2>&1 || { log "$RUN failed"; exit 1; }
log "v8 s2: evaluations"
ev() {  # run tag args...
    local r=$1 tag=$2; shift 2
    "$PY" -m navigate.evaluate --run $r --tag $tag --planner-body --port 5785 "$@" >> $OUT/${r}_v8.log 2>&1 || log "$r $tag failed"
}
hook_of() { "$PY" -c "from navigate.env import hook_suffix; print(hook_suffix('$1'))"; }
gap_of() { "$PY" -c "from navigate.env import LOADOUT_ROWS as R; r = R['$1']; print(f\"_j{r['jump_tiles']}g{r['air_gap_tiles']}\")"; }
"$PY" -m navigate.chasm --run $RUN --planner-gear --planner-safe-ground --planner-body --tag pb_new16 --repeats 16 --port 5788 \
    --loadouts rocket wings carpet spectre > $OUT/${RUN}_chasm_v8.log 2>&1 || log "$RUN chasm failed"
for l in hook hook_tsunami topaz_hook sapphire_tsunami; do
    ev $RUN hk_k_${l}_q --worlds eval_01 eval_02 gym_02 gym_06 --loadout $l --set $(hook_of $l)
done
for l in wings carpet; do ev $RUN pb_g_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set $(gap_of $l); done
ev $RUN pb_big --per-band 128
ev $RUN pb_bignone --loadout none --per-band 128
ev $RUN pb_bend --set _bend
log "done v8 s2"
