# Flag Flash: video design spec

Final design decisions for the Flag Flash videos (YouTube Shorts 9:16 and YouTube 16:9).
Live wireframe: https://claude.ai/artifact/KGTHTa4a2dWYumxFShuw72 (the file `flag-flash-wireframes.html` is the same page).
Sizes below are in `cqw` = 1% of the frame width, so they work for both formats (1080 px wide Short: 1 cqw = 10.8 px; 1920 px wide YouTube: 1 cqw = 19.2 px).

## 1. Formats and the Shorts safe area

| | Short 9:16 | YouTube 16:9 |
|---|---|---|
| Content area (padding top / right / bottom / left) | 5 / 17 / 45 / 4 cqw | 3 / 5 / 3 / 5 cqw (Find screens: 2.2 / 4 / 2 / 4) |
| Keep clear | right button strip (right 15%, from 38% to 80% of the height) and bottom caption area (bottom 20%) | nothing |

On Shorts, all text, flags, tile numbers, the timer bar and score cards stay inside the content area. Only decoration (background, stickers) goes into the button and caption zones.

## 2. Theme per stage

Each stage has its own background, matched to its name. All five levels of a stage share it.

| Stage | Levels | Theme | Background | Highlight (`hi`) | Outline ink (`ink`) | Decoration |
|---|---|---|---|---|---|---|
| 1 Take-off | 1–5 | Sky adventure | linear #1e8fe8 → #58bdfb → #b5e9ff | #ffd23f | #0b3a66 | sun top-right, 4 drifting clouds, two green hills (#67cf5f, #43b04f), paper plane with dashed trail |
| 2 Jet Stream | 6–10 | Sunset burst | radial #ffb35e → #ff5f6d → #c2185b | #fff06a | #5a1030 | slowly turning white sunburst, spotlight, confetti, faint "?" marks, vignette |
| 3 Open Seas | 11–15 | Open sea | radial #46dccd → #0e9aa7 → #05606e | #ffd84d | #053a40 | dot grid, large turning gold globe (outline), two rolling wave bands at the bottom |
| 4 Turbo City | 16–20 | Neon arcade | linear #07041a → #170a3f → #3b0d5e | #ffe14d | #07041a | stars, striped synthwave sun (yellow → orange → pink), moving neon grid floor (pink and cyan lines) |
| 5 Mirror Maze | 21–25 | Chaos Creators | radial #6c34d6 → #3d168a → #1b1035 | #ffc93c | #1b1035 | gold-tinted sunburst, confetti (#ffc93c, #2ec4f1, #7be04a, #ff5da2), "?" marks, vignette |

Other looks that were explored but are not used: Chalkboard facts, Around the world.

## 3. Fonts (rotate by level)

Font = `[League Spartan, Fredoka, Poppins][(level - 1) % 3]`. Level 1 is League Spartan, 2 is Fredoka, 3 is Poppins, 4 is League Spartan again, and so on. The whole level uses that family.

| Font | Titles and numbers | Small text |
|---|---|---|
| League Spartan | 900 | 600 |
| Fredoka | 700 | 600 |
| Poppins | 800 | 600 |

Title style: fill colour, a thick outline in the stage `ink` drawn behind the fill, and a hard drop shadow in `ink` straight down (offset about 1.3 × the outline width).

| Text | Short | YouTube | Outline |
|---|---|---|---|
| Level name (big title, `hi` colour) | 10.5 cqw | 6.4 cqw | 1.5 / 0.8 cqw |
| Screen headings (white) | 7 cqw | 3.6 cqw | 1.3 / 0.65 cqw |
| "FIND THE **N** FLAGS!" (N in `hi`) | 6.6 cqw | 3.6 cqw | 1.3 / 0.65 cqw |
| Small lines | 3.8 cqw | 1.9 cqw | none |

## 4. Always on screen

