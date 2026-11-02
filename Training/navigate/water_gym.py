"""Water gym worlds (Nov 2): basin courses that natural worlds seldom put between a start and a target (navigate.water_sets
on train_01: 1-4 of 720 planned routes need water gear). Built like navigate.gym: a small world filled with rock except
for walled courses, one band of courses per layer (surface, underground, cavern).

Each course, with its parameters drawn at random: a floor 8-30 long, a basin 3-40 wide and 3-30 deep filled with water
(70%), honey (15%) or lava (15%) up to `drop` 0-6 rows below the floor (the rim a swimmer must jump out over), and a
landing floor 8-30 long, up to 6 rows higher or lower (half the courses are level). Without water gear a basin wider than
the air gap is crossed by walking its bottom and jumping out (water at most a jump deep), not at all in deep water,
honey (a 3-tile jump from its floor) or lava; swimming (Flipper, Neptune's Shell) crosses water and honey with a rim the
jump out of the liquid clears; water walking (Water Walking Boots) crosses water and honey level with the floor, lava
too with Lava Waders or the potion. Courses are separated by rock walls as tall as the open space (40 rows).

    python -m navigate.water_gym --world gym_08 --seed 5801              # create the world, build the courses, save
    python -m navigate.water_gym --world gym_08 --seed 5801 --crossings  # needs the water build (-plannergear flags)
Writes Training/scenarios/<world>_courses.json (the course parameters) and <world>_wx.jsonl: crossings, both ways,
that the base planner (jump 13 or 6, the 5-tile gap) or a water ability (swimming, water walking) plans. Which loadouts
can do each one is in the route tags (navigate.route_tags).
"""

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from terraria_mcp.game import GameManager  # noqa: E402
from terraria_mcp.scenarios import SCENARIO_DIR  # noqa: E402

OPEN = 40                  # open rows above a floor
MARGIN = 60
BAND_GAP = 10 + 30 + 8 + 10 + OPEN + 3
LIQUIDS = [("water", 0, 0.7), ("honey", 2, 0.15), ("lava", 1, 0.15)]   # name, LiquidID, share
# planner variants a crossing is planned with (jump, swim jump, water walk): the base planners and the water abilities
# of Training/loadouts.json (navigate.water_measure)
PLANS = [(13, 0, 0), (6, 0, 0), (6, 3, 0), (6, 2, 0), (13, 7, 0), (9, 5, 0), (6, 0, 1), (6, 0, 2)]


def course(rng, x):
    run = rng.randint(8, 30)
    width = rng.randint(3, 40)
    depth = rng.randint(3, 30)
    drop = min(rng.randint(0, 6) if rng.random() < 0.6 else 0, depth - 1)   # some liquid in every basin
    landing = rng.randint(8, 30)
    dh = 0 if rng.random() < 0.5 else rng.randint(-6, 6)
    liquid = rng.choices([n for n, _, _ in LIQUIDS], weights=[w for _, _, w in LIQUIDS])[0]
    c = {"x0": x, "run": run, "width": width, "depth": depth, "drop": drop, "landing": landing, "dh": dh, "liquid": liquid,
         "mirror": rng.random() < 0.5}
    return c, x + 1 + run + width + landing + 1


def course_code(c, floor):
    x0, run, w, land, dh, depth, drop = c["x0"], c["run"], c["width"], c["landing"], c["dh"], c["depth"], c["drop"]
    x1 = x0 + 1 + run + w + land
    cx = x0 + 1 + (land if c["mirror"] else run)
    left_floor, right_floor = (floor, floor - dh) if not c["mirror"] else (floor - dh, floor)
    top = min(left_floor, right_floor) - OPEN
    rim = max(left_floor, right_floor)            # the basin starts below the lower floor
    lid = {name: lid for name, lid, _ in LIQUIDS}[c["liquid"]]
    return [f"Air({x0 + 1}, {top}, {cx - 1}, {left_floor - 1});",
            f"Air({cx + w}, {top}, {x1 - 1}, {right_floor - 1});",
            f"Air({cx}, {top}, {cx + w - 1}, {rim + depth - 1});",
            f"Liquid({cx}, {rim + drop}, {cx + w - 1}, {rim + depth - 1}, {lid});"]


