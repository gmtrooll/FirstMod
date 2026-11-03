# Code quality review and restructuring proposal

Scope: `main` at `1bfbc06` (Nov 3 2026). This was a read-only review by a reviewer agent; I ran no game, build,
training or evaluation. The author checked it before this PR: the §5.1 mechanism is confirmed in the code, but its
size comes from a simulation with an assumed outcome mix and still needs a measurement.
Unit tests: `cd Training && python -m pytest tests -q` gave **335 passed in 1.12 s**.
Citations are `file:line` from the repository root.

## 1. Summary: what to do, in order

The code is better than most single-author research code. Docstrings say why things are the way they are, failures are
explained in comments, and the flags of old runs keep their old behaviour. The weak points are elsewhere: results do
not record where they came from, the C#/Python boundary is not checked, some silent paths can change numbers, and
`NavigateEnv` and `NavigateVecEnv` have grown into god objects that Mine and Combat would make bigger still.

Ranked recommendations. Effort and timing are in brackets.

1. **Fix a probable upward bias in small-set evaluations** [S, now, Python only, additive]. `evaluate`, `chasm` and
   `handmade` record the first attempt of each scenario to *finish*. On sets with fewer than about 2–4 × bots rows
   per world, several attempts of the same scenario run at once, so a slow failure is replaced by a faster duplicate's
   win. A simulation of the exact scheduling gives about +4 to +9 points on 16–64-row sets (§5.1). The height, gap,
   hook and chasm numbers in the README are in that range. Score the first-*started* attempt, keep the old score
   beside it, and re-score the references.
2. **Stamp every result with its provenance** [S, now, Python only]: git commit and dirty flag, sha256 of the loaded
   `.tmod`, tModLoader version, the observation spec hash, loadout table and world hashes, package versions, and every
   evaluation argument. Today `eval_*.json` has no checkpoint, temperature, planner flags or `--honest`
   (`Training/navigate/evaluate.py:236-237`), and the build pin is a file mtime (`Training/experiments/queue_seeds.sh:36-38`).
