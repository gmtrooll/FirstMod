#!/usr/bin/env bash
# Nov 1: ability tags (step 1 of the Nov 1 plan: docs/Navigate Progress.md). Until now each loadout trained on the main
# routes its jump reaches plus its own gap/climb/hook sets, so a route in another loadout's set was never used by a
# loadout that can also do it, no route needed a fall over 25 tiles (every set was planned with 25: the Lucky
# Horseshoe and wings' fall protection had nothing to learn), and Tabi's planner gap was no gear's 5 (measured without
# dashing: navigate.dash_measure gives 31.9 tiles of reach with a dash, so gap 16 in Training/loadouts.json).
# 1. data: fall sets (navigate.fall_sets: routes that need a fall over 25 tiles, jumps 6 and 13) in the natural worlds,
#    Tabi's dash gap sets (gap_sets --pairs 6:16) in the natural worlds and gyms;
# 2. route tags (navigate.route_tags) for the training and evaluation worlds: every route x every planner ability,
#    plus base columns (each jump with the old 5-tile gap and 25-tile fall); several servers at once;
# 3. tags_10m: navigate_v7 + 10M steps with --tags (each loadout trains on every route of the world's sets its ability
#    routes; its special routes are those its base cannot route, now also fall routes and other loadouts' sets), seed 10,
#    otherwise navigate_v7's recipe (queue_v8.sh) with Tabi weight 4 and horseshoe 2 (at weight 1 of 55 Tabi would get
#    about 700 dash attempts in 10M steps);
# 4. evaluations of tags_10m and navigate_v7 on this build (main, tModLoader-Train), one at a time.
# Decision rule (before the results; paired on the same build): promote tags_10m to navigate_v8 if all hold:
#   tagged special sets (eval_01, eval_02, gym_02; --tagged special --per-band 32), paired by route:
#     Tabi (dash routes) >= navigate_v7's + 15 or >= 50% (one loadout gaining 30 would carry a pooled mean);
#     horseshoe (fall routes) >= navigate_v7's (falling needs little skill: navigate_v7 may already win them);
#     the other 13 TAGGED loadouts pooled (episode-weighted) >= navigate_v7's - 1;
#   mean of the 16 gap sets within 2 of navigate_v7 (their special share changed);
#   1,024 Tsunami, 1,024 no gear and bend sets each within 1.5 of navigate_v7;
#   mean of the 18 gear sets within 2, mean of the 11 height sets within 3 of navigate_v7;
#   hook routes: mean of the four _q sets within 2 of navigate_v7;
#   wings gym_02 gap set >= navigate_v7's - 5, carpet natural gap set >= navigate_v7's - 3 (in the 16 gap sets);
#   chasm (16 repeats): carpet widths 28-72 pooled >= 0.85 with no width below 0.5, wings 20 + 24 pooled >= 0.6.
# Otherwise navigate_v7 stays. There is no control (navigate_v7 + 10M steps on the old sets): a pass promotes the model,
# but its gains on the old sets cannot be credited to the tags alone. Run from Training with the default save dir (tModLoader-Train, built from main).
# Ports: data 7898-7899, tags 7973-7977, learner 5692, evaluations 5784, chasm 5787.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
PY=${PY:-/c/Python312/python}
RUN=${RUN:-tags_10m}
REF=navigate_v7
wait_ram() { until [ "$(awk '/MemFree/ {print $2}' /proc/meminfo)" -gt ${1:-2500000} ]; do sleep 30; done; }
NATURAL="train_01 train_02 train_03 train_04 train_05 train_06 train_07 train_08 train_09 train_10 train_11 eval_01 eval_02"
GYMS="gym_01 gym_05 gym_07 gym_02"
TRAIN="none,tsunami,cloud,sandstorm,fart,balloon,cloud_balloon,hermes,tsunami_hermes,balloon_hermes,cloud_fart,sandstorm_cloud,tsunami_fart_cloud,balloon_tsunami_sandstorm_cloud,rocket,wings,carpet,tsunami_rocket,horseshoe,aglet_anklet,tabi,claws,claws_tsunami,hook,hook_tsunami"
# tagged special sets: training loadouts with each kind of special route, and held-out ones
TAGGED="tsunami sandstorm wings rocket carpet horseshoe tabi claws hook frogleg bundle spectre tiger angel hook_carpet"

log "tags: data"
wait_ram
"$PY" -m navigate.fall_sets --worlds $NATURAL --jumps 6 13 --port 7899 > $OUT/tags_data.log 2>&1 || { log "tags: fall sets failed"; exit 1; }
"$PY" -m navigate.gap_sets --worlds $NATURAL $GYMS --pairs 6:16 --planner-safe-ground --port 7898 >> $OUT/tags_data.log 2>&1 \
    || { log "tags: dash gap sets failed"; exit 1; }

