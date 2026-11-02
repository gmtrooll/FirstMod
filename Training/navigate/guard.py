"""Hang guard for unattended queues: kills a hung training or evaluation run with its game servers, so the queue goes on
(experiments/guard.sh resumes a killed training run from its checkpoint) instead of waiting for someone to look.

Nov 2: air_10m hung for 6 h inside a PPO update (no log line, the learner spinning one core, its 15 servers idle) and
the queue waited. A run counts as hung when its log has been silent for longer than any healthy stretch:
- training (navigate.train): 20 min (an iteration line every 10-30 s);
- other runs (evaluate, chasm: they print once at the end, up to an hour apart): 30 min with its servers idle (under
  2 s of CPU in the last minute together), or 150 min whatever the servers do.
Guarded runs and their servers also get below-normal priority (checked every minute), so the PC stays usable.

    python -m navigate.guard --pid <windows pid> --log <the run's log>      # one run; exits when it ends
    python -m navigate.guard --match "navigate\\.(train|evaluate|chasm)" --log a.log b.log --while-pid <queue pid>
        # every matching run until the queue ends (silence: the newest of the logs)
"""

import argparse
import re
import time
from datetime import datetime
from pathlib import Path

import psutil

TRAIN_MINUTES, EVAL_MINUTES, CAP_MINUTES, IDLE_CPU = 20, 30, 150, 2.0


def cpu(p: psutil.Process) -> float:
    try:
        t = p.cpu_times()
        return t.user + t.system
    except psutil.Error:
        return 0.0


def silence(logs: list, since: float) -> float:
    times = [Path(f).stat().st_mtime for f in logs if Path(f).exists()]
    return time.time() - max(times + [since])


def kill_tree(p: psutil.Process):
    procs = p.children(recursive=True) + [p]
    for q in procs:
        try:
            q.kill()
        except psutil.Error:
            pass
    psutil.wait_procs(procs, timeout=30)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--pid", type=int, help="the run's Windows process id")
    p.add_argument("--match", help="guard every process whose command line matches this regex")
    p.add_argument("--while-pid", type=int, help="with --match: stop when this process (the queue) ends")
    p.add_argument("--log", nargs="+", required=True, help="the run's log files (silence: since the newest was written)")
    p.add_argument("--queue-log", default="../results/training/queue.log")
    args = p.parse_args()
    start = time.time()
    servers_cpu = {}  # run pid -> its servers' CPU seconds a minute ago

    def note(msg):
        line = f"{datetime.now():%H:%M} guard: {msg}"
        print(line, flush=True)
        with open(args.queue_log, "a") as f:
            f.write(line + "\n")

    # the Process objects are taken once: is_running() also checks the creation time, so a pid Windows reuses after the
    # run ends is never guarded (review: it could get lowered or killed)
    try:
        own = psutil.Process(args.pid) if args.pid else None
        queue = psutil.Process(args.while_pid) if args.while_pid else None
    except psutil.Error:
        return
    while True:
        if own:
            if not own.is_running():
                return
            runs = [own]
        else:
            if queue and not queue.is_running():
                return
            runs = []
            for q in psutil.process_iter(["cmdline"]):
                cmd = " ".join(q.info["cmdline"] or [])
                if re.search(args.match, cmd) and "navigate.guard" not in cmd:
                    runs.append(q)
        quiet = silence(args.log, start) / 60
        for run in runs:
            try:
                cmd = " ".join(run.cmdline())
                children = run.children(recursive=True)
            except psutil.Error:
                continue
            for q in [run] + children:  # below normal: the user's apps come first; the lock-step env does not change with speed
                try:
                    q.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
                except psutil.Error:
                    pass
            used = sum(cpu(c) for c in children)
            idle = run.pid in servers_cpu and used - servers_cpu[run.pid] < IDLE_CPU
            servers_cpu[run.pid] = used
            train = "navigate.train" in cmd
            if (train and quiet > TRAIN_MINUTES) or (not train and (quiet > CAP_MINUTES or (quiet > EVAL_MINUTES and idle))):
                note(f"log silent {quiet:.0f} min{', servers idle' if idle else ''}: killed pid {run.pid} and its "
                     f"{len(children)} children ({' '.join(cmd.split()[2:6])} ...)")
                kill_tree(run)
                servers_cpu.pop(run.pid, None)
                start = time.time()  # the next run gets a fresh silence clock
        time.sleep(60)


if __name__ == "__main__":
    main()
