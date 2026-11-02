using System;
using System.Collections.Generic;

namespace FirstMod_Sp.Common.Systems
{
    public enum PathTile : byte { Air = 0, Platform = 1, Solid = 2 }

    /// <summary>
    /// World-anchored "how long is the walk/jump to the target" field, built once per target by a reverse
    /// cheapest-path search and then looked up per bot per decision tick. Distances are in tile-equivalents:
    /// one ordinary tile costs 1, slow cells more (see cell info), so the time limit and the progress reward follow
    /// the real time a route takes.
    ///
    /// Movement model (a cell is the tile the player's feet occupy):
    ///  - A cell is passable if it and the two cells above it are not Solid, and the same holds for the
    ///    column to its left or to its right: the player is 42 x 20 px (Player.width/height), so its
    ///    body always covers 3 rows and 2 columns. One-tile-wide shafts and notches are not passable.
    ///  - With consistentBody, a step down also needs the same side column clear in both cells (counting only
    ///    full blocks: slopes and half blocks let the body through, the bots solve such routes). Steps up are
    ///    exempt: walking into a 1-tile ledge lifts the player onto it in one tick (Collision.StepUp), which
    ///    switches sides without sweeping through the gap. Otherwise
    ///    a cell clear only on its right can connect to the cell below that is clear only on its left: that
    ///    "switches sides" through a 1-tile gap the 1.25-tile body cannot pass (a drop under an overhang,
    ///    eval_02 3869,396: 7 of navigate_v1's 37 failures, Oct 20).
    ///  - Left/right: always allowed into a passable cell (walking or air control).
    ///  - Down: allowed into any passable cell, also through platforms (holding down drops through them).
    ///  - Up: allowed into a passable cell only if it is at most maxJumpTiles above the first
    ///    supporting tile (Solid or Platform) below it in the same column. This stops the search from
    ///    finding paths straight up into the sky. Platforms can be jumped through from below.
    ///    Taking off in honey (with cell info) lowers that height: Player.HoneyCollision moves the body at a
    ///    quarter of its velocity, so a jump from a honey pool's floor lifts the feet about 3 tiles at any depth
    ///    (no swimming without flippers), and the extra jump adds less (HoneyJumpTiles; navigate.liquid_jump).
    ///    So does a honey block floor (InfoSticky, StickyJumpTiles).
    /// Optional cell info (docs/Movement Hazards.md) adds:
    ///  - costs: water 2, honey 4, cobweb 8 per cell the body is in (cobwebs cap speed and cancel jumps), 4 per cell
    ///    standing on a honey block (run speed x 0.25);
    ///  - blocked cells: the body touching a damaging tile, lava or shimmer, or within 2 tiles of a trap;
    ///  - unsafe falls: air cells more than maxSafeFallTiles above their landing are blocked, unless the fall
    ///    ends in liquid or on a tile that negates fall damage (falls over 25 tiles hurt: Player.cs:24324).
    ///
    /// This file has no Terraria dependency so the algorithm can be compiled and tested alone.
    /// </summary>
    public sealed class PathDistanceField
    {
        public const int UNREACHABLE = -1;

        // Cell info flags (per tile, from the infoAt callback).
        public const ushort InfoWater = 1, InfoHoney = 2, InfoWeb = 4, InfoHurts = 8, InfoTrap = 16, InfoSoftLanding = 32, InfoLethal = 64,
            InfoPartial = 128;  // a sloped or half block: Solid for the planner, but bodies slide along / into it
        public const ushort InfoSticky = 256;  // a honey block (Player.sticky while standing on it: jumpHeight / 10, jumpSpeed / 5)
        public const ushort InfoLava = 512;  // lava (also InfoLethal): a surface to walk on with waterWalk 2
        public const int CostWater = 2, CostHoney = 4, CostSticky = 4, CostWeb = 8, MaxCost = 8;

