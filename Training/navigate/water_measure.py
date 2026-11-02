"""Water gear for the planner's swim and water-walk rules (PathDistanceField swimJumpTiles, waterWalk), measured as
the policy acts (inputs held for 4-tick decisions) in the `handmade` world (not saved), like navigate.liquid_jump.

Swimming: pools 4 wide and D deep, walls well above the surface; every bot of a depth starts on its pool floor (bots
pass through each other). Patterns:
  hold      jump held the whole time;
  mash      jump pressed one decision, released one, repeated (a Flipper stroke needs a fresh press);
  swim_out  mash while wet, then hold until the apex, release one decision, hold again (the extra jumps).
Prints the highest rise of the body above the pool's surface (tiles); the planner's swim_jump_tiles is the best
pattern's rise rounded down (feet cells above the top wet one).

Water walking: lanes of liquid 40 wide and 6 deep, flush with the ground on both sides; bots start on the left
ground and hold right (walk) or hold right and jump over the lane's middle (jump: rise above the surface).

    python -m navigate.water_measure
Writes results/training/water_measure.json.
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from terraria_mcp.game import GameManager  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "results" / "training"
DECISION = 4
FLOOR = 340
TOP = 262
X0 = 300
DEPTHS = [4, 12]
POOL_W = 4
SWIM = {  # name: (items, buffs)
    "none": ([], []),
    "flipper": (["Flipper"], []),
    "flipper_potion": ([], ["Flipper"]),
    "diving_gear": (["DivingGear"], []),
    "frog_flipper": (["FrogFlipper"], []),
    "neptune": (["NeptunesShell"], []),
    "flipper_tsunami": (["Flipper", "TsunamiInABottle"], []),
    "neptune_tsunami": (["NeptunesShell", "TsunamiInABottle"], []),
    "tsunami": (["TsunamiInABottle"], []),
}
PATTERNS = ["hold", "mash", "swim_out"]
LANE_W, LANE_D, LAND = 40, 6, 12
LIQUIDS = {"water": 0, "lava": 1, "honey": 2}  # LiquidID
WALK = {
    "none": ([], []),
    "water_walking_boots": (["WaterWalkingBoots"], []),
    "obsidian_ww_boots": (["ObsidianWaterWalkingBoots"], []),
    "lava_waders": (["LavaWaders"], []),
    "water_walking_potion": ([], ["WaterWalking"]),
}
SWIM_TICKS, WALK_TICKS = 300, 260


def build_code():
    lines = ["void Solid(int x0, int y0, int x1, int y1) { for (int x = x0; x <= x1; x++) for (int y = y0; y <= y1; y++) { var t = Main.tile[x, y]; t.ClearEverything(); t.ResetToType(TileID.GrayBrick); } }",
             "void Air(int x0, int y0, int x1, int y1) { for (int x = x0; x <= x1; x++) for (int y = y0; y <= y1; y++) Main.tile[x, y].ClearEverything(); }",
             "void Liquid(int x0, int y0, int x1, int y1, int type) { for (int x = x0; x <= x1; x++) for (int y = y0; y <= y1; y++) { var t = Main.tile[x, y]; t.LiquidType = type; t.LiquidAmount = 255; } }"]
    x_end = lanes_x(len(LIQUIDS))
    lines.append(f"Air({X0}, {TOP}, {x_end}, {FLOOR - 1}); Solid({X0}, {FLOOR}, {x_end}, {FLOOR + 2});")
    for i, d in enumerate(DEPTHS):
        x = pool_x(i)
        lines.append(f"Solid({x - 1}, {TOP}, {x - 1}, {FLOOR - 1}); Solid({x + POOL_W}, {TOP}, {x + POOL_W}, {FLOOR - 1});")
        lines.append(f"Liquid({x}, {FLOOR - d}, {x + POOL_W - 1}, {FLOOR - 1}, 0);")
    for i, liquid in enumerate(LIQUIDS):
        x = lanes_x(i)
        lines.append(f"Solid({x}, {FLOOR - LANE_D}, {x + LAND - 1}, {FLOOR - 1}); Solid({x + LAND + LANE_W}, {FLOOR - LANE_D}, {x + 2 * LAND + LANE_W - 1}, {FLOOR - 1});")
        lines.append(f"Liquid({x + LAND}, {FLOOR - LANE_D}, {x + LAND + LANE_W - 1}, {FLOOR - 1}, {LIQUIDS[liquid]});")
        lines.append(f"Solid({x + 2 * LAND + LANE_W}, {TOP}, {x + 2 * LAND + LANE_W}, {FLOOR - 1});")
    lines.append(f"WorldGen.RangeFrame({X0}, {TOP}, {x_end}, {FLOOR + 3});")
    lines.append("return \"built\";")
    return "\n".join(lines)


def pool_x(i):
    return X0 + 2 + i * (POOL_W + 3)


def lanes_x(i):
    return pool_x(len(DEPTHS)) + 2 + i * (2 * LAND + LANE_W + 2)


def equip_code(player, items, buffs):
    names = ", ".join(f"\"{it}\"" for it in items)
    bnames = ", ".join(f"\"{b}\"" for b in buffs)
    return (f"var p = Main.player[{player}]; var names = new string[] {{ {names} }}; var buffs = new string[] {{ {bnames} }};\n"
            "for (int i = 0; i < 5; i++) { int id = 0; if (i < names.Length && !ItemID.Search.TryGetId(names[i], out id)) throw new System.Exception(\"unknown item \" + names[i]); p.armor[3 + i].SetDefaults(id); }\n"
            "foreach (var b in buffs) { if (!BuffID.Search.TryGetId(b, out int id)) throw new System.Exception(\"unknown buff \" + b); p.AddBuff(id, 216000, true); }\n"
            "p.statLifeMax = 500; p.statLife = 500; return 0;")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", type=int, default=7896)
    args = p.parse_args()
    swim = [dict(kind="swim", depth=d, loadout=l, pattern=pt) for d in DEPTHS for l in SWIM for pt in PATTERNS]
    walk = [dict(kind="walk", liquid=lq, loadout=l, pattern=pt) for lq in LIQUIDS for l in WALK for pt in ("walk", "jump")]
    cases = swim + walk
    n = len(cases)
    games = GameManager()
    name = "water_measure"
    games.launch("server", world="handmade", name=name, bridge_port=args.port, extra_args=["-fidelity", "npc_spawns=0"])
    try:
        games.call(name, "pause")
        print(games.call(name, "execute", code=build_code(), timeout=120)["result"])
        games.call(name, "execute", code="foreach (var npc in Main.npc) if (npc.active && !npc.townNPC) npc.active = false; return 0;")
        games.call(name, "spawn_bots", count=n, x=X0 + 3, y=FLOOR - 2, spread=0)
        bots = games.call(name, "state", all=True)["bots"]
        assert len(bots) >= n, f"{len(bots)} bots for {n} cases"

        def place(k, c):
            if c["kind"] == "swim":
                games.call(name, "teleport", bot=k, x=pool_x(DEPTHS.index(c["depth"])) + 2.0, y=FLOOR - 1.4)
            else:
                games.call(name, "teleport", bot=k, x=lanes_x(list(LIQUIDS).index(c["liquid"])) + 4.5, y=FLOOR - LANE_D - 1.4)

        for k, c in enumerate(cases):
            table = SWIM if c["kind"] == "swim" else WALK
            games.call(name, "execute", code=equip_code(bots[k]["player"], *table[c["loadout"]]))
        for _ in range(2):  # land and settle (the liquid too)
            for k, c in enumerate(cases):
                place(k, c)
            games.call(name, "step", ticks=40, timeout=60)
        state = games.call(name, "state", all=True)["bots"][:n]
        start = [s["y"] for s in state]
        best = list(start)
        phase = ["wet"] * n  # swim_out: wet -> out (holding) -> released -> again
        wet_ever = [False] * n
        jumped_at = [None] * n
        far_x = [s["x"] for s in state]
        for t in range(max(SWIM_TICKS, WALK_TICKS)):
            state = games.call(name, "state", all=True)["bots"][:n]
            d = t // DECISION
            for k, (c, s) in enumerate(zip(cases, state)):
                best[k] = min(best[k], s["y"])
                far_x[k] = max(far_x[k], s["x"])
                if c["kind"] == "swim":
                    if c["pattern"] == "hold":
                        jump = True
                    elif c["pattern"] == "mash":
                        jump = d % 2 == 0
                    else:
                        if phase[k] == "wet":
                            jump = d % 2 == 0
                            if not s["wet"] and t % DECISION == 0:
                                phase[k], jump = "out", True
                        elif phase[k] == "out":
                            jump = True
                            if s["vy"] >= 0 and t % DECISION == 0:
                                phase[k], jump = "released", False
                        elif phase[k] == "released":
                            jump = t % DECISION != 0
                            if t % DECISION == 0:
                                phase[k], jump = "again", True
                        else:
                            jump = True
                    games.call(name, "input", bot=k, jump=jump, ticks=1, wait=False)
                else:
                    wet_ever[k] |= s["wet"] or s["lava"]
                    mid = lanes_x(list(LIQUIDS).index(c["liquid"])) + LAND + LANE_W / 2
                    if c["pattern"] == "jump" and jumped_at[k] is None and s["x"] >= mid and t % DECISION == 0:
                        jumped_at[k] = (t, s["y"])
                        best[k] = s["y"]
                    games.call(name, "input", bot=k, right=True, jump=jumped_at[k] is not None, ticks=1, wait=False)
            games.call(name, "step", ticks=1, timeout=30)
        state = games.call(name, "state", all=True)["bots"][:n]
        for k, (c, s) in enumerate(zip(cases, state)):
            if c["kind"] == "swim":
                c["rise_above_surface"] = round(start[k] - best[k] - c["depth"], 2)
                print(f"swim depth {c['depth']:2d} {c['loadout']:16s} {c['pattern']:8s} rise above surface {c['rise_above_surface']:6.2f}")
            else:
                lane = lanes_x(list(LIQUIDS).index(c["liquid"]))
                c.update(crossed=far_x[k] >= lane + LAND + LANE_W + 1, wet=wet_ever[k], dead=s["dead"], life=s["life"])
                if c["pattern"] == "jump":
                    c["rise_above_surface"] = round(jumped_at[k][1] - best[k], 2) if jumped_at[k] else None
                print(f"walk {c['liquid']:5s} {c['loadout']:20s} {c['pattern']:4s} crossed {c['crossed']!s:5s} wet {c['wet']!s:5s} "
                      f"dead {c['dead']!s:5s} life {c['life']:3d} rise {c.get('rise_above_surface')}")
        (OUT / "water_measure.json").write_text(json.dumps(cases, indent=1))
    finally:
        games.stop(name)


if __name__ == "__main__":
    main()
