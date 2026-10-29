#!/usr/bin/env bash
# Oct 29 night: does telling the bot where the dead ends are help? 34-70% of navigate_v5's failures are drops into a
# place from which its route field has no route to the target (docs/Navigate Progress.md, Oct 29).
#   v5de_10m = navigate_v5 continued 10M steps with the dead-end bit in the grid (-obs deadend=1, a 39th fine channel that
#              starts with zero weights), episodes ended after 25 decisions in a dead end (--dead-end 25), and the squeeze
#              fix (--planner-body).
#   v5pb_10m = the same continuation with only --planner-body: the control for "10M more steps".
# Same seed, same setup otherwise (navigate_v5's: 13 worlds, 16 bots, 14 loadouts, gear=1, height, gap, categories with
# category gear, detours, planner per loadout with safe ground). Then the three models on the same scenarios, all with
# -plannerbody (tags pb_*), set by set so they share every set if the night runs out; the first no-gear run of each is
# recorded (failures_*.jsonl) for the dead-end share. Last, height and gap sets for the next equipment (rocket boots
# 30/17, wings 18/15, carpet 6/51, Tsunami + rockets 36/21, carpet + Cloud 11/51, Aglet + Anklet 6/6; gear_measure
# --extra). Run from the Training folder.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
# The training Python, not whatever "python" a calling shell resolves to (a session with tools/.venv active has no
# gymnasium or torch: the run would stop within seconds). Override with PY=... if it lives elsewhere.
PY=${PY:-/c/Python312/python}
"$PY" -c "import gymnasium, torch" || { log "deadend: $PY lacks gymnasium or torch"; exit 1; }
TRAIN="none,tsunami,cloud,sandstorm,fart,balloon,cloud_balloon,hermes,tsunami_hermes,balloon_hermes,cloud_fart,sandstorm_cloud,tsunami_fart_cloud,balloon_tsunami_sandstorm_cloud"
WORLDS="train_01 train_02 train_03 train_04 train_05 train_06 train_07 train_08 train_09 train_10 train_11 train_12 gym_01"
OBS=grid=fovea,visibility=exposed,near=1,los=1,gear=1
COMMON="--worlds $WORLDS --bots 16 --seed 4 --steps 10000000 --bf16 --overlap --micro-batch 2048 --target-kl 0.03 --recurrent \
    --detour 0.3 --categories 0.3 --category-gear --height --gap --planner-gear --planner-safe-ground --planner-body \
    --init-from navigate_v5 --loadouts $TRAIN --port 5687"

log "deadend: start v5de_10m"
"$PY" -m navigate.train --run v5de_10m --obs $OBS,deadend=1 --dead-end 25 $COMMON > $OUT/v5de_10m.log 2>&1 || { log "v5de_10m failed"; exit 1; }
log "deadend: start v5pb_10m"
"$PY" -m navigate.train --run v5pb_10m --obs $OBS $COMMON > $OUT/v5pb_10m.log 2>&1 || { log "v5pb_10m failed"; exit 1; }
log "deadend: training done, scorecard A"

RUNS="v5de_10m v5pb_10m navigate_v5"
ev() {  # run tag args...
    local r=$1 tag=$2; shift 2
    "$PY" -m navigate.evaluate --run $r --tag $tag --planner-body --port 5784 "$@" >> $OUT/${r}_pb.log 2>&1 || log "$r $tag failed"
}
for r in $RUNS; do ev $r pb_bignone --loadout none --per-band 128 --record; done
for k in "" _r2 _r3; do for r in $RUNS; do ev $r pb_big$k --per-band 128; done; done
for r in $RUNS; do ev $r pb_bignone_r2 --loadout none --per-band 128; done
for k in "" _r2 _r3; do for r in $RUNS; do ev $r pb_bend$k --set _bend; done; done
for r in $RUNS; do ev $r pb_cat --set _cat; ev $r pb_tmpl --set _tmpl; done
for r in $RUNS; do
    "$PY" -m navigate.handmade --run $r --repeats 8 --port 5789 --tag pb --planner-body >> $OUT/${r}_pb.log 2>&1 || log "$r handmade failed"
