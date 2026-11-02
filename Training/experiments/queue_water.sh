#!/usr/bin/env bash
# Nov 2: water gear (step 2 of the Nov 1 plan: docs/Navigate Progress.md). Until now the planner had no swimming or water
# walking and no loadout wore water gear. The water branch adds them (PathDistanceField swimJumpTiles / waterWalk, measured
# by navigate.water_measure), 11 water loadouts (5 train, 6 held out: diving gear, Frog Flipper, Neptune's Shell + Tsunami,
# the Flipper and Water Walking potions as buffs, Obsidian Water Walking Boots), the observation's water features
# (water=1: swim, merman, lava walk), the water gyms gym_08 (train) and gym_09 (held out; navigate.water_gym: basins of
# water, honey and lava) and route tags with the 6 new ability columns. Natural worlds have few water routes (about 0.5%).
# REF = the best model, navigate_v7 (queue_tags.sh did not promote tags_10m: every bar passed but the horseshoe's fall
# routes, 67.2 against 70.9 pooled over 4 runs). INIT = tags_10m: trained with the tags recipe this queue uses (Tabi dash
# routes +22, hook special routes +10 over navigate_v7), so its horseshoe loss is inside the pooled tagged bar below.
# 1. water_10m: INIT + 10M steps with water=1 (the 3 new inputs grow the encoder, zero-initialised), the water loadouts
#    in training, gym_08 instead of train_11 (15 servers fill the 16 GB), water gear mostly in gym_08 (weight 0.2 each
#    elsewhere, where about 0.5% of routes need it; 12 each in gym_08 by --world-weights, about half its episodes),
#    gym_08's own special share 0.6, seed 11; otherwise REF's recipe (queue_tags.sh). A water loadout's special routes are
#    those its dry ability cannot route (route_tags.base_of), so they need the water gear.
# 2. evaluations of water_10m and REF on this build, one at a time.
# Decision rule (before the results; paired by route on the same build): promote water_10m if all hold:
#   water special routes (gym_09, eval_01, eval_02; --tagged special --per-band 32), episode-weighted:
#     the 5 trained water loadouts pooled >= REF + 10, and none of them below REF;
#     the 6 held-out water loadouts pooled >= REF + 5;
#   no gear on gym_09's crossings that need no gear (ww_base: --tagged all on gym_09 with none) within 3;
#   the regression bars of queue_tags.sh against REF: the other tagged special sets pooled (its 15 TAGGED loadouts)
#     >= REF - 1.5; the 16 gap sets mean within 2; 1,024 Tsunami, 1,024 no gear and bend sets within 1.5; 18 gear sets
#     mean within 2, 11 height sets mean within 3; hook _q mean within 2; chasm: carpet widths 28-72 pooled >= 0.85 with no
#     width below 0.5, wings 20 + 24 pooled >= 0.6.
# Held-out caveat: diving_gear and flipper_potion share the Flipper's planner column and water features, the Obsidian boots
# the boots', the potion Lava Waders'; frog_flipper and neptune_tsunami are new combinations. Otherwise REF stays. Run from Training with the default save dir (tModLoader-Train, built from main with the water merge,
# gym_08 and gym_09 copied in). Ports: learner 5693, evaluations 5784, chasm 5787.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
PY=${PY:-/c/Python312/python}
RUN=${RUN:-water_10m}
REF=${REF:-navigate_v7}
INIT=${INIT:-tags_10m}
wait_ram() { until [ "$(awk '/MemFree/ {print $2}' /proc/meminfo)" -gt ${1:-2500000} ]; do sleep 30; done; }
TRAIN="none,tsunami,cloud,sandstorm,fart,balloon,cloud_balloon,hermes,tsunami_hermes,balloon_hermes,cloud_fart,sandstorm_cloud,tsunami_fart_cloud,balloon_tsunami_sandstorm_cloud,rocket,wings,carpet,tsunami_rocket,horseshoe,aglet_anklet,tabi,claws,claws_tsunami,hook,hook_tsunami"
WATER_TRAIN="flipper neptune flipper_tsunami water_walking_boots lava_waders"
WATER_TEST="diving_gear frog_flipper neptune_tsunami flipper_potion water_walking_potion obsidian_ww_boots"
TAGGED="tsunami sandstorm wings rocket carpet horseshoe tabi claws hook frogleg bundle spectre tiger angel hook_carpet"
WW="gym_08=$(for l in $WATER_TRAIN; do printf '%s:12,' $l; done)"
WG="$(for l in $WATER_TRAIN; do printf '%s:0.2,' $l; done)"

# setup check: every world's tags have the water columns, and the water gyms have water routes
"$PY" -c "
from navigate.env import tagged_scenarios, route_tags
from navigate.route_tags import columns
need = [n for n in columns() if 's' in n[n.index('f'):] or 'w' in n]
for w in 'train_01 train_02 train_03 train_04 train_05 train_06 train_07 train_08 train_09 train_10 gym_01 gym_02 gym_05 gym_07 gym_08 gym_09 eval_01 eval_02'.split():
    missing = [n for n in need if n not in route_tags(w)['dist']]
    assert not missing, (w, missing)
for w in 'train_01 train_05 train_10 gym_01 gym_05 gym_07 gym_08 gym_09 eval_01 eval_02'.split():
    print(w, {l: (len(r := tagged_scenarios(w, l)), sum(s['special'] for s in r)) for l in '$WATER_TRAIN $WATER_TEST none'.split()})
