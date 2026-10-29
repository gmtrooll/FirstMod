#!/usr/bin/env bash
# Oct 27, equipment experiment 4: sideways reach. A run-up jump carries the player 9.6 tiles without gear and up to 72
# with the Bundle of Balloons (navigate.gear_measure), but the planner gave every loadout the same 5-tile air gap, so
# no route needed the extra reach, and natural pits are shallow enough to climb out of: navigate_v4 and gear3_10m fall
# into 4-8 tile chasms (navigate.chasm). gear4_10m = gear3_10m + the planner with each loadout's measured air gap and
# safe fall (--planner-gear), jumping only from safe ground (--planner-safe-ground), routes that need the reach (--gap:
# <world>_j<J>g<G>, navigate.gap_sets), and the chasm gym gym_01 as a 7th world (navigate.gym, with its crossing sets).
# gear5_10m = gear4_10m + reach and safe fall as gear inputs (gear=2). Evaluated with gear3_10m and gear3_10m_s2 (6
# worlds, old planner) on the new planner: the chasm test, the held-out gym's crossings (gym_02_x, _x_j6), the gap sets
# of the held-out worlds and gym, the height sets, the main sets. Needs the build with -plannergear installed (start it
# by hand after checking the build). Run from the Training folder.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
TRAIN="none,tsunami,cloud,sandstorm,fart,balloon,cloud_balloon,hermes,tsunami_hermes,balloon_hermes,cloud_fart,sandstorm_cloud,tsunami_fart_cloud,balloon_tsunami_sandstorm_cloud"
HELD="blizzard frogleg bundle sandstorm_balloon_hermes blizzard_balloon"
log "reach: gym crossings, reach and gap sets"
python -m navigate.gym --world gym_01 --seed 5101 --crossings --planner-safe-ground > $OUT/gym_crossings.log 2>&1 || log "gym_01 crossings failed"
python -m navigate.gym --world gym_02 --seed 5201 --crossings --planner-safe-ground >> $OUT/gym_crossings.log 2>&1 || log "gym_02 crossings failed"
python -m navigate.reach_sets --worlds gym_01 gym_02 --planner-safe-ground > $OUT/reach_sets_gym.log 2>&1 || log "reach sets (gym) failed"
python -m navigate.gap_sets --worlds train_01 train_02 train_03 train_04 train_05 train_06 --loadouts ${TRAIN//,/ } \
    --candidates 150 --planner-safe-ground > $OUT/gap_sets_train.log 2>&1 || log "gap sets (train) failed"
python -m navigate.gap_sets --worlds eval_01 eval_02 --loadouts ${TRAIN//,/ } $HELD \
    --candidates 300 --seed 9500 --planner-safe-ground > $OUT/gap_sets_eval.log 2>&1 || log "gap sets (eval) failed"
COMMON="--seed 0 --worlds train_01 train_02 train_03 train_04 train_05 train_06 gym_01 --steps 10000000 --bf16 --overlap --micro-batch 2048 --target-kl 0.03 --recurrent --detour 0.3 --height --gap --planner-gear --planner-safe-ground --loadouts $TRAIN"
OBS="grid=fovea,visibility=exposed,near=1,los=1"
log "reach: start gear4_10m"
python -m navigate.train --run gear4_10m --port 5690 --obs $OBS,gear=1 $COMMON > $OUT/gear4_10m.log 2>&1 || log "gear4_10m failed"
log "reach: start gear5_10m"
python -m navigate.train --run gear5_10m --port 5690 --obs $OBS,gear=2 $COMMON > $OUT/gear5_10m.log 2>&1 || log "gear5_10m failed"
log "reach: training done"
gap_of() { python -c "from navigate.env import LOADOUT_ROWS as R; r = R['$1']; print(f\"_j{r['jump_tiles']}g{r['air_gap_tiles']}\")"; }
evals() {  # run
    python -m navigate.chasm --run $1 --planner-gear --planner-safe-ground --tag pg --repeats 4 \
        --loadouts none tsunami hermes sandstorm tsunami_hermes blizzard frogleg bundle sandstorm_balloon_hermes > $OUT/${1}_chasm.log 2>&1
    python -m navigate.evaluate --run $1 --worlds gym_02 --loadout tsunami --set _x --tag gymx_tsunami --planner-gear --planner-safe-ground --port 5784 >> $OUT/${1}_evalgym.log 2>&1
    python -m navigate.evaluate --run $1 --worlds gym_02 --loadout none --set _x_j6 --tag gymx_none --planner-gear --planner-safe-ground --port 5784 >> $OUT/${1}_evalgym.log 2>&1
    for l in tsunami sandstorm tsunami_hermes balloon_hermes blizzard frogleg bundle sandstorm_balloon_hermes blizzard_balloon; do
        python -m navigate.evaluate --run $1 --worlds eval_01 eval_02 gym_02 --loadout $l --set $(gap_of $l) --tag g_$l --planner-gear --planner-safe-ground --port 5784 >> $OUT/${1}_evalgap.log 2>&1
    done
    for pair in blizzard:14 fart:16 cloud_balloon:19 sandstorm:20 blizzard_balloon:25 sandstorm_balloon_hermes:36 bundle:59; do
        python -m navigate.evaluate --run $1 --loadout ${pair%%:*} --set _h${pair##*:} --tag hpg_${pair%%:*} --planner-gear --planner-safe-ground --port 5784 >> $OUT/${1}_evalheight_pg.log 2>&1
    done
    for l in tsunami none sandstorm bundle frogleg; do
        python -m navigate.evaluate --run $1 --loadout $l --per-band 32 --tag gearpg_$l --planner-gear --planner-safe-ground --port 5784 >> $OUT/${1}_evalgear_pg.log 2>&1
    done
}
for r in gear4_10m gear5_10m gear3_10m gear3_10m_s2; do evals $r; done
log "done reach"
