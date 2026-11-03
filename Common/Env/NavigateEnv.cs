using System;
using System.Collections.Generic;
using System.IO;
using System.Net.Sockets;
using System.Text;
using FirstMod_Sp.Common.Automation;
using FirstMod_Sp.Common.Benchmark;
using FirstMod_Sp.Common.Observation;
using FirstMod_Sp.Common.Systems;
using Microsoft.Xna.Framework;
using Newtonsoft.Json;
using Terraria;
using Terraria.ID;
using Terraria.DataStructures;
using Terraria.ModLoader;

namespace FirstMod_Sp.Common.Env
{
    /// <summary>
    /// Navigate training environment (protocol "TNV1"), active with -env PORT. The learner listens on PORT; this
    /// server connects once its bots exist, then runs lock-step: every FrameSkip ticks it reports every bot's
    /// observation and episode events, and waits for the next actions.
    ///
    /// Handshake, server to learner: magic u32, version i32, bots i32, frame_skip i32, obs_bytes i32,
    ///   spec_len i32 + spec UTF-8 JSON (observation layout, names, class table, world name).
    /// Learner to server: per bot, the current and the next scenario (each 6 x i32: start x, start y, target x,
    ///   target y, max decisions, loadout). Then the first step packet follows. Loadout: 0 = no extra jump,
    ///   1 = Tsunami in a Bottle, other codes from -envloadouts (Loadouts.cs); the bot wears it for the episode and the
    ///   route is planned for its jump height.
    ///   (Version 1 had no loadout field; the learner reads the version from the handshake.)
    /// Step packet, server to learner: tick u32; per bot: flags u8, path_distance f32, observation bytes; then for
    ///   every bot whose episode ended (flags & DONE), in bot order: terminal path_distance f32 + terminal
    ///   observation bytes. Flags: 1 done, 2 win, 4 died, 8 timeout, 16 new episode started (this observation is
    ///   the first one of it).
    /// Learner to server: per bot: horizontal u8 (0 left, 1 none, 2 right), vertical u8 (0 up, 1 none, 2 down),
    ///   jump u8 (0/1), has_next u8, next scenario 6 x i32 (read always, used when has_next = 1).
    ///   Version 3 (task mode, -envtask only; docs/Controller Plan.md): after the four action bytes, use u8 (hold the
    ///   selected item's use), slot u8 (hotbar 0-9 to select when the item is not in use; 255 = unchanged), two padding
    ///   bytes, aim x i32 and aim y i32 (a world tile to aim at, the cursor recomputed every tick; -1 = none); then the
    ///   scenario. Idle scenarios (target x = IdleTarget) have no target, win or timeout (macro time).
    /// When an episode ends the bot is moved to its queued next scenario in the same tick, so the learner must
    /// always keep one queued per bot.
    ///
    /// Watching (navigate.watch): -envrealtime keeps the game at normal speed instead of running ticks back to back.
    /// A scenario with start x &lt; 0 starts where the bot is (no teleport); target x &lt; 0 means "follow the local
    /// player" (the target moves with them). On a client the camera follows one bot (-envcamera N, keys 1-9 switch,
    /// 0 = own player), markers show every bot's target (yellow) and waypoint (blue), and a status line is drawn.
    /// </summary>
    public class NavigateEnv : ModSystem
    {
        public const uint Magic = 0x31564E54;  // "TNV1"
        public static int Version => TaskMode ? 3 : 2;
        public const int ScenarioInts = 6;
        public const byte Done = 1, Win = 2, Died = 4, Timeout = 8, NewEpisode = 16, DeadEnd = 32;
        public const int FieldRadius = 130, MaxJumpTiles = 13, MaxAirGapTiles = 5, MaxSafeFallTiles = 25;
        public const int LoadoutNone = 0, LoadoutTsunami = 1;

        /// <summary>Planner jump height per loadout (Loadouts: built in, measured apex 6.13 tiles for one jump, 13.12 with
        /// Tsunami; others from -envloadouts).</summary>
        public static int JumpTilesFor(int loadout) => Loadouts.JumpTiles(loadout);
        /// <summary>-plannergear: the planner's air gap and safe fall come from the loadout (Loadouts: measured reach of a
        /// run-up jump and the game's fall damage rule) instead of MaxAirGapTiles and MaxSafeFallTiles for every loadout.
        /// Off by default, so earlier runs keep their planner.</summary>
        public static readonly bool PlannerGear = Program.LaunchParameters.ContainsKey("-plannergear");
        /// <summary>-plannersafeground: the planner jumps only from ground the body may stand on, and a deep drop stops
        /// falls into it but not routes over it (PathDistanceField safeGround).</summary>
        public static readonly bool SafeGround = Program.LaunchParameters.ContainsKey("-plannersafeground");
        /// <summary>-plannerstrictgap: the air gap counts from cells the player can stay in (PathDistanceField strictGap).
        /// Not readonly: a validation can compare both rules on one server (clear the field cache after changing it).</summary>
        public static bool StrictGap = Program.LaunchParameters.ContainsKey("-plannerstrictgap");
        public static int AirGapTilesFor(int loadout) => PlannerGear ? Loadouts.Get(loadout).AirGapTiles : MaxAirGapTiles;
        public static int SafeFallTilesFor(int loadout) => PlannerGear ? Loadouts.Get(loadout).SafeFallTiles : MaxSafeFallTiles;
        /// <summary>With -plannergear, a loadout with climbing gear plans wall jumps and wall slides (PathDistanceField wallClimb).</summary>
        public static bool ClimbFor(int loadout) => PlannerGear && Loadouts.Get(loadout).Climb > 0;
        /// <summary>-plannerlift (with -plannergear): a loadout with rising flight (lift_tiles in Training/loadouts.json)
        /// crosses wide gaps from higher up (PathDistanceField liftTiles).</summary>
        public static readonly bool PlannerLift = Program.LaunchParameters.ContainsKey("-plannerlift");
        public static int LiftFor(int loadout) => PlannerGear && PlannerLift ? Loadouts.Get(loadout).LiftTiles : 0;
        /// <summary>With -plannergear, a loadout with a hook plans hook edges (PathDistanceField hookRangeTiles).</summary>
        public static float HookFor(int loadout) => PlannerGear ? Loadouts.Get(loadout).HookRangeTiles : 0;
        /// <summary>With -plannergear, swimming and water walking (PathDistanceField swimJumpTiles, waterWalk).</summary>
        public static int SwimFor(int loadout) => PlannerGear ? Loadouts.Get(loadout).SwimJumpTiles : 0;
        public static int WaterWalkFor(int loadout) => PlannerGear ? Loadouts.Get(loadout).WaterWalk : 0;
        public static int GlideFor(int loadout) => PlannerGear ? Loadouts.Get(loadout).GlideTiles : 0;
        public const float GoalRadiusTiles = 1.5f, OffPathPenaltyTiles = 10f;
        /// <summary>The observation's waypoint is this many path tiles ahead of the bot (inside the 41 x 41 grid).</summary>
        public const int WaypointSteps = 12, NearWaypointSteps = 3;
        /// <summary>-plannerbody: the planner's vertical steps keep one clear side column (PathDistanceField notes).</summary>
        public static readonly bool ConsistentBody = Program.LaunchParameters.ContainsKey("-plannerbody");

