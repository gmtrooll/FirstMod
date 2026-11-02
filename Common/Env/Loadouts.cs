using System;
using System.Collections.Generic;
using System.IO;
using Newtonsoft.Json.Linq;
using Terraria;
using Terraria.ID;

namespace FirstMod_Sp.Common.Env
{
    /// <summary>
    /// Equipment per loadout code (the scenario's 6th int). Built in: 0 = nothing, 1 = Tsunami in a Bottle. With
    /// -envloadouts FILE (Training/loadouts.json, written by navigate.gear_measure) the table is read from the file:
    ///   [{ "code": 2, "name": "cloud", "items": ["CloudinaBottle"], "jump_tiles": 9, "features": [ ... ] }, ...]
    /// Items are ItemID names (ItemID.Search), worn in accessory slots 3-7. jump_tiles is the planner's jump height for
    /// the loadout (measured total apex, rounded down); air_gap_tiles and safe_fall_tiles (optional: 5 and 25, the
    /// planner's old constants) are its sideways reach through air and longest safe fall, used with -plannergear.
    /// features are the measured abilities the observation shows with -obs gear=1 (the first 4) or gear=2 (all 6,
    /// ObservationBuilder.GearNames): describing gear by what it does, not by item id, so an item never seen in
    /// training is a new combination of known numbers.
    /// </summary>
    public static class Loadouts
    {
        public const int FirstSlot = 3, Slots = 5, FeatureCount = 6;

        public sealed class Entry
        {
            public int Code, JumpTiles, AirGapTiles = NavigateEnv.MaxAirGapTiles, SafeFallTiles = NavigateEnv.MaxSafeFallTiles;
            /// <summary>Climbing gear: 0 none, 1 one item (wall slide), 2 two items or Tiger Climbing Gear (cling).</summary>
            public int Climb;
            /// <summary>Rising flight: height above the ground from which the full air gap applies (0 = none; -plannerlift).</summary>
            public int LiftTiles;
            /// <summary>Grappling hook item (miscEquips[4]; ItemID.None = no hook: the hook action does nothing), its range
            /// in tiles (centre to hook, Projectile.AI_007: 300 px for the Grappling Hook) and pull speed (px per tick).</summary>
            public int HookItem;
            public float HookRangeTiles, HookPull;
            /// <summary>Swimming (Flipper, diving gear, Neptune's Shell): the planner's jump height out of a liquid (0 = no
            /// swimming; measured by navigate.water_measure). Water walking: 0 none, 1 water and honey, 2 also lava.</summary>
            public int SwimJumpTiles, WaterWalk;
            /// <summary>Slow fall (Featherfall): sideways tiles per row of descent for the planner (0 = none).</summary>
            public int GlideTiles;
            public string Name;
            public int[] Items = Array.Empty<int>();
            /// <summary>Buffs (potions) the bot has for the episode (BuffID names).</summary>
            public int[] Buffs = Array.Empty<int>();
            public float[] Features = new float[FeatureCount];
        }

        private static Dictionary<int, Entry> table;
        public static readonly string FilePath = Program.LaunchParameters.TryGetValue("-envloadouts", out string lp) ? lp : null;

