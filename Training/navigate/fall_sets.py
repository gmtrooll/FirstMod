"""Scenarios that need a fall longer than 25 tiles: planned with a jump height, the default 5-tile air gap and no fall
limit, and unreachable with the same jump and the 25-tile safe fall (every other set is planned with 25, so until Nov 1
no route needed the Lucky Horseshoe's or wings' fall protection, though training wore them). Generated in the existing
world. Writes Training/scenarios/<world>_j<J>f999.jsonl; which loadouts can do each route is in the route tags
(navigate.route_tags: a 35-tile fall, Frog Leg's, routes some of them).

    python -m navigate.fall_sets --worlds train_01 ... eval_02 --jumps 6 13
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from terraria_mcp.game import GameManager  # noqa: E402
from terraria_mcp.scenarios import BANDS, LAYERS, SCENARIO_DIR  # noqa: E402

from navigate.env import planner_args  # noqa: E402
from navigate.gap_sets import BASE  # the planner with the default 5-tile air gap and 25-tile safe fall

NO_LIMIT = 999


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--worlds", nargs="+", required=True)
    p.add_argument("--jumps", nargs="+", type=int, default=[6, 13])
    p.add_argument("--candidates", type=int, default=60, help="generated per layer and band, before the 25-tile filter")
    p.add_argument("--seed", type=int, default=9500)
    p.add_argument("--port", type=int, default=7899)
    args = p.parse_args()
    games = GameManager()
    for wi, world in enumerate(args.worlds):
        name = f"fall_{world}"
        # the planner flags training uses (route_tags), so the base check agrees with the tags
        games.launch("server", world=world, name=name, bridge_port=args.port, extra_args=planner_args(gear=True, safe_ground=True, body=True))
        try:
            for jump in args.jumps:
                cands = []
                for li, layer in enumerate(LAYERS):
                    for bi, (lo, hi) in enumerate(BANDS):
                        r = games.call(name, "generate_scenarios", timeout=900, count=args.candidates, min_distance=lo, max_distance=hi,
                                       layer=layer, seed=args.seed + wi * 1000 + jump * 37 + li * 4 + bi, max_jump=jump,
                                       max_air_gap=5, max_safe_fall=NO_LIMIT, radius=130)
                        for s in r["scenarios"]:
                            s.pop("path", None)
                            s.update(world=world, band=f"{lo}-{hi}", max_jump=jump, max_air_gap=5, max_safe_fall=NO_LIMIT)
                            cands.append(s)
                base = []
                for k in range(0, len(cands), 500):  # batches: a long result comes back as text
                    q = ", ".join(f"new[] {{ {s['start_x']}, {s['start_y']}, {s['target_x']}, {s['target_y']} }}" for s in cands[k:k + 500])
                    base += games.call(name, "execute", timeout=1800, code=BASE.format(pairs=q, jump=jump))["result"]
                rows = [s for s, d in zip(cands, base) if d < 0]
                (SCENARIO_DIR / f"{world}_j{jump}f{NO_LIMIT}.jsonl").write_text("".join(json.dumps(s) + "\n" for s in rows), encoding="utf-8")
                by_band = {b: sum(1 for s in rows if s["band"] == b) for b in (f"{lo}-{hi}" for lo, hi in BANDS)}
                print(f"{world} jump {jump}: {len(cands)} planned, {len(rows)} need a fall over 25 tiles {by_band}", flush=True)
        finally:
            games.stop(name)


if __name__ == "__main__":
    main()