        public static readonly int Port = AutomationArgs.GetIntArg("-env", 0);
        public static readonly int FrameSkip = AutomationArgs.GetIntArg("-frameskip", 4);
        public static readonly bool RealTime = Program.LaunchParameters.ContainsKey("-envrealtime");
        /// <summary>-envrecord PREFIX: append every failed episode (bot path + planned route) as a JSON line to PREFIX_world.jsonl.</summary>
        public static readonly string RecordPath = Program.LaunchParameters.TryGetValue("-envrecord", out string rp) ? rp : null;
        /// <summary>-envdeadend N: end an episode, as a failure with no future (flag DeadEnd), once the bot has spent N
        /// decisions in a row where its route field has no route to the target. 0 = off (evaluation keeps full episodes).
        /// Oct 29: 34-70% of navigate_v5's failures are drops into such places; the rest of those episodes teaches nothing.</summary>
        public static readonly int DeadEndDecisions = Program.LaunchParameters.TryGetValue("-envdeadend", out string de) ? int.Parse(de) : 0;
        /// <summary>-envgraph DIR: physics movement graphs (DIR/&lt;world&gt;_l&lt;loadout&gt;.bin). When present, the progress
        /// distance sent to the learner is the physics route distance (option C, docs/Physics Planner Design.md); the
        /// waypoints and the win test stay on the grid planner.</summary>
        public static readonly string GraphDir = Program.LaunchParameters.TryGetValue("-envgraph", out string gd) ? gd : null;
        /// <summary>-envhonest N: the observed waypoints come from a route field of the tiles this bot has seen
        /// (docs/Oracle Plan.md, E2), rebuilt at most every N decisions when it has seen new tiles; 0 = off (the true
        /// map). Unseen tiles are air (passable, never ground or a hook anchor; a fall into them is unsafe) with no
        /// hazards. Reward, win test, time limit and dead-ends stay on the true field.</summary>
        public static readonly int HonestEvery = Program.LaunchParameters.TryGetValue("-envhonest", out string he) ? int.Parse(he) : 0;
        /// <summary>-envtask: task mode (docs/Controller Plan.md): the world changes for real (WorldIntegrity.Restores off:
        /// drops on, no tile restoring or item clearing; still never saved). The task-mode episode handling comes with
        /// the single-bot task driver.</summary>
        public static readonly bool TaskMode = Program.LaunchParameters.ContainsKey("-envtask");
        /// <summary>-envhonestlog PREFIX: with -envhonest, one JSON line per episode to PREFIX_world.jsonl: its scenario, the
        /// decisions, and those where the honest near waypoint differed from the true one (the plan's "routes where the
        /// waypoints differ").</summary>
        public static readonly string HonestLogPath = Program.LaunchParameters.TryGetValue("-envhonestlog", out string hl) ? hl : null;
        private static StreamWriter honestWriter;
        private static readonly Dictionary<int, Planning.MoveGraph> graphs = new Dictionary<int, Planning.MoveGraph>();
        private static readonly Dictionary<long, Planning.PhysicsField> physicsFields = new Dictionary<long, Planning.PhysicsField>();
        private static StreamWriter recordWriter;
        public static bool Active;

        private sealed class Scenario
        {
            public int StartX, StartY, TargetX, TargetY, MaxSteps, Loadout = LoadoutTsunami;
        }

        private sealed class BotEnv
        {
            public int Slot;
            public Scenario Current, Next;
            public PathDistanceField Field;
            public PathDistanceField Honest;  // -envhonest: the observed route, from the tiles this bot has seen
            public int HonestAge, HonestDecisions, HonestDiffer;
            public bool Use;                        // protocol v3 (task mode): hold use
            public int AimX = -1, AimY = -1;        // protocol v3: the tile aimed at (-1 = none)
            public Planning.PhysicsField Physics;  // null without -envgraph (or no graph for this loadout)
            public float LastPhysics;
            public int Steps;
            public byte Horizontal = 1, Vertical = 1, Jump;
            public int FollowX = int.MinValue, FollowY;
            public int Wins, Deaths, Timeouts, DeadEndSteps;
            public string LastResult = "";
            public List<int[]> Trajectory = new List<int[]>();
        }

        private static BotEnv[] bots = Array.Empty<BotEnv>();
        private static TcpClient client;
        private static BinaryReader reader;
        private static Stream stream;
        private static byte[] sendBuffer = Array.Empty<byte>();
        private static byte[] obsScratch = Array.Empty<byte>();
        private static readonly Dictionary<(int x, int y, int jump, int gap, int fall, bool climb, int lift, float hook, int swim, int waterWalk, int glide), PathDistanceField> fields = new();
        private static int tickInDecision;

        // Time per decision, in Stopwatch ticks (env_stats bridge command).
        private static long timeFields, timeObservations, timeSend, timeWait, timeTotal, decisions, fieldBuilds, timeHonest, honestBuilds;
        private static int connectCooldown;

        public override void Load() {
            if (AutomationArgs.Enabled) BridgeCommands.Register("env_stats", r => {
                double Ms(long t) => decisions > 0 ? Math.Round(t * 1000.0 / System.Diagnostics.Stopwatch.Frequency / decisions, 3) : 0;
                r.Reply(new { active = Active, bots = bots.Length, decisions, field_builds = fieldBuilds, cached_fields = fields.Count,
                    honest_builds = honestBuilds, ms_per_honest_build = honestBuilds > 0 ? Math.Round(timeHonest * 1000.0 / System.Diagnostics.Stopwatch.Frequency / honestBuilds, 2) : 0,
                    ms_per_decision = new { fields = Ms(timeFields), honest = Ms(timeHonest), observations = Ms(timeObservations), send = Ms(timeSend), wait_for_learner = Ms(timeWait), total_in_env = Ms(timeTotal) } });
                if (r.Args.Value<bool?>("reset") == true) timeFields = timeObservations = timeSend = timeWait = timeTotal = decisions = fieldBuilds = timeHonest = honestBuilds = 0;
            });
        }

