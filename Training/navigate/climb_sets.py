"""Scenarios that need climbing gear: planned with the wall rule (PathDistanceField wallClimb: a cell beside a wall solid
at the feet is ground to jump from, a fall along a wall is safe) and unreachable for the same jump height, air gap and
safe fall without it. Generated in the existing world. Writes Training/scenarios/<world>_c<J>g<G>.jsonl; train and test
with a loadout whose "climb" is above 0, with -plannergear (env.loadout_scenarios loads them with --gap).

    python -m navigate.climb_sets --worlds eval_01 eval_02 --loadouts claws claws_tsunami tiger_cloud --planner-safe-ground
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from terraria_mcp.game import GameManager  # noqa: E402
from terraria_mcp.scenarios import BANDS, LAYERS, SCENARIO_DIR  # noqa: E402

from navigate.env import LOADOUT_ROWS, planner_args  # noqa: E402

# GetMoveField(x, y, jump, gap, fall): the planner without the wall rule (NavigateEnv)
BASE = """var m = typeof(FirstMod_Sp.Common.Env.NavigateEnv).GetMethod("GetMoveField", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static);
var pairs = new[] {{ {pairs} }};
return pairs.Select(q => ((PathDistanceField)m.Invoke(null, new object[] {{ q[2], q[3], {jump}, {gap}, {fall} }})).GetDistance(q[0], q[1])).ToArray();"""


def set_name(world: str, jump: int, gap: int) -> str:
    return f"{world}_c{jump}g{gap}"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--worlds", nargs="+", required=True)
    p.add_argument("--loadouts", nargs="+", required=True, help="names in Training/loadouts.json with climb > 0")
    p.add_argument("--candidates", type=int, default=60, help="generated per layer and band, before the no-climb filter")
    p.add_argument("--seed", type=int, default=11000)
    p.add_argument("--port", type=int, default=7899)
    p.add_argument("--planner-safe-ground", action="store_true", help="plan as training with --planner-safe-ground does")
    args = p.parse_args()
    for n in args.loadouts:
        if LOADOUT_ROWS[n].get("climb", 0) <= 0:
            p.error(f"{n} has no climbing gear")
    # one set per (jump, gap, fall): loadouts that share them share the set
    keys = sorted({(LOADOUT_ROWS[n]["jump_tiles"], LOADOUT_ROWS[n]["air_gap_tiles"], LOADOUT_ROWS[n]["safe_fall_tiles"])
                   for n in args.loadouts})
    games = GameManager()
    for wi, world in enumerate(args.worlds):
        name = f"climb_{world}"
        games.launch("server", world=world, name=name, bridge_port=args.port, extra_args=planner_args(safe_ground=args.planner_safe_ground))
        try:
            for jump, gap, fall in keys:
                cands = []
                for li, layer in enumerate(LAYERS):
                    for bi, (lo, hi) in enumerate(BANDS):
                        r = games.call(name, "generate_scenarios", timeout=900, count=args.candidates, min_distance=lo, max_distance=hi,
                                       layer=layer, seed=args.seed + wi * 1000 + jump * 37 + gap * 7 + li * 4 + bi, max_jump=jump,
                                       max_air_gap=gap, max_safe_fall=fall, climb=True, radius=max(hi + 10, 40))
                        for s in r["scenarios"]:
                            s.pop("path", None)
                            s.update(world=world, band=f"{lo}-{hi}", max_jump=jump, max_air_gap=gap, climb=True)
                            cands.append(s)
                base = []
                for k in range(0, len(cands), 500):  # batches: a long result comes back as text
                    q = ", ".join(f"new[] {{ {s['start_x']}, {s['start_y']}, {s['target_x']}, {s['target_y']} }}" for s in cands[k:k + 500])
                    base += games.call(name, "execute", timeout=1800, code=BASE.format(pairs=q, jump=jump, gap=gap, fall=fall))["result"]
                rows = [s for s, d in zip(cands, base) if d < 0]
                (SCENARIO_DIR / f"{set_name(world, jump, gap)}.jsonl").write_text("".join(json.dumps(s) + "\n" for s in rows), encoding="utf-8")
                by_band = {b: sum(1 for s in rows if s["band"] == b) for b in (f"{lo}-{hi}" for lo, hi in BANDS)}
                print(f"{world} jump {jump} gap {gap} fall {fall}: {len(cands)} planned, {len(rows)} need climbing {by_band}", flush=True)
        finally:
            games.stop(name)


if __name__ == "__main__":
    main()