assert sum(s['special'] for s in tagged_scenarios('gym_08', 'flipper')) > 200
assert sum(s['special'] for s in tagged_scenarios('gym_09', 'water_walking_potion')) > 100
" > $OUT/water_data.log 2>&1 || { log "water: tags incomplete (see water_data.log)"; exit 1; }
"$PY" -m navigate.evaluate --run $REF --tag ww_smoke --worlds gym_09 --loadout flipper --tagged special --per-band 1 --planner-body \
    --port 5784 >> $OUT/water_data.log 2>&1 || { log "water: smoke test failed (see water_data.log)"; exit 1; }

log "water: start $RUN (from $INIT, judged against $REF)"
wait_ram 6000000  # 15 training servers fill the 16 GB; heavy apps must be closed
# smoke test of the training command (input growth, --world-weights) on two servers
"$PY" -m navigate.train --run ${RUN}_smoke --worlds train_01 gym_08 --bots 16 --seed 11 --steps 3072 --recurrent \
    --obs grid=fovea,visibility=exposed,near=1,los=1,gear=1,hook=1,water=1 --hook --tags --planner-gear --planner-safe-ground --planner-body \
    --loadouts $TRAIN,${WATER_TRAIN// /,} --world-weights "${WW%,}" --init-from $INIT --port 5693 > $OUT/${RUN}_smoke.log 2>&1 \
    || { log "water: training smoke test failed (see ${RUN}_smoke.log)"; exit 1; }
rm -rf $OUT/${RUN}_smoke
"$PY" -m navigate.train --run $RUN --worlds train_01 train_02 train_03 train_04 train_05 train_06 train_07 train_08 train_09 \
    train_10 gym_08 gym_01 gym_05 gym_07 gym_07 --bots 16 --seed 11 --steps 10000000 --bf16 --overlap --micro-batch 2048 --target-kl 0.03 \
    --recurrent --obs grid=fovea,visibility=exposed,near=1,los=1,gear=1,hook=1,water=1 --hook --special 0.3 --special-world gym_07:0.9 gym_08:0.6 \
    --detour 0.3 --categories 0.3 --category-gear --tags --planner-gear --planner-safe-ground --planner-body \
    --loadouts $TRAIN,${WATER_TRAIN// /,} \
    --loadout-weights tsunami:5,none:6,claws:2,claws_tsunami:2,hook:6,hook_tsunami:6,wings:6,rocket:2,carpet:4,tabi:4,horseshoe:2,${WG%,} \
    --world-weights "${WW%,}" --init-from $INIT --port 5693 > $OUT/$RUN.log 2>&1 || { log "$RUN failed"; exit 1; }

log "water: evaluations"
ev() {  # run tag args...
    local r=$1 tag=$2; shift 2
    wait_ram
    "$PY" -m navigate.evaluate --run $r --tag $tag --planner-body --port 5784 "$@" >> $OUT/${r}_water.log 2>&1 || log "$r $tag failed"
}
hook_of() { "$PY" -c "from navigate.env import hook_suffix; print(hook_suffix('$1'))"; }
gap_of() { "$PY" -c "from navigate.env import LOADOUT_ROWS as R; r = R['$1']; print(f\"_j{r['jump_tiles']}g{r['air_gap_tiles']}\")"; }
for m in $RUN $REF; do
    for l in $WATER_TRAIN $WATER_TEST; do ev $m ww_$l --worlds gym_09 eval_01 eval_02 --loadout $l --tagged special --per-band 32; done
    ev $m ww_base --worlds gym_09 --loadout none --tagged all --per-band 64
    "$PY" -m navigate.chasm --run $m --planner-gear --planner-safe-ground --planner-body --tag ww16 --repeats 16 --port 5787 \
        --loadouts rocket wings carpet spectre > $OUT/${m}_chasm_water.log 2>&1 || log "$m chasm failed"
    for l in $TAGGED; do ev $m ww_t_$l --worlds eval_01 eval_02 gym_02 --loadout $l --tagged special --per-band 32; done
    ev $m ww_big --per-band 128
    ev $m ww_bignone --loadout none --per-band 128
    ev $m ww_bend --set _bend
    for l in tsunami sandstorm tsunami_hermes balloon_hermes blizzard frogleg bundle sandstorm_balloon_hermes blizzard_balloon \
             rocket spectre wings carpet carpet_cloud tsunami_rocket aglet_anklet; do
        ev $m ww_g_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set $(gap_of $l)
    done
    for l in hook hook_tsunami topaz_hook sapphire_tsunami; do
        ev $m ww_k_${l}_q --worlds eval_01 eval_02 gym_02 gym_06 --loadout $l --set $(hook_of $l)
    done
    for l in tsunami none sandstorm bundle frogleg rocket wings carpet tsunami_rocket horseshoe aglet_anklet tabi claws claws_tsunami \
             spectre carpet_cloud tiger tiger_cloud; do
        ev $m ww_gear_$l --loadout $l --per-band 32
    done
    for pair in blizzard:14 fart:16 cloud_balloon:19 sandstorm:20 blizzard_balloon:25 sandstorm_balloon_hermes:36 bundle:59 \
                wings:18 rocket:30 spectre:30 tsunami_rocket:36; do
        ev $m ww_h_${pair%%:*} --loadout ${pair%%:*} --set _h${pair##*:}
    done
done
log "done water"
