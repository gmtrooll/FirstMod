#!/usr/bin/env bash
# Nov 2: air_10m failed queue_air.sh's carpet chasm gate (carpet 28-72 0.83 against 0.85; widths 64 and 72 0.62 and 0.56),
# so it is not promotable and navigate_v7 stays. These are queue_air.sh's evaluations anyway, as a diagnostic only (no
# decision): which of the other bars air_10m would pass, to choose the next recipe. Same tags, sets and build as the
# queue (its chasm results for air_10m are kept), under the hang guard (experiments/guard.sh).
# Ports: evaluations 5784, chasm 5787.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
PY=${PY:-/c/Python312/python}
source experiments/guard.sh
RUN=air_10m REF=navigate_v7
WATER_TRAIN="flipper neptune flipper_tsunami water_walking_boots lava_waders"
WATER_TEST="diving_gear frog_flipper neptune_tsunami flipper_potion water_walking_potion obsidian_ww_boots"
AIR_TRAIN="featherfall featherfall_tsunami gravitation"
AIR_TEST="featherfall_hermes featherfall_cloud gravity_globe"
TAGGED="tsunami sandstorm wings rocket carpet horseshoe tabi claws hook frogleg bundle spectre tiger angel hook_carpet"
wait_ram() { until [ "$(awk '/MemFree/ {print $2}' /proc/meminfo)" -gt ${1:-2500000} ]; do sleep 30; done; }
ev() {  # run tag args...
    local r=$1 tag=$2; shift 2
    wait_ram
    guarded $OUT/${r}_air.log "$PY" -m navigate.evaluate --run $r --tag $tag --planner-body --port 5784 "$@" >> $OUT/${r}_air.log 2>&1 \
        || log "$r $tag failed"
}
hook_of() { "$PY" -c "from navigate.env import hook_suffix; print(hook_suffix('$1'))"; }
gap_of() { "$PY" -c "from navigate.env import LOADOUT_ROWS as R; r = R['$1']; print(f\"_j{r['jump_tiles']}g{r['air_gap_tiles']}\")"; }
log "air evals (diagnostic, air_10m not promotable): start"
for m in $RUN $REF; do
    for l in $AIR_TRAIN $AIR_TEST; do ev $m air_$l --worlds eval_01 eval_02 gym_02 gym_09 --loadout $l --tagged special --per-band 32; done
    for l in $WATER_TRAIN $WATER_TEST; do ev $m air_w_$l --worlds gym_09 eval_01 eval_02 --loadout $l --tagged special --per-band 32; done
    ev $m air_w_base --worlds gym_09 --loadout none --tagged all --per-band 64
    [ $m = $RUN ] || guarded $OUT/${m}_chasm_air.log "$PY" -m navigate.chasm --run $m --planner-gear --planner-safe-ground --planner-body \
        --tag air16 --repeats 16 --port 5787 --loadouts rocket wings carpet spectre > $OUT/${m}_chasm_air.log 2>&1 || log "$m chasm failed"
    for l in $TAGGED; do ev $m air_t_$l --worlds eval_01 eval_02 gym_02 --loadout $l --tagged special --per-band 32; done
    for r in 2 3 4; do ev $m air_t_horseshoe_r$r --worlds eval_01 eval_02 gym_02 --loadout horseshoe --tagged special --per-band 32; done
    ev $m air_big --per-band 128
    ev $m air_bignone --loadout none --per-band 128
    ev $m air_bend --set _bend
    for l in tsunami sandstorm tsunami_hermes balloon_hermes blizzard frogleg bundle sandstorm_balloon_hermes blizzard_balloon \
             rocket spectre wings carpet carpet_cloud tsunami_rocket aglet_anklet; do
        ev $m air_g_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set $(gap_of $l)
    done
    for l in hook hook_tsunami topaz_hook sapphire_tsunami; do
        ev $m air_k_${l}_q --worlds eval_01 eval_02 gym_02 gym_06 --loadout $l --set $(hook_of $l)
    done
    for l in tsunami none sandstorm bundle frogleg rocket wings carpet tsunami_rocket horseshoe aglet_anklet tabi claws claws_tsunami \
             spectre carpet_cloud tiger tiger_cloud; do
        ev $m air_gear_$l --loadout $l --per-band 32
    done
    for pair in blizzard:14 fart:16 cloud_balloon:19 sandstorm:20 blizzard_balloon:25 sandstorm_balloon_hermes:36 bundle:59 \
                wings:18 rocket:30 spectre:30 tsunami_rocket:36; do
        ev $m air_h_${pair%%:*} --loadout ${pair%%:*} --set _h${pair##*:}
    done
done
log "done air evals (diagnostic)"