**Level coin** (top-left): a gold coin (radial #fff7b0 → `hi` → darker gold) with a white rim and an `ink` outline. The level number is white with an `ink` outline, and a "LEVEL" ribbon in `ink` sits under it. A white sunburst spins behind it, the coin bobs gently, and a shine sweeps across it every 3.2 s. Size: 16 cqw (Short), 8.6 cqw (YouTube).

**Stickers** (the same five on every frame and theme). Each has a white die-cut border and a soft shadow, and they bob gently.

| Sticker | Motion | Short spot (left %, top %, width) | YouTube spot |
|---|---|---|---|
| Earth | continents scroll round the globe (14 s loop) | 71, 75.5, 20 cqw | 90.6, 62, 8.5 cqw |
| Desk globe | continents scroll (18 s loop) | 83.5, 41, 14 cqw | 1.2, 44, 7.6 cqw |
| World map | dashed route marches, pin hops | 5, 76.5, 25 cqw | 0.8, 77, 9 cqw |
| Plane | flies a small loop and banks (7 s) | 84.5, 60, 12 cqw | 1.6, 27, 6.5 cqw |
| Compass | needle swings and settles, body wobbles (5 s) | 44, 77.5, 12 cqw | 92, 20, 6 cqw |

On Shorts the earth, map and compass sit across the top edge of the caption area: partly above the line, never fully inside it. Rahul may fine-tune these spots in the wireframe (drag to move); confirm the final spots from his screenshot.

## 5. Screens

1. **Title and level** (Short 3 s, YouTube 5 s): "FLAG FLASH" pill, "STAGE n · NAME", the level name as the big title, a 5-stop route with the current stage highlighted, and the level theme.
2. **How to play** (Short one card 5 s, YouTube three steps 12 s): three step cards (watch N flags, find N in a grid of G, S seconds to search), which pop in one by one.
3. **Remember the flags** (show × seconds per flag): "REMEMBER THIS FLAG!", then one big flag (Short 94% of the content width, YouTube 50% of the frame width) that waves with a moving sheen. Progress dots and an "i / N" pill sit under it. A 3-2-1 countdown comes before this screen.
4. **Find them** (search seconds): the heading at the top, then the flag grid as large as fits, then the timer bar at the bottom. The timer is a number in a circle plus a bar that empties; both turn red for the last 5 s. Each tile has its number at the bottom-left. The grid picks the column count that gives the biggest tiles. Content area for the grid: Short 79 × 94 cqw with a 2.2 cqw gap; YouTube 80 × 39 cqw with a 1.5 cqw gap. Tiles are 3:2 with a white border.
5. **Reveal**: "LET'S SEE!" with the same grid. The hidden flags pop out one by one (green glow, a "N · COUNTRY" tag and a chime), the others dim, and an "N hidden flags" pill sits at the bottom.
   - 5b (Mirror Maze only): the twin explainer shows the look-alike pair side by side with the difference circled.
6. **Score, stamp and next level** (Short 6 s, YouTube 12 s): the passport stamp (below) slams down, then three score cards slide in one by one (★★★ Flag Legend! N/N, ★★ Great memory!, ★ Nice try! 1+), then a "NEXT: LEVEL n+1 · NAME" pill.

## 6. Passport stamp (design A, gold)

- Outer ring: red #e23a3a, with a thin metallic gold rim inside it.
- Band: cream #fff4d8 with a dashed red line and ring text in red: `FLAG FLASH ★ CONTINENT ★ STAGE NAME ★`.
- Centre: shining metallic gold (gradient #fff7c4 → #ffd54a → #d89a00 → #ffe27a → #b37400), a thin red edge and a light inner line.
- Continent silhouette in dark gold (28% opacity) behind the text.
- "LEVEL" in dark brown #5a3a00. The level number is white with a dark gold outline (#7a4a00).
- "CLEARED" ribbon in green #16a34a with a white edge, tilted -6°.
- Motion: it slams down (scales from 2.6× and rotates in, overshoots, then settles at -14°), a golden ink ring bursts out, a white glint sweeps across the gold, and four sparkles twinkle around it.
- Continent: the level's own region where the theme names one (4 Europe, 5 Asia, 9 North America, 12 Africa, 14 Asia, 18 Europe, 19 South America). Other levels use one of Africa, Asia, Europe, North America, South America or Australia, picked from the level number (`(n × 5 + 3) % 6` in that order), so each level always has the same continent. The silhouettes in the wireframe are simplified; use real outlines in the final video.

## 7. Timing model

From the first three Flag Flash videos: round seconds = 13.5 + shown × seconds per flag + search seconds + 1.9 × flags to find.
- **Short:** 9 s intro, then one round, then 6 s ending.
- **YouTube:** 21 s intro, then an optional warm-up round from an earlier level, then the level round twice, then a 12 s ending. Each round on YouTube gets a 2.5 s banner.
