"""The 9-second channel promo at the very end of every video.

Left: the channel logo plays out: the ring draws itself, the ball drops in, bounces off the wall
three times (a note and a ripple each time) and escapes through the gap, landing exactly where it
sits in the logo; then the channel name, the tagline and a Subscribe button pop in.
Right: four small live tiles of other scenes ("more like this"), popping in one by one.
Then (from 4.6 s) a video wall: the logo + name + button slide into the middle column, the tiles
glide to the sides and two more pop in: six live scenes around the logo, now with their own soft
collision sounds, until the fade to black.
The art matches src/Satisfying videos/brand/make_logo.py.
"""
import math

import cairo
import numpy as np

from common import DH, DW, Palette, ease_in_out, ease_out_back, text, text_width
from scenes import SCENES
from sound import note

PROMO = 9.0

BG_IN, BG_MID, BG_OUT = (0.20, 0.07, 0.36), (0.09, 0.04, 0.20), (0.03, 0.03, 0.08)
CYAN, PINK, YELLOW, PURPLE = (0.0, 0.96, 0.83), (1.0, 0.24, 0.67), (1.0, 0.89, 0.25), (0.61, 0.36, 0.90)
RED = (1.0, 0.0, 0.2)

TAGLINE = "A new satisfying video every day"

# logo timing (seconds into the promo)
T_RING = (0.15, 0.85)  # ring draws itself
T_DROP = 0.55  # ball appears at the centre
T_HITS = (0.95, 1.32, 1.69)  # wall bounces
T_OUT = 2.10  # ball lands outside the gap
T_NAME, T_TAG, T_SUB = 2.05, 2.35, 2.70
T_TILES = (0.80, 1.05, 1.30, 1.55)

TILE_W, TILE_H, GAP = 420, 236, 28
TILES_X, TILES_Y = 990, 330

# the video wall: 3 columns x 3 rows of 16:9 cells, the middle column holds the logo
T_WALL = (4.6, 5.4)  # the move into the wall
T_NEW = (5.25, 5.5)  # the two extra tiles
T_SOUND = 5.6  # tiles' own sounds from here
CELL_W, CELL_H, CELL_GAP = 544, 306, 26
WALL_X, WALL_Y = (DW - 3 * CELL_W - 2 * CELL_GAP) / 2, (DH - 3 * CELL_H - 2 * CELL_GAP) / 2
# (column, row) for tiles 0..5; tiles 0-3 come from the 2x2 grid, 4-5 are new
SLOTS = [(2, 0), (2, 1), (0, 1), (2, 2), (0, 0), (0, 2)]
LOGO_FROM, LOGO_TO, LOGO_SCALE = (520, 545), (DW / 2, DH / 2), 0.70


def clamp01(x):
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def glow_dot(ctx, x, y, r, rgb, a=1.0, glow=2.6):
    if a <= 0:
        return
    g = cairo.RadialGradient(x, y, r * 0.3, x, y, r * glow)
    g.add_color_stop_rgba(0, *rgb, 0.55 * a)
    g.add_color_stop_rgba(1, *rgb, 0)
    ctx.set_source(g)
    ctx.new_path()
    ctx.arc(x, y, r * glow, 0, math.tau)
    ctx.fill()
    ctx.set_source_rgba(*rgb, a)
    ctx.arc(x, y, r, 0, math.tau)
    ctx.fill()


def glossy_ball(ctx, x, y, r, rgb):
    g = cairo.RadialGradient(x, y, r * 0.8, x, y, r * 2.4)
    g.add_color_stop_rgba(0, *rgb, 0.6)
    g.add_color_stop_rgba(1, *rgb, 0)
    ctx.set_source(g)
    ctx.new_path()
    ctx.arc(x, y, r * 2.4, 0, math.tau)
    ctx.fill()
    hi = tuple(min(1, c + 0.35) for c in rgb)
    lo = tuple(c * 0.62 for c in rgb)
    g = cairo.RadialGradient(x - r * 0.35, y - r * 0.4, r * 0.1, x, y, r * 1.05)
    g.add_color_stop_rgb(0, *hi)
    g.add_color_stop_rgb(0.55, *rgb)
    g.add_color_stop_rgb(1, *lo)
    ctx.set_source(g)
    ctx.arc(x, y, r, 0, math.tau)
    ctx.fill()
    ctx.save()
    ctx.translate(x - r * 0.38, y - r * 0.45)
    ctx.rotate(-0.6)
    ctx.scale(r * 0.34, r * 0.2)
    ctx.arc(0, 0, 1, 0, math.tau)
    ctx.restore()
    ctx.set_source_rgba(1, 1, 1, 0.75)
    ctx.fill()


