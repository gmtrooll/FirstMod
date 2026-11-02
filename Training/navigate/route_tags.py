"""Route tags: for every route of a world (all its scenario sets), the planner's route length under each distinct
movement ability in Training/loadouts.json, so a loadout can train and test on every route its abilities make routable,
not only on its own sets. Writes Training/scenarios/<world>_tags.json:

    {"planner": [server flags], "commit": <last commit of the planner code>,
     "columns": {"<ability>": [loadout codes with it]}, "base": {"<ability>": jump tiles},
     "routes": [[start_x, start_y, target_x, target_y], ...], "ids": [["<set suffix>:<index>", ...] per route],
     "layers": [layer per route (surface, underground, ...: the episode stats group by it)],
     "dist": {"<ability>": [route length in tiles, -1 = not routable, per route]}}

An ability is the planner's view of a loadout: j<jump>g<air gap>f<safe fall>, plus c (wall climbing) and r<hook range>
(NavigateEnv.GetLoadoutField with -plannergear). Lengths come from the game's own per-loadout field (one loadout per
ability), with the planner flags navigate_v7 trains with (-plannergear -plannersafeground -plannerbody) and the
training field radius, so a tag says what training's planner would say. Routes are keyed by their coordinates: set
files can be regenerated without breaking the table. "Not routable" means the grid planner finds no route, not that
the route is impossible (docs/Navigate Progress.md, Nov 1: it is wrong both ways).

Base columns j<J>g5f25 (every loadout jump height with the old default air gap and safe fall, NavigateEnv.GetField) tell
which routes need more than a loadout's jump: routable with its ability and not with its base are its special routes,
as its gap, climb and hook sets were.

    python -m navigate.route_tags --worlds train_01 ... eval_02 --port 7973
    python -m navigate.route_tags --worlds ... --update   # only new columns and new routes; the rest kept from the file
"""

import argparse
import json
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from terraria_mcp.game import GameManager  # noqa: E402
from terraria_mcp.scenarios import SCENARIO_DIR, load  # noqa: E402

from navigate.env import LOADOUT_ROWS, LOADOUT_TABLE, planner_args  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
PLANNER = planner_args(gear=True, safe_ground=True, body=True)
PLANNER_CODE = ["Common/Systems/PathDistanceField.cs", "Common/Env/NavigateEnv.cs", "Common/Players/Systems/GridSensors.cs", "Common/Env/Loadouts.cs",
               "Training/loadouts.json"]
# codes: a loadout code (its ability), or minus a jump height (a base column)
CODE = """var m = typeof(FirstMod_Sp.Common.Env.NavigateEnv).GetMethod("GetLoadoutField", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static);
var mb = typeof(FirstMod_Sp.Common.Env.NavigateEnv).GetMethod("GetField", System.Reflection.BindingFlags.NonPublic | System.Reflection.BindingFlags.Static);
var t = new[] {{ {targets} }};
var codes = new[] {{ {codes} }};
var o = new System.Text.StringBuilder();
foreach (var q in t) foreach (int c in codes) {{
    var f = (PathDistanceField)(c >= 0 ? m.Invoke(null, new object[] {{ q[0], q[1], c }}) : mb.Invoke(null, new object[] {{ q[0], q[1], -c }}));
    for (int k = 2; k < q.Length; k += 2) {{ o.Append(f.GetDistance(q[k], q[k + 1])); o.Append(' '); }}
}}
return o.ToString();"""
TARGETS_PER_CALL = 150
CHECK_TARGETS = 30


def ability(r: dict) -> str:
    """The planner's view of a loadout row (NavigateEnv JumpTilesFor .. HookFor with -plannergear, no -plannerlift)."""
    name = f"j{r['jump_tiles']}g{r['air_gap_tiles']}f{r['safe_fall_tiles']}"
    if r.get("climb", 0) > 0:
        name += "c"
    if r.get("hook"):
        name += f"r{r['hook_range_tiles']:g}"
    if r.get("swim_jump_tiles"):
        name += f"s{r['swim_jump_tiles']}"
    if r.get("water_walk"):
        name += f"w{r['water_walk']}"
    if r.get("glide_tiles"):
        name += f"d{r['glide_tiles']}"
    return name


def columns() -> dict:
    out = defaultdict(list)
    for r in sorted(LOADOUT_ROWS.values(), key=lambda r: r["code"]):
        out[ability(r)].append(r["code"])
    return dict(out)


def base_columns() -> dict:
    """j<J>g5f25 for every loadout jump height that has no loadout column of that name."""
    have = columns()
    jumps = {r.get("dry_jump_tiles") or r["jump_tiles"] for r in LOADOUT_ROWS.values()}
    return {f"j{j}g5f25": j for j in sorted(jumps) if f"j{j}g5f25" not in have}


def base_of(r: dict) -> str:
    """The base column of a loadout row: its jump with the default air gap and safe fall; for water gear its dry ability
    (the same loadout without swimming or water walking), so its special routes are those the water gear makes possible,
    not the dry gap and fall routes of its other items (review, Nov 2: 22 of flipper_tsunami's 1391 in train_07 needed water)."""
    if r.get("swim_jump_tiles") or r.get("water_walk"):
        return ability({k: v for k, v in r.items() if k not in ("swim_jump_tiles", "water_walk")})
    if r.get("dry_jump_tiles"):  # buffs that raise the jump (Featherfall; gravity control plans as free flight): the jump without them
        return f"j{r['dry_jump_tiles']}g5f25"
    return f"j{r['jump_tiles']}g5f25"


