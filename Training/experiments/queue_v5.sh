#!/usr/bin/env bash
# Oct 29 night: navigate_v5 candidate = navigate_v4's setup (12 natural worlds, 16 bots, category quota 0.3, detours 0.3,
# 30M steps, seed 1) + equipment experiment 4's additions (14 training loadouts with 0-3 extra jumps, gear=1, height and
# gap sets, the planner with each loadout's gap and safe fall and safe ground, the gym_01 chasm world as a 13th world).
# Category episodes wear a random training loadout jumping at least 13 tiles (--category-gear), not always the Tsunami.
# train_07-12 first get reach data for jumps 21, 28 and 58 (they had none: training would stop with a KeyError).
# Then the scorecard, v5 and v4 interleaved per set so both have the same sets if the night runs out, all on the new
# planner: A = v4's promotion sets (1,024 set with Tsunami x3 and without gear x2, bending routes x3, categories,
# templates, hand-made tests), also for gear4_10m; B = equipment (main sets per loadout, height, gap, gym crossings,
# chasm test). Run from the Training folder.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
TRAIN="none,tsunami,cloud,sandstorm,fart,balloon,cloud_balloon,hermes,tsunami_hermes,balloon_hermes,cloud_fart,sandstorm_cloud,tsunami_fart_cloud,balloon_tsunami_sandstorm_cloud"
WORLDS="train_01 train_02 train_03 train_04 train_05 train_06 train_07 train_08 train_09 train_10 train_11 train_12 gym_01"
PG="--planner-gear --planner-safe-ground"
RUN=navigate_v5cand

if ! grep -q '"58"' scenarios/train_12_reach.json 2>/dev/null; then
log "v5: reach data for train_07-12"
python -m navigate.reach_sets --worlds train_07 train_08 train_09 train_10 train_11 train_12 --planner-safe-ground \
    > $OUT/reach_sets_07_12.log 2>&1 || { log "reach sets failed"; exit 1; }
fi
log "v5: start $RUN"
python -m navigate.train --run $RUN --worlds $WORLDS --bots 16 --seed 1 --steps 30000000 --bf16 --overlap --micro-batch 2048 \
    --target-kl 0.03 --recurrent --obs grid=fovea,visibility=exposed,near=1,los=1,gear=1 --detour 0.3 --categories 0.3 \
    --category-gear --height --gap $PG --loadouts $TRAIN --port 5687 > $OUT/$RUN.log 2>&1 || { log "$RUN failed"; exit 1; }
log "v5: training done, scorecard A"

ev() {  # run tag log args...
    local r=$1 tag=$2 lg=$3; shift 3
    python -m navigate.evaluate --run $r --tag $tag $PG --port 5784 "$@" >> $OUT/${r}_${lg}.log 2>&1 || log "$r $tag failed"
}
for r in $RUN navigate_v4 gear4_10m; do
    for k in "" _r2 _r3; do ev $r sc_big$k scA --per-band 128; done
    for k in "" _r2; do ev $r sc_bignone$k scA --loadout none --per-band 128; done
    for k in "" _r2 _r3; do ev $r sc_bend$k scA --set _bend; done
    ev $r sc_cat scA --set _cat
    ev $r sc_tmpl scA --set _tmpl
    python -m navigate.handmade --run $r --repeats 8 --port 5789 --tag sc $PG >> $OUT/${r}_scA.log 2>&1 || log "$r handmade failed"
done
log "v5: scorecard B"
gap_of() { python -c "from navigate.env import LOADOUT_ROWS as R; r = R['$1']; print(f\"_j{r['jump_tiles']}g{r['air_gap_tiles']}\")"; }
for r in $RUN navigate_v4; do
    for l in tsunami none sandstorm bundle frogleg; do ev $r gearpg_$l scB --loadout $l --per-band 32; done
    for pair in blizzard:14 fart:16 cloud_balloon:19 sandstorm:20 blizzard_balloon:25 sandstorm_balloon_hermes:36 bundle:59; do
        ev $r hpg_${pair%%:*} scB --loadout ${pair%%:*} --set _h${pair##*:}
    done
    for l in tsunami sandstorm tsunami_hermes balloon_hermes blizzard frogleg bundle sandstorm_balloon_hermes blizzard_balloon; do
        ev $r g_$l scB --worlds eval_01 eval_02 gym_02 --loadout $l --set $(gap_of $l)
    done
    ev $r gymx_tsunami scB --worlds gym_02 --loadout tsunami --set _x
    ev $r gymx_none scB --worlds gym_02 --loadout none --set _x_j6
    python -m navigate.chasm --run $r $PG --tag pg --repeats 4 \
        --loadouts none tsunami hermes sandstorm tsunami_hermes blizzard frogleg bundle sandstorm_balloon_hermes > $OUT/${r}_chasm.log 2>&1 || log "$r chasm failed"
done
log "done v5"
