"""Chasm test: does the bot use the sideways reach its gear gives? (Oct 27: a run-up jump carries a player 9.6 tiles
without gear, 18.6 with Tsunami in a Bottle, 18.7 with Hermes Boots, 72 with the Bundle of Balloons; navigate.gear_measure.)
One structure per chasm width in the `handmade` world, below the hand-made tests: a flat floor with 70 tiles of run-up
(Hermes Boots need about 66 to reach full sprint), a chasm W tiles wide and 70 deep with spikes at the bottom (deeper
than any loadout's jump and any safe fall, so the only way over is through the air), and a landing floor. The bot
starts 65 tiles before the edge, the target is 6 tiles past the far edge.

    python -m navigate.chasm --build                                     # build the chasms and save the world (once)
    python -m navigate.chasm --run navigate_v6 --loadouts tsunami none hermes --repeats 4
    python -m navigate.chasm --run gear3_10m --loadouts tsunami sandstorm bundle --planner-gear --tag pg

With --planner-gear the servers plan with each loadout's measured air gap (-plannergear), so the waypoints lead over
chasms up to about twice that gap; without it every loadout plans with 5 tiles, and wider chasms have no waypoint
(the bot sees only the target). Writes results/training/<run>/chasm[_<tag>].json: success per loadout and width, with
whether the planner could plan the crossing.
"""

import argparse
import json
import shutil
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))

WORLD = "handmade"
CF = 400           # floor surface row (solid CF..CF+2); feet stand on CF - 1. The hand-made tests end at row 265.
CT = 330           # open from this row down to the floor: 70 rows, above the Bundle of Balloons' 60-tile apex
DEPTH = 70         # chasm depth; spikes on its bottom row
RUNUP, LANDING = 70, 20
X0 = 200
WIDTHS = [4, 6, 8, 10, 12, 14, 16, 18, 20, 24, 28, 32, 40, 48, 56, 64, 72]


def regions():
    """(width, x0, x1, chasm_x, start, target) per chasm."""
    out, x = [], X0
    for w in WIDTHS:
        x1 = x + 1 + RUNUP + w + LANDING
        cx = x + 1 + RUNUP
        out.append((w, x, x1, cx, (cx - 65, CF - 1), (cx + w + 6, CF - 1)))
        x = x1 + 1
    return out


def build_code() -> str:
    lines = ["void Solid(int x0, int y0, int x1, int y1, ushort type) { for (int x = x0; x <= x1; x++) for (int y = y0; y <= y1; y++) { var t = Main.tile[x, y]; t.ClearEverything(); t.ResetToType(type); } }",
             "void Air(int x0, int y0, int x1, int y1) { for (int x = x0; x <= x1; x++) for (int y = y0; y <= y1; y++) Main.tile[x, y].ClearEverything(); }"]
    for w, x0, x1, cx, _, _ in regions():
        lines.append(f"Air({x0}, {CT}, {x1}, {CF - 1}); Solid({x0}, {CF}, {x1}, {CF + DEPTH + 1}, TileID.GrayBrick);")
        lines.append(f"Solid({x0}, {CT}, {x0}, {CF - 1}, TileID.GrayBrick); Solid({x1}, {CT}, {x1}, {CF - 1}, TileID.GrayBrick);")
        lines.append(f"Air({cx}, {CF}, {cx + w - 1}, {CF + DEPTH - 1}); Solid({cx}, {CF + DEPTH}, {cx + w - 1}, {CF + DEPTH}, TileID.Spikes);")
    lines.append(f"WorldGen.RangeFrame({X0}, {CT}, {regions()[-1][2]}, {CF + DEPTH + 2});")
    lines.append("return \"built\";")
    return "\n".join(lines)


def build():
    from terraria_mcp import config
    from terraria_mcp.game import GameManager
    wld = config.WORLDS_DIR / f"{WORLD}.wld"
    stamp = time.strftime("%Y%m%d_%H%M%S")
    for ext in (".wld", ".twld"):
        if wld.with_suffix(ext).exists():
            shutil.copy2(wld.with_suffix(ext), wld.with_name(f"{WORLD}_before_chasm_{stamp}{ext}.bak"))
    games = GameManager()
    games.launch("server", world=WORLD, name="chasm_build", bridge_port=7891, extra_args=["-fidelity", "npc_spawns=0"])
    try:
        print(games.call("chasm_build", "execute", code=build_code(), timeout=120)["result"])
    finally:
        games.stop("chasm_build", save=True)
    print(f"saved {WORLD} with {len(WIDTHS)} chasms, x {X0}-{regions()[-1][2]}")

