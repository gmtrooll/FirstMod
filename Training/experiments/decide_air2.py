"""queue_air2.sh decision rule (header), air2_10m vs navigate_v7, paired by scenario id.
python decide_air2.py [run] [ref]"""
import json
import sys
from collections import defaultdict
from pathlib import Path

R = Path(__file__).resolve().parents[2] / "results" / "training"
RUN = sys.argv[1] if len(sys.argv) > 1 else "air2_10m"
REF = sys.argv[2] if len(sys.argv) > 2 else "navigate_v7"
WATER_TRAIN = "flipper neptune flipper_tsunami water_walking_boots lava_waders".split()
WATER_TEST = "diving_gear frog_flipper neptune_tsunami flipper_potion water_walking_potion obsidian_ww_boots".split()
AIR_TRAIN = "featherfall featherfall_tsunami gravitation".split()
AIR_TEST = "featherfall_hermes featherfall_cloud gravity_globe".split()
TAGGED = "tsunami sandstorm wings rocket carpet horseshoe tabi claws hook frogleg bundle spectre tiger angel hook_carpet".split()


def eps(run, tag):
    p = R / run / f"eval_{tag}.json"
    if not p.exists():
        raise SystemExit(f"missing {run}/eval_{tag}.json")
    return json.loads(p.read_text())["episodes"]


def per(es):
    out = defaultdict(lambda: [0, 0])
    for e in es:
        out[e["id"]][0] += e["win"]
        out[e["id"]][1] += 1
    return out


def counts(tags):
    """(wins, n) of RUN and REF over the given tags, each paired by id on its own scenarios."""
    a = [0, 0]
    b = [0, 0]
    for t in tags:
        A, B = per(eps(RUN, t)), per(eps(REF, t))
        for k in set(A) & set(B):
            a[0] += A[k][0]; a[1] += A[k][1]; b[0] += B[k][0]; b[1] += B[k][1]
    return a, b


def rate(c):
    return 100 * c[0] / max(1, c[1])


results = []


def bar(name, ok, text):
    results.append(ok)
    print(f"{'PASS' if ok else 'FAIL'}  {name:52s} {text}")


def pooled_bar(name, tags, ok_fn, show=True):
    a, b = counts(tags)
    x, y = rate(a), rate(b)
    bar(name, ok_fn(x, y), f"{x:.1f} vs {y:.1f} ({x - y:+.1f}) episodes {a[1]}")
    if show and len(tags) > 1:
        for t in tags:
            p, q = counts([t])
            print(f"        {t:30s} {rate(p):5.1f} vs {rate(q):5.1f} ({rate(p) - rate(q):+5.1f}) n {p[1]}")
    return x, y


def mean_bar(name, tags, lim):
    rows = [(t, *map(rate, counts([t]))) for t in tags]
    a = sum(r[1] for r in rows) / len(rows)
    b = sum(r[2] for r in rows) / len(rows)
    bar(name, a >= b - lim, f"{a:.1f} vs {b:.1f} ({a - b:+.1f}) over {len(rows)} sets")
    for t, x, y in rows:
        print(f"        {t:30s} {x:5.1f} vs {y:5.1f} ({x - y:+5.1f})")


print(f"{RUN} vs {REF}")
pooled_bar("3 trained air loadouts pooled >= REF + 10", [f"air_{l}" for l in AIR_TRAIN], lambda x, y: x >= y + 10)
low = [l for l in AIR_TRAIN if rate(counts([f"air_{l}"])[0]) < rate(counts([f"air_{l}"])[1]) - 3]
bar("none of the trained air loadouts more than 3 below REF", not low, f"below: {low}")
pooled_bar("3 held-out air loadouts pooled >= REF + 5", [f"air_{l}" for l in AIR_TEST], lambda x, y: x >= y + 5)
RUNS = ["", "_r2", "_r3", "_r4"]
pooled_bar("5 trained water loadouts, 4 runs, pooled >= REF + 10", [f"air_w_{l}{r}" for l in WATER_TRAIN for r in RUNS], lambda x, y: x >= y + 10, show=False)
for l in WATER_TRAIN:
    p, q = counts([f"air_w_{l}{r}" for r in RUNS])
    print(f"        {l:30s} {rate(p):5.1f} vs {rate(q):5.1f} ({rate(p) - rate(q):+5.1f}) n {p[1]}")
