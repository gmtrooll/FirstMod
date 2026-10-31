"""What a grappling hook does for a bot, through the policy's interface (a hook press on one tick, aimed at the hook's
range in one of the 8 directions of the hook action). In the sky of a world: a floor 1 tile thick, the bot standing on
it, and a 3x3 block whose centre is D tiles from the bot's centre in direction K. Prints per case whether the hook
latched, how far the pull moved the bot, and where it stopped, next to what the planner assumes (latch when the block's
near edge is within the range; the pull stops with the body against the block).

    python -m navigate.hook_measure --loadout hook
"""

import argparse
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from terraria_mcp.game import GameManager  # noqa: E402

from navigate.env import LOADOUT_ROWS  # noqa: E402

DIRS = {0: "right", 1: "up-right", 2: "up", 3: "up-left", 4: "left"}  # PathDistanceField.HookDir index (action - 1)
DX = [1, 0.7071, 0, -0.7071, -1]
DY = [0, -0.7071, -1, -0.7071, 0]

SETUP = """int x0 = {x0}, y0 = {y0};
for (int x = x0 - 45; x <= x0 + 45; x++)
    for (int y = y0 - 45; y <= y0 + 2; y++) {{
        var t = Main.tile[x, y];
        t.ClearEverything();
        if (y == y0 + 1) {{ t.HasTile = true; t.TileType = TileID.Stone; }}
    }}
return 0;"""
BLOCK = """int bx = {bx}, by = {by}, x0 = {x0}, y0 = {y0};
for (int x = x0 - 45; x <= x0 + 45; x++)
    for (int y = y0 - 45; y <= y0; y++) Main.tile[x, y].ClearEverything();
for (int x = bx - 1; x <= bx + 1; x++)
    for (int y = by - 1; y <= by + 1; y++) {{ var t = Main.tile[x, y]; t.HasTile = true; t.TileType = TileID.Stone; }}
foreach (var p in Main.projectile) if (p.active && p.aiStyle == 7) p.Kill();
return 0;"""


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--loadout", default="hook")
    p.add_argument("--world", default="handmade")
    p.add_argument("--distances", nargs="+", type=float, default=[8, 14, 17, 18.5, 19.5, 21])
    p.add_argument("--port", type=int, default=7898)
    args = p.parse_args()
    row = LOADOUT_ROWS[args.loadout]
    rng = row.get("hook_range_tiles", 18.75)
    games = GameManager()
    name = "hook_measure"
    games.launch("server", world=args.world, name=name, bridge_port=args.port, extra_args=["-fidelity", "npc_spawns=0,liquids=0"])
    try:
        games.call(name, "pause")
        games.call(name, "execute", code="foreach (var npc in Main.npc) if (npc.active && !npc.townNPC) npc.active = false; return 0;")
        x0 = int(games.call(name, "execute", code="return Main.maxTilesX / 2 + 300;")["result"])
        y0 = int(games.call(name, "execute", code="return (int)(Main.worldSurface * 0.35);")["result"])
        games.call(name, "execute", code=SETUP.format(x0=x0, y0=y0))
        games.call(name, "spawn_bots", count=1, x=x0, y=y0 - 1, spread=0)
        bot = games.call(name, "state", all=True)["bots"][0]["player"]
        games.call(name, "execute", code=f"var p = Main.player[{bot}]; p.miscEquips[4].SetDefaults(ItemID.{row['hook']}); "
                                         "for (int i = 3; i < 8; i++) p.armor[i].TurnToAir(); "
                                         + "".join(f"p.armor[{3 + i}].SetDefaults(ItemID.{it}); " for i, it in enumerate(row["items"]))
                                         + "return 0;")
        print(f"{args.loadout}: planner range {rng} tiles (centre to hook)")
        for k, dname in DIRS.items():
            for d in args.distances:
                games.call(name, "teleport", bot=0, x=x0, y=y0 - 1)
                games.call(name, "step", ticks=10, timeout=60)
                s0 = games.call(name, "state", all=True)["bots"][0]
                cx, cy = s0["x"], s0["y"]  # tiles; the bot's centre
                bx, by = round(cx + DX[k] * d), round(cy + DY[k] * d)
                games.call(name, "execute", code=BLOCK.format(bx=bx, by=by, x0=x0, y0=y0))
                aim = {"x": cx + DX[k] * rng, "y": cy + DY[k] * rng}
                games.call(name, "input", bot=0, hook=True, aim=aim, ticks=1, wait=False)
                games.call(name, "step", ticks=1, timeout=60)
                latched, moved, path = False, 0.0, []
                for _ in range(40):
                    games.call(name, "step", ticks=2, timeout=60)
                    s = games.call(name, "state", all=True)["bots"][0]
                    hooks = int(games.call(name, "execute", code=f"int n = 0; foreach (var q in Main.projectile) if (q.active && q.aiStyle == 7 && q.owner == {bot} && q.ai[0] == 2f) n++; return n;")["result"])
                    latched |= hooks > 0
                    moved = max(moved, math.hypot(s["x"] - cx, s["y"] - cy))
                    path.append((s["x"], s["y"]))
                # nearest point of the block to the bot's centre, and where the planner expects the pull to stop
                near = max(abs(bx - cx), abs(by - cy)) - 1.5 if k in (0, 2, 4) else math.hypot(bx - cx, by - cy) - 1.5 * math.sqrt(2)
                expect = near <= rng
                ex, ey = path[-1]
                print(f"{dname:9s} block at {d:5.1f} (near edge {near:5.1f}): latched {latched!s:5s} (planner {expect!s:5s}), "
                      f"pulled {moved:5.1f} tiles, stopped at ({ex - cx:+5.1f}, {ey - cy:+5.1f})", flush=True)
                games.call(name, "execute", code=f"Main.player[{bot}].RemoveAllGrapplingHooks(); return 0;")
    finally:
        games.stop(name)


if __name__ == "__main__":
    main()