        /// <summary>
        /// Jump height from the floor of a honey pool `depth` cells deep, for a player whose dry jump is maxJumpTiles.
        /// Measured feet rise (navigate.liquid_jump, Oct 20): dry 6.1 one jump / 13.1 with Tsunami's extra jump;
        /// honey 3.1 one jump at every depth; with the extra jump at its best moment (--sweep) 10.1 from pools 1-3
        /// deep (it fires once the body is out), 6.1-6.5 from deeper ones (it fires inside). Water jumps go as high
        /// as dry ones or higher: not limited.
        /// </summary>
        public static int HoneyJumpTiles(int maxJumpTiles, int depth) =>
            maxJumpTiles <= 6 ? Math.Min(maxJumpTiles, 3) : depth <= 3 ? Math.Min(maxJumpTiles, 10) : 6;

        /// <summary>
        /// Jump height from a honey block floor (Player.sticky). Measured (navigate.liquid_jump --floor): 1.85 tiles
        /// for one jump; Tsunami's extra jump fires in the air at full strength, 8.8 at its best moment.
        /// </summary>
        public static int StickyJumpTiles(int maxJumpTiles) => maxJumpTiles <= 6 ? 1 : Math.Min(maxJumpTiles, 8);

        public readonly int OriginX; // world tile of field cell (0, 0)
        public readonly int OriginY;
        public readonly int Size;
        private readonly int[] _dist;
        private readonly byte[] _next; // per cell: the BFS step toward the target (0 none, 1 right, 2 left, 3 down, 4 up, 5 hook)
        private readonly Dictionary<int, int> _hookNext; // cells whose step is a hook: the cell where the pull ends

        private static readonly int[] StepX = { 0, 1, -1, 0, 0 };
        private static readonly int[] StepY = { 0, 0, 0, 1, -1 };
        public const byte StepHook = 5;

        /// <summary>The 8 hook directions of the policy's hook action (1 = right, then counter-clockwise; y down).</summary>
        public static readonly float[] HookDirX = { 1, 0.7071f, 0, -0.7071f, -1, -0.7071f, 0, 0.7071f };
        public static readonly float[] HookDirY = { 0, -0.7071f, -1, -0.7071f, 0, 0.7071f, 1, 0.7071f };
        /// <summary>Body centre above the feet cell's bottom, in tiles (42 px body / 2 + feet offset; the seeds use 1.3).</summary>
        private const float CentreAboveFeet = 1.3125f;

        private PathDistanceField(int originX, int originY, int size, int[] dist, byte[] next, Dictionary<int, int> hookNext = null)
        {
            OriginX = originX;
            OriginY = originY;
            Size = size;
            _dist = dist;
            _next = next;
            _hookNext = hookNext;
        }

        /// <summary>Whether the world tile lies inside the field (outside it, GetDistance says UNREACHABLE without knowing).</summary>
        public bool Contains(int worldTileX, int worldTileY) =>
            worldTileX >= OriginX && worldTileY >= OriginY && worldTileX < OriginX + Size && worldTileY < OriginY + Size;

        /// <summary>Path distance in tiles from a feet cell, or UNREACHABLE / outside the field.</summary>
        public int GetDistance(int worldTileX, int worldTileY)
        {
            int x = worldTileX - OriginX;
            int y = worldTileY - OriginY;
            if (x < 0 || y < 0 || x >= Size || y >= Size) return UNREACHABLE;
            return _dist[y * Size + x];
        }

        /// <summary>The cell <paramref name="steps"/> moves further along the planned path from a feet cell (or the
        /// end of the path, if nearer). When the feet cell is off the field (e.g. mid-jump), starts from the nearest
        /// reachable cell within 2 columns and 4 rows. Returns false if there is none.</summary>
        public bool Waypoint(int worldTileX, int worldTileY, int steps, out int waypointX, out int waypointY)
        {
            waypointX = waypointY = 0;
            int bx = worldTileX - OriginX, by = worldTileY - OriginY;
            int start = -1, best = int.MaxValue;
            for (int r = 0; r <= 4 && start < 0; r++)
            {
                for (int y = by - r; y <= by + r; y++)
                {
                    for (int x = bx - Math.Min(r, 2); x <= bx + Math.Min(r, 2); x++)
                    {
                        if (x < 0 || y < 0 || x >= Size || y >= Size) continue;
                        int d = _dist[y * Size + x];
                        if (d != UNREACHABLE && d < best) { best = d; start = y * Size + x; }
                    }
                }
            }
            if (start < 0) return false;
            int cell = start;
            for (int i = 0; i < steps && _next[cell] != 0; i++)
            {
                if (_next[cell] == StepHook)
                {
                    int end = _hookNext[cell];
                    i += Math.Max(0, _dist[cell] - _dist[end] - 1);  // a pull counts as the tiles it covers
                    cell = end;
                }
                else cell += StepY[_next[cell]] * Size + StepX[_next[cell]];
            }
            waypointX = OriginX + cell % Size;
            waypointY = OriginY + cell / Size;
            return true;
        }

