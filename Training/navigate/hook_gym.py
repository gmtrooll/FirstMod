"""Grappling hook gym worlds (Oct 31): courses where a hook is the way across or up, which natural worlds rarely ask for.

Built as navigate.climb_gym builds its climbing gyms: a small world filled with rock, courses carved in three bands
(surface, underground, cavern), separated by rock, so the usual scenario tools work on it unchanged. Each course,
mirrored at random:
  roof:  a run-up floor (6-20), a chasm W = 10-30 wide and DEPTH deep (a fall to its bottom is deadly without gear),
         and a landing floor (10-20) at the run-up's height +-4, all under a rock roof R = 6-14 tiles above the run-up
         floor. The hook goes up and forward into the roof, and again from where the pull stops.
  cliff: a lower floor (8-25), a single rock face H = 8-20 high and the upper floor beyond it (10-20); open air 15
         tiles above the upper floor. A diagonal hook clears the lip from below up to about 13 tiles, higher after a jump.
  shaft: a shaft 3-6 wide and H = 15-40 deep, its bottom the lower floor, opening onto an upper floor 8-20 long on each
         side; the hook climbs it by the walls.

    python -m navigate.hook_gym --world gym_05 --seed 5501      # create the world, build the courses, save
Then the usual sets (terraria_mcp.scenarios, reach_sets, height_sets, gap_sets, hook_sets). Writes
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

HEAD = 15                   # open rows above an upper floor
DEPTH = 40                  # roof chasms
H_MAX = 40
MARGIN = 60
BAND_GAP = H_MAX + HEAD + DEPTH + 20   # rows between band floors


def course(rng, x):
    r = rng.random()
    if r < 0.5:
        c = {"kind": "roof", "x0": x, "run": rng.randint(6, 20), "width": rng.randint(10, 30), "land": rng.randint(10, 20),
             "dh": rng.randint(-4, 4), "roof": rng.randint(6, 14), "mirror": rng.random() < 0.5}
        return c, x + 1 + c["run"] + c["width"] + c["land"] + 1
    if r < 0.75:
        c = {"kind": "cliff", "x0": x, "h": rng.randint(8, 20), "run": rng.randint(8, 25), "top": rng.randint(10, 20),
             "mirror": rng.random() < 0.5}
        return c, x + 1 + c["run"] + c["top"] + 1
    c = {"kind": "shaft", "x0": x, "h": rng.randint(15, H_MAX), "width": rng.randint(3, 6), "left": rng.randint(8, 20),
         "right": rng.randint(8, 20), "mirror": False}
    return c, x + 1 + c["left"] + c["width"] + c["right"] + 1


def course_code(c, floor):
    """C# lines carving one course into rock; `floor` is the band's floor row (feet stand on row floor - 1)."""
    x0 = c["x0"]
    if c["kind"] == "roof":
        run, w, land, dh, roof = c["run"], c["width"], c["land"], c["dh"], c["roof"]
        far = floor - dh                 # the landing floor's row (dh > 0: higher)
        top = min(floor, far) - roof
        if not c["mirror"]:
            a, chasm, b = (x0 + 1, x0 + run), (x0 + run + 1, x0 + run + w), (x0 + run + w + 1, x0 + run + w + land)
        else:
            b, chasm, a = (x0 + 1, x0 + land), (x0 + land + 1, x0 + land + w), (x0 + land + w + 1, x0 + land + w + run)
        return [f"Air({a[0]}, {top}, {a[1]}, {floor - 1});", f"Air({chasm[0]}, {top}, {chasm[1]}, {floor + DEPTH - 1});",
                f"Air({b[0]}, {top}, {b[1]}, {far - 1});"]
    h = c["h"]
    up = floor - h                       # the upper floor's row
    top = up - HEAD
    if c["kind"] == "cliff":
        run, w = c["run"], c["top"]
        if not c["mirror"]:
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
    name = f"hgym_{world}"
    games.launch("server", world=world, name=name, bridge_port=port, extra_args=["-fidelity", "npc_spawns=0"])
    try:
        max_x, max_y, surface, rock, underworld = games.call(name, "execute", code="return new[] { Main.maxTilesX, Main.maxTilesY, (int)Main.worldSurface, (int)Main.rockLayer, Main.UnderworldLayer };")["result"]
        floors = {"surface": surface - 8 - DEPTH}
        floors["underground"] = max((surface + rock) // 2 - 10, floors["surface"] + BAND_GAP)
        floors["cavern"] = max(rock + 100, floors["underground"] + BAND_GAP)
        assert floors["cavern"] + DEPTH + 20 < underworld and floors["surface"] - H_MAX - HEAD - 12 > 50, (floors, surface, rock, underworld)
        helpers = [
            "void Rock(int x0, int y0, int x1, int y1) { for (int x = x0; x <= x1; x++) for (int y = y0; y <= y1; y++) { var t = Main.tile[x, y]; t.ClearEverything(); t.ResetToType(TileID.Stone); } }",
            "void Air(int x0, int y0, int x1, int y1) { for (int x = x0; x <= x1; x++) for (int y = y0; y <= y1; y++) Main.tile[x, y].ClearEverything(); }",
        ]
        y_top, y_bottom = 45, underworld - 1   # all rock first (no natural terrain to stand on)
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
            lines += [f"WorldGen.RangeFrame({MARGIN}, {floor - H_MAX - HEAD - 5}, {max_x - MARGIN}, {floor + DEPTH + 5});", "return \"built\";"]
            print(layer, games.call(name, "execute", timeout=300, code="\n".join(lines))["result"],
                  sum(1 for c in courses if c["layer"] == layer), "courses", flush=True)
        games.call(name, "execute", code="int k = 0; foreach (var npc in Main.npc) if (npc.active) { npc.active = false; k++; } return k;")
    finally:
        games.stop(name, save=True)
    (SCENARIO_DIR / f"{world}_courses.json").write_text(json.dumps({"seed": seed, "floors": floors, "courses": courses}, indent=1))
    kinds = {k: sum(1 for c in courses if c["kind"] == k) for k in ("roof", "cliff", "shaft")}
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
