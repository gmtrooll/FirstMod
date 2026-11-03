"""A run's recipe as navigate.train arguments, from its config.json: to retrain a model's final recipe from scratch
(docs/Oracle Plan.md: the from-scratch seeds), with only the seed and observation switches changed. Prints one argument
per line, without --run, --steps, --steps-done, --init-from and --port (the queue's guarded_train adds those).

    mapfile -t A < <(python -m navigate.recipe air2_10m --seed 21 --obs-set waypoint=0,near=0,los=0)
    guarded_train seed21_nowp 40000000 "" "${A[@]}" --port 5694
"""

import argparse
import json
import sys
from pathlib import Path

RESULTS = Path(__file__).resolve().parents[2] / "results" / "training"
LEFT_OUT = ("run", "steps", "steps_done", "init_from", "port")


def set_obs(obs: str, changes: str) -> str:
    """The observation string with key=value changes applied (keys kept in their order, new keys appended)."""
    items = dict(kv.split("=", 1) for kv in obs.split(",") if kv)
    for kv in changes.split(","):
        if kv:
            k, v = kv.split("=", 1)
            items[k] = v
    return ",".join(f"{k}={v}" for k, v in items.items())


def train_args(config: dict, seed=None, obs_set: str = "") -> list:
    config = dict(config)
    if seed is not None:
        config["seed"] = seed
    if obs_set:
        config["obs"] = set_obs(config["obs"], obs_set)
    args = []
    for key, value in config.items():
        if key in LEFT_OUT or value is None:
            continue
        flag = "--" + key.replace("_", "-")
        if isinstance(value, bool):
            if value:
                args.append(flag)
        elif isinstance(value, list):
            if value:
                args += [flag] + [str(v) for v in value]
        elif value != "":
            args += [flag, str(value)]
    return args


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("run", help="the run whose config.json is the recipe")
    p.add_argument("--seed", type=int)
    p.add_argument("--obs-set", default="", help="observation changes, e.g. waypoint=0,near=0,los=0")
    a = p.parse_args()
    config = json.loads((RESULTS / a.run / "config.json").read_text())
    # bytes with LF only: Windows text mode writes CRLF to a pipe, and bash's mapfile keeps the CR in every argument
    sys.stdout.buffer.write(("\n".join(train_args(config, a.seed, a.obs_set)) + "\n").encode())


if __name__ == "__main__":
    main()
