"""The E2 reference subset (results/training/e2_prereg.md, "Reference subset"): route keys (world, start, target,
loadout) whose honest waypoint differed (differ > 0) in at least 2 of the base's 3 zero-shot repeats at N = 8. Writes
results/training/e2_subset.json.

    python Training/experiments/e2_subset.py
"""
import json
from collections import defaultdict
from pathlib import Path

RUN = Path(__file__).resolve().parents[2] / "results" / "training" / "navigate_v8"
OUT = RUN.parent / "e2_subset.json"


def keys_of(tag: str) -> dict:
    """key -> differed in any episode of this repeat (a key can repeat inside one log: the fixed source cycles)."""
    out = defaultdict(bool)
    files = sorted(RUN.glob(f"honest_{tag}_*.jsonl"))
    assert files, f"no honest logs for {tag}"
    for f in files:
        world = f.stem[len(f"honest_{tag}_"):]
        for line in f.read_text().splitlines():
            r = json.loads(line)
            out[(world, *r["start"], *r["target"], r["loadout"])] |= r["differ"] > 0
    return out


subset, sizes = {}, {}
for s in ("big", "bend"):
    reps = [keys_of(f"e2ref_h8_{s}_r{k}") for k in (1, 2, 3)]
    every = set().union(*reps)
    chosen = sorted(k for k in every if sum(r.get(k, False) for r in reps) >= 2)
    subset[s] = [list(k) for k in chosen]
    sizes[s] = {"keys": len(every), "subset": len(chosen),
                "per_repeat_differ": [sum(r.values()) for r in reps]}
OUT.write_text(json.dumps({"rule": "differ > 0 in >= 2 of 3 base zero-shot repeats, N = 8, E2 build", "sizes": sizes,
                           "keys": subset}, indent=1) + "\n")
print(json.dumps(sizes, indent=1))
