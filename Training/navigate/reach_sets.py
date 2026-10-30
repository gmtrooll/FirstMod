"""Route lengths of each world's main scenario set for every planner jump height in Training/loadouts.json (other
than 6 and 13, which have their own sets), so a loadout trains and tests on the scenarios its jumps can reach.
Writes Training/scenarios/<world>_reach.json: {"<jump tiles>": [route length per scenario, -1 = unreachable]}.

    python -m navigate.reach_sets --worlds train_01 ... eval_02
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from terraria_mcp.game import GameManager  # noqa: E402
from terraria_mcp.scenarios import SCENARIO_DIR, load  # noqa: E402

from navigate.env import LOADOUT_ROWS, planner_args  # noqa: E402

CODE = """var m = typeof(FirstMod_Sp.Common.Env.NavigateEnv).GetMethod("GetField", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static);
var pairs = new[] {{ {pairs} }};
var jumps = new[] {{ {jumps} }};
var outp = new System.Collections.Generic.Dictionary<string, int[]>();
foreach (int j in jumps) outp[j.ToString()] = pairs.Select(q => ((PathDistanceField)m.Invoke(null, new object[] {{ q[2], q[3], j }})).GetDistance(q[0], q[1])).ToArray();
return outp;"""


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--worlds", nargs="+", required=True)
    p.add_argument("--port", type=int, default=7896)
    p.add_argument("--planner-safe-ground", action="store_true", help="plan as training with --planner-safe-ground does")
    p.add_argument("--add-missing", action="store_true", help="keep the jumps already in <world>_reach.json and add only the "
                   "missing ones (evaluation lists for a loadout come from these numbers: earlier results stay comparable)")
    args = p.parse_args()
    all_jumps = sorted({r["jump_tiles"] for r in LOADOUT_ROWS.values()} - {6, 13})
    games = GameManager()
    for world in args.worlds:
        path = SCENARIO_DIR / f"{world}_reach.json"
        old = json.loads(path.read_text()) if args.add_missing and path.exists() else {}
        jumps = [j for j in all_jumps if str(j) not in old]
        if not jumps:
            print(world, "nothing missing", flush=True)
            continue
        rows = load(world, "")
        pairs = ", ".join(f"new[] {{ {s['start_x']}, {s['start_y']}, {s['target_x']}, {s['target_y']} }}" for s in rows)
        name = f"reach_{world}"
        games.launch("server", world=world, name=name, bridge_port=args.port, extra_args=planner_args(safe_ground=args.planner_safe_ground))
        try:
            out = games.call(name, "execute", timeout=3600, code=CODE.format(pairs=pairs, jumps=", ".join(map(str, jumps))))["result"]
        finally:
            games.stop(name)
        out = {**old, **out}
        path.write_text(json.dumps(out))
        print(world, {j: sum(1 for d in v if d >= 5) for j, v in out.items()}, f"of {len(rows)}", flush=True)


if __name__ == "__main__":
    main()
