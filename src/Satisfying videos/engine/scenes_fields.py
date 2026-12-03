"""Field scenes (numpy grids drawn as pictures): raindrop ripples / liquid gold, lava lamp,
Turing patterns (reaction-diffusion), silk flow (particles in a flow field), Chladni sand."""
import math

import cairo
import numpy as np

from common import DH, DW, TAU, clamp01, darker, ease_in_out, lighter, ring
from fx import GOLD, GOLDS, Trail, colormap, hsv, metal_fill, mix, paint_array, rounded_rect, soft_glow, sparkle
from scenes import P, Scene


def _shade(h, base, gold=False, k=6.0, spec_pow=40):
    """Height map -> lit RGB (diffuse + a bright specular), for water / liquid metal looks."""
    gy, gx = np.gradient(h)
    nx, ny, nz = -gx * k, -gy * k, np.ones_like(h)
    inv = 1 / np.sqrt(nx * nx + ny * ny + 1)
    nx, ny, nz = nx * inv, ny * inv, nz * inv
    L = np.array([-0.45, -0.55, 0.7])
    L /= np.linalg.norm(L)
    H = L + np.array([0, 0, 1.0])
    H /= np.linalg.norm(H)
    dif = np.clip(nx * L[0] + ny * L[1] + nz * L[2], 0, 1)
    spec = np.clip(nx * H[0] + ny * H[1] + nz * H[2], 0, 1) ** spec_pow
    base = np.asarray(base, float)
    if base.ndim == 1:
        base = base[None, None, :]
    rgb = base * (0.35 + 0.75 * dif[..., None]) + spec[..., None] * (0.9 if gold else 0.75)
    return np.clip(rgb, 0, 1)


# =====================================================================================
# Raindrops on water (or liquid gold): every drop rings a note and spreads perfect ripples.
# =====================================================================================

