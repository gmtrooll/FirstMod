"""results/training/air_retest_rule.txt applied: the carpet chasm and the trained water bar pooled over 4 runs (the first
run + r2..r4), air_10m against navigate_v7. python decide_air_retest.py"""
import json
from pathlib import Path

R = Path(__file__).resolve().parents[2] / "results" / "training"
RUN, REF = "air_10m", "navigate_v7"
WATER_TRAIN = "flipper neptune flipper_tsunami water_walking_boots lava_waders".split()
TAGS = ["", "_r2", "_r3", "_r4"]
results = []


def bar(name, ok, text):
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name:58s} {text}")


def chasm(run):
    """{loadout: {width: (wins, n)}} pooled over the 4 chasm runs (success * repeats)."""
    out = {}
    for t in TAGS:
        d = json.loads((R / run / f"chasm_air16{t}.json").read_text())
        for l, ws in d["success"].items():
            for w, v in ws.items():
                k = out.setdefault(l, {}).setdefault(int(w), [0, 0])
                k[0] += round(v["success"] * d["repeats"])
                k[1] += d["repeats"]
    return out


def water(run, loadout):
    """(wins, n) over the 4 runs of air_w_<loadout>, on the ids both models have in each run."""
    w = n = 0
    for t in TAGS:
        a = {e["id"]: e for e in json.loads((R / RUN / f"eval_air_w_{loadout}{t}.json").read_text())["episodes"]}
        b = {e["id"]: e for e in json.loads((R / REF / f"eval_air_w_{loadout}{t}.json").read_text())["episodes"]}
        es = a if run == RUN else b
        for k in set(a) & set(b):
            w += es[k]["win"]
            n += 1
    return w, n


c = chasm(RUN)
carpet = {w: v for w, v in c["carpet"].items() if w >= 28}
wins, n = sum(v[0] for v in carpet.values()), sum(v[1] for v in carpet.values())
low = min(v[0] / v[1] for v in carpet.values())
bar("carpet chasm 28-72 pooled >= 0.85, no width below 0.5", wins / n >= 0.85 and low >= 0.5, f"{wins}/{n} = {wins / n:.3f}, min {low:.2f}")
print("        " + " ".join(f"{w}:{v[0]}/{v[1]}" for w, v in sorted(carpet.items())))
wg = [c["wings"][w] for w in (20, 24)]
bar("wings chasm 20+24 pooled >= 0.6", sum(v[0] for v in wg) / sum(v[1] for v in wg) >= 0.6,
    f"{sum(v[0] for v in wg)}/{sum(v[1] for v in wg)}")
ref = chasm(REF)
ref_runs = []
for t in TAGS[1:]:
    s = json.loads((R / REF / f"chasm_air16{t}.json").read_text())["success"]["carpet"]
    ref_runs.append([v["success"] for w, v in s.items() if int(w) >= 28])
rc = sum(sum(x) for x in ref_runs) / sum(len(x) for x in ref_runs)
print(f"      control: {REF} carpet 28-72 over r2..r4 {rc:.3f} ({'inside' if 0.91 <= rc <= 0.96 else 'OUTSIDE: investigate'} 0.91-0.96)")
print(f"      {RUN} per run: " + " ".join(f"{sum(json.loads((R / RUN / f'chasm_air16{t}.json').read_text())['success']['carpet'][w]['success'] for w in ('28', '32', '40', '48', '56', '64', '72')) / 7:.2f}" for t in TAGS))

rows = [(l, water(RUN, l), water(REF, l)) for l in WATER_TRAIN]
below = [l for l, a, b in rows if a[0] / a[1] < b[0] / b[1]]
bar("none of the 5 trained water loadouts below REF (4 runs)", not below, f"below: {below}")
for l, a, b in rows:
    print(f"        {l:22s} {100 * a[0] / a[1]:5.1f} vs {100 * b[0] / b[1]:5.1f} n {a[1]}")
A = [sum(a[i] for _, a, _ in rows) for i in (0, 1)]
B = [sum(b[i] for _, _, b in rows) for i in (0, 1)]
x, y = 100 * A[0] / A[1], 100 * B[0] / B[1]
bar("5 trained water loadouts pooled >= REF + 10 (4 runs)", x >= y + 10, f"{x:.1f} vs {y:.1f} ({x - y:+.1f}) episodes {A[1]}")
print("PROMOTE air_10m to navigate_v8" if all(results) else "DO NOT PROMOTE: navigate_v7 stays")
