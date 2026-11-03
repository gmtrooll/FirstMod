#!/usr/bin/env bash
# Nov 2 night: air2_10m = air_10m + 10M steps against its one real weakness, the long carpet chasms.
# air_10m was not promoted (docs/Navigate Progress.md, Nov 2): it passed 18 of 20 bars against navigate_v7 (air +24, water
# +16/+10, tagged +4.2, Tabi +19, hook +4.3, no regression); the carpet chasm passed only on the pooled retest (0.882;
# widths 64/72 0.77/0.70 against navigate_v7's ~0.95; failures: take-off at the start of the 65-tile run-up, or the
# carpet runs out just short of the far rim), and flipper lost the zero-tolerance "none below REF" bar by 3 of 644.
# Recipe: queue_air.sh's, from air_10m, seed 13, carpet weight on the runway gym gym_07 16 (was 8; 4 elsewhere).
# Decision rule (before the results; paired by route on the same build; user, Nov 2: "none below REF" bars get a
# tolerance): promote air2_10m to navigate_v8 if all hold:
#   queue_air.sh's rule, with these changes:
#   - "none of them below REF" (trained air, trained water) -> none more than 3 points below REF;
#   - the 5 trained water loadouts: 4 runs each (air_w_<l>, _r2.._r4), pooled per loadout and overall;
#   - chasm: 4 runs (air16, _r2.._r4), carpet widths 28-72 pooled >= 0.85 with no width below 0.5 (pooled per width),
#     wings 20 + 24 pooled >= 0.6 (the single-run gate is gone: one run spans 0.83-0.92 for the same model).
# If air2_10m fails, navigate_v7 stays; air_10m is not promoted (it passes this rule, but the tolerance is not applied
# retroactively). Diagnostic, not a bar: air2_10m against air_10m with the same script (air2_vs_air10m.txt), so a
# promoted air2 is also compared with air_10m, and the long carpet widths are reported per width.
# A failed evaluation is retried once with the same arguments (Nov 2: 2 evaluations failed silently under load).
# REF results: navigate_v7's from Nov 2 (queue_air_evals.sh and queue_air_retest.sh: the same tags, sets and build,
# FirstMod_Sp.tmod in tModLoader-Train built 09:39); the setup check stops if the build changed.
# Ports: learner 5694, evaluations 5784, chasm 5787. Every run is under the hang guard (experiments/guard.sh).
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
PY=${PY:-/c/Python312/python}
source experiments/guard.sh
RUN=air2_10m REF=navigate_v7 INIT=${INIT:-air_10m}  # deviation 1 (power cut Nov 3 03:42): INIT and STEPS to resume
BUILD="C:/Users/User/Documents/My Games/Terraria/tModLoader-Train/Mods/FirstMod_Sp.tmod"
wait_ram() { until [ "$(awk '/MemFree/ {print $2}' /proc/meminfo)" -gt ${1:-2500000} ]; do sleep 30; done; }
TRAIN="none,tsunami,cloud,sandstorm,fart,balloon,cloud_balloon,hermes,tsunami_hermes,balloon_hermes,cloud_fart,sandstorm_cloud,tsunami_fart_cloud,balloon_tsunami_sandstorm_cloud,rocket,wings,carpet,tsunami_rocket,horseshoe,aglet_anklet,tabi,claws,claws_tsunami,hook,hook_tsunami"
WATER_TRAIN="flipper neptune flipper_tsunami water_walking_boots lava_waders"
WATER_TEST="diving_gear frog_flipper neptune_tsunami flipper_potion water_walking_potion obsidian_ww_boots"
AIR_TRAIN="featherfall featherfall_tsunami gravitation"
AIR_TEST="featherfall_hermes featherfall_cloud gravity_globe"
TAGGED="tsunami sandstorm wings rocket carpet horseshoe tabi claws hook frogleg bundle spectre tiger angel hook_carpet"
WW="gym_08=$(for l in $WATER_TRAIN; do printf '%s:12,' $l; done)"
WG="$(for l in $WATER_TRAIN; do printf '%s:0.2,' $l; done)"

