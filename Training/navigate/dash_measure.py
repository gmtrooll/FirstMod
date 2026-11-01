"""Sideways reach of a jump with a dash (Tabi): the Tabi row in Training/loadouts.json was measured without dashing, so
its planner air gap is no gear's (5) and no route needed the dash, though training wore it (Nov 1). Bots act as the
policy does (inputs held for 4-tick decisions) in gear_measure's reach hall: the short run-up (RUNUP_SHORT ticks
holding right), then jump held, and a double tap toward the gap (right released, pressed, released for one decision
each, then pressed: two fresh presses within the game's 15 ticks) ending k decisions after the jump; k = -2 and -1 tap on the ground
before the jump. One bot does not dash (gear_measure's reach). Reach is the travel from take-off to landing on the same
floor (tiles), as gear_measure measures it; the planner gap is (reach + body width) / 2 rounded down.

    python -m navigate.dash_measure                      # Tabi
    python -m navigate.dash_measure --items Tabi TsunamiInABottle
"""

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from terraria_mcp.game import GameManager  # noqa: E402

from navigate import gear_measure as gm  # noqa: E402

DECISION = 4
TAPS = [None, -2, -1, 0, 1, 2, 3, 4, 5, 6, 8]  # decision of the double tap relative to the jump; None: no dash


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--items", nargs="+", default=["Tabi"])
    p.add_argument("--port", type=int, default=7894)
    args = p.parse_args()
    n = len(TAPS)
    games = GameManager()
    name = "dash_measure"
    games.launch("server", world="handmade", name=name, bridge_port=args.port, extra_args=["-fidelity", "npc_spawns=0,liquids=0"])
    try:
        games.call(name, "pause")
        games.call(name, "execute", code=gm.build_code(1, 1), timeout=120)
        games.call(name, "execute", code="foreach (var npc in Main.npc) if (npc.active && !npc.townNPC) npc.active = false; return 0;")
        games.call(name, "spawn_bots", count=n, x=gm.X0 + 3, y=gm.FLOOR - 2, spread=0)
        bots = games.call(name, "state", all=True)["bots"][:n]
        ids = ", ".join(f"\"{it}\"" for it in args.items)
        for b in bots:
            games.call(name, "execute", code=(
                f"var p = Main.player[{b['player']}]; var names = new string[] {{ {ids} }};\n"
                "for (int i = 0; i < 5; i++) { int id = 0; if (i < names.Length && !ItemID.Search.TryGetId(names[i], out id)) throw new System.Exception(\"unknown item \" + names[i]); p.armor[3 + i].SetDefaults(id); }\n"
                "return 0;"))
        for _ in range(2):
            for k in range(n):
                games.call(name, "teleport", bot=k, x=gm.REACH_X0 + 4, y=gm.REACH_FLOOR - 2.5)
            games.call(name, "step", ticks=30, timeout=60)
        runup = gm.RUNUP_SHORT - gm.RUNUP_SHORT % DECISION  # the jump starts on a decision boundary
        takeoff, reach, top = [None] * n, [None] * n, [0.0] * n
        for t in range(runup + gm.REACH_TICKS):
            state = games.call(name, "state", all=True)["bots"][:n]
            for k, s in enumerate(state):
                d = (t - runup) // DECISION  # decisions since the jump (negative: run-up)
                tap = TAPS[k]
                # two fresh presses within 15 ticks (Player.cs:23937-23946): released at tap - 3, pressed at tap - 2,
                # released at tap - 1, pressed again at `tap` (8 ticks after the first press)
                right = not (tap is not None and d in (tap - 3, tap - 1))
                if t == runup:
                    takeoff[k] = (s["x"], s["y"])
                elif t > runup + 2 and reach[k] is None and s["on_ground"] and abs(s["y"] - takeoff[k][1]) < 0.5:
                    reach[k] = s["x"] - takeoff[k][0]
                top[k] = max(top[k], abs(s["vx"]))
                if reach[k] is not None:
                    games.call(name, "input", bot=k, ticks=1, wait=False)
                else:
                    games.call(name, "input", bot=k, right=right, jump=t >= runup, ticks=1, wait=False)
            games.call(name, "step", ticks=1, timeout=30)
    finally:
        games.stop(name)
    rows = []
    for tap, r, v in zip(TAPS, reach, top):
        gap = int(math.floor((r + gm.BODY_TILES) / 2)) if r is not None else None
        rows.append(dict(tap=tap, reach=round(r, 2) if r is not None else None, top_speed=round(v, 2), planner_gap=gap))
        print(f"tap {'none' if tap is None else tap:>4}  reach {rows[-1]['reach']}  top speed {v:5.2f} px/tick  -> gap {gap}")
    out = gm.OUT / f"dash_measure_{'_'.join(args.items)}.json"
    out.write_text(json.dumps(rows, indent=1))
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
