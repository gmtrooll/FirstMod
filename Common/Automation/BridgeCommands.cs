using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using FirstMod_Sp.Common.Systems;
using Microsoft.Xna.Framework;
using Newtonsoft.Json.Linq;
using ReLogic.Reflection;
using Terraria;
using Terraria.DataStructures;
using Terraria.ID;
using Terraria.ModLoader;

namespace FirstMod_Sp.Common.Automation
{
    /// <summary>
    /// Bridge commands. All run on the game thread. Positions in arguments and results are in tiles
    /// (world pixels / 16) unless a name says otherwise. A command targets one player with "bot" (index into the
    /// active bot list) or "player" (raw player slot); without either it targets the local player, or bot 0 on a
    /// server.
    /// </summary>
    public static class BridgeCommands
    {
        private static readonly Dictionary<string, Action<BridgeRequest>> Handlers = new Dictionary<string, Action<BridgeRequest>> {
            ["ping"] = r => r.Reply(new { pong = true, tick = BridgeSystem.Tick }),
            ["commands"] = r => r.Reply(Handlers.Keys.OrderBy(k => k).ToList()),
            ["status"] = r => r.Reply(Status()),
            ["errors"] = r => {
                r.Reply(new { count = BridgeSystem.ErrorCount, recent = BridgeSystem.RecentErrors.ToList() });
                if (r.Args.Value<bool?>("clear") == true) {
                    BridgeSystem.RecentErrors.Clear();
                    BridgeSystem.ErrorCount = 0;
                }
            },
            ["execute"] = ExecuteCode,
            ["pause"] = r => {
                BridgeSystem.Paused = true;
                r.Reply(new { paused = true, tick = BridgeSystem.Tick });
            },
            ["resume"] = r => {
                BridgeSystem.Paused = false;
                BridgeSystem.StepsLeft = 0;
                r.Reply(new { paused = false, tick = BridgeSystem.Tick });
            },
            ["speed"] = r => {
                BridgeSystem.Speed = Math.Clamp(Int(r, "ticks_per_frame", 1), 1, BridgeSystem.MaxTicksPerFrame);
                r.Reply(new { ticks_per_frame = BridgeSystem.Speed });
            },
            ["step"] = Step,
            ["wait_until"] = WaitUntil,
            ["spawn_bots"] = r => {
                Vector2? at = r.Args["x"] != null ? new Vector2(Float(r, "x", 0), Float(r, "y", 0)) : null;
                r.Reply(new { bots = SpawnBots(Int(r, "count", 1), at, Float(r, "spread", 2)) });
            },
            ["despawn_bots"] = r => {
                int count = BotManagerSystem.ActiveBots.Count;
                BotManagerSystem.RemoveAllBots();
                r.Reply(new { removed = count });
            },
            ["input"] = Input,
            ["state"] = r => r.Reply(r.Args.Value<bool?>("all") == true
                ? new { local = Main.dedServ ? null : PlayerInfo(Main.LocalPlayer), bots = BotManagerSystem.ActiveBots.Select(i => PlayerInfo(Main.player[i])).ToList() }
                : PlayerInfo(Target(r))),
            ["tiles"] = Tiles,
            ["entities"] = Entities,
            ["teleport"] = r => {
                Player player = Target(r);
                player.Center = new Vector2(Float(r, "x", 0) * 16f + 8f, Float(r, "y", 0) * 16f + 8f);
                player.velocity = Vector2.Zero;
                player.fallStart = player.fallStart2 = (int)(player.position.Y / 16f);
                r.Reply(PlayerInfo(player));
            },
            ["give"] = Give,
            ["recipes"] = Recipes,
            ["inventory"] = Inventory,
            ["select"] = Select,
            ["craft"] = Craft,
            ["landmarks"] = Landmarks,
            ["tile"] = r => {  // one tile's block (the macros' checks: a trunk felled, a station placed)
                int x = Int(r, "x", 0), y = Int(r, "y", 0);
                if (!WorldGen.InWorld(x, y)) { r.Fail("outside the world"); return; }
                Tile t = Main.tile[x, y];
                r.Reply(new { x, y, has = t.HasTile, type = t.HasTile ? t.TileType : -1, liquid = t.LiquidAmount,
                    solid = t.HasTile && !t.IsActuated && Main.tileSolid[t.TileType] && !Main.tileSolidTop[t.TileType],  // ground a station stands on
                    cut = t.HasTile && Main.tileCut[t.TileType] });  // plants a placed station replaces
            },
            ["spawn_npc"] = SpawnNpc,
            ["set_time"] = r => {
                if (r.Args["time"] != null) Main.time = r.Args.Value<double>("time");
                if (r.Args["day"] != null) Main.dayTime = r.Args.Value<bool>("day");
                r.Reply(new { time = Main.time, day = Main.dayTime });
            },
            ["screenshot"] = r => {
                if (Main.dedServ) {
                    r.Fail("a server draws nothing; use tiles or entities");
                    return;
                }
                ScreenCapture.Request(r);
            },
            ["quit"] = r => {
                BridgeSystem.RequestQuit(r.Args.Value<bool?>("save") ?? false);
                r.Reply(new { quitting = true });
            },
        };