# setup check: the build the REF results came from
[ "$(date -r "$BUILD" +%Y-%m-%d.%H:%M)" = "2026-11-02.09:39" ] || { log "air2: the build changed since the REF results (see $BUILD)"; exit 1; }
log "air2: start $RUN (from $INIT, judged against $REF)"
wait_ram 6000000  # 15 training servers fill the 16 GB
guarded_train $RUN ${STEPS:-10000000} $INIT --worlds train_01 train_02 train_03 train_04 train_05 train_06 train_07 train_08 train_09 \
    train_10 gym_08 gym_01 gym_05 gym_07 gym_07 --bots 16 --seed 13 --bf16 --overlap --micro-batch 2048 --target-kl 0.03 \
    --recurrent --obs grid=fovea,visibility=exposed,near=1,los=1,gear=1,hook=1,water=1 --hook --special 0.3 --special-world gym_07:0.9 gym_08:0.6 \
    --detour 0.3 --categories 0.3 --category-gear --tags --planner-gear --planner-safe-ground --planner-body \
    --loadouts $TRAIN,${WATER_TRAIN// /,},${AIR_TRAIN// /,} \
    --loadout-weights tsunami:5,none:6,claws:2,claws_tsunami:2,hook:6,hook_tsunami:6,wings:6,rocket:2,carpet:4,tabi:4,horseshoe:2,${WG%,},featherfall:3,featherfall_tsunami:2,gravitation:3 \
    --world-weights "${WW%,}" gym_07=carpet:16 --port 5694 || { log "$RUN failed"; exit 1; }

log "air2: evaluations"
ev() {  # tag args...; a failed run is retried once
    local tag=$1 try; shift
    for try in 1 2; do
        wait_ram
        guarded $OUT/${RUN}_air.log "$PY" -m navigate.evaluate --run $RUN --tag $tag --planner-body --port 5784 "$@" >> $OUT/${RUN}_air.log 2>&1 \
            && return 0
        log "$RUN $tag failed (try $try)"
    done
}
chasm() {  # tag suffix; a failed run is retried once
    local r=$1 try
    for try in 1 2; do
        guarded $OUT/${RUN}_chasm_air$r.log "$PY" -m navigate.chasm --run $RUN --planner-gear --planner-safe-ground --planner-body \
            --tag air16$r --repeats 16 --port 5787 --loadouts rocket wings carpet spectre > $OUT/${RUN}_chasm_air$r.log 2>&1 && return 0
        log "$RUN chasm$r failed (try $try)"
    done
}
hook_of() { "$PY" -c "from navigate.env import hook_suffix; print(hook_suffix('$1'))"; }
gap_of() { "$PY" -c "from navigate.env import LOADOUT_ROWS as R; r = R['$1']; print(f\"_j{r['jump_tiles']}g{r['air_gap_tiles']}\")"; }
for r in "" _r2 _r3 _r4; do chasm "$r"; done
for l in $AIR_TRAIN $AIR_TEST; do ev air_$l --worlds eval_01 eval_02 gym_02 gym_09 --loadout $l --tagged special --per-band 32; done
for l in $WATER_TRAIN; do
    for r in "" _r2 _r3 _r4; do ev air_w_$l$r --worlds gym_09 eval_01 eval_02 --loadout $l --tagged special --per-band 32; done
done
for l in $WATER_TEST; do ev air_w_$l --worlds gym_09 eval_01 eval_02 --loadout $l --tagged special --per-band 32; done
ev air_w_base --worlds gym_09 --loadout none --tagged all --per-band 64
for l in $TAGGED; do ev air_t_$l --worlds eval_01 eval_02 gym_02 --loadout $l --tagged special --per-band 32; done
for r in 2 3 4; do ev air_t_horseshoe_r$r --worlds eval_01 eval_02 gym_02 --loadout horseshoe --tagged special --per-band 32; done
ev air_big --per-band 128
ev air_bignone --loadout none --per-band 128
ev air_bend --set _bend
for l in tsunami sandstorm tsunami_hermes balloon_hermes blizzard frogleg bundle sandstorm_balloon_hermes blizzard_balloon \
         rocket spectre wings carpet carpet_cloud tsunami_rocket aglet_anklet; do
    ev air_g_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set $(gap_of $l)
done
for l in hook hook_tsunami topaz_hook sapphire_tsunami; do
    ev air_k_${l}_q --worlds eval_01 eval_02 gym_02 gym_06 --loadout $l --set $(hook_of $l)
done
for l in tsunami none sandstorm bundle frogleg rocket wings carpet tsunami_rocket horseshoe aglet_anklet tabi claws claws_tsunami \
         spectre carpet_cloud tiger tiger_cloud; do
    ev air_gear_$l --loadout $l --per-band 32
done
for pair in blizzard:14 fart:16 cloud_balloon:19 sandstorm:20 blizzard_balloon:25 sandstorm_balloon_hermes:36 bundle:59 \
            wings:18 rocket:30 spectre:30 tsunami_rocket:36; do
    ev air_h_${pair%%:*} --loadout ${pair%%:*} --set _h${pair##*:}
done
"$PY" experiments/decide_air2.py > $OUT/air2_decision.txt 2>&1
"$PY" experiments/decide_air2.py $RUN air_10m > $OUT/air2_vs_air10m.txt 2>&1  # diagnostic, not a bar
log "done air2: $(tail -1 $OUT/air2_decision.txt)"