        /// <param name="tileAt">Classifies world tile (x, y); called once per field cell.</param>
        /// <param name="targetTileX">Target position in tiles (fractional).</param>
        /// <param name="radius">Field covers target +/- radius tiles.</param>
        /// <param name="goalRadiusTiles">Feet cells whose body centre is within this many tiles of
        /// the target are goals (distance 0).</param>
        /// <param name="maxAirGapTiles">Sideways moves through air are allowed only within this many tiles (in the
        /// same row) of a cell the player could jump from (height above ground at most maxJumpTiles). Without the
        /// limit the model let the player walk across the open sky, so far targets looked reachable that are not.
        /// int.MaxValue keeps the old behaviour.</param>
        /// <param name="infoAt">Optional cell info flags of world tile (x, y) (Info* constants); null = none.</param>
        /// <param name="maxSafeFallTiles">Longest allowed hard fall; int.MaxValue = no limit.</param>
        /// <param name="consistentBody">Vertical steps need a common clear side column (see the class notes).</param>
        /// <param name="safeGround">Only a cell the body may be in (not blocked: no spikes, lava or trap) counts as ground
        /// to jump from. Without it the cells above a spike pit or a lava pool are "within jump height" of the hazard's
        /// floor, so the planner crosses such pits of any width through the air (Oct 27). And a cell high above its
        /// landing blocks only the step down out of it, not the cell: routes may pass over a deep gap (within the air
        /// gap) but not fall into it.</param>
        /// <param name="strictGap">The air gap is counted from cells the player can stay in (standing on solid ground or
        /// a platform, or in liquid or a cobweb), not from every cell within jump height of the ground below. Without it,
        /// over uneven low ground every cell up to the jump height counts, so a route could travel sideways through the
        /// air at that height for any distance, from bump to bump (Oct 29: 81 of navigate_v5's 131 failed no-gear
        /// routes end below such a route).</param>
        /// <param name="wallClimb">Climbing gear (Climbing Claws, Shoe Spikes, Tiger Climbing Gear): a cell beside a wall
        /// that is solid at the feet and the row below counts as ground to jump from, and a fall along such cells is
        /// counted from the last of them (Player.WallslideMovement: the slide resets fallStart; a jump while sliding
        /// is a full jump). Measured by navigate.climb_measure (Oct 29): single walls and shafts are climbable, a
        /// 60-tile slide is safe.</param>
        /// <param name="liftTiles">Rising flight (wings, rocket boots; 0 = off): an anchor's air gap grows from
        /// lowGapTiles at its ground to maxAirGapTiles at liftTiles above it (or where a ceiling stops the climb lower),
        /// so a wide crossing in the open starts with a climb.
        /// Without it the route over a chasm is a flat line at take-off height (any width up to twice the gap), and
        /// the bot following it flew low into the far wall (Oct 30: navigate_v6 rose 2-6 tiles with wings, a scripted
        /// flight 17, and crossed no chasm 20 or wider).</param>
        /// <param name="hookRangeTiles">Grappling hook (0 = off): from every cell the body may be in, the hook flies from
        /// the body centre in each of the 8 directions of the hook action, up to this range, and latches on the first
        /// solid tile or platform it meets (Projectile.AI_007_GrapplingHooks_CanTileBeLatchedOnTo); the pull moves the
        /// body centre straight toward it until the body would enter a tile (Player.GrappleMovement), and the cell
        /// where it stops is the end of a hook edge, costed as its length plus one. The player hangs there with full
        /// wing time and extra jumps, and no fall damage counts from above it (fallStart resets every hooked tick), so
        /// falls are counted from the hang cell as from any other.</param>
        /// <param name="swimJumpTiles">Swimming (0 = off; Flipper, diving gear, Neptune's Shell): every cell where the body
        /// is in water or honey counts as ground to jump from, with this jump height above it (the rise out of the
        /// liquid: leaving it cuts the jump to a fifth, Player.cs:26688). The Flipper's jump is an extra jump that fires
        /// whenever the player is wet (ModLoader/FlipperJump.cs), so tapping jump rises through any depth; the merman of
        /// Neptune's Shell rises while jump is held (Player.cs:19559).</param>
        /// <param name="waterWalk">Water walking (0 = off; 1 = water and honey: Water Walking Boots, Player.waterWalk2;
        /// 2 = also lava: the Water Walking potion, Lava Waders, Player.waterWalk): a liquid tile under a tile without
        /// liquid is ground (Collision.WaterCollision lands the feet on it; holding down drops through it, so the step
        /// down stays allowed), and a fall onto it does no damage.</param>
        /// <param name="glideTiles">Slow fall (0 = off; Featherfall): falling through the air, the sideways reach grows by
        /// this many tiles per row of descent, so the air gap of a take-off widens into a cone below it (through open cells
        /// only). Player.cs:25835/26181: with slowFall the fall speed is at most maxFall / 3, maxFall / 10 holding up;
        /// navigate.glide_measure (Nov 2): 0.97 tiles sideways per tile down at run speed, 2.08 holding up.</param>
        public static PathDistanceField Build(Func<int, int, PathTile> tileAt, float targetTileX, float targetTileY,
            int radius, int maxJumpTiles, float goalRadiusTiles, int maxAirGapTiles = int.MaxValue,
            Func<int, int, ushort> infoAt = null, int maxSafeFallTiles = int.MaxValue, bool consistentBody = false,
            bool safeGround = false, bool strictGap = false, bool wallClimb = false, int liftTiles = 0, int lowGapTiles = 5,
            float hookRangeTiles = 0, int swimJumpTiles = 0, int waterWalk = 0, int glideTiles = 0)
        {
            int size = radius * 2 + 1;
            int originX = (int)Math.Floor(targetTileX) - radius;
            int originY = (int)Math.Floor(targetTileY) - radius;
            int n = size * size;

            var tiles = new PathTile[n];
            for (int y = 0; y < size; y++)
                for (int x = 0; x < size; x++)
                    tiles[y * size + x] = tileAt(originX + x, originY + y);

            var info = new ushort[n];
            if (infoAt != null)
                for (int y = 0; y < size; y++)
                    for (int x = 0; x < size; x++)
                        info[y * size + x] = infoAt(originX + x, originY + y);

            PathTile T(int x, int y) => (x < 0 || y < 0 || x >= size || y >= size) ? PathTile.Solid : tiles[y * size + x];
            ushort I(int x, int y) => (x < 0 || y < 0 || x >= size || y >= size) ? (ushort)0 : info[y * size + x];
            bool Clear(int x, int y) => T(x, y) != PathTile.Solid && T(x, y - 1) != PathTile.Solid && T(x, y - 2) != PathTile.Solid;
            bool Full(int x, int y) => T(x, y) == PathTile.Solid && (I(x, y) & InfoPartial) == 0;
            bool ClearOfFull(int x, int y) => !Full(x, y) && !Full(x, y - 1) && !Full(x, y - 2);
            // The game's slide check (Player.WallslideMovement): WorldGen.SolidTile beside the body at the feet row and the
            // row above (full blocks only: no slopes or half blocks). Hurting tiles are not walls to slide on.
            bool WallTile(int x, int y) => T(x, y) == PathTile.Solid && (I(x, y) & (InfoPartial | InfoHurts)) == 0;
            bool WallSide(int x, int y) => WallTile(x, y) && WallTile(x, y - 1);
            bool Wall(int x, int y) => wallClimb && T(x, y) != PathTile.Solid && (WallSide(x - 1, y) || WallSide(x + 1, y));
            ushort walkOn = (ushort)(waterWalk <= 0 ? 0 : waterWalk == 1 ? InfoWater | InfoHoney : InfoWater | InfoHoney | InfoLava);
            bool Surface(int x, int y) => walkOn != 0 && T(x, y) != PathTile.Solid && (I(x, y) & walkOn) != 0 && (I(x, y - 1) & walkOn) == 0;
            // What a body can stand on: a solid tile or platform, or with water walking a liquid surface.
            bool Ground(int x, int y) => y < size && (T(x, y) == PathTile.Solid || T(x, y) == PathTile.Platform || Surface(x, y));
            // Swimming: the body is wet (Collision.WetCollision: liquid above about the body's lowest 10 px) in this cell.
            // Liquid flagged inside a solid tile does not count.
            bool WetAt(int x, int y) => T(x, y) != PathTile.Solid && (I(x, y) & (InfoWater | InfoHoney)) != 0;
            bool Wet(int x, int y) => swimJumpTiles > 0 && (WetAt(x, y) || WetAt(x, y - 1));

            // Per feet cell: traversal cost and whether the body may be there at all.
            var cost = new byte[n];
            var blocked = new bool[n];
            for (int y = 0; y < size; y++)
            {
                for (int x = 0; x < size; x++)
                {
                    int c = 1;
                    bool block = false;
                    if (infoAt != null)
                    {
                        for (int j = 0; j < 3; j++)
                        {
                            ushort b = I(x, y - j);
                            if ((b & InfoWeb) != 0) c = Math.Max(c, CostWeb);
                            if ((b & InfoHoney) != 0) c = Math.Max(c, CostHoney);
                            if ((b & InfoWater) != 0) c = Math.Max(c, CostWater);
                            if ((b & InfoLethal) != 0) block = true;
                        }
                        if ((I(x, y + 1) & InfoSticky) != 0) c = Math.Max(c, CostSticky);  // run speed x 0.25 (Player.sticky)
                        // Touching: the body box (3 columns, as it covers 2 of them at any offset) plus the floor row.
                        for (int i = -1; i <= 1 && !block; i++)
                            for (int j = -2; j <= 1 && !block; j++)
                                if ((I(x + i, y + j) & InfoHurts) != 0) block = true;
                        for (int i = -2; i <= 2 && !block; i++)
                            for (int j = -4; j <= 2 && !block; j++)
                                if ((I(x + i, y + j) & InfoTrap) != 0) block = true;
                    }
                    cost[y * size + x] = (byte)c;
                    blocked[y * size + x] = block;
                }
            }

            // Unsafe falls: distance down to where a fall ends (a supporting tile below, or liquid in the cell). Without
            // safeGround such a cell is blocked; with it, only the step down out of it is (unsafeFall): blocking the cell
            // also blocked every route over a deep gap, even a 1-tile hole over a shaft (Oct 27: no width of a 40-deep
            // chasm was crossable).
            var unsafeFall = new bool[n];
            if (maxSafeFallTiles != int.MaxValue)
            {
                for (int x = 0; x < size; x++)
                {
                    int h = int.MaxValue;
                    bool soft = false;
                    for (int y = size - 1; y >= 0; y--)
                    {
                        if ((I(x, y) & (InfoWater | InfoHoney)) != 0) { h = 0; soft = true; }
                        else if (Surface(x, y + 1)) { h = 0; soft = true; }  // landing on the surface resets the fall (Player.cs:24391)
                        else if (Ground(x, y + 1)) { h = 0; soft = (I(x, y + 1) & InfoSoftLanding) != 0; }
                        else if (Wall(x, y)) { h = 0; soft = false; }  // sliding down the wall: the fall counts from here
                        else if (h != int.MaxValue) h++;
                        if (h != int.MaxValue && h > maxSafeFallTiles && !soft)
                        {
                            if (safeGround) unsafeFall[y * size + x] = true;
                            else blocked[y * size + x] = true;
                        }
                    }
                }
            }

            bool Passable(int x, int y) => Clear(x, y) && (Clear(x - 1, y) || Clear(x + 1, y)) && !blocked[y * size + x];

            // Height of each cell above the first supporting tile below it (same column), and the jump height from
            // that ground: lower when the player takes off in honey.
            var heightAboveGround = new int[n];
            var jumpTiles = new int[n];
            for (int x = 0; x < size; x++)
            {
                int h = int.MaxValue, jump = maxJumpTiles;
                for (int y = size - 1; y >= 0; y--)
                {
                    if (Ground(x, y + 1) && safeGround && blocked[y * size + x])
                    {
                        h = int.MaxValue;  // a hazard floor: nothing to jump from
                    }
                    else if (Ground(x, y + 1))
                    {
                        h = 0;
                        jump = maxJumpTiles;
                        if ((I(x, y) & InfoHoney) != 0)
                        {
                            int depth = 0;
                            while (depth < 4 && (I(x, y - depth) & InfoHoney) != 0) depth++;
                            jump = HoneyJumpTiles(maxJumpTiles, depth);
                        }
                        if ((I(x, y + 1) & InfoSticky) != 0) jump = Math.Min(jump, StickyJumpTiles(maxJumpTiles));
                    }
                    else if (Wall(x, y) && !(safeGround && blocked[y * size + x]))
                    {
                        h = 0;  // a wall jump is a full jump
                        jump = maxJumpTiles;
                    }
                    else if (Wet(x, y) && !blocked[y * size + x] && (h == int.MaxValue || jump - h - 1 < swimJumpTiles))
                    {
                        h = 0;  // a swim stroke: the jump out of the liquid starts here (only where it reaches higher than the
                        jump = swimJumpTiles;  // jump from the floor below: gear only adds abilities; review, Nov 2)
                    }
                    else if (h != int.MaxValue) h++;
                    heightAboveGround[y * size + x] = h;
                    jumpTiles[y * size + x] = jump;
                }
            }
            // Jumpable: within the dry jump height of the ground below, and within the take-off's jump height in this
            // column or a non-solid neighbour (the body spans 2 columns: it can leave shallow honey beside a deep part).
            // Away from honey jumpTiles == maxJumpTiles, so this is the plain height rule.
            bool Within(int x, int y) => x >= 0 && x < size && heightAboveGround[y * size + x] <= jumpTiles[y * size + x];
            bool Jumpable(int i)
            {
                if (heightAboveGround[i] > maxJumpTiles) return false;
                int x = i % size, y = i / size;
                return Within(x, y) || T(x - 1, y) != PathTile.Solid && Within(x - 1, y) || T(x + 1, y) != PathTile.Solid && Within(x + 1, y);
            }

            // Per cell: whether a sideways move through it is within the air gap of a passable cell (same row) within
            // jump height of the ground (strictGap: a cell the player can stay in). With liftTiles the gap of each such
            // anchor depends on its height above the ground.
            bool Anchor(int x, int y, int i) => strictGap
                ? heightAboveGround[i] == 0 || (I(x, y) & (InfoWater | InfoHoney | InfoWeb)) != 0
                : Jumpable(i);
            // Headroom: clear tiles above the head (same column; above the field counts as clear). Where a ceiling stops
            // the climb below liftTiles, the flight presses on along it: the full gap. Only the anchor's own column is
            // looked at: a take-off under an overhang beside an open chasm still crosses flat. Not meant for strictGap
            // (its anchors stand on the ground, so every gap would be lowGapTiles).
            var headroom = new int[n];
            if (liftTiles > 0)
                for (int x = 0; x < size; x++)
                    for (int y = 0; y < size; y++)
                        headroom[y * size + x] = y >= 3 && T(x, y - 3) == PathTile.Solid ? 0 : y == 0 ? int.MaxValue / 2 : headroom[(y - 1) * size + x] + 1;
            int GapOf(int i) => liftTiles <= 0 || lowGapTiles >= maxAirGapTiles || heightAboveGround[i] + headroom[i] < liftTiles ? maxAirGapTiles
                : lowGapTiles + (maxAirGapTiles - lowGapTiles) * Math.Min(heightAboveGround[i], liftTiles) / liftTiles;
            var inGap = new bool[n];
            if (maxAirGapTiles == int.MaxValue) Array.Fill(inGap, true);
            else
            {
                for (int y = 0; y < size; y++)
                {
                    int reach = int.MinValue / 2;
                    for (int x = 0; x < size; x++)
                    {
                        int i = y * size + x;
                        if (Passable(x, y) && Anchor(x, y, i)) reach = Math.Max(reach, x + GapOf(i));
                        inGap[i] = x <= reach;
                    }
                    reach = int.MaxValue / 2;
                    for (int x = size - 1; x >= 0; x--)
                    {
                        int i = y * size + x;
                        if (Passable(x, y) && Anchor(x, y, i)) reach = Math.Min(reach, x - GapOf(i));
                        inGap[i] |= x >= reach;
                    }
                    if (glideTiles > 0 && y > 0) Glide(y);
                }
            }

            // Slow fall: the open cells of row y below an in-gap open cell of row y - 1 are in the gap, and so are the open
            // cells up to glideTiles beside them in the same run of open cells (row by row from the top, so the cone grows).
            void Glide(int y)
            {
                var seed = new bool[size];
                for (int x = 0; x < size; x++)
                    seed[x] = inGap[(y - 1) * size + x] && Passable(x, y - 1) && Passable(x, y);
                for (int dir = -1; dir <= 1; dir += 2)
                {
                    int left = -1;
                    for (int k = 0; k < size; k++)
                    {
                        int x = dir > 0 ? k : size - 1 - k;
                        if (!Passable(x, y)) { left = -1; continue; }
                        if (seed[x]) left = glideTiles;
                        else if (left > 0) left--;
                        else continue;
                        inGap[y * size + x] = true;
                    }
                }
            }

            // Hook edges, grouped by the cell where the pull ends (the reverse search walks them backwards).
            int[] hookStart = null, hookFrom = null, hookCost = null;
            int maxHookCost = 0;
            bool[] passable = null, open = null;
            if (hookRangeTiles > 0)
            {
                passable = new bool[n];
                open = new bool[n];
                for (int y = 0; y < size; y++)
                    for (int x = 0; x < size; x++)
                    {
                        passable[y * size + x] = Passable(x, y);
                        open[y * size + x] = tiles[y * size + x] == PathTile.Air;
                    }
                var ends = new List<(int end, int from, int cost)>();  // cost: the pull length plus one
                for (int y = 0; y < size; y++)
                    for (int x = 0; x < size; x++)
                    {
                        if (!passable[y * size + x]) continue;
                        for (int k = 0; k < 8; k++)
                        {
                            int end = HookEnd(x, y, k, out int edgeLength);
                            if (end >= 0) ends.Add((end, y * size + x, edgeLength));
                        }
                    }
                hookStart = new int[n + 1];
                foreach (var e in ends) hookStart[e.end + 1]++;
                for (int i = 0; i < n; i++) hookStart[i + 1] += hookStart[i];
                hookFrom = new int[ends.Count];
                hookCost = new int[ends.Count];
                var fill = (int[])hookStart.Clone();
                foreach (var e in ends)
                {
                    hookFrom[fill[e.end]] = e.from;
                    hookCost[fill[e.end]++] = e.cost;
                    maxHookCost = Math.Max(maxHookCost, e.cost);
                }
            }

            // From feet cell (x, y), hook direction k: the cell where the pull stops, or -1 (nothing to latch on within
            // range, or the pull ends where it started).
            int HookEnd(int x, int y, int k, out int edgeCost)
            {
                edgeCost = 0;
                float cx = x + 0.5f, cy = y + 1f - CentreAboveFeet, dx = HookDirX[k], dy = HookDirY[k];
                float hit = -1;
                for (float t = 0.5f; t <= hookRangeTiles; t += 0.25f)
                {
                    int tx = (int)Math.Floor(cx + dx * t), ty = (int)Math.Floor(cy + dy * t);
                    if (tx < 0 || ty < 0 || tx >= size || ty >= size) return -1;
                    if (!open[ty * size + tx]) { hit = t; break; }
                }
                if (hit < 0) return -1;
                int end = -1;
                float reached = 0;
                for (float t = 0.25f; t < hit; t += 0.25f)
                {
                    int fx = (int)Math.Floor(cx + dx * t), fy = (int)Math.Floor(cy + dy * t + CentreAboveFeet - 1f + 0.5f);
                    if (fx < 0 || fy < 0 || fx >= size || fy >= size || !passable[fy * size + fx]) break;
                    end = fy * size + fx;
                    reached = t;
                }
                if (end < 0 || end == y * size + x) return -1;
                edgeCost = (int)Math.Ceiling(reached) + 1;
                return end;
            }

            var dist = new int[n];
            var next = new byte[n];
            Dictionary<int, int> hookNext = hookRangeTiles > 0 ? new Dictionary<int, int>() : null;
            Array.Fill(dist, UNREACHABLE);
            // Dial's algorithm: costs are small integers, so a ring of (largest cost + 1) buckets is a priority queue.
            var buckets = new Queue<int>[Math.Max(MaxCost, maxHookCost) + 1];
            for (int i = 0; i < buckets.Length; i++) buckets[i] = new Queue<int>();
            int pending = 0;

            // Seeds: passable feet cells whose body centre (about 1.3 tiles above the feet) is near the target.
            float goalSq = goalRadiusTiles * goalRadiusTiles;
            int r = (int)Math.Ceiling(goalRadiusTiles) + 2;
            for (int y = radius - r; y <= radius + r; y++)
            {
                for (int x = radius - r; x <= radius + r; x++)
                {
                    if (x < 0 || y < 0 || x >= size || y >= size || !Passable(x, y)) continue;
                    float cx = originX + x + 0.5f - targetTileX;
                    float cy = originY + y + 1f - 1.3f - targetTileY;
                    if (cx * cx + cy * cy > goalSq) continue;
                    dist[y * size + x] = 0;
                    buckets[0].Enqueue(y * size + x);
                    pending++;
                }
            }

            // Reverse search: pop d in order of distance, relax every p with a forward edge p -> d
            // (dist[p] = dist[d] + the cost of traversing p).
            for (int current = 0; pending > 0; current++)
            {
                Queue<int> bucket = buckets[current % buckets.Length];
                while (bucket.Count > 0)
                {
                    int idx = bucket.Dequeue();
                    pending--;
                    if (dist[idx] != current) continue;  // stale entry: a cheaper one was processed already
                    int dx = idx % size, dy = idx / size;

                    // p left/right of d: horizontal edge p -> d, through air only near jumpable ground.
                    if (inGap[idx])
                    {
                        TryRelax(dx - 1, dy);
                        TryRelax(dx + 1, dy);
                    }
                    // p above d: falling into d (through a platform too, by holding down).
                    TryRelax(dx, dy - 1);
                    // p below d: jumping up into d, only within jump height of the ground.
                    if (Jumpable(idx)) TryRelax(dx, dy + 1);
                    // p hooks into d.
                    if (hookStart != null)
                        for (int e = hookStart[idx]; e < hookStart[idx + 1]; e++)
                        {
                            int p = hookFrom[e], nd = current + hookCost[e];
                            if (dist[p] != UNREACHABLE && dist[p] <= nd) continue;
                            dist[p] = nd;
                            next[p] = StepHook;
                            hookNext[p] = idx;
                            buckets[nd % buckets.Length].Enqueue(p);
                            pending++;
                        }

                    void TryRelax(int px, int py)
                    {
                        if (px < 0 || py < 0 || px >= size || py >= size) return;
                        int p = py * size + px;
                        if (!Passable(px, py)) return;
                        if (px == dx && py < dy && unsafeFall[p]) return;  // falling from p would not end safely
                        if (consistentBody && px == dx && py < dy) {  // p above d: falling from p into d
                            int top = Math.Min(py, dy), bottom = Math.Max(py, dy);
                            if (!(ClearOfFull(px - 1, top) && ClearOfFull(px - 1, bottom)) && !(ClearOfFull(px + 1, top) && ClearOfFull(px + 1, bottom))) return;
                        }
                        int nd = current + cost[p];
                        if (dist[p] != UNREACHABLE && dist[p] <= nd) return;
                        dist[p] = nd;
                        next[p] = (byte)(dx > px ? 1 : dx < px ? 2 : dy > py ? 3 : 4);
                        hookNext?.Remove(p);
                        buckets[nd % buckets.Length].Enqueue(p);
                        pending++;
                    }
                }
            }

            return new PathDistanceField(originX, originY, size, dist, next, hookNext);
        }
    }
}
