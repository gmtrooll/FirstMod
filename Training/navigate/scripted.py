"""Scripted waypoint follower: the hand-rule baseline of docs/Oracle Plan.md (E1). It sees what the policy sees (the
observation vector and the 41x41 fine grid, 4-tick decisions) and follows the same route waypoints, so the comparison
with the policy measures what RL adds over fixed rules on the same plan.

Rules are keyed on capability features (jump left, extra jumps, wing / rocket / carpet time, ...), never on item ids,
so the script runs on held-out items too. The knobs below are fixed before tuning (Oracle Plan: tuning on training worlds
and gyms only, at most 20 tuning evaluations, every one logged).

Stage 1 (the L2 scripted walker): steer, ledge / wall jump with hold, gap jump at the edge, extra jump at the apex,
drop-down and ropes, water, watchdog. Stage 2 (flight hold, run-up, dash, climb, hook) is not here yet.

    python -m navigate.evaluate --policy scripted --name scripted_s1 --planner-gear --planner-safe-ground --planner-body
"""

import numpy as np

# knobs (fixed now; tuning changes only these, logged)
KNOBS = dict(
    deadband=0.3,          # tiles: no steering inside it
    wall_rows=(-1, 0, 1),  # fine-grid rows (relative to the centre row) checked for a wall ahead
    gap_ahead=2,           # tiles: a missing floor this close ahead counts as a gap edge
    gap_across=2.5,        # tiles: the near waypoint is this far across for a gap jump
    drop_below=1.0,        # tiles: the waypoint this far below a platform -> drop through
    apex_vy=-0.05,         # px/tick / 10 (the vy feature): at or above this the jump has peaked
    watchdog_decisions=10,
    watchdog_progress=0.5,  # tiles of near-waypoint distance gained over the window
    backoff_decisions=3,
    perturb=0.0,           # chance per decision of a random action (the perturbed variant: 0.05)
)
CLIP = 20.0  # ObservationBuilder.GoalClipTiles


