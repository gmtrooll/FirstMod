#!/usr/bin/env bash
# Oct 21: height-set evaluations of gear_10m, nogear_10m and navigate_v3 (equipment experiment 1). Run from the Training folder.
cd "$(dirname "$0")/.."
OUT=../results/training
for pair in blizzard:14 fart:16 cloud_balloon:19 sandstorm:20 blizzard_balloon:25 sandstorm_balloon_hermes:36 bundle:59; do
  l=${pair%%:*}; j=${pair##*:}
  for r in gear_10m nogear_10m navigate_v3; do
    python -m navigate.evaluate --run $r --loadout $l --set _h$j --tag h_$l --port 5784 >> $OUT/height_eval.log 2>&1
  done
done
python -m navigate.evaluate --run navigate_v3 --loadout tsunami --set _h20 --tag h20_tsunami --port 5784 >> $OUT/height_eval.log 2>&1
echo done