done
log "deadend: scorecard B"
gap_of() { "$PY" -c "from navigate.env import LOADOUT_ROWS as R; r = R['$1']; print(f\"_j{r['jump_tiles']}g{r['air_gap_tiles']}\")"; }
for l in tsunami none sandstorm bundle frogleg; do for r in $RUNS; do ev $r pb_gear_$l --loadout $l --per-band 32; done; done
for pair in blizzard:14 fart:16 cloud_balloon:19 sandstorm:20 blizzard_balloon:25 sandstorm_balloon_hermes:36 bundle:59; do
    for r in $RUNS; do ev $r pb_h_${pair%%:*} --loadout ${pair%%:*} --set _h${pair##*:}; done
done
for l in tsunami sandstorm tsunami_hermes balloon_hermes blizzard frogleg bundle sandstorm_balloon_hermes blizzard_balloon; do
    for r in $RUNS; do ev $r pb_g_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set $(gap_of $l); done
done
for r in $RUNS; do
    ev $r pb_gymx_tsunami --worlds gym_02 --loadout tsunami --set _x
    ev $r pb_gymx_none --worlds gym_02 --loadout none --set _x_j6
    "$PY" -m navigate.chasm --run $r --planner-gear --planner-safe-ground --planner-body --tag pb --repeats 4 \
        --loadouts none tsunami hermes sandstorm tsunami_hermes blizzard frogleg bundle sandstorm_balloon_hermes > $OUT/${r}_chasm_pb.log 2>&1 || log "$r chasm failed"
done
log "deadend: done scorecards; sets for the next equipment"

ALL="train_01 train_02 train_03 train_04 train_05 train_06 train_07 train_08 train_09 train_10 train_11 train_12"
# Jumps 18, 30, 36 (wings, rocket boots, Tsunami + rockets; carpet + Cloud's 11 is below 13, so it needs no height set).
# eval_01/02 keep their existing _h36 sets (the held-out sets of Sandstorm in a Balloon + Hermes): not regenerated.
"$PY" -m navigate.height_sets --worlds $ALL --jumps 18 30 36 --candidates 250 > $OUT/height_sets_next.log 2>&1 || log "height sets (train) failed"
"$PY" -m navigate.height_sets --worlds gym_01 gym_02 --jumps 18 30 36 > $OUT/height_sets_next_gym.log 2>&1 || log "height sets (gym) failed"
"$PY" -m navigate.height_sets --worlds eval_01 eval_02 --jumps 18 30 > $OUT/height_sets_next_eval.log 2>&1 || log "height sets (eval) failed"
"$PY" -m navigate.gap_sets --worlds $ALL gym_01 --pairs 30:17 18:15 6:51 36:21 11:51 6:6 --candidates 150 --planner-safe-ground \
    > $OUT/gap_sets_next.log 2>&1 || log "gap sets (train) failed"
"$PY" -m navigate.gap_sets --worlds eval_01 eval_02 gym_02 --pairs 30:17 18:15 6:51 36:21 11:51 6:6 --candidates 300 --seed 9500 \
    --planner-safe-ground > $OUT/gap_sets_next_eval.log 2>&1 || log "gap sets (eval) failed"
log "deadend: second seed (seed 5) of both arms"
# One seed per arm leaves 1-2 points of noise (review, Oct 29): the same pair again with seed 5, scored on the same sets.
COMMON5="${COMMON/--seed 4/--seed 5}"
"$PY" -m navigate.train --run v5de_10m_s5 --obs $OBS,deadend=1 --dead-end 25 $COMMON5 > $OUT/v5de_10m_s5.log 2>&1 || { log "v5de_10m_s5 failed"; exit 1; }
"$PY" -m navigate.train --run v5pb_10m_s5 --obs $OBS $COMMON5 > $OUT/v5pb_10m_s5.log 2>&1 || { log "v5pb_10m_s5 failed"; exit 1; }
RUNS="v5de_10m_s5 v5pb_10m_s5"
for r in $RUNS; do ev $r pb_bignone --loadout none --per-band 128 --record; done
for k in "" _r2 _r3; do for r in $RUNS; do ev $r pb_big$k --per-band 128; done; done
for r in $RUNS; do ev $r pb_bignone_r2 --loadout none --per-band 128; done
for k in "" _r2 _r3; do for r in $RUNS; do ev $r pb_bend$k --set _bend; done; done
for r in $RUNS; do ev $r pb_cat --set _cat; ev $r pb_tmpl --set _tmpl; done
for r in $RUNS; do
    "$PY" -m navigate.handmade --run $r --repeats 8 --port 5789 --tag pb --planner-body >> $OUT/${r}_pb.log 2>&1 || log "$r handmade failed"
done
for l in tsunami none sandstorm bundle frogleg; do for r in $RUNS; do ev $r pb_gear_$l --loadout $l --per-band 32; done; done
for pair in blizzard:14 fart:16 cloud_balloon:19 sandstorm:20 blizzard_balloon:25 sandstorm_balloon_hermes:36 bundle:59; do
    for r in $RUNS; do ev $r pb_h_${pair%%:*} --loadout ${pair%%:*} --set _h${pair##*:}; done
done
for l in tsunami sandstorm tsunami_hermes balloon_hermes blizzard frogleg bundle sandstorm_balloon_hermes blizzard_balloon; do
    for r in $RUNS; do ev $r pb_g_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set $(gap_of $l); done
done
for r in $RUNS; do
    ev $r pb_gymx_tsunami --worlds gym_02 --loadout tsunami --set _x
    ev $r pb_gymx_none --worlds gym_02 --loadout none --set _x_j6
    "$PY" -m navigate.chasm --run $r --planner-gear --planner-safe-ground --planner-body --tag pb --repeats 4         --loadouts none tsunami hermes sandstorm tsunami_hermes blizzard frogleg bundle sandstorm_balloon_hermes > $OUT/${r}_chasm_pb.log 2>&1 || log "$r chasm failed"
done
log "done deadend"