def build(world, seed, port):
    rng = random.Random(seed)
    games = GameManager()
    print(games.create_world(world, size="small", seed=str(seed)), flush=True)
    name = f"wgym_{world}"
    games.launch("server", world=world, name=name, bridge_port=port, extra_args=["-fidelity", "npc_spawns=0"])
    try:
        max_x, max_y, surface, rock, underworld = games.call(name, "execute", code="return new[] { Main.maxTilesX, Main.maxTilesY, (int)Main.worldSurface, (int)Main.rockLayer, Main.UnderworldLayer };")["result"]
        floors = {"surface": surface - 8}
        floors["underground"] = max((surface + rock) // 2 + 4, floors["surface"] + BAND_GAP)
        floors["cavern"] = max(rock + 120, floors["underground"] + BAND_GAP)
        assert floors["underground"] < rock and floors["cavern"] + 50 < underworld, floors
        helpers = [
            "void Rock(int x0, int y0, int x1, int y1) { for (int x = x0; x <= x1; x++) for (int y = y0; y <= y1; y++) { var t = Main.tile[x, y]; t.ClearEverything(); t.ResetToType(TileID.Stone); } }",
            "void Air(int x0, int y0, int x1, int y1) { for (int x = x0; x <= x1; x++) for (int y = y0; y <= y1; y++) Main.tile[x, y].ClearEverything(); }",
            "void Liquid(int x0, int y0, int x1, int y1, int type) { for (int x = x0; x <= x1; x++) for (int y = y0; y <= y1; y++) { var t = Main.tile[x, y]; t.LiquidType = type; t.LiquidAmount = 255; } }",
        ]
        for y in range(45, underworld, 60):
            games.call(name, "execute", timeout=300, code="\n".join(helpers[:1] + [f"Rock({MARGIN - 20}, {y}, {max_x - MARGIN + 20}, {min(y + 59, underworld - 1)});", "return 0;"]))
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
            lines.append(f"WorldGen.RangeFrame({MARGIN}, {floor - OPEN - 12}, {max_x - MARGIN}, {floor + 50});")
            lines.append("return \"built\";")
            print(layer, games.call(name, "execute", timeout=300, code="\n".join(lines))["result"],
                  sum(1 for c in courses if c["layer"] == layer), "courses", flush=True)
        games.call(name, "execute", code="int k = 0; foreach (var npc in Main.npc) if (npc.active) { npc.active = false; k++; } return k;")
        games.call(name, "step", ticks=600, timeout=600)  # let any liquid settle before saving
    finally:
        games.stop(name, save=True)
    (SCENARIO_DIR / f"{world}_courses.json").write_text(json.dumps({"seed": seed, "floors": floors, "courses": courses}, indent=1))
    print(f"{world}: {len(courses)} courses ({ {n: sum(c['liquid'] == n for c in courses) for n, _, _ in LIQUIDS} }), floors {floors}")


PLAN = """var q = new[] {{ {rows} }};
return q.Select(r => PathDistanceField.Build(GridSensors.ClassifyPathTile, r[2] + 0.5f, r[3] - 0.3f, 130, {jump}, 1.5f, 5, GridSensors.PathInfo, 25,
    FirstMod_Sp.Common.Env.NavigateEnv.ConsistentBody, FirstMod_Sp.Common.Env.NavigateEnv.SafeGround, false, false, 0, 5, 0, {swim}, {walk})
    .GetDistance(r[0], r[1])).ToArray();"""


def crossings(world, seed, port, per_side):
    from navigate.env import planner_args
    from navigate.gym import band_of
    rng = random.Random(seed + 7)
    d = json.loads((SCENARIO_DIR / f"{world}_courses.json").read_text())
    pairs = []
    for ci, c in enumerate(d["courses"]):
        x0, run, w, land, dh, floor = c["x0"], c["run"], c["width"], c["landing"], c["dh"], c["floor"]
        cx = x0 + 1 + (land if c["mirror"] else run)
        x1 = x0 + 1 + run + w + land
        lf, rf = (floor, floor - dh) if not c["mirror"] else (floor - dh, floor)
        left = [(x, lf - 1) for x in range(x0 + 2, cx - 1)]
        right = [(x, rf - 1) for x in range(cx + w + 1, x1 - 1)]
        for _ in range(per_side):
            a, b = rng.choice(left), rng.choice(right)
            pairs += [(ci, a, b), (ci, b, a)]
    games = GameManager()
    name = f"wcross_{world}"
    # the planner flags training uses (route_tags)
    games.launch("server", world=world, name=name, bridge_port=port, extra_args=["-fidelity", "npc_spawns=0"] + planner_args(gear=True, safe_ground=True, body=True))
    dist = {}
    try:
        for plan in PLANS:
            jump, swim, walk = plan
            out = []
            for k in range(0, len(pairs), 200):
                rows = ", ".join(f"new[] {{ {a[0]}, {a[1]}, {b[0]}, {b[1]} }}" for _, a, b in pairs[k:k + 200])
                out += games.call(name, "execute", timeout=1800, code=PLAN.format(rows=rows, jump=jump, swim=swim, walk=walk))["result"]
            dist[plan] = out
            print(f"{world} jump {jump} swim {swim} walk {walk}: {sum(1 for x in out if x >= 5)} of {len(pairs)} crossings planned", flush=True)
        layers = games.call(name, "execute", code="return new[] { (int)Main.worldSurface, (int)Main.rockLayer };")["result"]
    finally:
        games.stop(name)
    rows = []
    for i, (ci, a, b) in enumerate(pairs):
        best = max(dist[p][i] for p in PLANS)
        if best < 5:
            continue
        c = d["courses"][ci]
        dd = min(x for x in (dist[p][i] for p in PLANS) if x >= 0)
        rows.append({"start_x": a[0], "start_y": a[1], "target_x": b[0], "target_y": b[1], "path_distance": int(dd),
                     "straight_distance": round(((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5, 1), "height_delta": a[1] - b[1],
                     "layer": "surface" if b[1] < layers[0] else "underground" if b[1] < layers[1] else "cavern",
                     "world": world, "band": band_of(dd), "crossing": True, "course": ci, "liquid": c["liquid"],
                     "basin_width": c["width"], "basin_depth": c["depth"], "drop": c["drop"], "dh": c["dh"],
                     "base": dist[(13, 0, 0)][i] >= 0})
    (SCENARIO_DIR / f"{world}_wx.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    print(f"{world}_wx: {len(rows)} of {len(pairs)} crossings ({sum(not r['base'] for r in rows)} need water gear)")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--world", required=True)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--port", type=int, default=7893)
    p.add_argument("--crossings", action="store_true", help="write the crossing set instead of building the world")
    p.add_argument("--per-side", type=int, default=6, help="crossings per basin and direction")
    args = p.parse_args()
    if args.crossings:
        crossings(args.world, args.seed, args.port, args.per_side)
    else:
        build(args.world, args.seed, args.port)


if __name__ == "__main__":
    main()
