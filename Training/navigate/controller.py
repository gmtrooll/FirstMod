"""Controller v0 and its macros (docs/Controller Plan.md): runs planner v0's subgoals on one bot through the task driver
(navigate.task_env), checks every call against the game state afterwards, and recovers by retrying (retry from the new
position, the next landmark, a scripted walk outward when no source is known). Every call is logged with its outcome
and reason code. Macros act through player inputs only (protocol v3: movement, use, slot, aim); crafting is the
bridge's abstract `craft` (the game's own recipe checks).

    env = TaskEnv("dev_01", obs=config["obs"], extra_args=planner_args(True, True, True) + ["-envhonest", "8"])
    ctl = Controller(env, policy, Planner(env.bridge("recipes")))
    ctl.run("Work Bench")   # -> {"success": bool, "calls": [...], "decisions": n}
"""

import math
import time
from dataclasses import dataclass, field

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from navigate.planner import Planner, Step  # noqa: E402
from terraria_mcp.bridge import BridgeError  # noqa: E402

REASONS = ("no path", "timed out", "died", "not in reach", "missing ingredient", "inventory full", "no known source",
           "undetected", "not placed")
TREE, WORK_BENCH, FURNACE = 5, 18, 17          # tile ids
SOURCE_KIND = {"tree": "tree", "stone": "stone", "copper_ore": "copper_ore", "tin_ore": "tin_ore"}
PLACED_TILE = {36: WORK_BENCH, 33: FURNACE}     # item -> the tile it places
STATION_ITEM = {v: k for k, v in PLACED_TILE.items()}
STATION_KIND = {WORK_BENCH: "work_bench", FURNACE: "furnace"}  # landmark kinds
PLACED_WIDTH = {36: 2, 33: 3}                   # tiles wide (Work Bench 2x1 origin (0,0); Furnace 3x2: FS)
PLACED_ORIGIN = {36: 0, 33: 1}                  # the column aimed at, from the left edge (origin x)
CHOP_DECISIONS = 140                            # ~560 ticks per trunk tile attempt (13 hits x 21 ticks: ~273, FS)


@dataclass
class Call:
    kind: str
    target: str
    ok: bool
    reason: str = ""
    decisions: int = 0
    attempt: int = 1
    detail: dict = field(default_factory=dict)