        /// <summary>Add a command from another system (e.g. the benchmark).</summary>
        public static void Register(string name, Action<BridgeRequest> handler) {
            Handlers[name] = handler;
        }

        public static void Dispatch(BridgeRequest request) {
            if (!Handlers.TryGetValue(request.Cmd, out Action<BridgeRequest> handler)) {
                request.Fail($"unknown command '{request.Cmd}'; known: {string.Join(", ", Handlers.Keys.OrderBy(k => k))}");
                return;
            }
            try {
                handler(request);
            }
            catch (Exception e) {
                request.Fail(Describe(e));
            }
        }

        public static string Describe(Exception e) {
            while (e.InnerException != null) e = e.InnerException;
            return $"{e.GetType().Name}: {e.Message}\n{e.StackTrace}";
        }

        // ---------- arguments ----------

        private static int Int(BridgeRequest r, string key, int fallback) => r.Args.Value<int?>(key) ?? fallback;

        private static float Float(BridgeRequest r, string key, float fallback) => r.Args.Value<float?>(key) ?? fallback;

        private static Player Target(BridgeRequest r) {
            if (r.Args["bot"] != null) {
                int n = Int(r, "bot", 0);
                if (n < 0 || n >= BotManagerSystem.ActiveBots.Count) throw new ArgumentException($"no bot {n}; there are {BotManagerSystem.ActiveBots.Count}");
                return Main.player[BotManagerSystem.ActiveBots[n]];
            }
            if (r.Args["player"] != null) return Main.player[Int(r, "player", 0)];
            if (!Main.dedServ) return Main.LocalPlayer;
            if (BotManagerSystem.ActiveBots.Count > 0) return Main.player[BotManagerSystem.ActiveBots[0]];
            throw new ArgumentException("no target: a server has no local player and there are no bots");
        }

        // ---------- commands ----------

        private static object Status() {
            return new {
                side = Main.dedServ ? "server" : "client",
                in_world = !Main.gameMenu,
                world = Main.gameMenu ? null : Main.worldName,
                world_tiles = new { w = Main.maxTilesX, h = Main.maxTilesY },
                spawn = new { x = Main.spawnTileX, y = Main.spawnTileY },
                tick = BridgeSystem.Tick,
                paused = BridgeSystem.Paused,
                ticks_per_frame = BridgeSystem.Speed,
                steps_left = BridgeSystem.StepsLeft,
                errors = BridgeSystem.ErrorCount,
                bots = BotManagerSystem.ActiveBots.Count,
                players = Enumerable.Range(0, Main.maxPlayers).Count(i => Main.player[i].active && !BotManagerSystem.IsBot[i]),
                time = Main.time,
                day = Main.dayTime,
                status_text = Main.statusText,
                fps = Main.frameRate,
                mod_version = ModContent.GetInstance<global::FirstMod_Sp.FirstMod_Sp>().Version.ToString(),
            };
        }