class RipplePond(Scene):
    title = "Raindrop Ripples"

    LIQUIDS = {"gold": (1.0, 0.8, 0.25), "rose": (0.86, 0.44, 0.55), "emerald": (0.08, 0.68, 0.42), "violet": (0.44, 0.27, 0.9),
               "ruby": (0.8, 0.1, 0.24), "aqua": (0.1, 0.66, 0.84), "water": None, "rainbow": None}
    METALLIC = ("gold", "rose", "emerald", "violet", "ruby", "aqua")

    def setup(self):
        p = self.params
        names = ["violet", "emerald", "rose", "aqua", "ruby", "rainbow", "gold", "water"]
        self.liquid = str(p.get("liquid") or names[int(self.rng.integers(0, len(names)))])
        if self.liquid not in self.LIQUIDS:
            self.liquid = "water"
        self.gold = self.liquid in self.METALLIC
        self.W, self.H = 320, 180
        self.u = np.zeros((self.H, self.W))
        self.v = np.zeros((self.H, self.W))
        rate = P(p, "drops_per_s", 1.6, 0.4, 5.0)
        t, drops = 0.3, []
        while t < self.dur - 1:
            drops.append((t, float(self.rng.uniform(25, self.W - 25)), float(self.rng.uniform(20, self.H - 20)), float(self.rng.uniform(0.6, 1.4))))
            t += float(self.rng.exponential(1 / rate)) if self.rng.random() > 0.15 else 0.12
        self.drops = drops
        self.di = 0
        self.sim = 0.0
        yy, xx = np.mgrid[-6:7, -6:7]
        self.kernel = np.exp(-(xx * xx + yy * yy) / 9.0)
        if self.liquid == "water":
            self.base = lighter(self.pal.color(0), 0.0)
        elif self.liquid == "rainbow":
            yy, xx = np.mgrid[0:self.H, 0:self.W]
            self.hue0 = (xx / self.W * 0.6 + yy / self.H * 0.35)
            self.base = None
        else:
            self.base = self.LIQUIDS[self.liquid]
        self.splash = []

    def _drop(self, x, y, a):
        xi, yi = int(x), int(y)
        self.u[yi - 6:yi + 7, xi - 6:xi + 7] -= 4.0 * a * self.kernel

    def step(self, t, dt):
        while self.di < len(self.drops) and self.drops[self.di][0] <= t + dt:
            ts, x, y, a = self.drops[self.di]
            self._drop(x, y, a)
            self.splash.append((ts, x, y))
            idx = int(x / self.W * 14) + 2
            self.sound(ts, "glass" if self.gold else "pluck", idx, 0.5 * a, x=x / self.W * DW)
            self.sound(ts, "tick", 16, 0.15 * a, x=x / self.W * DW)
            self.di += 1
        self.sim += dt
        while self.sim >= 1 / 120:
            self.sim -= 1 / 120
            u = self.u
            lap = np.zeros_like(u)
            lap[1:-1, 1:-1] = u[:-2, 1:-1] + u[2:, 1:-1] + u[1:-1, :-2] + u[1:-1, 2:] - 4 * u[1:-1, 1:-1]
            self.v = (self.v + 0.42 * lap) * 0.996
            u = u + self.v
            sm = u.copy()
            sm[1:-1, 1:-1] = (u[1:-1, 1:-1] * 4 + u[:-2, 1:-1] + u[2:, 1:-1] + u[1:-1, :-2] + u[1:-1, 2:]) / 8
            self.u = sm * 0.9995

    def draw(self, ctx, t):
        if self.liquid == "rainbow":
            h = (self.hue0 + 0.03 * t) % 1.0
            hue = np.clip(np.abs((h[..., None] * 6 + np.array([0.0, 4.0, 2.0])) % 6 - 3) - 1, 0, 1)
            base = 0.18 + 0.5 * hue
            rgb = _shade(self.u, base, True, k=4.5, spec_pow=50) * 0.9
        else:
            rgb = _shade(self.u, self.base, self.gold, k=4.5, spec_pow=60 if self.gold else 40)
            if not self.gold:
                deep = (np.asarray(self.pal.bg[1]) * 0.7 + np.asarray(self.base) * 0.3) if self.liquid == "water" else np.asarray(self.base) * 0.35
                rgb = rgb * 0.55 + deep[None, None, :] * 0.45
        paint_array(ctx, rgb, 0, 0, DW, DH, smooth=True)
        keep = []
        for ts, x, y in self.splash:
            age = t - ts
            if 0 <= age < 0.35:
                sparkle(ctx, x / self.W * DW, y / self.H * DH, 26 * (1 - age / 0.35), 1 - age / 0.35)
            if age < 0.4:
                keep.append((ts, x, y))
        self.splash = keep

    def hud(self):
        return f"Drops: {self.di}"


# =====================================================================================
# Lava lamp: glowing blobs rise, merge, split and sink.
# =====================================================================================

class LavaLamp(Scene):
    title = "Lava Lamp"

    def setup(self):
        p = self.params
        self.n = int(P(p, "blobs", 11, 5, 18, int))
        rng = self.rng
        self.bx = rng.uniform(300, 1620, self.n)
        self.r = rng.uniform(70, 140, self.n)
        self.w = rng.uniform(0.12, 0.3, self.n)
        self.ph = rng.uniform(0, TAU, self.n)
        self.wx = rng.uniform(0.05, 0.15, self.n)
        self.cols = np.array([self.pal.color(i) for i in range(self.n)])
        self.W, self.H = 240, 135
        ys, xs = np.mgrid[0:self.H, 0:self.W]
        self.X = (xs + 0.5) * DW / self.W
        self.Y = (ys + 0.5) * DH / self.H
        self.close = None

    def _pos(self, t):
        x = self.bx + 140 * np.sin(self.wx * t + self.ph)
        y = 540 + 380 * np.sin(self.w * t + self.ph * 1.3)
        return x, y

    def step(self, t, dt):
        x, y = self._pos(t + dt)
        d = np.hypot(x[:, None] - x[None, :], y[:, None] - y[None, :])
        touch = d < (self.r[:, None] + self.r[None, :]) * 0.85
        if self.close is not None:
            iu = np.triu_indices(self.n, 1)
            new = touch[iu] & ~self.close[iu]
            gone = ~touch[iu] & self.close[iu]
            for a, b in list(zip(iu[0][new], iu[1][new]))[:2]:
                self.sound(t + dt, "pop", 2 + (a + b) % 8, 0.45, x=x[a])
            for a, b in list(zip(iu[0][gone], iu[1][gone]))[:2]:
                self.sound(t + dt, "pluck", 9 + (a * 3 + b) % 9, 0.3, x=x[a])
        self.close = touch

    def draw(self, ctx, t):
        x, y = self._pos(t)
        f = np.zeros((self.H, self.W))
        wsum = np.zeros((self.H, self.W, 3))
        for i in range(self.n):
            c = self.r[i] ** 2 / ((self.X - x[i]) ** 2 + (self.Y - y[i]) ** 2 + 1)
            f += c
            wsum += c[..., None] * self.cols[i]
        col = wsum / np.maximum(f, 1e-6)[..., None]
        inside = np.clip((f - 0.85) / 0.3, 0, 1)
        glow = np.clip((f - 0.3) / 0.7, 0, 1) * 0.35
        h = np.tanh(np.clip(f - 0.85, 0, None) * 1.5)
        lit = _shade(h, (1, 1, 1), k=9.0, spec_pow=25)
        light = lit.mean(-1)
        spec = np.clip((light - 0.95) / 0.3, 0, 1) * inside
        rgb = col * (0.45 + 0.6 * light)[..., None] * inside[..., None] + col * (1 - inside)[..., None] + spec[..., None] * 0.6
        alpha = np.maximum(inside, glow)
        paint_array(ctx, np.clip(rgb, 0, 1), 0, 0, DW, DH, alpha=alpha, smooth=True)

    def hud(self):
        return None


