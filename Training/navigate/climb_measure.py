"""What climbing gear lets a bot do, driven through the policy's own interface: one input per 4-tick decision, jump released
for a decision before it can be pressed again. Answers the questions the planner's wall rule depends on (Oct 29):

  - can a single wall be climbed by wall jumps, or does each jump's push away (3 px/tick, Player.cs:19604) lose it;
  - how fast shafts 2-6 tiles wide are climbed, with one climbing item (wall slide 0.5 px/tick) and two (cling);
  - whether sliding down a 60-tile wall is safe (the slide resets fallStart, Player.cs:20210 and 20244). Slide bots
    hold toward the wall and down (4 px/tick; without down one item slides at 0.5 px/tick, about 1,900 ticks for 60
    tiles, and two items cling). They are traced every tick: a bot that dies is respawned where it died within about
    3 ticks (BotManagerSystem), so only the lowest life seen shows a death.

Each wall bot jumps whenever it stands or slides and has released jump, holds the jump for H decisions (H = 1-4, one
bot per H), and presses toward the wall: always the wall on the right for the single wall; in a shaft the side it is
moving to after a wall jump. Built in the `handmade` world right of the other measurement structures (x 1800-1950, rows
590-702; the world is not saved). Writes results/training/climb_measure.json.

    python -m navigate.climb_measure
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from terraria_mcp.game import GameManager  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "results" / "training" / "climb_measure.json"
FLOOR, WALL_TOP, AIR_TOP, X0, X1 = 700, 620, 590, 1795, 1950
WALL_X = 1830                                  # single wall: solid column, open floor to its left
SHAFTS = [(w, 1845 + 15 * k) for k, w in enumerate([2, 3, 4, 5, 6])]   # (inner width, left wall x)
LOADOUTS = [("none", []), ("claws", ["ClimbingClaws"]), ("tiger", ["TigerClimbingGear"]),
            ("tiger_tsunami", ["TigerClimbingGear", "TsunamiInABottle"])]
HOLDS = [1, 2, 3, 4]
DECISIONS, FRAME = 150, 4
SLIDE_DROP, SLIDE_TICKS = 60, 400             # slide bots start this many tiles above the floor, against the wall


def build_code():
    lines = ["void Solid(int x0, int y0, int x1, int y1) { for (int x = x0; x <= x1; x++) for (int y = y0; y <= y1; y++) { var t = Main.tile[x, y]; t.ClearEverything(); t.ResetToType(TileID.GrayBrick); } }",
             "void Air(int x0, int y0, int x1, int y1) { for (int x = x0; x <= x1; x++) for (int y = y0; y <= y1; y++) Main.tile[x, y].ClearEverything(); }",
             f"Air({X0}, {AIR_TOP}, {X1}, {FLOOR - 1}); Solid({X0}, {FLOOR}, {X1}, {FLOOR + 2});",
             f"Solid({X0}, {AIR_TOP}, {X0}, {FLOOR - 1}); Solid({X1}, {AIR_TOP}, {X1}, {FLOOR - 1});",
             f"Solid({WALL_X}, {WALL_TOP}, {WALL_X + 2}, {FLOOR - 1});"]
    for w, x in SHAFTS:
        lines.append(f"Solid({x}, {WALL_TOP}, {x}, {FLOOR - 1}); Solid({x + w + 1}, {WALL_TOP}, {x + w + 1}, {FLOOR - 1});")
    lines += [f"WorldGen.RangeFrame({X0}, {AIR_TOP}, {X1}, {FLOOR + 2});", "return \"built\";"]
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", type=int, default=7894)
    args = p.parse_args()
    # (name, start x, fixed dir). teleport puts the body's centre at the middle of tile (x, y); the body is 20 px wide,
    # so beside the wall the centre is at most WALL_X - 1.125
    geoms = [("wall", WALL_X - 1.2, 1)] + [(f"shaft{w}", x + 0.5 + w / 2, 0) for w, x in SHAFTS]
    walls = [(g, lo, h) for g in geoms for lo in LOADOUTS for h in HOLDS]
    slides = [(lo, True) for lo in LOADOUTS]
    nb = len(walls) + len(slides)
    games = GameManager()
    name = "climb_measure"
    games.launch("server", world="handmade", name=name, bridge_port=args.port, extra_args=["-fidelity", "npc_spawns=0,liquids=0"])
    try:
        games.call(name, "pause")
        print(games.call(name, "execute", code=build_code(), timeout=120)["result"])
        games.call(name, "execute", code="foreach (var npc in Main.npc) if (npc.active && !npc.townNPC) npc.active = false; return 0;")
        games.call(name, "spawn_bots", count=nb, x=WALL_X - 5, y=FLOOR - 2, spread=0)
        bots = games.call(name, "state", all=True)["bots"][:nb]
        assert len(bots) == nb, f"{len(bots)} bots for {nb}"
        items = [lo[1] for _, lo, _ in walls] + [lo[1] for lo, _ in slides]
        for k in range(nb):
            ids = ", ".join(f"\"{it}\"" for it in items[k])
            games.call(name, "execute", code=(
                f"var p = Main.player[{bots[k]['player']}]; var names = new string[] {{ {ids} }};\n"
                "for (int i = 0; i < 5; i++) { int id = 0; if (i < names.Length && !ItemID.Search.TryGetId(names[i], out id)) throw new System.Exception(\"unknown item \" + names[i]); p.armor[3 + i].SetDefaults(id); }\n"
                "return 0;"))

        def place():
            for k, (g, _, _) in enumerate(walls):
                games.call(name, "teleport", bot=k, x=g[1], y=FLOOR - 2)
            for j in range(len(slides)):
                games.call(name, "teleport", bot=len(walls) + j, x=WALL_X - 1.2, y=FLOOR - 2)
        place()
        games.call(name, "step", ticks=20, timeout=60)
        place()
        players = "var ids = new int[] { " + ", ".join(str(b["player"]) for b in bots) + " };\n"
        spiked = games.call(name, "execute", code=players + "return ids.Select(i => Main.player[i].spikedBoots).ToArray();")["result"]
        rise = [0.0] * len(walls)
        reached = [{} for _ in walls]           # height -> first decision
        jumps = [0] * len(walls)                # wall jumps (jump pressed while sliding)
        hold, last_jump = [0] * nb, [False] * nb
        dirs = [g[2] or 1 for g, _, _ in walls]
        for d in range(DECISIONS):
            state = games.call(name, "state", all=True)["bots"][:nb]
            sliding = games.call(name, "execute", code=players + "return ids.Select(i => Main.player[i].sliding).ToArray();")["result"]
            for k, (g, lo, h) in enumerate(walls):
                s = state[k]
                height = FLOOR - s["y"] - 21 / 16  # feet above the floor (state y is the centre, 21 px above the feet)
                rise[k] = max(rise[k], height)
                for mark in (10, 20, 40, 58):
                    if height >= mark and mark not in reached[k]:
                        reached[k][mark] = d
                if not g[2] and not sliding[k] and abs(s["vx"]) > 0.5:
                    dirs[k] = 1 if s["vx"] > 0 else -1      # shaft: keep pressing the way the last wall jump sent it
                if hold[k] > 0:
                    jump, hold[k] = True, hold[k] - 1
                elif last_jump[k]:
                    jump = False                            # the game needs a release before the next jump
                elif s["on_ground"] or sliding[k]:
                    jump, hold[k] = True, h - 1
                    jumps[k] += bool(sliding[k])
                else:
                    jump = False
                last_jump[k] = jump
                games.call(name, "input", bot=k, right=dirs[k] > 0, left=dirs[k] < 0, jump=jump, ticks=FRAME, wait=False)
            games.call(name, "step", ticks=FRAME, timeout=30)
        # slides, after the climbs: spawn immunity cleared, every tick traced
        sk = range(len(walls), nb)
        for k in sk:
            games.call(name, "teleport", bot=k, x=WALL_X - 1.2, y=FLOOR - SLIDE_DROP)
        games.call(name, "execute", code=players + "foreach (int i in ids.Skip(" + str(len(walls)) + ")) { var p = Main.player[i]; p.immune = false; p.immuneTime = 0; p.statLife = p.statLifeMax2; } return 0;")
        min_life = {k: 10 ** 6 for k in sk}
        died, landed, slid = {k: False for k in sk}, {k: None for k in sk}, {k: 0 for k in sk}
        for tick in range(SLIDE_TICKS):
            state = games.call(name, "state", all=True)["bots"][:nb]
            sl = games.call(name, "execute", code=players + "return ids.Select(i => Main.player[i].sliding).ToArray();")["result"]
            for k in sk:
                s = state[k]
                min_life[k] = min(min_life[k], s["life"])
                died[k] |= s["dead"] or s["life"] <= 0
                slid[k] += bool(sl[k])
                if landed[k] is None and FLOOR - s["y"] - 21 / 16 < 0.1:
                    landed[k] = tick
                games.call(name, "input", bot=k, right=True, down=True, ticks=1, wait=False)
            games.call(name, "step", ticks=1, timeout=30)
    finally:
        games.stop(name)
    out = {"decisions": DECISIONS, "frame_skip": FRAME, "walls": [], "slides": []}
    for k, (g, lo, h) in enumerate(walls):
        row = {"geometry": g[0], "loadout": lo[0], "spiked_boots": spiked[k], "hold": h, "max_rise": round(rise[k], 1),
               "first_decision_at": reached[k], "wall_jumps": jumps[k]}
        out["walls"].append(row)
    for j, (lo, _) in enumerate(slides):
        k = len(walls) + j
        out["slides"].append({"loadout": lo[0], "down": True, "landed_at_tick": landed[k], "sliding_ticks": slid[k],
                              "lowest_life": min_life[k], "died": died[k]})
    OUT.write_text(json.dumps(out, indent=1))
    print(f"{'geometry':8s} {'loadout':14s} " + " ".join(f"H={h}: rise (jumps) to40" for h in HOLDS))
    for g in geoms:
        for lo in LOADOUTS:
            cells = [r for r in out["walls"] if r["geometry"] == g[0] and r["loadout"] == lo[0]]
            print(f"{g[0]:8s} {lo[0]:14s} " + "  ".join(f"{r['max_rise']:5.1f} ({r['wall_jumps']:3d}) {r['first_decision_at'].get(40, '-'):>4}" for r in cells))
    for r in out["slides"]:
        print(f"slide {SLIDE_DROP} tiles holding down, {r['loadout']:14s}: landed at tick {r['landed_at_tick']}, "
              f"{r['sliding_ticks']} ticks sliding, lowest life {r['lowest_life']}, died {r['died']}")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
