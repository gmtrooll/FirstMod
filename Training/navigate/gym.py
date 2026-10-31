"""Gym worlds: chasm courses that natural worlds almost never have (Oct 27). In the 14 natural worlds 0.5-5% of planned
routes need more sideways reach than a 5-tile air gap, and their pits are shallow enough to climb out of, so no
model ever had to time a long jump: navigate_v4 and gear3_10m fall into 4-8 tile chasms in the chasm test
(navigate.chasm). A gym is a small world filled with rock except for walled courses, one band of courses per layer
(surface, underground, cavern), so the usual scenario tools work on it unchanged (terraria_mcp.scenarios,
navigate.scenario_set, reach_sets, height_sets, gap_sets).

Each course, with its parameters drawn at random: a floor with a run-up of 6-72 tiles, a chasm 3-40 wide and 40 deep
with spikes at the bottom (beyond every safe fall, and the planner never jumps off spikes with -plannersafeground, so
falling in fails the episode), and a landing floor 10-20 long, up to 10 tiles higher or lower (half the courses are
level). No ceilings: the grid planner gives the full air gap under any ceiling, though a low one shortens the jump,
so a ceiling course promises crossings nobody can make (review, Oct 27). Courses are separated by rock walls as
tall as the open space (65 tiles, above the Bundle of Balloons' 60-tile apex).

    python -m navigate.gym --world gym_01 --seed 5101          # create the world, build the courses, save
    python -m terraria_mcp.scenarios --worlds gym_01 --seeds 5101 --per-layer 400   # then the usual sets
    python -m terraria_mcp.scenarios --worlds gym_01 --seeds 5101 --per-layer 400 --max-jump 6 --suffix _j6
    python -m navigate.gym --world gym_01 --seed 5101 --crossings --planner-safe-ground   # needs -plannergear's build
Writes Training/scenarios/<world>_courses.json (the course parameters).

Random start/target pairs rarely cross a chasm (4.5% of a gym's main set: most pairs share a side), so --crossings
samples pairs on opposite sides of every chasm, both ways, and plans each with the loadouts' (jump, air gap) pairs:
  <world>_x.jsonl, <world>_x_j6.jsonl    crossings planned with a 13- and a 6-tile jump and the 5-tile gap; also added
                                         to <world>.jsonl and <world>_j6.jsonl, which training draws from;
  <world>_j<J>g<G>.jsonl                 crossings planned with jump J and gap G that the 5-tile gap cannot plan (the
                                         gap sets of navigate.gap_sets, which training reads with --gap).
"""

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from terraria_mcp.game import GameManager  # noqa: E402
from terraria_mcp.scenarios import SCENARIO_DIR  # noqa: E402

OPEN, DEPTH = 65, 40       # open rows above a floor; chasm depth (spikes on its last row)
MARGIN = 60                # columns kept clear of the world edge
CEILINGS = False           # see the module notes
BAND_GAP = 10 + DEPTH + 2 + 10 + OPEN + 3   # rows between band floors (see build)
RUNUP, WIDTH = (6, 72), (3, 40)   # course ranges (--runup, --width; gym_07 has long run-ups into wide chasms)


def course(rng, x):
    """One course starting at column x (its left wall): parameters and the column after its right wall."""
    run = rng.randint(*RUNUP)
    width = rng.randint(*WIDTH)
    landing = rng.randint(10, 20)
    dh = 0 if rng.random() < 0.5 else rng.randint(-10, 10)   # landing floor this many rows higher (positive) or lower
    ceiling = rng.randint(4, 14) if rng.random() < 0.25 else 0   # drawn but not built (CEILINGS): keeps the course sequence
    if not CEILINGS:
        ceiling = 0
    # mirror: the run-up on the right, so courses are crossed both ways
    c = {"x0": x, "run": run, "width": width, "landing": landing, "dh": dh, "ceiling": ceiling, "mirror": rng.random() < 0.5}
    return c, x + 1 + run + width + landing + 1


def course_code(c, floor):
    """C# lines building one course on the band whose floor row (left side, before mirroring) is `floor`."""
    x0, run, w, land, dh, ceil = c["x0"], c["run"], c["width"], c["landing"], c["dh"], c["ceiling"]
    x1 = x0 + 1 + run + w + land            # right wall column
    cx = x0 + 1 + run                       # first chasm column
    if c["mirror"]:                         # run-up on the right: the chasm starts `land` columns after the left wall
        cx = x0 + 1 + land
    left_floor, right_floor = (floor, floor - dh) if not c["mirror"] else (floor - dh, floor)
    top = min(left_floor, right_floor) - OPEN
    lines = [f"Air({x0 + 1}, {top}, {cx - 1}, {left_floor - 1});",
             f"Air({cx + w}, {top}, {x1 - 1}, {right_floor - 1});",
             f"Air({cx}, {top}, {cx + w - 1}, {max(left_floor, right_floor) + DEPTH - 1});",
             f"Spikes({cx}, {max(left_floor, right_floor) + DEPTH}, {cx + w - 1});"]
    if ceil:
        row = min(left_floor, right_floor) - ceil
        lines.append(f"Rock({x0 + 1}, {top}, {x1 - 1}, {row});")  # wall to wall, sealed above: a shorter one is a bridge
    return lines


