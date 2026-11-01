"""Scenarios that need a grappling hook: planned with hook edges (PathDistanceField hookRangeTiles: from any cell the body
may be in, the hook flies in one of 8 directions to the first solid tile or platform in range and pulls the body there)
and unreachable for the same jump height, air gap and safe fall without them. Generated in the existing world. Writes
Training/scenarios/<world>_k<J>g<G>r<R>.jsonl; train and test with a loadout that has a "hook", with -plannergear
(env.loadout_scenarios loads them with --gap).

    python -m navigate.hook_sets --worlds eval_01 eval_02 --loadouts hook hook_tsunami --planner-safe-ground
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from terraria_mcp.game import GameManager  # noqa: E402
from terraria_mcp.scenarios import BANDS, LAYERS, SCENARIO_DIR  # noqa: E402

from navigate.env import LOADOUT_ROWS, planner_args  # noqa: E402

# GetMoveField(x, y, jump, gap, fall): the planner without hook edges (NavigateEnv)
BASE = """var m = typeof(FirstMod_Sp.Common.Env.NavigateEnv).GetMethod("GetMoveField", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static);
var pairs = new[] {{ {pairs} }};
return pairs.Select(q => ((PathDistanceField)m.Invoke(null, new object[] {{ q[2], q[3], {jump}, {gap}, {fall} }})).GetDistance(q[0], q[1])).ToArray();"""


def set_name(world: str, jump: int, gap: int, hook: float) -> str:
    return f"{world}_k{jump}g{gap}r{int(hook)}"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--worlds", nargs="+", required=True)
    p.add_argument("--loadouts", nargs="+", required=True, help="names in Training/loadouts.json with a hook")
    p.add_argument("--candidates", type=int, default=60, help="generated per layer and band, before the no-hook filter")
    p.add_argument("--seed", type=int, default=13000)
    p.add_argument("--port", type=int, default=7899)
    p.add_argument("--planner-safe-ground", action="store_true", help="plan as training with --planner-safe-ground does")
    args = p.parse_args()
    for n in args.loadouts:
        if not LOADOUT_ROWS[n].get("hook"):
            p.error(f"{n} has no hook")
    # one set per (jump, gap, fall, hook range): loadouts that share them share the set
    keys = sorted({(LOADOUT_ROWS[n]["jump_tiles"], LOADOUT_ROWS[n]["air_gap_tiles"], LOADOUT_ROWS[n]["safe_fall_tiles"],
                    LOADOUT_ROWS[n].get("hook_range_tiles", 18.75)) for n in args.loadouts})
    games = GameManager()
    for wi, world in enumerate(args.worlds):
        name = f"hook_{world}"
        games.launch("server", world=world, name=name, bridge_port=args.port, extra_args=planner_args(safe_ground=args.planner_safe_ground))
        try:
            for jump, gap, fall, hook in keys:
                cands = []
                for li, layer in enumerate(LAYERS):
                    for bi, (lo, hi) in enumerate(BANDS):
                        r = games.call(name, "generate_scenarios", timeout=900, count=args.candidates, min_distance=lo, max_distance=hi,
                                       layer=layer, seed=args.seed + wi * 1000 + jump * 37 + gap * 7 + int(hook) * 3 + li * 4 + bi, max_jump=jump,
                                       max_air_gap=gap, max_safe_fall=fall, hook_range=hook, radius=max(hi + 10, 40))
                        for s in r["scenarios"]:
                            s.pop("path", None)
                            s.update(world=world, band=f"{lo}-{hi}", max_jump=jump, max_air_gap=gap, hook_range=hook)
                            cands.append(s)
                base = []
                for k in range(0, len(cands), 500):  # batches: a long result comes back as text
                    q = ", ".join(f"new[] {{ {s['start_x']}, {s['start_y']}, {s['target_x']}, {s['target_y']} }}" for s in cands[k:k + 500])
                    base += games.call(name, "execute", timeout=1800, code=BASE.format(pairs=q, jump=jump, gap=gap, fall=fall))["result"]
                rows = [s for s, d in zip(cands, base) if d < 0]
                (SCENARIO_DIR / f"{set_name(world, jump, gap, hook)}.jsonl").write_text("".join(json.dumps(s) + "\n" for s in rows), encoding="utf-8")
                by_band = {b: sum(1 for s in rows if s["band"] == b) for b in (f"{lo}-{hi}" for lo, hi in BANDS)}
                print(f"{world} jump {jump} gap {gap} fall {fall} hook {hook}: {len(cands)} planned, {len(rows)} need the hook {by_band}", flush=True)
        finally:
            games.stop(name)


if __name__ == "__main__":
    main()
