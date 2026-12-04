"""The scenes of a Satisfying video. Each scene is a small simulation:

    step(t, dt)  advances the physics from scene time t by dt (sub-stepped), calling self.sound()
                 at the exact moment of every bounce / pop, so the audio is in sync;
    draw(ctx, t) draws the current state (1920x1080 design space);
    hud()        an optional counter shown top-right ("Balls: 128").

Params come from the approved plan; every one is clamped here, so a bad value can't break a render.
"""
import math

import cairo
import numpy as np
from scipy.ndimage import distance_transform_edt

from common import DH, DW, TAU, Palette, Particles, circle, clamp01, darker, ease_in_out, ease_out_back, glossy, hue_name, lighter, ring, text
from sound import note


def P(params, key, default, lo, hi, cast=float):
    try:
        v = cast(params.get(key, default))
    except (TypeError, ValueError):
        v = default
    return max(lo, min(hi, v))


class Scene:
    title = ""

    def __init__(self, dur, rng, pal: Palette, key, params, emit):
        self.dur = dur
        self.rng = rng
        self.pal = pal
        self.key = key
        self.params = params or {}
        self._emit = emit
        self.setup()

    def setup(self):
        pass

    def sound(self, t, kind, idx_or_freq, gain=1.0, x=None, freq=False):
        f = idx_or_freq if freq else note(self.key, idx_or_freq)
        pan = 0.0 if x is None else max(-0.7, min(0.7, (x / DW * 2 - 1) * 0.7))
        self._emit(t, kind, f, gain, pan)

    def step(self, t, dt):
        pass

    def draw(self, ctx, t):
        pass

    def hud(self):
        return None


def mmss(s):
    s = max(0, int(math.ceil(s)))
    return f"{s // 60}:{s % 60:02d}"


# =====================================================================================
# 1. Escape the ring: balls bounce inside a spinning ring with a gap; every ball that
#    escapes lets new ones in. At the end the ring breaks and everything falls out.
# =====================================================================================

class RingEscape(Scene):
    title = "Escape the Ring"

    def setup(self):
        p = self.params
        self.gap = math.radians(P(p, "gap_deg", 34, 18, 70))
        self.spin = P(p, "spin", 0.7, 0.15, 1.8) * (1 if self.rng.random() < 0.5 else -1)
        self.spawn = int(P(p, "spawn", 2, 1, 3, int))
        self.max = int(P(p, "max_balls", 300, 40, 500, int))
        self.r = P(p, "ball_r", 13, 7, 22)
        self.g = P(p, "gravity", 1300, 300, 2200)
        self.C = np.array([960.0, 560.0])
        self.R = 440.0
        self.angle = self.rng.random() * TAU
        self.pos = np.array([[960.0, 430.0]])
        self.vel = np.array([[self.rng.uniform(-350, 350), -150.0]])
        self.col = [0]
        self.next_col = 1
        self.falling = []  # [x, y, vx, vy, colour]
        self.escaped = 0
        self.melody = self._melody()
        self.note_i = 0
        self.broken_at = self.dur - 4.0
        self.broken = False
        self.parts = Particles(1200)
        self.flash = 0.0

    def _melody(self):
        idx, out = 8, []
        for _ in range(64):
            idx = int(min(17, max(5, idx + self.rng.choice([-2, -1, 1, 1, 2, 3, -3]))))
            out.append(idx)
        return out

    def _spawn(self, t, n):
        for _ in range(n):
            if len(self.pos) >= self.max:
                return
            a = self.rng.uniform(-math.pi, 0)
            sp = self.rng.uniform(250, 520)
            self.pos = np.vstack([self.pos, self.C + [self.rng.uniform(-30, 30), -60]])
            self.vel = np.vstack([self.vel, [math.cos(a) * sp, math.sin(a) * sp]])
            self.col.append(self.next_col)
            self.next_col += 1

    def step(self, t, dt):
        sub = 4
        h = dt / sub
        for k in range(sub):
            ts = t + k * h
            self.angle += self.spin * h
            if not self.broken and ts >= self.broken_at:
                self._break(ts)
            if len(self.pos):
                self.vel[:, 1] += self.g * h
                self.pos += self.vel * h
                d = self.pos - self.C
                dist = np.hypot(d[:, 0], d[:, 1]) + 1e-9
                if not self.broken:
                    rel = (np.arctan2(d[:, 1], d[:, 0]) - self.angle + math.pi) % TAU - math.pi
                    in_gap = np.abs(rel) < self.gap / 2
                    hit = (dist + self.r > self.R) & ~in_gap & (dist < self.R + self.r * 0.5)
                    if hit.any():
                        n = d[hit] / dist[hit, None]
                        self.pos[hit] = self.C + n * (self.R - self.r)
                        vn = np.sum(self.vel[hit] * n, 1)
                        out = vn > 0
                        v = self.vel[hit]
                        v[out] -= 2 * vn[out, None] * n[out]
                        tang = np.stack([-n[:, 1], n[:, 0]], 1)
                        v += tang * (self.spin * 40)
                        self.vel[hit] = v
                        for j in np.nonzero(hit)[0][:2]:
                            self.sound(ts, "marimba", self.melody[self.note_i % len(self.melody)], 0.55, x=self.pos[j, 0])
                            self.note_i += 1
                        self.flash = 1.0
                    gone = dist - self.r > self.R
                else:
                    gone = (self.pos[:, 1] > DH + 40) | (dist > self.R * 3)
                if gone.any():
                    idx = np.nonzero(gone)[0]
                    for j in idx:
                        if not self.broken:
                            self.falling.append([*self.pos[j], *self.vel[j], self.col[j]])
                            self.escaped += 1
                            self.sound(ts, "bell", 10 + (self.escaped % 8), 0.45, x=self.pos[j, 0])
                    keep = ~gone
                    self.pos, self.vel = self.pos[keep], self.vel[keep]
                    self.col = [c for c, kk in zip(self.col, keep) if kk]
                    if not self.broken:
                        self._spawn(ts, self.spawn * len(idx))
                        if len(self.pos) == 0:
                            self._spawn(ts, 1)
        for f in self.falling:
            f[3] += self.g * dt
            f[0] += f[2] * dt
            f[1] += f[3] * dt
        self.falling = [f for f in self.falling if f[1] < DH + 60 and -80 < f[0] < DW + 80][-400:]
        self.parts.step(dt)
        self.flash *= 0.9

    def _break(self, ts):
        self.broken = True
        for a in np.linspace(0, TAU, 48, endpoint=False):
            x, y = self.C + self.R * np.array([math.cos(a), math.sin(a)])
            self.parts.burst(x, y, self.pal.ink, 3, 380, 4, 1.6, self.rng)
        for i, s in enumerate((5, 7, 9, 12)):
            self.sound(ts + i * 0.06, "bell", s, 0.5)
        self.sound(ts, "thud", 55, 0.8, freq=True)

    def draw(self, ctx, t):
        if not self.broken:
            a0 = self.angle + self.gap / 2
            a1 = self.angle + TAU - self.gap / 2
            for w, al in ((26, 0.08 + 0.1 * self.flash), (10, 0.95)):
                ctx.new_path()
                ctx.arc(*self.C, self.R + 5, a0, a1)
                ctx.set_source_rgba(*self.pal.ink, al)
                ctx.set_line_width(w)
                ctx.set_line_cap(cairo.LINE_CAP_ROUND)
                ctx.stroke()
        many = len(self.pos) > 120
        for f in self.falling:
            circle(ctx, f[0], f[1], self.r, self.pal.color(int(f[4])), 0.55)
        for (x, y), c in zip(self.pos, self.col):
            if many:
                circle(ctx, x, y, self.r, self.pal.color(c))
            else:
                glossy(ctx, x, y, self.r, self.pal.color(c))
        self.parts.draw(ctx)

    def hud(self):
        return f"Balls: {len(self.pos)}   Escaped: {self.escaped}"


