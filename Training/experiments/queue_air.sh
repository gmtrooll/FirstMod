#!/usr/bin/env bash
# Nov 2: slow fall and gravity control (steps 3 and 4 of the Nov 1 plan: docs/Navigate Progress.md).
# - Featherfall (potion, a buff): the planner's glide cone (PathDistanceField glideTiles 2: navigate.glide_measure, 2.08 tiles
#   sideways per tile down holding up), and its jump and reach measured by gear_measure --fall with up held (up makes
#   gravity a tenth while rising too: jump 24.1 tiles, reach 78.2: j24 g39, no fall limit; held jump alone: 10.3).
# - Gravity control (Gravitation potion, Gravity Globe): flipping on up presses holds any height at full run speed
#   (navigate.gravity_measure), so it plans as free flight (j130 g999 f999); a fall up onto a roof without flipping back
#   kills, as a fall does. Free flight is an upper bound (the training signal, not a promise): the flips oscillate about
#   +-10 tiles in open air, and long open climbs and drops need braking flips (the policy sees grav_dir and fall_margin).
#   The episode reset now sets gravDir = 1 (review: an episode ending upside down started the next one falling up).
# Loadouts: train featherfall, featherfall_tsunami, gravitation; held out featherfall_hermes, featherfall_cloud,
# gravity_globe (an item, not the potion). Their special routes come from the existing route sets (route tags with the 4
# new columns; base: the jump without the potion, with the 5-tile gap and 25-tile fall).
# Caveats (review): the Gravity Globe runs the same code and observation as the potion, and featherfall_hermes has
# Featherfall's planner column, so only featherfall_cloud is really new among the held-out three; REF has never worn
# these buffs, so the air bars will pass easily and the regression bars decide. --category-gear now also draws the 3 air
# loadouts in category episodes. Start only after queue_water.sh, queue_water_extra.sh and the carpet rerun are done
# (same port and build).
# REF = navigate_v7 (queue_water.sh did not promote water_10m: trained water +9.7 against the +10 bar, carpet chasm 28-72
# 0.69 against 0.85; everything else passed). INIT = water_10m (it has the water skills, Tabi +26, tagged pooled +4.2, hook
# _q +4.9; review: its carpet loss is forgetting during continued training, not fewer carpet episodes).
# 1. air_10m: INIT + 10M steps, seed 12, queue_water.sh's recipe plus the 3 trained loadouts (weights featherfall 3,
#    featherfall_tsunami 2, gravitation 3; their special routes are in every world), and carpet weight 8 on the runway gym
#    gym_07 (--world-weights gym_07=carpet:8; 4 elsewhere) against the carpet chasm loss.
# 2. evaluations: the carpet chasm of air_10m first, as a gate (stop if it fails its bar); then air_10m and REF on this
#    build, one at a time.
# Decision rule (before the results; paired by route on the same build): promote air_10m to navigate_v8 if all hold:
#   air special routes (eval_01, eval_02, gym_02, gym_09; --tagged special --per-band 32), episode-weighted:
#     the 3 trained loadouts pooled >= REF + 10, none of them below REF;
#     the 3 held-out loadouts pooled >= REF + 5;
#   water special routes (queue_water.sh's sets): the 5 trained water loadouts pooled >= REF + 10, none below REF; the 6
#     held-out pooled >= REF + 5; no gear on gym_09 (air_w_base) within 3;
#   the 15 tagged special sets pooled >= REF - 1.5; the horseshoe's over 4 runs pooled >= REF; Tabi >= REF + 15 or >= 50;
#   the 16 gap sets mean within 2; 1,024 Tsunami, 1,024 no gear and bend sets within 1.5; 18 gear sets mean within 2,
#   11 height sets mean within 3; hook _q mean within 2;
#   chasm: carpet widths 28-72 pooled >= 0.85 with no width below 0.5, wings 20 + 24 pooled >= 0.6.
# A pass credits Featherfall + gravity + water + tags + 30M steps from navigate_v7 together. Otherwise REF stays.
# Run from Training with the default save dir (tModLoader-Train, built from main with this branch merged).
# STEPS: the training steps (default 10M; Nov 2: 5361280 to resume from a checkpoint after a hang, INIT=air_10m_part1, its model.pt).
# Ports: learner 5694, evaluations 5784, chasm 5787.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
PY=${PY:-/c/Python312/python}
RUN=${RUN:-air_10m}
REF=${REF:-navigate_v7}
INIT=${INIT:-water_10m}
wait_ram() { until [ "$(awk '/MemFree/ {print $2}' /proc/meminfo)" -gt ${1:-2500000} ]; do sleep 30; done; }
TRAIN="none,tsunami,cloud,sandstorm,fart,balloon,cloud_balloon,hermes,tsunami_hermes,balloon_hermes,cloud_fart,sandstorm_cloud,tsunami_fart_cloud,balloon_tsunami_sandstorm_cloud,rocket,wings,carpet,tsunami_rocket,horseshoe,aglet_anklet,tabi,claws,claws_tsunami,hook,hook_tsunami"
WATER_TRAIN="flipper neptune flipper_tsunami water_walking_boots lava_waders"
WATER_TEST="diving_gear frog_flipper neptune_tsunami flipper_potion water_walking_potion obsidian_ww_boots"
AIR_TRAIN="featherfall featherfall_tsunami gravitation"
AIR_TEST="featherfall_hermes featherfall_cloud gravity_globe"
TAGGED="tsunami sandstorm wings rocket carpet horseshoe tabi claws hook frogleg bundle spectre tiger angel hook_carpet"
WW="gym_08=$(for l in $WATER_TRAIN; do printf '%s:12,' $l; done)"
WG="$(for l in $WATER_TRAIN; do printf '%s:0.2,' $l; done)"