        private static void ExecuteCode(BridgeRequest r) {
            string code = r.Args.Value<string>("code");
            if (string.IsNullOrWhiteSpace(code)) {
                r.Fail("missing 'code'");
                return;
            }
            CSharpRunner.Compiled compiled = CSharpRunner.CompileBody(code, out string errors);
            if (compiled == null) {
                r.Fail("compile error:\n" + errors);
                return;
            }
            SnippetBase snippet = compiled.NewInstance();
            var watch = Stopwatch.StartNew();
            object result;
            try {
                result = snippet.Run();
            }
            catch (Exception e) {
                string output = snippet.Output.Count > 0 ? "\noutput before the error:\n" + string.Join("\n", snippet.Output) : "";
                r.Fail("runtime error: " + Describe(e) + output);
                return;
            }
            r.Reply(new {
                result = JsonOut.ToToken(result),
                output = snippet.Output,
                compile_ms = Math.Round(compiled.CompileMs, 1),
                run_ms = Math.Round(watch.Elapsed.TotalMilliseconds, 2),
            });
        }

        private static void Step(BridgeRequest r) {
            int ticks = Math.Max(1, Int(r, "ticks", 1));
            long target = BridgeSystem.Tick + ticks;
            if (BridgeSystem.Paused) BridgeSystem.StepsLeft += ticks;
            int timeoutMs = Int(r, "timeout_ms", 60000);
            BridgeSystem.AddWaiter(new BridgeSystem.Waiter {
                Request = r,
                Done = () => BridgeSystem.Tick >= target,
                Result = () => new { tick = BridgeSystem.Tick },
                DeadlineUtc = DateTime.UtcNow.AddMilliseconds(timeoutMs),
                OnTimeout = () => throw new TimeoutException($"{target - BridgeSystem.Tick} of {ticks} ticks still to run after {timeoutMs} ms (in a world? paused?)"),
            });
        }

        private static void WaitUntil(BridgeRequest r) {
            string condition = r.Args.Value<string>("condition");
            CSharpRunner.Compiled compiled = CSharpRunner.CompileCondition(condition ?? "", out string errors);
            if (compiled == null) {
                r.Fail("compile error:\n" + errors);
                return;
            }
            SnippetBase snippet = compiled.NewInstance();
            long start = BridgeSystem.Tick;
            int timeoutTicks = Int(r, "timeout_ticks", 3600);
            int timeoutMs = Int(r, "timeout_ms", 60000);
            BridgeSystem.AddWaiter(new BridgeSystem.Waiter {
                Request = r,
                Done = () => (bool)snippet.Run(),
                Result = () => new { met = true, tick = BridgeSystem.Tick, waited_ticks = BridgeSystem.Tick - start },
                OnTimeout = () => new { met = false, tick = BridgeSystem.Tick, waited_ticks = BridgeSystem.Tick - start },
                DeadlineTick = start + timeoutTicks,
                DeadlineUtc = DateTime.UtcNow.AddMilliseconds(timeoutMs),
            });
        }

        /// <summary>Spawn bots spread out horizontally from a tile position (default: just above the world spawn).</summary>
        public static List<int> SpawnBots(int count, Vector2? atTiles, float spreadTiles) {
            Vector2 origin = atTiles ?? new Vector2(Main.spawnTileX, Main.spawnTileY - 3);
            var spawned = new List<int>();
            for (int i = 0; i < count; i++) {
                Vector2 tile = origin + new Vector2((i - (count - 1) / 2f) * spreadTiles, 0f);
                int slot = BotManagerSystem.SpawnBot(tile * 16f);
                if (slot < 0) break;
                spawned.Add(slot);
            }
            return spawned;
        }

        private static void Input(BridgeRequest r) {
            Player player = Target(r);
            if (r.Args.Value<bool?>("release") == true) {
                InputHolds.ByPlayer.Remove(player.whoAmI);
                r.Reply(new { player = player.whoAmI, released = true });
                return;
            }
            int ticks = Math.Max(1, Int(r, "ticks", 1));
            var hold = new InputHolds.Hold {
                Left = r.Args.Value<bool?>("left") ?? false,
                Right = r.Args.Value<bool?>("right") ?? false,
                Up = r.Args.Value<bool?>("up") ?? false,
                Down = r.Args.Value<bool?>("down") ?? false,
                Jump = r.Args.Value<bool?>("jump") ?? false,
                Hook = r.Args.Value<bool?>("hook") ?? false,
                Use = r.Args.Value<bool?>("use") ?? false,
                TicksLeft = ticks,
            };
            if (r.Args["aim"] is JObject aim) hold.Aim = new Vector2(aim.Value<float>("x") * 16f + 8f, aim.Value<float>("y") * 16f + 8f);
            InputHolds.ByPlayer[player.whoAmI] = hold;

            if (r.Args.Value<bool?>("wait") != true) {
                r.Reply(new { player = player.whoAmI, ticks });
                return;
            }
            long target = BridgeSystem.Tick + ticks;
            if (BridgeSystem.Paused) BridgeSystem.StepsLeft += ticks;
            BridgeSystem.AddWaiter(new BridgeSystem.Waiter {
                Request = r,
                Done = () => BridgeSystem.Tick >= target,
                Result = () => PlayerInfo(player),
                DeadlineUtc = DateTime.UtcNow.AddMilliseconds(Int(r, "timeout_ms", 60000)),
                OnTimeout = () => throw new TimeoutException("input ticks did not run in time (in a world? paused?)"),
            });
        }

