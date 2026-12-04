// The scenes the engine can render (src/Satisfying videos/engine/scenes.py) and what the planner may
// choose for each. Shared by the planner (Claude's instructions), the plan check and the Ideas page.
// Keep in step with scenes.py: a type listed here must exist there.

export type ParamSpec = { key: string; min: number; max: number; int?: boolean; hint: string } | { key: string; options: string[]; many?: boolean; hint: string };

export type SceneInfo = {
  type: string;
  title: string;
  idea: string;
  sound: string;
  params: ParamSpec[];
  /** Added later: Claude may use it only after Rahul approves it on the Scenes page */
  isNew?: boolean;
  group?: string;
};

export const GROUPS = ["Physics", "Patterns & recursion", "Drawing machines", "3D", "Flow & fields", "Games & mechanisms", "Cutting & making", "Nature", "Arcade games", "Chess"] as const;
const FIRST_GROUPS: Record<string, string> = {
  ring_escape: "Physics",
  grow_ball: "Physics",
  galton: "Physics",
  pendulum_wave: "Physics",
  bubble_pop: "Physics",
  circle_pack: "Patterns & recursion",
  paint_battle: "Games & mechanisms",
  orbit_rings: "Drawing machines",
};
export const groupOf = (s: SceneInfo) => s.group ?? FIRST_GROUPS[s.type] ?? "Physics";

const n = (key: string, min: number, max: number, hint: string, int = false): ParamSpec => ({ key, min, max, hint, ...(int ? { int: true } : {}) });
const o = (key: string, options: string[], hint: string): ParamSpec => ({ key, options, hint });
const NEW = { isNew: true } as const;

