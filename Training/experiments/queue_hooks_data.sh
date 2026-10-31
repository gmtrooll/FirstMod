#!/usr/bin/env bash
# Grappling hook data (Oct 31): the hook gyms (navigate.hook_gym: roofed chasms, cliffs, shafts; gym_05 training, gym_06
# held out) with the sets every training loadout needs, and the hook sets (routes only hook edges plan) on every world.
# Run from Training, after the build has the hook code and navigate.hook_measure agrees with the planner.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
PY=${PY:-/c/Python312/python}
"$PY" -c "import gymnasium, torch" || { log "hooks data: $PY lacks gymnasium or torch"; exit 1; }
TRAIN="none,tsunami,cloud,sandstorm,fart,balloon,cloud_balloon,hermes,tsunami_hermes,balloon_hermes,cloud_fart,sandstorm_cloud,tsunami_fart_cloud,balloon_tsunami_sandstorm_cloud,rocket,wings,carpet,tsunami_rocket,horseshoe,aglet_anklet,tabi,claws,claws_tsunami,hook,hook_tsunami"
NATURAL="train_01 train_02 train_03 train_04 train_05 train_06 train_07 train_08 train_09 train_10 train_11 train_12"
W=gym_05

log "hooks data: build $W and gym_06"
"$PY" -m navigate.hook_gym --world $W --seed 5501 --port 7950 > $OUT/hookgym_build.log 2>&1 || { log "hook gym build failed"; exit 1; }
"$PY" -m navigate.hook_gym --world gym_06 --seed 5601 --port 7950 >> $OUT/hookgym_build.log 2>&1 || { log "hook gym_06 build failed"; exit 1; }
PYTHONPATH=../tools "$PY" -m terraria_mcp.scenarios --worlds $W --seeds 5501 --per-layer 400 > $OUT/hookgym_sets.log 2>&1 || { log "hook gym main set failed"; exit 1; }
PYTHONPATH=../tools "$PY" -m terraria_mcp.scenarios --worlds $W --seeds 5501 --per-layer 400 --max-jump 6 --suffix _j6 >> $OUT/hookgym_sets.log 2>&1 || { log "hook gym j6 set failed"; exit 1; }
"$PY" -m navigate.reach_sets --port 7951 --worlds $W --planner-safe-ground >> $OUT/hookgym_sets.log 2>&1 || { log "hook gym reach failed"; exit 1; }
"$PY" -m navigate.height_sets --port 7952 --worlds $W --jumps 16 18 19 20 21 25 28 30 36 58 >> $OUT/hookgym_sets.log 2>&1 || { log "hook gym height failed"; exit 1; }
"$PY" -m navigate.gap_sets --port 7953 --worlds $W --loadouts ${TRAIN//,/ } --candidates 150 --planner-safe-ground >> $OUT/hookgym_sets.log 2>&1 || { log "hook gym gap failed"; exit 1; }
"$PY" -m navigate.climb_sets --port 7954 --worlds $W --loadouts claws claws_tsunami --candidates 300 --planner-safe-ground >> $OUT/hookgym_sets.log 2>&1 || { log "hook gym climb failed"; exit 1; }
log "hooks data: hook sets"
"$PY" -m navigate.hook_sets --port 7955 --worlds $W $NATURAL gym_01 gym_03 --loadouts hook hook_tsunami --candidates 150 --planner-safe-ground >> $OUT/hookgym_sets.log 2>&1 || { log "hook sets (training) failed"; exit 1; }
"$PY" -m navigate.hook_sets --port 7955 --worlds eval_01 eval_02 gym_02 gym_06 --loadouts hook hook_tsunami topaz_hook sapphire_tsunami --candidates 150 --seed 13500 --planner-safe-ground >> $OUT/hookgym_sets.log 2>&1 || { log "hook sets (evaluation) failed"; exit 1; }
# every loadout needs rows in some band of every world (ScenarioSource.next falls back to the nearest band with rows)
"$PY" -c "
from navigate.env import loadout_scenarios, BANDS
for w in ['$W'] + '$NATURAL'.split():
    for l in '$TRAIN'.split(','):
        rows = loadout_scenarios(w, l, height=True, gap=True)
        assert rows, f'{w} {l}: no rows'
print('sets complete')" >> $OUT/hookgym_sets.log 2>&1 || { log "hook sets incomplete (see hookgym_sets.log)"; exit 1; }
log "done hooks data"
