#!/usr/bin/env bash
# Oct 27, second seed of equipment experiments 2 and 3: gear2_10m_s2 and gear3_10m_s2 (seed 2), same settings as
# queue_gear2.sh / queue_gear3.sh. Checks whether Bundle of Balloons 62 -> 92% holds, and whether Blizzard's drop in
# gear3_10m (79.8 -> 60.7, 89 scenarios) is seed noise or fewer episodes per single-bottle loadout. Sequential, since
# the PC has little free RAM. Run from the Training folder.
set -u
cd "$(dirname "$0")/.."
OUT=../results/training
log() { echo "$(date +%H:%M) $*" >> $OUT/queue.log; }
GEAR2="none,tsunami,cloud,sandstorm,fart,balloon,cloud_balloon,hermes,tsunami_hermes,balloon_hermes"
GEAR3="$GEAR2,cloud_fart,sandstorm_cloud,tsunami_fart_cloud,balloon_tsunami_sandstorm_cloud"
COMMON="--seed 2 --obs grid=fovea,visibility=exposed,near=1,los=1,gear=1 --steps 10000000 --bf16 --overlap --micro-batch 2048 --target-kl 0.03 --recurrent --detour 0.3 --height"
evals() {  # run, port
    for pair in blizzard:14 fart:16 cloud_balloon:19 sandstorm:20 blizzard_balloon:25 sandstorm_balloon_hermes:36 bundle:59; do
        python -m navigate.evaluate --run $1 --loadout ${pair%%:*} --set _h${pair##*:} --tag h_${pair%%:*} --port $2 >> $OUT/${1}_evalheight.log 2>&1
    done
    for l in tsunami none sandstorm bundle frogleg; do
        python -m navigate.evaluate --run $1 --loadout $l --per-band 32 --tag gear_$l --port $2 >> $OUT/${1}_evalgear.log 2>&1
    done
}
log "gear3_s2: start gear3_10m_s2"
python -m navigate.train --run gear3_10m_s2 --port 5690 $COMMON --loadouts $GEAR3 > $OUT/gear3_10m_s2.log 2>&1 || log "gear3_10m_s2 failed"
log "gear3_s2: start gear2_10m_s2"
python -m navigate.train --run gear2_10m_s2 --port 5720 $COMMON --loadouts $GEAR2 > $OUT/gear2_10m_s2.log 2>&1 || log "gear2_10m_s2 failed"
evals gear3_10m_s2 5784
evals gear2_10m_s2 5784
log "done gear3_s2"
