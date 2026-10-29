"""Scenarios that need more sideways reach than the planner's old air gap gave every loadout: planned with a loadout's
jump height and measured air gap (Training/loadouts.json air_gap_tiles: half the widest gap its run-up jump crosses),
and unreachable with the same jump height and a 5-tile gap (Oct 27: a double jump or faster running carries the player
further, but the planner allowed the same 5 tiles for all gear, so no route ever needed the extra reach). Generated in
the existing world. Writes Training/scenarios/<world>_j<J>g<G>.jsonl; train and test with a loadout whose planner jump
is J and air gap G, with -plannergear.

    python -m navigate.gap_sets --worlds eval_01 eval_02 --loadouts tsunami sandstorm bundle
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from terraria_mcp.game import GameManager  # noqa: E402
from terraria_mcp.scenarios import BANDS, LAYERS, SCENARIO_DIR  # noqa: E402

from navigate.env import LOADOUT_ROWS, planner_args  # noqa: E402

BASE_GAP = 5
# GetField(x, y, jump): the planner with the default 5-tile air gap and 25-tile safe fall (NavigateEnv)
BASE = """var m = typeof(FirstMod_Sp.Common.Env.NavigateEnv).GetMethod("GetField", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static);
var pairs = new[] {{ {pairs} }};
return pairs.Select(q => ((PathDistanceField)m.Invoke(null, new object[] {{ q[2], q[3], {jump} }})).GetDistance(q[0], q[1])).ToArray();"""


def set_name(world: str, jump: int, gap: int) -> str:
    return f"{world}_j{jump}g{gap}"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--worlds", nargs="+", required=True)
    p.add_argument("--loadouts", nargs="+", default=None, help="names in Training/loadouts.json (or give --pairs alone)")
    p.add_argument("--candidates", type=int, default=60, help="generated per layer and band, before the 5-tile filter")
    p.add_argument("--seed", type=int, default=9000)
    p.add_argument("--port", type=int, default=7899)
    p.add_argument("--pairs", nargs="*", default=None, help="only these jump:gap pairs, e.g. 13:9; without --loadouts, "
                   "exactly these (gear not yet in the loadout table)")
    p.add_argument("--planner-safe-ground", action="store_true", help="plan as training with --planner-safe-ground does")
    args = p.parse_args()
    # one set per (jump, gap): loadouts that share both share the set
    if args.loadouts is None and not args.pairs:
        p.error("give --loadouts or --pairs")
    if args.loadouts is None:
        pairs = sorted({tuple(int(v) for v in s.split(":")) for s in args.pairs})
    else:
        pairs = sorted({(LOADOUT_ROWS[n]["jump_tiles"], LOADOUT_ROWS[n]["air_gap_tiles"]) for n in args.loadouts})
    pairs = [(j, g) for j, g in pairs if g > BASE_GAP and (args.pairs is None or f"{j}:{g}" in args.pairs)]
    games = GameManager()
    for wi, world in enumerate(args.worlds):
        name = f"gap_{world}"
        games.launch("server", world=world, name=name, bridge_port=args.port, extra_args=planner_args(safe_ground=args.planner_safe_ground))
        try:
            for jump, gap in pairs:
                cands = []
                for li, layer in enumerate(LAYERS):
                    for bi, (lo, hi) in enumerate(BANDS):
                        r = games.call(name, "generate_scenarios", timeout=900, count=args.candidates, min_distance=lo, max_distance=hi,
                                       layer=layer, seed=args.seed + wi * 1000 + jump * 37 + gap * 7 + li * 4 + bi, max_jump=jump,
                                       max_air_gap=gap, radius=max(hi + 10, 40))
                        for s in r["scenarios"]:
                            s.pop("path", None)
                            s.update(world=world, band=f"{lo}-{hi}", max_jump=jump, max_air_gap=gap)
                            cands.append(s)
                base = []
                for k in range(0, len(cands), 500):  # batches: a long result comes back as text
                    q = ", ".join(f"new[] {{ {s['start_x']}, {s['start_y']}, {s['target_x']}, {s['target_y']} }}" for s in cands[k:k + 500])
                    base += games.call(name, "execute", timeout=1800, code=BASE.format(pairs=q, jump=jump))["result"]
                rows = [s for s, d in zip(cands, base) if d < 0]
                (SCENARIO_DIR / f"{set_name(world, jump, gap)}.jsonl").write_text("".join(json.dumps(s) + "\n" for s in rows), encoding="utf-8")
                by_band = {b: sum(1 for s in rows if s["band"] == b) for b in (f"{lo}-{hi}" for lo, hi in BANDS)}
                print(f"{world} jump {jump} gap {gap}: {len(cands)} planned, {len(rows)} need more than a {BASE_GAP}-tile gap {by_band}", flush=True)
        finally:
            games.stop(name)


if __name__ == "__main__":
    main()
