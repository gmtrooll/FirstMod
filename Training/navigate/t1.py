"""T1 runner (docs/Controller Plan.md): "a Work Bench from the new-character kit", crafted and placed (or a held-out
target, --goal), on each world and run seed, one task-mode server at a time. Every attempt is one JSON line (world,
seed, arm, success, the controller's calls with reason codes, decisions, seconds) appended to --out.

Arms: --movement rl (the frozen Navigate as goto) or scripted (navigate.scripted, E1 stage 1, the same waypoints);
--no-recovery (censored: the first failed call ends the task).

    python -m navigate.t1 --worlds dev_01 dev_02 --seeds 1 2 --out results/l2/t1_dev.jsonl
"""

import argparse
import json
import random
import time
from pathlib import Path

import numpy as np
import torch

from navigate.controller import Controller
from navigate.env import planner_args
from navigate.evaluate import Policy
from navigate.planner import Planner, Step
from navigate.scripted import ScriptedFollower
from navigate.task_env import TaskEnv

RESULTS = Path(__file__).resolve().parents[2] / "results" / "training"
BENCH = 36
# goal -> (count, items given at the start, success = placed). T1 and the held-out targets over the same source and
# station set (Controller Plan: Tasks; fixed there before the T1 dev work): success is the item in the inventory, the
# Work Bench placed.
GOALS = {"Work Bench": (1, {}, True), "Wooden Sword": (1, {}, False), "Wooden Table": (1, {}, False),
         "Torch": (3, {"Gel": 1}, False)}


def attempt(world, seed, args, config) -> dict:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    obs = config["obs"] + (",hook=1" if config.get("hook") and "hook=1" not in config["obs"] else "")
    extra = planner_args(True, True, True) + (["-envhonest", str(args.honest)] if args.honest else [])
    t0 = time.time()
    env = TaskEnv(world, obs=obs, port=args.port, bridge_port=args.bridge_port, extra_args=extra)
    try:
        if args.movement == "rl":
            policy = Policy(RESULTS / args.run, config, env, deterministic=False)
        else:
            policy = ScriptedFollower(env.spec, 1, seed=seed)
        planner = Planner.from_bridge(env.bridge)
        ctl = Controller(env, policy, planner, recovery=not args.no_recovery, log=lambda s: print(s, flush=True))
        n, given, place = GOALS[args.goal]
        for item, stack in given.items():
            env.bridge("give", bot=0, item=item, stack=stack)
        benches_seen = len(ctl.landmarks("work_bench", 5))  # stations already in the world are reported (Plan: Success)
        out = ctl.run(args.goal, n, budget_s=args.budget)
        success = out["success"]
        if success and place:
            success = ctl.place(Step("place", BENCH, name=args.goal)).ok  # T1 = crafted and placed
            for k in (2, 3):  # recovery: step away (right, then left) and look for a cell again
                if success or not ctl.recovery:
                    break
                success = ctl.place(Step("place", BENCH, name=args.goal), attempt=k).ok
        failed = next((c for c in ctl.calls if not c.ok), None)
        return {"world": world, "seed": seed, "movement": args.movement, "recovery": not args.no_recovery,
                "honest": args.honest, "run": args.run if args.movement == "rl" else "", "goal": args.goal, "success": bool(success),
                "crafted": out["success"], "first_failure": failed.reason if failed else "", "benches_seen_at_start": benches_seen,
                "decisions": env.decisions, "seconds": round(time.time() - t0, 1), "plan": out["plan"],
                "calls": [c.__dict__ for c in ctl.calls]}
    finally:
        env.close()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--worlds", nargs="+", required=True)
    p.add_argument("--seeds", nargs="+", type=int, default=[1])
    p.add_argument("--goal", choices=list(GOALS), default="Work Bench")
    p.add_argument("--movement", choices=["rl", "scripted"], default="rl")
    p.add_argument("--run", default="navigate_v8", help="the Navigate policy for --movement rl")
    p.add_argument("--no-recovery", action="store_true")
    p.add_argument("--honest", type=int, default=8, help="-envhonest N (0: the true map; the deployed agent uses N > 0)")
    p.add_argument("--budget", type=float, default=1800, help="seconds per task")
    p.add_argument("--port", type=int, default=5812)
    p.add_argument("--bridge-port", type=int, default=7996)
    p.add_argument("--out", required=True)
    args = p.parse_args()
    config = json.loads((RESULTS / args.run / "config.json").read_text())
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    for world in args.worlds:
        for seed in args.seeds:
            try:
                row = attempt(world, seed, args, config)
            except Exception as e:  # an infrastructure failure is logged, not counted as a task failure
                row = {"world": world, "seed": seed, "goal": args.goal, "movement": args.movement,
                       "recovery": not args.no_recovery, "error": f"{type(e).__name__}: {e}"}
            with out.open("a") as f:
                f.write(json.dumps(row) + "\n")
            print(f"{world} seed {seed}: " + ("ERROR " + row["error"] if "error" in row else
                  f"success {row['success']} ({row['first_failure'] or 'no failure'}, {row['decisions']} decisions, {row['seconds']} s)"), flush=True)


if __name__ == "__main__":
    main()