/** The second set (December 2026): each waits for Rahul's approval before Claude may use it. */
const NEW_SCENES: SceneInfo[] = [
  // ---------------- Physics
  { ...NEW, type: "double_pendulums", group: "Physics", title: "Chaos Pendulums", idea: "128 double pendulums start a millionth of a degree apart: for a few seconds they swing as one, then chaos fans them into a rainbow explosion. A second round starts even closer.", sound: "A pluck each time the pendulums swing through the bottom: one clean note at first, a shimmering cloud once they split.", params: [n("count", 16, 256, "number of pendulums", true), n("spread_deg", 0.00000001, 0.01, "difference between neighbours in degrees (smaller = longer together)"), n("start_deg", 60, 178, "starting angle")] },
  { ...NEW, type: "newtons_cradle", group: "Physics", title: "Newton's Cradle", idea: "A polished cradle (chrome, gold or rainbow) with reflections: one, two, then three balls are lifted and the clicks pass down the line.", sound: "A metallic click and chime on every hit, softer as it settles.", params: [n("balls", 5, 9, "number of balls", true), o("metal", ["chrome", "gold", "rainbow"], "finish of the balls")] },
  { ...NEW, type: "coin_funnel", group: "Physics", title: "Gravity Funnel", idea: "Gold, rose and silver coins (or glossy marbles) roll round a polished 3D funnel, faster and faster, until they drop into the hole; the camera circles and tilts.", sound: "A soft roll-in pluck as each enters, a bright chime when it drops in.", params: [o("items", ["coins", "marbles"], "what rolls in"), n("count", 10, 70, "about how many at once", true)] },
  { ...NEW, type: "spin_polygon", group: "Physics", title: "Ball in a Spinning Shape", idea: "A ball bounces inside a spinning hexagon (real bounces off moving walls). Every stage adds a side and a ball.", sound: "A marimba melody note on every bounce, ticks when balls hit each other.", params: [n("sides", 3, 8, "sides at the start", true), n("spin", 0.1, 2, "spin speed (radians/s)"), n("gravity", 400, 2600, "gravity (px/s²)")] },
  { ...NEW, type: "break_rings", group: "Physics", title: "Break Every Ring", idea: "One shiny ball inside a dozen spinning rings, each with a gap. Every time it escapes, that ring shatters. Then a new set.", sound: "A note on each bounce, a pop and a bell for every ring that breaks, a chord when all are gone.", params: [n("rings", 5, 24, "number of rings", true), n("gap_deg", 22, 70, "gap size in degrees"), n("spin", 0.3, 2.5, "ring spin speed")] },
  { ...NEW, type: "domino_run", group: "Physics", title: "Domino Run", idea: "Hundreds of rainbow dominoes along a spiral, heart or wave topple one after another, then stand back up in reverse.", sound: "A click for every domino (a little melody every few), a chord at the end, soft plucks on the rewind.", params: [n("delay", 0.03, 0.12, "seconds between dominoes"), n("dominoes", 60, 420, "most dominoes per run", true), o("shape", ["spiral", "heart", "wave", "flower"], "first path")] },
  { ...NEW, type: "sand_art", group: "Physics", title: "Sand Art", idea: "Coloured sand pours into a glass jar from a moving spout and settles into wavy layers until it is full.", sound: "A soft trickle of ticks while it pours, a bell at every new colour.", params: [n("layers", 4, 14, "number of colour layers", true)] },
  { ...NEW, type: "ball_sort", group: "Physics", title: "Ball Sort", idea: "Tubes of mixed coloured balls get sorted one move at a time until every tube is a single colour (solved for real).", sound: "A pluck as each ball lands (one pitch per colour), a bell when a tube is complete, a chord when all are sorted.", params: [n("colors", 4, 10, "number of colours", true)] },
  // ---------------- Patterns & recursion
  { ...NEW, type: "fractal_tree", group: "Patterns & recursion", title: "Fractal Tree", idea: "A 3D tree grows level by level: every branch splits in two, turned around the stem, so the crown fills out in all directions. Glossy blossoms pop at the tips while the camera circles the whole tree.", sound: "A rising marimba note for every new level of branches, soft plucks as the blossoms pop.", params: [n("depth", 7, 13, "levels of branches (10 at most in 3D)", true), n("angle", 12, 45, "branch angle in degrees"), o("colors", ["gold", "palette"], "gold or palette blossoms")] },
  { ...NEW, type: "koch_snowflake", group: "Patterns & recursion", title: "Koch Snowflake", idea: "A Koch snowflake built from 3D pieces: a thick crystal triangle, then every edge pushes out a new triangular tile, level after level (ice crystal or gold, silver and rose metal), with the camera circling it.", sound: "A bell and a cascade of glass notes at every new level.", params: [n("levels", 3, 5, "levels", true), o("look", ["ice", "gold"], "ice crystal or polished metals")] },
  { ...NEW, type: "snowflakes", group: "Patterns & recursion", title: "Snowflakes Growing", idea: "A winter night (moon, snowy hills, pine trees, falling snow) where many six-armed ice crystals branch out one after another, sparkle, slowly turn and drift down.", sound: "A glass note for every new side branch, a bell as each flake starts.", params: [n("flakes", 2, 16, "number of snowflakes", true)] },
  { ...NEW, type: "chaos_game", group: "Patterns & recursion", title: "Order from Chaos", idea: "A dot jumps halfway to a random corner, again and again. Millions of jumps later a perfect Sierpinski pattern appears (pentagon, hexagon, triangle).", sound: "A tick per jump at first, then a rising shimmer, a chord when the pattern is complete.", params: [] },
  { ...NEW, type: "dragon_curve", group: "Patterns & recursion", title: "Dragon Curve Folds", idea: "A glossy 3D rainbow wall folds in half again and again: each fold swings the copy up through the air and lays it beside the rest, until it is a dragon. The camera circles and tilts.", sound: "A whoosh for every fold and a bell as it lands.", params: [n("folds", 9, 15, "number of folds (13 at most)", true), o("colors", ["rainbow", "gold"], "rainbow or gold")] },
  { ...NEW, type: "hilbert_curve", group: "Patterns & recursion", title: "Space-Filling Curve", idea: "One single line visits every cell of a 3D cube (a 3D Hilbert curve), finer and finer: 8, 64, 512, then 4,096 cells, drawn as a glossy rainbow pipe inside a chrome cage while the camera turns around it.", sound: "A pluck as the pen moves through the cube (pitch by position), a bell at each new level.", params: [] },
  { ...NEW, type: "golden_spiral", group: "Patterns & recursion", title: "Golden Spiral", idea: "Golden squares land one by one as polished 3D metal tiles (gold, rose, brass, copper, silver) with the glowing spiral on top, then a slow-motion zoom into the spiral under a tilted camera.", sound: "A marimba note per square, a glass chime every time a new square fills the screen.", params: [o("colors", ["gold", "palette"], "metals or the scene's palette")] },
  { ...NEW, type: "sunflower", group: "Patterns & recursion", title: "Sunflower Spiral", idea: "A thousand seeds placed at the golden angle form a sunflower; then the angle drifts a fraction of a degree and the spirals swirl.", sound: "Soft plucks as seeds appear, glass notes as the spirals turn.", params: [n("dots", 300, 1600, "number of seeds", true)] },
  { ...NEW, type: "pythagoras_tree", group: "Patterns & recursion", title: "Pythagoras Tree", idea: "Squares sprout squares on right triangles into a tree, then it bends one way and the other.", sound: "A rising note per level, a bell at every sway.", params: [n("depth", 6, 12, "levels", true)] },
  { ...NEW, type: "apollonian", group: "Patterns & recursion", title: "Apollonian Circles", idea: "Glossy circles fill every gap between circles, smaller and smaller, until the big circle is packed; then other shapes get packed the same way (hexagons in a heart, stars in a triangle, hearts in a square, squares in a hexagon).", sound: "Big pieces pop with a deep bell, small ones tick, faster and faster.", params: [n("min_radius", 2, 8, "smallest piece (pixels)"), o("shape", ["heart", "triangle", "square", "hexagon", "circle"], "first shape after the circles")] },
  // ---------------- Drawing machines
  { ...NEW, type: "spirograph", group: "Drawing machines", title: "Spirograph", idea: "A gear rolls slowly inside a ring and its pen draws glowing petals; one or two patterns layer up.", sound: "A pluck every quarter petal and a bell at each tip.", params: [n("patterns", 1, 5, "number of patterns", true)] },
  { ...NEW, type: "harmonograph", group: "Drawing machines", title: "Harmonograph", idea: "Three slowly fading pendulums steer a pen through 3D space: a big glowing rainbow figure that fills the screen while the camera swings round it.", sound: "A marimba note each time the pendulum swings through the middle, fading with it.", params: [] },
  { ...NEW, type: "fourier_draw", group: "Drawing machines", title: "Circles Drawing", idea: "Dozens of spinning circles, chained tip to tip, draw a heart, a star, a flower and an infinity sign.", sound: "A little pluck melody while it draws, a chord when the shape closes.", params: [n("circles", 10, 120, "number of circles", true)] },
  { ...NEW, type: "lissajous_table", group: "Drawing machines", title: "Lissajous Table", idea: "Circles along the top and side spin at 1×, 2×, 3×…; every cell of a screen-filling table draws its own curve.", sound: "A bell each time a top circle passes the top: a polyrhythm.", params: [n("size", 4, 8, "rows (columns fill the width)", true), n("cycle_s", 8, 30, "seconds per full cycle")] },
  { ...NEW, type: "times_table", group: "Drawing machines", title: "Times Table Circle", idea: "Pins on a gold ring; a glowing string from every pin n to pin n×k arches up into a 3D dome. As k slides up a cardioid, a nephroid and more bloom, while the camera circles and tilts.", sound: "A bell every time k passes a whole number.", params: [n("points", 80, 400, "pins on the ring", true), n("k_end", 4, 80, "where k ends"), o("colors", ["gold", "rainbow"], "string colours")] },
  { ...NEW, type: "hypnotic_dots", group: "Drawing machines", title: "Hypnotic Dots", idea: "Each dot only slides on a straight line, yet together they roll a circle. More dots join one by one.", sound: "A note when each dot reaches the end of its line: a rippling arpeggio.", params: [n("dots", 6, 24, "number of dots", true), n("speed", 0.6, 3, "speed")] },
  // ---------------- 3D
  { ...NEW, type: "cube_wave", group: "3D", title: "Cube Wave", idea: "A field of glossy 3D columns rising and falling in waves (from the centre, diagonal, spiral, ripples), and shining metal balls drop onto it, bounce and ride the waves.", sound: "A marimba note as rings of columns reach the top and every time a ball bounces.", params: [n("grid", 7, 15, "columns per side", true), n("balls", 1, 6, "balls dropped", true), o("colors", ["gold", "palette"], "gold or the palette")] },
  { ...NEW, type: "pipes_3d", group: "3D", title: "3D Pipes", idea: "Polished pipes (chrome, gold, copper, rose, or glossy colours) grow through 3D space, turning corners with ball joints and casting real shadows, while the camera circles.", sound: "A pluck at every bend, a bell when a new pipe starts.", params: [n("grid", 6, 12, "size of the space", true), n("pipes", 2, 8, "pipes at once", true), n("speed", 3, 14, "segments per second")] },
  { ...NEW, type: "gyroscope", group: "3D", title: "Golden Gyroscope", idea: "Nested rings, alternately silver and gold, each spinning on its own pivot inside the one around it (a real gimbal) round a glowing gold core, on a stand; the camera circles in 3D.", sound: "A bell when a ring lies flat, a pluck when it turns edge-on.", params: [n("rings", 3, 9, "number of rings", true), o("colors", ["gold", "silver"], "colour of the outer ring")] },
  { ...NEW, type: "morph_3d", group: "3D", title: "Morphing Shapes", idea: "Thousands of glossy rainbow beads turn from sphere to cube to torus to DNA to star to galaxy, filling the screen while the camera flies round.", sound: "A whoosh and a bell chord at each change, glassy sparkles between.", params: [n("points", 300, 4000, "number of beads", true)] },
  { ...NEW, type: "neon_tunnel", group: "3D", title: "Neon Tunnel", idea: "Flying through a winding tunnel of neon rings.", sound: "A tick for every ring you pass, a marimba melody on the beat.", params: [n("sides", 0, 8, "ring sides (0 = circles)", true), n("speed", 250, 1200, "flying speed")] },
  // ---------------- Flow & fields
  { ...NEW, type: "ripple_pond", group: "Flow & fields", title: "Raindrop Ripples", idea: "Raindrops on a shining liquid (violet, emerald, rose, aqua, ruby, rainbow, gold or water): every drop sends out perfect ripples that cross each other.", sound: "Each drop rings a note, its pitch set by where it lands.", params: [o("liquid", ["violet", "emerald", "rose", "aqua", "ruby", "rainbow", "gold", "water"], "liquid colour"), n("drops_per_s", 0.4, 5, "drops per second")] },
  { ...NEW, type: "lava_lamp", group: "Flow & fields", title: "Lava Lamp", idea: "Glowing blobs rise, merge, split and sink.", sound: "A soft bloop when blobs merge, a pluck when they part.", params: [n("blobs", 5, 18, "number of blobs", true)] },
  { ...NEW, type: "turing_patterns", group: "Flow & fields", title: "Turing Patterns", idea: "Two chemicals react and spread: coral, mazes and fingerprints grow out of single drops (reaction-diffusion).", sound: "A glass note for every new drop.", params: [o("pattern", ["coral", "maze", "fingerprint"], "first pattern")] },
  { ...NEW, type: "silk_flow", group: "Flow & fields", title: "Silk Flow", idea: "Thousands of particles follow an invisible, slowly changing current, drawing silky streams.", sound: "A calm bell melody (no collisions here).", params: [n("particles", 800, 5000, "number of particles", true)] },
  { ...NEW, type: "chladni", group: "Flow & fields", title: "Chladni Sand Patterns", idea: "A tone plays and gold sand dances on a metal plate into its hidden pattern; a new tone, a new pattern.", sound: "The tone itself (bell + glass), then the sand's ticks settling.", params: [n("grains", 2000, 14000, "grains of sand", true), o("colors", ["gold", "palette"], "gold or the palette")] },
  // ---------------- Games & mechanisms
  { ...NEW, type: "gear_train", group: "Games & mechanisms", title: "Gear Train", idea: "Brass, gold and chrome gears pop in one by one, mesh perfectly and spin faster and faster.", sound: "A thud as each gear lands, a ratchet tick for every tooth of the big gear.", params: [n("gears", 4, 10, "number of gears", true)] },
  { ...NEW, type: "sorting", group: "Games & mechanisms", title: "Sorting with Sound", idea: "Rainbow bars sorted by quick sort, merge sort, heap sort, bubble sort… until they form a perfect staircase.", sound: "Every comparison plays a tone by the bar's height, then a rising sweep when sorted.", params: [n("bars", 30, 180, "number of bars", true)] },
  { ...NEW, type: "maze", group: "Games & mechanisms", title: "Maze Build & Solve", idea: "A field of glossy 3D blocks: corridors sink into the floor as the maze carves itself, a rainbow flood spreads through every corridor, then a chrome ball rolls the shortest way out. SOLVED!", sound: "Ticks while carving, rising notes as the flood spreads, plucks along the way out, a chord at the exit.", params: [n("cell", 26, 80, "corridor size")] },
  // ---------------- Polished 3D (GPU): cutting & making, gold, nature
  { ...NEW, type: "pipe_cutter", group: "Cutting & making", title: "Metal Pipe Cutting", idea: "A polished pipe feeds into a spinning saw: sparks fly and a shiny ring drops onto the conveyor, again and again. Every few pieces a new pipe (chrome, copper, brass, gold, rainbow titanium).", sound: "A bell as the saw touches the pipe, a pluck as the ring breaks free, a clink as it lands.", params: [n("cut_s", 0.9, 3, "seconds per cut"), n("piece", 0.22, 0.8, "ring length"), n("pieces_per_pipe", 4, 30, "rings per pipe", true), o("metal", ["chrome", "copper", "brass", "gold", "rainbow", "steel", "rose"], "first pipe's metal")] },
  { ...NEW, type: "soap_cutting", group: "Cutting & making", title: "Soap Cutting", idea: "A sharp knife slices a coloured soap block; every slice tips over onto the belt and shows the pattern inside (layers, marble swirl or cubes). New block, new colours.", sound: "A crisp tick as the knife touches, a pluck as the slice comes free, a soft thud as it lands.", params: [n("cut_s", 0.7, 2.5, "seconds per slice"), n("slice", 0.12, 0.4, "slice thickness"), o("pattern", ["layers", "marble", "cubes"], "first block's pattern")] },
  { ...NEW, type: "lathe", group: "Cutting & making", title: "Metal Lathe", idea: "A rough metal bar spins in the chuck; the tool takes pass after pass, curls of metal fly, and a mirror-shiny vase, chess piece, spindle, goblet or bead chain appears.", sound: "Plucks as the tool cuts (higher where it cuts deeper), a bell at the end of every pass, a glass chime when the piece is done.", params: [n("pieces", 1, 6, "pieces turned", true), o("design", ["vase", "chess piece", "spindle", "goblet", "beads"], "first design"), o("metal", ["brass", "steel", "copper", "gold", "chrome"], "first metal")] },
  { ...NEW, type: "gold_stack", group: "3D", title: "Gold Bar Stack", idea: "Polished gold ingots fly in and land with a clink into a pyramid, a cross-stacked tower or columns of coins; glints sparkle across the gold. Then silver and rose gold.", sound: "A glass clink for every bar (a little melody up the stack), ticks for coins, a bell chord when the stack is done.", params: [n("stacks", 1, 5, "stacks", true), o("stack", ["pyramid", "tower", "coins"], "first stack"), o("metal", ["gold", "silver", "rose"], "first metal")] },
  { ...NEW, type: "crystals", group: "Nature", title: "Crystal Garden", idea: "Gem crystals (amethyst, citrine, quartz, emerald) grow out of a rock one by one, glinting; or rainbow bismuth grows as stepped staircase crystals with smaller ones on top.", sound: "A glass note for each crystal (big ones low, small ones high), plucks for each bismuth step.", params: [n("clusters", 1, 4, "clusters", true), n("count", 20, 110, "crystals per cluster", true), o("kind", ["amethyst", "bismuth", "citrine", "quartz", "emerald"], "first cluster")] },
  { ...NEW, type: "bloom", group: "Nature", title: "Blooming Rosette", idea: "Leaves appear one by one at the golden angle and fold outward into a succulent in a pot or a dahlia; or a lotus on a lily pad opens ring by ring. Soft two-tone petals, dew drops at the end.", sound: "A marimba note for every new leaf, a bell and glass chimes as each lotus ring opens.", params: [n("flowers", 1, 4, "flowers", true), o("kind", ["succulent", "dahlia", "lotus"], "first flower")] },
  { ...NEW, type: "rain_pond", group: "Nature", title: "Rain on a Pond", idea: "A realistic lily pond from above: an old weathered rowboat with oars, a brass lantern and a heap of cut pink lotus flowers rocks gently on dark water that reflects a real blue sky with white clouds. Colonies of real-size water-lily pads with pink and white water lilies float around it. Raindrops ring out ripples that bend the reflections; drops tap on the pads (they dip) and the boat.", sound: "A soft pop or pluck for every drop on the water, a light tick on pads and the boat, louder when it lands close.", params: [n("rain", 0.3, 3, "how hard it rains")] },
  { ...NEW, type: "snow_macro", group: "Nature", title: "Macro Snowflakes", idea: "Close-up, photo-like ice crystals (fern-like stellar dendrites covered in frost beads) glitter and slowly turn on a dark winter-night blue with soft bokeh and ice dust, filling the whole screen at different depths. Every 20 seconds or so a new hero flake crystallises in mid-air (arms branching out behind a glowing front) or drifts in, and the focus racks onto it.", sound: "A soft bell as each hero flake appears, glass notes as its rings of branches grow, a faint chime on star glints.", params: [n("flakes", 6, 20, "background flakes at once", true), n("hero_every", 15, 40, "seconds between hero flakes"), n("sparkle", 0.5, 1.6, "glitter strength"), n("hero_size", 800, 1400, "hero flake size (px)")] },
  { ...NEW, type: "honeycomb", group: "Nature", title: "Honeycomb", idea: "Wax cells fill with glossy golden honey one after another, then get capped with wax; the comb is a hexagon, a heart or a circle.", sound: "A marimba note as each cell starts filling (pitch by distance from the middle), soft plucks for the caps.", params: [n("combs", 1, 4, "combs", true), n("size", 3, 7, "comb size", true), o("shape", ["hexagon", "heart", "circle"], "first shape")] },
  // ---------------- Arcade games that play themselves to a perfect finish
  { ...NEW, type: "brick_breaker", group: "Arcade games", title: "Brick Breaker", idea: "Chrome balls (more and more of them) smash a wall of glossy and gold bricks; the paddle aims every shot at the bricks that are left until the level is clear (wall, heart, diamond, waves, pyramid).", sound: "Every brick in a combo plays the next note up the scale, a pluck on the paddle, a bell chord and confetti on LEVEL CLEAR.", params: [n("speed", 5, 14, "ball speed"), o("layout", ["full", "heart", "diamond", "waves", "pyramid"], "first layout")] },
  { ...NEW, type: "snake_fill", group: "Arcade games", title: "Snake Fill", idea: "A rainbow snake with a gold head eats and grows, calmly, until it fills every single square of the board: a perfect game ending in a glowing PERFECT.", sound: "A marimba note for every bite (climbing as the snake grows), a bell chord when the board is full.", params: [n("games", 1, 3, "games", true), n("board", 6, 12, "board size (even)", true)] },
  { ...NEW, type: "block_drop", group: "Arcade games", title: "Block Drop", idea: "Glossy jelly blocks turn, slide and drop into place at an easy pace; full lines flash and pop, and at the end every block pops row by row: ALL CLEAR.", sound: "A soft thud and pluck as each block lands, glass chimes for cleared lines, a rising run of notes for the final clear.", params: [n("piece_s", 0.4, 1.6, "seconds per block")] },
  { ...NEW, type: "stack_tower", group: "Arcade games", title: "Stack Tower", idea: "A slab slides over the tower and drops: perfect drops flash and ring a rising scale, near misses get the overhang sliced off and it tumbles away. Then the camera pulls back to show the whole tower.", sound: "Perfect drops climb up the scale with each combo, a pluck for a slice, a shimmering arpeggio for the finished tower.", params: [n("towers", 1, 3, "towers", true), n("perfect", 0.3, 1, "share of perfect drops")] },
  // ---------------- Chess ASMR
  { ...NEW, type: "knight_tour", group: "Chess", title: "Knight's Tour", idea: "On a polished 3D chessboard a gold knight starts on any square and hops so it lands on every square exactly once: each square lights up with its number, glowing arcs trace the whole tour, and it ends in TOUR COMPLETE (or CLOSED TOUR when it can jump back to the start).", sound: "A marimba note on every landing, climbing as the board fills, a bell chord and confetti at the end.", params: [n("board", 5, 10, "board size", true), n("tours", 1, 4, "tours", true), o("piece", ["gold", "silver", "rose"], "knight metal")] },
  { ...NEW, type: "eight_queens", group: "Chess", title: "Eight Queens", idea: "Gold queens drop in one row at a time so that none can attack another; squares under attack glow faintly red and the safe squares of the next row pulse gold. When a row has no safe square the last queen is lifted out and moved (backtracking) until the puzzle is SOLVED.", sound: "A marimba note for every queen placed (higher row by row), a soft low pluck when one is taken back, a bell chord when solved.", params: [n("board", 6, 10, "board size", true), n("puzzles", 1, 3, "puzzles", true), o("piece", ["gold", "silver", "rose"], "queen metal")] },
];

