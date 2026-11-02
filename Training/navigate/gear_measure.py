"""Measure what each loadout lets a player do, in the game, and write the loadout table (Training/loadouts.json) that the
mod reads with -envloadouts (Common/Env/Loadouts.cs). Gear is described to the policy by these measured abilities, not
by item ids, so an item never seen in training is a new combination of known numbers:

  jump_apex    feet rise of one held jump from a flat floor (tiles);
  total_apex   feet rise when every extra jump is started at the top of the previous one (tiles);
  extra_jumps  number of extra jumps the gear gives (enabled ExtraJump states);
  run_speed    top horizontal speed: the game's max(maxRunSpeed, accRunSpeed) with the gear on (px per tick); the speed
               measured holding right on a long floor is kept as measured_run_speed;
  reach        sideways travel of a jump after a full run-up, from take-off to landing on the same floor (tiles), with
               every extra jump started at the top of the previous one (one held jump in measured_reach[0]); after a
               short run-up (RUNUP_SHORT ticks: the normal top speed, no Hermes sprint) in measured_reach[2];
  safe_fall    longest fall without damage (tiles): 25 + extraFall, unlimited (999) with noFallDmg, any wings or slow
               fall (Player.cs:24328-24378, 24391).

The planner's jump height for the loadout is total_apex rounded down; its air gap (how far it may move sideways through
air from a cell it could jump from) is half the widest gap the short run-up's reach crosses, (reach + body width) / 2
rounded down (a sprint needs about 66 tiles of floor, which the planner cannot check, so its extra reach is left for
the bot to find), and its safe fall is safe_fall. Built in the `handmade` world below its test structures (the world is not saved): one dry
shaft per jump bot, one long corridor per run bot, one tall open hall with a cloud floor (no fall damage) for the
reach bots.

    python -m navigate.gear_measure
    python -m navigate.gear_measure --out ../results/training/gear_measure2.json   # leave the table alone
"""

import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from terraria_mcp.game import GameManager  # noqa: E402

TABLE = Path(__file__).resolve().parents[1] / "loadouts.json"
OUT = Path(__file__).resolve().parents[2] / "results" / "training"