def evaluate(run, loadouts, repeats, port, checkpoint, planner_gear, tag, widths=None, record=False, safe_ground=False,
             body=False):
    from navigate.env import LOADOUT_ROWS, Curriculum, NavigateVecEnv, loadout_code, run_planner_args
    from navigate.evaluate import RESULTS, load_policy

    run_dir = RESULTS / run
    config = json.loads((run_dir / "config.json").read_text())
    planner_gear = planner_gear or config.get("planner_gear", False)
    rows, planned = [], {}
    for name in loadouts:
        row = LOADOUT_ROWS[name]
        gap = row["air_gap_tiles"] if planner_gear else 5
        for w, _, _, _, start, target in regions():
            if widths and w not in widths:
                continue
            # the planner crosses a chasm of width W when W/2 <= gap (PathDistanceField's air gap from both edges)
            planned[(name, w)] = (w + 1) // 2 <= gap
            for i in range(repeats):
                rows.append({"start_x": start[0], "start_y": start[1], "target_x": target[0], "target_y": target[1],
                             "path_distance": 65 + w + 6, "band": name, "layer": str(w), "id": f"{name}|{w}|{i}",
                             "loadout": loadout_code(name)})
    extra = run_planner_args(config, planner_gear, safe_ground, body)
    if record:
        for old in run_dir.glob("chasm_failures_*.jsonl"):
            old.unlink()
        extra += ["-envrecord", str(run_dir / "chasm_failures")]
    env = NavigateVecEnv([WORLD], bots_per_server=min(32, len(rows)), port=port, obs=config["obs"], curriculum=Curriculum(fixed=True),
                         fixed_scenarios={WORLD: rows}, frame_skip=config.get("frame_skip", 4), extra_args=extra, loadouts=list(loadouts))
    try:
        act = load_policy(run_dir, config, env, False, checkpoint)
        results = {}
        obs = env.reset()
        while len(results) < len(rows):
            env.step_async(act(obs))
            obs, _, dones, infos = env.step_wait()
            act.observe(dones)
            for info in infos:
                e = info.get("episode")
                if e and e["id"] not in results:
                    results[e["id"]] = e
    finally:
        env.close()
    table = defaultdict(list)
    for e in results.values():
        name, w, _ = e["id"].split("|")
        table[(name, int(w))].append(bool(e["win"]))
    out = {}
    print(f"{'width':>28s} " + " ".join(f"{w:>5d}" for w in WIDTHS))
    for name in loadouts:
        row = LOADOUT_ROWS[name]
        cells = []
        for w in WIDTHS:
            r = table[(name, w)]
            if not r:
                cells.append("-")
                continue
            s = sum(r) / len(r)
            out.setdefault(name, {})[str(w)] = {"success": round(s, 3), "planned": planned[(name, w)]}
            cells.append(f"{s:4.2f}" + ("" if planned[(name, w)] else "*"))
        print(f"{name:>16s} reach {row['features'][4]:5.1f} " + " ".join(f"{c:>5s}" for c in cells))
    print("(* = the planner had no route: no waypoint over the chasm)")
    if widths:  # a partial run would overwrite the full results
        return
    (run_dir / f"chasm{'_' + tag if tag else ''}.json").write_text(json.dumps(
        {"run": run, "checkpoint": checkpoint, "planner_gear": planner_gear, "repeats": repeats, "widths": WIDTHS, "success": out}, indent=2))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--build", action="store_true")
    p.add_argument("--run")
    p.add_argument("--loadouts", nargs="+", default=["none", "tsunami", "hermes"])
    p.add_argument("--repeats", type=int, default=4)
    p.add_argument("--port", type=int, default=5787)
    p.add_argument("--checkpoint", default="model.pt")
    p.add_argument("--planner-gear", action="store_true", help="plan with each loadout's measured air gap (-plannergear)")
    p.add_argument("--planner-body", action="store_true", help="planner drops keep one clear side column (-plannerbody)")
    p.add_argument("--planner-safe-ground", action="store_true", help="planner jumps only from safe ground (-plannersafeground)")
    p.add_argument("--tag", default="")
    p.add_argument("--widths", nargs="+", type=int, help="only these chasm widths (results are not written)")
    p.add_argument("--record", action="store_true", help="write failed episodes to <run>/chasm_failures_handmade.jsonl")
    args = p.parse_args()
    if args.build:
        build()
    if args.run:
        evaluate(args.run, args.loadouts, args.repeats, args.port, args.checkpoint, args.planner_gear, args.tag, args.widths, args.record, args.planner_safe_ground,
                 args.planner_body)


if __name__ == "__main__":
    main()