export const SCENES: SceneInfo[] = [
  {
    type: "ring_escape",
    title: "Escape the Ring",
    idea: "Balls bounce inside a spinning ring with a gap. Every ball that escapes lets new ones in, so the ring fills up fast; at the end the ring breaks and everything falls out.",
    sound: "A marimba note on every bounce (a little melody), a bell when a ball escapes, a crash when the ring breaks.",
    params: [
      { key: "gap_deg", min: 18, max: 70, hint: "size of the gap in degrees (small = slower escapes)" },
      { key: "spin", min: 0.15, max: 1.8, hint: "ring turns per second ×6.3 (radians/s)" },
      { key: "spawn", min: 1, max: 3, int: true, hint: "new balls per escape" },
      { key: "max_balls", min: 40, max: 500, int: true, hint: "most balls at once" },
      { key: "ball_r", min: 7, max: 22, hint: "ball radius in pixels" },
      { key: "gravity", min: 300, max: 2200, hint: "gravity (px/s²)" },
    ],
  },
  {
    type: "grow_ball",
    title: "Bounce and Grow",
    idea: "One ball bounces inside a circle and grows with every bounce until it fills the circle and pops into confetti. Then the next colour starts.",
    sound: "Each bounce plays the next note up the scale; a pop and a bell chord when it fills the circle.",
    params: [
      { key: "grow", min: 0.8, max: 6, hint: "pixels added per bounce (bigger = more pops per scene)" },
      { key: "gravity", min: 500, max: 2200, hint: "gravity (px/s²)" },
    ],
  },
  {
    type: "galton",
    title: "The Bean Machine",
    idea: "Hundreds of balls hop down through a triangle of pegs and stack up in bins, building a perfect bell curve, which is drawn over them at the end.",
    sound: "Soft ticks on the pegs and a note for each bin as balls land, so the curve plays itself.",
    params: [
      { key: "rows", min: 9, max: 16, int: true, hint: "rows of pegs" },
      { key: "balls", min: 120, max: 520, int: true, hint: "how many balls" },
      { key: "color_mode", options: ["drop", "bin"], hint: "colour by drop order (gradient) or by bin" },
    ],
  },
  {
    type: "pendulum_wave",
    title: "Pendulum Wave",
    idea: "A row of pendulums seen from above, each swinging a little faster than the last: snakes, waves and chaos appear, and at the end they all line up again.",
    sound: "A marimba note every time a pendulum reaches the end of its swing, so the patterns become rhythms.",
    params: [
      { key: "count", min: 10, max: 28, int: true, hint: "number of pendulums" },
      { key: "base", min: 12, max: 40, int: true, hint: "swings of the slowest pendulum in the scene (higher = faster)" },
    ],
  },
  {
    type: "bubble_pop",
    title: "Bubble Wrap Waves",
    idea: "A sheet of glossy bubbles inflates, then pops in waves: from the centre, in a spiral, row by row, diagonally, ring by ring.",
    sound: "Every pop is a pitched pop running up and down the scale, plus soft bloops as they inflate.",
    params: [
      { key: "bubble_r", min: 30, max: 64, hint: "bubble size" },
      { key: "patterns", options: ["radial", "spiral", "rows", "diagonal", "random", "rings", "outside_in"], many: true, hint: "pop patterns to use (in a random order)" },
    ],
  },
  {
    type: "circle_pack",
    title: "Perfect Fit",
    idea: "Circles appear inside a shape (heart, star…) and grow until they touch, packing it perfectly; then they all pop away and the next shape fills.",
    sound: "A note when each circle stops growing (big circles low, small ones high), and pops when they clear.",
    params: [
      { key: "shapes", options: ["circle", "heart", "star", "hexagon", "drop", "square"], many: true, hint: "1–3 shapes, filled one after another" },
      { key: "max_r", min: 30, max: 140, hint: "largest circle radius" },
      { key: "growth", min: 40, max: 200, hint: "growth speed (px/s)" },
    ],
  },
  {
    type: "paint_battle",
    title: "Colour Battle",
    idea: "2–4 team balls bounce around a grid, painting every enemy tile they hit. Live score bars, and the winner is announced at the end with confetti.",
    sound: "A plucked note for each painted tile (each team has its own notes), thuds when balls collide, a fanfare for the winner.",
    params: [
      { key: "teams", min: 2, max: 4, int: true, hint: "number of teams" },
      { key: "speed", min: 500, max: 1300, hint: "ball speed" },
      { key: "grid", min: 14, max: 34, int: true, hint: "tiles per side" },
    ],
  },
  {
    type: "orbit_rings",
    title: "Polyrhythm Rings",
    idea: "One dot per ring, each lapping a little faster than the last. Lines between the dots draw changing shapes, and at the end every dot lines up at the top.",
    sound: "A bell every time a dot passes the top (inner rings higher): a slowly shifting polyrhythm.",
    params: [
      { key: "rings", min: 6, max: 22, int: true, hint: "number of rings" },
      { key: "base", min: 4, max: 24, int: true, hint: "laps of the slowest ring in the scene" },
    ],
  },
];