def world_routes(world: str):
    """Every distinct route in the world's scenario sets, with the ids it has there (set suffix and index) and its layer."""
    routes, ids, layers = {}, {}, {}
    for f in sorted(SCENARIO_DIR.glob(f"{world}*.jsonl")):
        suffix = f.stem[len(world):]
        if suffix and not suffix.startswith("_"):  # another world whose name starts with this one
            continue
        for i, s in enumerate(load(world, suffix)):
            key = (s["start_x"], s["start_y"], s["target_x"], s["target_y"])
            routes.setdefault(key, len(routes))
            ids.setdefault(key, []).append(f"{world}{suffix}:{i}")
            layers.setdefault(key, s.get("layer", "unknown"))
    keys = sorted(routes, key=routes.get)
    return keys, [ids[k] for k in keys], [layers[k] for k in keys]


def commit() -> str:
    return subprocess.run(["git", "log", "-1", "--format=%h", "--", *PLANNER_CODE], cwd=ROOT, capture_output=True, text=True).stdout.strip()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--worlds", nargs="+", required=True)
    p.add_argument("--port", type=int, default=7973)
    p.add_argument("--drop", nargs="*", default=[], help="with --update: columns to recompute (dropped from the old file first)")
    p.add_argument("--update", action="store_true", help="keep the distances of the existing file for its routes and columns: "
                   "compute only new columns, and every column for new routes; the kept columns are recomputed for "
                   f"{CHECK_TARGETS} targets first and must match (the planner may have changed since)")
    args = p.parse_args()
    cols, base = columns(), base_columns()
    names = list(cols) + list(base)
    games = GameManager()
    for world in args.worlds:
        t0 = time.time()
        keys, ids, layers = world_routes(world)
        by_target = defaultdict(list)
        for i, (sx, sy, tx, ty) in enumerate(keys):
            by_target[(tx, ty)].append(i)
        dist = {n: [-1] * len(keys) for n in names}
        # (column names, targets, route indices per target) to compute
        jobs = [("fill", names, list(by_target), by_target)]
        old_path = SCENARIO_DIR / f"{world}_tags.json"
        if args.update and old_path.exists():
            old = json.loads(old_path.read_text())
            for n in args.drop:
                old["dist"].pop(n, None)
            where = {tuple(k): i for i, k in enumerate(old["routes"])}
            new_routes = [i for i, k in enumerate(keys) if k not in where]
            kept = [n for n in names if n in old["dist"]]
            for n in kept:
                col = old["dist"][n]
                for i, k in enumerate(keys):
                    if k in where:
                        dist[n][i] = col[where[k]]
            fresh = [n for n in names if n not in old["dist"]]
            by_new = defaultdict(list)
            for i in new_routes:
                by_new[keys[i][2:]].append(i)
            check = [t for t in by_target if all(keys[i] in where for i in by_target[t])][::max(1, len(by_target) // CHECK_TARGETS)][:CHECK_TARGETS]
            jobs = [("check", kept, check, by_target), ("fill", fresh, list(by_target), by_target), ("fill", kept, list(by_new), by_new)]
            print(world, f"update: {len(fresh)} new columns, {len(new_routes)} new routes", flush=True)
        name = f"tags_{world}"
        games.launch("server", world=world, name=name, bridge_port=args.port, extra_args=PLANNER + ["-envloadouts", str(LOADOUT_TABLE), "-fidelity", "npc_spawns=0"])
        try:
            # a server left on this port from another run would answer for its own world
            loaded = games.call(name, "execute", code="return Main.worldName;")["result"]
            if loaded != world:
                raise RuntimeError(f"the server on port {args.port} has {loaded} loaded, not {world}")
            for kind, job_names, targets, routes_of in jobs:
                if not job_names or not targets:
                    continue
                into = dist if kind == "fill" else {n: [-1] * len(keys) for n in job_names}
                codes = ", ".join(str(cols[n][0] if n in cols else -base[n]) for n in job_names)
                for k in range(0, len(targets), TARGETS_PER_CALL):
                    chunk = targets[k:k + TARGETS_PER_CALL]
                    arr = ", ".join("new[] { " + ", ".join(map(str, [tx, ty] + [c for i in routes_of[(tx, ty)] for c in keys[i][:2]])) + " }"
                                    for tx, ty in chunk)
                    vals = iter(map(int, games.call(name, "execute", timeout=3600, code=CODE.format(targets=arr, codes=codes))["result"].split()))
                    for t in chunk:
                        for n in job_names:
                            for i in routes_of[t]:
                                into[n][i] = next(vals)
                if kind == "check":
                    bad = [(n, i) for n in job_names for t in targets for i in routes_of[t] if into[n][i] != dist[n][i]]
                    if bad:
                        raise SystemExit(f"{world}: {len(bad)} kept distances changed (e.g. {bad[:3]}): rebuild without --update")
                    print(world, f"check: {sum(len(routes_of[t]) for t in targets)} routes x {len(job_names)} kept columns match", flush=True)
        finally:
            games.stop(name)
        out = dict(planner=PLANNER, commit=commit(), columns=cols, base=base, routes=[list(k) for k in keys], ids=ids, layers=layers, dist=dist)
        (SCENARIO_DIR / f"{world}_tags.json").write_text(json.dumps(out, separators=(",", ":")))
        print(world, f"{len(keys)} routes, {len(by_target)} targets, {len(names)} abilities, {time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main()
