#!/usr/bin/env bash
# Oct 31: first grappling hook model. hook_20m = navigate_v6 + 20M steps with a 4th action head (the hook: none or 8
# directions, sent in the jump byte), the hook observation (-obs hook=1: range, pull, hook flying), and two training hook
# loadouts: the Grappling Hook alone and with the Tsunami (held out: Topaz Hook, Sapphire Hook + Tsunami: longer ranges).
# The planner plans hook edges for hook loadouts (PathDistanceField hookRangeTiles, measured by navigate.hook_measure:
# latch range and where the pull stops match). Worlds: navigate_v6's 13 + the hook gym gym_05 (roofed chasms, cliffs,
# shafts). Weights as navigate_v6 plus hook 5, hook_tsunami 5 (a new mechanic; their hook sets are part of their routes).
# The new head starts at "none" about 95% of decisions (model.HOOK_PRIOR). Evaluated on the hook sets of the held-out
# worlds (eval_01, eval_02, gym_02, gym_06) against navigate_v6 (no hook head: the routes need the hook, so about 0),
# and the regression sets against navigate_v6's pb_* tags. Run from Training.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
PY=${PY:-/c/Python312/python}
"$PY" -c "import gymnasium, torch" || { log "hook: $PY lacks gymnasium or torch"; exit 1; }
STAGED=$("$PY" -c "import sys; sys.path.insert(0, '../tools'); from terraria_mcp import config; print(config.BUILD_OUTPUT)")
[ "$STAGED" -nt ../Common/Systems/PathDistanceField.cs ] || { log "hook: the staged build is older than PathDistanceField.cs"; exit 1; }
TRAIN="none,tsunami,cloud,sandstorm,fart,balloon,cloud_balloon,hermes,tsunami_hermes,balloon_hermes,cloud_fart,sandstorm_cloud,tsunami_fart_cloud,balloon_tsunami_sandstorm_cloud,rocket,wings,carpet,tsunami_rocket,horseshoe,aglet_anklet,tabi,claws,claws_tsunami,hook,hook_tsunami"
RUN=${RUN:-hook_20m}
STEPS=${STEPS:-20000000}

log "hook: start $RUN"
"$PY" -m navigate.train --run $RUN --worlds train_01 train_02 train_03 train_04 train_05 train_06 train_07 train_08 train_09 \
    train_10 train_11 train_12 gym_01 gym_05 --bots 16 --seed 4 --steps $STEPS --bf16 --overlap --micro-batch 2048 --target-kl 0.03 \
    --recurrent --obs grid=fovea,visibility=exposed,near=1,los=1,gear=1,hook=1 --hook --detour 0.3 --categories 0.3 --category-gear \
    --height --gap --planner-gear --planner-safe-ground --planner-body --loadouts $TRAIN \
    --loadout-weights tsunami:5,none:6,claws:2,claws_tsunami:2,hook:5,hook_tsunami:5 \
    --init-from navigate_v6 --port 5687 > $OUT/$RUN.log 2>&1 || { log "$RUN failed"; exit 1; }
log "hook: evaluations"
ev() {  # run tag args...
    local r=$1 tag=$2; shift 2
    "$PY" -m navigate.evaluate --run $r --tag $tag --planner-body --port 5784 "$@" >> $OUT/${r}_hook.log 2>&1 || log "$r $tag failed"
}
hook_of() { "$PY" -c "from navigate.env import hook_suffix; print(hook_suffix('$1'))"; }
for l in hook hook_tsunami topaz_hook sapphire_tsunami; do
    for m in $RUN navigate_v6; do
        ev $m hk_k_$l --worlds eval_01 eval_02 gym_02 gym_06 --loadout $l --set $(hook_of $l)
        ev $m hk_gear_$l --loadout $l --per-band 32
    done
done
# regressions against navigate_v6's tags (scorecard A, a few of B and C)
ev $RUN pb_big --per-band 128
ev $RUN pb_bignone --loadout none --per-band 128
ev $RUN pb_bend --set _bend
for l in tsunami sandstorm bundle; do ev $RUN pb_gear_$l --loadout $l --per-band 32; done
gap_of() { "$PY" -c "from navigate.env import LOADOUT_ROWS as R; r = R['$1']; print(f\"_j{r['jump_tiles']}g{r['air_gap_tiles']}\")"; }
for l in tsunami wings rocket carpet spectre; do ev $RUN pb_g_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set $(gap_of $l); done
ev $RUN pb_c_claws --worlds eval_01 eval_02 gym_02 --loadout claws --set _c6g5
log "done hook"
