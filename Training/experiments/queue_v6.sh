#!/usr/bin/env bash
# Oct 30: navigate_v6 candidate, from scratch = navigate_v5's setup (13 worlds, 16 bots, gear=1, height, gap and category
# sets with category gear, detours, the planner per loadout with safe ground) + -plannerbody + the next equipment:
# rocket boots, Fledgling Wings, Flying Carpet, Tsunami + rockets, Lucky Horseshoe, Aglet + Anklet, Tabi, Climbing Claws,
# Claws + Tsunami (23 training loadouts; held out: Spectre Boots, Carpet + Cloud, Tiger Climbing Gear, Tiger + Cloud and
# the earlier five). Climbing loadouts plan wall jumps and slides (wall rule) and train on climb sets. Weights: the
# Tsunami 5 and no gear 6 (category episodes ignore the weights, so with 4 and 4 they got about 12% and 10%: review,
# Oct 30), the two climbing loadouts 2 (their climb sets are only 6-21% of their routes), the others 1. No dead-end bit (Oct 30: no gain over two seeds). 40M steps, seed 1.
# Scorecard: A and B as queue_deadend.sh (navigate_v5 has them with -plannerbody, tags pb_*); C = the new equipment,
# for both models. Run from the Training folder.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
PY=${PY:-/c/Python312/python}
"$PY" -c "import gymnasium, torch" || { log "v6: $PY lacks gymnasium or torch"; exit 1; }
TRAIN="none,tsunami,cloud,sandstorm,fart,balloon,cloud_balloon,hermes,tsunami_hermes,balloon_hermes,cloud_fart,sandstorm_cloud,tsunami_fart_cloud,balloon_tsunami_sandstorm_cloud,rocket,wings,carpet,tsunami_rocket,horseshoe,aglet_anklet,tabi,claws,claws_tsunami"
WORLDS="train_01 train_02 train_03 train_04 train_05 train_06 train_07 train_08 train_09 train_10 train_11 train_12 gym_01"
RUN=navigate_v6cand

log "v6: start $RUN"
"$PY" -m navigate.train --run $RUN --worlds $WORLDS --bots 16 --seed 1 --steps 40000000 --bf16 --overlap --micro-batch 2048 \
    --target-kl 0.03 --recurrent --obs grid=fovea,visibility=exposed,near=1,los=1,gear=1 --detour 0.3 --categories 0.3 \
    --category-gear --height --gap --planner-gear --planner-safe-ground --planner-body --loadouts $TRAIN \
    --loadout-weights tsunami:5,none:6,claws:2,claws_tsunami:2 --port 5687 > $OUT/$RUN.log 2>&1 || { log "$RUN failed"; exit 1; }
log "v6: training done, scorecard A"

ev() {  # run tag args...
    local r=$1 tag=$2; shift 2
    "$PY" -m navigate.evaluate --run $r --tag $tag --planner-body --port 5784 "$@" >> $OUT/${r}_pb.log 2>&1 || log "$r $tag failed"
}
r=$RUN
ev $r pb_bignone --loadout none --per-band 128 --record
for k in "" _r2 _r3; do ev $r pb_big$k --per-band 128; done
ev $r pb_bignone_r2 --loadout none --per-band 128
for k in "" _r2 _r3; do ev $r pb_bend$k --set _bend; done
ev $r pb_cat --set _cat
ev $r pb_tmpl --set _tmpl
"$PY" -m navigate.handmade --run $r --repeats 8 --port 5789 --tag pb --planner-body >> $OUT/${r}_pb.log 2>&1 || log "$r handmade failed"

log "v6: scorecard B"
gap_of() { "$PY" -c "from navigate.env import LOADOUT_ROWS as R; r = R['$1']; print(f\"_j{r['jump_tiles']}g{r['air_gap_tiles']}\")"; }
climb_of() { "$PY" -c "from navigate.env import LOADOUT_ROWS as R; r = R['$1']; print(f\"_c{r['jump_tiles']}g{r['air_gap_tiles']}\")"; }
for l in tsunami none sandstorm bundle frogleg; do ev $r pb_gear_$l --loadout $l --per-band 32; done
for pair in blizzard:14 fart:16 cloud_balloon:19 sandstorm:20 blizzard_balloon:25 sandstorm_balloon_hermes:36 bundle:59; do
    ev $r pb_h_${pair%%:*} --loadout ${pair%%:*} --set _h${pair##*:}
done
for l in tsunami sandstorm tsunami_hermes balloon_hermes blizzard frogleg bundle sandstorm_balloon_hermes blizzard_balloon; do
    ev $r pb_g_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set $(gap_of $l)
done
ev $r pb_gymx_tsunami --worlds gym_02 --loadout tsunami --set _x
ev $r pb_gymx_none --worlds gym_02 --loadout none --set _x_j6
"$PY" -m navigate.chasm --run $r --planner-gear --planner-safe-ground --planner-body --tag pb --repeats 4 \
    --loadouts none tsunami hermes sandstorm tsunami_hermes blizzard frogleg bundle sandstorm_balloon_hermes > $OUT/${r}_chasm_pb.log 2>&1 || log "$r chasm failed"

log "v6: scorecard C (new equipment), $RUN and navigate_v5"
NEW="rocket wings carpet tsunami_rocket horseshoe aglet_anklet tabi claws claws_tsunami spectre carpet_cloud tiger tiger_cloud"
for l in $NEW; do for m in $RUN navigate_v5; do ev $m pb_gear_$l --loadout $l --per-band 32; done; done
for pair in wings:18 rocket:30 spectre:30 tsunami_rocket:36; do
    for m in $RUN navigate_v5; do ev $m pb_h_${pair%%:*} --loadout ${pair%%:*} --set _h${pair##*:}; done
done
for l in rocket spectre wings carpet carpet_cloud tsunami_rocket aglet_anklet; do
    for m in $RUN navigate_v5; do ev $m pb_g_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set $(gap_of $l); done
done
for l in claws tiger claws_tsunami tiger_cloud; do
    for m in $RUN navigate_v5; do ev $m pb_c_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set $(climb_of $l); done
done
for m in $RUN navigate_v5; do
    "$PY" -m navigate.chasm --run $m --planner-gear --planner-safe-ground --planner-body --tag pb_new --repeats 4 \
        --loadouts rocket wings carpet claws tiger spectre carpet_cloud > $OUT/${m}_chasm_pb_new.log 2>&1 || log "$m chasm (new) failed"
done
log "done v6"
