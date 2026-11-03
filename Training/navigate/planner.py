"""Planner v0 (docs/Controller Plan.md): symbolic backward chaining over the game's recipe graph (the bridge's `recipes`
export: result, ingredients, recipe groups, stations), with a hand-written gather-source table. obtain(item, n) ->
an ordered list of subgoals: gather(kind, n), place(item), craft(item, times). No choice between alternative recipes
(the first one found) and no replanning: the controller retries calls, it does not re-plan (v0).

    recipes = env.bridge("recipes")["result"]
    plan = Planner(recipes).obtain("Work Bench", 1, inventory={})
"""

import math
from dataclasses import dataclass, field

# item id -> how the bot gets it without crafting (v0; the architecture wants this from exported drop data later)
SOURCES = {
    9: "tree",          # Wood (forest trees: the Work Bench needs plain Wood)
    3: "stone",         # Stone Block
    12: "copper_ore",   # Copper Ore
    699: "tin_ore",     # Tin Ore
    23: "given",        # Gel (slimes; given in T2: no combat yet)
}
# station tile -> the item that places it (v0: the stations of the L2 tasks)
STATION_ITEMS = {18: 36, 17: 33, 16: 35}  # Work Bench, Furnace, Iron Anvil


@dataclass
class Step:
    kind: str           # gather | place | craft
    item: int           # item id gathered, placed or crafted
    count: int = 1      # items to gather, or crafts to make
    source: str = ""    # gather: the source kind
    name: str = ""

    def __str__(self):
        return f"{self.kind} {self.name or self.item}" + (f" x{self.count}" if self.count != 1 else "") + (f" ({self.source})" if self.source else "")


@dataclass
class Planner:
    export: dict                       # the bridge's `recipes` result
    sources: dict = field(default_factory=lambda: dict(SOURCES))
    station_items: dict = field(default_factory=lambda: dict(STATION_ITEMS))

    def __post_init__(self):
        self.by_item = {}
        self.names = {}
        for r in self.export["recipes"]:
            self.by_item.setdefault(r["item"], []).append(r)
            self.names[r["item"]] = r["name"]
            for ing in r["ingredients"]:
                self.names[ing["item"]] = ing["name"]
        self.groups = {int(k): set(v["items"]) for k, v in self.export.get("groups", {}).items()}

    @classmethod
    def from_bridge(cls, call) -> "Planner":
        """The whole recipe table from the bridge, page by page (call: e.g. TaskEnv.bridge)."""
        page = call("recipes")
        export = {"recipes": list(page["recipes"]), "groups": page["groups"]}
        while page.get("next") is not None:
            page = call("recipes", offset=page["next"])
            export["recipes"] += page["recipes"]
        return cls(export)

    def item_id(self, item) -> int:
        if isinstance(item, int):
            return item
        for i, n in self.names.items():
            if n == item:
                return i
        raise KeyError(f"no recipe mentions {item!r}")

    def accepted(self, recipe: dict, ingredient: int) -> set:
        """Items that count for an ingredient: itself, and every member of a recipe group of the recipe containing it."""
        ok = {ingredient}
        for g in recipe.get("groups", []):
            if ingredient in self.groups.get(g, ()):
                ok |= self.groups[g]
        return ok

    def obtain(self, item, n: int = 1, inventory: dict = None, stations: set = None) -> list:
        """Subgoals that leave n of item in the inventory. inventory: item id -> count (consumed as the plan goes);
        stations: station tiles already placed in reach of the work area."""
        inv = dict(inventory or {})
        placed = set(stations or ())
        plan = []
        self._obtain(self.item_id(item), n, inv, placed, plan, depth=0)
        return plan

    def _have(self, inv, items) -> int:
        return sum(inv.get(i, 0) for i in items)

    def _take(self, inv, items, n):
        for i in sorted(items, key=lambda i: -inv.get(i, 0)):
            k = min(n, inv.get(i, 0))
            inv[i] = inv.get(i, 0) - k
            n -= k
            if n == 0:
                return

    def _obtain(self, item, n, inv, placed, plan, depth, accept=None):
        if depth > 12:
            raise RecursionError(f"recipe chain too deep at item {item}")
        accept = accept or {item}
        have = self._have(inv, accept)
        if have >= n:
            return
        need = n - have
        if item in self.sources:
            plan.append(Step("gather", item, need, self.sources[item], self.names.get(item, "")))
            inv[item] = inv.get(item, 0) + need
            return
        recipes = self.by_item.get(item)
        if not recipes:
            raise KeyError(f"no source or recipe for item {item} ({self.names.get(item, '?')})")
        r = recipes[0]
        times = math.ceil(need / r["stack"])
        # stations first (a station's own ingredients must not come out of this recipe's), then each ingredient, set
        # aside as soon as it is obtained (siblings must not count it: the validity check caught both, Nov 3)
        for tile in r["tiles"]:
            if tile in placed:
                continue
            station = self.station_items.get(tile)
            if station is None:
                raise KeyError(f"no item known for station tile {tile} (recipe {r['name']})")
            self._obtain(station, 1, inv, placed, plan, depth + 1)
            plan.append(Step("place", station, 1, name=self.names.get(station, "")))
            inv[station] -= 1
            placed.add(tile)
        for ing in r["ingredients"]:
            ok = self.accepted(r, ing["item"])
            self._obtain(ing["item"], ing["stack"] * times, inv, placed, plan, depth + 1, accept=ok)
            self._take(inv, ok, ing["stack"] * times)
        plan.append(Step("craft", item, times, name=r["name"]))
        inv[item] = inv.get(item, 0) + r["stack"] * times

    def validity(self, items=None) -> dict:
        """Offline plan-validity check: for every item reachable from the source table (or the given ones), a plan from
        an empty inventory executes in order in a simulated inventory (gathers add, crafts need their ingredients and
        placed stations). Returns item name -> "ok" or the reason."""
        out = {}
        for item in items or list(self.by_item):
            name = self.names.get(item, str(item))
            try:
                plan = self.obtain(item, 1)
            except (KeyError, RecursionError) as e:
                out[name] = f"no plan: {e}"
                continue
            out[name] = self.simulate(plan, item)
        return out

    def simulate(self, plan, goal) -> str:
        inv, placed = {}, set()
        tile_of = {v: k for k, v in self.station_items.items()}
        for step in plan:
            if step.kind == "gather":
                inv[step.item] = inv.get(step.item, 0) + step.count
            elif step.kind == "place":
                if inv.get(step.item, 0) < 1:
                    return f"places {step} without having it"
                inv[step.item] -= 1
                placed.add(tile_of[step.item])
            else:
                r = self.by_item[step.item][0]
                for t in r["tiles"]:
                    if t not in placed:
                        return f"crafts {step} without station tile {t}"
                for ing in r["ingredients"]:
                    ok = self.accepted(r, ing["item"])
                    if self._have(inv, ok) < ing["stack"] * step.count:
                        return f"crafts {step} without enough of item {ing['item']}"
                    self._take(inv, ok, ing["stack"] * step.count)
                inv[step.item] = inv.get(step.item, 0) + r["stack"] * step.count
        return "ok" if inv.get(goal, 0) >= 1 else "goal not in the inventory at the end"
