#!/usr/bin/env bash
# Nov 3: the from-scratch seeds of docs/Oracle Plan.md (v3, final): the frozen Navigate's recipe (its config.json via
# navigate.recipe, init_from removed) trained from scratch, 40M steps, 3 seeds with the route waypoints and 3 without
# (waypoint=0,near=0,los=0; hook, gear, water and the GRU kept). Seeds 21-23, the arms interleaved (a pair at a time).
# Pre-registration: results/training/oracle_prereg.md (committed before this queue starts).
# Evaluations: at 10M and 20M a targeted set (the 1,024 main set: bands and layers incl. 60-120 and cavern; bend; gear
# sets none, tsunami, wings, hook); at 40M the full air2 scorecard (as queue_air2.sh) plus the targeted set.
# PAUSE: while results/training/PAUSE exists, the queue waits before its next training run or evaluation (the user can
# hold it during the day without killing anything; a run already going finishes its current piece).
# Every run under the hang guard (experiments/guard.sh). Ports: learner 5694, evaluations 5784, chasm 5787.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
PY=${PY:-/c/Python312/python}
source experiments/guard.sh
FROZEN=${FROZEN:?set FROZEN (the frozen Navigate run, e.g. air2_10m or navigate_v7)}
SEEDS=${SEEDS:-21 22 23}
STEPS=40000000
wait_ram() { until [ "$(awk '/MemFree/ {print $2}' /proc/meminfo)" -gt ${1:-2500000} ]; do sleep 30; done; }
pause() { while [ -f $OUT/PAUSE ]; do sleep 60; done; }
WATER_TRAIN="flipper neptune flipper_tsunami water_walking_boots lava_waders"
WATER_TEST="diving_gear frog_flipper neptune_tsunami flipper_potion water_walking_potion obsidian_ww_boots"
AIR_TRAIN="featherfall featherfall_tsunami gravitation"
AIR_TEST="featherfall_hermes featherfall_cloud gravity_globe"
TAGGED="tsunami sandstorm wings rocket carpet horseshoe tabi claws hook frogleg bundle spectre tiger angel hook_carpet"

ev() {  # run checkpoint tag args...; a failed run is retried once
    local r=$1 ck=$2 tag=$3 try; shift 3
    for try in 1 2; do
        pause
        wait_ram
        guarded $OUT/${r}_seed.log "$PY" -m navigate.evaluate --run $r --checkpoint $ck --tag $tag --planner-body --port 5784 "$@" \
            >> $OUT/${r}_seed.log 2>&1 && return 0
        log "$r $tag failed (try $try)"
    done
}
hook_of() { "$PY" -c "from navigate.env import hook_suffix; print(hook_suffix('$1'))"; }
gap_of() { "$PY" -c "from navigate.env import LOADOUT_ROWS as R; r = R['$1']; print(f\"_j{r['jump_tiles']}g{r['air_gap_tiles']}\")"; }
targeted() {  # run checkpoint prefix
    local r=$1 ck=$2 p=$3 l
    ev $r $ck ${p}_big --per-band 128
    ev $r $ck ${p}_bend --set _bend
    for l in none tsunami wings hook; do ev $r $ck ${p}_gear_$l --loadout $l --per-band 32; done
}
full() {  # run: the air2 scorecard on model.pt, tags f_*
    local r=$1 l x try pair
    for l in $AIR_TRAIN $AIR_TEST; do ev $r model.pt f_air_$l --worlds eval_01 eval_02 gym_02 gym_09 --loadout $l --tagged special --per-band 32; done
    for l in $WATER_TRAIN $WATER_TEST; do ev $r model.pt f_w_$l --worlds gym_09 eval_01 eval_02 --loadout $l --tagged special --per-band 32; done
    for x in "" _r2 _r3 _r4; do
        for try in 1 2; do
            pause
            guarded $OUT/${r}_chasm$x.log "$PY" -m navigate.chasm --run $r --planner-gear --planner-safe-ground --planner-body \
                --tag f16$x --repeats 16 --port 5787 --loadouts rocket wings carpet spectre > $OUT/${r}_chasm$x.log 2>&1 && break
            log "$r chasm$x failed (try $try)"
        done
    done
    for l in $TAGGED; do ev $r model.pt f_t_$l --worlds eval_01 eval_02 gym_02 --loadout $l --tagged special --per-band 32; done
    for l in tsunami sandstorm tsunami_hermes balloon_hermes blizzard frogleg bundle sandstorm_balloon_hermes blizzard_balloon \
             rocket spectre wings carpet carpet_cloud tsunami_rocket aglet_anklet; do
        ev $r model.pt f_g_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set $(gap_of $l)
    done
    for l in hook hook_tsunami topaz_hook sapphire_tsunami; do
        ev $r model.pt f_k_${l}_q --worlds eval_01 eval_02 gym_02 gym_06 --loadout $l --set $(hook_of $l)
    done
    for l in tsunami none sandstorm bundle frogleg rocket wings carpet tsunami_rocket horseshoe aglet_anklet tabi claws claws_tsunami \
             spectre carpet_cloud tiger tiger_cloud; do
        ev $r model.pt f_gear_$l --loadout $l --per-band 32
    done
    for pair in blizzard:14 fart:16 cloud_balloon:19 sandstorm:20 blizzard_balloon:25 sandstorm_balloon_hermes:36 bundle:59 \
                wings:18 rocket:30 spectre:30 tsunami_rocket:36; do
        ev $r model.pt f_h_${pair%%:*} --loadout ${pair%%:*} --set _h${pair##*:}
    done
}

[ -f $OUT/oracle_prereg.md ] || { log "seeds: no pre-registration (results/training/oracle_prereg.md)"; exit 1; }
log "seeds: start (recipe of $FROZEN, seeds $SEEDS, 40M each, with and without waypoints)"
for s in $SEEDS; do
    for arm in wp nowp; do
        run=seed${s}_$arm
        [ $arm = nowp ] && change=waypoint=0,near=0,los=0 || change=""
        mapfile -t A < <("$PY" -m navigate.recipe $FROZEN --seed $s --obs-set "$change")
        [ ${#A[@]} -gt 10 ] || { log "seeds: recipe of $FROZEN failed"; exit 1; }
        if [ -f $OUT/$run/model_40M.pt ] || [ -f $OUT/$run/.trained ]; then
            log "seeds: $run already trained, skipping training"
        else
            pause
            wait_ram 6000000
            log "seeds: train $run"
            guarded_train $run $STEPS "" "${A[@]}" --port 5694 || { log "$run failed"; continue; }
            touch $OUT/$run/.trained
        fi
        for c in 10 20; do
            [ -f $OUT/$run/model_${c}M.pt ] && targeted $run model_${c}M.pt c$c || log "seeds: $run has no model_${c}M.pt"
        done
        targeted $run model.pt c40
        full $run
        log "seeds: $run evaluated"
    done
done
log "done seeds"