# setup check: every world's tags have the new columns, and the air loadouts have special routes
"$PY" -c "
from navigate.env import tagged_scenarios, route_tags
from navigate.route_tags import columns
need = [n for n in columns() if 'd2' in n or n.startswith('j130')]
assert len(need) == 5, need  # 4 Featherfall columns (Hermes has its own gap) and gravity
for w in 'train_01 train_02 train_03 train_04 train_05 train_06 train_07 train_08 train_09 train_10 gym_01 gym_02 gym_05 gym_07 gym_08 gym_09 eval_01 eval_02'.split():
    missing = [n for n in need if n not in route_tags(w)['dist']]
    assert not missing, (w, missing)
for w in 'train_01 train_05 gym_01 gym_07 gym_08 eval_01 eval_02 gym_02'.split():
    print(w, {l: (len(r := tagged_scenarios(w, l)), sum(s['special'] for s in r)) for l in '$AIR_TRAIN $AIR_TEST none'.split()})
assert sum(s['special'] for s in tagged_scenarios('train_01', 'featherfall')) > 50
assert sum(s['special'] for s in tagged_scenarios('eval_01', 'gravity_globe')) > 50
" > $OUT/air_data.log 2>&1 || { log "air: tags incomplete (see air_data.log)"; exit 1; }
"$PY" -m navigate.evaluate --run $REF --tag air_smoke --worlds eval_01 --loadout featherfall --tagged special --per-band 1 --planner-body \
    --port 5784 >> $OUT/air_data.log 2>&1 || { log "air: smoke test failed (see air_data.log)"; exit 1; }

