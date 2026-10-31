"""Does holding jump after the wings' time is used up matter? Fledgling Wings over the chasm test's chasms through the
policy's interface (4-tick decisions). A bot runs right from 30 tiles before the edge, presses jump 2 tiles from it, holds
jump while wing time lasts, then:
  hold: keeps holding jump;   drop: releases it;   tap: presses it every other decision (as navigate_v6 does).
Always pressing right. Crossed = standing beyond the far edge; died = fell onto the spikes."""
import sys
from pathlib import Path

REPO = Path(r"C:\Users\User\Documents\My Games\Terraria\hookwt\FirstMod_Sp")
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(REPO / "Training"))
from terraria_mcp.game import GameManager  # noqa: E402
from navigate.chasm import CF, regions  # noqa: E402

TEST = [r for r in regions() if r[0] in (12, 16, 20, 24, 28, 32)]
MODES = ("hold", "drop", "tap")
bots_spec = [(r, mode) for r in TEST for mode in MODES]
games = GameManager()
name = "probe_glide"
games.launch("server", world="handmade", name=name, bridge_port=7971, extra_args=["-fidelity", "npc_spawns=0,liquids=0"])
try:
    games.call(name, "pause")
    games.call(name, "execute", code="foreach (var npc in Main.npc) if (npc.active && !npc.townNPC) npc.active = false; return 0;")
    n = len(bots_spec)
    games.call(name, "spawn_bots", count=n, x=TEST[0][3] - 30, y=CF - 2, spread=0)
    bots = games.call(name, "state", all=True)["bots"][:n]
    for b in bots:
        games.call(name, "execute", code=f"var p = Main.player[{b['player']}]; for (int i = 3; i < 8; i++) p.armor[i].TurnToAir(); p.armor[3].SetDefaults(ItemID.CreativeWings); return 0;")
    for _ in range(2):
        for k, (r, _) in enumerate(bots_spec):
            games.call(name, "teleport", bot=k, x=r[3] - 30, y=CF - 2)
        games.call(name, "step", ticks=20, timeout=60)
    ids = "var ids = new int[] { " + ", ".join(str(b["player"]) for b in bots) + " };\n"
    games.call(name, "execute", code=ids + "foreach (int i in ids) { var p = Main.player[i]; p.immune = false; p.immuneTime = 0; } return 0;")
    took_off = [None] * n
    result, apex = [None] * n, [0.0] * n
    for d in range(200):
        state = games.call(name, "state", all=True)["bots"][:n]
        wing = games.call(name, "execute", code=ids + "return ids.Select(i => Main.player[i].wingTime).ToArray();")["result"]
        for k, ((w, x0, x1, cx, _, _), mode) in enumerate(bots_spec):
            s = state[k]
            if result[k] is None:
                if s["dead"] or s["y"] > CF + 5:
                    result[k] = f"died ({s['x'] - cx:+.1f} from the near edge)"
                elif took_off[k] is not None and s["on_ground"] and s["x"] > cx + w:
                    result[k] = f"crossed, landed {s['x'] - cx - w:.1f} past the far edge"
            jump = False
            if result[k] is None:
                if took_off[k] is None and s["x"] >= cx - 2:
                    took_off[k] = d
                if took_off[k] is not None:
                    jump = True
                    if wing[k] <= 0 and d > took_off[k] + 2:
                        jump = mode == "hold" or (mode == "tap" and d % 2 == 0)
                    apex[k] = max(apex[k], (CF - 1) - (s["y"] + 21 / 16))
            games.call(name, "input", bot=k, right=True, jump=jump, ticks=4, wait=False)
        games.call(name, "step", ticks=4, timeout=30)
    for k, ((w, *_), mode) in enumerate(bots_spec):
        print(f"width {w:2d} {mode:5s}: {result[k] or 'still in the air or short'}  (highest {apex[k]:.1f} tiles above the floor)")
finally:
    games.stop(name)