class Controller:
    def __init__(self, env, policy, planner: Planner, recovery: bool = True, retries: int = 2, goto_decisions: int = 600,
                 log=print):
        self.env, self.policy, self.planner = env, policy, planner
        self.recovery, self.retries, self.goto_decisions = recovery, retries, goto_decisions
        self.calls = []
        self.log = log
        self.placed = set()  # station tiles placed by this task

    # ---------- state ----------

    def state(self) -> dict:
        return self.env.bridge("state", bot=0)

    def feet(self):
        s = self.state()
        return int(s["x"]), int(s["y"] + 1.25)  # body centre -> feet cell (42 px body: centre ~1.3 tiles above the feet)

    def inventory(self) -> dict:
        inv = {}
        for s in self.env.bridge("inventory", bot=0)["slots"]:
            inv[s["item"]] = inv.get(s["item"], 0) + s["stack"]
        return inv

    def slot_of(self, item: int):
        for s in self.env.bridge("inventory", bot=0)["slots"]:
            if s["item"] == item:
                return s["slot"]
        return None

    def tile(self, x, y) -> int:
        return self.env.bridge("tile", x=x, y=y)["type"]

    def landmarks(self, kind, n=5):
        return self.env.bridge("landmarks", bot=0, kind=kind, n=n)["nearest"]

    def record(self, call: Call) -> Call:
        self.calls.append(call)
        self.log(f"  {call.kind:6s} {call.target:22s} {'ok' if call.ok else 'FAIL ' + call.reason}"
                 f" ({call.decisions} decisions, attempt {call.attempt})")
        return call

    # ---------- skills and macros ----------

    def goto(self, x, y, attempt=1) -> Call:
        r = self.env.goto(x, y, self.policy, self.goto_decisions)
        reason = {"reached": "", "died": "died", "timed out": "timed out"}[r["result"]]
        return self.record(Call("goto", f"({x},{y})", r["result"] == "reached", reason, r["decisions"], attempt,
                                {"feet": self.feet(), "distance_left": round(r["distance_left"], 1)}))

    def idle(self, n=1, **action):
        for _ in range(n):
            self.env.step(**action)

    def chop(self, x, y, attempt=1) -> Call:
        """Fell the tree whose lowest trunk tile is (x, y): stand beside it, aim at the trunk, hold use."""
        axe = self.slot_of(3506)  # Copper Axe (the kit)
        if axe is None or axe > 9:
            return self.record(Call("chop", f"({x},{y})", False, "missing ingredient", 0, attempt, {"why": "no axe in the hotbar"}))
        fx, fy = self.feet()
        side = -2 if fx <= x else 2
        stand = self.goto(x + side, y, attempt)
        if not stand.ok:
            return self.record(Call("chop", f"({x},{y})", False, stand.reason, stand.decisions, attempt))
        n = 0
        while n < CHOP_DECISIONS and self.tile(x, y) == TREE:
            self.idle(10, use=1, slot=axe, aim=(x, y))
            n += 10
        if self.tile(x, y) == TREE:
            around = {dx: self.env.bridge("tile", x=x + dx, y=y)["type"] for dx in (-1, 0, 1)}
            return self.record(Call("chop", f"({x},{y})", False, "not in reach", n, attempt,
                                    {"feet": self.feet(), "row": around, "above": self.tile(x, y - 1)}))
        # pick up: walk over the fallen wood (grab range 42 px) on both sides of the trunk
        for h, k in ((2, 6), (0, 12), (2, 6)):
            self.idle(k, h=h)
        return self.record(Call("chop", f"({x},{y})", True, "", n + 24, attempt))

    def explore(self, attempt) -> Call:
        """No known source: a scripted walk outward (alternating sides by attempt), then the caller looks again."""
        h = 2 if attempt % 2 else 0
        self.idle(60, h=h, jump=0)
        return self.record(Call("explore", "walk " + ("right" if h == 2 else "left"), True, "", 60, attempt))

    def gather(self, step: Step) -> Call:
        kind = SOURCE_KIND.get(step.source)
        start = self.inventory().get(step.item, 0)
        want = start + step.count
        if step.source == "given":
            ok = start >= want
            return self.record(Call("gather", step.name, ok, "" if ok else "no known source"))
        tried = set()
        for attempt in range(1, 1 + (self.retries + 1) * 4):
            have = self.inventory().get(step.item, 0)
            if have >= want:
                return self.record(Call("gather", f"{step.name} x{step.count}", True, "", 0, attempt))
            known = [m for m in self.landmarks(kind, 8) if (m["x"], m["y"]) not in tried]
            if not known:
                if not self.recovery:
                    return self.record(Call("gather", f"{step.name} x{step.count}", False, "no known source", 0, attempt))
                self.explore(attempt)
                continue
            m = known[0]
            tried.add((m["x"], m["y"]))
            if kind == "tree":
                c = self.chop(m["x"], m["y"], attempt)
            else:
                return self.record(Call("gather", f"{step.name} x{step.count}", False, "no known source", 0, attempt,
                                        {"why": f"no macro for {kind} yet (mine comes with T2)"}))
            if not c.ok and not self.recovery:
                return self.record(Call("gather", f"{step.name} x{step.count}", False, c.reason, c.decisions, attempt))
        have = self.inventory().get(step.item, 0)
        return self.record(Call("gather", f"{step.name} x{step.count}", have >= want, "" if have >= want else "no known source",
                                0, attempt, {"have": have, "want": want}))

    def to_station(self, tile) -> Call:
        """Stand next to the nearest known station: crafting needs it within the player's adjacency range (FS:
        AdjTiles, ~4 tiles across, 3 up and down); the pickup walk after a chop can leave the bot ~9 tiles away."""
        near = self.landmarks(STATION_KIND[tile], 6)
        if not near:
            return self.record(Call("goto", STATION_KIND[tile], False, "no known source"))
        m = near[0]
        if m["distance"] <= 3:
            return Call("goto", STATION_KIND[tile], True)
        y = max(k["y"] for k in near if abs(k["x"] - m["x"]) <= 2)  # the station's bottom row: a feet row beside it
        c = self.goto(m["x"] - 1, y)
        return c if c.ok else self.goto(m["x"] + PLACED_WIDTH[STATION_ITEM[tile]], y, attempt=2)

    def craft(self, step: Step) -> Call:
        for tile in self.planner.by_item[step.item][0]["tiles"]:
            if tile in STATION_KIND:
                c = self.to_station(tile)
                if not c.ok:
                    return self.record(Call("craft", step.name, False, c.reason, c.decisions, 1, {"why": "station not reached"}))
        before = self.inventory().get(step.item, 0)
        for k in range(step.count):
            try:
                self.env.bridge("craft", bot=0, item=step.item)
            except BridgeError as e:  # the game's checks refused: missing ingredient or station
                return self.record(Call("craft", step.name, False, "missing ingredient", 0, 1, {"error": str(e)}))
        after = self.inventory().get(step.item, 0)
        ok = after > before
        return self.record(Call("craft", f"{step.name} x{step.count}", ok, "" if ok else "undetected"))

    def place(self, step: Step, attempt=1) -> Call:
        slot = self.slot_of(step.item)
        if slot is None:
            return self.record(Call("place", step.name, False, "missing ingredient", 0, attempt))
        if slot > 9:
            return self.record(Call("place", step.name, False, "not in reach", 0, attempt, {"why": f"item in slot {slot}, not the hotbar"}))
        tile = PLACED_TILE[step.item]
        width = PLACED_WIDTH[step.item]
        if attempt > 1:  # recovery: no valid cell where the bot stood; walk a few tiles (alternating sides) and look again
            self.idle(8, h=2 if attempt % 2 == 0 else 0, jump=0)
        for _ in range(30):  # the feet row is only right on the ground
            if self.state()["on_ground"]:
                break
            self.idle(1)
        fx, fy = self.feet()
        # a cell whose columns all have solid ground below and nothing but cuttable plants in the way (FS: TileObjectData)
        tried, skipped = 0, {}
        for dx in (1, 2, -2, -3, 3, -4, 4):
            x = fx + dx
            cols = [self.env.bridge("tile", x=x + k, y=fy) for k in range(width)]
            under = [self.env.bridge("tile", x=x + k, y=fy + 1) for k in range(width)]
            if not all(u["solid"] for u in under) or any(c["has"] and not c["cut"] for c in cols):
                skipped[dx] = {"under": [u["type"] if u["has"] else -1 for u in under],
                               "in_way": [c["type"] for c in cols if c["has"] and not c["cut"]]}
                continue
            tried += 1
            self.idle(6, use=1, slot=slot, aim=(x + PLACED_ORIGIN[step.item], fy))  # the furnace aims at its bottom middle
            self.idle(2)  # release
            if any(self.tile(x + k, fy) == tile for k in range(width)):
                self.placed.add(tile)
                return self.record(Call("place", step.name, True, "", 8 * tried, attempt, {"at": (x, fy)}))
        reason = "not placed" if tried else "not in reach"  # no valid cell within reach of where the bot stands
        return self.record(Call("place", step.name, False, reason, 8 * tried, attempt,
                                {"cells_tried": tried, "feet": (fx, fy), "skipped": skipped}))

    # ---------- the task ----------

    def run(self, goal, n: int = 1, budget_s: float = 1800) -> dict:
        t0, d0 = time.time(), self.env.decisions
        inv = self.inventory()
        plan = self.planner.obtain(goal, n, inventory=inv, stations=self.placed)
        self.log(f"plan for {goal} x{n}: " + " | ".join(map(str, plan)))
        for step in plan:
            if time.time() - t0 > budget_s:
                self.record(Call("task", goal, False, "timed out"))
                break
            c = {"gather": self.gather, "craft": self.craft, "place": self.place}[step.kind](step)
            if not c.ok:
                if not self.recovery:
                    break
                c = (self.place(step, attempt=2) if step.kind == "place"  # one retry
                     else {"gather": self.gather, "craft": self.craft}[step.kind](step))
                if not c.ok:
                    break
        success = self.inventory().get(self.planner.item_id(goal), 0) >= n or PLACED_TILE.get(self.planner.item_id(goal)) in self.placed
        return {"goal": goal, "success": bool(success), "decisions": self.env.decisions - d0, "seconds": round(time.time() - t0, 1),
                "calls": [c.__dict__ for c in self.calls], "plan": [str(s) for s in plan]}