        private static object PlayerInfo(Player p) {
            return new {
                player = p.whoAmI,
                name = p.name,
                bot = BotManagerSystem.IsBot[p.whoAmI],
                active = p.active,
                dead = p.dead,
                x = Math.Round(p.Center.X / 16f, 2),
                y = Math.Round(p.Center.Y / 16f, 2),
                vx = Math.Round(p.velocity.X, 3),
                vy = Math.Round(p.velocity.Y, 3),
                on_ground = p.velocity.Y == 0f,
                life = p.statLife,
                life_max = p.statLifeMax2,
                wet = p.wet,
                lava = p.lavaWet,
                selected = p.inventory[p.selectedItem].IsAir ? null : p.inventory[p.selectedItem].Name,
                hotbar = Enumerable.Range(0, 10).Where(i => !p.inventory[i].IsAir)
                    .Select(i => new { slot = i, item = p.inventory[i].Name, stack = p.inventory[i].stack }).ToList(),
            };
        }

        /// <summary>
        /// A tile region as text, one string per row. Legend: ' ' outside the world, '.' air, '#' solid,
        /// '=' platform, 'T' tree, '+' other non-solid tile, '~' water, '%' lava, 'h' honey, 's' shimmer;
        /// drawn over the tiles: 'P' local player, 'B' bot, 'p' other player, 'E' hostile NPC, 'N' friendly NPC, '*' item.
        /// </summary>
        private static void Tiles(BridgeRequest r) {
            int w = Math.Clamp(Int(r, "w", 80), 1, 400);
            int h = Math.Clamp(Int(r, "h", 45), 1, 400);
            int x0, y0;
            if (r.Args["x"] != null) {
                x0 = Int(r, "x", 0);
                y0 = Int(r, "y", 0);
            }
            else {
                Player center = Target(r);
                x0 = (int)(center.Center.X / 16f) - w / 2;
                y0 = (int)(center.Center.Y / 16f) - h / 2;
            }

            var grid = new char[h][];
            for (int row = 0; row < h; row++) {
                grid[row] = new char[w];
                for (int col = 0; col < w; col++) grid[row][col] = TileChar(x0 + col, y0 + row);
            }

            void Mark(Vector2 worldPos, char c) {
                int col = (int)(worldPos.X / 16f) - x0, row = (int)(worldPos.Y / 16f) - y0;
                if (row >= 0 && row < h && col >= 0 && col < w) grid[row][col] = c;
            }
            foreach (Item item in Main.item) if (item.active) Mark(item.Center, '*');
            foreach (NPC npc in Main.npc) if (npc.active) Mark(npc.Center, npc.friendly || npc.townNPC ? 'N' : 'E');
            for (int i = 0; i < Main.maxPlayers; i++) {
                Player p = Main.player[i];
                if (!p.active || p.dead) continue;
                Mark(p.Center, BotManagerSystem.IsBot[i] ? 'B' : (!Main.dedServ && i == Main.myPlayer ? 'P' : 'p'));
            }

            r.Reply(new {
                x0, y0, w, h,
                rows = grid.Select(row => new string(row)).ToList(),
                legend = "' ' outside, '.' air, '#' solid, '=' platform, 'T' tree, '+' non-solid tile, '~' water, '%' lava, 'h' honey, 's' shimmer, 'P' you, 'B' bot, 'p' player, 'E' hostile, 'N' friendly, '*' item",
            });
        }

