"""Simulates navigate.evaluate's scheduling (env.ScenarioSource fixed list cycling, each bot holding a current and a
queued scenario, first *finished* episode per id recorded) and compares the recorded success with the true mean."""
import random, statistics
def run(L, bots=32, seed=0, win_len=(25, 80), timeout=300):
    rng = random.Random(seed)
    p = [0.98 if u < .8 else 0.5 if u < .9 else 0.05 for u in (rng.random() for _ in range(L))]
    pos = 0
    def nxt():
        nonlocal pos
        s = pos % L; pos += 1; return s
    def start(s):  # returns (finish_time_offset, win)
        w = rng.random() < p[s]
        return (rng.randint(*win_len) if w else timeout), w
    cur = []; queued = []
    for b in range(bots):
        cur.append(nxt()); queued.append(nxt())
    t = 0
    ends = []
    for b in range(bots):
        d, w = start(cur[b]); ends.append((d, w))
    rec = {}
    while len(rec) < L:
        b = min(range(bots), key=lambda i: ends[i][0])
        t, w = ends[b]
        rec.setdefault(cur[b], w)
        cur[b] = queued[b]; queued[b] = nxt()
        d, w2 = start(cur[b]); ends[b] = (t + d, w2)
    return sum(rec.values()) / L, sum(p) / L
for L in (16, 24, 48, 64, 128, 256, 512):
    diffs = [(lambda r: r[0] - r[1])(run(L, seed=s)) for s in range(300)]
    print(f"rows per world {L:4d}, 32 bots: recorded - true success = {100*statistics.mean(diffs):+.1f} points (sd of mean {100*statistics.stdev(diffs)/len(diffs)**.5:.1f})")