        public override void OnWorldUnload() {
            Disconnect();
        }

        public override void Unload() {
            Disconnect();
            fields.Clear();
        }

        private static void Disconnect() {
            Active = false;
            try {
                client?.Close();
            }
            catch (Exception) { }
            client = null;
            reader = null;
            stream = null;
        }

        public override void PreUpdatePlayers() {
            if (!Active) return;
            foreach (BotEnv b in bots) {
                if (!BotManagerSystem.BotStates.TryGetValue(b.Slot, out BotData data)) continue;
                data.ControlLeft = b.Horizontal == 0;
                data.ControlRight = b.Horizontal == 2;
                data.ControlUp = b.Vertical == 0;
                data.ControlDown = b.Vertical == 2;
                // The jump byte carries the hook action in its upper bits (jump | direction << 1; 0 = no hook). A hook
                // fires on the press (Player.cs releaseHook), so it is pressed on the decision's first tick only, aimed
                // at its range in that direction (the cursor: BotManagerSystem). Only loadouts with a hook pass it on.
                data.ControlJump = (b.Jump & 1) == 1;
                int hook = b.Jump >> 1;
                bool fire = hook >= 1 && hook <= 8 && tickInDecision == 0 && Loadouts.Get(b.Current.Loadout).HookItem != 0;
                data.ControlHook = fire;
                data.AimDirection = fire ? new Vector2(PathDistanceField.HookDirX[hook - 1], PathDistanceField.HookDirY[hook - 1]) * 300f : Vector2.Zero;
                if (TaskMode) {  // protocol v3: use the selected item at a tile, the cursor following the bot's movement
                    data.ControlUseItem = b.Use;
                    if (!fire && b.AimX >= 0) {
                        Vector2 d = new Vector2(b.AimX * 16f + 8f, b.AimY * 16f + 8f) - Main.player[b.Slot].Center;
                        data.AimDirection = d == Vector2.Zero ? new Vector2(0.01f, 0f) : d;  // zero means "no aim" to BotManagerSystem
                    }
                }
            }
        }

        public override void PostUpdateEverything() {
            if (Port <= 0 || Main.gameMenu) return;
            if (!Active) {
                TryConnect();
                return;
            }
            if (++tickInDecision < FrameSkip) return;
            tickInDecision = 0;
            try {
                Decide();
            }
            catch (IOException e) {
                ModContent.GetInstance<NavigateEnv>().Mod.Logger.Warn("[Env] learner connection lost: " + e.Message);
                Disconnect();
                // A training server without its learner has nothing to do; left running it holds memory and the mod
                // file (orphans after a learner crash). Worlds are never saved in environment mode, so exit at once.
                if (Main.dedServ) Environment.Exit(0);
                BridgeSystem.Paused = false;
                BridgeSystem.StepsLeft = 0;
            }
        }

        // ---------- connection ----------

        private static void TryConnect() {
            if (BotManagerSystem.ActiveBots.Count == 0 || --connectCooldown > 0) return;
            connectCooldown = 120;
            var attempt = new TcpClient { NoDelay = true, ReceiveBufferSize = 1 << 20, SendBufferSize = 1 << 22 };
            try {
                if (!attempt.ConnectAsync("127.0.0.1", Port).Wait(200)) {
                    attempt.Close();
                    return;
                }
            }
            catch (Exception) {
                attempt.Close();
                return;
            }
            client = attempt;
            stream = new BufferedStream(client.GetStream(), 1 << 20);
            reader = new BinaryReader(stream);
            Handshake();
        }

        private static void Handshake() {
            bots = new BotEnv[BotManagerSystem.ActiveBots.Count];
            for (int i = 0; i < bots.Length; i++) bots[i] = new BotEnv { Slot = BotManagerSystem.ActiveBots[i] };

            var spec = new {
                world = Main.worldName,
                observation = ObservationSystem.Spec(includeClasses: true),
                frame_skip = FrameSkip,
                fidelity = Fidelity.FidelitySystem.State(),
                bot_lean = Bots.BotLeanUpdate.Enabled,
            };
            byte[] specBytes = Encoding.UTF8.GetBytes(JsonConvert.SerializeObject(JsonOut.ToToken(spec)));
            var w = new BinaryWriter(stream);
            w.Write(Magic);
            w.Write(Version);
            w.Write(bots.Length);
            w.Write(FrameSkip);
            w.Write(ObservationBuilder.TotalBytes);
            w.Write(specBytes.Length);
            w.Write(specBytes);
            w.Flush();

            foreach (BotEnv b in bots) {
                b.Current = ReadScenario();
                b.Next = ReadScenario();
            }

            // Navigate scenarios run without enemies (a scenario choice, not a fidelity switch): clear them once;
            // the learner launches servers with npc_spawns off. Tasks keep the world's NPCs (enemies as the task's
            // conditions say: docs/Controller Plan.md) and start from the game's new-character kit.
            if (!TaskMode) BenchIsolation.ClearWorld();
            WorldIntegrity.Snapshot();
            if (TaskMode) foreach (BotEnv b in bots) SetTaskKit(Main.player[b.Slot]);
            foreach (BotEnv b in bots) StartEpisode(b, b.Current);

            int obsBytes = ObservationBuilder.TotalBytes;
            sendBuffer = new byte[4 + bots.Length * (5 + obsBytes) + bots.Length * (4 + obsBytes)];
            obsScratch = new byte[obsBytes];
            Active = true;
            tickInDecision = 0;
            // Run ticks back to back, as fast as the learner answers (unless watching in real time).
            if (!RealTime) {
                BridgeSystem.Paused = true;
                BridgeSystem.StepsLeft = int.MaxValue / 2;
            }
            SendStep(new bool[bots.Length], new byte[bots.Length], new float[bots.Length]);
            ReadCommands();
            ModContent.GetInstance<NavigateEnv>().Mod.Logger.Info($"[Env] connected to learner on {Port}: {bots.Length} bots, {obsBytes} observation bytes");
        }

        private static Scenario ReadScenario() {
            return new Scenario {
                StartX = reader.ReadInt32(), StartY = reader.ReadInt32(),
                TargetX = reader.ReadInt32(), TargetY = reader.ReadInt32(), MaxSteps = reader.ReadInt32(),
                Loadout = reader.ReadInt32(),
            };
        }