        private static char TileChar(int x, int y) {
            if (!WorldGen.InWorld(x, y)) return ' ';
            Tile tile = Main.tile[x, y];
            if (tile.HasTile && !tile.IsActuated) {
                ushort type = tile.TileType;
                if (Main.tileSolidTop[type]) return '=';
                if (Main.tileSolid[type]) return '#';
                if (type == TileID.Trees || type == TileID.PalmTree) return 'T';
                if (tile.LiquidAmount == 0) return '+';
            }
            if (tile.LiquidAmount > 0) {
                return tile.LiquidType switch {
                    LiquidID.Lava => '%',
                    LiquidID.Honey => 'h',
                    LiquidID.Shimmer => 's',
                    _ => '~',
                };
            }
            return '.';
        }

        private static void Entities(BridgeRequest r) {
            Vector2 center = r.Args["x"] != null ? new Vector2(Float(r, "x", 0), Float(r, "y", 0)) * 16f : Target(r).Center;
            float radius = Float(r, "radius", 50) * 16f;
            bool Near(Entity e) => e.active && Vector2.Distance(e.Center, center) <= radius;
            r.Reply(new {
                npcs = Main.npc.Where(Near).Take(100).Select(n => new {
                    index = n.whoAmI, type = n.type, name = n.FullName, x = Math.Round(n.Center.X / 16f, 1), y = Math.Round(n.Center.Y / 16f, 1),
                    life = n.life, life_max = n.lifeMax, hostile = !n.friendly && !n.townNPC, boss = n.boss, damage = n.damage,
                }).ToList(),
                items = Main.item.Where(Near).Take(100).Select(i => new {
                    index = i.whoAmI, name = i.Name, stack = i.stack, x = Math.Round(i.Center.X / 16f, 1), y = Math.Round(i.Center.Y / 16f, 1),
                }).ToList(),
                projectiles = Main.projectile.Where(Near).Take(100).Select(p => new {
                    index = p.whoAmI, type = p.type, name = p.Name, x = Math.Round(p.Center.X / 16f, 1), y = Math.Round(p.Center.Y / 16f, 1),
                    hostile = p.hostile, owner = p.owner,
                }).ToList(),
            });
        }

        private static int ResolveId(JToken token, IdDictionary search, string kind) {
            if (token == null) throw new ArgumentException($"missing {kind}");
            if (token.Type == JTokenType.Integer) return (int)token;
            string name = (string)token;
            if (search.TryGetId(name, out int id)) return id;
            throw new ArgumentException($"unknown {kind} '{name}' (use the {kind}ID name, e.g. IronPickaxe, or a numeric id)");
        }

        private static void Give(BridgeRequest r) {
            Player player = Target(r);
            int type = ResolveId(r.Args["item"], ItemID.Search, "Item");
            for (int slot = 0; slot < 50; slot++) {
                if (!player.inventory[slot].IsAir) continue;
                Item item = player.inventory[slot];
                item.SetDefaults(type);
                item.stack = Math.Clamp(Int(r, "stack", 1), 1, item.maxStack);
                r.Reply(new { player = player.whoAmI, slot, item = item.Name, stack = item.stack });
                return;
            }
            r.Fail("inventory is full");
        }

        // ---------- controller commands (docs/Controller Plan.md; facts: docs/Controller Facts.md) ----------