class ScriptedFollower:
    def __init__(self, spec, num_envs, knobs=None, seed=0):
        self.k = dict(KNOBS, **(knobs or {}))
        names = spec["self_names"] + spec["capability_names"] + spec["goal_names"]
        self.i = {n: names.index(n) for n in names}
        self.solid = np.asarray(spec["classes"], dtype=np.float32)[:, 0] > 0      # TileClasses.FeatureNames[0]
        self.platform = np.asarray(spec["classes"], dtype=np.float32)[:, 1] > 0
        self.has_near = "has_near" in self.i
        self.n = num_envs
        self.rng = np.random.default_rng(seed)
        self.hold = np.zeros(num_envs, bool)        # holding jump from a take-off
        self.release = np.zeros(num_envs, bool)     # released for one decision before an extra jump
        self.history = np.full((num_envs, self.k["watchdog_decisions"]), np.nan)
        self.backoff = np.zeros(num_envs, int)      # decisions left walking away from the waypoint
        self.backoff_dir = np.zeros(num_envs, int)

    def observe(self, dones):
        d = np.asarray(dones, bool)
        self.hold[d] = False
        self.release[d] = False
        self.history[d] = np.nan
        self.backoff[d] = 0

    def _f(self, v, name):
        return v[:, self.i[name]]

    def __call__(self, obs):
        v, fine = obs["vec"], obs["fine"]
        k = self.k
        # the point to follow: near waypoint, else far waypoint, else the target
        if self.has_near:
            has = self._f(v, "has_near") > 0
            dx = np.where(has, self._f(v, "near_dx"), np.where(self._f(v, "has_waypoint") > 0, self._f(v, "wp_dx"), self._f(v, "dx"))) * CLIP
            dy = np.where(has, self._f(v, "near_dy"), np.where(self._f(v, "has_waypoint") > 0, self._f(v, "wp_dy"), self._f(v, "dy"))) * CLIP
        else:
            has = self._f(v, "has_waypoint") > 0
            dx = np.where(has, self._f(v, "wp_dx"), self._f(v, "dx")) * CLIP
            dy = np.where(has, self._f(v, "wp_dy"), self._f(v, "dy")) * CLIP
        grounded = self._f(v, "grounded") > 0
        can_jump = self._f(v, "can_jump") > 0
        jump_left = self._f(v, "jump_left")
        vy = self._f(v, "vy")
        extra = self._f(v, "extra_jumps_available") > 0
        in_water = self._f(v, "in_water") > 0
        breath = self._f(v, "breath")
        on_rope = self._f(v, "on_rope") > 0

        # grid: fine is (B, 4, H, W); row H//2 is the bot's centre tile, the feet cell one below, the floor two below
        cls = fine[:, 0].astype(np.int64).clip(0, len(self.solid) - 1)
        solid, plat = self.solid[cls], self.platform[cls]
        H, W = cls.shape[1], cls.shape[2]
        cy, cx = H // 2, W // 2
        floor_row = min(cy + 2, H - 1)
        h_dir = np.where(dx > k["deadband"], 1, np.where(dx < -k["deadband"], -1, 0))
        idx = np.arange(self.n)

        def col(off):
            return np.clip(cx + h_dir * off, 0, W - 1)

        wall = np.zeros(self.n, bool)
        for r in k["wall_rows"]:
            wall |= solid[idx, cy + r, col(2)] & (h_dir != 0)
        floor_here = solid[idx, floor_row, cx] | plat[idx, floor_row, cx]
        gap = np.zeros(self.n, bool)
        for off in range(1, k["gap_ahead"] + 1):
            c = col(off)
            gap |= ~(solid[idx, floor_row, c] | plat[idx, floor_row, c]) & (h_dir != 0)
        on_platform = plat[idx, floor_row, cx] & ~solid[idx, floor_row, cx]

        # watchdog: little progress toward the point over the window -> jump, then back off
        dist = np.hypot(dx, dy)
        self.history = np.roll(self.history, -1, axis=1)
        self.history[:, -1] = dist
        full = ~np.isnan(self.history[:, 0])
        stuck = full & (self.history[:, 0] - dist < k["watchdog_progress"]) & (self.backoff == 0)
        start_backoff = stuck & grounded & ~can_jump
        self.backoff = np.where(start_backoff, k["backoff_decisions"], self.backoff)
        self.backoff_dir = np.where(start_backoff, -h_dir, self.backoff_dir)

        # horizontal
        h = h_dir.copy()
        backing = self.backoff > 0
        h = np.where(backing, self.backoff_dir, h)
        self.backoff = np.maximum(self.backoff - 1, 0)

        # vertical: drop through platforms toward a waypoint below; ropes toward the point
        vert = np.ones(self.n, int)
        vert = np.where(on_platform & (dy > k["drop_below"]) & (np.abs(dx) < 1.5), 2, vert)
        vert = np.where(on_rope, np.where(dy < -0.5, 0, np.where(dy > 0.5, 2, 1)), vert)

        # jump
        take_off = grounded & can_jump & ((dy < -1) | wall | (gap & (np.abs(dx) > k["gap_across"]) & floor_here) | stuck)
        self.hold = np.where(take_off, True, self.hold)
        self.hold = np.where(grounded & ~take_off, False, self.hold)
        keep = self.hold & (jump_left > 0) & ((dy < 0) | wall | ~floor_here)
        # extra jump at the apex while the point is still above (or the gap is not crossed): release one decision, press
        want_extra = ~grounded & extra & (jump_left <= 0) & (vy >= k["apex_vy"]) & ((dy < -0.5) | ~floor_here)
        press_extra = want_extra & self.release
        self.release = want_extra & ~self.release
        jump = take_off | keep | press_extra
        # water: swim up toward the point or for air
        swim_up = in_water & ((dy < -0.5) | (breath < 0.3))
        jump = np.where(in_water, swim_up & (self.rng.random(self.n) < 0.5), jump)
        self.hold = np.where(~jump, False, self.hold)

        a = np.stack([h + 1, vert, jump.astype(int)], 1)  # h: 0 left, 1 none, 2 right
        if k["perturb"] > 0:
            r = self.rng.random(self.n) < k["perturb"]
            a[r] = self.rng.integers(0, [3, 3, 2], size=(int(r.sum()), 3))
        return a
