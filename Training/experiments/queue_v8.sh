#!/usr/bin/env bash
# Oct 31: navigate_v7 candidate, second try (v7cand failed: carpet chasm 0.25 at 32 and about 0 from 40, wings 0 at 24).
# Why the runway gym did not fix the carpet: crossings start anywhere on either side, so only 85 of gym_07's 580 carpet
# rows punish an early take-off, and v7cand tried them 117 times in 15M steps (scenario_stats). Probe
# (probe_chasm_policy.py): v7cand, like hook_special_20m, takes off from a standstill at the start of the chasm test's
# 65-tile run-up and runs out of carpet time; hook_20m runs to the edge first.
# v8cand = hook_20m (runs to the edge) + 20M steps, seed 6, hook_special_20m's --special 0.3 (wide wings chasms: 0 -> 0.75
# / 1.00 at 20 / 24), and gym_07's crossings regenerated from the far end of the run-up (gym --crossings --far-start
# --per-side 8) with gym_07's own special share 0.9 (--special-world): of gym_07's long-band episodes 90% are crossings
# that need the loadout's equipment, from a standstill 30-90 tiles before the chasm. Review: carpet gap episodes elsewhere
# (where an early take-off is harmless) would still outnumber the punishing ones about 8 to 1, so gym_07 gets a second
# server in place of train_12 (a 16th server overfills the RAM; automation servers never autosave, so two can share
# a world file) and carpet weight 4. Wings weight 6 (v7cand at 4/62: wings 0 at width 24; probe: it lets go of jump
# with 40% of its wing time left, the old failure, where hook_special_20m at 4/49 holds on; 6/63 restores that share
# against the carpet's lesson to save flight time). Other weights as v7cand.
# Decision rule (before the results; every comparison on this build, evaluations one at a time on a quiet machine;
# pooled bars, since per-width and per-set bars fail a model equal to the references most of the time):
# promote v8cand to navigate_v7 if all hold:
#   carpet chasm (16 repeats), widths 28-72 pooled (112 runs) >= 0.85 and no width below 0.5 (hook_20m: 0.95, min 0.81);
#   wings chasm, widths 20 and 24 pooled (32 runs) >= 0.6 (hook_special_20m 0.875, hook_20m 0);
#   wings gym_02 gap set >= 55; carpet natural gap set >= 75.5;
#   hook routes on the gyms, mean of the four hook loadouts' _q sets, no more than 2 points below hook_20m's;
#   1,024 Tsunami, 1,024 no gear and bend sets each within 1.5 of hook_20m;
#   mean of the 256-route gear sets within 2 of hook_20m; mean of the height sets within 3 of navigate_v6.
# Otherwise navigate_v7 is hook_special_20m if its hook _q mean is no more than 2 below hook_20m's and it meets the
# 1,024 / bend / gear / height bars above; else hook_20m. If the chasm bars fail, only the hook reruns and the gap sets
# run (no scorecard). Run from Training with TML_TRAIN_SAVE_DIR set. Ports: learner 5692,
# evaluations 5784, chasm 5787, crossings 7966, reach 7967.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
PY=${PY:-/c/Python312/python}
TRAIN="none,tsunami,cloud,sandstorm,fart,balloon,cloud_balloon,hermes,tsunami_hermes,balloon_hermes,cloud_fart,sandstorm_cloud,tsunami_fart_cloud,balloon_tsunami_sandstorm_cloud,rocket,wings,carpet,tsunami_rocket,horseshoe,aglet_anklet,tabi,claws,claws_tsunami,hook,hook_tsunami"
# RESUME_FROM=v8cand/model_10M.pt: continue a stopped training (Oct 31, PC restart at 10M steps) into v8cand_r for the
# remaining steps (fresh optimizer, as every --init-from; the learning rate is constant), without redoing the data
RESUME_FROM=${RESUME_FROM:-}
if [ -n "$RESUME_FROM" ]; then RUN=${RUN:-v8cand_r}; INIT=$RESUME_FROM; STEPS=${STEPS:-10000000}; SEED=7
else RUN=${RUN:-v8cand}; INIT=hook_20m; STEPS=${STEPS:-20000000}; SEED=6; fi
W=gym_07
START=$(wc -l < $OUT/queue.log)
since() { tail -n +$((START + 1)) $OUT/queue.log; }
until grep -q "done v7b" $OUT/queue.log; do sleep 60; done
if [ -z "$RESUME_FROM" ]; then
# keep v7cand's gym_07 crossing sets (its scenario_stats ids point into them)
mkdir -p $OUT/v7cand/gym_07_sets && cp scenarios/${W}_j*g*.jsonl scenarios/${W}_x*.jsonl $OUT/v7cand/gym_07_sets/

