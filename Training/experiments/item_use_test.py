"""Controller Plan step 1: can a fake-player bot use items on a dedicated server? Chop a forest tree with a Copper Axe,
pick up the wood, craft a Work Bench (bridge `craft`), place it. No -env (a plain server: drops on, nothing restored).
Run from the oracle worktree with TML_TRAIN_SAVE_DIR = tModLoader-Hooks (the build with the new commands)."""
import json
import sys
from pathlib import Path

WT = Path(r"C:\Users\User\Documents\My Games\Terraria\tModLoader\ModSources\FirstMod_Sp")
sys.path.insert(0, str(WT / "tools"))
from terraria_mcp.game import GameManager  # noqa: E402

WORLD = sys.argv[1] if len(sys.argv) > 1 else "train_01"
g = GameManager()
name = "itemtest"
out = {}


def call(cmd, **a):
    return g.call(name, cmd, timeout=120, **a)


def run(code):
    return call("execute", code=code)["result"]


def inv():
    return {s["name"]: s["stack"] for s in call("inventory", bot=0)["slots"]}


g.launch("server", world=WORLD, name=name, bridge_port=7991, extra_args=[])
try:
    print("spawn", call("spawn_bots", count=1))
    print("give axe", call("give", bot=0, item="CopperAxe"))
    out["start_inventory"] = inv()
    # the nearest forest tree trunk base to the spawn point: a tree tile (5) standing on grass (2)
    tree = json.loads(run("""
        int sx = Main.spawnTileX, sy = Main.spawnTileY; int bx = -1, by = -1; int best = int.MaxValue;
        for (int x = sx - 150; x < sx + 150; x++) for (int y = sy - 60; y < sy + 40; y++) {
            var t = Main.tile[x, y]; var b = Main.tile[x, y + 1];
            if (t.HasTile && t.TileType == 5 && b.HasTile && b.TileType == 2) {
                int d = System.Math.Abs(x - sx) + System.Math.Abs(y - sy);
                if (d < best) { best = d; bx = x; by = y; }
            }
        }
        int h = 0; while (by - h > 0 && Main.tile[bx, by - h].HasTile && Main.tile[bx, by - h].TileType == 5) h++;
        return Newtonsoft.Json.JsonConvert.SerializeObject(new { x = bx, y = by, height = h });"""))
    print("tree", tree)
    out["tree"] = tree
    x, y = tree["x"], tree["y"]
    slots = call("inventory", bot=0)["slots"]
    axe = next(s["slot"] for s in slots if s["name"] == "Copper Axe")
    if axe > 9:
        raise SystemExit(f"the axe landed in slot {axe}, outside the hotbar")
    print("select", call("select", bot=0, slot=axe))
    # stand 2 tiles left of the trunk, feet on the floor row (teleport sets the centre: body centre ~1.3 tiles above the feet)
    print("teleport", call("teleport", bot=0, x=x - 2, y=y - 1))
    for attempt in range(3):
        call("input", bot=0, use=True, aim={"x": x, "y": y}, ticks=420, wait=True, timeout_ms=120000)
        alive = run(f"return (Main.tile[{x},{y}].HasTile && Main.tile[{x},{y}].TileType == 5).ToString();")
        print("after chop", attempt, "trunk still there:", alive)
        if alive == "False":
            break
    out["trunk_cut"] = alive == "False"
    call("input", bot=0, left=True, ticks=30, wait=True)   # walk over the drops both ways
    call("input", bot=0, right=True, ticks=60, wait=True)
    call("input", bot=0, left=True, ticks=30, wait=True)
    out["after_chop"] = inv()
    print("inventory after chop", out["after_chop"])
    wood = out["after_chop"].get("Wood", 0)
    if wood < 10:
        print("topping up wood for the craft test:", call("give", bot=0, item="Wood", stack=10 - wood))
        out["wood_given"] = 10 - wood
    print("craft", call("craft", bot=0, item="WorkBench"))
    out["after_craft"] = inv()
    slots = call("inventory", bot=0)["slots"]
    wb = next((s["slot"] for s in slots if s["name"] == "Work Bench"), None)
    out["crafted"] = wb is not None
    if wb is not None and wb <= 9:
        call("select", bot=0, slot=wb)
        fx, fy = run("var p = Main.player[FirstMod_Sp.Common.Systems.BotManagerSystem.ActiveBots[0]]; return $\"{(int)(p.Center.X / 16f) + 2},{(int)((p.Bottom.Y - 1f) / 16f)}\";").split(",")
        fx, fy = int(fx), int(fy)
        call("input", bot=0, use=True, aim={"x": fx, "y": fy}, ticks=40, wait=True)
        placed = run(f"return (Main.tile[{fx},{fy}].HasTile && Main.tile[{fx},{fy}].TileType == 18 || Main.tile[{fx - 1},{fy}].TileType == 18 || Main.tile[{fx + 1},{fy}].TileType == 18).ToString();")
        out["placed"] = placed == "True"
        out["after_place"] = inv()
    print(json.dumps(out, indent=1))
finally:
    g.stop(name)
