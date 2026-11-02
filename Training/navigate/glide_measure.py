"""Slow falls for the planner (step 3 of the Nov 1 plan: Featherfall): how far a falling player travels sideways per tile
of descent, by gear and held keys, as the policy acts (inputs held for 4-tick decisions). In the `handmade` world (not
saved): a ledge DROP tiles above a long floor; every bot runs right off the ledge (bots pass through each other).

Player.cs:25835 and 26181: with slowFall (Featherfall potion) gravity is a third and the fall speed at most a third of
maxFall, a tenth with up held (when falling faster than maxFall / 5); holding down cancels it. No fall damage
(fallStart resets every tick, Player.cs:24391).

    python -m navigate.glide_measure
Prints, per case, the sideways travel after 5, 10, 20 and 40 tiles of descent, the landing distance, and life lost;
writes results/training/glide_measure.json.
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
FLOOR = 340
DROP = 50
TOP = FLOOR - DROP - 12
X0, LEDGE, RUN = 300, 12, 300   # ledge columns X0..X0+LEDGE-1 at row FLOOR-DROP; open floor beyond for RUN columns
CASES = {  # name: (items, buffs, keys held while falling)
    "none": ([], [], ""),
    "featherfall": ([], ["Featherfall"], ""),
    "featherfall_up": ([], ["Featherfall"], "up"),
    "featherfall_down": ([], ["Featherfall"], "down"),
    "featherfall_hermes_up": (["HermesBoots"], ["Featherfall"], "up"),
    "horseshoe": (["LuckyHorseshoe"], [], ""),
    "wings_jump": (["CreativeWings"], [], "jump"),
}
DEPTHS = [5, 10, 20, 40]
TICKS = 900


def build_code():
    return "\n".join([
        "void Solid(int x0, int y0, int x1, int y1) { for (int x = x0; x <= x1; x++) for (int y = y0; y <= y1; y++) { var t = Main.tile[x, y]; t.ClearEverything(); t.ResetToType(TileID.GrayBrick); } }",
        "void Air(int x0, int y0, int x1, int y1) { for (int x = x0; x <= x1; x++) for (int y = y0; y <= y1; y++) Main.tile[x, y].ClearEverything(); }",
        f"Air({X0}, {TOP}, {X0 + LEDGE + RUN}, {FLOOR - 1}); Solid({X0}, {FLOOR}, {X0 + LEDGE + RUN}, {FLOOR + 2});",
        f"Solid({X0}, {FLOOR - DROP}, {X0 + LEDGE - 1}, {FLOOR - 1}); Solid({X0 - 1}, {TOP}, {X0 - 1}, {FLOOR});",
        f"WorldGen.RangeFrame({X0 - 2}, {TOP}, {X0 + LEDGE + RUN + 1}, {FLOOR + 3});",
        "return \"built\";"])


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", type=int, default=7896)
    args = p.parse_args()
    names = list(CASES)
    n = len(names)
    games = GameManager()
    name = "glide_measure"
    games.launch("server", world="handmade", name=name, bridge_port=args.port, extra_args=["-fidelity", "npc_spawns=0"])
    try:
        games.call(name, "pause")
        print(games.call(name, "execute", code=build_code(), timeout=120)["result"])
        games.call(name, "execute", code="foreach (var npc in Main.npc) if (npc.active && !npc.townNPC) npc.active = false; return 0;")
        games.call(name, "spawn_bots", count=n, x=X0 + 3, y=FLOOR - DROP - 2, spread=0)
        bots = games.call(name, "state", all=True)["bots"]
        for k, c in enumerate(names):
            items, buffs, _ = CASES[c]
            games.call(name, "execute", code=equip_code(bots[k]["player"], items, buffs))
        for _ in range(2):
            for k in range(n):
                games.call(name, "teleport", bot=k, x=X0 + 2.0, y=FLOOR - DROP - 1.4)
            games.call(name, "step", ticks=40, timeout=60)
        state = games.call(name, "state", all=True)["bots"][:n]
        y0 = [s["y"] for s in state]
        edge = X0 + LEDGE
        at = [{} for _ in range(n)]
        land = [None] * n
        life0 = [s["life"] for s in state]
        for t in range(TICKS):
            state = games.call(name, "state", all=True)["bots"][:n]
            for k, (c, s) in enumerate(zip(names, state)):
                fallen = s["y"] - y0[k]
                for d in DEPTHS:
                    if d not in at[k] and fallen >= d:
                        at[k][d] = round(s["x"] - edge, 2)
                if land[k] is None and fallen > 2 and s["on_ground"]:
                    land[k] = (round(s["x"] - edge, 2), t)
                keys = CASES[c][2]
                off = s["x"] > edge + 0.6
                if land[k] is not None:
                    games.call(name, "input", bot=k, ticks=1, wait=False)
                else:
                    games.call(name, "input", bot=k, right=True, up=off and keys == "up", down=off and keys == "down",
                               jump=off and keys == "jump" and (t // DECISION) % 8 != 0, ticks=1, wait=False)
            games.call(name, "step", ticks=1, timeout=30)
        state = games.call(name, "state", all=True)["bots"][:n]
        rows = []
        for k, c in enumerate(names):
            r = dict(case=c, sideways_at=at[k], landing=land[k][0] if land[k] else None, landing_tick=land[k][1] if land[k] else None,
                     life_lost=life0[k] - state[k]["life"], dead=state[k]["dead"])
            rows.append(r)
            print(f"{c:22s} sideways at {DEPTHS} tiles down: {[at[k].get(d) for d in DEPTHS]}  landing {r['landing']} "
                  f"(tick {r['landing_tick']})  life lost {r['life_lost']}  dead {r['dead']}")
        (OUT / "glide_measure.json").write_text(json.dumps(rows, indent=1))
    finally:
        games.stop(name)


if __name__ == "__main__":
    main()