log "v8: far-start crossings on $W"
"$PY" -m navigate.gym --world $W --seed 5701 --crossings --far-start --per-side 8 --planner-safe-ground --port 7966 > $OUT/v8_data.log 2>&1 || { log "v8 crossings failed"; exit 1; }
"$PY" -m navigate.reach_sets --port 7967 --worlds $W --planner-safe-ground >> $OUT/v8_data.log 2>&1 || { log "v8 reach failed"; exit 1; }
"$PY" -c "
from navigate.env import loadout_scenarios
for l in '$TRAIN'.split(','):
    rows = loadout_scenarios('$W', l, height=True, gap=True)
    assert rows, f'$W {l}: no rows'
from terraria_mcp.scenarios import load
n = len(load('$W', '_j6g51'))
assert n >= 300, f'carpet crossings: {n}'
print('sets complete; carpet crossings', n)" >> $OUT/v8_data.log 2>&1 || { log "v8 sets incomplete (see v8_data.log)"; exit 1; }
fi

log "v8: start $RUN (from $INIT, $STEPS steps)"
"$PY" -m navigate.train --run $RUN --worlds train_01 train_02 train_03 train_04 train_05 train_06 train_07 train_08 train_09 \
    train_10 train_11 gym_01 gym_05 gym_07 gym_07 --bots 16 --seed $SEED --steps $STEPS --bf16 --overlap --micro-batch 2048 --target-kl 0.03 \
    --recurrent --obs grid=fovea,visibility=exposed,near=1,los=1,gear=1,hook=1 --hook --special 0.3 --special-world gym_07:0.9 \
    --detour 0.3 --categories 0.3 --category-gear --height --gap --planner-gear --planner-safe-ground --planner-body --loadouts $TRAIN \
    --loadout-weights tsunami:5,none:6,claws:2,claws_tsunami:2,hook:6,hook_tsunami:6,wings:6,rocket:2,carpet:4 \
    --init-from $INIT --port 5692 > $OUT/$RUN.log 2>&1 || { log "$RUN failed"; exit 1; }

log "v8: evaluations"
ev() {  # run tag args...
    local r=$1 tag=$2; shift 2
    "$PY" -m navigate.evaluate --run $r --tag $tag --planner-body --port 5784 "$@" >> $OUT/${r}_v8.log 2>&1 || log "$r $tag failed"
}
hook_of() { "$PY" -c "from navigate.env import hook_suffix; print(hook_suffix('$1'))"; }
gap_of() { "$PY" -c "from navigate.env import LOADOUT_ROWS as R; r = R['$1']; print(f\"_j{r['jump_tiles']}g{r['air_gap_tiles']}\")"; }
"$PY" -m navigate.chasm --run $RUN --planner-gear --planner-safe-ground --planner-body --tag pb_new16 --repeats 16 \
    --loadouts rocket wings carpet spectre > $OUT/${RUN}_chasm_v8.log 2>&1 || log "$RUN chasm failed"
CHASM=$("$PY" -c "
import json
s = json.load(open('$OUT/$RUN/chasm_pb_new16.json'))['success']
c = [s['carpet'][w]['success'] for w in s['carpet'] if int(w) >= 28]
wings = sum(s['wings'][w]['success'] for w in ('20', '24')) / 2
ok = sum(c) / len(c) >= 0.85 and min(c) >= 0.5 and wings >= 0.6
print('pass' if ok else 'fail', f'carpet pooled {sum(c) / len(c):.2f} min {min(c):.2f} wings pooled {wings:.2f}')" || echo "fail (no chasm result)")
log "v8: chasm $CHASM"
for l in hook hook_tsunami topaz_hook sapphire_tsunami; do
    ev $RUN hk_k_${l}_q --worlds eval_01 eval_02 gym_02 gym_06 --loadout $l --set $(hook_of $l)
done
for l in tsunami wings rocket carpet spectre; do ev $RUN pb_g_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set $(gap_of $l); done
case "$CHASM" in pass*) ;; *) log "done v8 (chasm bars failed: no scorecard)"; exit 0;; esac
for l in hook hook_tsunami topaz_hook sapphire_tsunami; do ev $RUN hk_gear_$l --loadout $l --per-band 32; done
ev $RUN pb_big --per-band 128
ev $RUN pb_bignone --loadout none --per-band 128
ev $RUN pb_bend --set _bend
ev $RUN pb_c_claws --worlds eval_01 eval_02 gym_02 --loadout claws --set _c6g5
mkdir -p $OUT/$RUN/pre_scorecard && cp $OUT/$RUN/eval_pb_*.json $OUT/$RUN/pre_scorecard/
RUN=$RUN bash experiments/queue_hook_scorecard.sh
log "done v8"