        // ---------- episodes ----------

        /// <summary>Task mode: a scenario with this target x is idle (no target, no win, no timeout: macro time).</summary>
        public const int IdleTarget = -2;

        /// <summary>The 1.4.4 new-character kit (UICharacterCreation.cs:1350-1355: Copper Shortsword, Pickaxe, Axe), in place
        /// of the training bots' Iron Broadsword, Iron Pickaxe, Grappling Hook (inventory 4 and the hook slot) and Tsunami in
        /// a Bottle (BotManagerSystem.SpawnBot).</summary>
        private static void SetTaskKit(Player p) {
            p.RemoveAllGrapplingHooks();
            foreach (Item item in p.inventory) item.TurnToAir();
            foreach (Item item in p.armor) item.TurnToAir();
            foreach (Item item in p.miscEquips) item.TurnToAir();
            p.inventory[0].SetDefaults(ItemID.CopperShortsword);
            p.inventory[1].SetDefaults(ItemID.CopperPickaxe);
            p.inventory[2].SetDefaults(ItemID.CopperAxe);
            p.selectedItem = 0;
        }

        /// <summary>Task mode (-envtask): a new "episode" is the controller's next call on the same running task. The bot
        /// keeps its life, breath, inventory, equipment and seen tiles; StartX = -1 keeps it where it is; a target makes it a
        /// goto (fields rebuilt: the world changes during a task), IdleTarget makes it idle. A dead bot respawns as the game
        /// would (at the spawn point).</summary>
        private static void StartTaskEpisode(BotEnv b, Scenario s) {
            Player p = Main.player[b.Slot];
            if (p.dead) {
                p.dead = false;
                p.Spawn(PlayerSpawnContext.ReviveFromDeath);
            }
            if (s.StartX >= 0) {
                p.position = new Vector2(s.StartX * 16 + 8 - p.width / 2f, (s.StartY + 1) * 16 - p.height);
                p.velocity = Vector2.Zero;
                p.fallStart = p.fallStart2 = (int)(p.position.Y / 16f);
            }
            var op = p.GetModPlayer<ObservationPlayer>();
            op.Waypoint = null;
            op.NearWaypoint = null;
            op.BlockedDecisions = 0;
            op.CoarseCache = null;
            op.GearFeatures = Loadouts.Get(s.Loadout).Features;
            op.HookRangeTiles = Loadouts.Get(s.Loadout).HookRangeTiles;
            op.HookPull = Loadouts.Get(s.Loadout).HookPull;
            b.Current = s;
            b.Trajectory.Clear();
            b.Honest = null;
            b.HonestDecisions = b.HonestDiffer = 0;
            b.Physics = null;
            if (s.TargetX >= 0) {
                fields.Clear();  // the cache is keyed by target and loadout, not by terrain (controller review L2-6)
                op.Target = new Vector2((s.TargetX + 0.5f) * 16f, (s.TargetY - 0.3f) * 16f);
                b.Field = GetLoadoutField(s.TargetX, s.TargetY, s.Loadout);
                if (HonestEvery > 0) {
                    ObservationBuilder.RecordSeen = true;
                    if (op.SeenBits == null) ObservationBuilder.SeedSeen(p);
                    BuildHonest(b);
                }
            }
            else {  // idle
                op.Target = null;
                b.Field = null;
            }
            b.Steps = 0;
            b.DeadEndSteps = 0;
            b.Horizontal = 1;
            b.Vertical = 1;
            b.Jump = 0;
        }

        private static void StartEpisode(BotEnv b, Scenario s) {
            if (TaskMode) {
                StartTaskEpisode(b, s);
                return;
            }
            Player p = Main.player[b.Slot];
            if (p.dead) {
                p.dead = false;
                p.Spawn(PlayerSpawnContext.ReviveFromDeath);
            }
            if (s.StartX >= 0) {
                p.position = new Vector2(s.StartX * 16 + 8 - p.width / 2f, (s.StartY + 1) * 16 - p.height);
                p.velocity = Vector2.Zero;
                p.fallStart = p.fallStart2 = (int)(p.position.Y / 16f);
            }
            p.statLife = p.statLifeMax2;
            p.immuneTime = 0;
            p.jump = 0;
            p.gravDir = 1f;  // gravity control: an episode that ended upside down would start the next falling up (review, Nov 2)
            p.breath = p.breathMax;
            var op = p.GetModPlayer<ObservationPlayer>();
            // Target point: body centre of a player standing on the target cell (as in PathDistanceField's goals).
            op.Waypoint = null;
            op.NearWaypoint = null;
            op.BlockedDecisions = 0;
            op.SeenBits = null;
            op.CoarseCache = null;
            b.Current = s;
            b.Trajectory.Clear();
            // Equipment for this episode (accessory slots 3-7; BotManagerSystem gives Tsunami in slot 3 at spawn).
            p.RemoveAllGrapplingHooks();  // a hook latched in the last episode would pull the bot back
            Loadouts.Equip(p, s.Loadout);
            op.GearFeatures = Loadouts.Get(s.Loadout).Features;
            op.HookRangeTiles = Loadouts.Get(s.Loadout).HookRangeTiles;
            op.HookPull = Loadouts.Get(s.Loadout).HookPull;
            WorldIntegrity.Episode[b.Slot]++;  // changes this bot made in its last episode may now be restored
            if (s.TargetX >= 0) {
                op.Target = new Vector2((s.TargetX + 0.5f) * 16f, (s.TargetY - 0.3f) * 16f);
                b.Field = GetLoadoutField(s.TargetX, s.TargetY, s.Loadout);
                b.Honest = null;
                b.HonestDecisions = b.HonestDiffer = 0;
                if (HonestEvery > 0) {
                    ObservationBuilder.RecordSeen = true;
                    ObservationBuilder.SeedSeen(p);  // the start view, as the first observation sees it
                    BuildHonest(b);
                }
                b.Physics = GetPhysicsField(s.TargetX, s.TargetY, s.Loadout);
                b.LastPhysics = b.Physics?.Distance(s.StartX, s.StartY) ?? -1f;
                if (b.LastPhysics < 0) b.Physics = null;  // start off the graph: grid distance for this episode
            }
            else {
                b.FollowX = int.MinValue;
                UpdateFollowTarget(b);
            }
            b.Steps = 0;
            b.DeadEndSteps = 0;
            b.Horizontal = 1;
            b.Vertical = 1;
            b.Jump = 0;
        }

