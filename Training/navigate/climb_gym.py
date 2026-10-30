"""Climbing gym worlds (Oct 30): single walls and shafts, which natural worlds rarely ask a route to climb. navigate_v6
solves 95% of gym_02's climb routes (course walls and shafts) but only 46% of the natural ones, no better than
navigate_v5 that never trained with climbing gear. The natural failures stop at the foot of a single wall, the hard case
of navigate.climb_measure (3-4 decisions of jump hold, pressing back toward the wall after each wall jump).

Built as navigate.gym builds its chasm gyms: a small world filled with rock, courses carved in three bands (surface,
underground, cavern), separated by rock, so the usual scenario tools work on it unchanged. Each course, mirrored at
random (the climb faces left or right):
  wall:  a lower floor (run-up 6-30), then a single rock face H = 8-60 tiles high and the upper floor beyond it
         (10-20 long); open air 15 tiles above the upper floor, H + 15 above the lower one.
  shaft: a shaft 2-6 wide and H = 10-60 deep, its bottom the lower floor, opening onto an upper floor 8-20 long on
         each side.

    python -m navigate.climb_gym --world gym_03 --seed 5301      # create the world, build the courses, save
Then the usual sets (terraria_mcp.scenarios, reach_sets, height_sets, gap_sets, climb_sets). Writes
Training/scenarios/<world>_courses.json.
"""

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from terraria_mcp.game import GameManager  # noqa: E402
from terraria_mcp.scenarios import SCENARIO_DIR  # noqa: E402

HEAD = 15                   # open rows above the upper floor
H_MAX = 60
MARGIN = 60
BAND_GAP = H_MAX + HEAD + 20   # rows between band floors (lower floor to the next band's lower floor)


def course(rng, x):
    if rng.random() < 0.6:
        c = {"kind": "wall", "x0": x, "h": rng.randint(8, H_MAX), "run": rng.randint(6, 30), "top": rng.randint(10, 20),
             "mirror": rng.random() < 0.5}
        return c, x + 1 + c["run"] + c["top"] + 1
    c = {"kind": "shaft", "x0": x, "h": rng.randint(10, H_MAX), "width": rng.randint(2, 6), "left": rng.randint(8, 20),
         "right": rng.randint(8, 20), "mirror": False}
    return c, x + 1 + c["left"] + c["width"] + c["right"] + 1


def course_code(c, floor):
    """C# lines carving one course into rock; `floor` is the band's lower floor row (feet stand on row floor - 1)."""
    x0, h = c["x0"], c["h"]
    up = floor - h                       # the upper floor's row
    top = up - HEAD
    if c["kind"] == "wall":
        run, w = c["run"], c["top"]
        if not c["mirror"]:              # lower floor on the left, the face at column x0 + 1 + run
            low, high = (x0 + 1, x0 + run), (x0 + 1 + run, x0 + run + w)
        else:
            high, low = (x0 + 1, x0 + w), (x0 + 1 + w, x0 + w + run)
        return [f"Air({low[0]}, {top}, {low[1]}, {floor - 1});", f"Air({high[0]}, {top}, {high[1]}, {up - 1});"]
    left, w, right = c["left"], c["width"], c["right"]
    sx = x0 + 1 + left
    return [f"Air({x0 + 1}, {top}, {x0 + left + w + right}, {up - 1});", f"Air({sx}, {up}, {sx + w - 1}, {floor - 1});"]


def build(world, seed, port):
    rng = random.Random(seed)
    games = GameManager()
    print(games.create_world(world, size="small", seed=str(seed)), flush=True)
    name = f"cgym_{world}"
    games.launch("server", world=world, name=name, bridge_port=port, extra_args=["-fidelity", "npc_spawns=0"])
    try:
        max_x, max_y, surface, rock, underworld = games.call(name, "execute", code="return new[] { Main.maxTilesX, Main.maxTilesY, (int)Main.worldSurface, (int)Main.rockLayer, Main.UnderworldLayer };")["result"]
        floors = {"surface": surface - 8}
        floors["underground"] = max((surface + rock) // 2 + 4, floors["surface"] + BAND_GAP)
        floors["cavern"] = max(rock + 120, floors["underground"] + BAND_GAP)
        assert floors["underground"] < rock and floors["cavern"] + 20 < underworld and floors["surface"] - H_MAX - HEAD - 12 > 50, (floors, surface, rock)
        helpers = [
            "void Rock(int x0, int y0, int x1, int y1) { for (int x = x0; x <= x1; x++) for (int y = y0; y <= y1; y++) { var t = Main.tile[x, y]; t.ClearEverything(); t.ResetToType(TileID.Stone); } }",
            "void Air(int x0, int y0, int x1, int y1) { for (int x = x0; x <= x1; x++) for (int y = y0; y <= y1; y++) Main.tile[x, y].ClearEverything(); }",
        ]
        y_top, y_bottom = 45, underworld - 1   # all rock first (as navigate.gym: no natural terrain to stand on)
        for y in range(y_top, y_bottom + 1, 60):
            games.call(name, "execute", timeout=300, code="\n".join(helpers[:1] + [f"Rock({MARGIN - 20}, {y}, {max_x - MARGIN + 20}, {min(y + 59, y_bottom)});", "return 0;"]))
        courses = []
        for layer, floor in floors.items():
            x, lines = MARGIN, list(helpers)
            while True:
                c, nx = course(rng, x)
                if nx > max_x - MARGIN:
                    break
                c.update(layer=layer, floor=floor)
                lines += course_code(c, floor)
                courses.append(c)
                x = nx
            lines += [f"WorldGen.RangeFrame({MARGIN}, {floor - H_MAX - HEAD - 5}, {max_x - MARGIN}, {floor + 5});", "return \"built\";"]
            print(layer, games.call(name, "execute", timeout=300, code="\n".join(lines))["result"],
                  sum(1 for c in courses if c["layer"] == layer), "courses", flush=True)
        games.call(name, "execute", code="int k = 0; foreach (var npc in Main.npc) if (npc.active) { npc.active = false; k++; } return k;")
    finally:
        games.stop(name, save=True)
    (SCENARIO_DIR / f"{world}_courses.json").write_text(json.dumps({"seed": seed, "floors": floors, "courses": courses}, indent=1))
    kinds = {k: sum(1 for c in courses if c["kind"] == k) for k in ("wall", "shaft")}
    print(f"{world}: {len(courses)} courses {kinds}, floors {floors}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--world", required=True)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--port", type=int, default=7893)
    args = p.parse_args()
    build(args.world, args.seed, args.port)


if __name__ == "__main__":
    main()