# =====================================================================================
# 2. Bounce & grow: one ball grows a little with every bounce until it fills the circle
#    and pops. Each bounce plays the next note up the scale.
# =====================================================================================

class GrowBall(Scene):
    title = "Bounce and Grow"

    def setup(self):
        p = self.params
        self.grow = P(p, "grow", 2.2, 0.8, 6)
        self.g = P(p, "gravity", 1200, 500, 2200)
        self.C = np.array([960.0, 545.0])
        self.R = 450.0
        self.parts = Particles(700)
        self.round = 0
        self.pops = 0
        self.imprints = []
        self.flash = 0.0
        self._reset(0)

    def _reset(self, t):
        self.r = 16.0
        self.pos = self.C + np.array([self.rng.uniform(-120, 120), -200.0])
        a = self.rng.uniform(0, TAU)
        self.vel = np.array([math.cos(a), math.sin(a)]) * 700
        self.colour = self.pal.color(self.round)
        self.bounces = 0
        self.trail = []
        self.pause_until = t + 0.6

    def step(self, t, dt):
        self.parts.step(dt)
        self.flash *= 0.88
        self.imprints = [m for m in self.imprints if t - m[3] < 1.2]
        if t < self.pause_until:
            return
        sub = 6
        h = dt / sub
        for k in range(sub):
            ts = t + k * h
            self.vel[1] += self.g * h
            self.pos += self.vel * h
            d = self.pos - self.C
            dist = math.hypot(*d) + 1e-9
            if dist + self.r > self.R:
                n = d / dist
                self.pos = self.C + n * (self.R - self.r)
                vn = float(np.dot(self.vel, n))
                if vn > 0:
                    self.vel -= 2 * vn * n
                    tang = np.array([-n[1], n[0]])
                    self.vel += tang * self.rng.uniform(-60, 60)
                    sp = math.hypot(*self.vel)
                    if sp < 650:
                        self.vel *= 650 / sp
                    self.r += self.grow
                    self.bounces += 1
                    self.flash = 1.0
                    hit = self.C + n * self.R
                    self.imprints.append([hit[0], hit[1], self.r, ts])
                    self.sound(ts, "marimba", 4 + self.bounces % 16, 0.7, x=hit[0])
                    if self.bounces % 10 == 0:
                        self.sound(ts, "glass", 9 + (self.bounces // 10) % 6, 0.35)
                if self.r >= self.R * 0.93:
                    self._pop(ts)
                    return
        self.trail.append((self.pos[0], self.pos[1], self.r))
        self.trail = self.trail[-16:]

    def _pop(self, ts):
        self.pops += 1
        for _ in range(3):
            self.parts.burst(*self.pos, self.colour, 40, 900, 10, 1.4, self.rng)
        self.sound(ts, "pop", 520, 0.9, freq=True)
        for i, s in enumerate((7, 9, 12, 14)):
            self.sound(ts + 0.05 * i, "bell", s, 0.45)
        self.round += 1
        self._reset(ts)

    def draw(self, ctx, t):
        ring(ctx, *self.C, self.R, self.pal.ink, 6, 0.85)
        if self.flash > 0.02:
            ring(ctx, *self.C, self.R + 8, self.colour, 14, 0.25 * self.flash)
        for x, y, r, t0 in self.imprints:
            k = 1 - (t - t0) / 1.2
            ring(ctx, x, y, 8 + (1 - k) * 40, self.colour, 3, 0.6 * k)
        if t >= self.pause_until or self.bounces:
            n = len(self.trail)
            for i, (x, y, r) in enumerate(self.trail):
                circle(ctx, x, y, r, self.colour, 0.05 + 0.18 * i / max(1, n))
            glossy(ctx, *self.pos, self.r, self.colour, glow=self.r < 200)
            ring(ctx, *self.pos, self.r, darker(self.colour, 0.3), 3, 0.8)
        self.parts.draw(ctx)

    def hud(self):
        return f"Bounces: {self.bounces}   Size: {int(100 * self.r / (self.R * 0.93))}%"


# =====================================================================================
# 3. Bean machine (Galton board): balls hop down through pegs and stack in bins into a
#    bell curve. Landing notes follow the bins, so the curve "plays" itself.
# =====================================================================================

class Galton(Scene):
    title = "The Bean Machine"

    def setup(self):
        p = self.params
        self.rows = int(P(p, "rows", 13, 9, 16, int))
        self.n = int(P(p, "balls", 420, 120, 520, int))
        self.by_bin = str(p.get("color_mode", "drop")) == "bin"
        self.dx, self.dy = 64.0, 38.0
        self.top = 150.0
        self.br = 7.0
        self.hop = 0.11
        self.g = 2600.0
        self.floor = 1060.0
        self.bins_top = self.top + self.rows * self.dy + 30
        cap_layers = int((self.floor - self.bins_top - 10) // (2 * self.br * 0.95))
        self.cap = cap_layers * 4
        rng = self.rng
        last_spawn = max(8.0, self.dur - 9.0)
        self.spawn = np.sort(rng.uniform(1.0, last_spawn, self.n))
        self.path = rng.random((self.n, self.rows)) < 0.5
        self.bin = self.path.sum(1)
        exit_t = self.spawn + self.rows * self.hop
        order = np.argsort(exit_t)
        counts = np.zeros(self.rows + 1, int)
        self.slot = np.full(self.n, -1)
        self.land = np.full(self.n, np.inf)
        self.target = np.zeros((self.n, 2))
        for i in order:
            b = self.bin[i]
            if counts[b] >= self.cap:
                continue
            s = counts[b]
            counts[b] += 1
            self.slot[i] = s
            layer, col = divmod(s, 4)
            x = self._binx(b) + (col - 1.5) * 2 * self.br + (self.br * 0.5 if layer % 2 else 0)
            y = self.floor - self.br - layer * 2 * self.br * 0.95
            self.target[i] = (x, y)
            y0 = self.top + (self.rows - 1) * self.dy + 12
            self.land[i] = exit_t[i] + math.sqrt(max(0.0, 2 * (y - y0) / self.g))
        self.colours = [self.pal.at(b / self.rows) if self.by_bin else self.pal.at(i / self.n) for i, b in enumerate(self.bin)]
        self.layer = None
        self.landed = 0
        self.next_land = 0
        self.land_order = np.argsort(self.land)
        self.peg_flash = {}
        self.hop_done = np.zeros(self.n, int)
        self.curve_at = self.dur - 5.5
        self.curve_sounded = False
        self.expected = np.array([math.comb(self.rows, b) for b in range(self.rows + 1)], float) / 2 ** self.rows * self.n

    def _binx(self, b):
        return 960 + (b - self.rows / 2) * self.dx

    def _peg(self, k, j):
        return 960 + (j - k / 2) * self.dx, self.top + k * self.dy

    def _pos(self, i, t):
        u = t - self.spawn[i]
        if u < 0:
            return None
        if u < 0.25:
            return 960.0, self.top - 70 + u / 0.25 * 52
        u -= 0.25
        k = int(u / self.hop)
        if k < self.rows:
            j = int(self.path[i, :k].sum())
            j2 = j + int(self.path[i, k])
            x0, y0 = self._peg(k, j)
            x1, y1 = self._peg(k + 1, j2) if k + 1 < self.rows else (self._binx(j2), y0 + self.dy)
            f = (u - k * self.hop) / self.hop
            x = x0 + (x1 - x0) * f
            y = (y0 - 12) + (y1 - y0) * f - 16 * 4 * f * (1 - f)
            return x, y
        if self.slot[i] < 0:
            return None
        y0 = self.top + (self.rows - 1) * self.dy + 12
        ft = u - self.rows * self.hop
        y = y0 + 0.5 * self.g * ft * ft
        tx, ty = self.target[i]
        return tx, min(y, ty)

    def step(self, t, dt):
        t1 = t + dt
        # peg clicks: each ball starting a hop in this frame
        u0 = t - self.spawn - 0.25
        u1 = t1 - self.spawn - 0.25
        k0 = np.floor(u0 / self.hop).astype(int)
        k1 = np.floor(u1 / self.hop).astype(int)
        for i in np.nonzero((k1 > k0) & (k1 >= 0) & (k1 < self.rows))[0][:6]:
            k = k1[i]
            j = int(self.path[i, :k].sum())
            x, _ = self._peg(k, j)
            self.peg_flash[(k, j)] = t1
            self.sound(self.spawn[i] + 0.25 + k * self.hop, "tick", 2600 - k * 90, 0.22, x=x, freq=True)
        while self.next_land < self.n and self.land[self.land_order[self.next_land]] <= t1:
            i = self.land_order[self.next_land]
            self.next_land += 1
            self._stack(i)
            self.landed += 1
            self.sound(self.land[i], "marimba", 3 + int(self.bin[i]), 0.5, x=self.target[i, 0])
        if not self.curve_sounded and t1 >= self.curve_at:
            self.curve_sounded = True
            for k, s in enumerate((5, 7, 9, 10, 12, 14, 15, 17)):
                self.sound(self.curve_at + k * 0.16, "bell", s, 0.4)

    def _stack(self, i):
        if self.layer is None:
            self.layer = cairo.ImageSurface(cairo.FORMAT_ARGB32, DW, DH)
        c = cairo.Context(self.layer)
        x, y = self.target[i]
        circle(c, x, y, self.br, self.colours[i])
        circle(c, x - 2, y - 2, self.br * 0.35, lighter(self.colours[i], 0.6), 0.6)

    def draw(self, ctx, t):
        ink = self.pal.ink
        # funnel
        ctx.new_path()
        ctx.move_to(900, self.top - 110)
        ctx.line_to(948, self.top - 40)
        ctx.move_to(1020, self.top - 110)
        ctx.line_to(972, self.top - 40)
        ctx.set_source_rgba(*ink, 0.6)
        ctx.set_line_width(4)
        ctx.stroke()
        for k in range(self.rows):
            for j in range(k + 1):
                x, y = self._peg(k, j)
                f = self.peg_flash.get((k, j))
                glow = max(0.0, 1 - (t - f) / 0.25) if f is not None else 0.0
                circle(ctx, x, y, 5 + 3 * glow, ink, 0.55 + 0.45 * glow)
        # bin walls
        ctx.set_source_rgba(*ink, 0.35)
        ctx.set_line_width(2)
        for b in range(self.rows + 2):
            x = self._binx(b) - self.dx / 2
            ctx.move_to(x, self.bins_top)
            ctx.line_to(x, self.floor)
        ctx.move_to(self._binx(0) - self.dx / 2, self.floor)
        ctx.line_to(self._binx(self.rows) + self.dx / 2, self.floor)
        ctx.stroke()
        if self.layer is not None:
            ctx.set_source_surface(self.layer, 0, 0)
            ctx.paint()
        lo = np.searchsorted(self.spawn, t - (0.25 + self.rows * self.hop + 1.0))
        hi = np.searchsorted(self.spawn, t)
        for i in range(lo, hi):
            if self.land[i] <= t:
                continue
            p = self._pos(i, t)
            if p:
                circle(ctx, p[0], p[1], self.br, self.colours[i])
        if t >= self.curve_at:
            f = ease_in_out((t - self.curve_at) / 1.6)
            pts = []
            for k in range(0, 201):
                b = k / 200 * self.rows
                x = self._binx(0) + b * self.dx
                mu, sd = self.rows / 2, math.sqrt(self.rows) / 2
                e = self.n / (sd * math.sqrt(TAU)) * math.exp(-((b - mu) ** 2) / (2 * sd * sd))
                layers = e / 4
                y = self.floor - layers * 2 * self.br * 0.95 - 6
                pts.append((x, y))
            m = max(2, int(len(pts) * f))
            ctx.new_path()
            ctx.move_to(*pts[0])
            for p in pts[1:m]:
                ctx.line_to(*p)
            ctx.set_source_rgba(*ink, 0.9)
            ctx.set_line_width(5)
            ctx.stroke()

    def hud(self):
        return f"Balls: {self.landed} / {self.n}"


# =====================================================================================
# 4. Pendulum wave (top view): each pendulum swings a little faster than the one above;
#    waves, snakes and chaos appear, then they all line up again.
# =====================================================================================

class PendulumWave(Scene):
    title = "Pendulum Wave"

    def setup(self):
        p = self.params
        self.count = int(P(p, "count", 20, 10, 28, int))
        self.base = int(P(p, "base", 24, 12, 40, int))
        self.T = max(20.0, self.dur - 2.0)
        self.ys = np.linspace(150, 950, self.count)
        self.A = 640.0
        self.phase_prev = None
        self.trails = [[] for _ in range(self.count)]

    def _phase(self, t):
        return (self.base + np.arange(self.count)) * t / self.T

    def step(self, t, dt):
        self.t = t + dt
        ph = self._phase(t + dt)
        if self.phase_prev is not None:
            crossed = np.floor(ph) > np.floor(self.phase_prev)
            for k in np.nonzero(crossed)[0]:
                tk = (math.floor(ph[k])) * self.T / (self.base + k)
                self.sound(tk, "marimba", 2 + k * 14 // max(1, self.count - 1), 0.5, x=960 + self.A)
        self.phase_prev = ph

    def draw(self, ctx, t):
        ph = self._phase(t)
        xs = 960 + self.A * np.cos(TAU * ph)
        ink = self.pal.ink
        ctx.set_line_width(2)
        for y in self.ys:
            ctx.move_to(960 - self.A, y)
            ctx.line_to(960 + self.A, y)
        ctx.set_source_rgba(*ink, 0.12)
        ctx.stroke()
        ctx.new_path()
        ctx.move_to(960, self.ys[0] - 40)
        ctx.line_to(960, self.ys[-1] + 40)
        ctx.set_source_rgba(*ink, 0.18)
        ctx.stroke()
        ctx.new_path()
        ctx.move_to(xs[0], self.ys[0])
        for x, y in zip(xs[1:], self.ys[1:]):
            ctx.line_to(x, y)
        ctx.set_source_rgba(*ink, 0.35)
        ctx.set_line_width(3)
        ctx.stroke()
        for k, (x, y) in enumerate(zip(xs, self.ys)):
            tr = self.trails[k]
            tr.append(x)
            del tr[:-4]
            col = self.pal.at(k / max(1, self.count - 1))
            for i, tx in enumerate(tr[:-1]):
                circle(ctx, tx, y, 12, col, 0.04 + 0.04 * i)
            near = 1 - min(1.0, abs(x - (960 + self.A)) / 60)
            glossy(ctx, x, y, 16 + 4 * near, col)

    def hud(self):
        return f"In line again in {mmss(max(0.0, self.T - getattr(self, 't', 0.0)))}"


# =====================================================================================
# 5. Bubble pop: a sheet of bubbles inflates, then pops in waves (from the centre, in a
#    spiral, row by row...). The pops run up and down the scale.
# =====================================================================================

class BubblePop(Scene):
    title = "Bubble Wrap Waves"
    PATTERNS = ["radial", "spiral", "rows", "diagonal", "random", "rings", "outside_in"]

    def setup(self):
        p = self.params
        r = P(p, "bubble_r", 44, 30, 64)
        self.r = r
        pats = [x for x in (p.get("patterns") or []) if x in self.PATTERNS] or list(self.PATTERNS)
        self.rng.shuffle(pats)
        self.patterns = pats
        sx, sy = 2 * r * 1.06, 2 * r * 0.93
        cols = int((DW - 140) // sx)
        rows = int((DH - 190) // sy)
        x0 = (DW - (cols - 1) * sx - sx / 2) / 2
        y0 = (DH - (rows - 1) * sy) / 2 + 30
        pts = []
        for j in range(rows):
            for i in range(cols):
                pts.append((x0 + i * sx + (sx / 2 if j % 2 else 0), y0 + j * sy, i, j))
        self.pts = np.array(pts)
        self.N = len(pts)
        self.cycle = 9.0
        self.inflate, self.hold, self.popdur = 2.4, 0.8, 4.6
        self.parts = Particles(1400)
        self.shock = []
        self.pops = 0
        self.cur = -1
        self.popped = np.zeros(self.N, bool)

    def _order(self, pat):
        x, y = self.pts[:, 0] - 960, self.pts[:, 1] - 560
        rr = np.hypot(x, y)
        if pat == "radial":
            k = rr
        elif pat == "outside_in":
            k = -rr
        elif pat == "spiral":
            k = (np.arctan2(y, x) % TAU) / TAU + np.floor(rr / 140)
        elif pat == "rows":
            j = self.pts[:, 3]
            i = self.pts[:, 2]
            k = j * 1000 + np.where(j % 2 == 0, i, -i)
        elif pat == "diagonal":
            k = self.pts[:, 0] + self.pts[:, 1]
        elif pat == "rings":
            k = np.floor(rr / 110) * 1000 + (np.arctan2(y, x) % TAU)
        else:
            k = self.rng.random(self.N)
        o = np.argsort(np.argsort(k))
        return o / max(1, self.N - 1)

    def _start_cycle(self, c):
        self.cur = c
        self.pattern = self.patterns[c % len(self.patterns)]
        self.order = self._order(self.pattern)
        self.grow_order = self._order("random" if c % 2 else "diagonal")
        self.popped[:] = False
        self.base_col = c

    def step(self, t, dt):
        c = int(t // self.cycle)
        if c != self.cur:
            self._start_cycle(c)
        lt = t % self.cycle
        lt1 = lt + dt
        # inflating bloops (every 4th bubble)
        g0, g1 = lt / self.inflate, lt1 / self.inflate
        for i in np.nonzero((self.grow_order >= g0) & (self.grow_order < g1))[0]:
            if i % 4 == 0:
                self.sound(t + (self.grow_order[i] * self.inflate - lt), "pop", 180 + 60 * (i % 5), 0.12, x=self.pts[i, 0], freq=True)
        ps = self.inflate + self.hold
        a, b = (lt - ps) / self.popdur, (lt1 - ps) / self.popdur
        idx = np.nonzero((self.order >= a) & (self.order < b) & ~self.popped)[0]
        for i in idx:
            self.popped[i] = True
            self.pops += 1
            x, y = self.pts[i, 0], self.pts[i, 1]
            col = self._colour(i)
            self.parts.burst(x, y, col, 7, 420, 5, 0.5, self.rng)
            self.shock.append([x, y, t, col])
            step = int(self.order[i] * 14)
            self.sound(t + (self.order[i] * self.popdur + ps - lt), "pop", note(self.key, 8 + step % 10), 0.4, x=x, freq=True)
            if step % 5 == 0 and self.rng.random() < 0.08:
                self.sound(t, "glass", 10 + step % 6, 0.25)
        self.parts.step(dt)
        self.shock = [s for s in self.shock if t - s[2] < 0.35]

    def _colour(self, i):
        u = (self.pts[i, 0] / DW * 0.7 + self.pts[i, 1] / DH * 0.3 + self.base_col * 0.21) % 1.0
        return self.pal.at(u)

    def draw(self, ctx, t):
        lt = t % self.cycle
        for i in range(self.N):
            if self.popped[i]:
                continue
            g = (lt - self.grow_order[i] * self.inflate) / 0.45
            if g <= 0:
                continue
            s = ease_out_back(min(1.0, g))
            x, y = self.pts[i, 0], self.pts[i, 1]
            r = self.r * 0.92 * s
            col = self._colour(i)
            gr = cairo.RadialGradient(x - r * 0.35, y - r * 0.4, r * 0.05, x, y, r)
            gr.add_color_stop_rgba(0, *lighter(col, 0.75), 0.95)
            gr.add_color_stop_rgba(0.6, *col, 0.85)
            gr.add_color_stop_rgba(1, *darker(col, 0.2), 0.95)
            ctx.new_path()
            ctx.arc(x, y, max(r, 0.1), 0, TAU)
            ctx.set_source(gr)
            ctx.fill()
        for x, y, t0, col in self.shock:
            k = (t - t0) / 0.35
            ring(ctx, x, y, self.r * (0.6 + 0.9 * k), col, 4, 0.7 * (1 - k))
        self.parts.draw(ctx)

    def hud(self):
        return f"Pops: {self.pops}"


# =====================================================================================
# 6. Circle packing: circles grow inside a shape until they touch; the shape fills up,
#    then everything pops away and the next shape starts.
# =====================================================================================

class CirclePack(Scene):
    title = "Perfect Fit"
    SHAPES = ["circle", "heart", "star", "hexagon", "drop", "square"]

    def setup(self):
        p = self.params
        sh = [x for x in (p.get("shapes") or []) if x in self.SHAPES]
        if not sh:
            sh = list(self.rng.choice(self.SHAPES, 2, replace=False))
        self.shapes = sh[:3]
        self.min_r = 4.0
        self.max_r = P(p, "max_r", 80, 30, 140)
        self.speed = P(p, "growth", 90, 40, 200)
        self.part_len = self.dur / len(self.shapes)
        self.parts = Particles(900)
        self.cur = -1
        self.total = 0

    def _mask(self, shape):
        s = 4  # mask resolution: 1 cell = 4 px
        w, h = DW // s, DH // s
        surf = cairo.ImageSurface(cairo.FORMAT_A8, w, h)
        c = cairo.Context(surf)
        c.scale(1 / s, 1 / s)
        cx, cy, R = 960, 560, 430
        c.new_path()
        if shape == "circle":
            c.arc(cx, cy, R, 0, TAU)
        elif shape == "square":
            c.rectangle(cx - R * 0.9, cy - R * 0.9, R * 1.8, R * 1.8)
        elif shape == "hexagon":
            for k in range(6):
                a = k * TAU / 6 + math.pi / 6
                c.line_to(cx + R * math.cos(a), cy + R * math.sin(a))
            c.close_path()
        elif shape == "star":
            for k in range(10):
                a = -math.pi / 2 + k * math.pi / 5
                rr = R if k % 2 == 0 else R * 0.45
                c.line_to(cx + rr * math.cos(a), cy + 30 + rr * math.sin(a))
            c.close_path()
        elif shape == "heart":
            for k in range(200):
                a = k / 200 * TAU
                x = 16 * math.sin(a) ** 3
                y = -(13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a))
                c.line_to(cx + x * 26, cy - 20 + y * 26)
            c.close_path()
        else:  # drop
            for k in range(200):
                a = k / 200 * TAU
                x = math.sin(a) * (1 - math.cos(a)) * 0.5
                y = -math.cos(a)
                c.line_to(cx + x * 480, cy + 10 + y * 430)
            c.close_path()
        c.set_source_rgba(1, 1, 1, 1)
        c.fill()
        surf.flush()
        stride = surf.get_stride()
        m = np.ndarray((h, stride), np.uint8, surf.get_data())[:, :w] > 127
        self.inside = m
        self.edge = distance_transform_edt(m) * s
        self.mscale = s
        pts = np.argwhere(m)[:, ::-1]  # (row, col) -> (x, y)
        self.inside_pts = pts * s + s / 2

    def _start(self, k, t):
        self.cur = k
        self.shape = self.shapes[k % len(self.shapes)]
        self._mask(self.shape)
        self.c = np.zeros((0, 2))
        self.r = np.zeros(0)
        self.growing = np.zeros(0, bool)
        self.col = []
        self.t0 = t
        self.fail_since = None
        self.unpack_at = None
        self.layer = cairo.ImageSurface(cairo.FORMAT_ARGB32, DW, DH)
        self.gone = np.zeros(0, bool)

    def _edge_at(self, x, y):
        i = int(min(self.edge.shape[0] - 1, max(0, y // self.mscale)))
        j = int(min(self.edge.shape[1] - 1, max(0, x // self.mscale)))
        return self.edge[i, j]

    def _colour(self, x, y):
        u = ((x - 500) / 920 * 0.6 + (y - 120) / 880 * 0.4 + 0.27 * self.cur) % 1.0
        return self.pal.at(u)

    def step(self, t, dt):
        k = int(t // self.part_len)
        if k != self.cur:
            self._start(k, t)
        lt = t - self.t0
        fill_end = self.part_len - 5.0
        if self.unpack_at is None:
            if lt < fill_end:
                self._spawn(t, lt)
            self._grow(t, dt)
            if (lt >= fill_end or (self.fail_since is not None and t - self.fail_since > 2.0)) and not self.growing.any():
                self.unpack_at = t + 1.2
                self.order = np.argsort(-self.r) if self.cur % 2 == 0 else np.argsort(np.hypot(self.c[:, 0] - 960, self.c[:, 1] - 560))
                self.unpack_dur = max(1.5, min(2.8, self.part_len - lt - 1.6))
                self.sound(t, "bell", 12, 0.4)
                self.sound(t + 0.12, "bell", 14, 0.35)
        else:
            if t >= self.unpack_at and len(self.r):
                f0 = (t - self.unpack_at) / self.unpack_dur
                f1 = (t + dt - self.unpack_at) / self.unpack_dur
                n = len(self.order)
                for j in self.order[int(max(0, f0) * n):int(min(1, f1) * n)]:
                    if self.gone[j]:
                        continue
                    self.gone[j] = True
                    col = self.col[j]
                    self.parts.burst(*self.c[j], col, 4, 260, 4, 0.5, self.rng)
                    self.sound(t, "pop", note(self.key, 6 + int(12 * (1 - self.r[j] / self.max_r)) % 12), 0.32, x=self.c[j, 0], freq=True)
        self.parts.step(dt)

    def _spawn(self, t, lt):
        tries = int(min(40, 3 + lt * 1.8))
        made = 0
        for _ in range(tries):
            p = self.inside_pts[self.rng.integers(len(self.inside_pts))] + self.rng.uniform(-2, 2, 2)
            if self._edge_at(*p) < self.min_r + 1:
                continue
            if len(self.r):
                d = np.hypot(self.c[:, 0] - p[0], self.c[:, 1] - p[1]) - self.r
                if (d < self.min_r + 2).any():
                    continue
            self.c = np.vstack([self.c, p])
            self.r = np.append(self.r, self.min_r)
            self.growing = np.append(self.growing, True)
            self.gone = np.append(self.gone, False)
            self.col.append(self._colour(*p))
            made += 1
            if made >= 3:
                break
        if made:
            self.fail_since = None
        elif self.fail_since is None:
            self.fail_since = t

    def _grow(self, t, dt):
        g = np.nonzero(self.growing)[0]
        if not len(g):
            return
        self.r[g] += self.speed * dt
        for i in g:
            x, y = self.c[i]
            stop = self.r[i] >= self.max_r or self.r[i] >= self._edge_at(x, y) - 1
            if not stop:
                d = np.hypot(self.c[:, 0] - x, self.c[:, 1] - y) - self.r
                d[i] = 1e9
                stop = (d <= self.r[i] + 1).any()
            if stop:
                self.growing[i] = False
                self.total += 1
                rr = self.r[i]
                c = cairo.Context(self.layer)
                col = self.col[i]
                circle(c, x, y, rr - 1.5, col)
                if rr > 14:
                    circle(c, x - rr * 0.3, y - rr * 0.3, rr * 0.28, lighter(col, 0.6), 0.35)
                idx = int(round(16 - 13 * min(1.0, rr / self.max_r)))
                self.sound(t, "marimba" if rr > 12 else "tick", idx if rr > 12 else note(self.key, idx + 8), 0.45 if rr > 12 else 0.18, x=x, freq=rr <= 12)

    def draw(self, ctx, t):
        if self.unpack_at is None or t < self.unpack_at:
            ctx.set_source_surface(self.layer, 0, 0)
            ctx.paint()
        else:
            for j in range(len(self.r)):
                if not self.gone[j]:
                    circle(ctx, *self.c[j], self.r[j] - 1.5, self.col[j])
        for i in np.nonzero(self.growing)[0]:
            circle(ctx, *self.c[i], self.r[i] - 1.5, lighter(self.col[i], 0.25))
        self.parts.draw(ctx)

    def hud(self):
        return f"Circles: {self.total}"


# =====================================================================================
# 7. Paint battle: team balls bounce around a grid, painting every enemy tile they hit.
#    Live score bars; the winner is announced at the end.
# =====================================================================================

class PaintBattle(Scene):
    title = "Colour Battle"

    def setup(self):
        p = self.params
        self.teams = int(P(p, "teams", 2 + int(self.rng.integers(0, 3)), 2, 4, int))
        self.speed = P(p, "speed", 850, 500, 1300)
        self.n = int(P(p, "grid", 24, 14, 34, int))
        self.x0, self.y0, self.size = 300.0, 70.0, 940.0
        self.ts = self.size / self.n
        self.r = max(10.0, self.ts * 0.42)
        # teams get colours with different names (no "Blue" against "Blue 2")
        self.cols, self.names = [], []
        for i in self.rng.permutation(len(self.pal.colors)):
            nm = hue_name(self.pal.colors[i])
            if nm not in self.names and len(self.cols) < self.teams:
                self.cols.append(self.pal.colors[i])
                self.names.append(nm)
        for i in self.rng.permutation(len(self.pal.colors)):
            if len(self.cols) >= self.teams:
                break
            if self.pal.colors[i] not in self.cols:
                self.cols.append(self.pal.colors[i])
                self.names.append(f"{hue_name(self.pal.colors[i])} {len(self.cols)}")
        self.teams = len(self.cols)
        cy, cx = np.mgrid[0:self.n, 0:self.n]
        ang = (np.arctan2(cy + 0.5 - self.n / 2, cx + 0.5 - self.n / 2) + math.pi) / TAU
        rot = self.rng.random()
        self.own = (np.floor(((ang + rot) % 1.0) * self.teams)).astype(int)
        self.flip = np.full((self.n, self.n), -10.0)
        self.balls = []
        for k in range(self.teams):
            ys, xs = np.nonzero(self.own == k)
            m = len(xs) // 2
            o = np.argsort(np.hypot(xs - xs.mean(), ys - ys.mean()))[0] if len(xs) else 0
            bx = self.x0 + (xs[o] + 0.5) * self.ts if len(xs) else 960
            by = self.y0 + (ys[o] + 0.5) * self.ts if len(xs) else 540
            a = self.rng.uniform(0, TAU)
            self.balls.append([bx, by, math.cos(a) * self.speed, math.sin(a) * self.speed])
        self.end_at = self.dur - 4.0
        self.done = False
        self.parts = Particles(800)
        self.notes = [[2 + k * 2 + s for s in (0, 2, 3, 5, 7)] for k in range(self.teams)]

    def _cell(self, x, y):
        i = int((y - self.y0) // self.ts)
        j = int((x - self.x0) // self.ts)
        if 0 <= i < self.n and 0 <= j < self.n:
            return i, j
        return None

    def step(self, t, dt):
        self.parts.step(dt)
        if self.done:
            return
        if t >= self.end_at:
            self._finish(t)
            return
        sub = 4
        h = dt / sub
        for k in range(sub):
            ts = t + k * h
            for b, ball in enumerate(self.balls):
                x, y, vx, vy = ball
                nx = x + vx * h
                if nx - self.r < self.x0 or nx + self.r > self.x0 + self.size:
                    vx = -vx
                    nx = x
                else:
                    c = self._cell(nx + math.copysign(self.r, vx), y)
                    if c and self.own[c] != b:
                        self._paint(c, b, ts)
                        vx = -vx
                        nx = x
                ny = y + vy * h
                if ny - self.r < self.y0 or ny + self.r > self.y0 + self.size:
                    vy = -vy
                    ny = y
                else:
                    c = self._cell(nx, ny + math.copysign(self.r, vy))
                    if c and self.own[c] != b:
                        self._paint(c, b, ts)
                        vy = -vy
                        ny = y
                sp = math.hypot(vx, vy)
                ang = math.atan2(vy, vx) + self.rng.normal(0, 0.004)
                ball[:] = [nx, ny, math.cos(ang) * self.speed, math.sin(ang) * self.speed]
            # ball-ball bounces
            for a in range(self.teams):
                for c in range(a + 1, self.teams):
                    A, B = self.balls[a], self.balls[c]
                    dx, dy = B[0] - A[0], B[1] - A[1]
                    d = math.hypot(dx, dy)
                    if 0 < d < 2 * self.r:
                        nx_, ny_ = dx / d, dy / d
                        rel = (A[2] - B[2]) * nx_ + (A[3] - B[3]) * ny_
                        if rel > 0:
                            A[2] -= rel * nx_
                            A[3] -= rel * ny_
                            B[2] += rel * nx_
                            B[3] += rel * ny_
                            self.sound(ts, "thud", 140, 0.4, x=A[0], freq=True)
                        ov = (2 * self.r - d) / 2
                        A[0] -= nx_ * ov
                        A[1] -= ny_ * ov
                        B[0] += nx_ * ov
                        B[1] += ny_ * ov

    def _paint(self, c, b, ts):
        self.own[c] = b
        self.flip[c] = ts
        x = self.x0 + (c[1] + 0.5) * self.ts
        self.sound(ts, "pluck", self.notes[b][int(self.rng.integers(5))], 0.32, x=x)

    def _finish(self, t):
        self.done = True
        sc = self.scores()
        w = int(np.argmax(sc))
        self.winner = w
        for k in range(6):
            self.parts.burst(self.rng.uniform(400, 1500), self.rng.uniform(100, 400), self.cols[(w + k) % self.teams] if k % 2 else self.cols[w], 30, 700, 7, 2.2, self.rng)
        for i, s in enumerate((5, 7, 9, 12, 14, 17)):
            self.sound(t + i * 0.09, "bell", s, 0.45)

    def scores(self):
        return np.array([(self.own == k).mean() for k in range(self.teams)])

    def draw(self, ctx, t):
        for k in range(self.teams):
            ys, xs = np.nonzero(self.own == k)
            ctx.new_path()
            for i, j in zip(ys, xs):
                ctx.rectangle(self.x0 + j * self.ts, self.y0 + i * self.ts, self.ts + 0.6, self.ts + 0.6)
            ctx.set_source_rgb(*darker(self.cols[k], 0.15))
            ctx.fill()
        fl = np.argwhere(t - self.flip < 0.25)
        for i, j in fl:
            f = (t - self.flip[i, j]) / 0.25
            s = self.ts * (0.55 + 0.45 * ease_out_back(f))
            cx = self.x0 + (j + 0.5) * self.ts
            cy = self.y0 + (i + 0.5) * self.ts
            ctx.rectangle(cx - s / 2, cy - s / 2, s, s)
            ctx.set_source_rgb(*lighter(self.cols[self.own[i, j]], 0.45 * (1 - f)))
            ctx.fill()
        ctx.set_source_rgba(*self.pal.ink, 0.9)
        ctx.set_line_width(4)
        ctx.rectangle(self.x0, self.y0, self.size, self.size)
        ctx.stroke()
        for k, (x, y, _, _) in enumerate(self.balls):
            glossy(ctx, x, y, self.r, lighter(self.cols[k], 0.25), glow=True)
            ring(ctx, x, y, self.r, self.pal.ink, 2.5, 0.9)
        # scoreboard
        sc = self.scores()
        bx, bw = 1330, 480
        for k in range(self.teams):
            y = 220 + k * 160
            text(ctx, self.names[k], bx, y, 40, self.pal.ink, 0.95, align="left")
            text(ctx, f"{sc[k] * 100:.1f}%", bx + bw, y, 40, self.pal.ink, 0.95, align="right")
            ctx.rectangle(bx, y + 34, bw, 26)
            ctx.set_source_rgba(*self.pal.ink, 0.15)
            ctx.fill()
            ctx.rectangle(bx, y + 34, bw * sc[k], 26)
            ctx.set_source_rgb(*self.cols[k])
            ctx.fill()
        if self.done:
            f = ease_out_back(min(1.0, (t - self.end_at) / 0.6))
            text(ctx, f"{self.names[self.winner]} wins!", 770, 520, 120 * f + 1, self.pal.ink, 1, outline=(self.cols[self.winner], 14))
        self.parts.draw(ctx)


# =====================================================================================
# 8. Orbit rings (polyrhythm): one dot per ring, each a little faster than the last.
#    A note rings out every time a dot passes the top; at the end they all line up.
# =====================================================================================

class OrbitRings(Scene):
    title = "Polyrhythm Rings"

    def setup(self):
        p = self.params
        self.n = int(P(p, "rings", 14, 6, 22, int))
        self.base = int(P(p, "base", 10, 4, 24, int))
        self.T = max(20.0, self.dur - 1.5)
        self.radii = np.linspace(70, 470, self.n)
        self.hit = np.full(self.n, -10.0)
        self.prev = None
        self.trails = [[] for _ in range(self.n)]

    def _laps(self, t):
        return (self.base + np.arange(self.n)) * t / self.T

    def step(self, t, dt):
        self.t = t + dt
        laps = self._laps(t + dt)
        if self.prev is not None:
            for k in np.nonzero(np.floor(laps) > np.floor(self.prev))[0]:
                tk = math.floor(laps[k]) * self.T / (self.base + k)
                self.hit[k] = tk
                self.sound(tk, "bell", 3 + (self.n - 1 - k) * 12 // max(1, self.n - 1), 0.38, x=960)
        self.prev = laps

    def draw(self, ctx, t):
        laps = self._laps(t)
        ang = -math.pi / 2 + TAU * laps
        xs = 960 + self.radii * np.cos(ang)
        ys = 545 + self.radii * np.sin(ang)
        for k in range(self.n):
            col = self.pal.at(k / max(1, self.n - 1))
            f = max(0.0, 1 - (t - self.hit[k]) / 0.7)
            ring(ctx, 960, 545, self.radii[k], col, 2 + 4 * f, 0.22 + 0.6 * f)
        ctx.new_path()
        ctx.move_to(960, 545 - self.radii[-1] - 30)
        ctx.line_to(960, 545 - self.radii[0] + 30)
        ctx.set_source_rgba(*self.pal.ink, 0.25)
        ctx.set_line_width(2)
        ctx.stroke()
        ctx.new_path()
        ctx.move_to(xs[0], ys[0])
        for x, y in zip(xs[1:], ys[1:]):
            ctx.line_to(x, y)
        ctx.set_source_rgba(*self.pal.ink, 0.28)
        ctx.set_line_width(2)
        ctx.stroke()
        for k in range(self.n):
            col = self.pal.at(k / max(1, self.n - 1))
            tr = self.trails[k]
            tr.append((xs[k], ys[k]))
            del tr[:-10]
            for i, (x, y) in enumerate(tr[:-1]):
                circle(ctx, x, y, 9, col, 0.03 + 0.03 * i)
            f = max(0.0, 1 - (t - self.hit[k]) / 0.5)
            glossy(ctx, xs[k], ys[k], 12 + 6 * f, col)

    def hud(self):
        return f"All in line in {mmss(max(0.0, self.T - getattr(self, 't', 0.0)))}"


SCENES = {
    "ring_escape": RingEscape,
    "grow_ball": GrowBall,
    "galton": Galton,
    "pendulum_wave": PendulumWave,
    "bubble_pop": BubblePop,
    "circle_pack": CirclePack,
    "paint_battle": PaintBattle,
    "orbit_rings": OrbitRings,
}


def _register_more():
    """The newer scene sets live in their own files (scenes_*.py) and add themselves here."""
    import importlib

    for name in ("scenes_physics", "scenes_patterns", "scenes_draw", "scenes_3d", "scenes_fields", "scenes_mech", "scenes_gl", "scenes_arcade", "scenes_gl2", "scenes_gl3", "scenes_chess", "scenes_snow", "scenes_pond"):
        try:
            mod = importlib.import_module(name)
        except ModuleNotFoundError as e:
            if e.name == name:
                continue
            raise
        SCENES.update(mod.SCENES)


_register_more()