        /// <summary>Follow scenarios: the target is the local player's feet cell, re-planned when they move.</summary>
        private static void UpdateFollowTarget(BotEnv b) {
            if (Main.dedServ || Main.myPlayer < 0 || Main.myPlayer >= Main.maxPlayers) return;
            Player me = Main.LocalPlayer;
            int tx = (int)(me.Center.X / 16f), ty = (int)((me.Bottom.Y - 1f) / 16f);
            if (tx == b.FollowX && ty == b.FollowY && b.Field != null) return;
            b.FollowX = tx;
            b.FollowY = ty;
            b.Field = GetLoadoutField(tx, ty, b.Current?.Loadout ?? LoadoutTsunami);
            Main.player[b.Slot].GetModPlayer<ObservationPlayer>().Target = new Vector2((tx + 0.5f) * 16f, (ty - 0.3f) * 16f);
        }

        private static void Record(BotEnv b, string result) {
            recordWriter ??= new StreamWriter($"{RecordPath}_{Main.worldName}.jsonl", append: true) { AutoFlush = true };
            var route = new List<int[]> { new[] { b.Current.StartX, b.Current.StartY } };
            int x = b.Current.StartX, y = b.Current.StartY;
            while (route.Count < 2000 && b.Field.Waypoint(x, y, 1, out int nx, out int ny) && (nx != x || ny != y)) {
                x = nx;
                y = ny;
                route.Add(new[] { x, y });
            }
            recordWriter.WriteLine(JsonConvert.SerializeObject(new {
                world = Main.worldName, result, steps = b.Steps, start = new[] { b.Current.StartX, b.Current.StartY },
                target = new[] { b.Current.TargetX, b.Current.TargetY }, start_distance = b.Field.GetDistance(b.Current.StartX, b.Current.StartY),
                trajectory = b.Trajectory, route,
            }));
        }

        private static int faultsLogged;

        /// <summary>The player's position is a number and inside the world (with a margin for the world edge).</summary>
        private static bool InsideWorld(Player p) {
            return float.IsFinite(p.position.X) && float.IsFinite(p.position.Y) && float.IsFinite(p.velocity.X) && float.IsFinite(p.velocity.Y)
                && p.position.X > 16f * 2 && p.position.X < (Main.maxTilesX - 3) * 16f && p.position.Y > 16f * 2 && p.position.Y < (Main.maxTilesY - 4) * 16f;
        }

        /// <summary>The planner field toward a target for a loadout's movement limits.</summary>
        private static PathDistanceField GetLoadoutField(int tx, int ty, int loadout) =>
            GetClimbField(tx, ty, JumpTilesFor(loadout), AirGapTilesFor(loadout), SafeFallTilesFor(loadout), ClimbFor(loadout), LiftFor(loadout),
                HookFor(loadout), SwimFor(loadout), WaterWalkFor(loadout), GlideFor(loadout));

        /// <summary>-envhonest: (re)builds the bot's observed route field from the tiles it has seen. Not cached: every bot
        /// has its own knowledge.</summary>
        private static void BuildHonest(BotEnv b) {
            Player p = Main.player[b.Slot];
            var op = p.GetModPlayer<ObservationPlayer>();
            ulong[] seen = op.SeenBits;
            int loadout = b.Current.Loadout;
            long t0 = System.Diagnostics.Stopwatch.GetTimestamp();
            b.Honest = PathDistanceField.Build(
                (x, y) => ObservationBuilder.Seen(seen, x, y) ? GridSensors.ClassifyPathTile(x, y) : PathTile.Air,
                b.Current.TargetX + 0.5f, b.Current.TargetY - 0.3f, FieldRadius, JumpTilesFor(loadout), GoalRadiusTiles,
                AirGapTilesFor(loadout), (x, y) => ObservationBuilder.Seen(seen, x, y) ? GridSensors.PathInfo(x, y) : (ushort)0,
                SafeFallTilesFor(loadout), ConsistentBody, SafeGround, StrictGap, ClimbFor(loadout), LiftFor(loadout), MaxAirGapTiles,
                HookFor(loadout), SwimFor(loadout), WaterWalkFor(loadout), GlideFor(loadout));
            timeHonest += System.Diagnostics.Stopwatch.GetTimestamp() - t0;
            honestBuilds++;
            b.HonestAge = 0;
            op.NewlySeen = 0;
        }

        /// <summary>Line of sight on the tiles the bot has seen (unseen tiles are open), for the honest far waypoint:
        /// the true-tile raycast (Collision.CanHitLine) would leak unseen walls. Samples the segment every quarter tile.</summary>
        private static bool HonestLine(ulong[] seen, Vector2 from, Vector2 to) {
            Vector2 d = to - from;
            int steps = Math.Max(1, (int)(d.Length() / 4f));
            for (int k = 0; k <= steps; k++) {
                Vector2 q = from + d * (k / (float)steps);
                int x = (int)(q.X / 16f), y = (int)(q.Y / 16f);
                if (ObservationBuilder.Seen(seen, x, y) && GridSensors.ClassifyPathTile(x, y) == PathTile.Solid) return false;
            }
            return true;
        }

        /// <summary>The planner field for a jump height and the default air gap and safe fall (called by reflection from
        /// navigate.reach_sets and navigate.height_sets).</summary>
        private static PathDistanceField GetField(int tx, int ty, int jumpTiles) => GetMoveField(tx, ty, jumpTiles, MaxAirGapTiles, MaxSafeFallTiles);

        /// <summary>Called by reflection (navigate.gym, validations): a separate name from GetClimbField, so lookups by name
        /// stay unambiguous.</summary>
        private static PathDistanceField GetMoveField(int tx, int ty, int jumpTiles, int airGapTiles, int safeFallTiles) =>
            GetClimbField(tx, ty, jumpTiles, airGapTiles, safeFallTiles, false);