        /// <summary>The recipe table (the planner's graph): result, ingredients (with the recipe groups that also accept
        /// other items, e.g. any wood), stations. Optional `item`: only recipes making it.</summary>
        private static void Recipes(BridgeRequest r) {
            // paged: JsonOut caps a list at 2,000 items (the game has ~2,900 recipes); `offset` is a recipe index, the reply
            // says where the next page starts (null at the end)
            int only = r.Args["item"] != null ? ResolveId(r.Args["item"], ItemID.Search, "Item") : -1;
            int offset = Math.Max(0, Int(r, "offset", 0)), limit = Math.Clamp(Int(r, "limit", 1000), 1, 1500);
            var list = new List<object>();
            int i;
            for (i = offset; i < Recipe.numRecipes && list.Count < limit; i++) {
                Recipe recipe = Main.recipe[i];
                if (recipe.createItem.type == ItemID.None || recipe.Disabled || (only >= 0 && recipe.createItem.type != only)) continue;
                list.Add(new {
                    index = i, item = recipe.createItem.type, name = recipe.createItem.Name, stack = recipe.createItem.stack,
                    ingredients = recipe.requiredItem.Select(x => new { item = x.type, name = x.Name, stack = x.stack }).ToList(),
                    groups = recipe.acceptedGroups.ToList(),
                    tiles = recipe.requiredTile.ToList(),
                });
            }
            var groups = RecipeGroup.recipeGroups.ToDictionary(g => g.Key.ToString(), g => new { name = g.Value.GetText(), items = g.Value.ValidItems.ToList() });
            r.Reply(new { count = list.Count, total = Recipe.numRecipes, next = i < Recipe.numRecipes ? i : (int?)null, recipes = list, groups });
        }

        /// <summary>Every non-empty inventory slot (0-57: hotbar, main, coins, ammo) and the selected slot.</summary>
        private static void Inventory(BridgeRequest r) {
            Player player = Target(r);
            var slots = new List<object>();
            for (int slot = 0; slot < 58; slot++) {
                Item item = player.inventory[slot];
                if (!item.IsAir) slots.Add(new { slot, item = item.type, name = item.Name, stack = item.stack });
            }
            r.Reply(new { player = player.whoAmI, selected = player.selectedItem, slots });
        }

        /// <summary>Selects a hotbar slot (0-9); refused while the current item is being used (a swing would change items).</summary>
        private static void Select(BridgeRequest r) {
            Player player = Target(r);
            int slot = Int(r, "slot", -1);
            if (slot < 0 || slot > 9) { r.Fail("slot must be 0-9 (the hotbar)"); return; }
            if (player.itemAnimation > 0) { r.Fail("the current item is in use"); return; }
            player.selectedItem = slot;
            r.Reply(new { player = player.whoAmI, selected = slot, item = player.inventory[slot].Name });
        }

        /// <summary>Crafts one recipe for the target as the game's crafting menu would: an abstract action under the game's
        /// own checks. With the target as the local player, AdjTiles() (the stations within reach; refreshed by the game only
        /// with the inventory open, Player.cs:24317) and Recipe.FindRecipes (stations, conditions, ingredients incl. recipe
        /// groups); then Recipe.Create() (consumes from the local player's inventory, Recipe.cs:245) and the result into the
        /// target's inventory (GetItem). `item`: the result to make (the first available recipe for it), or `index`.</summary>
        private static void Craft(BridgeRequest r) {
            Player player = Target(r);
            int want = r.Args["item"] != null ? ResolveId(r.Args["item"], ItemID.Search, "Item") : -1;
            int index = Int(r, "index", -1);
            int me = Main.myPlayer;
            Item guide = Main.guideItem;
            try {
                Main.myPlayer = player.whoAmI;
                Main.guideItem = new Item();  // FindRecipes lists the guide's recipes instead when it holds an item
                player.AdjTiles();
                Recipe.FindRecipes();
                Recipe chosen = null;
                for (int k = 0; k < Main.numAvailableRecipes; k++) {
                    Recipe recipe = Main.recipe[Main.availableRecipe[k]];
                    if ((index >= 0 && Main.availableRecipe[k] == index) || (index < 0 && recipe.createItem.type == want)) {
                        chosen = recipe;
                        break;
                    }
                }
                if (chosen == null) {
                    var stations = new List<int>();
                    for (int t = 0; t < player.adjTile.Length; t++) if (player.adjTile[t]) stations.Add(t);
                    r.Fail($"not craftable now (missing ingredient or station); stations in reach: [{string.Join(",", stations)}]");
                    return;
                }
                Item result = chosen.createItem.Clone();
                chosen.Create();
                Item left = player.GetItem(player.whoAmI, result, GetItemSettings.InventoryEntityToPlayerInventorySettings);
                if (!left.IsAir)  // no room: dropped at the player, as the game does when the cursor cannot hold it
                    player.QuickSpawnItem(new EntitySource_DebugCommand("craft"), left.type, left.stack);
                r.Reply(new { player = player.whoAmI, crafted = result.Name, item = result.type, stack = result.stack, dropped = left.IsAir ? 0 : left.stack });
            }
            finally {
                Main.myPlayer = me;
                Main.guideItem = guide;
            }
        }

