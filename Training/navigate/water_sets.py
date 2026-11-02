"""Scenarios that need water gear: planned with swimming (PathDistanceField swimJumpTiles) or water walking (waterWalk)
and the default 5-tile air gap and 25-tile safe fall, and unreachable with the same jump without them (until Nov 2
the planner had no swimming or water walking, and no loadout wore water gear). Generated in the existing world.
Writes Training/scenarios/<world>_j<J>s<S>.jsonl (swimming) and <world>_j<J>w<W>.jsonl (water walking); which loadouts
can do each route is in the route tags (navigate.route_tags).

Random targets rarely put water between start and target, so --candidates is larger than fall_sets'.

    python -m navigate.water_sets --worlds train_01 ... eval_02 --abilities j6s3 j6w1 j13s3
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from terraria_mcp.game import GameManager  # noqa: E402
from terraria_mcp.scenarios import BANDS, LAYERS, SCENARIO_DIR  # noqa: E402

from navigate.env import planner_args  # noqa: E402
from navigate.gap_sets import BASE  # the planner with the default 5-tile air gap and 25-tile safe fall


def parse(ability: str):
    m = re.fullmatch(r"j(\d+)(?:s(\d+))?(?:w(\d))?", ability)
    if not m or not (m.group(2) or m.group(3)):
        raise argparse.ArgumentTypeError(f"ability like j6s3 or j6w1, got {ability}")
    return int(m.group(1)), int(m.group(2) or 0), int(m.group(3) or 0)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--worlds", nargs="+", required=True)
    p.add_argument("--abilities", nargs="+", type=str, required=True)
    p.add_argument("--candidates", type=int, default=150, help="generated per layer and band, before the filter")
    p.add_argument("--seed", type=int, default=9700)
    p.add_argument("--port", type=int, default=7899)
    args = p.parse_args()
    abilities = [(a, *parse(a)) for a in args.abilities]
    games = GameManager()
    for wi, world in enumerate(args.worlds):
        name = f"water_{world}"
        # the planner flags training uses (route_tags), so the base check agrees with the tags
        games.launch("server", world=world, name=name, bridge_port=args.port, extra_args=planner_args(gear=True, safe_ground=True, body=True))
        try:
            for ai, (label, jump, swim, walk) in enumerate(abilities):
                cands = []
                for li, layer in enumerate(LAYERS):
                    for bi, (lo, hi) in enumerate(BANDS):
                        r = games.call(name, "generate_scenarios", timeout=1800, count=args.candidates, min_distance=lo, max_distance=hi,
                                       layer=layer, seed=args.seed + wi * 1000 + ai * 97 + li * 4 + bi, max_jump=jump,
                                       max_air_gap=5, swim_jump=swim, water_walk=walk, radius=130)
                        for s in r["scenarios"]:
                            s.pop("path", None)
                            s.update(world=world, band=f"{lo}-{hi}", max_jump=jump, max_air_gap=5, swim_jump=swim, water_walk=walk)
                            cands.append(s)
                base = []
                for k in range(0, len(cands), 500):  # batches: a long result comes back as text
                    q = ", ".join(f"new[] {{ {s['start_x']}, {s['start_y']}, {s['target_x']}, {s['target_y']} }}" for s in cands[k:k + 500])
                    base += games.call(name, "execute", timeout=1800, code=BASE.format(pairs=q, jump=jump))["result"]
                rows = [s for s, d in zip(cands, base) if d < 0]
                (SCENARIO_DIR / f"{world}_{label}.jsonl").write_text("".join(json.dumps(s) + "\n" for s in rows), encoding="utf-8")
                by_band = {b: sum(1 for s in rows if s["band"] == b) for b in (f"{lo}-{hi}" for lo, hi in BANDS)}
                print(f"{world} {label}: {len(cands)} planned, {len(rows)} need the water gear {by_band}", flush=True)
        finally:
            games.stop(name)


if __name__ == "__main__":
    main()
