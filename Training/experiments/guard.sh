# Hang guard for queues (Nov 2: air_10m hung 6 h in a PPO update and the queue waited). Source after defining OUT, PY, log.
# guarded_train RUN STEPS INIT args...: navigate.train under navigate.guard; when it is killed (hung) or crashes, the run's
# last checkpoint is kept as RUN_part<N> and training resumes from it for the steps left, up to 3 times. The learning
# rate is constant: a resume only restarts Adam's moments and the curriculum. INIT may be empty (a fresh run).
# guarded EV_LOG cmd...: any other run (evaluate, chasm) under navigate.guard; a killed run fails as a crash would.
guarded_train() {
    local run=$1 total=$2 left=$2 from=$3 part=0; shift 3
    local mark=$(mktemp)  # a model.pt older than the launch is not this run's checkpoint
    while :; do
        touch $mark
        # --steps-done: milestone checkpoints (model_<N>M.pt) stay named by the run's total steps across resumes
        "$PY" -m navigate.train --run $run --steps $left --steps-done $((total - left)) ${from:+--init-from $from} "$@" > $OUT/$run.log 2>&1 &
        local pid=$!
        "$PY" -m navigate.guard --pid $(cat /proc/$pid/winpid) --log $OUT/$run.log --queue-log $OUT/queue.log > /dev/null 2>&1 &
        wait $pid && return 0
        part=$((part + 1))
        if [ $part -gt 3 ] || [ ! $OUT/$run/model.pt -nt $mark ]; then return 1; fi
        local done_steps=$("$PY" -c "import torch; print(torch.load(r'$OUT/$run/model.pt', map_location='cpu', weights_only=False)['num_timesteps'])")
        rm -rf $OUT/${run}_part$part && mkdir -p $OUT/${run}_part$part
        mv $OUT/$run/model.pt $OUT/$run/progress.csv $OUT/$run/config.json $OUT/${run}_part$part/
        mv $OUT/$run.log $OUT/${run}_part$part/train.log
        left=$((left - done_steps)) from=${run}_part$part
        if [ $left -le 0 ]; then  # it failed after its last save: the checkpoint is the finished run
            mv $OUT/${run}_part$part/model.pt $OUT/${run}_part$part/progress.csv $OUT/${run}_part$part/config.json $OUT/$run/
            return 0
        fi
        log "$run: resuming from ${run}_part$part ($done_steps steps done, $left left)"
    done
}

guarded() {
    local ev_log=$1; shift
    "$@" &
    local pid=$!
    "$PY" -m navigate.guard --pid $(cat /proc/$pid/winpid) --log $ev_log --queue-log $OUT/queue.log > /dev/null 2>&1 &
    wait $pid
}
