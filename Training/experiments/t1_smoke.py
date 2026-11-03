"""First end-to-end T1 smoke run (not an evaluation): the controller makes a Work Bench from the new-character kit on
one world, with the frozen-candidate Navigate policy on the honest field. Run from the oracle worktree's Training
folder with TML_TRAIN_SAVE_DIR = tModLoader-Hooks. python t1_smoke.py [world] [run]"""
import json
import sys
from pathlib import Path

TRAINING = Path(r"C:\Users\User\Documents\My Games\Terraria\tModLoader\ModSources\FirstMod_Sp\Training")
sys.path.insert(0, str(TRAINING))
from navigate.controller import Controller  # noqa: E402
from navigate.env import planner_args  # noqa: E402
from navigate.evaluate import Policy  # noqa: E402
from navigate.planner import Planner  # noqa: E402
from navigate.task_env import TaskEnv  # noqa: E402

WORLD = sys.argv[1] if len(sys.argv) > 1 else "train_01"
RUN = sys.argv[2] if len(sys.argv) > 2 else "navigate_v8"
RESULTS = Path(r"C:\Users\User\Documents\My Games\Terraria\tModLoader\ModSources\FirstMod_Sp\results\training")
config = json.loads((RESULTS / RUN / "config.json").read_text())
obs = config["obs"] + (",hook=1" if config.get("hook") and "hook=1" not in config["obs"] else "")
env = TaskEnv(WORLD, obs=obs, port=5812, bridge_port=7996,
              extra_args=planner_args(True, True, True) + ["-envhonest", "8"])
try:
    policy = Policy(RESULTS / RUN, config, env, deterministic=False)
    print("start", env.bridge("state", bot=0))
    print("inventory", env.bridge("inventory", bot=0))
    planner = Planner.from_bridge(env.bridge)
    print("recipes exported:", len(planner.export["recipes"]))
    ctl = Controller(env, policy, planner)
    print("trees known at the start:", ctl.landmarks("tree", 3))
    out = ctl.run("Work Bench")
    if out["success"]:  # T1 = the bench crafted and placed (Controller Plan: success predicate)
        from navigate.planner import Step
        placed = ctl.place(Step("place", 36, name="Work Bench"))
        out["placed"] = placed.ok
        out["success"] = placed.ok
        out["calls"] = [c.__dict__ for c in ctl.calls]
    out["world"], out["run"] = WORLD, RUN
    print(json.dumps({k: out[k] for k in ("goal", "success", "decisions", "seconds", "plan")}, indent=1))
    Path(r"C:\Users\User\AppData\Local\Temp\claude\c--Users-User-Documents-My-Games-Terraria-tModLoader-ModSources-FirstMod-Sp"
         r"\f6a40624-e318-427d-9660-d8fecf9f29ab\scratchpad\t1_smoke_result.json").write_text(json.dumps(out, indent=1))
finally:
    env.close()