        private static PathDistanceField GetClimbField(int tx, int ty, int jumpTiles, int airGapTiles, int safeFallTiles, bool climb, int lift = 0,
                float hook = 0, int swim = 0, int waterWalk = 0, int glide = 0) {
            var key = (tx, ty, jumpTiles, airGapTiles, safeFallTiles, climb, lift, hook, swim, waterWalk, glide);
            if (fields.TryGetValue(key, out PathDistanceField field)) return field;
            if (fields.Count > 512) fields.Clear();
            long t0 = System.Diagnostics.Stopwatch.GetTimestamp();
            fieldBuilds++;
            field = PathDistanceField.Build(GridSensors.ClassifyPathTile, tx + 0.5f, ty - 0.3f, FieldRadius, jumpTiles, GoalRadiusTiles, airGapTiles,
                GridSensors.PathInfo, safeFallTiles, ConsistentBody, SafeGround, StrictGap, climb, lift, MaxAirGapTiles, hook, swim, waterWalk, glide);
            fields[key] = field;
            timeFields += System.Diagnostics.Stopwatch.GetTimestamp() - t0;
            return field;
        }

        /// <summary>Path distance in tiles from the bot's feet, or the straight
        /// distance plus a penalty when the bot is outside the field or cut off.</summary>
        private static Planning.PhysicsField GetPhysicsField(int tx, int ty, int loadout) {
            if (GraphDir == null) return null;
            if (!graphs.TryGetValue(loadout, out Planning.MoveGraph graph)) {
                string path = System.IO.Path.Combine(GraphDir, $"{Main.worldName}_l{loadout}.bin");
                graph = File.Exists(path) ? Planning.MoveGraph.Load(path) : null;
                graphs[loadout] = graph;
                ModContent.GetInstance<NavigateEnv>().Mod.Logger.Info(graph == null ? $"[Env] no movement graph at {path}"
                    : $"[Env] movement graph {path}: {graph.NodeCount} nodes, {graph.EdgeCount} moves");
            }
            if (graph == null) return null;
            long key = ((long)tx << 34) | ((long)(uint)ty << 4) | (uint)(loadout & 15);
            if (physicsFields.TryGetValue(key, out Planning.PhysicsField field)) return field;
            if (physicsFields.Count > 512) physicsFields.Clear();
            long t0 = System.Diagnostics.Stopwatch.GetTimestamp();
            field = new Planning.PhysicsField(graph, tx + 0.5f, ty - 0.3f, GoalRadiusTiles);
            physicsFields[key] = field;
            timeFields += System.Diagnostics.Stopwatch.GetTimestamp() - t0;
            return field;
        }

        /// <summary>Progress distance sent to the learner: the physics route distance from the bot's standing spot,
        /// held at its last value while the bot is in the air or off the graph; the grid distance without a graph.</summary>
        private static float RewardDistance(BotEnv b) {
            if (b.Field == null) return 0f;  // task mode idle: no target
            if (b.Physics == null) return PathDistance(b);
            Player p = Main.player[b.Slot];
            if (p.velocity.Y == 0f) {
                int tx = (int)(p.Center.X / 16f), ty = (int)((p.Bottom.Y - 1f) / 16f);
                float d = b.Physics.Distance(tx, ty);
                if (d < 0) d = b.Physics.Distance(tx, ty - 1);
                if (d >= 0) b.LastPhysics = d;
            }
            return PathDistance(b) == 0 ? 0f : b.LastPhysics;
        }

        /// <summary>The bot stands where its route field has no route to the target (cells as PathDistance reads them).</summary>
        private static bool InDeadEnd(BotEnv b) {
            if (b.Field == null || b.Current.TargetX < 0) return false;
            Player p = Main.player[b.Slot];
            int tx = (int)(p.Center.X / 16f), ty = (int)((p.Bottom.Y - 1f) / 16f);
            return b.Field.Contains(tx, ty) && b.Field.GetDistance(tx, ty) == PathDistanceField.UNREACHABLE
                && b.Field.GetDistance(tx, ty - 1) == PathDistanceField.UNREACHABLE;
        }

        private static float PathDistance(BotEnv b) {
            Player p = Main.player[b.Slot];
            int tx = (int)(p.Center.X / 16f), ty = (int)((p.Bottom.Y - 1f) / 16f);
            int d = b.Field.GetDistance(tx, ty);
            if (d == PathDistanceField.UNREACHABLE) d = b.Field.GetDistance(tx, ty - 1);
            if (d != PathDistanceField.UNREACHABLE) return d;
            return Vector2.Distance(p.Center, Main.player[b.Slot].GetModPlayer<ObservationPlayer>().Target ?? p.Center) / 16f + OffPathPenaltyTiles;
        }

        /// <summary>Once per decision: pressing left or right while barely moving counts as blocked.</summary>
        private static void UpdateBlocked(BotEnv b) {
            Player p = Main.player[b.Slot];
            var op = p.GetModPlayer<ObservationPlayer>();
            op.BlockedDecisions = (op.LastLeft || op.LastRight) && Math.Abs(p.velocity.X) < 0.3f ? op.BlockedDecisions + 1 : 0;
        }

        /// <summary>A route cell as an observation point: the body centre of a player standing in it.</summary>
        private static Vector2 RoutePoint(int x, int y) => new Vector2((x + 0.5f) * 16f, (y - 0.3f) * 16f);

        /// <summary>The furthest route point, up to WaypointSteps ahead, such that every route point up to it is in
        /// line of sight from the bot's centre (the game's tile raycast, Collision.CanHitLine; on the seen tiles with
        /// -envhonest).</summary>
        private static Vector2? WaypointInSight(BotEnv b, PathDistanceField route, Player p, int tx, int ty) {
            Vector2? best = null;
            int px = int.MinValue, py = int.MinValue;
            ulong[] seen = b.Honest != null ? p.GetModPlayer<ObservationPlayer>().SeenBits : null;
            for (int k = 1; k <= WaypointSteps; k++) {
                if (!route.Waypoint(tx, ty, k, out int wx, out int wy) || (wx == px && wy == py)) break;  // end of the route
                Vector2 pt = RoutePoint(wx, wy);
                if (best != null && !(seen != null ? HonestLine(seen, p.Center, pt) : Collision.CanHitLine(p.Center, 0, 0, pt, 0, 0))) break;
                best = pt;
                px = wx;
                py = wy;
            }
            return best;
        }