# =====================================================================================
# Turing patterns: two chemicals react and spread; coral, spots and mazes grow by themselves.
# =====================================================================================

PRESETS = {"coral": (0.0545, 0.062), "maze": (0.029, 0.057), "fingerprint": (0.037, 0.06)}


class TuringPatterns(Scene):
    title = "Turing Patterns"

    def setup(self):
        p = self.params
        names = list(PRESETS)
        first = str(p.get("pattern") or names[int(self.rng.integers(0, len(names)))])
        first = first if first in PRESETS else "coral"
        second = [n for n in names if n != first][int(self.rng.integers(0, len(names) - 1))]
        self.presets = [first, second] if self.dur >= 40 else [first]
        self.W, self.H = 256, 144
        self.U = np.ones((self.H, self.W))
        self.V = np.zeros((self.H, self.W))
        self.sim = 0.0
        t, seeds = 0.2, []
        while t < self.dur * 0.8:
            seeds.append((t, int(self.rng.integers(12, self.W - 12)), int(self.rng.integers(12, self.H - 12))))
            t += float(self.rng.uniform(1.5, 4.0)) if t > 2.5 else 0.25
        self.seeds = seeds
        self.si = 0
        c = [darker(self.pal.bg[1], 0.2), self.pal.color(0), self.pal.color(1), lighter(self.pal.color(2), 0.5)]
        self.cmap = c
        self.cur = -1

    def _lap(self, a):
        return (np.roll(a, 1, 0) + np.roll(a, -1, 0) + np.roll(a, 1, 1) + np.roll(a, -1, 1)) * 0.2 + (np.roll(np.roll(a, 1, 0), 1, 1) + np.roll(np.roll(a, 1, 0), -1, 1) + np.roll(np.roll(a, -1, 0), 1, 1) + np.roll(np.roll(a, -1, 0), -1, 1)) * 0.05 - a

    def step(self, t, dt):
        k = min(len(self.presets) - 1, int((t + dt) / (self.dur / len(self.presets))))
        if k != self.cur:
            self.cur = k
            if t > 0:
                self.sound(t + dt, "whoosh", 1, 0.45)
                self.sound(t + dt, "bell", 9, 0.4)
        F, K = PRESETS[self.presets[k]]
        while self.si < len(self.seeds) and self.seeds[self.si][0] <= t + dt:
            ts, x, y = self.seeds[self.si]
            self.V[y - 4:y + 5, x - 4:x + 5] = 0.5
            self.U[y - 4:y + 5, x - 4:x + 5] = 0.5
            self.sound(ts, "glass", 6 + int(x / self.W * 12), 0.45, x=x / self.W * DW)
            self.si += 1
        self.sim += dt
        steps = 0
        while self.sim >= 1 / 1100 and steps < 24:
            self.sim -= 1 / 1100
            steps += 1
            U, V = self.U, self.V
            uvv = U * V * V
            self.U = U + (1.0 * self._lap(U) - uvv + F * (1 - U))
            self.V = V + (0.5 * self._lap(V) + uvv - (F + K) * V)
        self.sim = min(self.sim, 0.05)

    def draw(self, ctx, t):
        v = np.clip(self.V / 0.42, 0, 1)
        rgb = colormap(v, self.cmap)
        lit = _shade(v, (1, 1, 1), k=2.0, spec_pow=25)
        rgb = np.clip(rgb * (0.55 + 0.6 * lit.mean(-1, keepdims=True)) + (lit.mean(-1, keepdims=True) > 0.98) * 0.2, 0, 1)
        paint_array(ctx, rgb, 0, 0, DW, DH, smooth=True)

    def hud(self):
        return self.presets[max(0, self.cur)].capitalize()


