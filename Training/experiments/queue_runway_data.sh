#!/usr/bin/env bash
# Oct 31: gym_07, a training gym of long run-ups into wide chasms (navigate.gym --runup 30 90 --width 30 80). Review of
# hook_special_20m: it takes off near the start of the chasm test's 65-tile run-up and flies the carpet there, so the
# carpet's flight time (about 92 tiles of reach) runs out over chasms of 28 and wider (success 1.0 -> 0.12-0.56); in
# gym_01 (run-ups 6-72, chasms 3-40) a carpet never has to save its flight time. Here run-up + chasm is usually over 92.
# The sets every training loadout needs, as queue_hooks_data.sh made for gym_05: main and _j6 sets, the crossings (which
# write the gap sets), reach, height, climb and hook sets. Run from Training with TML_TRAIN_SAVE_DIR set; bridge ports
# 7960-7965.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
PY=${PY:-/c/Python312/python}
TRAIN="none,tsunami,cloud,sandstorm,fart,balloon,cloud_balloon,hermes,tsunami_hermes,balloon_hermes,cloud_fart,sandstorm_cloud,tsunami_fart_cloud,balloon_tsunami_sandstorm_cloud,rocket,wings,carpet,tsunami_rocket,horseshoe,aglet_anklet,tabi,claws,claws_tsunami,hook,hook_tsunami"
W=gym_07
S=5701
log "runway data: build $W"
"$PY" -m navigate.gym --world $W --seed $S --runup 30 90 --width 30 80 --port 7960 > $OUT/runway_build.log 2>&1 || { log "runway build failed"; exit 1; }
PYTHONPATH=../tools "$PY" -m terraria_mcp.scenarios --worlds $W --seeds $S --per-layer 400 > $OUT/runway_sets.log 2>&1 || { log "runway main set failed"; exit 1; }
PYTHONPATH=../tools "$PY" -m terraria_mcp.scenarios --worlds $W --seeds $S --per-layer 400 --max-jump 6 --suffix _j6 >> $OUT/runway_sets.log 2>&1 || { log "runway j6 set failed"; exit 1; }
"$PY" -m navigate.gym --world $W --seed $S --crossings --planner-safe-ground --port 7961 >> $OUT/runway_sets.log 2>&1 || { log "runway crossings failed"; exit 1; }
"$PY" -m navigate.reach_sets --port 7962 --worlds $W --planner-safe-ground >> $OUT/runway_sets.log 2>&1 || { log "runway reach failed"; exit 1; }
"$PY" -m navigate.height_sets --port 7963 --worlds $W --jumps 16 18 19 20 21 25 28 30 36 58 >> $OUT/runway_sets.log 2>&1 || { log "runway height failed"; exit 1; }
"$PY" -m navigate.climb_sets --port 7964 --worlds $W --loadouts claws claws_tsunami --candidates 300 --planner-safe-ground >> $OUT/runway_sets.log 2>&1 || log "runway climb sets failed"
"$PY" -m navigate.hook_sets --port 7965 --worlds $W --loadouts hook hook_tsunami --candidates 150 --planner-safe-ground >> $OUT/runway_sets.log 2>&1 || log "runway hook sets failed"
"$PY" -c "
from navigate.env import loadout_scenarios
for l in '$TRAIN'.split(','):
    rows = loadout_scenarios('$W', l, height=True, gap=True)
    assert rows, f'$W {l}: no rows'
print('sets complete')" >> $OUT/runway_sets.log 2>&1 || { log "runway sets incomplete (see runway_sets.log)"; exit 1; }
log "done runway data"