log "tags: route tags"
i=0
for g in "train_01 train_02 train_03 gym_02" "train_04 train_05 train_06 gym_01" "train_07 train_08 train_09 gym_05" \
         "train_10 train_11 eval_01 gym_07" "eval_02"; do
    wait_ram 3000000
    "$PY" -m navigate.route_tags --worlds $g --port $((7973 + i)) > $OUT/tags_route_tags_$i.log 2>&1 || log "tags: route tags $g failed" &
    i=$((i + 1))
    sleep 90  # the server takes its memory while it starts
done
wait
"$PY" -c "
from navigate.env import tagged_scenarios
bad = []
for w in '$NATURAL $GYMS'.split():
    for l in '$TRAIN'.split(',') + '$TAGGED'.split():
        rows = tagged_scenarios(w, l)
        if not rows and not w.startswith('eval') and w != 'gym_02': bad.append(f'{w} {l}')
    print(w, {l: (len(r := tagged_scenarios(w, l)), sum(s['special'] for s in r)) for l in ('none', 'tsunami', 'horseshoe', 'tabi', 'wings', 'hook')})
assert not bad, f'training worlds without routes: {bad}'
" >> $OUT/tags_data.log 2>&1 || { log "tags: tags incomplete (see tags_data.log)"; exit 1; }

# smoke test: a tagged evaluation (episodes end through the same code training uses)
"$PY" -m navigate.evaluate --run $REF --tag tg_smoke --worlds eval_01 --loadout horseshoe --tagged special --per-band 1 --planner-body \
    --port 5784 >> $OUT/tags_data.log 2>&1 || { log "tags: tagged evaluation smoke test failed (see tags_data.log)"; exit 1; }

log "tags: start $RUN (from $REF)"
wait_ram 6000000  # 15 training servers fill the 16 GB; heavy apps must be closed
"$PY" -m navigate.train --run $RUN --worlds train_01 train_02 train_03 train_04 train_05 train_06 train_07 train_08 train_09 \
    train_10 train_11 gym_01 gym_05 gym_07 gym_07 --bots 16 --seed 10 --steps 10000000 --bf16 --overlap --micro-batch 2048 --target-kl 0.03 \
    --recurrent --obs grid=fovea,visibility=exposed,near=1,los=1,gear=1,hook=1 --hook --special 0.3 --special-world gym_07:0.9 \
    --detour 0.3 --categories 0.3 --category-gear --tags --planner-gear --planner-safe-ground --planner-body --loadouts $TRAIN \
    --loadout-weights tsunami:5,none:6,claws:2,claws_tsunami:2,hook:6,hook_tsunami:6,wings:6,rocket:2,carpet:4,tabi:4,horseshoe:2 \
    --init-from $REF --port 5692 > $OUT/$RUN.log 2>&1 || { log "$RUN failed"; exit 1; }

log "tags: evaluations"
ev() {  # run tag args...
    local r=$1 tag=$2; shift 2
    wait_ram
    "$PY" -m navigate.evaluate --run $r --tag $tag --planner-body --port 5784 "$@" >> $OUT/${r}_tags.log 2>&1 || log "$r $tag failed"
}
hook_of() { "$PY" -c "from navigate.env import hook_suffix; print(hook_suffix('$1'))"; }
gap_of() { "$PY" -c "from navigate.env import LOADOUT_ROWS as R; r = R['$1']; print(f\"_j{r['jump_tiles']}g{r['air_gap_tiles']}\")"; }
for m in $RUN $REF; do
    "$PY" -m navigate.chasm --run $m --planner-gear --planner-safe-ground --planner-body --tag tg16 --repeats 16 --port 5787 \
        --loadouts rocket wings carpet spectre > $OUT/${m}_chasm_tags.log 2>&1 || log "$m chasm failed"
    for l in $TAGGED; do ev $m tg_$l --worlds eval_01 eval_02 gym_02 --loadout $l --tagged special --per-band 32; done
    ev $m tg_big --per-band 128
    ev $m tg_bignone --loadout none --per-band 128
    ev $m tg_bend --set _bend
    for l in tsunami sandstorm tsunami_hermes balloon_hermes blizzard frogleg bundle sandstorm_balloon_hermes blizzard_balloon \
             rocket spectre wings carpet carpet_cloud tsunami_rocket aglet_anklet; do
        ev $m tg_g_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set $(gap_of $l)
    done
    for l in hook hook_tsunami topaz_hook sapphire_tsunami; do
        ev $m tg_k_${l}_q --worlds eval_01 eval_02 gym_02 gym_06 --loadout $l --set $(hook_of $l)
    done
    for l in tsunami none sandstorm bundle frogleg rocket wings carpet tsunami_rocket horseshoe aglet_anklet tabi claws claws_tsunami \
             spectre carpet_cloud tiger tiger_cloud; do
        ev $m tg_gear_$l --loadout $l --per-band 32
    done
    for pair in blizzard:14 fart:16 cloud_balloon:19 sandstorm:20 blizzard_balloon:25 sandstorm_balloon_hermes:36 bundle:59 \
                wings:18 rocket:30 spectre:30 tsunami_rocket:36; do
        ev $m tg_h_${pair%%:*} --loadout ${pair%%:*} --set _h${pair##*:}
    done
done
log "done tags"
