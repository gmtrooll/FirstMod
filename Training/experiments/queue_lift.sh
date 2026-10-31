#!/usr/bin/env bash
# Oct 31: does a planner route that climbs before a wide crossing teach rising flight? navigate_v6 crosses no chasm 20 or
# wider with wings: it rises 2-6 tiles (a scripted flight 17) and glides into the far wall, and the planner's route over
# a chasm was a flat line at take-off height (docs/Navigate Progress.md, "wings fail on wide chasms"). -plannerlift: for
# loadouts with lift_tiles (wings 9, rocket boots 15, Tsunami + rocket 18, Spectre 15) an anchor's air gap grows from 5 at
# its ground to the full gap at lift_tiles above it, or wherever a ceiling stops the climb lower. On gym_02 the flight
# gap routes get 15-29% longer (they climb first); on natural worlds 0-4 of 20-99 gap routes per set are lost and few change.
# v7l_10m = v6cg_10m's command (navigate_v6 + 10M steps, gym_03, seed 2) plus --planner-lift, so v6cg_10m is its control.
# Each model is evaluated with its own planner (run_planner_args). Decision rule (fixed before the results, review):
# keep the rule if wings or rocket boots win at least 10% on gym_02 chasms 20+ wide and the chasm test, from about 0;
# drop it if pb_big, pb_bignone, the Tsunami gap set or claws climbing drop more than 1 point. One seed per arm.
# Run from Training.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
PY=${PY:-/c/Python312/python}
"$PY" -c "import gymnasium, torch" || { log "lift: $PY lacks gymnasium or torch"; exit 1; }
# the installed build must contain -plannerlift (an unknown launch flag is ignored silently)
STAGED=$("$PY" -c "import sys; sys.path.insert(0, '../tools'); from terraria_mcp import config; print(config.BUILD_OUTPUT)")
[ "$STAGED" -nt ../Common/Systems/PathDistanceField.cs ] || { log "lift: the staged build is older than PathDistanceField.cs"; exit 1; }
TRAIN="none,tsunami,cloud,sandstorm,fart,balloon,cloud_balloon,hermes,tsunami_hermes,balloon_hermes,cloud_fart,sandstorm_cloud,tsunami_fart_cloud,balloon_tsunami_sandstorm_cloud,rocket,wings,carpet,tsunami_rocket,horseshoe,aglet_anklet,tabi,claws,claws_tsunami"
RUN=v7l_10m
CTRL=v6cg_10m

log "lift: start $RUN"
"$PY" -m navigate.train --run $RUN --worlds train_01 train_02 train_03 train_04 train_05 train_06 train_07 train_08 train_09 \
    train_10 train_11 train_12 gym_01 gym_03 --bots 16 --seed 2 --steps 10000000 --bf16 --overlap --micro-batch 2048 --target-kl 0.03 \
    --recurrent --obs grid=fovea,visibility=exposed,near=1,los=1,gear=1 --detour 0.3 --categories 0.3 --category-gear --height --gap \
    --planner-gear --planner-safe-ground --planner-body --planner-lift --loadouts $TRAIN --loadout-weights tsunami:5,none:6,claws:6,claws_tsunami:6 \
    --init-from navigate_v6 --port 5687 > $OUT/$RUN.log 2>&1 || { log "$RUN failed"; exit 1; }
log "lift: evaluations"
ev() {  # run tag args...
    local r=$1 tag=$2; shift 2
    "$PY" -m navigate.evaluate --run $r --tag $tag --planner-body --port 5784 "$@" >> $OUT/${r}_lift.log 2>&1 || log "$r $tag failed"
}
gap_of() { "$PY" -c "from navigate.env import LOADOUT_ROWS as R; r = R['$1']; print(f\"_j{r['jump_tiles']}g{r['air_gap_tiles']}\")"; }
# the flight loadouts the rule changes (spectre held out), then carpet (flat flight, unchanged rule)
for l in wings rocket tsunami_rocket spectre carpet; do
    for m in $RUN $CTRL; do ev $m pb_g_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set $(gap_of $l); done
done
for pair in wings:18 rocket:30 spectre:30 tsunami_rocket:36; do
    for m in $RUN $CTRL; do ev $m pb_h_${pair%%:*} --loadout ${pair%%:*} --set _h${pair##*:}; done
done
for l in wings rocket spectre; do for m in $RUN $CTRL; do ev $m pb_gear_$l --loadout $l --per-band 32; done; done
for m in $RUN $CTRL; do
    "$PY" -m navigate.chasm --run $m --planner-gear --planner-safe-ground --planner-body --tag pb_new --repeats 4 \
        --loadouts rocket wings carpet spectre > $OUT/${m}_chasm_lift.log 2>&1 || log "$m chasm failed"
done
# regressions: everyday sets ($CTRL has pb_big and pb_bignone), the Tsunami gap set, climbing
ev $RUN pb_big --per-band 128
ev $RUN pb_bignone --loadout none --per-band 128
# the control with lift routes but no lift training: waypoints alone vs training on them
ev $CTRL lift_g_wings --worlds eval_01 eval_02 gym_02 --loadout wings --set $(gap_of wings) --planner-lift
for m in $RUN $CTRL; do ev $m pb_g_tsunami --worlds eval_01 eval_02 gym_02 --loadout tsunami --set $(gap_of tsunami); done
ev $RUN cg_c_claws --worlds eval_01 eval_02 gym_02 --loadout claws --set _c6g5
log "done lift"