def build(world, seed, port):
    rng = random.Random(seed)
    games = GameManager()
    print(games.create_world(world, size="small", seed=str(seed)), flush=True)
    name = f"gym_{world}"
    games.launch("server", world=world, name=name, bridge_port=port, extra_args=["-fidelity", "npc_spawns=0"])
    try:
        info = games.call(name, "execute", code="return new[] { Main.maxTilesX, Main.maxTilesY, (int)Main.worldSurface, (int)Main.rockLayer, Main.UnderworldLayer };")["result"]
        max_x, max_y, surface, rock, underworld = info
        # Bands far enough apart that one band's chasms (down to floor + 10 + DEPTH) never reach the next band's open
        # space (from its floor - 10 - OPEN): BAND_GAP rows between floors.
        floors = {"surface": surface - 8}
        floors["underground"] = max((surface + rock) // 2 + 4, floors["surface"] + BAND_GAP)
        floors["cavern"] = max(rock + 120, floors["underground"] + BAND_GAP)
        assert floors["underground"] < rock and floors["cavern"] + 10 + DEPTH + 20 < underworld and floors["surface"] - OPEN - 12 > surface * 0.35 + 10, (info, floors)
        helpers = [
            "void Rock(int x0, int y0, int x1, int y1) { for (int x = x0; x <= x1; x++) for (int y = y0; y <= y1; y++) { var t = Main.tile[x, y]; t.ClearEverything(); t.ResetToType(TileID.Stone); } }",
            "void Air(int x0, int y0, int x1, int y1) { for (int x = x0; x <= x1; x++) for (int y = y0; y <= y1; y++) Main.tile[x, y].ClearEverything(); }",
            "void Spikes(int x0, int y, int x1) { for (int x = x0; x <= x1; x++) { var t = Main.tile[x, y]; t.ClearEverything(); t.ResetToType(TileID.Spikes); } }",
        ]
        # Everything from near the top of the world down to the underworld becomes rock (natural terrain left above or
        # below the courses gave the scenario generator a flat stone roof to stand on), in strips of 60 rows (one
        # execute call each) to keep the calls short.
        y_top, y_bottom = 45, underworld - 1
        for y in range(y_top, y_bottom + 1, 60):
            games.call(name, "execute", timeout=300, code="\n".join(helpers[:1] + [f"Rock({MARGIN - 20}, {y}, {max_x - MARGIN + 20}, {min(y + 59, y_bottom)});", "return 0;"]))
        courses = []
        for layer, floor in floors.items():
            x = MARGIN
            lines = list(helpers)
            while True:
                c, nx = course(rng, x)
                if nx > max_x - MARGIN:
                    break
                c.update(layer=layer, floor=floor)
                lines += course_code(c, floor)
                courses.append(c)
                x = nx
            lines.append(f"WorldGen.RangeFrame({MARGIN}, {floor - OPEN - 12}, {max_x - MARGIN}, {floor + DEPTH + 12});")
            lines.append("return \"built\";")
            print(layer, games.call(name, "execute", timeout=300, code="\n".join(lines))["result"],
                  sum(1 for c in courses if c["layer"] == layer), "courses", flush=True)
        games.call(name, "execute", code="int k = 0; foreach (var npc in Main.npc) if (npc.active) { npc.active = false; k++; } return k;")
    finally:
        games.stop(name, save=True)
    (SCENARIO_DIR / f"{world}_courses.json").write_text(json.dumps({"seed": seed, "floors": floors, "courses": courses}, indent=1))
    print(f"{world}: {len(courses)} courses, floors {floors}")


PLAN = """var m = typeof(FirstMod_Sp.Common.Env.NavigateEnv).GetMethod("GetMoveField", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static);
var q = new[] {{ {rows} }};
return q.Select(r => ((PathDistanceField)m.Invoke(null, new object[] {{ r[2], r[3], r[4], r[5], 25 }})).GetDistance(r[0], r[1])).ToArray();"""


def band_of(d):
    return "5-15" if d < 15 else "15-30" if d < 30 else "30-60" if d < 60 else "60-120"


def crossings(world, seed, port, per_side, safe_ground, far_start=False):
    """far_start: every crossing starts at the far end of the run-up (its 3 columns next to the wall) and ends anywhere on
    the landing side, instead of anywhere to anywhere both ways. A carpet that takes off at the start of a long run-up
    runs out of flight time over the chasm (Oct 31: in uniform gym_07 crossings 85 of 580 carpet rows punish it)."""
    from navigate.env import LOADOUT_ROWS, planner_args
    rng = random.Random(seed + 7)
    d = json.loads((SCENARIO_DIR / f"{world}_courses.json").read_text())
    pairs = []   # (course index, start, target)
    for ci, c in enumerate(d["courses"]):
        x0, run, w, land, dh, floor = c["x0"], c["run"], c["width"], c["landing"], c["dh"], c["floor"]
        cx = x0 + 1 + (land if c["mirror"] else run)
        x1 = x0 + 1 + run + w + land
        lf, rf = (floor, floor - dh) if not c["mirror"] else (floor - dh, floor)
        left = [(x, lf - 1) for x in range(x0 + 2, cx - 1)]
        right = [(x, rf - 1) for x in range(cx + w + 1, x1 - 1)]
        if far_start:   # the run-up is on the left unless mirrored; 2 * per_side crossings per course, as both ways
            starts, ends = (right[-3:], left) if c["mirror"] else (left[:3], right)
            pairs += [(ci, rng.choice(starts), rng.choice(ends)) for _ in range(2 * per_side)]
            continue
        for _ in range(per_side):
            a, b = rng.choice(left), rng.choice(right)
            pairs += [(ci, a, b), (ci, b, a)]
    # (jump, gap) of every loadout, plus the main (13, 5) and no-extra-jump (6, 5) planners
    plans = sorted({(r["jump_tiles"], r["air_gap_tiles"]) for r in LOADOUT_ROWS.values()} | {(13, 5), (6, 5)})
    plans += sorted({(j, 5) for j, _ in plans} - set(plans))   # each jump with the 5-tile gap, for the "needs the gap" filter
    games = GameManager()
    name = f"cross_{world}"
    games.launch("server", world=world, name=name, bridge_port=port, extra_args=["-fidelity", "npc_spawns=0"] + planner_args(safe_ground=safe_ground))
    dist = {}
    try:
        for j, g in plans:
            out = []
            for k in range(0, len(pairs), 400):
                rows = ", ".join(f"new[] {{ {a[0]}, {a[1]}, {b[0]}, {b[1]}, {j}, {g} }}" for _, a, b in pairs[k:k + 400])
                out += games.call(name, "execute", timeout=1800, code=PLAN.format(rows=rows))["result"]
            dist[(j, g)] = out
            print(f"{world} jump {j} gap {g}: {sum(1 for x in out if x >= 5)} of {len(pairs)} crossings planned", flush=True)
        layers = games.call(name, "execute", code="return new[] { (int)Main.worldSurface, (int)Main.rockLayer };")["result"]
    finally:
        games.stop(name)

    def row(i, j, g):
        ci, a, b = pairs[i]
        c = d["courses"][ci]
        dd = dist[(j, g)][i]
        return {"start_x": a[0], "start_y": a[1], "target_x": b[0], "target_y": b[1], "path_distance": int(dd),
                "straight_distance": round(((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5, 1), "height_delta": a[1] - b[1],
                "layer": "surface" if b[1] < layers[0] else "underground" if b[1] < layers[1] else "cavern",
                "world": world, "band": band_of(dd), "max_jump": j, "max_air_gap": g, "crossing": True, "course": ci,
                "chasm_width": c["width"], "dh": c["dh"], "ceiling": c["ceiling"]}

    def write(suffix, rows, append_to=None):
        (SCENARIO_DIR / f"{world}{suffix}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        if append_to is not None:
            path = SCENARIO_DIR / f"{world}{append_to}.jsonl"
            old = [line for line in path.read_text(encoding="utf-8").splitlines() if line.strip() and '"crossing": true' not in line]
            path.write_text("".join(line + "\n" for line in old) + "".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        print(f"{world}{suffix}: {len(rows)}" + (f" (also in {world}{append_to}.jsonl)" if append_to is not None else ""), flush=True)

    write("_x", [row(i, 13, 5) for i in range(len(pairs)) if dist[(13, 5)][i] >= 5], append_to="")
    write("_x_j6", [row(i, 6, 5) for i in range(len(pairs)) if dist[(6, 5)][i] >= 5], append_to="_j6")
    for j, g in plans:
        if g > 5:
            write(f"_j{j}g{g}", [row(i, j, g) for i in range(len(pairs)) if dist[(j, g)][i] >= 5 and dist[(j, 5)][i] < 0])


def main():
    global RUNUP, WIDTH
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--world", required=True)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--port", type=int, default=7893)
    p.add_argument("--crossings", action="store_true", help="write the crossing sets instead of building the world")
    p.add_argument("--per-side", type=int, default=4, help="crossings per chasm and direction")
    p.add_argument("--far-start", action="store_true", help="crossings start at the far end of the run-up (crossings)")
    p.add_argument("--planner-safe-ground", action="store_true", help="plan as training with --planner-safe-ground does")
    p.add_argument("--runup", type=int, nargs=2, default=RUNUP, help="run-up length range of the courses (building)")
    p.add_argument("--width", type=int, nargs=2, default=WIDTH, help="chasm width range of the courses (building)")
    args = p.parse_args()
    RUNUP, WIDTH = tuple(args.runup), tuple(args.width)
    if args.crossings:
        crossings(args.world, args.seed, args.port, args.per_side, args.planner_safe_ground, args.far_start)
    else:
        build(args.world, args.seed, args.port)


if __name__ == "__main__":
    main()
