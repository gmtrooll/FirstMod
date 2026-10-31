#!/usr/bin/env bash
# Oct 31: second seed (3) of the lift test (queue_lift.sh: one seed per arm, review), run beside its evaluations:
# v7l_10m_s3 (lift) and v6cg_10m_s3 (control), the same recipes as v7l_10m and v6cg_10m apart from the seed, one after
# the other (memory), then the sets of the decision rule. Learner ports 5690/5790. Run from Training.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
PY=${PY:-/c/Python312/python}
"$PY" -c "import gymnasium, torch" || { log "lift s3: $PY lacks gymnasium or torch"; exit 1; }
TRAIN="none,tsunami,cloud,sandstorm,fart,balloon,cloud_balloon,hermes,tsunami_hermes,balloon_hermes,cloud_fart,sandstorm_cloud,tsunami_fart_cloud,balloon_tsunami_sandstorm_cloud,rocket,wings,carpet,tsunami_rocket,horseshoe,aglet_anklet,tabi,claws,claws_tsunami"
train() {  # run extra-flags...
    local r=$1; shift
    log "lift s3: start $r"
    "$PY" -m navigate.train --run $r --worlds train_01 train_02 train_03 train_04 train_05 train_06 train_07 train_08 train_09 \
        train_10 train_11 train_12 gym_01 gym_03 --bots 16 --seed 3 --steps 10000000 --bf16 --overlap --micro-batch 2048 --target-kl 0.03 \
        --recurrent --obs grid=fovea,visibility=exposed,near=1,los=1,gear=1 --detour 0.3 --categories 0.3 --category-gear --height --gap \
        --planner-gear --planner-safe-ground --planner-body --loadouts $TRAIN --loadout-weights tsunami:5,none:6,claws:6,claws_tsunami:6 \
        --init-from navigate_v6 --port 5690 "$@" > $OUT/$r.log 2>&1 || { log "$r failed"; return 1; }
}
train v7l_10m_s3 --planner-lift || exit 1
train v6cg_10m_s3 || exit 1
log "lift s3: evaluations"
ev() {  # run tag args...
    local r=$1 tag=$2; shift 2
    "$PY" -m navigate.evaluate --run $r --tag $tag --planner-body --port 5790 "$@" >> $OUT/${r}_lift.log 2>&1 || log "$r $tag failed"
}
gap_of() { "$PY" -c "from navigate.env import LOADOUT_ROWS as R; r = R['$1']; print(f\"_j{r['jump_tiles']}g{r['air_gap_tiles']}\")"; }
for m in v7l_10m_s3 v6cg_10m_s3; do
    for l in wings rocket tsunami_rocket spectre tsunami; do ev $m pb_g_$l --worlds eval_01 eval_02 gym_02 --loadout $l --set $(gap_of $l); done
    "$PY" -m navigate.chasm --run $m --planner-gear --planner-safe-ground --planner-body --tag pb_new --repeats 4 \
        --loadouts rocket wings carpet spectre > $OUT/${m}_chasm_lift.log 2>&1 || log "$m chasm failed"
    ev $m pb_big --per-band 128
    ev $m pb_bignone --loadout none --per-band 128
    ev $m cg_c_claws --worlds eval_01 eval_02 gym_02 --loadout claws --set _c6g5
done
log "done lift s3"