3. **Check the boundary at the handshake** [S, Python now; S, C# in the next build]. Check that every server's spec,
   `obs_bytes` and `frame_skip` agree. Have new builds echo the launch flags they parsed, the protocol constants and a
   build id. tModLoader ignores unknown launch parameters, so an old build given a new flag (for example `-envhonest`)
   silently runs without it.
4. **Make T1 valid before its pre-registration freezes** [S, now]. Count the task budget in decisions, not wall-clock
   seconds (`Training/navigate/controller.py:232`): the RL and scripted arms spend different wall time per decision.
   Also make reason codes a closed enum, stop orphaned servers when `TaskEnv` fails to start, set a pre-registered
   rule for infrastructure errors, and verify world checksums before each attempt.
5. **Write one protocol codec, a fake game server and contract tests** [M, November]. Today the binary protocol is
   implemented twice in Python (`env.py:507-602`, `task_env.py:64-113`) and once in C#. Only 4 tests check behaviour,
   all of them on the planner.
6. **Before Mine, put interfaces at the seams that Mine and Combat will use** [M, December]. That means a `Skill` and
   `Reason` interface in the controller, a `MovementPolicy` protocol for arms and, in C#, an `IEpisodeTask` strategy that
   splits `NavigateEnv` into a connection/protocol server and per-task episode logic, with a `MoveAbility` parameter
   object replacing the 19-parameter planner call. Build this into a new install only.
7. **Fix seeding and resume where it is cheap** [M, December, new runs only]. Use per-world RNG streams so the
   scenario stream does not depend on which server connects first, add an optional `-envseed` for `Main.rand`, seed
   evaluation tools and record the seed, and save the curriculum, scenario stats and optimizer state with checkpoints.
8. **Add a small statistics module** [S–M, November for the T1 report]: Wilson intervals, bootstrap paired by
   scenario id and clustered by world, and McNemar. Use it in the `decide_*.py` scripts and the T1 report.

**Never:** a big-bang rewrite; code-generating C# from a schema; Hydra/MLflow-style frameworks; refactoring the frozen
`*_sets.py`, `*_gym.py` and `*_measure.py` tools or the old queue scripts (they are the experimental record); any edit
to the two pinned installs; any change to the RNG draw order of `ScenarioSource` while a recipe is being reproduced.

## 2. Current architecture

```mermaid
flowchart LR
  subgraph PY["Training/navigate (6,924 lines, 51 files)"]
    train["train.py"] --> ppo["ppo.py / model.py"]
    train --> venv["env.py: NavigateVecEnv + ScenarioSource + Curriculum + reward"]
    evals["evaluate / chasm / handmade / watch / probe"] --> venv
    t1["t1.py"] --> ctl["controller.py (macros)"] --> tenv["task_env.py: TaskEnv"]
    ctl --> planner["planner.py"]
    sets["*_sets / *_gym / *_measure (18 tools)"]
  end
  subgraph TOOLS["tools/terraria_mcp (1,690 lines)"]
    gm["game.py: GameManager"]; bc["bridge.py"]; mcp["server.py: 36 MCP tools"]
  end
  subgraph MOD["C# mod (6,727 lines): one headless server per world"]
    nenv["NavigateEnv (static ModSystem): TCP, protocol v2/v3, episodes, distance, honest field, task mode, viewer UI"]
    obs["ObservationBuilder / ObservationConfig (static)"]
    pdf["PathDistanceField (pure C#)"]
    bridge["BridgeSystem + BridgeCommands (dictionary + Register)"]
    wi["WorldIntegrity"]; bots["BotManagerSystem"]
  end
  Q["experiments/*.sh (56 queues) + guard.sh"] --> train & evals
  venv -- "launch" --> gm
  tenv -- "launch, bridge" --> gm
  venv <== "TNV1 binary v2" ==> nenv
  tenv <== "TNV1 binary v3" ==> nenv
  bc <-- "JSON lines" --> bridge
  sets -- "bridge execute: C# source strings" --> bridge
```

There are two Python→C# channels. One is the binary environment protocol, with a self-describing JSON spec in the
handshake (`Common/Env/NavigateEnv.cs:264-279`). The other is the JSON bridge, with named commands and arbitrary C#
through `execute`. Measurement tools use the second channel a lot: **17 Python files embed C# that references mod
internals**, there are 81 `execute` calls in 28 files, and 8 of them use reflection to reach private methods by name
(`GetMethod("GetField"...)`, `Training/navigate/gap_sets.py:24`). `NavigateEnv` keeps those private methods for that
reason (`NavigateEnv.cs:521-528`).

## 3. Findings by area

### 3.1 C# mod

- **`NavigateEnv` is a static god object** (865 lines). It holds connection and framing (`:240-316`, `:731-792`),
  episode lifecycle for two modes (`:341-445`), planner field caches (`:483-564`), reward distance (`:566-597`), honest
  field and logs (`:488-519`, `:652-658`), failure recording (`:459-473`) and the viewer UI (`:796-863`). It has 15
  mutable static fields. There are 92 across `Common/` (ObservationConfig 14, ObservationBuilder 14, BridgeSystem 8).
  Task mode is already an `if (TaskMode)` branch in five places (`:206`, `:290-292`, `:387`, `:672`, `:768`).
  `StartTaskEpisode` and `StartEpisode` duplicate about 25 lines (`:341-384` vs `:386-445`). Mine would add a third
  branch everywhere.
- **The protocol version is derived from a flag**: `Version => TaskMode ? 3 : 2` (`:52`). It is not negotiated, and
  the command reader branches on it (`:780`). Python still carries version 1 paths that no build sends
  (`Training/navigate/env.py:525-530`, `:545`).
- **Long parameter lists and shotgun surgery.** `PathDistanceField.Build` takes 19 positional parameters
  (`Common/Systems/PathDistanceField.cs:200-204`). It is called with all of them at `NavigateEnv.cs:496-501` and
  `:537-538`, and the cache key is an 11-tuple (`:153`, `:532`). Each new movement ability (mounts later) has to touch
  Build, two call sites, the key, `Loadouts.Entry`, `loadouts.json`, `generate_scenarios` (16 arguments,
  `Common/Scenarios/ScenarioGenerator.cs:20`) and several Python C# strings with positional literals
  (`Training/navigate/route_features.py:27`, `water_gym.py:109`).
- **Ambient static parameters.** `ObservationBuilder.DeadEndField` is set and cleared around each `Build` call
  (`NavigateEnv.cs:711-713`, `:744-746`). `RecordSeen` is a global switch (`ObservationBuilder.cs:304`).
- **Silent fallbacks.** `Loadouts.Get` returns Tsunami for an unknown code (`Common/Env/Loadouts.cs:102`). If the
  `-envloadouts` path does not exist, only codes 0 and 1 load, with no message (`:59`). Faulted bots end as **deaths**
  with no distinct flag (`NavigateEnv.cs:674-690`), so engine faults count as policy deaths.
- **Latent cache-key bug.** The physics-field key packs `loadout & 15` (`NavigateEnv.cs:556`), but loadout codes go up
  to 76 (`Training/loadouts.json`). With `-envgraph`, loadouts 1 and 17 that share a target would share a field. Only
  `phys_10m` used `--physics-reward`, so current results are unaffected. Fix it if option C comes back.
- **Mid-run layout change.** The `observation_config` bridge command changes the static layout at any time
  (`Common/Observation/ObservationSystem.cs:70-73`). The env's send buffer is sized at the handshake (`NavigateEnv.cs:296`),
  so a stray MCP call during training would break framing.
- **Bridge arguments are never validated.** `Int(r, key, fallback)` returns the fallback for a missing or misspelled
  key, and unknown keys are ignored (`Common/Automation/BridgeCommands.cs:131-133`). The registry itself is sound:
  a dictionary plus `Register` (`:24-108`), with 12 `Register` calls from 8 systems.
- **Positive:** `PathDistanceField` has no Terraria dependency (only `System` usings and delegates), so it can be unit
  tested outside the game. `WorldIntegrity` documents its rules well.

### 3.2 Python training (`env.py`, `train.py`, `evaluate.py`, `ppo.py`)

- **`NavigateVecEnv.__init__`** is 144 lines with 30 parameters (`env.py:360-503`). It mixes process launch and
  relaunch, accept, protocol, scenario-source construction and space building. `ScenarioSource.__init__` has 17
  parameters (`:259-301`). Reward shaping sits inside `step_wait` (`:629-687`). For Mine this means copying the class.
- **The spec of the first server only is trusted** (`env.py:476-482`). Each server's `obs_bytes` is used for framing
  (`:582`), but decoding uses the first server's layout. The `frame_skip` in the header is read and ignored (`:510`).
- **Constants are mirrored across the boundary by hand:** `MAGIC` and flags (`env.py:31`, `:171`; again in
  `task_env.py:32-35`), the command layout (`env.py:34-35`, `task_env.py:35`, `NavigateEnv.cs:775-791`), and
  `CLIP = 20.0  # ObservationBuilder.GoalClipTiles` (`scripted.py:30`). Distance bands appear in 6 files.
- **Configuration is argparse plus `vars(args)`** (`train.py:98-164`), and `recipe.py` regenerates the command line
  from `config.json`. This works, and `recipe.train_args` decides what the seeds queue trains, but the parser lives
  inside `main()` and has no test. A resumed run overwrites `config.json` with `init_from=<run>_part1` and the
  remaining steps. The frozen `air2_10m/config.json` says `steps: 753280, init_from: air2_10m_part1`, so its lineage
  is not in its own folder.
- **Resume is not a resume.** `ppo.save` stores the optimizer (`ppo.py:287-289`), but `--init-from` loads only the
  model (`train.py:78`). The curriculum, scenario stats and RNG state are not saved, and `guard.sh` says so
  (`Training/experiments/guard.sh:3-4`). The curriculum goes back to band 0 after a resume.
- **Some silent paths change data.** An empty band falls back to the nearest one without a log line (`env.py:314-316`).
  Worlds with no rows are dropped from an evaluation (`evaluate.py:173-174`). The drop is recorded in `worlds`, which
  is acceptable.
- Two dependency notes. Training dependencies are floor-pinned only (`torch>=2.5`, `Training/requirements.txt`),
  while tools have a lock file. The mod version in `build.txt` has never left `0.1`.

### 3.3 L2 controller stack (`planner.py`, `controller.py`, `task_env.py`, `t1.py`)

- **`planner.py` is the cleanest module**: a dataclass, an injected recipe export, an offline validity check, and tests.
- **Reason codes are free strings.** `REASONS` is declared but never enforced (`controller.py:23`). "no path" and
  "inventory full" are never produced, and `goto` maps only reached, died and timed out (`:92`).
- **Gather has no extension point.** It hard-codes trees and returns "no macro for {kind} yet" (`controller.py:149-153`).
  That is exactly where Mine plugs in.
- **The budget is wall-clock seconds** (`controller.py:232`, `t1.py:82`), but the plan defines it as a budget per arm
  (Controller Plan, Evaluation). Each decision is lock-step, so wall time per decision includes policy inference, which
  is near zero for the script, and machine load from parallel servers. The arms therefore get different amounts of game
  time.
- **`TaskEnv` leaks a server when it fails to start.** It launches (`task_env.py:56`), then `accept()` can time out, or
  the handshake can raise (`:67-68`), and nothing stops the process. The next attempt reuses bridge port 7996
  (`t1.py:84`), and `t1` logs such failures as "error" rows that are not task failures (`t1.py:94-96`). A cascade would
  shrink n for some worlds and arms and break the pairing. `NavigateVecEnv` already fixed this after the Oct 27
  incident (`env.py:461-471`).
- **Seeds cover the Python side only.** `t1.attempt` seeds Python, NumPy and torch (`t1.py:37-39`), but the game's
  `Main.rand` is time-seeded (`tml-reference/src/Terraria/Main.cs:6727`; `Player.cs` uses `Main.rand` 909 times), and
  T1 runs with enemy spawns on. A "run seed" is a replicate label, not a reproducible run. That is fine, but it should
  be written down.
- **World checksums are registered but not verified.** `Training/l2_worlds.json` stores them
  (`experiments/make_l2_worlds.py:21`), but nothing checks the save-directory copy that the server actually loads
  (`tools/terraria_mcp/game.py:164`).
- **Macros make many bridge round trips.** `place` makes up to 7 × 2 × width `tile` calls (`controller.py:206-209`),
  although a batched `tiles` command exists (`BridgeCommands.cs:64`).

### 3.4 Tools (`tools/terraria_mcp`)

- `GameManager` is a good seam. `NavigateVecEnv` already accepts `games=` (`env.py:363`), which makes a fake possible.
  `TaskEnv` constructs its own (`task_env.py:41`).
- Port allocation probes the OS and then launches (`game.py:132-138`), which races between processes (the Oct 20 note
  at `env.py:438-439`). Learner ports are hard-coded in the queues: `--port 5784` appears 44 times.
- `config.py` is clean, and every path can be overridden by an environment variable (`config.py:1`). The fallback
  `K:\SteamLibrary` path is the only hard-coded one (`:31`).

### 3.5 Experiments and scripts

- There are 56 queue scripts with 2,475 lines. `log()` is redefined in 51 of them, `ev()` in 21, `gap_of()` in 22,
  `hook_of()` in 14 and `PY=` in 27. 27 scripts contain absolute paths. The loadout lists of a scorecard are repeated
  in the queue and in its decision script (`queue_air_evals.sh:14-18` and `decide_air2.py:11-15`).
- The guard (`guard.sh`, `navigate.guard`) and the build pin are good practice, but the pin compares a minute-resolution
  mtime, not content.
- The decision scripts compare point estimates against fixed bars. The project's own lesson: "A zero-tolerance bar
  turns a loadout both models play equally into a coin flip" (`docs/Navigate Progress.md`, Nov 2 retest).

### 3.6 Tests

- 335 tests pass, but almost all are **`py_compile` of each file** (about 70) and **data-shape checks** of scenario sets and
  configs (`Training/tests/test_repository.py:22-75`). Only **4 tests check behaviour**, all on the planner
  (`test_planner.py:24-40`). By lines, behavioural coverage is about 172 / 6,924 in `Training/navigate` (2.5%), 0 in
  C# (6,727 lines) and 0 in tools.
- Nothing tests the protocol, `ScenarioSource`, `Curriculum`, the reward, the evaluate loop, `recipe.train_args`,
  `TaskEnv` or `Controller`. Bugs there do not crash: they shift numbers.

## 4. Target architecture: interfaces and patterns

I only propose patterns where the code already has two or more variants, or where Mine or Combat will add one.

### 4.1 A single protocol module (Python), with the C# server describing itself

Make `navigate/protocol.py` the single Python definition, imported by `env.py` and `task_env.py`. Do not generate
code from a schema; for one researcher that costs more than it saves. Instead, new builds put their constants into the
spec JSON, which adds nothing to the binary framing, and Python checks them.

```python
# navigate/protocol.py
MAGIC = 0x31564E54
class Flag(IntFlag): DONE = 1; WIN = 2; DIED = 4; TIMEOUT = 8; NEW_EPISODE = 16; DEAD_END = 32; FAULTED = 64  # 64: new builds
HEADER = struct.Struct("<Iiiiii")                       # magic, version, bots, frame_skip, obs_bytes, spec_len
SCENARIO = np.dtype([("sx","<i4"),("sy","<i4"),("tx","<i4"),("ty","<i4"),("max","<i4"),("loadout","<i4")])
COMMAND = {2: np.dtype([("a", "u1", 4), ("s", SCENARIO)]),
           3: np.dtype([("a", "u1", 4), ("use", "u1"), ("slot", "u1"), ("pad", "<u2"), ("aim", "<i4", 2), ("s", SCENARIO)])}
IDLE_TARGET = -2

def check_spec(spec: dict) -> None:
    """New builds echo their constants; legacy builds (no 'protocol' key) pass with a warning."""
    p = spec.get("protocol")
    if p is None:
        warnings.warn("legacy build: protocol constants not echoed"); return
    assert p["flags"] == {f.name.lower(): f.value for f in Flag if f.value <= max(p["flags"].values())}
    assert p["command_bytes"][str(spec["version"])] == COMMAND[spec["version"]].itemsize
```

`StepCodec(spec, bots)` holds the `_decode_block` and `_read_step` logic that exists twice today. It reads one step
packet from a socket into the observation arrays and returns the flags, distances and terminal observations.

### 4.2 `IEpisodeTask` strategy in C# (December, with the Mine environment)

Split `NavigateEnv` along its existing seams. Do it as moves with no behaviour change, verified by a golden trace (§6.4).

```csharp
// The wire stays identical; only what an episode means is pluggable.
public interface IEpisodeTask {
    void Start(BotEnv b, Scenario s);            // today: StartEpisode / StartTaskEpisode
    byte Check(BotEnv b);                        // Win | Died | Timeout | DeadEnd | Faulted, or 0
    float Progress(BotEnv b);                    // the f32 sent per bot (today RewardDistance)
    void BeforeObservation(BotEnv b);            // waypoints, honest field, blocked counter
}
public sealed class NavigateTask : IEpisodeTask { /* today's code, moved */ }
public sealed class TaskModeTask : IEpisodeTask { /* idle + goto, kit, no restore */ }
public sealed class MineTask     : IEpisodeTask { /* December: ore layout reset, tiles-mined progress */ }

public sealed class EnvServer {                  // connection, handshake, SendStep, ReadCommands
    readonly IEpisodeTask task; readonly ICommandReader reader;   // CommandReaderV2 / V3
    public static EnvServer FromOptions(EnvOptions o) => new(o.TaskMode ? new TaskModeTask(o) : new NavigateTask(o), ...);
}
public sealed record EnvOptions(int Port, int FrameSkip, bool TaskMode, int HonestEvery, int DeadEnd, ...) {
    public static EnvOptions Parse(IReadOnlyDictionary<string, string> launch) { ... }  // all 19 LaunchParameters reads (7 files) in one place
}
```

`NavigateEnv : ModSystem` becomes a thin adapter that forwards tML hooks to `EnvServer` and `EnvViewer`, the watch UI
in today's lines 796-863. `EnvOptions` is echoed in the spec, which closes the silent-flag gap in §5.3.

### 4.3 `MoveAbility` parameter object

```csharp
public readonly record struct MoveAbility(int Jump, int AirGap, int SafeFall, bool Climb, int Lift,
                                          float Hook, int Swim, int WaterWalk, int Glide);
public readonly record struct PlannerRules(bool ConsistentBody, bool SafeGround, bool StrictGap, int LowGap);
// value equality: MoveAbility (+ target) is the field cache key
PathDistanceField.Build(tileAt, infoAt, tx, ty, FieldRadius, GoalRadiusTiles, ability, rules);
MoveAbility Loadouts.Ability(int code, EnvOptions o);   // replaces 9 *For(loadout) helpers (NavigateEnv.cs:60-84)
```

Keep the old `Build` overload as a forwarding shim, because the reflection callers in Python (`GetField`,
`GetMoveField`) must keep working.

### 4.4 `MovementPolicy` protocol and registry (Strategy for movement arms)

The duck-typed contract already exists: a callable plus an optional `observe`, checked with `hasattr` in
`evaluate.py:220` and `task_env.py:134,141`. Three tools choose a policy in three different ways (`evaluate.py:194-203`,
`t1.py:45-48`, `chasm.py`).

```python
class MovementPolicy(Protocol):
    def __call__(self, obs: dict) -> np.ndarray: ...      # (n, heads) actions
    def observe(self, dones) -> None: ...                 # reset memory where an episode ended
    def describe(self) -> dict: ...                       # logged into provenance (run, checkpoint, knobs, temperature)

POLICIES: dict[str, Callable[..., MovementPolicy]] = {
    "model": lambda spec, n, a: Policy(RESULTS / a.run, load_config(a.run), spec, n, a.deterministic, a.checkpoint, a.temperature),
    "scripted": lambda spec, n, a: ScriptedFollower(spec, n, a.knobs, seed=a.seed),
    "greedy": ..., "greedy_wp": ..., "random": ...,
}
```

### 4.5 `Skill` and `Reason` in the controller (December)

```python
class Reason(str, Enum):
    OK = ""; NO_PATH = "no path"; TIMED_OUT = "timed out"; DIED = "died"; NOT_IN_REACH = "not in reach"
    MISSING_INGREDIENT = "missing ingredient"; INVENTORY_FULL = "inventory full"; NO_SOURCE = "no known source"
    UNDETECTED = "undetected"; NOT_PLACED = "not placed"; BUDGET = "budget"

@dataclass
class SkillResult:
    ok: bool; reason: Reason; decisions: int; detail: dict = field(default_factory=dict)

class Skill(Protocol):
    name: str
    def __call__(self, env: "TaskEnv", **goal) -> SkillResult: ...

class NavigateSkill:          # goto, wraps any MovementPolicy
    def __init__(self, policy: MovementPolicy, max_decisions: int = 600): ...
class ChopMacro: ...          # today's Controller.chop
class MineMacro: ...          # December baseline; MineSkill(policy) is the learned one

ARMS = {  # an arm is a skill table; the Controller never branches on the arm
    "rl":       lambda p: {"goto": NavigateSkill(p["navigate"]), "tree": ChopMacro(), "stone": MineMacro()},
    "scripted": lambda p: {"goto": NavigateSkill(p["scripted"]), "tree": ChopMacro(), "stone": MineMacro()},
    "rl_mine":  lambda p: {"goto": NavigateSkill(p["navigate"]), "tree": ChopMacro(), "stone": MineSkill(p["mine"])},
}
```

`Controller.gather` then calls `self.skills[step.source]` instead of using an if-chain. The ablation arms (b, c and the
later Mine arms) become data. Arm (b), no recovery, stays derived from (a) as the plan says.

### 4.6 What not to abstract

- **Scenario set generators** (8 `*_sets.py`, 58–91 lines each, the same launch / generate / filter / write skeleton:
  compare `gap_sets.py:52-77` with `climb_sets.py:43-70`). These sets are frozen with Navigate. For Mine, write one
  small helper (`navigate/setgen.py: generate(world, kind, params, seed) -> rows + manifest`) and leave the old tools alone.
- **The bridge registry** is already a registry. Only add argument validation (§5.5).
- **An observer or event bus for logging** is not supported by the evidence. Logging happens in three places (the
  episode dict in `env.step_wait`, `Controller.record`, and the server log). A plain `RunRecorder` that writes JSONL is
  enough (§5.6).

## 5. Missing features that may affect results

### 5.1 Evaluation scheduling bias (correction, highest priority)

**Mechanism.** A fixed list cycles (`env.py:303-307`). At the handshake every bot takes a current and a queued scenario
(`env.py:532-538`), so `2 × bots` rows are claimed at once, and after the list wraps more are claimed while slow
episodes are still running. The evaluate loop keeps the **first episode per id to finish**
(`evaluate.py:213-226`; the same in `chasm.py:108-115` and `handmade.py:141-148`). `chasm` and `handmade` set
`bots = min(32, len(rows))` (`chasm.py:102`, `handmade.py:135`), which does not prevent this: with `rows ≤ 2 × bots`,
every row starts twice at time 0. Wins take a median of about 35–80 decisions and timeouts about 300 (air2_10m eval
files). Whenever a scenario is attempted twice, a timeout therefore tends to be replaced by the duplicate's win.

**Size.** I simulated the exact scheduling (32 bots per world; 80% easy scenarios with p = 0.98, 10% coin flips, 10%
hard with p = 0.05; wins in 25–80 decisions, failures time out at 300; 300 repetitions). Recorded minus true success:
**+9.2 points (16 rows per world), +7.9 (24), +5.9 (48), +4.2 (64), +0.9 (128), 0.0 (256 and 512)**. The script is at
`docs/proposals/evalsim.py`. The mix is an assumption, so treat these as orders of magnitude. The data agree where they can
be checked. For air2_10m, the 128-rows-per-world gear runs and the 512-per-world big runs of the same loadout differ by
about 1 point (Tsunami 95.7 vs 96.8, no gear 87.9 vs 88.2), as the simulation predicts for 128 rows. The sets at risk
are the height sets `_h*` (24–64 rows per world on eval_01/02), the gap sets `_j*g*` (16–66), the hook sets `_k*`
(36–62), and chasm or handmade runs whose rows number less than 2 × bots. These feed the README's "height 91.8%" and
"reach across gaps 76.9%" rows and several promotion bars. Paired comparisons are biased too, because inflation is
largest on exactly the borderline scenarios where models differ.

**Proposal** (Python only, additive, the pinned builds untouched):

```python
# env.ScenarioSource.next, fixed lists: tag each handout with its pass over the list
s = dict(self.fixed[self.fixed_pos % len(self.fixed)], attempt=self.fixed_pos // len(self.fixed))
# env.step_wait: episode["attempt"] = sc.get("attempt", 0)
# evaluate/chasm/handmade: keep both views, loop until every attempt-0 episode has finished
legacy.setdefault(e["id"], e)                      # today's score: first finished
if e["attempt"] == 0: first_started[e["id"]] = e   # unbiased: the one assigned first
out["overall"] = summary(legacy.values()); out["overall_first_started"] = summary(first_started.values())
```

Keep `overall` as the pre-registered score for queues already registered (seeds, E2), and report the new field as a
robustness check in `docs/Reports.md`. From the next pre-registration on, make `overall_first_started` primary and
re-score `navigate_v7` and `air2_10m` on the small sets. For a cheap cross-check without code, rerun one `_h` set with
`--bots 4` and compare.

### 5.2 Provenance and experiment tracking

Add `navigate/provenance.py: collect(extra) -> dict`, written to `run_dir/provenance.json` at training start and
embedded in every `eval_*.json`, chasm, handmade and T1 row. It should hold the git commit and dirty flag; the sha256 of
the `.tmod` in the `SAVE_DIR` actually launched (`tools/terraria_mcp/config.py:43-50`); the sha256 of `loadouts.json`,
of each scenario file used and of each world file; the spec hash; Python, torch, numpy and CUDA versions; `sys.argv`;
host; and start time. For evaluations, also record the checkpoint, temperature, deterministic flag, planner args,
honest flag, set, tagged, per_band, bots and seed. For runs, also record **lineage**: the `init_from` chain resolved
through `*_partN`, with total steps. Replace the mtime pin with a hash pin (`sha256sum -c`) in new queues. Effort S.
There is no behaviour change, so it is safe while pinned runs are in progress.

### 5.3 Contract checks at the C#/Python boundary

- **Python now:** check that all servers agree on `spec["observation"]`, header `obs_bytes == layout.total_bytes`, and
  header `frame_skip ==` the requested value (`env.py:476-482`, `:510`). Raise on a mismatch.
- **Next build:** add `protocol`, `env_options`, `loadouts` (codes and table hash) and `build` (mod version,
  `BuildInfo.tMLVersion`, commit stamped by an MSBuild target) to the spec (`NavigateEnv.cs:264-270`). Python then
  refuses a server that did not echo a requested flag. Today an old build silently ignores `-envhonest`,
  `-plannerlift` and the like, because tModLoader keeps unknown launch parameters in a dictionary nobody reads.
- **Next build, fail loudly:** `Loadouts.Get` should throw on an unknown code, and a missing `-envloadouts` file should
  throw (`Loadouts.cs:59`, `:102`). `observation_config` should be refused while `NavigateEnv.Active`.
- **Save the spec with the model.** `train.py` saves only `vars(args)`. Write `spec.json` beside `model.pt` and have
  `Policy` compare names, classes and layout at load time. The encoder embeds the server's tile-class table
  (`model.py:221`), so a changed `TileClasses` with the same shape would load without error and behave differently.

### 5.4 Seeding and determinism

- The scenario stream depends on the order in which servers connect: `_handshake` draws from the shared RNG in
  accept order (`env.py:456`, `:518-533`), and `next()` uses a variable number of draws. **New runs:** use one
  `random.Random((seed, world_index))` per server. Do not change existing recipes; the seeds queue reproduces `air2_10m`.
- `seed()` is a no-op (`env.py:718-719`). `evaluate`, `chasm` and `handmade` never seed torch. Seed them and record
  the seed (§5.2).
- Game RNG: an optional `-envseed N` that sets `Main.rand = new UnifiedRandom(N)` at the handshake, in new builds only.
  With seeded actions it allows a replay check, which the architecture doc lists as an evaluation of the game
  interface. GPU nondeterminism remains; state it in the thesis rather than fight it.
- Resume: save and load `curriculum.open`, its history, `scenario_stats`, the optimizer and the RNG states in
  `model.pt`. Then `guarded_train` can resume rather than restart the curriculum. For Mine training only.

### 5.5 Silent-failure risks (short list)

| Risk | Evidence | Fix |
| --- | --- | --- |
| Faults counted as deaths | `NavigateEnv.cs:674-690` | `Faulted = 64` flag (new build). Now: after each evaluation, count `[Env] bot … faulted` lines in the instance logs and add the count to the result |
| Bridge argument typos default silently | `BridgeCommands.cs:131-133` | `r.Require<int>("x")`; each command declares its keys and rejects unknown ones |
| Orphaned task servers, error rows shrink n | `task_env.py:56-68`, `t1.py:94-96` | try/finally stop; pre-registered "retry once, then report per-arm n and drop the world from every arm" |
| Wall-clock task budget | `controller.py:232` | budget in `env.decisions`; keep seconds only as a guard against hangs |
| Unknown loadout becomes Tsunami | `Loadouts.cs:102` | throw (new build) |
| Band fallback unlogged | `env.py:314-316` | a counter in `pop_episodes` |
| Stale scenario sets after a planner change | only `route_tags.py:117` records the planner commit | a manifest per set (§5.7) |

### 5.6 Logging and monitoring

`progress.csv` and `queue.log` are adequate for training. Two additions:
1. a `RunRecorder` that appends every episode (not only the first per id) to `episodes.jsonl` with attempt, bot,
   server and tick, so that any later scoring rule can be applied again offline; and
2. a post-run health summary (fault lines, bridge `errors` count, `env_stats` field build times) written beside the
   result.
Both are Python-only.

### 5.7 Data validation

Scenario files have no schema or manifest (`tools/terraria_mcp/scenarios.py:57-59` loads raw JSON). For new (Mine)
sets, write `<set>.manifest.json` with the generator, arguments, seed, planner commit, build hash, row count and
sha256, and have `scenarios.load` validate the required keys and the hash. Extend `test_repository.py` to check that
every manifest matches its file. Keep the old sets as they are, and only add a manifest from their current hash.

### 5.8 Evaluation statistics

Add `navigate/stats.py` (S): a Wilson interval for single rates; a bootstrap paired by scenario id for A against B
(evaluation files already store per-id outcomes, `evaluate.py:239`); a world-cluster bootstrap for T1 (Controller
Plan); McNemar for paired binary outcomes. Have the decision scripts print the interval beside each bar. The bars stay
pre-registered, but noise-sized decisions become visible. Also add a scorecard file (`Training/scorecards/<name>.json`:
groups, sets, loadouts, bars) read by both the queue (`python -m navigate.scorecard run`) and the decision, which
removes the duplicated lists (§3.5). Do this for Mine and Combat, not for the frozen Navigate scorecards.

## 6. Testing strategy

### 6.1 Characterization (golden) tests first, now

They pin today's behaviour so that refactors cannot change results by accident:
- `ScenarioSource` stream: with the `air2_10m` config and seed 13, the first 5,000 `next()` ids per world, stored as a
  hash in `tests/golden/`.
- `Curriculum` unlock sequence for a scripted win pattern; `max_decisions`; the reward of `step_wait` for synthetic
  flag and distance sequences, including terminal, damage and dead-end.
- `recipe.train_args` round trip: `parse(train_args(config)) == config` minus `LEFT_OUT`. This needs `build_parser()`
  moved out of `train.main()`, a pure move.
- `planner.validity()` on the real recipe export, saved once as a fixture.

### 6.2 Fake game server and contract tests (November)

```python
class FakeServer(threading.Thread):
    """Speaks TNV1 v2/v3 from a recorded spec fixture (bridge `observation_spec`); episode outcomes come from a script."""
    def __init__(self, port, spec, bots, version=2, outcome=lambda scenario, attempt: ("win", 40)): ...
class FakeGames:                       # GameManager stand-in: launch() starts a FakeServer, stop() joins it
    def launch(self, mode, world, bots, name, extra_args, wait=False, bridge_port=None): ...
    def call(self, name, cmd, **args): ...   # a dict-backed bridge for TaskEnv / Controller tests
```

`NavigateVecEnv(games=FakeGames(...))` works today (`env.py:363`). `TaskEnv` needs a `games=` parameter. Tests:
- framing for 1, 16 and 32 bots, with and without terminal observations;
- two servers with mismatched specs must raise;
- a v3 command packs to the size the C# side reads;
- **an evaluate-loop regression test** in which duplicate attempts of a scenario win faster than the first: the
  first-started score must equal the attempt-0 outcomes;
- a `Controller` run on `FakeGames` covering each reason code and the recovery paths;
- T1's success predicate.

All of this runs in CI without torch, except the `Policy` tests, which can be skipped when torch is missing.

### 6.3 C# tests

`PathDistanceField.cs` has no Terraria dependency. A small xUnit project under `tests/csharp/` can link it
(`<Compile Include="../../Common/Systems/PathDistanceField.cs" />`) and test fields on hand-drawn ASCII grids: jump
heights, gaps, safe falls, wall climb. The mod's csproj needs `<Compile Remove="tests/**" />`, because tModLoader
compiles every `.cs` under the mod folder. Effort M; useful before Mine changes the planner. Everything else in C#
touches `Main` and is tested in the game, as now (`physics_check`, benchmarks), through optional pytest markers
(`@pytest.mark.game`) that use the existing bridge.

### 6.4 Refactor safety net for C#

Before the `IEpisodeTask` split, record a golden trace: one server, `-envseed`, fixed scenarios, a fixed action
sequence, and every step packet hashed. The new build must reproduce the old build's hashes. This is the only way to
claim the split is behaviour-preserving.

## 7. Phased roadmap

**What must not change for pinned experiments:** the two pinned installs (`tModLoader-Train` of 2026-11-02 09:39 and
the E2 build); the bytes of protocol v2; `ScenarioSource` draw order and `fixed_lists(seed=12345)`; `RewardConfig`
defaults and `max_decisions`; the legacy `overall` score in evaluation JSON; scorecard bars already registered. All C#
work goes into a separate install (as `TML_TRAIN_SAVE_DIR` already allows, `config.py:43`) and runs only after the
pinned queues finish.

| Phase | When | Items | Risk to pinned runs |
| --- | --- | --- | --- |
| 0 | This week, day slots | P1 additive scoring, P2 provenance, P3a Python checks, P4 T1 fixes, P6 golden tests, P13 stats, P19 lock | None: Python only, additive; P4 changes T1 code before T1 is frozen, as the plan requires |
| 1 | Rest of November, beside T1 | P5 protocol module + fake server, P7 policy registry, P11a log scan, P16 `build_parser` | Low: moves verified by golden tests |
| 2 | December, Mine start (new install) | P9 `IEpisodeTask` + `EnvOptions` + `MoveAbility` (golden trace first), P3b spec echo, P10 bridge validation and loud fallbacks, P11b fault flag, P12 seeding/resume, P8 skills and arms, P15 manifests | None to old results (new build); new results are labelled with the build |
| 3 | Jan–Feb, Combat | P14 scorecard for Mine/Combat, P17 ports, P18 C# tests if the planner changes | None |
| Freeze | from mid-February | no refactors, only bug fixes with a changelog entry | |

## 8. All proposals

| ID | Proposal | Evidence | Effort | Risk | Priority |
| --- | --- | --- | --- | --- | --- |
| P1 | Score first-started attempt; keep legacy score; re-score refs | `env.py:303-307,532-538`; `evaluate.py:213-226`; `chasm.py:102-115`; `handmade.py:135-148`; simulation §5.1 | S | Low (additive) | **Now** |
| P2 | Provenance + lineage in every result; hash pin | `evaluate.py:236-237`; `train.py:164`; `queue_seeds.sh:36-38`; `air2_10m/config.json` | S | None | **Now** |
| P3a | Cross-server spec, obs_bytes, frame_skip checks | `env.py:476-482,510` | S | None (raises only on real mismatch) | **Now** |
| P3b | Spec echoes protocol, options, loadouts, build; Python verifies | `NavigateEnv.cs:264-270`; tML ignores unknown params | S | New build only | Dec |
| P4 | T1: decision budget, `Reason` enum, orphan cleanup, error rule, world sha check | `controller.py:23,92,232`; `task_env.py:56-68`; `t1.py:82,94-96`; `l2_worlds.json` | S | Before T1 freeze only | **Now** |
| P5 | `protocol.py` codec + FakeServer + contract tests | `env.py:507-602` vs `task_env.py:64-113`; 4 behavioural tests | M | Low | Nov |
| P6 | Golden tests: ScenarioSource stream, curriculum, reward, recipe, planner | §3.6 | S | None | **Now** |
| P7 | `MovementPolicy` protocol + registry | `evaluate.py:194-203,220`; `t1.py:45-48`; `task_env.py:134` | S | Low | Nov |
| P8 | `Skill` / `SkillResult` / arms as skill tables | `controller.py:149-153`; Controller Plan arms | M | Low (T2 code) | Dec |
| P9 | C# `EnvServer` + `IEpisodeTask` + `EnvOptions` + `MoveAbility` | `NavigateEnv.cs` (865 lines, 15 statics, 5 TaskMode branches); `PathDistanceField.cs:200-204` | M–L | New build; golden trace | Dec |
| P10 | Bridge argument validation; refuse `observation_config` while active; loud loadout errors; fix `loadout & 15` key | `BridgeCommands.cs:131-133`; `ObservationSystem.cs:70-73`; `Loadouts.cs:59,102`; `NavigateEnv.cs:556` | S | New build | Dec |
| P11 | Health: log scan now (a), `Faulted` flag (b), `episodes.jsonl` recorder | `NavigateEnv.cs:674-690`; `BotManagerSystem.cs:224-231` | S | None / new build | Nov / Dec |
| P12 | Per-world RNG, `-envseed`, seeded evaluation tools, full resume state | `env.py:456,518-533,718`; `Main.cs:6727`; `train.py:78`; `ppo.py:287` | M | New runs only | Dec |
| P13 | `stats.py`: Wilson, paired and cluster bootstrap, McNemar | `decide_air2.py`; Controller Plan Evaluation | S–M | None | **Now** (T1 report) |
| P14 | Scorecard file shared by queue and decision | `queue_air_evals.sh:14-18` vs `decide_air2.py:11-15` | M | None | Jan |
| P15 | Scenario set manifests + load-time validation | `scenarios.py:57-59`; `route_tags.py:117` | S | None | Dec (Mine sets) |
| P16 | `build_parser()` out of `main()`; no config framework | `train.py:98-158` | S | None | Nov |
| P17 | OS-assigned learner ports; shared queue helpers file | `game.py:132-138`; `--port 5784` ×44; `log()` ×51 | S | Low | Jan |
| P18 | xUnit tests for `PathDistanceField` | no Terraria deps | M | csproj `Compile Remove` | Optional |
| P19 | Lock file for training dependencies | `Training/requirements.txt` (`torch>=2.5`) | S | None | **Now** |
| N1 | Never: rewrite, schema code generation, ML frameworks, refactor frozen tools and queue records, touch pinned installs, change the RNG order of reproduced recipes | | | | Never |
