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
# night window (controller plan review L4-2): the day stays free for the user and for in-game controller tests. A
# training run (~4 h) starts only from 20:00 to 05:59, so it ends by ~10:00; an evaluation (minutes) only from 20:00
# to 08:59. NIGHT=0 turns the window off.
night() {  # last-start hour (exclusive)
    local until=$1 h
    [ "${NIGHT:-1}" = 0 ] && return 0
    while :; do
        h=$((10#$(date +%H)))
        { [ $h -ge 20 ] || [ $h -lt $until ]; } && return 0
        sleep 300
    done
}
# the build every reference result came from (queue_air2.sh's pin): checked before each training run and each arm's
# evaluations (E2 C# work goes on meanwhile and must build elsewhere)
BUILD="C:/Users/User/Documents/My Games/Terraria/tModLoader-Train/Mods/FirstMod_Sp.tmod"
PIN=2026-11-02.09:39
pinned() { [ "$(date -r "$BUILD" +%Y-%m-%d.%H:%M)" = "$PIN" ] || { log "seeds: the build changed ($BUILD is not $PIN): stopping"; exit 1; }; }
# the servers' install, fixed (review Q3-2: they use TML_TRAIN_SAVE_DIR, the pin checks this one)
export TML_TRAIN_SAVE_DIR="C:/Users/User/Documents/My Games/Terraria/tModLoader-Train"
# every launch waits until the night window, no PAUSE and enough RAM hold at the same moment (review Q3-3), then checks
# the pin right before it (review Q3-1: an arm's evaluations can span two evenings, and a daytime build into this install
# must not change them unnoticed)
ready() {  # last-start hour, RAM kB
    local said=0
    while :; do
        local h=$((10#$(date +%H))) ok=1
        [ "${NIGHT:-1}" != 0 ] && ! { [ $h -ge 20 ] || [ $h -lt $1 ]; } && ok=0
        [ -f $OUT/PAUSE ] && ok=0
        [ "$(awk '/MemFree/ {print $2}' /proc/meminfo)" -gt $2 ] || ok=0
        [ $ok = 1 ] && break
        [ $said = 0 ] && { log "seeds: waiting (night window from 20:00, PAUSE or RAM)"; said=1; }
        sleep 60
    done
    pinned
}
WATER_TRAIN="flipper neptune flipper_tsunami water_walking_boots lava_waders"
WATER_TEST="diving_gear frog_flipper neptune_tsunami flipper_potion water_walking_potion obsidian_ww_boots"
AIR_TRAIN="featherfall featherfall_tsunami gravitation"
AIR_TEST="featherfall_hermes featherfall_cloud gravity_globe"
TAGGED="tsunami sandstorm wings rocket carpet horseshoe tabi claws hook frogleg bundle spectre tiger angel hook_carpet"

ev() {  # run checkpoint tag args...; a failed run is retried once; a tag with results already is skipped (reruns)
    local r=$1 ck=$2 tag=$3 try; shift 3
    [ -f $OUT/$r/eval_$tag.json ] && return 0
    for try in 1 2; do
        ready 9 2500000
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
        [ -f $OUT/$r/chasm_f16$x.json ] && continue
        for try in 1 2; do
            ready 9 2500000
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

grep -q "Frozen Navigate\*\*: $FROZEN[ ,]" $OUT/oracle_prereg.md || { log "seeds: the pre-registration does not name $FROZEN as the frozen Navigate"; exit 1; }
until grep -q "^[0-9:]* done air2" $OUT/queue.log; do sleep 60; done  # same ports as queue_air2.sh
pinned
log "seeds: start (recipe of $FROZEN, seeds $SEEDS, 40M each, with and without waypoints)"
train_arm() {  # run seed change: train (two attempts) unless already trained; 0 = trained
    local run=$1 s=$2 change=$3 try
    [ -f $OUT/$run/.trained ] && { log "seeds: $run already trained"; return 0; }
    mapfile -t A < <("$PY" -m navigate.recipe $FROZEN --seed $s --obs-set "$change" | tr -d '\r')  # review: CRs from Windows pipes
    [ ${#A[@]} -gt 10 ] || { log "seeds: recipe of $FROZEN failed"; exit 1; }
    for try in 1 2; do
        ready 6 6000000
        log "seeds: train $run (try $try)"
        rm -rf $OUT/$run $OUT/${run}_part*  # a fresh run: no checkpoint of an earlier try is reused
        guarded_train $run $STEPS "" "${A[@]}" --port 5694 && { touch $OUT/$run/.trained; return 0; }
        log "seeds: $run failed (try $try)"
    done
    return 1
}
# seeds as a growing list: a seed whose training fails twice (either arm) is replaced by the next spare (prereg)
read -r -a LIST <<< "$SEEDS"
SPARE=24
i=0
while [ $i -lt ${#LIST[@]} ]; do
    s=${LIST[$i]}
    i=$((i + 1))
    ok=1
    train_arm seed${s}_wp $s "" || ok=0
    [ $ok = 1 ] && { train_arm seed${s}_nowp $s waypoint=0,near=0,los=0 || ok=0; }
    if [ $ok = 0 ]; then
        [ $SPARE -gt 25 ] && { log "seeds: seed $s failed twice and both spares (24, 25) are used: stopping"; exit 1; }
        log "seeds: seed $s failed twice: replaced by seed $SPARE (prereg)"
        LIST+=($SPARE)
        SPARE=$((SPARE + 1))
        continue
    fi
    for run in seed${s}_wp seed${s}_nowp; do
        pinned
        for c in 10 20; do
            [ -f $OUT/$run/model_${c}M.pt ] && targeted $run model_${c}M.pt c$c || log "seeds: $run has no model_${c}M.pt"
        done
        targeted $run model.pt c40
        full $run
        log "seeds: $run evaluated"
    done
done
log "done seeds"