# code, name, items (ItemID names), split. Codes 0 and 1 keep their meaning from the two-loadout runs.
LOADOUTS = [
    (0, "none", [], "train"),
    (1, "tsunami", ["TsunamiInABottle"], "train"),
    (2, "cloud", ["CloudinaBottle"], "train"),
    (3, "sandstorm", ["SandstorminaBottle"], "train"),
    (4, "fart", ["FartinaJar"], "train"),
    (5, "balloon", ["ShinyRedBalloon"], "train"),
    (6, "cloud_balloon", ["CloudinaBalloon"], "train"),
    (7, "hermes", ["HermesBoots"], "train"),
    (8, "tsunami_hermes", ["TsunamiInABottle", "HermesBoots"], "train"),
    (9, "balloon_hermes", ["ShinyRedBalloon", "HermesBoots"], "train"),
    # several extra jumps at once (Oct 21: Bundle of Balloons, 3 extra jumps and a 60-tile apex, was far outside the
    # trained range and the gear-aware policy collapsed on it); Blizzard stays held out
    (10, "cloud_fart", ["CloudinaBottle", "FartinaJar"], "train"),
    (11, "sandstorm_cloud", ["SandstorminaBottle", "CloudinaBottle"], "train"),
    (12, "tsunami_fart_cloud", ["TsunamiInABottle", "FartinaJar", "CloudinaBottle"], "train"),
    (13, "balloon_tsunami_sandstorm_cloud", ["ShinyRedBalloon", "TsunamiInABottle", "SandstorminaBottle", "CloudinaBottle"], "train"),
    # held out: never worn in training
    (20, "blizzard", ["BlizzardinaBottle"], "test"),
    (21, "frogleg", ["FrogLeg"], "test"),
    (22, "bundle", ["BundleofBalloons"], "test"),
    (23, "sandstorm_balloon_hermes", ["SandstorminaBalloon", "HermesBoots"], "test"),
    (24, "blizzard_balloon", ["BlizzardinaBalloon"], "test"),
]
# Candidates for the next equipment batch (Oct 29), measured with --extra into a separate file: flight (rocket boots, wings,
# carpet), fall items, speed, climbing (navigate.climb_measure measures the climbing itself), a dash (Tabi: double tap,
# not exercised here). Codes are provisional.
EXTRA = [
    (30, "rocket", ["RocketBoots"], "candidate"),
    (31, "spectre", ["SpectreBoots"], "candidate"),
    (32, "wings", ["CreativeWings"], "candidate"),
    (33, "carpet", ["FlyingCarpet"], "candidate"),
    (34, "horseshoe", ["LuckyHorseshoe"], "candidate"),
    (35, "tabi", ["Tabi"], "candidate"),
    (36, "claws", ["ClimbingClaws"], "candidate"),
    (37, "tiger", ["TigerClimbingGear"], "candidate"),
    (38, "aglet_anklet", ["Aglet", "AnkletoftheWind"], "candidate"),
    (39, "tsunami_rocket", ["TsunamiInABottle", "RocketBoots"], "candidate"),
    (40, "carpet_cloud", ["FlyingCarpet", "CloudinaBottle"], "candidate"),
]
# Held-out generalization batch (Oct 31), measured with --new into a separate file: stronger wings (Angel Wings: 100 ticks
# of flight at 6.25 px/tick against the Fledgling Wings' 25 at 3, WingStatsInitializer) and combinations never worn in
# training. A hook does not change these measurements: the hook rows (hook_* names) are the same items plus a hook.
NEW = [
    (50, "angel", ["AngelWings"], "test"),
    (51, "wings_hermes", ["CreativeWings", "HermesBoots"], "test"),
    (52, "angel_hermes", ["AngelWings", "HermesBoots"], "test"),
    (53, "claws_wings", ["ClimbingClaws", "CreativeWings"], "test"),
    (54, "hook_wings", ["CreativeWings"], "test"),
    (55, "hook_rocket", ["RocketBoots"], "test"),
    (56, "hook_claws", ["ClimbingClaws"], "test"),
    (57, "hook_carpet", ["FlyingCarpet"], "test"),
]
# Slow fall (Nov 2), measured with --fall into a separate file: the Featherfall potion as a buff ("buff:" names are BuffID
# names, given with AddBuff), alone and with an extra jump or speed.
FALL = [
    (71, "featherfall", ["buff:Featherfall"], "train"),
    (72, "featherfall_tsunami", ["buff:Featherfall", "TsunamiInABottle"], "train"),
    (73, "featherfall_hermes", ["buff:Featherfall", "HermesBoots"], "test"),
    (74, "featherfall_cloud", ["buff:Featherfall", "CloudinaBottle"], "test"),
]

# Everything is built below the chasm test (navigate.chasm, rows 330-471) and the hand-made tests (rows 150-264). The
# world is not meant to be saved, but a server saves it every 10 minutes of wall-clock time (Main.cs:19594) unless the
# mod blocks it: on Oct 27 an autosave wrote these structures over both tests.
FLOOR, TOP, X0, WIDTH = 620, 545, 300, 6   # jump shafts: floor row, open up to TOP
LANE_Y0, LANE_GAP, LANE_X0, LANE_X1 = 660, 6, 300, 900
TICKS = 300
REACH_FLOOR, REACH_TOP, REACH_X0, REACH_X1 = 620, 530, 1000, 1700   # reach hall: cloud floor row, open up to REACH_TOP
RUNUP, REACH_TICKS = 240, 360   # Hermes Boots need about 190 ticks of run-up to sprint (docs/Movement Equipment.md 2.4)
RUNUP_SHORT = 40                # 0.08 px/tick per tick: the normal 3 px/tick top speed after 37 ticks, about 4 tiles
REACH_GROUPS = [(RUNUP, False), (RUNUP, True), (RUNUP_SHORT, True)]   # (run-up ticks, chain the extra jumps)
BODY_TILES = 20 / 16            # Player.width
NO_FALL_LIMIT = 999