SCENES.push(...NEW_SCENES);

export const SCENE_TYPES = SCENES.map((s) => s.type);
export const sceneInfo = (type: string) => SCENES.find((s) => s.type === type) ?? null;

export const PALETTES: { name: string; label: string; colors: string[]; bg: string }[] = [
  { name: "neon", label: "Neon", bg: "#0b0b1a", colors: ["#ff3cac", "#00f5d4", "#fee440", "#9b5de5", "#00bbf9"] },
  { name: "pastel", label: "Pastel (light)", bg: "#fdf6ec", colors: ["#ff8fa3", "#ffb86b", "#8fd694", "#6cc7e0", "#b89cff"] },
  { name: "sunset", label: "Sunset", bg: "#1b0a24", colors: ["#f72585", "#ff7b00", "#ffb700", "#ffd60a", "#ff5d8f"] },
  { name: "ocean", label: "Ocean", bg: "#03111f", colors: ["#00b4d8", "#48cae4", "#90e0ef", "#00f5d4", "#3a86ff"] },
  { name: "candy", label: "Candy", bg: "#140a1f", colors: ["#ff006e", "#fb5607", "#ffbe0b", "#8338ec", "#3a86ff"] },
  { name: "forest", label: "Forest", bg: "#07140d", colors: ["#80ed99", "#57cc99", "#38a3a5", "#ffd166", "#f4a261"] },
  { name: "gold", label: "Gold", bg: "#0d0b07", colors: ["#ffd700", "#ffcc33", "#f5b700", "#e6c35c", "#fff1a8"] },
  { name: "rainbow", label: "Rainbow", bg: "#0a0a10", colors: ["#ff595e", "#ffca3a", "#8ac926", "#1982c4", "#6a4c93"] },
];
export const PALETTE_NAMES = PALETTES.map((p) => p.name);
export const KEYS = ["C", "D", "E", "F", "G", "A"];

