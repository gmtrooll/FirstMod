"""Gravity control for the planner (step 4 of the Nov 1 plan: Gravitation potion, Gravity Globe): a fresh up press flips
gravity (Player.cs:25540-25578: no cooldown, not while mounted; each flip sets jump = 0 and fallStart to the current
row, so flipping before a landing resets the fall), so a player can rise and sink in open air by flipping. Measured as
the policy acts (inputs held for 4-tick decisions) in the `handmade` world (not saved): an open hall CLIMB tiles tall
over a floor, with a roof; every bot holds right and flips with a simple rule toward a target height.

  climb_<h>   flip toward a height h tiles above the floor and hold it (flip when moving away from it);
  roof        flip once and fall up to the roof, then walk along it;
Prints the height reached and held, sideways speed, and life lost; writes results/training/gravity_measure.json.

    python -m navigate.gravity_measure
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from terraria_mcp.game import GameManager  # noqa: E402

from navigate.water_measure import equip_code  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "results" / "training"
DECISION = 4
FLOOR, CLIMB, X0, LEN = 340, 70, 300, 400
TOP = FLOOR - CLIMB
CASES = [("climb_10", 10), ("climb_25", 25), ("climb_45", 45), ("climb_60", 60), ("roof", None), ("none_climb_25", 25)]
TICKS = 600


def build_code():
    return "\n".join([
        "void Solid(int x0, int y0, int x1, int y1) { for (int x = x0; x <= x1; x++) for (int y = y0; y <= y1; y++) { var t = Main.tile[x, y]; t.ClearEverything(); t.ResetToType(TileID.GrayBrick); } }",
        "void Air(int x0, int y0, int x1, int y1) { for (int x = x0; x <= x1; x++) for (int y = y0; y <= y1; y++) Main.tile[x, y].ClearEverything(); }",
        f"Air({X0}, {TOP}, {X0 + LEN}, {FLOOR - 1}); Solid({X0}, {FLOOR}, {X0 + LEN}, {FLOOR + 2}); Solid({X0}, {TOP - 2}, {X0 + LEN}, {TOP - 1});",
        f"Solid({X0 - 1}, {TOP - 2}, {X0 - 1}, {FLOOR}); Solid({X0 + LEN + 1}, {TOP - 2}, {X0 + LEN + 1}, {FLOOR});",
        f"WorldGen.RangeFrame({X0 - 2}, {TOP - 3}, {X0 + LEN + 2}, {FLOOR + 3});",
        "return \"built\";"])


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", type=int, default=7896)
    args = p.parse_args()
    n = len(CASES)
    games = GameManager()
    name = "gravity_measure"
    games.launch("server", world="handmade", name=name, bridge_port=args.port, extra_args=["-fidelity", "npc_spawns=0"])
    try:
        games.call(name, "pause")
        print(games.call(name, "execute", code=build_code(), timeout=120)["result"])
        games.call(name, "execute", code="foreach (var npc in Main.npc) if (npc.active && !npc.townNPC) npc.active = false; return 0;")
        games.call(name, "spawn_bots", count=n, x=X0 + 3, y=FLOOR - 2, spread=0)
        bots = games.call(name, "state", all=True)["bots"][:n]
        for k, (c, _) in enumerate(CASES):
            games.call(name, "execute", code=equip_code(bots[k]["player"], [], [] if c.startswith("none") else ["Gravitation"]))
        for _ in range(2):
            for k in range(n):
                games.call(name, "teleport", bot=k, x=X0 + 4, y=FLOOR - 1.4)
            games.call(name, "step", ticks=40, timeout=60)
        state = games.call(name, "state", all=True)["bots"][:n]
        floor_y = [s["y"] for s in state]
        x0 = [s["x"] for s in state]
        life0 = [s["life"] for s in state]
        heights = [[] for _ in range(n)]
        deaths = [0] * n
        up_prev = [False] * n
        flips = [0] * n
        for t in range(TICKS):
            state = games.call(name, "state", all=True)["bots"][:n]
            grav = games.call(name, "execute", code="return new[] { " + ", ".join(f"Main.player[{b['player']}].gravDir" for b in bots) + " };")["result"] if t % DECISION == 0 else grav
            for k, ((c, target), s) in enumerate(zip(CASES, state)):
                h = floor_y[k] - s["y"]
                heights[k].append(h)
                deaths[k] += s["dead"]
                if t % DECISION == 0:
                    up = False
                    if target is None:
                        up = t == 0 and grav[k] > 0          # one flip: fall up to the roof
                    elif not up_prev[k]:
                        # moving away from the target (vy > 0 is down): flip
                        rising = s["vy"] < 0
                        up = (h < target and not rising and grav[k] > 0) or (h > target and rising and grav[k] < 0)
                    flips[k] += up
                    up_prev[k] = up
                games.call(name, "input", bot=k, right=True, up=up_prev[k] and t % DECISION < DECISION, ticks=1, wait=False)
            games.call(name, "step", ticks=1, timeout=30)
        state = games.call(name, "state", all=True)["bots"][:n]
        rows = []
        for k, (c, target) in enumerate(CASES):
            hs = heights[k]
            late = hs[TICKS // 2:]
            r = dict(case=c, target=target, max_height=round(max(hs), 2), late_mean=round(sum(late) / len(late), 2),
                     late_min=round(min(late), 2), late_max=round(max(late), 2), flips=flips[k],
                     sideways_speed=round((state[k]["x"] - x0[k]) / TICKS, 3), life_lost=life0[k] - state[k]["life"], dead_ticks=deaths[k])
            rows.append(r)
            print(f"{c:15s} target {target}  max {r['max_height']:6.2f}  second half {r['late_min']:6.2f}..{r['late_max']:6.2f} (mean {r['late_mean']:6.2f})  "
                  f"flips {flips[k]}  sideways {r['sideways_speed']:.3f} tiles/tick  life lost {r['life_lost']}  dead ticks {r['dead_ticks']}")
        (OUT / "gravity_measure.json").write_text(json.dumps(rows, indent=1))
    finally:
        games.stop(name)


if __name__ == "__main__":
    main()