# =====================================================================================
# Silk flow: thousands of particles follow an invisible, slowly changing current.
# =====================================================================================

class SilkFlow(Scene):
    title = "Silk Flow"

    def setup(self):
        p = self.params
        self.K = int(P(p, "particles", 2600, 800, 5000, int))
        self.gold = bool(self.rng.random() < 0.4)
        self.p = np.stack([self.rng.uniform(0, DW, self.K), self.rng.uniform(0, DH, self.K)], 1)
        self.life = self.rng.uniform(0, 6, self.K)
        self.seed = self.rng.uniform(0, TAU, 6)
        self.trail = Trail()
        self.groups = 10
        self.next_note = 0.5

    def _angle(self, x, y, t):
        s = self.seed
        return 1.8 * np.sin(x * 0.0035 + s[0] + t * 0.11) + 1.6 * np.cos(y * 0.0042 + s[1] - t * 0.09) + 1.2 * np.sin((x - y) * 0.0024 + s[2] + t * 0.07) + 0.8 * np.cos((x + y) * 0.006 + s[3])

    def step(self, t, dt):
        self._dt = dt
        if t + dt >= self.next_note:
            melody = [0, 4, 7, 9, 7, 4, 2, 4]
            k = int(self.next_note / 1.6)
            self.sound(self.next_note, "bell", 5 + melody[k % 8], 0.28)
            self.sound(self.next_note, "glass", 12 + melody[(k + 3) % 8], 0.12)
            self.next_note += 1.6

    def draw(self, ctx, t):
        tc = self.trail.ctx(ctx)
        self.trail.fade(min(0.2, 2.7 * getattr(self, "_dt", 1 / 60)))
        a = self._angle(self.p[:, 0], self.p[:, 1], t)
        dt = getattr(self, "_dt", 1 / 60)
        v = np.stack([np.cos(a), np.sin(a)], 1) * 300.0
        old = self.p.copy()
        self.p = self.p + v * dt
        self.life -= dt
        out = (self.p[:, 0] < 0) | (self.p[:, 0] > DW) | (self.p[:, 1] < 0) | (self.p[:, 1] > DH) | (self.life < 0)
        n = int(out.sum())
        if n:
            self.p[out] = np.stack([self.rng.uniform(0, DW, n), self.rng.uniform(0, DH, n)], 1)
            old[out] = self.p[out]
            self.life[out] = self.rng.uniform(3, 7, n)
        g = (np.arange(self.K) % self.groups)
        tc.set_line_width(2.0)
        tc.set_line_cap(cairo.LINE_CAP_ROUND)
        for k in range(self.groups):
            m = np.nonzero(g == k)[0]
            tc.new_path()
            for i in m:
                tc.move_to(old[i, 0], old[i, 1])
                tc.line_to(self.p[i, 0], self.p[i, 1])
            col = mix(GOLDS[3], GOLDS[2], k / self.groups) if self.gold else self.pal.at(k / (self.groups - 1))
            tc.set_source_rgba(*col, 0.8)
            tc.stroke()
        self.trail.paint(ctx)

    def hud(self):
        return None


# =====================================================================================
# Chladni plate: a tone plays and sand dances into the plate's hidden pattern.
# =====================================================================================

MODES = [(1, 2), (2, 3), (1, 4), (3, 5), (2, 5), (4, 5), (3, 7), (5, 6), (2, 7), (4, 7)]