        private static Dictionary<int, Entry> Table {
            get {
                if (table != null) return table;
                var t = new Dictionary<int, Entry> {
                    [NavigateEnv.LoadoutNone] = new Entry { Code = 0, Name = "none", JumpTiles = 6, Features = new[] { 6.13f, 6.13f, 0f, 3f, 0f, 25f } },
                    [NavigateEnv.LoadoutTsunami] = new Entry { Code = 1, Name = "tsunami", JumpTiles = NavigateEnv.MaxJumpTiles, Items = new int[] { ItemID.TsunamiInABottle },
                        Features = new[] { 6.13f, 13.12f, 1f, 3f, 0f, 25f } },
                };
                if (FilePath != null && File.Exists(FilePath)) {
                    foreach (JObject o in JArray.Parse(File.ReadAllText(FilePath))) {
                        var e = new Entry { Code = (int)o["code"], Name = (string)o["name"], JumpTiles = (int)o["jump_tiles"] };
                        if (o["air_gap_tiles"] != null) e.AirGapTiles = (int)o["air_gap_tiles"];
                        if (o["safe_fall_tiles"] != null) e.SafeFallTiles = (int)o["safe_fall_tiles"];
                        if (o["climb"] != null) e.Climb = (int)o["climb"];
                        if (o["lift_tiles"] != null) e.LiftTiles = (int)o["lift_tiles"];
                        if (o["swim_jump_tiles"] != null) e.SwimJumpTiles = (int)o["swim_jump_tiles"];
                        if (o["water_walk"] != null) e.WaterWalk = (int)o["water_walk"];
                        if (o["glide_tiles"] != null) e.GlideTiles = (int)o["glide_tiles"];
                        var buffs = new List<int>();
                        foreach (var n in o["buffs"] ?? new JArray()) {
                            if (!BuffID.Search.TryGetId((string)n, out int id)) throw new ArgumentException($"loadout {e.Name}: unknown buff {n}");
                            buffs.Add(id);
                        }
                        e.Buffs = buffs.ToArray();
                        foreach (int id in e.Buffs) AnyBuffs.Add(id);
                        if (o["hook"] != null) {
                            if (!ItemID.Search.TryGetId((string)o["hook"], out e.HookItem)) throw new ArgumentException($"loadout {e.Name}: unknown hook {o["hook"]}");
                            e.HookRangeTiles = (float)(o["hook_range_tiles"] ?? 18.75f);
                            e.HookPull = (float)(o["hook_pull"] ?? 11f);
                        }
                        var items = new List<int>();
                        foreach (var n in o["items"] ?? new JArray()) {
                            if (!ItemID.Search.TryGetId((string)n, out int id)) throw new ArgumentException($"loadout {e.Name}: unknown item {n}");
                            items.Add(id);
                        }
                        e.Items = items.ToArray();
                        if (o["features"] is JArray f) for (int i = 0; i < FeatureCount && i < f.Count; i++) e.Features[i] = (float)f[i];
                        t[e.Code] = e;
                    }
                }
                return table = t;
            }
        }

        /// <summary>Every buff some loadout gives: cleared at the start of an episode whose loadout does not.</summary>
        private static readonly HashSet<int> AnyBuffs = new HashSet<int>();

        /// <summary>Buff time given at each episode start (an hour): bots update as the local player, so buff time runs
        /// down (Player.cs:8314), and an episode is far shorter.</summary>
        public const int BuffTicks = 60 * 60 * 60;

        public static Entry Get(int code) => Table.TryGetValue(code, out Entry e) ? e : Table[NavigateEnv.LoadoutTsunami];

        public static int JumpTiles(int code) => Get(code).JumpTiles;

        /// <summary>Wear exactly the loadout's items in accessory slots 3-7 (the rest empty) and its hook in the hook
        /// slot, and have exactly its buffs of those any loadout gives. Bots also carry a Grappling Hook in inventory[4] (BotManagerSystem); the hook action is only passed
        /// on for loadouts with a hook (NavigateEnv), so that one is never fired.</summary>
        public static void Equip(Player p, int code) {
            Entry e = Get(code);
            int[] items = e.Items;
            for (int i = 0; i < Slots; i++) {
                int want = i < items.Length ? items[i] : ItemID.None;
                if (p.armor[FirstSlot + i].type != want) p.armor[FirstSlot + i].SetDefaults(want);
            }
            if (p.miscEquips[4].type != e.HookItem) p.miscEquips[4].SetDefaults(e.HookItem);
            _ = Table;  // AnyBuffs is filled while the table loads
            foreach (int id in AnyBuffs)
                if (Array.IndexOf(e.Buffs, id) < 0) p.ClearBuff(id);
            foreach (int id in e.Buffs) p.AddBuff(id, BuffTicks, quiet: true);
        }
    }
}