low = [l for l in WATER_TRAIN if rate(counts([f"air_w_{l}{r}" for r in RUNS])[0]) < rate(counts([f"air_w_{l}{r}" for r in RUNS])[1]) - 3]
bar("none of the trained water loadouts more than 3 below REF (4 runs)", not low, f"below: {low}")
pooled_bar("6 held-out water loadouts pooled >= REF + 5", [f"air_w_{l}" for l in WATER_TEST], lambda x, y: x >= y + 5)
pooled_bar("no gear on gym_09 (air_w_base) within 3", ["air_w_base"], lambda x, y: x >= y - 3)
pooled_bar("15 tagged special sets pooled >= REF - 1.5", [f"air_t_{l}" for l in TAGGED], lambda x, y: x >= y - 1.5)
pooled_bar("horseshoe tagged special, 4 runs pooled >= REF", ["air_t_horseshoe"] + [f"air_t_horseshoe_r{r}" for r in (2, 3, 4)],
           lambda x, y: x >= y)
pooled_bar("Tabi tagged special >= REF + 15 or >= 50", ["air_t_tabi"], lambda x, y: x >= y + 15 or x >= 50)
GAP = ("tsunami sandstorm tsunami_hermes balloon_hermes blizzard frogleg bundle sandstorm_balloon_hermes blizzard_balloon "
       "rocket spectre wings carpet carpet_cloud tsunami_rocket aglet_anklet").split()
mean_bar("16 gap sets mean within 2", [f"air_g_{l}" for l in GAP], 2)
for t in ("air_big", "air_bignone", "air_bend"):
    pooled_bar(f"{t} within 1.5", [t], lambda x, y: x >= y - 1.5)
GEAR = ("tsunami none sandstorm bundle frogleg rocket wings carpet tsunami_rocket horseshoe aglet_anklet tabi claws claws_tsunami "
        "spectre carpet_cloud tiger tiger_cloud").split()
mean_bar("18 gear sets mean within 2", [f"air_gear_{l}" for l in GEAR], 2)
HEIGHT = "blizzard fart cloud_balloon sandstorm blizzard_balloon sandstorm_balloon_hermes bundle wings rocket spectre tsunami_rocket".split()
mean_bar("11 height sets mean within 3", [f"air_h_{l}" for l in HEIGHT], 3)
mean_bar("hook _q mean within 2", [f"air_k_{l}_q" for l in "hook hook_tsunami topaz_hook sapphire_tsunami".split()], 2)
for run in (RUN, REF):  # 4 chasm runs pooled (success * repeats per width)
    pool = {}
    for r in ("", "_r2", "_r3", "_r4"):
        d = json.loads((R / run / f"chasm_air16{r}.json").read_text())
        for l in ("carpet", "wings"):
            for w, v in d["success"][l].items():
                k = pool.setdefault(l, {}).setdefault(int(w), [0, 0])
                k[0] += round(v["success"] * d["repeats"]); k[1] += d["repeats"]
    c = {w: v for w, v in pool["carpet"].items() if w >= 28}
    cw, cn = sum(v[0] for v in c.values()), sum(v[1] for v in c.values())
    low_w = min(v[0] / v[1] for v in c.values())
    wg = [pool["wings"][w] for w in (20, 24)]
    wr = sum(v[0] for v in wg) / sum(v[1] for v in wg)
    if run == RUN:
        bar("carpet chasm 28-72, 4 runs, pooled >= 0.85, no width < 0.5", cw / cn >= 0.85 and low_w >= 0.5, f"{cw}/{cn} = {cw / cn:.3f} min {low_w:.2f}")
        print("        " + " ".join(f"{w}:{v[0]}/{v[1]}" for w, v in sorted(c.items())))
        bar("wings chasm 20+24, 4 runs, pooled >= 0.6", wr >= 0.6, f"{wr:.2f}")
    else:
        print(f"      ({REF}: carpet {cw / cn:.3f} min {low_w:.2f}, wings 20+24 {wr:.2f})")
print(f"PROMOTE {RUN} to navigate_v8" if all(results) else f"DO NOT PROMOTE {RUN}")
