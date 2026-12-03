"""Pattern & recursion scenes: fractal tree, Koch snowflake, growing snowflakes, chaos game,
dragon curve, Hilbert curve, golden spiral zoom, sunflower, Pythagoras tree, Apollonian circles."""
import cmath
import math

import cairo
import numpy as np

from common import DH, DW, TAU, circle, clamp01, darker, ease_in_out, ease_out_back, glossy, lighter, ring
from fx import GOLD, GOLDS, glow_stroke, hsv, mix, paint_array, polyline, soft_glow, sparkle
from scenes import P, Scene

PHI = (1 + 5 ** 0.5) / 2


def _gold(pal, u, gold):
    if gold:
        return mix(GOLDS[3], GOLDS[2], u)
    return pal.at(u)


# =====================================================================================
# Fractal tree: grows level by level, blossoms with glowing tips, then sways in the wind.
# =====================================================================================

class FractalTree(Scene):
    title = "Fractal Tree"

    def setup(self):
        p = self.params
        self.D = int(P(p, "depth", 11, 7, 13, int))
        self.spread = math.radians(P(p, "angle", 24, 12, 45))
        self.gold = bool(self.rng.random() < 0.4)
        rng = self.rng
        self.offs = [np.zeros(1)]
        self.ratio = [np.ones(1)]
        for L in range(1, self.D + 1):
            n = 2 ** L
            sgn = np.tile([-1.0, 1.0], n // 2)
            self.offs.append(sgn * self.spread * rng.uniform(0.75, 1.25, n))
            self.ratio.append(rng.uniform(0.68, 0.8, n))
        self.grow_end = self.dur * 0.55
        self.slot = self.grow_end / (self.D + 1)
        self.bloom = self.grow_end + 0.8
        self.tip_t = self.bloom + rng.uniform(0, self.dur * 0.12, 2 ** self.D)
        self.tip_col = [(_gold(self.pal, rng.random(), True) if self.gold else self.pal.color(int(rng.integers(0, len(self.pal.colors))))) for _ in range(2 ** self.D)]
        self.level_now = 0

    def _geometry(self, t):
        sway = 0.0
        if t > self.grow_end:
            sway = 0.06 * math.sin((t - self.grow_end) * 1.1) * clamp01((t - self.grow_end) / 3)
        segs = []
        x = np.array([960.0])
        y = np.array([1000.0])
        ang = np.array([-math.pi / 2])
        length = np.array([210.0])
        for L in range(self.D + 1):
            if L:
                x, y = np.repeat(x1, 2), np.repeat(y1, 2)
                ang = np.repeat(ang, 2) + self.offs[L] + sway * L / self.D
                length = np.repeat(length, 2) * self.ratio[L]
            g = clamp01((t - L * self.slot) / self.slot)
            g = ease_in_out(g)
            x1 = x + np.cos(ang) * length * g
            y1 = y + np.sin(ang) * length * g
            segs.append((x, y, x1, y1, g))
            if g <= 0:
                break
        return segs

    def step(self, t, dt):
        L = int((t + dt) / self.slot)
        if L != self.level_now and L <= self.D:
            self.level_now = L
            ts = L * self.slot
            self.sound(ts, "marimba", 3 + L, 0.6)
            for k in range(min(6, 2 ** L)):
                self.sound(ts + k * self.slot / 7, "tick", 12 + (k * 3 + L) % 8, 0.18)
        idx = np.nonzero((self.tip_t > t) & (self.tip_t <= t + dt))[0]
        for i in idx[:3]:
            self.sound(self.tip_t[i], "pluck", 8 + (i * 7) % 12, 0.3)

    def draw(self, ctx, t):
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        segs = self._geometry(t)
        for L, (x0, y0, x1, y1, g) in enumerate(segs):
            if g <= 0:
                break
            col = mix((0.45, 0.28, 0.16), _gold(self.pal, L / self.D, self.gold), min(1.0, L / (self.D * 0.6)))
            ctx.new_path()
            for a, b, c, d in zip(x0, y0, x1, y1):
                ctx.move_to(a, b)
                ctx.line_to(c, d)
            ctx.set_source_rgb(*col)
            ctx.set_line_width(max(1.0, 22 * 0.72 ** L))
            ctx.stroke()
        if t > self.bloom and len(segs) == self.D + 1:
            x1, y1 = segs[-1][2], segs[-1][3]
            on = np.nonzero(self.tip_t <= t)[0]
            for i in on:
                age = t - self.tip_t[i]
                s = ease_out_back(clamp01(age / 0.35))
                circle(ctx, x1[i], y1[i], 6.5 * s, self.tip_col[i], 0.9)
                if age < 0.5:
                    soft_glow(ctx, x1[i], y1[i], 26 * (1 - age / 0.5), self.tip_col[i], 0.7)
            for i in on[:: max(1, len(on) // 18)]:
                tw = 0.5 + 0.5 * math.sin(t * 3 + i)
                sparkle(ctx, x1[i], y1[i], 12 * tw, 0.8 * tw)

    def hud(self):
        return f"Branches: {2 ** (min(self.D, self.level_now) + 1) - 1}"


# =====================================================================================
# Koch snowflake: every edge sprouts a triangle, level after level (plus an inward twin).
# =====================================================================================

def _koch(pts, u, sign=1.0):
    a = pts
    b = np.roll(pts, -1, axis=0)
    d = b - a
    p1 = a + d / 3
    p3 = a + 2 * d / 3
    m = (p1 + p3) / 2
    n = np.stack([d[:, 1], -d[:, 0]], 1) * (math.sqrt(3) / 6) * sign
    pk = m + n * u
    out = np.empty((len(a) * 4, 2))
    out[0::4], out[1::4], out[2::4], out[3::4] = a, p1, pk, p3
    return out


class KochSnowflake(Scene):
    title = "Koch Snowflake"

    def setup(self):
        p = self.params
        self.N = int(P(p, "levels", 5, 3, 5, int))
        self.stage = self.dur * 0.72 / self.N
        ang = -math.pi / 2 + TAU * np.arange(3) / 3
        self.base = np.stack([np.cos(ang), np.sin(ang)], 1)
        self.levels = [self.base]
        for _ in range(self.N):
            self.levels.append(_koch(self.levels[-1], 1.0))
        self.inner = [self.base]
        for _ in range(self.N):
            self.inner.append(_koch(self.inner[-1], 1.0, -1.0))
        self.k = 0

    def _shape(self, lv, t):
        k = int(t / self.stage)
        if k >= self.N:
            return lv[self.N], self.N
        u = ease_out_back(clamp01((t - k * self.stage) / (self.stage * 0.55)))
        return _koch(lv[k], u, 1.0 if lv is self.levels else -1.0), k + 1

    def step(self, t, dt):
        k = int((t + dt) / self.stage)
        if k != self.k and k <= self.N:
            self.k = k
            ts = k * self.stage
            if k < self.N:
                self.sound(ts, "bell", 6 + 2 * k, 0.5)
                for j in range(5):
                    self.sound(ts + 0.05 + j * 0.06, "glass", 10 + k + j, 0.2)
            else:
                for j, s in enumerate((10, 12, 14, 17, 19)):
                    self.sound(ts + j * 0.1, "bell", s, 0.4)

    def draw(self, ctx, t):
        rot = 0.04 * max(0.0, t - self.N * self.stage)
        ice, gold = (0.65, 0.9, 1.0), GOLD
        for lv, R, col, a_fill in ((self.levels, 400.0, ice, 0.10), (self.inner, 250.0, gold, 0.08)):
            pts, k = self._shape(lv, t)
            c, s = math.cos(rot), math.sin(rot)
            xs = 960 + R * (pts[:, 0] * c - pts[:, 1] * s)
            ys = 560 + R * (pts[:, 0] * s + pts[:, 1] * c)
            polyline(ctx, xs, ys, close=True)
            g = cairo.RadialGradient(960, 560, 0, 960, 560, R)
            g.add_color_stop_rgba(0, *col, a_fill * 2)
            g.add_color_stop_rgba(1, *col, a_fill * 0.5)
            ctx.set_source(g)
            ctx.fill()
            polyline(ctx, xs, ys, close=True)
            glow_stroke(ctx, col, 3.0, 0.95, layers=1 if len(xs) > 700 else 2)
        if t > self.N * self.stage:
            pts = self.levels[self.N]
            rng = np.random.default_rng(int(t * 3))
            for i in rng.integers(0, len(pts), 6):
                tw = 0.5 + 0.5 * math.sin(t * 4 + i)
                c, s = math.cos(rot), math.sin(rot)
                sparkle(ctx, 960 + 400 * (pts[i, 0] * c - pts[i, 1] * s), 560 + 400 * (pts[i, 0] * s + pts[i, 1] * c), 16 * tw, tw)

    def hud(self):
        k = min(self.N, self.k + 1)
        return f"Level {k} · {3 * 4 ** k:,} edges"


# =====================================================================================
# Snowflakes growing: six-fold ice crystals branch out, sparkle and drift down.
# =====================================================================================

def _winter_bg(rng):
    """A winter night: deep blue sky, moon, stars, snowy hills with pine trees, a snow field."""
    s = cairo.ImageSurface(cairo.FORMAT_RGB24, DW, DH)
    c = cairo.Context(s)
    g = cairo.LinearGradient(0, 0, 0, DH)
    g.add_color_stop_rgb(0, 0.02, 0.04, 0.12)
    g.add_color_stop_rgb(0.55, 0.1, 0.17, 0.33)
    g.add_color_stop_rgb(1, 0.2, 0.3, 0.48)
    c.set_source(g)
    c.paint()
    for _ in range(150):
        x, y = rng.uniform(0, DW), rng.uniform(0, DH * 0.55)
        circle(c, x, y, rng.uniform(0.8, 2.2), (1, 1, 1), rng.uniform(0.3, 0.9))
    mx, my = 1540, 170
    soft_glow(c, mx, my, 260, (0.75, 0.85, 1.0), 0.35)
    circle(c, mx, my, 62, (0.96, 0.97, 1.0))
    circle(c, mx - 18, my - 10, 12, (0.86, 0.88, 0.95), 0.6)
    circle(c, mx + 20, my + 18, 8, (0.86, 0.88, 0.95), 0.5)

    def hill(base, amp, f, ph, col, top=None):
        xs = np.linspace(0, DW, 160)
        ys = base - amp * (0.6 * np.sin(xs * f + ph) + 0.4 * np.sin(xs * f * 2.3 + ph * 1.7))
        c.new_path()
        c.move_to(0, DH)
        for x, y in zip(xs, ys):
            c.line_to(x, y)
        c.line_to(DW, DH)
        c.close_path()
        gg = cairo.LinearGradient(0, base - amp, 0, DH)
        gg.add_color_stop_rgb(0, *(top or col))
        gg.add_color_stop_rgb(1, *col)
        c.set_source(gg)
        c.fill()
        return xs, ys

    def pine(x, y, h):
        c.new_path()
        for k in range(4):
            w = h * (0.42 - k * 0.08)
            yy = y - k * h * 0.22
            c.move_to(x - w, yy)
            c.line_to(x, yy - h * 0.42)
            c.line_to(x + w, yy)
            c.close_path()
        c.set_source_rgb(0.05, 0.14, 0.18)
        c.fill()
        for k in range(4):
            w = h * (0.42 - k * 0.08)
            yy = y - k * h * 0.22
            c.new_path()
            c.move_to(x - w * 0.55, yy - h * 0.18)
            c.line_to(x, yy - h * 0.42)
            c.line_to(x + w * 0.55, yy - h * 0.18)
            c.set_source_rgba(0.9, 0.95, 1.0, 0.85)
            c.set_line_width(max(1.5, h * 0.03))
            c.stroke()

    hill(800, 70, 0.004, 0.6, (0.32, 0.42, 0.6), (0.7, 0.78, 0.9))
    xs, ys = hill(880, 55, 0.006, 2.1, (0.45, 0.55, 0.72), (0.82, 0.88, 0.96))
    for _ in range(22):
        i = int(rng.integers(0, len(xs)))
        pine(xs[i], ys[i] + 12, rng.uniform(60, 120))
    xs, ys = hill(985, 30, 0.003, 4.0, (0.7, 0.78, 0.9), (0.95, 0.97, 1.0))
    for _ in range(7):
        i = int(rng.integers(0, len(xs)))
        pine(xs[i], ys[i] + 18, rng.uniform(130, 200))
    s.flush()
    return s


class SnowflakeGrowth(Scene):
    title = "Snowflakes Growing"

    def setup(self):
        p = self.params
        n = int(P(p, "flakes", 10, 2, 16, int))
        rng = self.rng
        self.bg = _winter_bg(np.random.default_rng(int(rng.integers(0, 1 << 30))))
        sn = 170
        self.snow = np.column_stack([rng.uniform(0, DW, sn), rng.uniform(0, DH, sn), rng.uniform(0.4, 1.0, sn), rng.uniform(0, TAU, sn)])
        self.flakes = []
        spots = []
        for i in range(n):
            R = float(rng.uniform(95, 165)) if n > 6 else (float(rng.uniform(150, 230)) if n > 3 else float(rng.uniform(230, 300)))
            for _ in range(60):
                x, y = rng.uniform(180 + R * 0.5, 1740 - R * 0.5), rng.uniform(150, 640)
                if all(math.hypot(x - a, y - b) > (R + rr) * 0.92 for a, b, rr in spots):
                    break
            spots.append((x, y, R))
            t0 = i * self.dur * 0.75 / n
            grow = float(min(9.0, self.dur * 0.3))
            br = []
            for _ in range(int(rng.integers(4, 8))):
                s = float(rng.uniform(0.15, 0.85))
                br.append({"s": s, "len": float(rng.uniform(0.15, 0.42)) * (1 - s * 0.6), "ang": math.radians(60 if rng.random() < 0.8 else 45), "sub": rng.random() < 0.5})
            br.sort(key=lambda b: b["s"])
            col = (0.75, 0.93, 1.0) if rng.random() < 0.7 else lighter(self.pal.color(i), 0.4)
            self.flakes.append({"x": x, "y": y, "R": R, "t0": t0, "grow": grow, "br": br, "col": col, "spin": float(rng.uniform(-0.15, 0.15)), "a0": float(rng.uniform(0, 1))})
        self.events = sorted((f["t0"] + f["grow"] * b["s"] * 0.7, i, j) for i, f in enumerate(self.flakes) for j, b in enumerate(f["br"]))

    def step(self, t, dt):
        for ts, i, j in self.events:
            if t < ts <= t + dt:
                self.sound(ts, "glass", 9 + (i * 3 + j * 2) % 12, 0.35, x=self.flakes[i]["x"])
        for i, f in enumerate(self.flakes):
            if t < f["t0"] <= t + dt:
                self.sound(f["t0"], "bell", 5 + i % 8, 0.35, x=f["x"])

    def _arm(self, ctx, f, g):
        R = f["R"]
        L = R * min(1.0, g / 0.7)
        ctx.move_to(0, 0)
        ctx.line_to(L, 0)
        for b in f["br"]:
            gb = clamp01((g - b["s"] * 0.7) / 0.35)
            if gb <= 0:
                continue
            x = b["s"] * R
            ln = b["len"] * R * ease_in_out(gb)
            for sgn in (1, -1):
                ex, ey = x + ln * math.cos(b["ang"]), sgn * ln * math.sin(b["ang"])
                ctx.move_to(x, 0)
                ctx.line_to(ex, ey)
                if b["sub"] and gb > 0.5:
                    q = 0.55
                    sx, sy = x + ln * q * math.cos(b["ang"]), sgn * ln * q * math.sin(b["ang"])
                    sl = ln * 0.35 * (gb - 0.5) * 2
                    ctx.move_to(sx, sy)
                    ctx.line_to(sx + sl, sy)

    def draw(self, ctx, t):
        ctx.save()
        ctx.set_source_surface(self.bg, 0, 0)
        ctx.paint()
        ctx.restore()
        sx = (self.snow[:, 0] + 25 * np.sin(t * 0.5 + self.snow[:, 3]) + 12 * t * self.snow[:, 2]) % DW
        sy = (self.snow[:, 1] + 55 * t * self.snow[:, 2]) % DH
        for x, y, z in zip(sx, sy, self.snow[:, 2]):
            circle(ctx, x, y, 1.2 + 2.4 * z, (1, 1, 1), 0.35 + 0.5 * z)
        for f in self.flakes:
            age = t - f["t0"]
            if age < 0:
                continue
            g = clamp01(age / f["grow"])
            drift = max(0.0, age - f["grow"]) * 14
            a = clamp01(age / 0.4) * clamp01((self.dur - t) / 1.0 + 0.0) if t > self.dur - 1 else clamp01(age / 0.4)
            ctx.save()
            ctx.translate(f["x"], f["y"] + drift)
            ctx.rotate(f["a0"] + f["spin"] * age)
            ctx.new_path()
            for k in range(6):
                ctx.save()
                ctx.rotate(k * TAU / 6)
                self._arm(ctx, f, g)
                ctx.restore()
            glow_stroke(ctx, f["col"], max(2.0, f["R"] * 0.025), a)
            ctx.restore()
            hexr = f["R"] * 0.12 * ease_out_back(clamp01(age / 0.6))
            ctx.save()
            ctx.translate(f["x"], f["y"] + drift)
            ctx.rotate(f["a0"] + f["spin"] * age)
            ctx.new_path()
            for k in range(6):
                ctx.line_to(hexr * math.cos(k * TAU / 6), hexr * math.sin(k * TAU / 6))
            ctx.close_path()
            ctx.restore()
            ctx.set_source_rgba(*f["col"], 0.35 * a)
            ctx.fill()
            if g >= 1:
                for k in range(3):
                    ang = f["a0"] + f["spin"] * age + k * TAU / 3 + 0.3
                    tw = 0.5 + 0.5 * math.sin(t * 3.3 + k * 2 + f["x"])
                    sparkle(ctx, f["x"] + f["R"] * 0.9 * math.cos(ang), f["y"] + drift + f["R"] * 0.9 * math.sin(ang), 16 * tw, tw * a)

    def hud(self):
        return None


# =====================================================================================
# Chaos game: random jumps halfway to a corner, and a perfect Sierpinski pattern appears.
# =====================================================================================

class ChaosGame(Scene):
    title = "Order from Chaos"

    SHAPES = [(3, 0.5), (5, 0.382), (6, 0.333), (4, 0.5)]

    def setup(self):
        p = self.params
        n_sh = 2 if self.dur < 70 else 3
        start = int(self.rng.integers(0, 2))
        self.shapes = [self.SHAPES[(start + i) % 4] for i in range(n_sh)]
        self.sl = self.dur / n_sh
        self.W, self.H = 960, 540
        self.cur = -1
        self.jumps = 0

    def _begin(self, i):
        self.cur = i
        n, r = self.shapes[i]
        ang = -math.pi / 2 + TAU * np.arange(n) / n
        R = 500 if n != 4 else 460
        self.V = np.stack([960 + R * np.cos(ang), 560 + R * np.sin(ang) * (1 if n != 3 else 1) + (60 if n == 3 else 0)], 1)
        self.n, self.r = n, r
        self.acc = np.zeros((self.H, self.W, 3))
        self.cnt = np.zeros((self.H, self.W))
        self.K = 1
        self.pts = np.array([[960.0, 560.0]])
        self.prev_v = np.zeros(1, int)
        self.last = None
        self.vcols = np.array([hsv(k / n + 0.05, 0.75, 1.0) for k in range(n)])
        self.t_start = i * self.sl

    def _jump(self, k_chains, steps):
        if len(self.pts) < k_chains:
            extra = self.V[self.rng.integers(0, self.n, k_chains - len(self.pts))] * 0.5 + 960 * 0.25
            self.pts = np.vstack([self.pts, extra])
            self.prev_v = np.concatenate([self.prev_v, np.zeros(k_chains - len(self.prev_v), int)])
        for _ in range(steps):
            v = self.rng.integers(0, self.n, len(self.pts))
            if self.n == 4:
                same = v == self.prev_v
                v[same] = (v[same] + 1 + self.rng.integers(0, 3, same.sum())) % 4
            self.pts = self.pts + (self.V[v] - self.pts) * (1 - self.r)
            self.prev_v = v
            xi = np.clip((self.pts[:, 0] / 2).astype(int), 0, self.W - 1)
            yi = np.clip((self.pts[:, 1] / 2).astype(int), 0, self.H - 1)
            flat = yi * self.W + xi
            n = self.W * self.H
            self.cnt += np.bincount(flat, minlength=n).reshape(self.H, self.W)
            for ch in range(3):
                self.acc[..., ch] += np.bincount(flat, weights=self.vcols[v][:, ch], minlength=n).reshape(self.H, self.W)
        self.jumps += len(self.pts) * steps
        return v

    def step(self, t, dt):
        i = min(len(self.shapes) - 1, int((t + dt) / self.sl))
        if i != self.cur:
            self._begin(i)
            self.sound(t + dt, "whoosh", 1, 0.5)
        lt = t + dt - self.t_start
        slow = self.sl * 0.25
        if lt < slow:
            # one point, a few jumps a second, each with a tick
            rate = 2 + 10 * (lt / slow) ** 2
            want = int(lt * rate)
            while self.jumps < want and self.jumps < 400:
                old = self.pts[0].copy()
                v = self._jump(1, 1)
                self.last = (old, self.pts[0].copy(), int(v[0]))
                self.sound(t + dt, "tick", 10 + int(v[0]) * 2, 0.35, x=self.pts[0][0])
        else:
            k = int(min(4000, 50 * 2 ** ((lt - slow) / 1.2)))
            self._jump(k, 2)
            self.last = None
            if int(lt * 2) != int((lt - dt) * 2):
                self.sound(t + dt, "glass", 8 + int(lt * 2) % 10, 0.15)
        end = (i + 1) * self.sl - 1.5
        if t < end <= t + dt:
            for j, s in enumerate((8, 10, 12, 15)):
                self.sound(end + j * 0.08, "bell", s, 0.4)

    def draw(self, ctx, t):
        if self.cur < 0:
            return
        a = clamp01(min((t - self.t_start) / 0.5, ((self.cur + 1) * self.sl - t) / 0.5))
        c = np.maximum(self.cnt, 1)[..., None]
        rgb = self.acc / c
        alpha = np.clip(self.cnt / 3.0, 0, 1)
        paint_array(ctx, lighter_arr(rgb), 0, 0, DW, DH, alpha=alpha, smooth=True, a=a)
        for k in range(self.n):
            soft_glow(ctx, self.V[k, 0], self.V[k, 1], 40, tuple(self.vcols[k]), 0.6 * a)
            circle(ctx, self.V[k, 0], self.V[k, 1], 10, tuple(self.vcols[k]), a)
        if self.last is not None:
            (x0, y0), (x1, y1), v = self.last
            ctx.new_path()
            ctx.move_to(x0, y0)
            ctx.line_to(self.V[v, 0], self.V[v, 1])
            ctx.set_source_rgba(1, 1, 1, 0.25 * a)
            ctx.set_dash([8, 8])
            ctx.set_line_width(2)
            ctx.stroke()
            ctx.set_dash([])
            glossy(ctx, x1, y1, 9, tuple(self.vcols[v]))

    def hud(self):
        return f"{self.jumps:,} jumps"


def lighter_arr(rgb):
    return rgb * 0.85 + 0.15


# =====================================================================================
# Dragon curve: a line folds in half again and again into a dragon.
# =====================================================================================

class DragonCurve(Scene):
    title = "Dragon Curve Folds"

    def setup(self):
        p = self.params
        self.N = int(P(p, "folds", 13, 9, 15, int))
        pts = [np.array([[0.0, 0.0], [1.0, 0.0]])]
        for _ in range(self.N):
            q = pts[-1]
            piv = q[-1]
            rot = (q[:-1][::-1] - piv) @ np.array([[0, 1], [-1, 0]]) + piv
            pts.append(np.vstack([q, rot]))
        self.pts = pts
        self.slot = self.dur * 0.82 / self.N
        self.boxes = []
        for q in pts:
            lo, hi = q.min(0), q.max(0)
            self.boxes.append((lo, hi))
        self.k = -1

    def _frame(self, t):
        k = min(self.N - 1, int(t / self.slot))
        u = ease_in_out(clamp01((t - k * self.slot) / (self.slot * 0.6)))
        if t >= self.N * self.slot:
            k, u = self.N - 1, 1.0
        q = self.pts[k]
        piv = q[-1]
        th = u * math.pi / 2
        R = np.array([[math.cos(th), math.sin(th)], [-math.sin(th), math.cos(th)]])
        rot = (q[:-1][::-1] - piv) @ R + piv
        full = np.vstack([q, rot])
        lo0, hi0 = self.boxes[k]
        lo1, hi1 = self.boxes[k + 1]
        lo, hi = lo0 + (lo1 - lo0) * u, hi0 + (hi1 - hi0) * u
        return full, lo, hi, k, u

    def step(self, t, dt):
        k = int((t + dt) / self.slot)
        if k != self.k and k < self.N:
            self.k = k
            ts = k * self.slot
            self.sound(ts, "whoosh", 1, 0.45)
            self.sound(ts + self.slot * 0.6, "bell", 5 + k, 0.5)
            self.sound(ts + self.slot * 0.6, "pluck", 10 + k, 0.3)

    def draw(self, ctx, t):
        full, lo, hi, k, u = self._frame(t)
        size = np.maximum(hi - lo, 1e-6)
        s = min(1500 / size[0], 860 / size[1])
        c = (lo + hi) / 2
        xs = 960 + (full[:, 0] - c[0]) * s
        ys = 545 + (full[:, 1] - c[1]) * s
        n = len(xs)
        chunks = min(48, n - 1)
        w = max(1.6, min(10.0, s * 0.35))
        for j in range(chunks):
            a, b = j * (n - 1) // chunks, (j + 1) * (n - 1) // chunks + 1
            polyline(ctx, xs[a:b], ys[a:b])
            glow_stroke(ctx, hsv(j / chunks * 0.8 + 0.55, 0.75, 1.0), w, 0.95, core=False)

    def hud(self):
        k = min(self.N, self.k + 1)
        return f"Folds: {k} · {2 ** k:,} pieces"


# =====================================================================================
# Hilbert curve: one line that fills the whole square, finer and finer.
# =====================================================================================

def _hilbert(order):
    n = 2 ** order
    d = np.arange(n * n)
    x = np.zeros_like(d)
    y = np.zeros_like(d)
    t = d.copy()
    s = 1
    while s < n:
        rx = 1 & (t // 2)
        ry = 1 & (t ^ rx)
        swap = ry == 0
        flip = swap & (rx == 1)
        x = np.where(flip, s - 1 - x, x)
        y = np.where(flip, s - 1 - y, y)
        x, y = np.where(swap, y, x), np.where(swap, x, y)
        x = x + s * rx
        y = y + s * ry
        t //= 4
        s *= 2
    return (x + 0.5) / n, (y + 0.5) / n


class HilbertCurve(Scene):
    title = "Space-Filling Curve"

    def setup(self):
        p = self.params
        self.N = int(P(p, "orders", 6, 4, 7, int))
        self.curves = [_hilbert(k) for k in range(1, self.N + 1)]
        w = np.array([1.0 + k * 0.5 for k in range(self.N)])
        self.slots = np.concatenate([[0], np.cumsum(w / w.sum() * self.dur * 0.88)])
        self.done_pts = 0
        self.last_k = -1
        self.last_tick = -1

    def _where(self, t):
        k = int(np.searchsorted(self.slots, t, side="right") - 1)
        k = max(0, min(self.N - 1, k))
        u = clamp01((t - self.slots[k]) / ((self.slots[k + 1] - self.slots[k]) * 0.8))
        return k, u

    def step(self, t, dt):
        k, u = self._where(t + dt)
        n = len(self.curves[k][0])
        i = int(u * (n - 1))
        if k != self.last_k:
            self.last_k = k
            self.last_tick = -1
            self.sound(self.slots[k], "bell", 4 + 2 * k, 0.45)
        step = max(1, n // int(max(4, 7 * (self.slots[k + 1] - self.slots[k]))))
        tick = i // step
        if tick != self.last_tick and u < 1:
            self.last_tick = tick
            xs, ys = self.curves[k]
            self.sound(t + dt, "pluck", 6 + int((xs[i] + ys[i]) * 6) % 14, 0.35, x=360 + 1200 * xs[i])

    def draw(self, ctx, t):
        k, u = self._where(t)
        S = 900
        ox, oy = 960 - S / 2, 545 - S / 2
        if k > 0 and t - self.slots[k] < 1.2:
            xs, ys = self.curves[k - 1]
            polyline(ctx, ox + xs * S, oy + ys * S)
            ctx.set_source_rgba(*self.pal.ink, 0.25 * (1 - (t - self.slots[k]) / 1.2))
            ctx.set_line_width(3)
            ctx.stroke()
        xs, ys = self.curves[k]
        n = len(xs)
        i = max(1, int(u * (n - 1)))
        chunks = min(40, i)
        w = max(1.5, 9 * 0.62 ** k)
        for j in range(chunks):
            a, b = j * i // chunks, (j + 1) * i // chunks + 1
            polyline(ctx, ox + xs[a:b] * S, oy + ys[a:b] * S)
            glow_stroke(ctx, hsv(a / n * 0.85, 0.8, 1.0), w, 0.95, core=False)
        hx, hy = ox + xs[min(i, n - 1)] * S, oy + ys[min(i, n - 1)] * S
        if u < 1:
            glossy(ctx, hx, hy, 9, (1, 1, 1))

    def hud(self):
        k = max(0, self.last_k)
        return f"Order {k + 1} · {4 ** (k + 1):,} points"


# =====================================================================================
# Golden spiral: golden squares appear one by one, then an endless zoom into the spiral.
# =====================================================================================

class GoldenSpiral(Scene):
    title = "Golden Spiral"

    def setup(self):
        p = self.params
        self.gold = str(p.get("colors") or "gold") != "palette"
        x, y, w, h = 0.0, 0.0, PHI, 1.0
        sq = []
        for k in range(64):
            d = k % 4
            if d == 0:
                s = h
                sq.append((x, y, s, d))
                x, w = x + s, w - s
            elif d == 1:
                s = w
                sq.append((x, y, s, d))
                y, h = y + s, h - s
            elif d == 2:
                s = h
                sq.append((x + w - s, y, s, d))
                w -= s
            else:
                s = w
                sq.append((x, y + h - s, s, d))
                h -= s
        self.sq = sq[:58]
        self.L = np.array([sq[60][0] + sq[60][2] / 2, sq[60][1] + sq[60][2] / 2])
        c0 = np.array([sq[0][0] + sq[0][2] / 2, sq[0][1] + sq[0][2] / 2]) - self.L
        c1 = np.array([sq[1][0] + sq[1][2] / 2, sq[1][1] + sq[1][2] / 2]) - self.L
        self.rot = math.atan2(c1[1], c1[0]) - math.atan2(c0[1], c0[0])
        self.build = self.dur * 0.3
        self.nb = 10
        self.zoom_t = self.build + 1.0
        self.S0 = 1450 / PHI
        self.crossed = 0

    def _Z(self, t):
        if t < self.zoom_t:
            return 0.0
        x = t - self.zoom_t
        return 0.42 * x * clamp01(x / 3) + 0.0

    def step(self, t, dt):
        for k in range(self.nb):
            tk = 0.4 + k * self.build / self.nb
            if t < tk <= t + dt:
                self.sound(tk, "marimba", 2 + k, 0.6)
                self.sound(tk, "tick", 14, 0.2)
        z = self._Z(t + dt)
        if int(z) > self.crossed:
            self.crossed = int(z)
            self.sound(t + dt, "glass", 8 + (self.crossed * 3) % 10, 0.4)
            self.sound(t + dt, "bell", 5 + self.crossed % 5, 0.2)

    def draw(self, ctx, t):
        Z = self._Z(t)
        f = clamp01((t - self.zoom_t) / 4)
        Ls = np.array([960 - self.S0 * PHI / 2, 545 - self.S0 / 2]) + self.L * self.S0
        C = Ls + (np.array([960, 545]) - Ls) * ease_in_out(f)
        scale = self.S0 * PHI ** Z
        th = -self.rot * Z
        cs, sn = math.cos(th), math.sin(th)

        def tr(px, py):
            dx, dy = px - self.L[0], py - self.L[1]
            return C[0] + scale * (dx * cs - dy * sn), C[1] + scale * (dx * sn + dy * cs)

        k0 = int(Z)
        shown = int(clamp01((t - 0.4) / self.build) * self.nb) + 1 if t < self.zoom_t else 60
        for k in range(max(0, k0 - 2), min(len(self.sq), k0 + 30, shown)):
            x, y, s, d = self.sq[k]
            side = s * scale
            if side < 0.8:
                break
            pop = ease_out_back(clamp01((t - 0.4 - k * self.build / self.nb) / 0.4)) if t < self.zoom_t + 1 else 1.0
            corners = [tr(x, y), tr(x + s, y), tr(x + s, y + s), tr(x, y + s)]
            cx = sum(q[0] for q in corners) / 4
            cy = sum(q[1] for q in corners) / 4
            ctx.new_path()
            for q in corners:
                ctx.line_to(cx + (q[0] - cx) * pop, cy + (q[1] - cy) * pop)
            ctx.close_path()
            col = GOLDS[k % len(GOLDS)] if self.gold else self.pal.color(k)
            g = cairo.LinearGradient(corners[0][0], corners[0][1], corners[2][0], corners[2][1])
            g.add_color_stop_rgb(0, *lighter(col, 0.25))
            g.add_color_stop_rgb(1, *darker(col, 0.3))
            ctx.set_source(g)
            ctx.fill_preserve()
            ctx.set_source_rgba(*darker(col, 0.65), 0.9)
            ctx.set_line_width(max(1.0, min(6.0, side * 0.015)))
            ctx.stroke()
        # the spiral itself
        ctx.new_path()
        started = False
        for k in range(max(0, k0 - 2), min(len(self.sq), k0 + 34, shown)):
            x, y, s, d = self.sq[k]
            if s * scale < 0.5:
                break
            cx, cy, a0 = [(x + s, y + s, math.pi), (x, y + s, 1.5 * math.pi), (x, y, 0.0), (x + s, y, 0.5 * math.pi)][d]
            for j in range(13):
                a = a0 + (math.pi / 2) * j / 12
                px, py = tr(cx + s * math.cos(a), cy + s * math.sin(a))
                if not started:
                    ctx.move_to(px, py)
                    started = True
                else:
                    ctx.line_to(px, py)
        glow_stroke(ctx, (1.0, 0.97, 0.85), 4.0, 0.95)

    def hud(self):
        return f"Zoom ×{PHI ** self._Z(getattr(self, '_t', 0)):,.0f}" if False else None


# =====================================================================================
# Sunflower: dots at the golden angle; then the angle drifts and the spirals swirl.
# =====================================================================================

class Sunflower(Scene):
    title = "Sunflower Spiral"

    GA = math.pi * (3 - math.sqrt(5))

    def setup(self):
        p = self.params
        self.N = int(P(p, "dots", 1000, 300, 1600, int))
        self.gold = bool(self.rng.random() < 0.6)
        self.grow = self.dur * 0.4
        i = np.arange(self.N)
        self.ti = 0.3 + self.grow * (i / self.N) ** 0.55
        self.c = 500 / math.sqrt(self.N)
        self.cols = np.array([(mix(GOLDS[3], GOLDS[2], (k % 21) / 21) if self.gold else self.pal.at((k % 34) / 34)) for k in range(self.N)])
        self.shown = 0

    def _angle(self, t):
        d0 = self.grow + 1.5
        if t < d0:
            return self.GA
        x = (t - d0) / max(1.0, self.dur - d0 - 2)
        return self.GA + math.radians(0.9) * math.sin(math.pi * clamp01(x)) ** 2 * (1 if self.rng is None else 1) * math.sin(TAU * x * 1.0 + 0.5)

    def step(self, t, dt):
        idx = np.nonzero((self.ti > t) & (self.ti <= t + dt))[0]
        self.shown += len(idx)
        for k in idx[:: max(1, len(idx) // 2 + 1)][:2]:
            if k % 3 == 0 or len(idx) < 3:
                self.sound(self.ti[k], "pluck", 5 + (k % 13), 0.22, x=960)
        if int((t + dt) / 1.5) != int(t / 1.5) and t > self.grow + 1.5:
            self.sound(t + dt, "glass", 8 + int(t / 1.5) % 9, 0.25)

    def draw(self, ctx, t):
        ang = self._angle(t)
        i = np.arange(self.N)
        r = self.c * np.sqrt(i + 0.5)
        th = i * ang + 0.05 * t
        xs, ys = 960 + r * np.cos(th), 545 + r * np.sin(th)
        size = 3 + 9 * np.sqrt(i / self.N)
        for k in np.nonzero(self.ti <= t)[0]:
            s = size[k] * ease_out_back(clamp01((t - self.ti[k]) / 0.3))
            col = tuple(self.cols[k])
            circle(ctx, xs[k], ys[k], s, darker(col, 0.25))
            circle(ctx, xs[k] - s * 0.3, ys[k] - s * 0.3, s * 0.45, lighter(col, 0.45), 0.85)
        if t > self.grow:
            rng = np.random.default_rng(int(t * 4))
            for k in rng.integers(self.N // 2, self.N, 5):
                tw = 0.5 + 0.5 * math.sin(t * 5 + k)
                sparkle(ctx, xs[k], ys[k], 12 * tw, tw)

    def hud(self):
        return f"Seeds: {self.shown:,}"


# =====================================================================================
# Pythagoras tree: squares on squares, then the tree bends one way and the other.
# =====================================================================================

class PythagorasTree(Scene):
    title = "Pythagoras Tree"

    def setup(self):
        p = self.params
        self.D = int(P(p, "depth", 10, 6, 12, int))
        self.gold = bool(self.rng.random() < 0.35)
        self.grow_end = self.dur * 0.5
        self.slot = self.grow_end / (self.D + 1)
        self.lv = -1

    def _alpha(self, t):
        if t < self.grow_end + 0.5:
            return math.radians(45)
        x = t - self.grow_end - 0.5
        return math.radians(45 + 17 * math.sin(x * 0.55) * clamp01(x / 2))

    def step(self, t, dt):
        L = int((t + dt) / self.slot)
        if L != self.lv and L <= self.D:
            self.lv = L
            self.sound(L * self.slot, "marimba", 2 + L, 0.6)
            self.sound(L * self.slot, "tick", 13 + L % 5, 0.25)
        x = t + dt - self.grow_end - 0.5
        if x > 0 and int(x * 0.55 / math.pi) != int((x - dt) * 0.55 / math.pi):
            self.sound(t + dt, "bell", 7 + int(x) % 6, 0.35)

    def draw(self, ctx, t):
        al = self._alpha(t)
        ca, sa = math.cos(al), math.sin(al)
        p = np.array([[960.0 - 75, 1010.0]])
        q = np.array([[960.0 + 75, 1010.0]])
        for L in range(self.D + 1):
            g = ease_out_back(clamp01((t - L * self.slot) / self.slot))
            if g <= 0:
                break
            v = q - p
            w = np.stack([v[:, 1], -v[:, 0]], 1)
            a, b = p + w, q + w
            ag, bg = p + w * g, q + w * g
            col = mix((0.5, 0.32, 0.2), _gold(self.pal, L / self.D, self.gold), min(1.0, L / (self.D * 0.5)))
            ctx.new_path()
            for i in range(len(p)):
                ctx.move_to(*p[i])
                ctx.line_to(*q[i])
                ctx.line_to(*bg[i])
                ctx.line_to(*ag[i])
                ctx.close_path()
            ctx.set_source_rgb(*col)
            ctx.fill_preserve()
            ctx.set_source_rgba(*lighter(col, 0.4), 0.6)
            ctx.set_line_width(1.2)
            ctx.stroke()
            if g < 1:
                break
            u = (b - a) / np.linalg.norm(b - a, axis=1, keepdims=True)
            n = np.stack([u[:, 1], -u[:, 0]], 1)
            ln = np.linalg.norm(b - a, axis=1, keepdims=True)
            apex = a + ln * ca * (ca * u + sa * n)
            p = np.concatenate([a, apex])
            q = np.concatenate([apex, b])
            order = np.argsort(np.concatenate([np.arange(len(a)) * 2, np.arange(len(a)) * 2 + 1]))
            p, q = p[order], q[order]
        if t > self.grow_end:
            rng = np.random.default_rng(int(t * 3))
            for i in rng.integers(0, max(1, len(p)), 6):
                tw = 0.5 + 0.5 * math.sin(t * 4 + i)
                sparkle(ctx, p[i % len(p), 0], p[i % len(p), 1], 12 * tw, tw)

    def hud(self):
        n = 2 ** (min(self.D, max(0, self.lv)) + 1) - 1
        return f"Squares: {n:,}"


# =====================================================================================
# Apollonian circles: circles filling the gaps between circles, forever smaller.
# =====================================================================================

def _outer_path(ctx, kind, cx, cy, R):
    ctx.new_path()
    if kind == "heart":
        for k in range(200):
            a = TAU * k / 200
            x = 16 * math.sin(a) ** 3
            y = -(13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a))
            ctx.line_to(cx + x * R / 16.5, cy + 30 + y * R / 16.5)
    elif kind in ("triangle", "hexagon", "square"):
        n = {"triangle": 3, "hexagon": 6, "square": 4}[kind]
        a0 = -math.pi / 2 if n != 4 else -math.pi / 4
        RR = R * (1.12 if n == 3 else (1.0 if n == 6 else 1.18))
        dy = R * 0.16 if n == 3 else 0
        for k in range(n):
            ctx.line_to(cx + RR * math.cos(a0 + TAU * k / n), cy + dy + RR * math.sin(a0 + TAU * k / n))
    else:
        ctx.arc(cx, cy, R, 0, TAU)
    ctx.close_path()


def _piece_path(ctx, kind, x, y, s, rot):
    ctx.new_path()
    if kind == "hexagon":
        for k in range(6):
            ctx.line_to(x + s * math.cos(rot + TAU * k / 6), y + s * math.sin(rot + TAU * k / 6))
    elif kind == "star":
        for k in range(10):
            rr = s if k % 2 == 0 else s * 0.48
            a = rot - math.pi / 2 + TAU * k / 10
            ctx.line_to(x + rr * math.cos(a), y + rr * math.sin(a))
    elif kind == "square":
        h = s * 0.7
        for k in range(4):
            a = rot + math.pi / 4 + TAU * k / 4
            ctx.line_to(x + s * 0.98 * math.cos(a), y + s * 0.98 * math.sin(a))
        del h
    elif kind == "heart":
        for k in range(28):
            a = TAU * k / 28
            hx = 16 * math.sin(a) ** 3
            hy = -(13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a))
            ctx.line_to(x + hx * s / 17, y + s * 0.12 + hy * s / 17)
    else:
        ctx.arc(x, y, s, 0, TAU)
        return
    ctx.close_path()


def _pack(outer, cx, cy, R, minr, nmax=1400):
    """Greedy packing: again and again, the biggest circle that still fits (pieces sit inside these)."""
    from scipy.ndimage import distance_transform_edt

    st = 3.0
    W, H = int(DW / st), int(DH / st)
    surf = cairo.ImageSurface(cairo.FORMAT_A8, W, H)
    c = cairo.Context(surf)
    c.scale(1 / st, 1 / st)
    _outer_path(c, outer, cx, cy, R)
    c.fill()
    surf.flush()
    mask = np.frombuffer(surf.get_data(), np.uint8).reshape(H, surf.get_stride())[:, :W] > 127
    D = distance_transform_edt(mask) * st - st * 0.5
    X = (np.arange(W) + 0.5) * st
    Y = (np.arange(H) + 0.5) * st
    out = []
    for _ in range(nmax):
        idx = int(np.argmax(D))
        r = float(D.flat[idx])
        if r < minr:
            break
        y0, x0 = divmod(idx, W)
        x, y = X[x0], Y[y0]
        out.append((x, y, r - 1.5))
        win = int((2 * r + 6) / st) + 1
        ya, yb, xa, xb = max(0, y0 - win), min(H, y0 + win + 1), max(0, x0 - win), min(W, x0 + win + 1)
        d = np.hypot(X[None, xa:xb] - x, Y[ya:yb, None] - y) - r
        D[ya:yb, xa:xb] = np.minimum(D[ya:yb, xa:xb], d)
    return out


class Apollonian(Scene):
    title = "Apollonian Circles"
    COMBOS = [("heart", "hexagon"), ("triangle", "star"), ("square", "heart"), ("hexagon", "square"), ("circle", "star")]

    def setup(self):
        self._classic()
        p = self.params
        k = max(2, min(5, int(round(self.dur / 18))))
        first = str(p.get("shape") or "heart")
        i0 = next((i for i, cb in enumerate(self.COMBOS) if cb[0] == first), 0)
        self.stages = [("circle", "circle", [(z.real, z.imag, r) for z, r in self.circles])]
        minr = P(p, "min_radius", 3.0, 2.0, 8.0) + 1.0
        for j in range(k - 1):
            outer, piece = self.COMBOS[(i0 + j) % len(self.COMBOS)]
            self.stages.append((outer, piece, _pack(outer, 960.0, 545.0, 470.0, minr)))
        self.Ts = self.dur / len(self.stages)
        self.fill = self.Ts * 0.66
        ti, sid = [], []
        for s_, (_, _, cs) in enumerate(self.stages):
            n = len(cs)
            ti.append(s_ * self.Ts + 0.5 + self.fill * (np.arange(n) / max(1, n)) ** 0.5)
            sid.append(np.full(n, s_))
        self.ti = np.concatenate(ti)
        self.sid = np.concatenate(sid)
        self.rads = np.concatenate([[c[2] for c in cs] for _, _, cs in self.stages])
        self.rot0 = self.rng.uniform(0, TAU, len(self.ti))
        self.off = np.concatenate([[0], np.cumsum([len(cs) for _, _, cs in self.stages])])
        self.shown = 0

    def _classic(self):
        p = self.params
        R = 480.0
        c = complex(960, 545)
        a = float(self.rng.uniform(0.38, 0.62))
        minr = P(p, "min_radius", 3.0, 2.0, 8.0)
        circ = []

        def mk(k, z):
            return (k, z)

        c0 = mk(-1 / R, -c / R)
        r1, r2 = a * R, (1 - a) * R
        p1, p2 = c - (R - r1), c + (R - r2)
        c1, c2 = mk(1 / r1, p1 / r1), mk(1 / r2, p2 / r2)
        k0, k1, k2 = c0[0], c1[0], c2[0]
        kk = k0 + k1 + k2 + 2 * math.sqrt(abs(k0 * k1 + k1 * k2 + k2 * k0))
        cands = []
        for sgn in (1, -1):
            zz = c0[1] + c1[1] + c2[1] + sgn * 2 * cmath.sqrt(c0[1] * c1[1] + c1[1] * c2[1] + c2[1] * c0[1])
            cands.append(zz)
        cs = []
        for zz in cands:
            ctr = zz / kk
            ok = abs(abs(ctr - p1) - (r1 + 1 / kk)) < 1e-3 * R
            cs.append((ok, ctr))
        good = [ctr for ok, ctr in cs if ok] or [cs[0][1]]
        ctr3 = good[0]
        c3 = mk(kk, ctr3 * kk)
        ctr4 = complex(ctr3.real, 2 * c.imag - ctr3.imag)
        c4 = mk(kk, ctr4 * kk)
        circ = [c1, c2, c3, c4]

        def other(a_, b_, c_, d_):
            return (2 * (a_[0] + b_[0] + c_[0]) - d_[0], 2 * (a_[1] + b_[1] + c_[1]) - d_[1])

        q = [(c0, c1, c3, c2), (c0, c2, c3, c1), (c1, c2, c3, c0), (c0, c1, c4, c2), (c0, c2, c4, c1), (c1, c2, c4, c0)]
        while q and len(circ) < 2600:
            A, B, C, Dd = q.pop(0)
            E = other(A, B, C, Dd)
            if E[0] <= 0 or 1 / E[0] < minr:
                continue
            circ.append(E)
            q += [(A, B, E, C), (A, C, E, B), (B, C, E, A)]
        circ.sort(key=lambda e: -1 / e[0])
        self.R, self.c = R, c
        self.circles = [(e[1] / e[0], 1 / e[0]) for e in circ]

    def step(self, t, dt):
        idx = np.nonzero((self.ti > t) & (self.ti <= t + dt))[0]
        s_ = min(len(self.stages) - 1, int((t + dt) / self.Ts))
        self.shown = int(np.sum((self.ti <= t + dt) & (self.sid == s_)))
        if int(t / self.Ts) != int((t + dt) / self.Ts) and t > 0:
            self.sound(t + dt, "whoosh", 1, 0.4)
        for i in idx[:3]:
            r = self.rads[i]
            if r > 30:
                self.sound(self.ti[i], "pop", max(0, 14 - int(r / 25)), 0.6)
                self.sound(self.ti[i], "bell", max(2, 16 - int(r / 20)), 0.3)
            elif i % 4 == 0:
                self.sound(self.ti[i], "tick", 12 + int(30 - r) % 8, 0.2)

    def draw(self, ctx, t):
        s_ = min(len(self.stages) - 1, int(t / self.Ts))
        outer, piece, cs_ = self.stages[s_]
        lt = t - s_ * self.Ts
        fade = clamp01((self.Ts - lt) / 0.6) if s_ < len(self.stages) - 1 else 1.0
        intro = clamp01(lt / 0.5)
        rot = 0.03 * max(0.0, lt - self.fill) if outer == "circle" else 0.0
        cs, sn = math.cos(rot), math.sin(rot)
        cx, cy = 960.0, 545.0
        _outer_path(ctx, outer, cx, cy, 480.0 if outer == "circle" else 470.0)
        ctx.set_source_rgba(*lighter(self.pal.color(0), 0.4), 0.9 * fade * intro)
        ctx.set_line_width(4)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        ctx.stroke()
        a0 = self.off[s_]
        lo, hi = math.log(3), math.log(480)
        for i in np.nonzero((self.ti <= t) & (self.sid == s_))[0]:
            x0, y0, r = cs_[i - a0]
            dx, dy = x0 - cx, y0 - cy
            x, y = cx + dx * cs - dy * sn, cy + dx * sn + dy * cs
            s = r * ease_out_back(clamp01((t - self.ti[i]) / 0.35)) * fade
            if s <= 0.3:
                continue
            col = self.pal.at((math.log(max(r, 3)) - lo) / (hi - lo))
            if piece == "circle":
                if r > 14:
                    glossy(ctx, x, y, s * 0.96, col, glow=False)
                else:
                    circle(ctx, x, y, s * 0.92, lighter(col, 0.15))
                continue
            _piece_path(ctx, piece, x, y, s * 0.95, self.rot0[i] + 0.2 * lt * (1 if i % 2 else -1) * (r < 60))
            if r > 14:
                g = cairo.RadialGradient(x - s * 0.35, y - s * 0.4, s * 0.05, x, y, s * 1.1)
                g.add_color_stop_rgb(0, *lighter(col, 0.55))
                g.add_color_stop_rgb(0.55, *col)
                g.add_color_stop_rgb(1, *darker(col, 0.35))
                ctx.set_source(g)
                ctx.fill_preserve()
                ctx.set_source_rgba(*darker(col, 0.5), 0.8)
                ctx.set_line_width(max(1.0, s * 0.05))
                ctx.stroke()
            else:
                ctx.set_source_rgb(*lighter(col, 0.15))
                ctx.fill()
        if lt > self.fill:
            rng = np.random.default_rng(int(t * 3))
            for j in rng.integers(0, min(40, len(cs_)), 4):
                x0, y0, r = cs_[j]
                tw = 0.5 + 0.5 * math.sin(t * 4 + j)
                sparkle(ctx, x0 - r * 0.35, y0 - r * 0.4, 14 * tw, tw * fade)

    def hud(self):
        return f"Circles: {self.shown:,}"


SCENES = {
    "fractal_tree": FractalTree,
    "koch_snowflake": KochSnowflake,
    "snowflakes": SnowflakeGrowth,
    "chaos_game": ChaosGame,
    "dragon_curve": DragonCurve,
    "hilbert_curve": HilbertCurve,
    "golden_spiral": GoldenSpiral,
    "sunflower": Sunflower,
    "pythagoras_tree": PythagorasTree,
    "apollonian": Apollonian,
}
