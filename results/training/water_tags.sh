#!/usr/bin/env bash
# route tags for the water abilities (Nov 2): --update for the worlds with tags, full for the water gyms; 3 servers
cd "$(dirname "$0")/../../Training"
export TML_TRAIN_SAVE_DIR="C:/Users/User/Documents/My Games/Terraria/tModLoader-Hooks"
i=0
for g in "gym_08 train_01 train_02 train_03 train_04 train_05 train_06" "train_07 train_08 train_09 train_10 train_11 gym_01 gym_02" \
         "gym_09 eval_01 eval_02 gym_05 gym_07"; do
    /c/Python312/python -m navigate.route_tags --update --drop j6g5f25s3 j6g5f25s2 j13g9f25s7 j9g6f35s5 --worlds $g --port $((7983 + i)) > ../results/training/water_tags_$i.log 2>&1 &
    i=$((i + 1))
    sleep 60
done
wait
echo done