export type PlanScene = { type: string; title: string; seconds: number; palette: string; key: string; params: Record<string, unknown> };

export type Plan = {
  /** The prompt Rahul approves: the whole video in plain words */
  prompt: string;
  title: string;
  description: string;
  tags: string[];
  /** Shown big at the start of the video */
  intro_text: string;
  /** 2–4 big words on the thumbnail */
  thumbnail_text: string;
  /** What Canva is asked to draw */
  thumbnail_brief: string;
  scenes: PlanScene[];
};

/** Intro + ending + channel promo around the scenes (run.py INTRO + OUTRO + promo.py PROMO). */
export const FRAME_SECONDS = 20;

const num = (v: unknown, d: number) => (typeof v === "number" && Number.isFinite(v) ? v : typeof v === "string" && v.trim() && Number.isFinite(Number(v)) ? Number(v) : d);

/** Cleans a plan from Claude (or an edit): known scenes only, params within range, lengths adding up. */
export function cleanPlan(raw: Partial<Plan>, minutes: number, allowed: string[]): { plan: Plan; problems: string[] } {
  const problems: string[] = [];
  const allow = new Set(allowed.length ? allowed : SCENE_TYPES);
  const scenes: PlanScene[] = [];
  for (const s of raw.scenes ?? []) {
    const info = sceneInfo(String(s?.type ?? ""));
    if (!info || !allow.has(info.type)) {
      problems.push(`left out an unknown scene "${String(s?.type)}"`);
      continue;
    }
    const params: Record<string, unknown> = {};
    const given = (s.params ?? {}) as Record<string, unknown>;
    for (const p of info.params) {
      const v = given[p.key];
      if (v == null) continue;
      if ("options" in p) {
        if (p.many) {
          const list = (Array.isArray(v) ? v : String(v).split(/[,\s]+/)).map(String).filter((x) => p.options.includes(x));
          if (list.length) params[p.key] = [...new Set(list)].slice(0, p.key === "shapes" ? 3 : 7);
        } else if (p.options.includes(String(v))) params[p.key] = String(v);
      } else {
        let n = Math.min(p.max, Math.max(p.min, num(v, (p.min + p.max) / 2)));
        if (p.int) n = Math.round(n);
        params[p.key] = n;
      }
    }
    scenes.push({
      type: info.type,
      title: String(s.title || info.title).replace(/[<>]/g, "").trim().slice(0, 32) || info.title,
      seconds: Math.min(110, Math.max(30, num(s.seconds, 60))),
      palette: PALETTE_NAMES.includes(String(s.palette)) ? String(s.palette) : PALETTE_NAMES[scenes.length % PALETTE_NAMES.length]!,
      key: KEYS.includes(String(s.key)) ? String(s.key) : KEYS[scenes.length % KEYS.length]!,
      params,
    });
  }
  if (scenes.length < 3) problems.push("the plan needs at least 3 scenes");
  // stretch / shrink the scenes so the video is the length Rahul set
  const want = minutes * 60 - FRAME_SECONDS;
  const sum = scenes.reduce((a, s) => a + s.seconds, 0);
  if (sum > 0 && Math.abs(sum - want) > 5) {
    const k = want / sum;
    for (const s of scenes) s.seconds = Math.round(Math.min(110, Math.max(30, s.seconds * k)));
  }
  const tags = (Array.isArray(raw.tags) ? raw.tags : String(raw.tags ?? "").split(","))
    .map((t) => String(t).replace(/[<>#]/g, "").trim())
    .filter(Boolean)
    .slice(0, 18);
  const plan: Plan = {
    prompt: String(raw.prompt ?? "").trim().slice(0, 4000),
    title: String(raw.title ?? "").replace(/[<>]/g, "").trim().slice(0, 100),
    description: String(raw.description ?? "").replace(/[<>]/g, "").trim().slice(0, 4500),
    tags,
    intro_text: String(raw.intro_text ?? raw.title ?? "").replace(/[<>]/g, "").trim().slice(0, 60),
    thumbnail_text: String(raw.thumbnail_text ?? "").replace(/[<>]/g, "").trim().slice(0, 40),
    thumbnail_brief: String(raw.thumbnail_brief ?? "").trim().slice(0, 1500),
    scenes,
  };
  if (!plan.title) problems.push("no title");
  return { plan, problems };
}

export const planSeconds = (p: Plan) => p.scenes.reduce((a, s) => a + s.seconds, 0) + FRAME_SECONDS;
