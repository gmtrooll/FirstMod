#!/usr/bin/env bash
# Oct 31: the rest of the scorecard (A, B, C as queue_v6.sh) for the hook run, after queue_hook.sh (which made pb_big,
# pb_bignone, pb_bend and a few B/C tags; those repeats are skipped here). navigate_v6 has every pb_* tag. Run from
# Training with the same TML_TRAIN_SAVE_DIR as queue_hook.sh.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
PY=${PY:-/c/Python312/python}
RUN=${RUN:-hook_20m}
r=$RUN
log "hook scorecard: A"
ev() {  # run tag args...
    local r=$1 tag=$2; shift 2
    "$PY" -m navigate.evaluate --run $r --tag $tag --planner-body --port 5784 "$@" >> $OUT/${r}_pb.log 2>&1 || log "$r $tag failed"
}
r=$RUN
for k in _r2 _r3; do ev $r pb_big$k --per-band 128; done
ev $r pb_bignone_r2 --loadout none --per-band 128
for k in _r2 _r3; do ev $r pb_bend$k --set _bend; done
ev $r pb_cat --set _cat
ev $r pb_tmpl --set _tmpl
"$PY" -m navigate.handmade --run $r --repeats 8 --port 5789 --tag pb --planner-body >> $OUT/${r}_pb.log 2>&1 || log "$r handmade failed"

log "hook scorecard: B"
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

log "hook scorecard: C"
NEW="rocket wings carpet tsunami_rocket horseshoe aglet_anklet tabi claws claws_tsunami spectre carpet_cloud tiger tiger_cloud"
for l in $NEW; do for m in $RUN; do ev $m pb_gear_$l --loadout $l --per-band 32; done; done
for pair in wings:18 rocket:30 spectre:30 tsunami_rocket:36; do
    for m in $RUN; do ev $m pb_h_${pair%%:*} --loadout ${pair%%:*} --set _h${pair##*:}; done
done
for l in rocket spectre wings carpet carpet_cloud tsunami_rocket aglet_anklet; do
    for m in $RUN; do ev $m pb_g_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set $(gap_of $l); done
done
for l in claws tiger claws_tsunami tiger_cloud; do
    for m in $RUN; do ev $m pb_c_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set $(climb_of $l); done
done
for m in $RUN; do
    "$PY" -m navigate.chasm --run $m --planner-gear --planner-safe-ground --planner-body --tag pb_new --repeats 4 \
        --loadouts rocket wings carpet claws tiger spectre carpet_cloud > $OUT/${m}_chasm_pb_new.log 2>&1 || log "$m chasm (new) failed"
done
log "done hook scorecard"
