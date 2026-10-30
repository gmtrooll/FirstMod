#!/usr/bin/env bash
# Oct 30: does practice on single walls teach climbing in natural terrain? navigate_v6 solves 95% of gym_02's climb
# routes but only 46% of the natural ones (no better than navigate_v5); the natural failures stop at the foot of a single
# wall (docs/Navigate Progress.md, "why climbing in natural terrain fails"). gym_03 = a climbing gym (navigate.climb_gym:
# single walls 8-60 high and shafts 2-6 wide). v6cg_10m = navigate_v6 continued 10M steps with gym_03 as a 14th world,
# otherwise navigate_v6's setup, the climbing loadouts' weight raised from 2 to 6 (review: at 2 single-wall climbs would
# be about 0.2-0.4% of the episodes). gym_04 (seed 5401) is a held-out climbing gym. Evaluated with navigate_v6 on the climb sets regenerated with the corrected wall rule
# (natural worlds and gym_02 apart), plus the 1,024 set with and without gear as a regression check. No control run (a
# 10M continuation alone moved navigate_v5 by +0.2 points, Oct 30): a gain must be large to count. Run from Training.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
PY=${PY:-/c/Python312/python}
"$PY" -c "import gymnasium, torch" || { log "climbgym: $PY lacks gymnasium or torch"; exit 1; }
TRAIN="none,tsunami,cloud,sandstorm,fart,balloon,cloud_balloon,hermes,tsunami_hermes,balloon_hermes,cloud_fart,sandstorm_cloud,tsunami_fart_cloud,balloon_tsunami_sandstorm_cloud,rocket,wings,carpet,tsunami_rocket,horseshoe,aglet_anklet,tabi,claws,claws_tsunami"
W=gym_03

log "climbgym: build $W and its sets"
"$PY" -m navigate.climb_gym --world $W --seed 5301 > $OUT/climbgym_build.log 2>&1 || { log "climbgym build failed"; exit 1; }
PYTHONPATH=../tools "$PY" -m terraria_mcp.scenarios --worlds $W --seeds 5301 --per-layer 400 > $OUT/climbgym_sets.log 2>&1 || { log "climbgym main set failed"; exit 1; }
PYTHONPATH=../tools "$PY" -m terraria_mcp.scenarios --worlds $W --seeds 5301 --per-layer 400 --max-jump 6 --suffix _j6 >> $OUT/climbgym_sets.log 2>&1 || { log "climbgym j6 set failed"; exit 1; }
"$PY" -m navigate.reach_sets --worlds $W --planner-safe-ground >> $OUT/climbgym_sets.log 2>&1 || { log "climbgym reach failed"; exit 1; }
"$PY" -m navigate.height_sets --worlds $W --jumps 16 18 19 20 21 25 28 30 36 58 >> $OUT/climbgym_sets.log 2>&1 || { log "climbgym height failed"; exit 1; }
"$PY" -m navigate.gap_sets --worlds $W --loadouts ${TRAIN//,/ } --candidates 150 --planner-safe-ground >> $OUT/climbgym_sets.log 2>&1 || { log "climbgym gap failed"; exit 1; }
"$PY" -m navigate.climb_sets --worlds $W --loadouts claws claws_tsunami --candidates 300 --planner-safe-ground >> $OUT/climbgym_sets.log 2>&1 || { log "climbgym climb failed"; exit 1; }
# every loadout needs rows in every band (ScenarioSource.next picks from the band's pool), or training stops mid-run
"$PY" -c "
from navigate.env import loadout_scenarios, BANDS
T = '$TRAIN'.split(',')
total = 0
for l in T:
    rows = loadout_scenarios('$W', l, height=True, gap=True)
    total += len(rows)
    empty = [b for b in BANDS if not any(s['band'] == b for s in rows)]
    assert not empty, f'$W {l}: no rows in bands {empty}'
print('$W rows per training run:', total)" >> $OUT/climbgym_sets.log 2>&1 || { log "climbgym sets incomplete (see climbgym_sets.log)"; exit 1; }
# a held-out climbing gym, to tell "never learned single walls" from "learned them, no transfer to natural terrain"
"$PY" -m navigate.climb_gym --world gym_04 --seed 5401 >> $OUT/climbgym_build.log 2>&1 || { log "climbgym gym_04 build failed"; exit 1; }
"$PY" -m navigate.climb_sets --worlds gym_04 --loadouts claws claws_tsunami --candidates 300 --seed 11500 --planner-safe-ground >> $OUT/climbgym_sets.log 2>&1 || { log "climbgym gym_04 climb sets failed"; exit 1; }

log "climbgym: start v6cg_10m"
"$PY" -m navigate.train --run v6cg_10m --worlds train_01 train_02 train_03 train_04 train_05 train_06 train_07 train_08 train_09 \
    train_10 train_11 train_12 gym_01 $W --bots 16 --seed 2 --steps 10000000 --bf16 --overlap --micro-batch 2048 --target-kl 0.03 \
    --recurrent --obs grid=fovea,visibility=exposed,near=1,los=1,gear=1 --detour 0.3 --categories 0.3 --category-gear --height --gap \
    --planner-gear --planner-safe-ground --planner-body --loadouts $TRAIN --loadout-weights tsunami:5,none:6,claws:6,claws_tsunami:6 \
    --init-from navigate_v6 --port 5687 > $OUT/v6cg_10m.log 2>&1 || { log "v6cg_10m failed"; exit 1; }
log "climbgym: evaluations"
ev() {  # run tag args...
    local r=$1 tag=$2; shift 2
    "$PY" -m navigate.evaluate --run $r --tag $tag --planner-body --port 5784 "$@" >> $OUT/${r}_cg.log 2>&1 || log "$r $tag failed"
}
for l in claws tiger claws_tsunami tiger_cloud; do
    s=$("$PY" -c "from navigate.env import LOADOUT_ROWS as R; r = R['$l']; print(f\"_c{r['jump_tiles']}g{r['air_gap_tiles']}\")")
    for m in v6cg_10m navigate_v6; do ev $m cg_c_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set $s; done
done
for pair in claws:_c6g5 claws_tsunami:_c13g9; do
    for m in v6cg_10m navigate_v6; do ev $m cg4_c_${pair%%:*} --worlds gym_04 --loadout ${pair%%:*} --set ${pair##*:}; done
done
ev navigate_v6 cg_c_claws_30M --worlds eval_01 eval_02 gym_02 --loadout claws --set _c6g5 --checkpoint model_30M.pt   # steps alone
for m in v6cg_10m navigate_v6; do ev $m cg_gear_claws --loadout claws --per-band 32; done
ev v6cg_10m pb_big --per-band 128
ev v6cg_10m pb_bignone --loadout none --per-band 128
log "done climbgym"