        /// <summary>Sets the bot's observation waypoint from its route (the planner's distance field; with -envhonest the
        /// field of the tiles it has seen, rebuilt at most every HonestEvery decisions when it has seen new tiles).</summary>
        private static void UpdateWaypoint(BotEnv b) {
            Player p = Main.player[b.Slot];
            var op = p.GetModPlayer<ObservationPlayer>();
            if (b.Honest != null && ++b.HonestAge >= HonestEvery && op.NewlySeen > 0) BuildHonest(b);
            PathDistanceField route = b.Honest ?? b.Field;
            if (route == null) {  // task mode idle: no target, no waypoints
                op.Waypoint = op.NearWaypoint = null;
                return;
            }
            int tx = (int)(p.Center.X / 16f), ty = (int)((p.Bottom.Y - 1f) / 16f);
            op.Waypoint = !ObservationConfig.Waypoint ? null
                : ObservationConfig.WaypointLos ? WaypointInSight(b, route, p, tx, ty)
                : route.Waypoint(tx, ty, WaypointSteps, out int wx, out int wy) ? RoutePoint(wx, wy) : null;
            op.NearWaypoint = ObservationConfig.NearWaypoint && route.Waypoint(tx, ty, NearWaypointSteps, out int nx, out int ny)
                ? new Vector2((nx + 0.5f) * 16f, (ny - 0.3f) * 16f) : null;
            if (b.Honest != null) {  // how often the honest route points elsewhere than the true one (near waypoint)
                bool h = b.Honest.Waypoint(tx, ty, NearWaypointSteps, out int hx, out int hy);
                bool t = b.Field.Waypoint(tx, ty, NearWaypointSteps, out int qx, out int qy);
                b.HonestDecisions++;
                if (h != t || hx != qx || hy != qy) b.HonestDiffer++;
            }
        }

        private static void LogHonest(BotEnv b) {
            honestWriter ??= new StreamWriter($"{HonestLogPath}_{Main.worldName}.jsonl", append: true) { AutoFlush = true };
            honestWriter.WriteLine(JsonConvert.SerializeObject(new {
                start = new[] { b.Current.StartX, b.Current.StartY }, target = new[] { b.Current.TargetX, b.Current.TargetY },
                loadout = b.Current.Loadout, result = b.LastResult, decisions = b.HonestDecisions, differ = b.HonestDiffer,
            }));
        }

        private static void Decide() {
            long start = System.Diagnostics.Stopwatch.GetTimestamp();
            decisions++;
            int n = bots.Length;
            var done = new bool[n];
            var flags = new byte[n];
            var terminalDistance = new float[n];
            int obsBytes = ObservationBuilder.TotalBytes;
            int doneCount = 0;
            for (int i = 0; i < n; i++) {
                BotEnv b = bots[i];
                b.Steps++;
                if (b.Current.TargetX < 0 && !TaskMode) UpdateFollowTarget(b);
                Player p = Main.player[b.Slot];
                bool faulted = BotManagerSystem.Faulted.Remove(b.Slot) || !InsideWorld(p);
                if (faulted) {
                    if (faultsLogged++ < 20)
                        ModContent.GetInstance<NavigateEnv>().Mod.Logger.Warn($"[Env] bot {b.Slot} faulted (position {p.position}, velocity {p.velocity}) in scenario " +
                            $"({b.Current.StartX},{b.Current.StartY}) -> ({b.Current.TargetX},{b.Current.TargetY}) after {b.Steps} decisions; episode ended as a death");
                    // Back to a valid place before anything reads the position (the terminal observation indexes tiles).
                    p.position = b.Current.StartX >= 0
                        ? new Vector2(b.Current.StartX * 16 + 8 - p.width / 2f, (b.Current.StartY + 1) * 16 - p.height)
                        : new Vector2(Main.spawnTileX * 16f, (Main.spawnTileY - 3) * 16f);
                    p.velocity = Vector2.Zero;
                }
                WorldIntegrity.MarkAround(p);
                if (RecordPath != null) b.Trajectory.Add(new[] { (int)(p.Center.X / 16f), (int)((p.Bottom.Y - 1f) / 16f) });
                float dist = b.Field != null ? PathDistance(b) : float.MaxValue;  // idle (task mode): never a win
                b.DeadEndSteps = DeadEndDecisions > 0 && InDeadEnd(b) ? b.DeadEndSteps + 1 : 0;
                byte f = 0;
                if (p.dead || faulted) f |= Died;
                else if (dist == 0) f |= Win;
                else if (b.Steps >= b.Current.MaxSteps) f |= Timeout;
                else if (DeadEndDecisions > 0 && b.DeadEndSteps >= DeadEndDecisions) f |= DeadEnd;
                if (f == 0) continue;
                if ((f & Win) != 0) b.Wins++;
                else if ((f & Died) != 0) b.Deaths++;
                else b.Timeouts++;
                b.LastResult = (f & Win) != 0 ? "reached" : (f & Died) != 0 ? "died" : (f & DeadEnd) != 0 ? "dead end" : "timed out";
                if (RecordPath != null && (f & Win) == 0 && b.Field != null) Record(b, b.LastResult);
                if (b.Honest != null && HonestLogPath != null) LogHonest(b);
                done[i] = true;
                flags[i] = (byte)(f | Done | NewEpisode);
                terminalDistance[i] = RewardDistance(b);
                doneCount++;
            }
            // Terminal observations before the resets.
            var terminalObs = doneCount > 0 ? new byte[doneCount * obsBytes] : Array.Empty<byte>();
            for (int i = 0, k = 0; i < n; i++) {
                if (!done[i]) continue;
                UpdateWaypoint(bots[i]);
                ObservationBuilder.DeadEndField = bots[i].Field;
                ObservationBuilder.Build(Main.player[bots[i].Slot], obsScratch);
                ObservationBuilder.DeadEndField = null;
                Buffer.BlockCopy(obsScratch, 0, terminalObs, k * obsBytes, obsBytes);
                k++;
            }
            for (int i = 0; i < n; i++) {
                if (!done[i]) continue;
                BotEnv b = bots[i];
                StartEpisode(b, b.Next ?? b.Current);
                b.Next = null;
            }
            SendStep(done, flags, terminalDistance, terminalObs);
            long waitStart = System.Diagnostics.Stopwatch.GetTimestamp();
            ReadCommands();
            long end = System.Diagnostics.Stopwatch.GetTimestamp();
            timeWait += end - waitStart;
            timeTotal += end - start;
        }