class Chladni(Scene):
    title = "Chladni Sand Patterns"

    def setup(self):
        p = self.params
        self.K = int(P(p, "grains", 9000, 2000, 14000, int))
        n = max(2, min(8, int(self.dur // 7)))
        start = int(self.rng.integers(0, 4))
        self.modes = [MODES[(start + i) % len(MODES)] for i in range(n)]
        self.sl = self.dur / n
        self.p = self.rng.uniform(-1, 1, (self.K, 2))
        self.cur = -1
        self.S = 880
        self.res = 360
        self.energy = 1.0
        self.gold = str(p.get("colors") or "gold") != "palette"

    def _f(self, x, y, n, m):
        pi = math.pi
        return np.cos(n * pi * x / 2) * np.cos(m * pi * y / 2) - np.cos(m * pi * x / 2) * np.cos(n * pi * y / 2)

    def step(self, t, dt):
        k = min(len(self.modes) - 1, int((t + dt) / self.sl))
        if k != self.cur:
            self.cur = k
            n, m = self.modes[k]
            self.sound(t + dt, "bell", 3 + (n + m) % 10, 0.55)
            self.sound(t + dt, "glass", 9 + (n * m) % 10, 0.35)
            self.p += self.rng.normal(0, 0.12, self.p.shape)
            self.p = np.clip(self.p, -1, 1)
        n, m = self.modes[k]
        f = np.abs(self._f(self.p[:, 0], self.p[:, 1], n, m))
        step = 0.028 * f * (dt * 60) ** 0.5
        ang = self.rng.uniform(0, TAU, self.K)
        self.p[:, 0] = np.clip(self.p[:, 0] + np.cos(ang) * step, -1, 1)
        self.p[:, 1] = np.clip(self.p[:, 1] + np.sin(ang) * step, -1, 1)
        self.energy = float(f.mean())
        if int((t + dt) * 8) != int(t * 8) and self.energy > 0.08:
            self.sound(t + dt, "tick", 14 + int(self.rng.integers(0, 6)), min(0.35, self.energy * 0.6))

    def draw(self, ctx, t):
        S, x0, y0 = self.S, 960 - self.S / 2, 545 - self.S / 2
        rounded_rect(ctx, x0 - 20, y0 - 20, S + 40, S + 40, 18)
        g = cairo.RadialGradient(960 - S * 0.2, 545 - S * 0.25, 50, 960, 545, S * 0.8)
        g.add_color_stop_rgb(0, 0.28, 0.29, 0.33)
        g.add_color_stop_rgb(1, 0.1, 0.1, 0.12)
        ctx.set_source(g)
        ctx.fill_preserve()
        ctx.set_source(metal_fill(ctx, x0, y0, x0 + S, y0 + S, (0.55, 0.57, 0.62)))
        ctx.set_line_width(5)
        ctx.stroke()
        res = self.res
        xi = np.clip(((self.p[:, 0] + 1) / 2 * (res - 1)).astype(int), 0, res - 1)
        yi = np.clip(((self.p[:, 1] + 1) / 2 * (res - 1)).astype(int), 0, res - 1)
        dens = np.bincount(yi * res + xi, minlength=res * res).reshape(res, res).astype(float)
        a = np.clip(dens * 1.2, 0, 1)
        base = np.array(GOLD if self.gold else self.pal.color(0))
        rgb = np.clip(base[None, None, :] * (0.7 + 0.3 * np.clip(dens / 3, 0, 1))[..., None] + (dens > 3)[..., None] * 0.25, 0, 1)
        paint_array(ctx, rgb, x0, y0, S, S, alpha=a, smooth=False)
        ctx.new_path()
        ctx.arc(960, 545, 16, 0, TAU)
        ctx.set_source_rgba(0.1, 0.1, 0.12, 1)
        ctx.fill()

    def hud(self):
        if self.cur < 0:
            return None
        n, m = self.modes[self.cur]
        return f"Mode {n}·{m}"


SCENES = {
    "ripple_pond": RipplePond,
    "lava_lamp": LavaLamp,
    "turing_patterns": TuringPatterns,
    "silk_flow": SilkFlow,
    "chladni": Chladni,
}