def build_code(n_jump, n_run):
    lines = ["void Solid(int x0, int y0, int x1, int y1) { for (int x = x0; x <= x1; x++) for (int y = y0; y <= y1; y++) { var t = Main.tile[x, y]; t.ClearEverything(); t.ResetToType(TileID.GrayBrick); } }",
             "void Air(int x0, int y0, int x1, int y1) { for (int x = x0; x <= x1; x++) for (int y = y0; y <= y1; y++) Main.tile[x, y].ClearEverything(); }"]
    x_end = X0 + n_jump * WIDTH
    # roofs one row above the open areas: sand above them fell in once they were cleared (Oct 29: a 2-tile pile in the
    # reach hall stopped every long run-up, so all full reaches were standing jumps)
    lines.append(f"Air({X0}, {TOP}, {x_end}, {FLOOR - 1}); Solid({X0}, {FLOOR}, {x_end}, {FLOOR + 2}); Solid({X0}, {TOP - 1}, {x_end}, {TOP - 1});")
    for i in range(n_jump + 1):
        lines.append(f"Solid({X0 + i * WIDTH}, {TOP}, {X0 + i * WIDTH}, {FLOOR - 1});")
    for i in range(n_run):
        y = LANE_Y0 + i * LANE_GAP
        lines.append(f"Solid({LANE_X0}, {y - 5}, {LANE_X1}, {y - 5}); Air({LANE_X0}, {y - 4}, {LANE_X1}, {y - 1}); Solid({LANE_X0}, {y}, {LANE_X1}, {y + 1});")
        lines.append(f"Solid({LANE_X0}, {y - 4}, {LANE_X0}, {y - 1}); Solid({LANE_X1}, {y - 4}, {LANE_X1}, {y - 1});")
    lines.append(f"Air({REACH_X0}, {REACH_TOP}, {REACH_X1}, {REACH_FLOOR - 1}); Solid({REACH_X0}, {REACH_FLOOR}, {REACH_X1}, {REACH_FLOOR + 2}); Solid({REACH_X0}, {REACH_TOP - 1}, {REACH_X1}, {REACH_TOP - 1});")
    lines.append(f"for (int x = {REACH_X0}; x <= {REACH_X1}; x++) Main.tile[x, {REACH_FLOOR}].ResetToType(TileID.Cloud);  // TileID.Sets.NegatesFallDamage")
    lines.append(f"Solid({REACH_X0}, {REACH_TOP}, {REACH_X0}, {REACH_FLOOR - 1}); Solid({REACH_X1}, {REACH_TOP}, {REACH_X1}, {REACH_FLOOR - 1});")
    lines.append(f"WorldGen.RangeFrame({X0}, {TOP}, {max(x_end, LANE_X1)}, {LANE_Y0 + n_run * LANE_GAP + 2});")
    lines.append(f"WorldGen.RangeFrame({REACH_X0}, {REACH_TOP}, {REACH_X1}, {REACH_FLOOR + 2});")
    lines.append("return \"built\";")
    return "\n".join(lines)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--port", type=int, default=7895)
    p.add_argument("--out", type=Path, default=None, help="write the table here instead of Training/loadouts.json")
    p.add_argument("--extra", action="store_true", help="measure the EXTRA candidates (needs --out)")
    p.add_argument("--new", action="store_true", help="measure the NEW held-out batch (needs --out)")
    p.add_argument("--fall", action="store_true", help="measure the FALL batch (Featherfall; needs --out)")
    args = p.parse_args()
    if (args.extra or args.new or args.fall) and args.out is None:
        p.error("--extra, --new and --fall write a separate table: give --out")
    measured = FALL if args.fall else NEW if args.new else EXTRA if args.extra else LOADOUTS
    # slow fall: up held during jumps makes gravity a tenth while rising too (Player.cs:25835; review, Nov 2: about 24 tiles
    # against 10 without), and the reach lands far out, so the reach bots get more time
    hold_up = args.fall
    reach_ticks = 1200 if args.fall else REACH_TICKS
    n = len(measured)
    # bots: [hold jump x n][chain jumps x n][run x n][reach bots: one group of n per REACH_GROUPS entry]
    nb = (3 + len(REACH_GROUPS)) * n
    games = GameManager()
    name = "gear_measure"
    # No enemies: one hit's knockback stopped a run-up and made the reach random (Oct 27, the first reach measurement).
    # liquids off: cavern water or lava next to the cleared areas must not flow in
    games.launch("server", world="handmade", name=name, bridge_port=args.port, extra_args=["-fidelity", "npc_spawns=0,liquids=0"])
    try:
        games.call(name, "pause")
        print(games.call(name, "execute", code=build_code(2 * n, n), timeout=120)["result"])
        print(games.call(name, "execute", code="int k = 0; foreach (var npc in Main.npc) if (npc.active && !npc.townNPC) { npc.active = false; k++; } return k + \" npcs removed\";")["result"])
        games.call(name, "spawn_bots", count=nb, x=X0 + 3, y=FLOOR - 2, spread=0)
        bots = games.call(name, "state", all=True)["bots"][:nb]
        assert len(bots) == nb, f"{len(bots)} bots for {nb}"
        for k in range(nb):
            items = [it for it in measured[k % n][2] if not it.startswith("buff:")]
            buffs = [it[5:] for it in measured[k % n][2] if it.startswith("buff:")]
            ids = ", ".join(f"\"{it}\"" for it in items)
            bids = ", ".join(f"\"{b}\"" for b in buffs)
            code = (f"var p = Main.player[{bots[k]['player']}]; var names = new string[] {{ {ids} }}; var buffs = new string[] {{ {bids} }};\n"
                    "for (int i = 0; i < 5; i++) { int id = 0; if (i < names.Length && !ItemID.Search.TryGetId(names[i], out id)) throw new System.Exception(\"unknown item \" + names[i]); p.armor[3 + i].SetDefaults(id); }\n"
                    "foreach (var b in buffs) { if (!BuffID.Search.TryGetId(b, out int id)) throw new System.Exception(\"unknown buff \" + b); p.AddBuff(id, 216000, true); }\n"
                    "return 0;")
            games.call(name, "execute", code=code)

        def place():
            for k in range(nb):
                if k < 2 * n:
                    games.call(name, "teleport", bot=k, x=X0 + k * WIDTH + 2.5, y=FLOOR - 2.5)
                elif k < 3 * n:
                    games.call(name, "teleport", bot=k, x=LANE_X0 + 4, y=LANE_Y0 + (k - 2 * n) * LANE_GAP - 2.5)
                else:  # players pass through each other: all reach bots share the hall
                    games.call(name, "teleport", bot=k, x=REACH_X0 + 4, y=REACH_FLOOR - 2.5)
        place()
        games.call(name, "step", ticks=30, timeout=60)
        place()
        games.call(name, "step", ticks=20, timeout=60)
        ids = "var ids = new int[] { " + ", ".join(str(b["player"]) for b in bots[:n]) + " };\n"
        extra = games.call(name, "execute", code=ids + "return ids.Select(i => Main.player[i].ExtraJumps.ToArray().Count(s => s.Enabled)).ToArray();")["result"]
        stat_speed = games.call(name, "execute", code=ids + "return ids.Select(i => System.Math.Max(Main.player[i].maxRunSpeed, Main.player[i].accRunSpeed)).ToArray();")["result"]
        safe_fall = games.call(name, "execute", code=ids + (
            f"return ids.Select(i => {{ var p = Main.player[i]; return p.noFallDmg || p.equippedWings != null || p.slowFall ? {NO_FALL_LIMIT} : 25 + p.extraFall; }}).ToArray();"))["result"]
        state = games.call(name, "state", all=True)["bots"][:nb]
        start_y = [s["y"] for s in state]
        debris = games.call(name, "execute", code=(
            f"int k = 0; for (int x = {REACH_X0 + 1}; x < {REACH_X1}; x++) for (int y = {REACH_TOP}; y < {REACH_FLOOR}; y++) if (Main.tile[x, y].HasTile) k++; return k;"))["result"]
        if debris:
            raise RuntimeError(f"{debris} tiles inside the reach hall: the run-ups would be blocked")
        best_rise = [0.0] * (2 * n)
        top_speed = [0.0] * n
        last_press = [0] * n                # chain bots in the jump shafts
        nr = len(REACH_GROUPS) * n
        last_reach = [0] * nr               # chain bots in the reach hall
        takeoff = [None] * nr               # reach bots: (x, y, vx) when the jump is pressed
        reach = [None] * nr
        for t in range(RUNUP + reach_ticks):
            state = games.call(name, "state", all=True)["bots"][:nb]
            for k, s in enumerate(state):
                if k < 3 * n and t >= TICKS:
                    continue
                if k < 2 * n:
                    best_rise[k] = max(best_rise[k], start_y[k] - s["y"])
                if k < n:
                    games.call(name, "input", bot=k, jump=True, up=hold_up, ticks=1, wait=False)
                elif k < 2 * n:
                    games.call(name, "input", bot=k, jump=chain_jump(s, t, k - n, last_press), up=hold_up, ticks=1, wait=False)
                elif k < 3 * n:
                    if t >= TICKS - 100:  # steady state: the mean speed over the last 100 ticks
                        top_speed[k - 2 * n] += abs(s["vx"]) / 100
                    games.call(name, "input", bot=k, right=True, ticks=1, wait=False)
                else:
                    j = k - 3 * n
                    runup, chain = REACH_GROUPS[j // n]
                    if t < runup:
                        games.call(name, "input", bot=k, right=True, ticks=1, wait=False)
                        continue
                    if t == runup:
                        takeoff[j] = (s["x"], s["y"], s["vx"])
                    elif reach[j] is None and t > runup + 2 and s["on_ground"] and abs(s["y"] - takeoff[j][1]) < 0.5:
                        reach[j] = s["x"] - takeoff[j][0]
                    if reach[j] is not None or t >= runup + reach_ticks:
                        games.call(name, "input", bot=k, ticks=1, wait=False)
                    else:
                        jump = chain_jump(s, t - runup, j, last_reach) if chain else True
                        games.call(name, "input", bot=k, right=True, jump=jump, up=hold_up, ticks=1, wait=False)
            games.call(name, "step", ticks=1, timeout=30)
    finally:
        games.stop(name)
    table = []
    for i, (code, lname, items, split) in enumerate(measured):
        single, total = round(best_rise[i], 2), round(max(best_rise[i], best_rise[n + i]), 2)
        reach_one, reach_all, reach_short = (round(r, 2) if r is not None else -1 for r in (reach[i], reach[n + i], reach[2 * n + i]))
        reach_best = max(reach_one, reach_all)
        row = {"code": code, "name": lname, "items": items, "split": split, "jump_tiles": max(6, int(math.floor(total))),
               "air_gap_tiles": int(math.floor((reach_short + BODY_TILES) / 2)) if reach_short > 0 else 5,
               "safe_fall_tiles": int(safe_fall[i]),
               "features": [single, total, int(extra[i]), round(float(stat_speed[i]), 2), reach_best, int(safe_fall[i])],
               "measured_run_speed": round(top_speed[i], 2), "measured_reach": [reach_one, reach_all, reach_short],
               "takeoff_speed": round(abs(takeoff[n + i][2]), 2) if takeoff[n + i] else None}
        table.append(row)
        print(f"{lname:32s} {split:5s} jump {single:6.2f}  total {total:6.2f}  extra {extra[i]}  top speed {float(stat_speed[i]):.2f} "
              f"(measured {top_speed[i]:.2f}) px/tick  reach {reach_one:6.2f} / {reach_all:6.2f} tiles at {row['takeoff_speed']} px/tick, short run-up {reach_short:6.2f}  "
              f"safe fall {safe_fall[i]}  -> planner jump {row['jump_tiles']}, gap {row['air_gap_tiles']}")
    out = args.out or TABLE
    out.write_text(json.dumps(table, indent=1))
    if args.out is None:
        (OUT / "gear_measure.json").write_text(json.dumps(table, indent=1))
    print(f"wrote {out}")


def chain_jump(s, t, i, last_press):
    """Jump input of a bot that starts every extra jump at the top of the previous one: release for one tick at the
    apex, press again next tick."""
    if t > 3 and s["vy"] >= 0 and t - last_press[i] > 4:
        last_press[i] = t + 1
        return False
    return True


if __name__ == "__main__":
    main()