def rounded(ctx, x, y, w, h, r):
    ctx.new_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    ctx.close_path()


class Promo:
    def __init__(self, channel, key, seed, emit, allowed=None):
        """emit(t, kind, freq, gain, pan) adds a sound at promo time t."""
        self.channel = (channel or "").strip()
        self.key = key or "C"
        self.emit = emit
        rng = np.random.default_rng(seed * 31 + 5)
        # the logo, a bit higher when there is no name under it
        self.cx, self.cy = 520, 400 if self.channel else 470
        self.R = 190
        self.lw = self.R * 0.105
        self.gap_mid = -math.pi / 4
        self.gap = math.radians(44)
        inner = self.R - self.lw / 2 - self.R * 0.04
        hits = [math.radians(d) for d in (115, 15, 185)]
        self.hit_angles = hits
        self.hits = [(self.cx + inner * math.cos(a), self.cy + inner * math.sin(a)) for a in hits]
        out = self.R * 1.30
        self.ball_end = (self.cx + out * math.cos(self.gap_mid), self.cy + out * math.sin(self.gap_mid))
        # path keyframes (time, point)
        self.keys = [(T_DROP, (self.cx, self.cy))] + list(zip(T_HITS, self.hits)) + [(T_OUT, self.ball_end)]
        # sounds: notes on the bounces, a chime on the escape, pops for the tiles and the button
        for i, t in enumerate(T_HITS):
            x = self.hits[i][0]
            self.emit(t, "marimba", note(self.key, 7 + 2 * i), 0.9, self._pan(x))
        self.emit(T_OUT - 0.05, "bell", note(self.key, 12), 0.55, 0.0)
        self.emit(T_OUT + 0.06, "glass", note(self.key, 14), 0.5, 0.2)
        for i, t in enumerate(T_TILES):
            self.emit(t, "pop", note(self.key, 10 + i), 0.45, 0.45)
        self.emit(T_SUB, "pop", note(self.key, 16), 0.7, -0.4)
        self.emit(T_SUB + 0.02, "tick", note(self.key, 19), 0.5, -0.4)
        self.emit(T_WALL[0] - 0.1, "whoosh", 1, 0.8, 0.0)
        for i, t in enumerate(T_NEW):
            self.emit(t, "pop", note(self.key, 14 + i), 0.45, -0.45)
        # four teaser tiles: other scene types, different palettes, already mid-way through
        first8 = ["ring_escape", "grow_ball", "galton", "pendulum_wave", "bubble_pop", "circle_pack", "paint_battle", "orbit_rings"]
        types = [t for t in (allowed or first8) if t in SCENES] or first8
        if len(types) < 4:
            types = list(SCENES)
        pick = list(rng.choice(types, size=min(6, len(types)), replace=False))
        pals = list(rng.permutation(["neon", "sunset", "ocean", "candy", "forest", "gold", "rainbow"]))[:6]
        self.tiles = []
        self.sound_on = False
        for i, (tp, pn) in enumerate(zip(pick, pals)):
            pal = Palette(str(pn))
            col = SLOTS[i][0]
            tile = {"offset": 0.0}

            def tile_emit(lt, kind, fr, gain, pan, _tile=tile, _pan=-0.55 if col == 0 else 0.55):
                if self.sound_on:
                    self.emit(lt + _tile["offset"], kind, fr, gain * 0.3, _pan, True)

            sc = SCENES[str(tp)](20.0, np.random.default_rng(seed * 101 + i), pal, self.key, {}, tile_emit)
            warm = 6.0
            dt = 1 / 60
            t = 0.0
            while t < warm:
                sc.step(t, dt)
                t += dt
            tile.update({"scene": sc, "pal": pal, "t": warm, "title": sc.title})
            self.tiles.append(tile)

    @staticmethod
    def _pan(x):
        return max(-0.7, min(0.7, (x / DW * 2 - 1) * 0.7))

    # ---------------------------------------------------------------- drawing
    def background(self, ctx, t):
        g = cairo.RadialGradient(DW * 0.42, DH * 0.48, 0, DW * 0.42, DH * 0.48, DW * 0.65)
        g.add_color_stop_rgb(0, *BG_IN)
        g.add_color_stop_rgb(0.55, *BG_MID)
        g.add_color_stop_rgb(1, *BG_OUT)
        ctx.set_source(g)
        ctx.rectangle(0, 0, DW, DH)
        ctx.fill()
        # slow twinkling dust
        rnd = np.random.default_rng(3)
        cols = (CYAN, PINK, YELLOW, PURPLE)
        for k in range(60):
            x, y = rnd.uniform(0, DW), rnd.uniform(0, DH)
            ph = rnd.uniform(0, math.tau)
            a = 0.12 + 0.18 * (0.5 + 0.5 * math.sin(t * 2.2 + ph))
            glow_dot(ctx, x, y + -8 * t, rnd.uniform(1.5, 4.5), cols[k % 4], a, glow=2.2)

    def ball_at(self, t):
        ks = self.keys
        if t <= ks[0][0]:
            return ks[0][1]
        for (t0, p0), (t1, p1) in zip(ks, ks[1:]):
            if t <= t1:
                u = (t - t0) / (t1 - t0)
                if t1 == T_OUT:
                    u = 1 - (1 - u) ** 2.2  # glides out and settles
                return (p0[0] + (p1[0] - p0[0]) * u, p0[1] + (p1[1] - p0[1]) * u)
        return ks[-1][1]

    def logo(self, ctx, t):
        cx, cy, R, lw = self.cx, self.cy, self.R, self.lw
        a0 = self.gap_mid + self.gap / 2
        a1 = self.gap_mid - self.gap / 2 + math.tau
        u = ease_in_out(clamp01((t - T_RING[0]) / (T_RING[1] - T_RING[0])))
        if u > 0:
            end = a0 + (a1 - a0) * u
            ctx.set_line_cap(cairo.LINE_CAP_ROUND)
            for width, alpha in ((lw * 3.2, 0.10), (lw * 2.0, 0.18)):
                ctx.new_path()
                ctx.set_line_width(width)
                ctx.set_source_rgba(*CYAN, alpha)
                ctx.arc(cx, cy, R, a0, end)
                ctx.stroke()
            lin = cairo.LinearGradient(cx - R, cy + R, cx + R, cy - R)
            lin.add_color_stop_rgb(0, *PINK)
            lin.add_color_stop_rgb(0.5, *PURPLE)
            lin.add_color_stop_rgb(1, *CYAN)
            ctx.new_path()
            ctx.set_source(lin)
            ctx.set_line_width(lw)
            ctx.arc(cx, cy, R, a0, end)
            ctx.stroke()

        # trail dots appear as the ball passes them (from the first bounce on, as in the logo)
        path = self.hits + [self.ball_end]
        times = list(T_HITS) + [T_OUT]
        n = len(path) - 1
        for i in range(n):
            (x0, y0), (x1, y1) = path[i], path[i + 1]
            for k in range(9):
                s = k / 9
                f = (i + s) / n
                # when does the ball pass this dot?
                tp = times[i] + (times[i + 1] - times[i]) * (s if i < n - 1 else 1 - (1 - s) ** (1 / 2.2))
                if t < tp:
                    continue
                pop = clamp01((t - tp) / 0.12)
                glow_dot(ctx, x0 + (x1 - x0) * s, y0 + (y1 - y0) * s, R * (0.012 + 0.020 * f) * (0.6 + 0.4 * pop), (1, 1, 1), (0.15 + 0.55 * f) * pop, glow=1.8)

        # bounce marks: an expanding ripple, then the logo's little sound arcs
        cols = [PINK, YELLOW, CYAN]
        for i, ((x, y), a, th) in enumerate(zip(self.hits, self.hit_angles, T_HITS)):
            if t < th:
                continue
            c = cols[i % 3]
            age = t - th
            if age < 0.6:
                ctx.new_path()
                ctx.set_source_rgba(*c, 0.8 * (1 - age / 0.6))
                ctx.set_line_width(4)
                ctx.arc(x, y, 10 + age * 160, 0, math.tau)
                ctx.stroke()
            f = (i + 1) / 3
            pop = ease_out_back(clamp01(age / 0.25))
            for j, rr in enumerate((0.07, 0.12)):
                ctx.new_path()
                ctx.set_source_rgba(*c, (0.85 - 0.35 * j) * (0.45 + 0.55 * f) * clamp01(age / 0.15))
                ctx.set_line_width(R * 0.018)
                ctx.arc(x, y, R * rr * pop, a + math.pi - 0.95, a + math.pi + 0.95)
                ctx.stroke()
            glow_dot(ctx, x, y, R * 0.035 * pop, c, 0.6 + 0.4 * f)

        if t >= T_DROP:
            bx, by = self.ball_at(t)
            grow = ease_out_back(clamp01((t - T_DROP) / 0.3))
            # squash a little on each hit
            sq = 1.0
            for th in T_HITS:
                if 0 <= t - th < 0.12:
                    sq = 1 - 0.18 * math.sin(math.pi * (t - th) / 0.12)
            glossy_ball(ctx, bx, by, R * 0.19 * grow * sq, YELLOW)

    def words(self, ctx, t):
        cx = self.cx
        y = self.cy + self.R + 140
        if self.channel:
            a = clamp01((t - T_NAME) / 0.35)
            if a > 0:
                name = self.channel.upper()
                size = 92
                while text_width(ctx, name, size) > 860 and size > 40:
                    size -= 4
                text(ctx, name, cx, y + 30 * (1 - ease_in_out(a)), size, (1, 1, 1), a)
            y += 80
        else:
            y -= 20
        a = clamp01((t - T_TAG) / 0.35)
        if a > 0:
            text(ctx, TAGLINE, cx, y + 20 * (1 - ease_in_out(a)), 38, (1, 1, 1), 0.8 * a, bold=False)
        if t >= T_SUB:
            s = ease_out_back(clamp01((t - T_SUB) / 0.35))
            w, h = 360, 78
            # a gentle pulse once it is there
            p = 1 + 0.035 * math.sin(max(0.0, t - T_SUB - 0.4) * 6) if t > T_SUB + 0.4 else 1
            ctx.save()
            ctx.translate(cx, y + 95)
            ctx.scale(s * p, s * p)
            g = cairo.RadialGradient(0, 0, 10, 0, 0, w * 0.75)
            g.add_color_stop_rgba(0, *RED, 0.35)
            g.add_color_stop_rgba(1, *RED, 0)
            ctx.set_source(g)
            ctx.rectangle(-w, -w * 0.6, 2 * w, 1.2 * w)
            ctx.fill()
            rounded(ctx, -w / 2, -h / 2, w, h, h / 2)
            ctx.set_source_rgb(*RED)
            ctx.fill()
            text(ctx, "SUBSCRIBE", 0, 0, 36, (1, 1, 1))
            ctx.restore()

    def wall_u(self, t):
        return ease_in_out(clamp01((t - T_WALL[0]) / (T_WALL[1] - T_WALL[0])))

    def tile_rect(self, i, u):
        col, row = SLOTS[i]
        nx, ny = WALL_X + col * (CELL_W + CELL_GAP), WALL_Y + row * (CELL_H + CELL_GAP)
        if i >= 4:
            return nx, ny, CELL_W, CELL_H, 1.0
        ox, oy = TILES_X + (i % 2) * (TILE_W + GAP), TILES_Y + (i // 2) * (TILE_H + GAP)
        if col == 0:
            # going to the far side: fade out here, fade in there (never slides across the logo)
            if u < 0.5:
                return ox, oy, TILE_W, TILE_H, 1 - 2 * u
            return nx, ny, CELL_W, CELL_H, 2 * u - 1
        return ox + (nx - ox) * u, oy + (ny - oy) * u, TILE_W + (CELL_W - TILE_W) * u, TILE_H + (CELL_H - TILE_H) * u, 1.0

    def tile_grid(self, ctx, t, dt):
        u = self.wall_u(t)
        self.sound_on = t >= T_SOUND
        a_head = clamp01((t - T_TILES[0] + 0.2) / 0.4) * (1 - clamp01(u * 2.5))
        if a_head > 0:
            text(ctx, "More like this on the channel", TILES_X, TILES_Y - 52, 40, (1, 1, 1), 0.9 * a_head, align="left")
        for i, tile in enumerate(self.tiles):
            sc = tile["scene"]
            tile["offset"] = t - tile["t"]  # scene time -> promo time, for its sounds
            sc.step(tile["t"], dt)
            tile["t"] += dt
            ta = T_TILES[i] if i < 4 else T_NEW[i - 4]
            if t < ta:
                continue
            s = 0.82 + 0.18 * ease_out_back(clamp01((t - ta) / 0.35))
            a = clamp01((t - ta) / 0.2)
            x, y, w, h, fade = self.tile_rect(i, u)
            a *= fade
            if a <= 0:
                continue
            k = w / DW
            ctx.save()
            ctx.translate(x + w / 2, y + h / 2)
            ctx.scale(s, s)
            ctx.translate(-w / 2, -h / 2)
            ctx.push_group()
            rounded(ctx, 0, 0, w, h, 18)
            ctx.clip()
            ctx.save()
            ctx.scale(k, k)
            pal = tile["pal"]
            g = cairo.LinearGradient(0, 0, 0, DH)
            g.add_color_stop_rgb(0, *pal.bg[0])
            g.add_color_stop_rgb(1, *pal.bg[1])
            ctx.set_source(g)
            ctx.paint()
            sc.draw(ctx, tile["t"])
            ctx.restore()
            cap = h * 0.19
            ctx.rectangle(0, h - cap, w, cap)
            ctx.set_source_rgba(0, 0, 0, 0.45)
            ctx.fill()
            text(ctx, tile["title"], cap * 0.36, h - cap / 2, cap * 0.5, (1, 1, 1), 0.95, align="left")
            ctx.reset_clip()
            rounded(ctx, 0, 0, w, h, 18)
            ctx.set_source_rgba(1, 1, 1, 0.22)
            ctx.set_line_width(2)
            ctx.stroke()
            ctx.pop_group_to_source()
            ctx.paint_with_alpha(a)
            ctx.restore()

    def draw(self, ctx, t, dt):
        self.background(ctx, t)
        self.tile_grid(ctx, t, dt)
        # the logo group slides into the middle column of the wall
        u = self.wall_u(t)
        sc = 1 + (LOGO_SCALE - 1) * u
        ctx.save()
        ctx.translate(LOGO_FROM[0] + (LOGO_TO[0] - LOGO_FROM[0]) * u, LOGO_FROM[1] + (LOGO_TO[1] - LOGO_FROM[1]) * u)
        ctx.scale(sc, sc)
        ctx.translate(-LOGO_FROM[0], -LOGO_FROM[1])
        self.logo(ctx, t)
        self.words(ctx, t)
        ctx.restore()
        # fade in from the ending card, fade out to black at the very end
        a = max(1 - t / 0.3, (t - (PROMO - 0.4)) / 0.4)
        if a > 0:
            ctx.rectangle(0, 0, DW, DH)
            ctx.set_source_rgba(0, 0, 0, min(1.0, a))
            ctx.fill()