        private static void SendStep(bool[] done, byte[] flags, float[] terminalDistance, byte[] terminalObs = null) {
            int obsBytes = ObservationBuilder.TotalBytes;
            int o = 0;
            BitConverter.TryWriteBytes(sendBuffer.AsSpan(o, 4), Main.GameUpdateCount);
            o += 4;
            for (int i = 0; i < bots.Length; i++) {
                BotEnv b = bots[i];
                sendBuffer[o++] = flags[i];
                BitConverter.TryWriteBytes(sendBuffer.AsSpan(o, 4), RewardDistance(b));
                o += 4;
                long t0 = System.Diagnostics.Stopwatch.GetTimestamp();
                UpdateWaypoint(b);
                UpdateBlocked(b);
                ObservationBuilder.DeadEndField = b.Field;
                ObservationBuilder.Build(Main.player[b.Slot], sendBuffer.AsSpan(o, obsBytes));
                ObservationBuilder.DeadEndField = null;
                timeObservations += System.Diagnostics.Stopwatch.GetTimestamp() - t0;
                o += obsBytes;
            }
            for (int i = 0, k = 0; i < bots.Length; i++) {
                if (!done[i]) continue;
                BitConverter.TryWriteBytes(sendBuffer.AsSpan(o, 4), terminalDistance[i]);
                o += 4;
                Buffer.BlockCopy(terminalObs, k * obsBytes, sendBuffer, o, obsBytes);
                o += obsBytes;
                k++;
            }
            long sendStart = System.Diagnostics.Stopwatch.GetTimestamp();
            stream.Write(sendBuffer, 0, o);
            stream.Flush();
            timeSend += System.Diagnostics.Stopwatch.GetTimestamp() - sendStart;
        }

        private static void ReadCommands() {
            // Task mode: the controller's bridge commands (craft, inventory, ...) are answered between decisions, also
            // while the server waits for the next command (else a call made after a step would wait a whole frame, and
            // one made before the first command would never be answered).
            if (TaskMode) {
                BridgeSystem.Pump();
                while (client.Available < 1 && client.Connected) {
                    System.Threading.Thread.Sleep(1);
                    BridgeSystem.Pump();
                }
            }
            foreach (BotEnv b in bots) {
                b.Horizontal = reader.ReadByte();
                b.Vertical = reader.ReadByte();
                b.Jump = reader.ReadByte();
                bool hasNext = reader.ReadByte() != 0;
                if (Version >= 3) {
                    b.Use = reader.ReadByte() != 0;
                    byte slot = reader.ReadByte();
                    reader.ReadUInt16();  // padding
                    b.AimX = reader.ReadInt32();
                    b.AimY = reader.ReadInt32();
                    Player p = Main.player[b.Slot];
                    if (slot <= 9 && p.itemAnimation == 0) p.selectedItem = slot;  // never mid-swing (controller review L2-5)
                }
                Scenario next = ReadScenario();
                if (hasNext) b.Next = next;
            }
        }

        // ---------- watching (client) ----------

        private static int cameraBot = AutomationArgs.GetIntArg("-envcamera", 0);
        private static readonly bool[] keyWasDown = new bool[10];

        private static bool Watching => Active && !Main.dedServ && !Main.gameMenu;

        public override void PostUpdateInput() {
            if (!Watching || !Main.hasFocus || Main.drawingPlayerChat || Main.editSign || Main.editChest) return;
            for (int k = 0; k <= 9; k++) {
                bool down = Main.keyState.IsKeyDown(Microsoft.Xna.Framework.Input.Keys.D0 + k);
                if (down && !keyWasDown[k]) cameraBot = k == 0 ? -1 : Math.Min(k - 1, bots.Length - 1);
                keyWasDown[k] = down;
            }
        }

        public override void PostUpdateDusts() {
            if (!Watching) return;
            // Light the whole view so caves are visible to the viewer. Display only: the bots' observation computes
            // its own visibility and never reads the game's lighting.
            Vector2 view = new Vector2(Main.screenWidth, Main.screenHeight) / Main.GameViewMatrix.Zoom;
            Vector2 center = Main.screenPosition + new Vector2(Main.screenWidth, Main.screenHeight) / 2f;
            for (float x = center.X - view.X / 2 - 96; x <= center.X + view.X / 2 + 96; x += 40) {
                for (float y = center.Y - view.Y / 2 - 96; y <= center.Y + view.Y / 2 + 96; y += 40) Lighting.AddLight(new Vector2(x, y), 1f, 1f, 1f);
            }
            if (Main.GameUpdateCount % 3 != 0) return;
            foreach (BotEnv b in bots) {
                var op = Main.player[b.Slot].GetModPlayer<ObservationPlayer>();
                if (op.Target is Vector2 t && b.Current != null && b.Current.TargetX >= 0) Marker(t, Terraria.ID.DustID.GemTopaz, 1.4f);
                if (op.Waypoint is Vector2 w) Marker(w, Terraria.ID.DustID.GemSapphire, 1.0f);
                if (op.NearWaypoint is Vector2 nw) Marker(nw, Terraria.ID.DustID.GemEmerald, 0.8f);
            }
        }

        private static void Marker(Vector2 at, int type, float scale) {
            Dust d = Dust.NewDustPerfect(at, type, Vector2.Zero, 0, default, scale);
            d.noGravity = true;
        }

        public override void ModifyScreenPosition() {
            if (!Watching || cameraBot < 0 || cameraBot >= bots.Length) return;
            Player p = Main.player[bots[cameraBot].Slot];
            Main.screenPosition = p.Center - new Vector2(Main.screenWidth, Main.screenHeight) / 2f;
        }

        public override void PostDrawInterface(Microsoft.Xna.Framework.Graphics.SpriteBatch spriteBatch) {
            if (!Watching) return;
            int wins = 0, deaths = 0, timeouts = 0;
            foreach (BotEnv b in bots) {
                wins += b.Wins;
                deaths += b.Deaths;
                timeouts += b.Timeouts;
            }
            int total = wins + deaths + timeouts;
            var lines = new List<string> {
                $"Navigate: {bots.Length} bots   |   reached {wins}, died {deaths}, timed out {timeouts}" + (total > 0 ? $"  ({100 * wins / total}% success)" : ""),
                "Keys 1-9: follow a bot   0: your own player   (yellow = target, blue = route waypoint)",
            };
            if (cameraBot >= 0 && cameraBot < bots.Length) {
                BotEnv b = bots[cameraBot];
                string limit = b.Current.MaxSteps > 100000 ? "" : $"/{b.Current.MaxSteps}";
                lines.Add($"Watching bot {cameraBot + 1}: decision {b.Steps}{limit}, {PathDistance(b):0} tiles of route left"
                          + (b.LastResult.Length > 0 ? $"   |   last episode: {b.LastResult}" : ""));
            }
            float y = 110;
            foreach (string line in lines) {
                Utils.DrawBorderString(spriteBatch, line, new Vector2(Main.screenWidth / 2f, y), Color.White, 0.9f, 0.5f);
                y += 24;
            }
        }
    }
}
