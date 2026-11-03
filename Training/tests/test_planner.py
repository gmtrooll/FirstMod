"""Planner v0 on the L2 task recipes (values from the game's Recipe.cs; docs/Controller Facts.md)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from navigate.planner import Planner  # noqa: E402

EXPORT = {"recipes": [
    {"index": 0, "item": 36, "name": "Work Bench", "stack": 1, "ingredients": [{"item": 9, "name": "Wood", "stack": 10}], "groups": [], "tiles": []},
    {"index": 1, "item": 8, "name": "Torch", "stack": 3, "ingredients": [{"item": 23, "name": "Gel", "stack": 1}, {"item": 9, "name": "Wood", "stack": 1}],
     "groups": [-1], "tiles": []},
    {"index": 2, "item": 33, "name": "Furnace", "stack": 1, "ingredients": [{"item": 3, "name": "Stone Block", "stack": 20}, {"item": 9, "name": "Wood", "stack": 4},
                                                                          {"item": 8, "name": "Torch", "stack": 3}], "groups": [-1], "tiles": [18]},
    {"index": 3, "item": 20, "name": "Copper Bar", "stack": 1, "ingredients": [{"item": 12, "name": "Copper Ore", "stack": 3}], "groups": [], "tiles": [17]},
    {"index": 4, "item": 32, "name": "Wooden Table", "stack": 1, "ingredients": [{"item": 9, "name": "Wood", "stack": 8}], "groups": [], "tiles": [18]},
], "groups": {"-1": {"name": "Any Wood", "items": [9, 620, 619]}}}


def kinds(plan):
    return [(s.kind, s.item, s.count) for s in plan]


def test_work_bench():
    assert kinds(Planner(EXPORT).obtain("Work Bench")) == [("gather", 9, 10), ("craft", 36, 1)]


def test_inventory_and_stations_are_used():
    p = Planner(EXPORT)
    assert kinds(p.obtain("Work Bench", inventory={9: 15})) == [("craft", 36, 1)]
    assert kinds(p.obtain("Wooden Table", stations={18})) == [("gather", 9, 8), ("craft", 32, 1)]


def test_station_wood_is_not_the_recipes_wood():
    # the bench's 10 wood and the table's 8 are separate (siblings must not share a pool)
    assert kinds(Planner(EXPORT).obtain("Wooden Table")) == [("gather", 9, 10), ("craft", 36, 1), ("place", 36, 1), ("gather", 9, 8), ("craft", 32, 1)]


def test_every_plan_is_valid():
    assert set(Planner(EXPORT).validity().values()) == {"ok"}
