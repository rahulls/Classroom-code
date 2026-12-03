"""Drawing-machine scenes: spirograph, harmonograph, Fourier circles, Lissajous table,
times-table circle (string art) and hypnotic dots."""
import math

import cairo
import numpy as np

from common import DH, DW, TAU, circle, clamp01, darker, ease_in_out, glossy, lighter, ring, text
from fx import GOLD, GOLDS, Trail, glow_stroke, hsv, mix, polyline, soft_glow, sparkle
from scenes import P, Scene


# =====================================================================================
# Spirograph: a gear rolls inside a ring and its pen draws petals; three patterns layer up.
# =====================================================================================

class Spirograph(Scene):
    title = "Spirograph"

    RATIOS = [(7, 12), (11, 24), (13, 30), (9, 20), (11, 30), (17, 40), (7, 18), (13, 28)]

    def setup(self):
        p = self.params
        n = int(P(p, "patterns", 2, 1, 5, int))
        n = max(1, min(n, int(self.dur // 24)))
        self.R = 430.0
        idx = self.rng.permutation(len(self.RATIOS))[:n]
        self.pats = []
        for k, i in enumerate(idx):
            a, b = self.RATIOS[i]
            self.pats.append({"r": self.R * a / b, "turns": a, "d": float(self.rng.uniform(0.55, 1.0)), "hue": float(self.rng.random()), "t0": k * self.dur / n, "len": self.dur / n})
        self.trail = Trail()
        self.cur = -1
        self.th = 0.0
        self.note_k = 0

    def _theta(self, pt, t):
        u = clamp01((t - pt["t0"]) / (pt["len"] * 0.85))
        return TAU * pt["turns"] * (u * u * (3 - 2 * u) * 0.25 + u * 0.75)

    def _pen(self, pt, th):
        R, r, d = self.R, pt["r"], pt["d"] * pt["r"]
        k = (R - r) / r
        return 960 + (R - r) * math.cos(th) + d * math.cos(k * th), 545 + (R - r) * math.sin(th) - d * math.sin(k * th)

    def step(self, t, dt):
        i = min(len(self.pats) - 1, int((t + dt) / (self.dur / len(self.pats))))
        if i != self.cur:
            self.cur = i
            self.th = 0.0
            self.note_k = 0
            self.trail.fade(0.55)
            self.sound(t + dt, "whoosh", 1, 0.4)
        pt = self.pats[i]
        th = self._theta(pt, t + dt)
        # a note every quarter petal (tips get a bell)
        per = TAU * pt["r"] / self.R / 4
        while (self.note_k + 1) * per <= th:
            self.note_k += 1
            tip = self.note_k % 4 == 0
            x, _ = self._pen(pt, self.note_k * per)
            self.sound(t + dt, "bell" if tip else "pluck", (8 if tip else 4) + (self.note_k // 4) % 9 + (self.note_k % 4), 0.45 if tip else 0.25, x=x)
        if self.trail.s is not None:
            c = self.trail.c
            n = max(2, int((th - self.th) / 0.004))
            ths = np.linspace(self.th, th, n)
            pts = [self._pen(pt, a) for a in ths]
            c.new_path()
            c.move_to(*pts[0])
            for q in pts[1:]:
                c.line_to(*q)
            col = hsv(pt["hue"] + th / (TAU * pt["turns"]) * 0.5, 0.75, 1.0)
            c.set_source_rgba(*col, 0.85)
            c.set_line_width(1.8)
            c.set_line_cap(cairo.LINE_CAP_ROUND)
            c.stroke()
        self.th = th

    def draw(self, ctx, t):
        self.trail.ctx(ctx)
        ring(ctx, 960, 545, self.R + 8, self.pal.ink, 3, 0.25)
        self.trail.paint(ctx)
        pt = self.pats[max(0, self.cur)]
        th = self.th
        gx, gy = 960 + (self.R - pt["r"]) * math.cos(th), 545 + (self.R - pt["r"]) * math.sin(th)
        ring(ctx, gx, gy, pt["r"], self.pal.ink, 2, 0.3)
        px, py = self._pen(pt, th)
        ctx.new_path()
        ctx.move_to(gx, gy)
        ctx.line_to(px, py)
        ctx.set_source_rgba(*self.pal.ink, 0.3)
        ctx.set_line_width(2)
        ctx.stroke()
        col = hsv(pt["hue"] + th / (TAU * pt["turns"]) * 0.5, 0.75, 1.0)
        soft_glow(ctx, px, py, 30, col, 0.8)
        glossy(ctx, px, py, 8, col)

    def hud(self):
        return f"Pattern {self.cur + 1} of {len(self.pats)}"


# =====================================================================================
# Harmonograph: two decaying pendulums steer a pen; a slowly shrinking, silky figure.
# =====================================================================================

class Harmonograph(Scene):
    title = "Harmonograph"

    def setup(self):
        p = self.params
        self.n = 2 if self.dur >= 40 else 1
        self.sl = self.dur / self.n
        self.trail = Trail()
        self.figs = []
        for k in range(self.n):
            a, b = [(2, 3), (3, 4), (1, 2), (3, 5), (4, 5)][int(self.rng.integers(0, 5))]
            det = float(self.rng.uniform(0.004, 0.02))
            self.figs.append({"f": (a + det, b, a, b + det), "ph": self.rng.uniform(0, TAU, 4), "d": float(self.rng.uniform(0.012, 0.025)), "hue": float(self.rng.random()), "rot": float(self.rng.uniform(-0.03, 0.03))})
        self.cur = -1
        self.tau = 0.0
        self.prev_sign = 1.0

    def _pos(self, fg, tau):
        f1, f2, f3, f4 = fg["f"]
        p1, p2, p3, p4 = fg["ph"]
        e = math.exp(-fg["d"] * tau)
        x = 230 * math.sin(f1 * tau + p1) * e + 200 * math.sin(f2 * tau + p2) * e
        y = 220 * math.sin(f3 * tau + p3) * e + 180 * math.sin(f4 * tau + p4) * e
        r = fg["rot"] * tau
        return 960 + x * math.cos(r) - y * math.sin(r), 545 + x * math.sin(r) + y * math.cos(r), e

    def step(self, t, dt):
        i = min(self.n - 1, int((t + dt) / self.sl))
        if i != self.cur:
            self.cur = i
            self.tau = 0.0
            self.trail.fade(1.0)
            self.sound(t + dt, "whoosh", 1, 0.4)
        fg = self.figs[i]
        speed = 160.0 / (self.sl * 0.9)
        new = min(160.0, self.tau + speed * dt)
        if self.trail.s is not None and new > self.tau:
            c = self.trail.c
            taus = np.linspace(self.tau, new, max(2, int((new - self.tau) / 0.01)))
            pts = [self._pos(fg, a) for a in taus]
            c.new_path()
            c.move_to(pts[0][0], pts[0][1])
            for q in pts[1:]:
                c.line_to(q[0], q[1])
            col = hsv(fg["hue"] + new / 160 * 0.6, 0.7, 1.0)
            c.set_source_rgba(*col, 0.8)
            c.set_line_width(1.8)
            c.stroke()
            # a note each time the first pendulum swings through the middle
            f1, _, _, _ = fg["f"]
            for a in taus:
                s = 1.0 if math.sin(f1 * a + fg["ph"][0]) >= 0 else -1.0
                if s != self.prev_sign:
                    self.prev_sign = s
                    e = math.exp(-fg["d"] * a)
                    self.sound(t + dt, "marimba", 4 + int(a / 9) % 12, 0.55 * e + 0.08, x=self._pos(fg, a)[0])
        self.tau = new

    def draw(self, ctx, t):
        self.trail.ctx(ctx)
        self.trail.paint(ctx)
        if self.cur >= 0:
            fg = self.figs[self.cur]
            x, y, e = self._pos(fg, self.tau)
            col = hsv(fg["hue"] + self.tau / 160 * 0.6, 0.7, 1.0)
            soft_glow(ctx, x, y, 28, col, 0.8)
            glossy(ctx, x, y, 7, (1, 1, 1))

    def hud(self):
        return None


# =====================================================================================
# Fourier circles: dozens of spinning circles, chained, draw a heart, a star, a flower…
# =====================================================================================

def _shape_points(kind, n=512):
    t = np.linspace(0, TAU, 4000, endpoint=False)
    if kind == "heart":
        x = 16 * np.sin(t) ** 3
        y = -(13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t))
    elif kind == "star":
        k = np.arange(11) % 10
        ang = -math.pi / 2 + TAU * k / 10
        rad = np.where(k % 2 == 0, 1.0, 0.42)
        vx, vy = rad * np.cos(ang), rad * np.sin(ang)
        u = t / TAU * 10
        i = np.floor(u).astype(int) % 10
        f = u - np.floor(u)
        x = vx[i] + (vx[i + 1] - vx[i]) * f
        y = vy[i] + (vy[i + 1] - vy[i]) * f
    elif kind == "infinity":
        x = np.cos(t) / (1 + np.sin(t) ** 2)
        y = np.sin(t) * np.cos(t) / (1 + np.sin(t) ** 2)
    elif kind == "flower":
        r = 0.55 + 0.45 * np.cos(5 * t)
        x, y = r * np.cos(t), r * np.sin(t)
    else:  # trefoil
        x = np.sin(t) + 2 * np.sin(2 * t)
        y = np.cos(t) - 2 * np.cos(2 * t)
    d = np.hypot(np.diff(np.append(x, x[0])), np.diff(np.append(y, y[0])))
    s = np.concatenate([[0], np.cumsum(d)])[:-1]
    q = np.linspace(0, s[-1] + d[-1], n, endpoint=False)
    x, y = np.interp(q, s, x), np.interp(q, s, y)
    z = x + 1j * y
    z -= z.mean()
    z /= np.abs(z).max()
    return z


class FourierDraw(Scene):
    title = "Circles Drawing"

    def setup(self):
        p = self.params
        m = int(P(p, "circles", 50, 10, 120, int))
        kinds = ["heart", "star", "flower", "infinity", "trefoil"]
        order = list(self.rng.permutation(kinds))
        n = max(1, min(4, int(self.dur // 14)))
        self.sl = self.dur / n
        self.figs = []
        for k in range(n):
            z = _shape_points(order[k % len(order)])
            N = len(z)
            c = np.fft.fft(z) / N
            freq = np.fft.fftfreq(N, 1 / N)
            keep = np.argsort(-np.abs(c))[:m]
            keep = keep[np.argsort(-np.abs(c[keep]))]
            tau = np.linspace(0, 1, 1200)
            path = (c[keep][None, :] * np.exp(1j * TAU * freq[keep][None, :] * tau[:, None])).sum(1)
            self.figs.append({"c": c[keep], "f": freq[keep], "path": path, "kind": order[k % len(order)], "col": self.pal.color(k + 1)})
        self.S = 380.0
        self.cur = -1
        self.notes = 0

    def _tau(self, t):
        lt = t - self.cur * self.sl
        return clamp01((lt - 0.6) / (self.sl * 0.72))

    def step(self, t, dt):
        i = min(len(self.figs) - 1, int((t + dt) / self.sl))
        if i != self.cur:
            self.cur = i
            self.notes = 0
            self.sound(t + dt, "whoosh", 1, 0.4)
        tau = self._tau(t + dt)
        k = int(tau * 24)
        if k > self.notes and tau < 1:
            self.notes = k
            melody = [0, 2, 4, 5, 7, 5, 4, 2]
            self.sound(t + dt, "pluck", 6 + melody[k % 8] + (k // 8) * 2, 0.35)
        if tau >= 1 and self.notes < 99:
            self.notes = 99
            for j, s in enumerate((8, 10, 12, 15, 17)):
                self.sound(t + dt + j * 0.07, "bell", s, 0.4)

    def draw(self, ctx, t):
        if self.cur < 0:
            return
        fg = self.figs[self.cur]
        lt = t - self.cur * self.sl
        a = clamp01(min(lt / 0.4, (self.sl - lt) / 0.5))
        tau = self._tau(t)
        cx, cy = 960, 545
        path = fg["path"]
        n = max(2, int(tau * (len(path) - 1)) + 1)
        xs, ys = cx + self.S * path[:n].real, cy + self.S * path[:n].imag
        done = tau >= 1
        if done:
            f = clamp01((lt - 0.6 - self.sl * 0.72) / 0.6)
            polyline(ctx, xs, ys, close=True)
            ctx.set_source_rgba(*fg["col"], 0.25 * f * a)
            ctx.fill()
        polyline(ctx, xs, ys)
        glow_stroke(ctx, lighter(fg["col"], 0.2), 4, a)
        if not done:
            z = 0j
            terms = fg["c"] * np.exp(1j * TAU * fg["f"] * tau)
            ctx.set_line_width(1.3)
            for k, term in enumerate(terms):
                r = abs(term) * self.S
                x0, y0 = cx + z.real * self.S, cy + z.imag * self.S
                if r > 1.5:
                    ring(ctx, x0, y0, r, self.pal.ink, 1.2, 0.18 * a)
                z += term
                ctx.new_path()
                ctx.move_to(x0, y0)
                ctx.line_to(cx + z.real * self.S, cy + z.imag * self.S)
                ctx.set_source_rgba(*self.pal.ink, 0.5 * a)
                ctx.stroke()
            glossy(ctx, cx + z.real * self.S, cy + z.imag * self.S, 7, (1, 1, 1))
        else:
            for k in range(4):
                i = int((k * 0.25 + 0.1 * math.sin(t)) * (len(path) - 1)) % len(path)
                tw = 0.5 + 0.5 * math.sin(t * 4 + k)
                sparkle(ctx, cx + self.S * path[i].real, cy + self.S * path[i].imag, 18 * tw, tw * a)

    def hud(self):
        if self.cur < 0:
            return None
        return f"{len(self.figs[self.cur]['c'])} circles"


# =====================================================================================
# Lissajous table: circles along the top and side spin at 1x, 2x, 3x… every cell draws a curve.
# =====================================================================================

class LissajousTable(Scene):
    title = "Lissajous Table"

    def setup(self):
        p = self.params
        self.ny = int(P(p, "size", 6, 4, 8, int))
        self.nx = max(self.ny, int(round((self.ny + 1) * 16 / 9)) - 1)
        self.n = self.nx
        self.cell = min(1880.0 / (self.nx + 1), 1050.0 / (self.ny + 1))
        self.r = self.cell * 0.4
        self.x0 = 960 - (self.nx + 1) * self.cell / 2
        self.y0 = 540 - (self.ny + 1) * self.cell / 2
        self.cycle = float(P(p, "cycle_s", 14, 8, 30))
        self.prev = None
        self.k = 0

    def _ang(self, t):
        c = int(t / self.cycle)
        return TAU * (t / self.cycle - c), c

    def step(self, t, dt):
        a, c = self._ang(t + dt)
        lap = (np.arange(1, self.n + 1) * (t + dt) / self.cycle)
        if self.prev is not None:
            for j in np.nonzero(np.floor(lap) > np.floor(self.prev))[0][:3]:
                self.sound(t + dt, "bell", 4 + (j * 2) % 14, 0.3, x=self.x0 + (j + 1.5) * self.cell)
        self.prev = lap
        if c != self.k:
            self.k = c
            self.sound(t + dt, "glass", 12, 0.4)

    def draw(self, ctx, t):
        a, c = self._ang(t)
        phase = (c % 4) * math.pi / 4
        nx, ny, cell, r = self.nx, self.ny, self.cell, self.r
        xs = self.x0 + (np.arange(nx) + 1.5) * cell
        ys = self.y0 + (np.arange(ny) + 1.5) * cell
        fx_ = np.arange(1, nx + 1)
        fy_ = np.arange(1, ny + 1)
        top_y = self.y0 + cell / 2
        left_x = self.x0 + cell / 2
        for j in range(nx):
            col = hsv(j / nx, 0.7, 1.0)
            ring(ctx, xs[j], top_y, r, col, 3, 0.85)
            dx = xs[j] + r * math.cos(fx_[j] * a - math.pi / 2)
            dy = top_y + r * math.sin(fx_[j] * a - math.pi / 2)
            glossy(ctx, dx, dy, 7, col)
            ctx.new_path()
            ctx.move_to(dx, dy)
            ctx.line_to(dx, self.y0 + (ny + 1) * cell)
            ctx.set_source_rgba(*self.pal.ink, 0.12)
            ctx.set_line_width(1.2)
            ctx.stroke()
        for i in range(ny):
            col = hsv(i / ny, 0.7, 1.0)
            ring(ctx, left_x, ys[i], r, col, 3, 0.85)
            ex = left_x + r * math.cos(fy_[i] * a - math.pi / 2)
            ey = ys[i] + r * math.sin(fy_[i] * a - math.pi / 2 + phase)
            glossy(ctx, ex, ey, 7, col)
            ctx.new_path()
            ctx.move_to(ex, ey)
            ctx.line_to(self.x0 + (nx + 1) * cell, ey)
            ctx.set_source_rgba(*self.pal.ink, 0.12)
            ctx.set_line_width(1.2)
            ctx.stroke()
        s = np.linspace(0, a, max(2, int(a / TAU * 70 * max(nx, ny))))
        for i in range(ny):
            for j in range(nx):
                cx = xs[j] + r * np.cos(fx_[j] * s - math.pi / 2)
                cy = ys[i] + r * np.sin(fy_[i] * s - math.pi / 2 + phase)
                col = hsv((i / ny + j / nx) / 2, 0.65, 1.0)
                polyline(ctx, cx, cy)
                ctx.set_source_rgba(*col, 0.92)
                ctx.set_line_width(2.6)
                ctx.stroke()
                circle(ctx, cx[-1], cy[-1], 4.5, lighter(col, 0.5))

    def hud(self):
        return None


# =====================================================================================
# Times-table circle: lines from every point n to n×k; k slides up: cardioid, nephroid…
# =====================================================================================

class TimesTable(Scene):
    title = "Times Table Circle"

    def setup(self):
        p = self.params
        self.N = int(P(p, "points", 240, 80, 400, int))
        self.k_end = P(p, "k_end", min(2 + self.dur * 0.17, 21), 4, 80)
        self.gold = str(p.get("colors") or ("gold" if self.rng.random() < 0.5 else "rainbow")) == "gold"
        self.R = 460.0
        self.last_int = 2

    def _k(self, t):
        u = clamp01(t / (self.dur - 1.5))
        return 2 + (self.k_end - 2) * (u * 0.85 + 0.15 * u * u)

    def step(self, t, dt):
        self._t = t + dt
        k = self._k(t + dt)
        if int(k) > self.last_int:
            self.last_int = int(k)
            self.sound(t + dt, "bell", 4 + (self.last_int * 3) % 15, 0.45)
            self.sound(t + dt, "glass", 12 + self.last_int % 6, 0.2)

    def draw(self, ctx, t):
        k = self._k(t)
        N, R = self.N, self.R
        i = np.arange(N)
        a0 = TAU * i / N - math.pi / 2
        a1 = TAU * (i * k % N) / N - math.pi / 2
        x0, y0 = 960 + R * np.cos(a0), 545 + R * np.sin(a0)
        x1, y1 = 960 + R * np.cos(a1), 545 + R * np.sin(a1)
        ctx.save()
        ctx.set_operator(cairo.OPERATOR_ADD)
        groups = 12
        ctx.set_line_width(1.6)
        for g in range(groups):
            col = mix(GOLDS[3], GOLDS[2], g / groups) if self.gold else hsv(g / groups + 0.02 * t, 0.75, 1.0)
            ctx.new_path()
            for m in range(g, N, groups):
                ctx.move_to(x0[m], y0[m])
                ctx.line_to(x1[m], y1[m])
            ctx.set_source_rgba(*col, 0.45)
            ctx.stroke()
        ctx.restore()
        ring(ctx, 960, 545, R, GOLD if self.gold else self.pal.ink, 2.5, 0.6)

    def hud(self):
        return f"× {self._k(getattr(self, '_t', 0.0)):.2f}"


# =====================================================================================
# Hypnotic dots: every dot only moves in a straight line, yet together they roll a circle.
# =====================================================================================

class HypnoticDots(Scene):
    title = "Hypnotic Dots"

    def setup(self):
        p = self.params
        self.n = int(P(p, "dots", 12, 6, 24, int))
        self.R = 420.0
        self.w = P(p, "speed", 1.6, 0.6, 3.0)
        self.add_every = self.dur * 0.45 / self.n
        self.trail = Trail()
        self.prev = None

    def _count(self, t):
        return min(self.n, 1 + int(t / self.add_every))

    def _mode(self, t):
        return 0 if t < self.dur * 0.55 else 1

    def _pos(self, t):
        n = self.n
        i = np.arange(n)
        ang = math.pi * i / n
        mode = self._mode(t)
        ph = ang if mode == 0 else 2 * ang
        s = np.cos(self.w * t - ph)
        return 960 + self.R * s * np.cos(ang), 545 + self.R * s * np.sin(ang), s

    def step(self, t, dt):
        _, _, s = self._pos(t + dt)
        cnt = self._count(t + dt)
        if self.prev is not None:
            hit = np.nonzero(np.sign(np.diff(np.stack([self.prev, s]), axis=0)[0]) != 0)[0]
            for i in range(cnt):
                was = self.prev[i]
                if abs(s[i]) > 0.995 and abs(was) <= 0.995:
                    self.sound(t + dt, "marimba", 4 + i % 12, 0.4, x=960 + self.R * s[i] * math.cos(math.pi * i / self.n))
        self.prev = s
        if int((t + dt) / self.add_every) != int(t / self.add_every) and self._count(t + dt) <= self.n:
            self.sound(t + dt, "pop", 10 + self._count(t + dt) % 8, 0.4)

    def draw(self, ctx, t):
        tc = self.trail.ctx(ctx)
        self.trail.fade(0.3)
        xs, ys, s = self._pos(t)
        cnt = self._count(t)
        for i in range(cnt):
            col = hsv(i / self.n, 0.75, 1.0)
            circle(tc, xs[i], ys[i], 10, col, 0.5)
        self.trail.paint(ctx)
        for i in range(cnt):
            ang = math.pi * i / self.n
            ctx.new_path()
            ctx.move_to(960 - self.R * math.cos(ang), 545 - self.R * math.sin(ang))
            ctx.line_to(960 + self.R * math.cos(ang), 545 + self.R * math.sin(ang))
            ctx.set_source_rgba(*self.pal.ink, 0.13)
            ctx.set_line_width(2)
            ctx.stroke()
        ring(ctx, 960, 545, self.R + 14, self.pal.ink, 2, 0.2)
        for i in range(cnt):
            col = hsv(i / self.n, 0.75, 1.0)
            glossy(ctx, xs[i], ys[i], 19, col)

    def hud(self):
        return None


SCENES = {
    "spirograph": Spirograph,
    "harmonograph": Harmonograph,
    "fourier_draw": FourierDraw,
    "lissajous_table": LissajousTable,
    "times_table": TimesTable,
    "hypnotic_dots": HypnoticDots,
}