        /// <summary>World memory v0 (docs/Controller Plan.md): the nearest known sources of a kind, by straight-line distance
        /// (Navigate finds the route). Known = in the bot's seen tiles (SeenBits, kept for the whole task in task mode with
        /// -envhonest); without them, the tiles within the bot's view (ObservationConfig.ViewW x ViewH), labelled in the
        /// reply. Kinds: tree (the lowest trunk tile of a forest tree: Trees on grass, plain Wood), stone, copper_ore,
        /// tin_ore (exposed: next to a non-solid tile), work_bench, furnace (placed stations).</summary>
        private static void Landmarks(BridgeRequest r) {
            Player player = Target(r);
            string kind = r.Args.Value<string>("kind") ?? "tree";
            int n = Int(r, "n", 5), radius = Int(r, "radius", 150);
            ulong[] seen = player.GetModPlayer<Observation.ObservationPlayer>().SeenBits;
            int cx = (int)(player.Center.X / 16f), cy = (int)(player.Center.Y / 16f);
            int rx = seen != null ? radius : Observation.ObservationConfig.ViewW / 2, ry = seen != null ? radius : Observation.ObservationConfig.ViewH / 2;
            bool Solid(int x, int y) => WorldGen.InWorld(x, y) && Main.tile[x, y].HasTile && Main.tileSolid[Main.tile[x, y].TileType] && !Main.tileSolidTop[Main.tile[x, y].TileType];
            bool Exposed(int x, int y) => !Solid(x - 1, y) || !Solid(x + 1, y) || !Solid(x, y - 1) || !Solid(x, y + 1);
            bool Is(int x, int y, int type) => WorldGen.InWorld(x, y) && Main.tile[x, y].HasTile && Main.tile[x, y].TileType == type;
            var found = new List<(int x, int y, double d)>();
            for (int x = cx - rx; x <= cx + rx; x++) {
                for (int y = cy - ry; y <= cy + ry; y++) {
                    if (!WorldGen.InWorld(x, y, 2)) continue;
                    if (seen != null && !Observation.ObservationBuilder.Seen(seen, x, y)) continue;
                    bool hit = kind switch {
                        "tree" => Is(x, y, TileID.Trees) && Is(x, y + 1, TileID.Grass) && !Is(x, y + 1, TileID.Trees),
                        "stone" => Is(x, y, TileID.Stone) && Exposed(x, y),
                        "copper_ore" => Is(x, y, TileID.Copper) && Exposed(x, y),
                        "tin_ore" => Is(x, y, TileID.Tin) && Exposed(x, y),
                        "work_bench" => Is(x, y, TileID.WorkBenches),
                        "furnace" => Is(x, y, TileID.Furnaces),
                        _ => throw new ArgumentException($"unknown kind '{kind}' (tree, stone, copper_ore, tin_ore, work_bench, furnace)"),
                    };
                    if (hit) found.Add((x, y, Math.Sqrt((x - cx) * (x - cx) + (y - cy) * (y - cy))));
                }
            }
            r.Reply(new {
                player = player.whoAmI, kind, known = seen != null ? "seen tiles" : "the current view only (no seen tiles: -envhonest off)",
                count = found.Count,
                nearest = found.OrderBy(f => f.d).Take(n).Select(f => new { x = f.x, y = f.y, distance = Math.Round(f.d, 1) }).ToList(),
            });
        }

        private static void SpawnNpc(BridgeRequest r) {
            int type = ResolveId(r.Args["npc"], NPCID.Search, "NPC");
            Vector2 at = r.Args["x"] != null ? new Vector2(Float(r, "x", 0), Float(r, "y", 0)) * 16f : Target(r).Center + new Vector2(10 * 16f, 0f);
            int index = NPC.NewNPC(new EntitySource_DebugCommand("automation"), (int)at.X, (int)at.Y, type);
            NPC npc = Main.npc[index];
            r.Reply(new { index, name = npc.FullName, x = Math.Round(npc.Center.X / 16f, 1), y = Math.Round(npc.Center.Y / 16f, 1) });
        }
    }
}