log "air: start $RUN (from $INIT, judged against $REF)"
wait_ram 6000000  # 15 training servers fill the 16 GB; heavy apps must be closed
"$PY" -m navigate.train --run ${RUN}_smoke --worlds train_01 gym_08 --bots 16 --seed 12 --steps 3072 --recurrent \
    --obs grid=fovea,visibility=exposed,near=1,los=1,gear=1,hook=1,water=1 --hook --tags --planner-gear --planner-safe-ground --planner-body \
    --loadouts $TRAIN,${WATER_TRAIN// /,},${AIR_TRAIN// /,} --world-weights "${WW%,}" gym_07=carpet:8 --init-from $INIT --port 5694 > $OUT/${RUN}_smoke.log 2>&1 \
    || { log "air: training smoke test failed (see ${RUN}_smoke.log)"; exit 1; }
rm -rf $OUT/${RUN}_smoke
"$PY" -m navigate.train --run $RUN --worlds train_01 train_02 train_03 train_04 train_05 train_06 train_07 train_08 train_09 \
    train_10 gym_08 gym_01 gym_05 gym_07 gym_07 --bots 16 --seed 12 --steps ${STEPS:-10000000} --bf16 --overlap --micro-batch 2048 --target-kl 0.03 \
    --recurrent --obs grid=fovea,visibility=exposed,near=1,los=1,gear=1,hook=1,water=1 --hook --special 0.3 --special-world gym_07:0.9 gym_08:0.6 \
    --detour 0.3 --categories 0.3 --category-gear --tags --planner-gear --planner-safe-ground --planner-body \
    --loadouts $TRAIN,${WATER_TRAIN// /,},${AIR_TRAIN// /,} \
    --loadout-weights tsunami:5,none:6,claws:2,claws_tsunami:2,hook:6,hook_tsunami:6,wings:6,rocket:2,carpet:4,tabi:4,horseshoe:2,${WG%,},featherfall:3,featherfall_tsunami:2,gravitation:3 \
    --world-weights "${WW%,}" gym_07=carpet:8 --init-from $INIT --port 5694 > $OUT/$RUN.log 2>&1 || { log "$RUN failed"; exit 1; }

log "air: evaluations"
ev() {  # run tag args...
    local r=$1 tag=$2; shift 2
    wait_ram
    "$PY" -m navigate.evaluate --run $r --tag $tag --planner-body --port 5784 "$@" >> $OUT/${r}_air.log 2>&1 || log "$r $tag failed"
}
hook_of() { "$PY" -c "from navigate.env import hook_suffix; print(hook_suffix('$1'))"; }
gap_of() { "$PY" -c "from navigate.env import LOADOUT_ROWS as R; r = R['$1']; print(f\"_j{r['jump_tiles']}g{r['air_gap_tiles']}\")"; }
# gate: the carpet chasm bar first (the bar water_10m failed)
"$PY" -m navigate.chasm --run $RUN --planner-gear --planner-safe-ground --planner-body --tag air16 --repeats 16 --port 5787 \
    --loadouts rocket wings carpet spectre > $OUT/${RUN}_chasm_air.log 2>&1 || log "$RUN chasm failed"
"$PY" -c "
import json, sys
s = json.load(open('$OUT/$RUN/chasm_air16.json'))['success']
c = [s['carpet'][w]['success'] for w in s['carpet'] if int(w) >= 28]
print('carpet 28-72', round(sum(c) / len(c), 2), 'min', min(c))
sys.exit(0 if sum(c) / len(c) >= 0.85 and min(c) >= 0.5 else 1)
" >> $OUT/air_data.log 2>&1 || { log "air: carpet chasm gate failed (see air_data.log): not promotable, evaluations skipped"; exit 1; }
for m in $RUN $REF; do
    for l in $AIR_TRAIN $AIR_TEST; do ev $m air_$l --worlds eval_01 eval_02 gym_02 gym_09 --loadout $l --tagged special --per-band 32; done
    for l in $WATER_TRAIN $WATER_TEST; do ev $m air_w_$l --worlds gym_09 eval_01 eval_02 --loadout $l --tagged special --per-band 32; done
    ev $m air_w_base --worlds gym_09 --loadout none --tagged all --per-band 64
    [ $m = $RUN ] || "$PY" -m navigate.chasm --run $m --planner-gear --planner-safe-ground --planner-body --tag air16 --repeats 16 \
        --port 5787 --loadouts rocket wings carpet spectre > $OUT/${m}_chasm_air.log 2>&1 || log "$m chasm failed"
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
log "done air"
