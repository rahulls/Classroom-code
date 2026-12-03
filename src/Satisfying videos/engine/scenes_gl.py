"""Polished 3D scenes rendered on the GPU (gl3d.py): real reflections, soft shadows, glossy finishes.

Cutting & making: metal pipe cutting, soap cutting, a metal lathe.   3D: gold bar stacks.
Nature: crystal garden (gems and rainbow bismuth), blooming rosettes (succulent, dahlia, lotus),
rain on a pond at sunset, honeycomb filling with honey.
"""
import math

import cairo
import numpy as np

from common import DH, DW, TAU, clamp01, ease_in_out
from fx import sparkle
from gl3d import (METALS, Renderer, Rx, Ry, Rz, S, T, align_y, flat_normals, floor_mesh, geo_box, geo_cylinder, geo_disc,
                  geo_extrude, geo_hull, geo_lathe, geo_sphere, geo_tube, merge, mesh, orient_out, transform)
from scenes import P, Scene

MEL = [0, 2, 4, 7, 4, 2, 5, 9, 7, 4, 2, 4, 7, 9, 11, 9]


def sm(u):
    return ease_in_out(clamp01(u))


def eo(u):
    u = clamp01(u)
    return 1 - (1 - u) ** 3


def lighten(c, k):
    return tuple(x + (1 - x) * k for x in c)


def metal_kw(name, k=0):
    if name == "rainbow":
        return dict(color=(1, 1, 1), metal=1.0, rough=0.16, pattern=3, pp=(1.3, 0.7, 0.13 * k, 2.5))
    c, r = METALS[name]
    return dict(color=c, metal=1.0, rough=r, pattern=1, pp=(260, 0, 0, 0))


def metal_rgb(name):
    return (0.9, 0.7, 1.0) if name == "rainbow" else METALS[name][0]


class Particles:
    """Short-lived bits (sparks, metal chips, crumbs) that fly on a parabola; drawn in 2D on top."""

    def __init__(self, g=-9.8):
        self.items = []
        self.g = g

    def emit(self, t0, p, v, life, rgb, size, kind="spark", spin=0.0):
        self.items.append((t0, np.asarray(p, float), np.asarray(v, float), life, rgb, size, kind, spin))

    def draw(self, ctx, r, t, floor=-1e9):
        self.items = [it for it in self.items if t - it[0] < it[3]]
        live = [it for it in self.items if t >= it[0]]
        if not live:
            return
        pts = []
        for (t0, p, v, life, rgb, size, kind, spin) in live:
            for tau in (t - t0, max(0.0, t - t0 - 0.03)):
                q = p + v * tau
                q[1] += 0.5 * self.g * tau * tau
                pts.append(q)
        pts = np.array(pts)
        X, Y, Sc = r.to2d(pts)
        f = r.focal()
        ctx.save()
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        for i, (t0, p, v, life, rgb, size, kind, spin) in enumerate(live):
            if pts[2 * i, 1] < floor:
                continue
            a = 1 - (t - t0) / life
            x0, y0, x1, y1 = X[2 * i], Y[2 * i], X[2 * i + 1], Y[2 * i + 1]
            px = max(0.6, size * Sc[2 * i] * f)
            if kind == "spark":
                ctx.move_to(x1, y1)
                ctx.line_to(x0, y0)
                ctx.set_source_rgba(*rgb, 0.25 * a)
                ctx.set_line_width(px * 3.2)
                ctx.stroke_preserve()
                ctx.set_source_rgba(1, 0.97, 0.85, 0.95 * a)
                ctx.set_line_width(px)
                ctx.stroke()
            elif kind == "chip":
                ang = spin * (t - t0)
                ctx.new_path()
                for k in range(18):
                    u = k / 17
                    rr = px * (0.25 + 0.75 * u)
                    th = ang + u * 1.3 * TAU
                    ctx.line_to(x0 + rr * math.cos(th), y0 + rr * math.sin(th) * 0.7)
                ctx.set_source_rgba(*[c * 0.55 for c in rgb], min(1.0, 2 * a))
                ctx.set_line_width(max(1.0, px * 0.42))
                ctx.stroke_preserve()
                ctx.set_source_rgba(*lighten(rgb, 0.5), min(1.0, 2 * a))
                ctx.set_line_width(max(0.6, px * 0.16))
                ctx.stroke()
            else:
                ctx.arc(x0, y0, px, 0, TAU)
                ctx.set_source_rgba(*rgb, min(1.0, 3 * a))
                ctx.fill()
        ctx.restore()


class GLScene(Scene):
    def gl(self, glow=(0.08, 0.07, 0.06), at=(0.5, 0.45), r=0.55):
        self.r = Renderer()
        self.r.backdrop(self.pal, glow=glow, at=at, r=r)
        self.r.studio()
        self.r.exposure = 1.15
        self.fx = Particles()

    def floor(self, color=None, rough=0.6, at=(0.0, 0.0), r0=5.0, r1=12.0, y=0.0):
        if color is None:
            color = tuple(c * 0.8 for c in self.pal.bg[1]) if self.pal.light else (0.09, 0.09, 0.1)
        self.r.add(floor_mesh(), T(0, y, 0), color=color, rough=rough, pattern=5, pp=(at[0], at[1], r0, r1), cast=False)

    def glints(self, ctx, pts, t, size=26.0, rate=1.0, rgb=(1.0, 0.96, 0.82), sharp=14):
        if len(pts) == 0:
            return
        X, Y, Sc = self.r.to2d(np.asarray(pts, float))
        for i in range(len(X)):
            ph = (i * 0.618034) % 1.0
            a = max(0.0, math.sin(t * rate * 2.1 + ph * TAU * 3)) ** sharp
            if a > 0.03 and -50 < X[i] < DW + 50 and -50 < Y[i] < DH + 50:
                sparkle(ctx, X[i], Y[i], size * (0.6 + 0.7 * a), a, rgb, angle=0.25)

    def events(self, t, dt, t0, period, phase, start=0):
        """Cycle numbers k whose moment t0 + (k + phase) * period falls in (t, t + dt]."""
        a = (t - t0) / period - phase
        b = (t + dt - t0) / period - phase
        return list(range(max(start, math.floor(a) + 1), math.floor(b) + 1))


# =====================================================================================
# Metal pipe cutting: a polished pipe feeds into a spinning saw; every cut throws sparks and a
# shiny ring drops onto a conveyor. Every few pieces a new pipe (chrome, copper, gold, rainbow…).
# =====================================================================================

class PipeCutter(GLScene):
    title = "Metal Pipe Cutting"
    ORDER = ["chrome", "copper", "brass", "gold", "rainbow", "steel", "rose"]
    UF, UT, UD, UU0, UU1 = 0.22, 0.32, 0.62, 0.7, 0.92

    def setup(self):
        p = self.params
        self.cyc = P(p, "cut_s", 1.5, 0.9, 3.0)
        self.Ls = P(p, "piece", 0.42, 0.22, 0.8)
        self.per = int(P(p, "pieces_per_pipe", 9, 4, 30, int))
        first = str(p.get("metal") or self.rng.choice(["chrome", "copper", "brass", "gold", "rainbow"]))
        first = first if first in self.ORDER else "chrome"
        rest = [m for m in self.ORDER if m != first]
        self.rng.shuffle(rest)
        self.metals = [first] + rest
        self.R, self.Ri, self.Y, self.Rb = 0.34, 0.275, 1.05, 0.92
        self.belt_y = 0.5
        self.v = (2 * self.R + 0.3) / self.cyc
        self.t0 = 0.8
        self.gl(glow=(0.07, 0.065, 0.06))
        r = self.r
        r.light((0.45, -1.0, -0.55), (0.8, 0.6, 0.0), 5.5)
        r.floor_y, r.ao_k = 0.0, 0.35
        self.m_tube = mesh(geo_tube(self.R, self.Ri, 1.0, 72))
        n = 56
        st = TAU / n
        poly = []
        for k in range(n):
            a = k * st
            poly.append(((self.Rb - 0.08) * math.cos(a), (self.Rb - 0.08) * math.sin(a)))
            poly.append((self.Rb * math.cos(a + 0.8 * st), self.Rb * math.sin(a + 0.8 * st)))
        self.m_blade = mesh(geo_extrude(poly, 0.035))
        self.m_hub = mesh(geo_cylinder(0.24, 0.1, 48))
        self.m_bush = mesh(geo_tube(self.R + 0.13, self.R + 0.01, 0.22, 64))
        self.m_unit = mesh(geo_box(1, 1, 1))
        self.m_housing = mesh(geo_box(0.8, 0.62, 0.7, 0.1))
        self.m_bed = mesh(geo_box(7.0, 0.36, 1.3, 0.05))
        self.m_roller = mesh(geo_cylinder(0.11, 0.86, 40))
        self.m_belt = mesh(geo_box(9.4, 0.14, 1.25, 0.05))
        self.machine = tuple(0.45 * c + 0.55 * d for c, d in zip(self.pal.color(0), (0.16, 0.17, 0.19)))

    def _cycle(self, t):
        if t < self.t0:
            return -1, 0.0
        x = (t - self.t0) / self.cyc
        return int(x), x - int(x)

    def _blade_y(self, u):
        top = self.Y + self.R + self.Rb + 0.18
        touch = self.Y + self.R + self.Rb
        bot = self.Y - self.R - 0.07 + self.Rb
        if u < self.UF:
            return top
        if u < self.UT:
            return top + (touch - top) * sm((u - self.UF) / (self.UT - self.UF))
        if u < self.UD:
            return touch + (bot - touch) * (u - self.UT) / (self.UD - self.UT)
        if u < self.UU0:
            return bot
        return bot + (top - bot) * sm((u - self.UU0) / (self.UU1 - self.UU0))

    def _detached(self, t):
        if t < self.t0:
            return 0
        return max(0, math.floor((t - self.t0) / self.cyc - self.UD) + 1)

    def _piece(self, k, t):
        td = self.t0 + (k + self.UD) * self.cyc
        tau = t - td
        Tf = 0.42
        xs, xl = self.Ls / 2, self.R + 0.17
        ys, yl = self.Y, self.belt_y + self.Ls / 2
        if tau < Tf:
            f = tau / Tf
            x, y, ang = xs + (xl - xs) * sm(f), ys + (yl - ys) * f * f, -math.pi / 2 * sm(f)
        else:
            a = tau - Tf
            x, y, ang = xl + self.v * a, yl + 0.06 * abs(math.sin(min(a, 0.3) / 0.3 * math.pi)) * math.exp(-a * 5), -math.pi / 2
        return x, y, T(x, y, 0) @ Rz(ang) @ Rz(-math.pi / 2) @ S(1, self.Ls, 1)

    def step(self, t, dt):
        t1 = t + dt
        for k in self.events(t, dt, self.t0, self.cyc, self.UT):
            self.sound(t1, "bell", 5 + MEL[k % len(MEL)], 0.32, x=960)
            if k % self.per == 0 and k:
                self.sound(t1, "whoosh", 1, 0.35)
        for k in self.events(t, dt, self.t0, self.cyc, self.UD):
            self.sound(t1, "pluck", 9 + MEL[k % len(MEL)], 0.25, x=1000)
        for k in self.events(t, dt, self.t0 + 0.42, self.cyc, self.UD):
            self.sound(t1, "thud", 0, 0.3, x=1100)
            self.sound(t1, "marimba", 3 + MEL[(k + 3) % len(MEL)], 0.3, x=1100)
        k, u = self._cycle(t1)
        if k >= 0 and self.UT < u < self.UD:
            yc = self._blade_y(u) - self.Rb
            if abs(yc - self.Y) < self.R:
                zc = math.sqrt(self.R ** 2 - (yc - self.Y) ** 2)
                n = self.rng.poisson(110 * dt)
                for _ in range(n):
                    side = 1 if self.rng.random() < 0.7 else -1
                    v = (self.rng.uniform(0.6, 3.2), self.rng.uniform(-0.5, 2.4), side * self.rng.uniform(0.8, 3.0))
                    self.fx.emit(t1, (0.0, yc, side * zc), v, self.rng.uniform(0.3, 0.7), (1.0, 0.62, 0.22), 0.011)

    def draw(self, ctx, t):
        r = self.r
        sw = 0.7 * math.sin(0.09 * t)
        r.camera((1.2 + sw, 3.0, 7.4), (0.7, 1.2, 0.0), fov=34)
        self.floor(r0=6, r1=13, at=(0.8, 0))
        k, u = self._cycle(t)
        nd = self._detached(t)
        if t < self.t0:
            front = -4.0 * (1 - sm(t / self.t0))
        elif u < self.UD:
            front = self.Ls * sm(u / self.UF)
        else:
            front = 0.0
        # the uncut rod, one segment per pipe
        g0 = nd // self.per
        for g in range(g0, g0 + 4):
            j0, j1 = max(nd, g * self.per), (g + 1) * self.per
            xr = front - (j0 - nd) * self.Ls - (0.012 if j0 != nd else 0.0)
            xl = max(-11.0, front - (j1 - nd) * self.Ls + 0.012)
            if xr - xl <= 0.01 or xr < -11:
                continue
            kw = metal_kw(self.metals[g % len(self.metals)], g)
            r.add(self.m_tube, T((xl + xr) / 2, self.Y, 0) @ Rz(-math.pi / 2) @ S(1, xr - xl, 1), **kw)
        # falling and conveyed pieces
        for j in range(nd - 1, max(-1, nd - 14), -1):
            x, y, M = self._piece(j, t)
            if x > 10:
                break
            kw = metal_kw(self.metals[(j // self.per) % len(self.metals)], j)
            r.add(self.m_tube, M, **kw)
        # saw, arm, motor
        by = self._blade_y(u if k >= 0 else 0.0)
        spin = -16.0 * t
        r.add(self.m_blade, T(0, by, 0) @ Ry(math.pi / 2) @ Rz(spin), color=(0.86, 0.87, 0.9), metal=1.0, rough=0.2)
        r.add(self.m_hub, T(0, by, 0) @ Rz(math.pi / 2), color=(0.95, 0.8, 0.45), metal=1.0, rough=0.18)
        r.add(self.m_unit, T(0, by, -0.85) @ S(0.14, 0.2, 1.5), color=(0.2, 0.21, 0.23), metal=0.6, rough=0.35)
        r.add(self.m_housing, T(0, by, -1.75), color=self.machine, rough=0.32)
        # pipe support
        r.add(self.m_bush, T(-0.32, self.Y, 0) @ Rz(math.pi / 2), color=(0.9, 0.9, 0.92), metal=1.0, rough=0.15)
        r.add(self.m_bed, T(-3.9, 0.18, 0), color=lighten(self.machine, -0.0), rough=0.4)
        for i in range(5):
            x = -1.0 - i * 1.25
            r.add(self.m_roller, T(x, self.Y - self.R - 0.11, 0) @ Rx(math.pi / 2), color=(0.85, 0.86, 0.88), metal=1.0, rough=0.2)
            for z in (-0.5, 0.5):
                h = self.Y - self.R - 0.11 - 0.36
                r.add(self.m_unit, T(x, 0.36 + h / 2, z) @ S(0.09, h, 0.09), color=(0.3, 0.31, 0.33), metal=0.7, rough=0.3)
        # conveyor
        r.add(self.m_belt, T(4.55, self.belt_y - 0.07, 0), color=(0.07, 0.07, 0.08), rough=0.8)
        for z in (-0.68, 0.68):
            r.add(self.m_unit, T(4.55, self.belt_y + 0.01, z) @ S(9.4, 0.1, 0.06), color=(0.85, 0.86, 0.88), metal=1.0, rough=0.2)
        off = (self.v * t) % 0.6
        for i in range(16):
            x = -0.1 + off + i * 0.6
            if x < 9.2:
                r.add(self.m_unit, T(x, self.belt_y + 0.004, 0) @ S(0.05, 0.012, 1.15), color=(0.16, 0.16, 0.18), rough=0.7, cast=False)
        r.draw(ctx)
        self.fx.draw(ctx, r, t, floor=0.0)
        pts = []
        for j in range(nd - 1, max(-1, nd - 10), -1):
            x, y, _ = self._piece(j, t)
            pts.append((x + 0.18, y + self.Ls / 2, 0.22))
        self.glints(ctx, pts, t, size=22, rate=1.3)

    def hud(self):
        return None


# =====================================================================================
# Soap cutting: a sharp knife slices a layered / marbled soap block; every slice tips over onto
# the belt showing the pattern inside. A new block (new colours, new pattern) every so often.
# =====================================================================================

class SoapCutting(GLScene):
    title = "Soap Cutting"
    MODES = ["layers", "marble", "cubes"]
    UF, UC, UD, UU0, UU1 = 0.22, 0.32, 0.6, 0.66, 0.9

    def setup(self):
        p = self.params
        self.cyc = P(p, "cut_s", 1.15, 0.7, 2.5)
        self.Lb, self.Hb, self.Db = 2.4, 1.1, 1.2
        n = int(round(self.Lb / P(p, "slice", 0.2, 0.12, 0.4)))
        self.n = max(6, n)
        self.th = self.Lb / self.n
        m0 = str(p.get("pattern") or self.MODES[int(self.rng.integers(0, 3))])
        i0 = self.MODES.index(m0) if m0 in self.MODES else 0
        self.modes = [self.MODES[(i0 + i) % 3] for i in range(8)]
        self.y0 = 0.3
        self.v = (self.Hb + 0.14) / self.cyc
        self.t0 = 0.5
        self.gl(glow=(0.07, 0.06, 0.07))
        self.r.light((0.5, -1.0, -0.6), (0.6, 0.6, 0.0), 5.0)
        self.r.floor_y, self.r.ao_k = self.y0, 0.25
        self.m_slice = mesh(geo_box(self.th, self.Hb, self.Db, 0.012, 3))
        self.blocks = {}
        self.m_unit = mesh(geo_box(1, 1, 1))
        self.m_blade = mesh(geo_box(0.018, 0.95, 1.9, 0.006, 2))
        self.m_handle = mesh(geo_box(0.13, 0.17, 0.75, 0.06))
        self.m_board = mesh(geo_box(6.4, 0.16, 2.2, 0.05))
        self.m_belt = mesh(geo_box(9.6, 0.12, 1.7, 0.05))
        cols = list(self.pal.colors)
        self.sets = []
        for b in range(8):
            c = [cols[(b * 3 + i) % len(cols)] for i in range(5)]
            self.sets.append([lighten(x, 0.22) for x in c])

    def _block_mesh(self, L):
        key = round(L, 4)
        if key not in self.blocks:
            self.blocks[key] = mesh(geo_box(L, self.Hb, self.Db, 0.05, 4))
        return self.blocks[key]

    def _kw(self, b, off):
        mode = self.modes[b % len(self.modes)]
        sc = {"layers": 4.4, "marble": 3.0, "cubes": 4.0}[mode]
        return dict(color=(1, 1, 1), rough=0.42, pattern=2, pp=(off[0], off[1], off[2], 0), pq=(sc, self.MODES.index(mode), 0, 0), cols=self.sets[b % len(self.sets)])

    def _cycle(self, t):
        if t < self.t0:
            return -1, 0.0
        x = (t - self.t0) / self.cyc
        return int(x), x - int(x)

    def _knife(self, u):
        top, touch, bot = self.y0 + self.Hb + 0.3, self.y0 + self.Hb, self.y0 + 0.005
        if u < self.UF:
            return top
        if u < self.UC:
            return top + (touch - top) * sm((u - self.UF) / (self.UC - self.UF))
        if u < self.UD:
            return touch + (bot - touch) * sm((u - self.UC) / (self.UD - self.UC))
        if u < self.UU0:
            return bot
        return bot + (top - bot) * sm((u - self.UU0) / (self.UU1 - self.UU0))

    def _slice(self, k, t):
        td = self.t0 + (k + self.UD) * self.cyc
        tau = t - td
        Tf = 0.36
        if tau < Tf:
            th, dx = math.pi / 2 * (tau / Tf) ** 2, 0.0
        else:
            a = tau - Tf
            th = math.pi / 2 - 0.05 * math.sin(min(a, 0.25) / 0.25 * math.pi) * math.exp(-a * 4)
            dx = self.v * a
        M = T(self.th + dx, self.y0, 0) @ Rz(-th) @ T(-self.th / 2, self.Hb / 2, 0)
        return M, dx

    def step(self, t, dt):
        t1 = t + dt
        for k in self.events(t, dt, self.t0, self.cyc, self.UC):
            self.sound(t1, "tick", 8, 0.22, x=960)
        for k in self.events(t, dt, self.t0, self.cyc, self.UD):
            self.sound(t1, "pluck", 6 + MEL[k % len(MEL)], 0.28, x=980)
            for _ in range(7):
                c = self.sets[(k // self.n) % len(self.sets)][int(self.rng.integers(0, 5))]
                self.fx.emit(t1, (self.rng.uniform(-0.02, 0.05), self.y0 + self.rng.uniform(0.1, 0.9), self.rng.uniform(-0.55, 0.55)),
                             (self.rng.uniform(0.1, 0.8), self.rng.uniform(0.2, 1.2), self.rng.uniform(-0.3, 0.6)), 0.6, c, 0.012, "crumb")
        for k in self.events(t, dt, self.t0 + 0.36, self.cyc, self.UD):
            self.sound(t1, "thud", 0, 0.28, x=1200)
            self.sound(t1, "marimba", 2 + MEL[(k + 5) % len(MEL)], 0.3, x=1200)
            if (k + 1) % self.n == 0:
                self.sound(t1 + 0.1, "bell", 9, 0.3)
        k, u = self._cycle(t1)
        if k >= 0 and k % self.n == 0 and abs(u - 0.02) < dt / self.cyc and k:
            self.sound(t1, "whoosh", 1, 0.35)

    def draw(self, ctx, t):
        r = self.r
        sw = 0.6 * math.sin(0.08 * t)
        r.camera((0.4 + sw, 3.3, 5.9), (1.1, 0.75, 0.0), fov=34)
        self.floor(y=0.0, r0=6, r1=13, at=(1, 0))
        r.add(self.m_board, T(-3.2, self.y0 - 0.08, 0), color=(0.74, 0.55, 0.38), rough=0.6)
        r.add(self.m_belt, T(4.8, self.y0 - 0.06, 0), color=(0.92, 0.92, 0.94), rough=0.5)
        r.add(self.m_unit, T(4.8, self.y0 - 0.25, 0) @ S(9.6, 0.25, 1.5), color=(0.22, 0.23, 0.26), metal=0.6, rough=0.35)
        k, u = self._cycle(t)
        # the block
        if k < 0:
            b, s, front = 0, 0, -6.0 * (1 - sm(t / self.t0))
            pre = True
        else:
            b, s = k // self.n, k % self.n
            pre = u < self.UD
            if s == 0 and u < self.UF:
                front = -(self.Lb + 4.0) * (1 - sm(u / self.UF)) + self.th * sm(u / self.UF)
            else:
                front = self.th * sm(u / self.UF) if pre else 0.0
        cut = s + (0 if pre else 1)
        L = self.Lb - cut * self.th
        if L > 1e-3:
            r.add(self._block_mesh(L), T(front - L / 2, self.y0 + self.Hb / 2, 0), **self._kw(b, (-L / 2 - cut * self.th, self.Hb / 2, 0)))
        # slices on the belt
        nd = 0 if k < 0 else k + (0 if pre else 1)
        for j in range(nd - 1, max(-1, nd - 10), -1):
            M, dx = self._slice(j, t)
            if dx > 9:
                break
            bj, sj = j // self.n, j % self.n
            r.add(self.m_slice, M, **self._kw(bj, (-(sj + 0.5) * self.th, self.Hb / 2, 0)))
        # the knife
        ky = self._knife(u if k >= 0 else 0.0)
        r.add(self.m_blade, T(0, ky + 0.475, 0), color=(0.88, 0.89, 0.92), metal=1.0, rough=0.1)
        r.add(self.m_unit, T(0, ky + 0.96, 0) @ S(0.03, 0.04, 1.9), color=(0.7, 0.71, 0.74), metal=1.0, rough=0.25)
        r.add(self.m_handle, T(0, ky + 0.8, -1.3), color=(0.16, 0.1, 0.07), rough=0.45)
        r.draw(ctx)
        self.fx.draw(ctx, r, t, floor=self.y0)

    def hud(self):
        return None


# =====================================================================================
# Metal lathe: a rough bar spins in the chuck; the tool takes pass after pass, curls of metal fly,
# and a shiny shape (vase, chess piece, spindle, beads…) appears. Then the next bar.
# =====================================================================================

class Lathe(GLScene):
    title = "Metal Lathe"
    DESIGNS = {
        "vase": [(0, 0.55), (0.06, 0.55), (0.12, 0.42), (0.32, 0.9), (0.5, 0.97), (0.7, 0.68), (0.84, 0.38), (0.92, 0.42), (0.97, 0.6), (1, 0.6)],
        "chess piece": [(0, 0.34), (0.05, 0.34), (0.12, 0.66), (0.2, 0.72), (0.26, 0.62), (0.3, 0.36), (0.44, 0.27), (0.56, 0.3), (0.6, 0.56), (0.64, 0.56), (0.68, 0.38), (0.8, 0.44), (0.9, 0.8), (0.96, 0.82), (1, 0.62)],
        "spindle": [(0, 0.5), (0.08, 0.86), (0.18, 0.86), (0.24, 0.48), (0.42, 0.34), (0.5, 0.62), (0.58, 0.34), (0.76, 0.3), (0.84, 0.72), (0.94, 0.72), (1, 0.5)],
        "goblet": [(0, 0.95), (0.07, 0.95), (0.12, 0.4), (0.22, 0.26), (0.5, 0.24), (0.56, 0.42), (0.62, 0.3), (0.7, 0.5), (0.86, 0.9), (0.96, 0.96), (1, 0.7)],
    }
    ORDER = ["brass", "steel", "copper", "gold", "chrome"]

    def setup(self):
        p = self.params
        self.R0, self.Yc = 0.48, 1.25
        self.x0, self.x1 = -1.55, 1.6
        self.xs = np.linspace(self.x0, self.x1, 220)
        k = max(1, int(round(self.dur / 24)))
        self.stages = int(P(p, "pieces", k, 1, 6, int))
        self.Ts = self.dur / self.stages
        names = list(self.DESIGNS) + ["beads"]
        first = str(p.get("design") or names[int(self.rng.integers(0, len(names)))])
        i0 = names.index(first) if first in names else 0
        self.designs = [names[(i0 + i) % len(names)] for i in range(self.stages)]
        m0 = str(p.get("metal") or self.ORDER[int(self.rng.integers(0, len(self.ORDER)))])
        j0 = self.ORDER.index(m0) if m0 in self.ORDER else 0
        self.metals = [self.ORDER[(j0 + i) % len(self.ORDER)] for i in range(self.stages)]
        self.npass = 4
        self.cut0, self.cut1 = 1.0, self.Ts - 3.0
        self.Tr = 0.45
        self.Tp = (self.cut1 - self.cut0) / self.npass - self.Tr
        self.xr, self.xl = self.x1 + 0.1, self.x0 + 0.16
        self.stage = -1
        self.gl(glow=(0.07, 0.07, 0.08))
        r = self.r
        r.light((0.35, -1.0, -0.5), (0, 0.8, 0), 5.0)
        r.floor_y, r.ao_k = 0.0, 0.3
        self.m_unit = mesh(geo_box(1, 1, 1))
        self.m_chuck = mesh(geo_cylinder(0.8, 0.5, 64))
        self.m_jaw = mesh(geo_box(0.38, 0.16, 0.22, 0.03))
        self.m_head = mesh(geo_box(2.3, 1.9, 1.6, 0.12))
        self.m_tail = mesh(geo_box(1.3, 1.2, 1.0, 0.1))
        self.m_bed = mesh(geo_box(9.0, 0.38, 1.5, 0.06))
        self.m_quill = mesh(geo_cylinder(0.2, 0.5, 40))
        self.m_cone = mesh(geo_lathe([0.002, 0.15, 0.15], [0.0, 0.2, 0.3], 40))
        self.m_insert = mesh(geo_box(0.15, 0.15, 0.05, 0.01))
        self.m_holder = mesh(geo_box(0.16, 1.2, 0.22, 0.02))
        self.m_work = None
        self.paint = (0.2, 0.33, 0.36) if self.pal.name not in ("sunset", "candy") else (0.32, 0.22, 0.3)
        self.last_tick = None

    def _target(self, name):
        u = (self.xs - self.xl) / (self.x1 - 0.06 - self.xl)
        if name == "beads":
            prof = 0.6 + 0.3 * np.cos(TAU * 5 * np.clip(u, 0, 1))
        else:
            from scipy.interpolate import PchipInterpolator
            pts = np.array(self.DESIGNS[name])
            prof = PchipInterpolator(pts[:, 0], pts[:, 1])(np.clip(u, 0, 1))
        rt = self.R0 * np.clip(prof, 0.22, 1.0)
        rt[u < 0] = self.R0
        return np.minimum(rt, self.R0)

    def _paths(self, name):
        rt = self._target(name)
        lo = rt.min()
        out = []
        for j in range(self.npass - 1):
            out.append(np.maximum(rt, self.R0 - (j + 1) * (self.R0 - lo) / self.npass * 1.1))
        out.append(rt)
        return out

    def _tool(self, lt):
        """(pass, x, cutting?) at stage time lt."""
        if lt < self.cut0 or lt >= self.cut1:
            return -1, self.xr + 0.5, False
        w = lt - self.cut0
        j = min(self.npass - 1, int(w / (self.Tp + self.Tr)))
        w -= j * (self.Tp + self.Tr)
        if w < self.Tp:
            return j, self.xr - (self.xr - self.xl) * w / self.Tp, True
        return j, self.xl + (self.xr - self.xl) * sm((w - self.Tp) / self.Tr), False

    def step(self, t, dt):
        t1 = t + dt
        st = min(self.stages - 1, int(t1 / self.Ts))
        lt = t1 - st * self.Ts
        if st != self.stage:
            self.stage = st
            self.rcur = np.full(len(self.xs), self.R0)
            self.paths = self._paths(self.designs[st])
            self.prev_x = None
            if t > 0:
                self.sound(t1, "whoosh", 1, 0.3)
        j, x, cutting = self._tool(lt)
        if cutting:
            if self.prev_x is not None and self.prev_x >= x:
                m = (self.xs >= x) & (self.xs <= self.prev_x + 1e-9)
                before = self.rcur[m].copy()
                self.rcur[m] = np.minimum(self.rcur[m], self.paths[j][m])
                depth = float((before - self.rcur[m]).max()) if m.any() else 0.0
                seg = int((self.xr - x) / ((self.xr - self.xl) / 22))
                if depth > 0.002 and seg != self.last_tick:
                    self.last_tick = seg
                    ri = float(np.interp(x, self.xs, self.rcur))
                    sx, _, _ = self.r.to2d([(x, self.Yc, 0)])
                    self.sound(t1, "pluck", 4 + int(10 * (1 - ri / self.R0)), 0.22, x=float(sx[0]))
                if depth > 0.002:
                    ri = float(np.interp(x, self.xs, self.rcur))
                    for _ in range(self.rng.poisson(34 * dt)):
                        self.fx.emit(t1, (x, self.Yc + ri + 0.02, 0.02), (self.rng.uniform(0.4, 1.8), self.rng.uniform(0.9, 2.4), self.rng.uniform(-0.3, 1.4)),
                                     0.9, metal_rgb(self.metals[st]), 0.075, "chip", self.rng.uniform(-14, 14))
            self.prev_x = x
        else:
            if self.prev_x is not None and j >= 0:
                self.sound(t1, "bell", 7 + j, 0.32)
            self.prev_x = None
        for i in range(4):
            te = st * self.Ts + self.cut1 + 0.4 + i * 0.22
            if t < te <= t1:
                self.sound(te, "glass", 9 + [0, 2, 4, 7][i], 0.3)

    def draw(self, ctx, t):
        r = self.r
        st = min(self.stages - 1, int(t / self.Ts))
        lt = t - st * self.Ts
        sw = 0.5 * math.sin(0.07 * t)
        r.camera((0.4 + sw, self.Yc + 1.35, 5.5), (0.1, self.Yc - 0.2, 0.0), fov=33)
        self.floor(r0=6, r1=13)
        if self.stage < 0:
            self.step(t - 1e-3, 1e-3)
        name = self.metals[st]
        rc = self.rcur
        machined = np.clip((self.R0 - rc) / 0.01, 0, 1)
        side = geo_lathe(rc, self.xs, 96, uvx=self.xs, uvy=machined)
        caps = [geo_disc(0, self.R0, self.x0, False, 96), geo_disc(0, float(rc[-1]), self.x1, True, 96)]
        capuv = [(c[0], c[1], np.column_stack([c[0][:, 1], np.full(len(c[0]), 1.0 if i else 0.0)])) for i, c in enumerate(caps)]
        geo = merge([side] + capuv)
        if self.m_work is None:
            self.m_work = mesh(geo)
        else:
            self.m_work.set(geo)
        spin = 9.0 * t
        a = min(sm(lt / 0.6), sm((self.Ts - lt) / 0.5)) if self.stages > 1 or lt < 0.6 else 1.0
        c, rough = (METALS[name] if name in METALS else METALS["steel"])
        r.add(self.m_work, T(0, self.Yc, 0) @ Rx(spin) @ Rz(-math.pi / 2), color=c, metal=1.0, rough=rough * 0.8, pattern=4, pp=(160, 0, 0, 0), alpha=a)
        # chuck + jaws
        r.add(self.m_chuck, T(self.x0 - 0.28, self.Yc, 0) @ Rx(spin) @ Rz(-math.pi / 2), color=(0.78, 0.79, 0.82), metal=1.0, rough=0.28, pattern=1, pp=(120, 0, 0, 0))
        for i in range(3):
            ang = spin + i * TAU / 3
            r.add(self.m_jaw, T(self.x0 + 0.1, self.Yc, 0) @ Rx(ang) @ T(0, self.R0 + 0.08, 0), color=(0.6, 0.61, 0.64), metal=1.0, rough=0.3)
        r.add(self.m_head, T(self.x0 - 1.7, self.Yc - 0.15, 0), color=self.paint, rough=0.35)
        r.add(self.m_bed, T(0, self.Yc - 1.2, 0), color=lighten(self.paint, -0.0), rough=0.4)
        for z in (-0.45, 0.45):
            r.add(self.m_unit, T(0.3, self.Yc - 0.98, z) @ S(8.0, 0.08, 0.16), color=(0.85, 0.86, 0.88), metal=1.0, rough=0.18)
        r.add(self.m_tail, T(self.x1 + 1.25, self.Yc - 0.3, 0), color=self.paint, rough=0.35)
        r.add(self.m_quill, T(self.x1 + 0.52, self.Yc, 0) @ Rz(-math.pi / 2), color=(0.85, 0.86, 0.88), metal=1.0, rough=0.15)
        r.add(self.m_cone, T(self.x1 - 0.02, self.Yc, 0) @ Rz(-math.pi / 2), color=(0.9, 0.9, 0.92), metal=1.0, rough=0.12)
        # tool
        j, x, cutting = self._tool(lt)
        if lt < self.cut0 or lt >= self.cut1:
            tip = self.R0 + 0.45
        elif cutting:
            tip = float(np.interp(x, self.xs, self.paths[j])) + 0.005
        else:
            tip = self.R0 + 0.22
        ty = self.Yc + tip
        r.add(self.m_insert, T(x, ty + 0.105, 0) @ Rz(math.pi / 4), color=(0.98, 0.78, 0.32), metal=1.0, rough=0.28)
        r.add(self.m_holder, T(x + 0.04, ty + 0.78, 0), color=(0.25, 0.26, 0.28), metal=0.8, rough=0.3)
        r.add(self.m_unit, T(x + 0.04, ty + 1.5, 0) @ S(0.55, 0.36, 0.5), color=lighten(self.paint, 0.1), rough=0.35)
        r.draw(ctx)
        self.fx.draw(ctx, r, t, floor=0.0)
        if self.cut1 < lt < self.Ts - 0.4:
            u = (lt - self.cut1) / 2.2
            xs = self.x0 + 0.3 + (self.x1 - self.x0 - 0.4) * clamp01(u)
            ri = float(np.interp(xs, self.xs, rc))
            X, Y, _ = r.to2d([(xs, self.Yc + ri * 0.75, ri * 0.6)])
            if u < 1:
                sparkle(ctx, X[0], Y[0], 46, 1.0 - 0.6 * u, (1, 0.97, 0.88), angle=0.3)

    def hud(self):
        st = max(0, self.stage)
        return f"Turning a {self.metals[st]} {self.designs[st]}"


# =====================================================================================
# Gold bar stack: polished ingots fly in and land with a clink into a pyramid, a cross-stacked
# tower, or columns of coins. Glints sparkle across the gold.
# =====================================================================================

class GoldStack(GLScene):
    title = "Gold Bar Stack"
    KINDS = ["pyramid", "tower", "coins"]

    def setup(self):
        p = self.params
        k = max(1, int(round(self.dur / 22)))
        self.stages = int(P(p, "stacks", k, 1, 5, int))
        self.Ts = self.dur / self.stages
        k0 = str(p.get("stack") or "pyramid")
        i0 = self.KINDS.index(k0) if k0 in self.KINDS else 0
        self.kinds = [self.KINDS[(i0 + i) % 3] for i in range(self.stages)]
        m0 = str(p.get("metal") or "gold")
        others = ["silver", "rose", "gold"] if m0 == "gold" else ["gold", "silver", "rose"]
        self.metals = [m0 if m0 in METALS else "gold"] + [others[i % 3] for i in range(self.stages - 1)]
        self.gl(glow=(0.12, 0.09, 0.04), at=(0.5, 0.5), r=0.6)
        r = self.r
        r.light((0.5, -1.0, -0.35), (0, 0.6, 0), 4.5, power=2.8)
        r.studio(top=(0.32, 0.31, 0.33), horizon=(0.42, 0.4, 0.38), ground=(0.1, 0.08, 0.08), boxes=3.4)
        r.exposure = 1.3
        r.floor_y, r.ao_k = 0.0, 0.3
        bot = [(-0.24, -0.5), (0.24, -0.5), (0.24, 0.5), (-0.24, 0.5)]
        top = [(-0.19, -0.43), (0.19, -0.43), (0.19, 0.43), (-0.19, 0.43)]
        self.m_bar = mesh(geo_hull(top, bot, 0.2, 0.0))
        self.m_stamp = mesh(geo_box(0.26, 0.012, 0.5, 0.004, 2))
        self.m_coin = mesh(geo_lathe([0.0, 0.3, 0.3, 0.27, 0.25, 0.0], [0.0, 0.0, 0.075, 0.08, 0.07, 0.07], 64))
        self.plans = [self._plan(kd) for kd in self.kinds]
        self.velvet = (0.05, 0.07, 0.17) if self.pal.name in ("ocean", "neon", "rainbow") else (0.2, 0.04, 0.07)

    def _plan(self, kind):
        out = []  # (x, y, z, yaw, layer, coin?)
        if kind == "pyramid":
            base = 6
            for L in range(base):
                n = base - L
                for row in (-0.52, 0.52):
                    for i in range(n):
                        out.append((0.5 * (i - (n - 1) / 2), 0.2 * L, row, 0.0, L, False))
        elif kind == "tower":
            for L in range(8):
                for i in (-1, 0, 1):
                    out.append((0.5 * i, 0.2 * L, 0.0, 0.0, L, False) if L % 2 == 0 else (0.0, 0.2 * L, 0.5 * i, math.pi / 2, L, False))
        else:
            hs = [3, 5, 7, 9, 11, 9, 7, 5, 3]
            cells = [(gx, gz) for gz in (-0.7, 0.0, 0.7) for gx in (-0.7, 0.0, 0.7)]
            order = []
            for lvl in range(max(hs)):
                for ci, hgt in enumerate(hs):
                    if lvl < hgt:
                        order.append((ci, lvl))
            for ci, lvl in order:
                gx, gz = cells[ci]
                out.append((gx, 0.075 * lvl, gz, 0.0, lvl, True))
        return out

    def _times(self, n):
        span = self.Ts - 4.2
        return [0.6 + span * i / max(1, n - 1) for i in range(n)]

    def _pose(self, item, tl, i):
        x, y, z, yaw, L, coin = item
        fl = 0.55 if coin else 0.75
        tau = tl / fl
        rng = np.random.default_rng(i * 7 + 3)
        ox, oz = rng.uniform(-2.0, 2.0), rng.uniform(-2.0, 0.5)
        if tau < 1:
            yy = y + 3.6 * (1 - tau * tau)
            xx, zz = x + ox * (1 - tau) ** 1.5, z + oz * (1 - tau) ** 1.5
            return T(xx, yy, zz) @ Ry(yaw + 2.2 * (1 - tau) ** 2) @ Rx(0.35 * (1 - tau) ** 2)
        a = tl - fl
        return T(x, y + 0.025 * abs(math.sin(min(a, 0.16) / 0.16 * math.pi)) * math.exp(-a * 8), z) @ Ry(yaw)

    def step(self, t, dt):
        t1 = t + dt
        st = min(self.stages - 1, int(t1 / self.Ts))
        base = st * self.Ts
        plan = self.plans[st]
        times = self._times(len(plan))
        for i, (it, ts) in enumerate(zip(plan, times)):
            te = base + ts + (0.55 if it[5] else 0.75)
            if t < te <= t1:
                if it[5]:
                    self.sound(te, "tick", 10, 0.22)
                    self.sound(te, "glass", 5 + (it[4] % 8), 0.22)
                else:
                    self.sound(te, "glass", 3 + MEL[i % len(MEL)] % 9 + it[4], 0.34)
                    self.sound(te, "tick", 6, 0.15)
        te = base + times[-1] + 1.0
        if t < te <= t1:
            for q, idx in enumerate((7, 9, 11, 14)):
                self.sound(te + q * 0.12, "bell", idx, 0.3)

    def draw(self, ctx, t):
        r = self.r
        a = 0.16 * t + 0.6
        r.camera((5.0 * math.sin(a), 2.7, 5.0 * math.cos(a)), (0, 0.55, 0), fov=32)
        self.floor(color=self.velvet, rough=0.92, r0=4.5, r1=11)
        st = min(self.stages - 1, int(t / self.Ts))
        tops = []
        for s in (st - 1, st):
            if s < 0:
                continue
            tl0 = t - s * self.Ts
            fade = 1.0 if s == st else 1 - sm(tl0 - self.Ts)
            if s != st and fade <= 0.01:
                continue
            plan, times = self.plans[s], self._times(len(self.plans[s]))
            metal = self.metals[s]
            c, rough = METALS[metal]
            for i, (it, ts) in enumerate(zip(plan, times)):
                tl = (t - s * self.Ts) - ts
                if tl < 0:
                    continue
                M = self._pose(it, tl, i)
                if it[5]:
                    r.add(self.m_coin, M, color=c, metal=1.0, rough=rough, alpha=fade)
                else:
                    r.add(self.m_bar, M, color=c, metal=1.0, rough=rough * 0.8, alpha=fade)
                    r.add(self.m_stamp, M @ T(0, 0.204, 0), color=c, metal=1.0, rough=0.32, alpha=fade, cast=False)
                if s == st and tl > 0.8:
                    tops.append(M[:3, 3] + np.array([0.12, 0.2 if not it[5] else 0.08, 0.3 if not it[5] else 0.1]))
        r.draw(ctx)
        self.glints(ctx, tops, t, size=30, rate=0.9)

    def hud(self):
        return None


# =====================================================================================
# Crystal garden: gem crystals (amethyst, citrine, quartz) grow out of a rock one by one; or rainbow
# bismuth grows as stepped "hopper" crystals, staircase by staircase, with smaller ones on top.
# =====================================================================================

class CrystalGarden(GLScene):
    title = "Crystal Garden"
    GEMS = {"amethyst": ((0.5, 0.2, 0.82), (0.86, 0.68, 1.0)), "citrine": ((1.0, 0.62, 0.12), (1.0, 0.86, 0.5)),
            "quartz": ((0.86, 0.9, 1.0), (1.0, 0.82, 0.9)), "emerald": ((0.1, 0.72, 0.42), (0.5, 0.95, 0.7))}
    KINDS = ["amethyst", "bismuth", "citrine", "quartz", "emerald"]

    def setup(self):
        p = self.params
        k = max(1, int(round(self.dur / 30)))
        self.stages = int(P(p, "clusters", k, 1, 4, int))
        self.Ts = self.dur / self.stages
        k0 = str(p.get("kind") or self.rng.choice(["amethyst", "bismuth", "citrine"]))
        i0 = self.KINDS.index(k0) if k0 in self.KINDS else 0
        self.kinds = [self.KINDS[(i0 + i) % len(self.KINDS)] for i in range(self.stages)]
        self.count = int(P(p, "count", 60, 20, 110, int))
        self.gl(glow=(0.08, 0.06, 0.1), at=(0.5, 0.42), r=0.5)
        r = self.r
        r.light((0.4, -1.0, -0.45), (0, 0.6, 0), 4.0, power=2.6)
        r.floor_y, r.ao_k = 0.0, 0.25
        g = geo_sphere(1.0, 26)
        pts = g[0]
        d = 1 + 0.13 * np.sin(pts[:, 0] * 4.1 + 1.3) * np.sin(pts[:, 2] * 3.7 + 0.4) + 0.08 * np.sin(pts[:, 1] * 6.0 + pts[:, 0] * 2.0)
        rock = (pts * d[:, None] * np.array([1.3, 0.55, 1.3]), g[1], g[2])
        self.m_rock = mesh(orient_out(flat_normals(rock)))
        self.m_gem = mesh(geo_lathe([0.0, 1.0, 1.0, 0.0], [0.0, 0.0, 0.78, 1.0], 6, flat=True))
        self.m_unit = mesh(geo_box(1, 1, 1))
        self.m_slab = mesh(geo_box(3.4, 0.22, 3.4, 0.08))
        self.plans = [self._bismuth(s) if kd == "bismuth" else self._gems(s, kd) for s, kd in enumerate(self.kinds)]

    def _gems(self, s, kind):
        rng = np.random.default_rng(1000 + s)
        lo, hi = self.GEMS[kind]
        out = []
        span = self.Ts - 4.5
        for i in range(self.count):
            while True:
                d = rng.normal(size=3)
                d[1] = abs(d[1]) + 0.35
                d /= np.linalg.norm(d)
                if d[1] > 0.3:
                    break
            base = np.array([d[0] * 1.2, d[1] * 0.5 - 0.06, d[2] * 1.2]) * 0.92
            dirn = np.array([d[0] * 1.1, d[1] * 1.7 + 0.35, d[2] * 1.1])
            dirn /= np.linalg.norm(dirn)
            L = (0.45 + 1.25 * rng.random() ** 1.6) * (0.75 + 0.5 * d[1])
            rad = 0.04 + L * 0.12
            col = tuple(lo[k] + (hi[k] - lo[k]) * rng.random() for k in range(3))
            out.append((base, dirn, L, rad, col, float(rng.uniform(0, TAU))))
        out.sort(key=lambda c: -c[2])
        times = [0.6 + span * (i / len(out)) ** 1.1 for i in range(len(out))]
        return [("gem",) + c + (tt,) for c, tt in zip(out, times)]

    def _bismuth(self, s):
        rng = np.random.default_rng(2000 + s)
        hoppers = []

        def grow(c, size, yaw, depth):
            hoppers.append((np.array(c, float), size, yaw))
            if depth == 0:
                return
            m = int(rng.integers(2, 4))
            for _ in range(m):
                cx, cz = rng.choice([-1, 1]) * size * 0.35, rng.choice([-1, 1]) * size * 0.35
                ca, sa = math.cos(yaw), math.sin(yaw)
                off = np.array([cx * ca + cz * sa, size * 0.55 * 0.85, -cx * sa + cz * ca])
                grow(c + off, size * float(rng.uniform(0.42, 0.55)), yaw + float(rng.uniform(-0.8, 0.8)), depth - 1)

        grow((0, 0.11, 0), 1.5, 0.3, 2)
        for i in range(4):
            a = i * TAU / 4 + 0.7
            grow((1.25 * math.cos(a), 0.11, 1.25 * math.sin(a)), float(rng.uniform(0.5, 0.75)), float(rng.uniform(0, 1.5)), 1)
        span = self.Ts - 4.0
        out = []
        rings = 6
        total = len(hoppers) * rings
        idx = 0
        for h, (c, size, yaw) in enumerate(hoppers):
            for k in range(rings):
                tt = 0.6 + span * idx / total
                idx += 1
                out.append(("ring", c, size, yaw, k, rings, h, tt))
        return out

    def step(self, t, dt):
        t1 = t + dt
        st = min(self.stages - 1, int(t1 / self.Ts))
        base = st * self.Ts
        for i, it in enumerate(self.plans[st]):
            te = base + it[-1]
            if t < te <= t1:
                if it[0] == "gem":
                    self.sound(te, "glass", max(2, 15 - int(it[3] * 7)), 0.28)
                else:
                    k = it[4]
                    self.sound(te, "pluck" if k else "bell", 4 + k * 2 + (it[6] % 3), 0.24)
        te = base + self.Ts - 3.0
        if t < te <= t1:
            for q, idx in enumerate((7, 9, 11, 14)):
                self.sound(te + q * 0.14, "glass", idx, 0.28)

    def draw(self, ctx, t):
        r = self.r
        a = 0.13 * t
        r.camera((5.0 * math.sin(a), 2.9, 5.0 * math.cos(a)), (0, 0.75, 0), fov=34)
        self.floor(r0=4.5, r1=11)
        st = min(self.stages - 1, int(t / self.Ts))
        lt = t - st * self.Ts
        fade = min(sm(lt / 0.6), sm((self.Ts - lt) / 0.6)) if self.stages > 1 else min(1.0, sm(lt / 0.4) + 0.0001)
        plan = self.plans[st]
        tips = []
        if plan[0][0] == "gem":
            r.add(self.m_rock, None, color=(0.22, 0.2, 0.22), rough=0.85, alpha=fade)
            for (_, base, dirn, L, rad, col, tw, tt) in plan:
                g = eo((lt - tt) / 1.4)
                if g <= 0:
                    continue
                M = T(*base) @ align_y(dirn) @ Ry(tw) @ S(rad * (0.35 + 0.65 * g), L * g, rad * (0.35 + 0.65 * g))
                r.add(self.m_gem, M, color=col, rough=0.04, pattern=9, alpha=fade)
                if g > 0.98:
                    tips.append(base + dirn * L * 0.98)
        else:
            r.add(self.m_slab, T(0, 0.0, 0), color=(0.16, 0.16, 0.18), rough=0.7, alpha=fade)
            for (_, c, size, yaw, k, rings, h, tt) in plan:
                g = eo((lt - tt) / 0.5)
                if g <= 0:
                    continue
                Hh = size * 0.55
                yk = Hh * (1 - 0.82 * k / rings) * g
                ak = size / 2 * (1 - k / rings)
                w = size / 2 / rings * 0.96
                base = T(*c) @ Ry(yaw)
                kw = dict(color=(1, 1, 1), metal=1.0, rough=0.16, pattern=3, pp=(0.6, 0.9, 0.11 * k + 0.31 * h, 3.0), alpha=fade)
                for M in (T(0, yk / 2, ak - w / 2) @ S(2 * ak, yk, w), T(0, yk / 2, -ak + w / 2) @ S(2 * ak, yk, w),
                          T(ak - w / 2, yk / 2, 0) @ S(w, yk, 2 * ak - 2 * w), T(-ak + w / 2, yk / 2, 0) @ S(w, yk, 2 * ak - 2 * w)):
                    r.add(self.m_unit, base @ M, **kw)
                if g > 0.98 and k == 0:
                    tips.append((base @ np.array([ak, yk, ak, 1.0]))[:3])
        r.draw(ctx)
        self.glints(ctx, tips, t, size=24, rate=1.1, rgb=(1, 1, 1))

    def hud(self):
        return None


# =====================================================================================
# Blooming rosette: leaves appear one by one at the golden angle (137.5°) and fold outward into a
# succulent or a dahlia; or a lotus opens ring by ring. Soft, glossy, two-tone leaves.
# =====================================================================================

def leaf_geo(width, thick, cup, bend, pointy=0.75, nu=28, nv=22):
    u = np.linspace(0.0, 1.0, nu)[:, None]
    th = np.linspace(0.0, TAU, nv)[None, :]
    w = width * np.sin(math.pi * np.clip(u, 0, 1) ** pointy) ** 0.85
    tz = w * thick
    cx = w * np.cos(th)
    x = cx
    z = tz * np.sin(th) + cup * cx ** 2 - bend * u ** 2
    y = np.repeat(u, th.shape[1], 1)
    Pp = np.stack([x, y, z], -1)
    du = np.gradient(Pp, axis=0)
    dv = np.gradient(Pp, axis=1)
    n = np.cross(dv, du)
    ln = np.linalg.norm(n, axis=-1, keepdims=True)
    n = np.where(ln > 1e-9, n / np.maximum(ln, 1e-12), np.array([0.0, 1.0, 0.0]))
    centre = np.stack([np.zeros_like(y), y, cup * 0 - bend * np.repeat(u, th.shape[1], 1) ** 2], -1)
    flip = np.sum(n * (Pp - centre), -1) < 0
    n[flip] *= -1
    n[0, :] = (0, -1, 0)
    n[-1, :] = (0, 1, 0)
    UV = np.stack([np.repeat(th / TAU, nu, 0), y], -1)
    from gl3d import _grid_tris
    return _grid_tris(Pp, n, UV)


class Bloom(GLScene):
    title = "Blooming Rosette"
    KINDS = ["succulent", "dahlia", "lotus"]
    GOLDEN = math.radians(137.507764)

    def setup(self):
        p = self.params
        k = max(1, int(round(self.dur / 30)))
        self.stages = int(P(p, "flowers", k, 1, 4, int))
        self.Ts = self.dur / self.stages
        k0 = str(p.get("kind") or self.rng.choice(self.KINDS))
        i0 = self.KINDS.index(k0) if k0 in self.KINDS else 0
        self.kinds = [self.KINDS[(i0 + i) % 3] for i in range(self.stages)]
        self.gl(glow=(0.07, 0.08, 0.07), at=(0.5, 0.5), r=0.5)
        r = self.r
        r.light((0.35, -1.0, -0.4), (0, 0.3, 0), 3.5, power=2.1, soft=2.2)
        r.floor_y, r.ao_k = 0.0, 0.0
        self.m_leaf = {"succulent": mesh(leaf_geo(0.36, 0.42, 0.9, 0.08)), "dahlia": mesh(leaf_geo(0.2, 0.3, 3.4, 0.0, pointy=0.55)),
                       "lotus": mesh(leaf_geo(0.42, 0.07, 1.3, 0.06, pointy=0.8))}
        self.m_pot = mesh(geo_lathe([0.0, 0.72, 0.78, 0.98, 1.0, 0.94], [-1.2, -1.2, -1.18, 0.0, 0.08, 0.08], 72))
        self.m_soil = mesh(geo_disc(0, 0.95, 0.0, True, 72))
        self.m_drop = mesh(geo_sphere(1.0, 24))
        self.m_pod = mesh(geo_cylinder(0.17, 0.12, 40))
        self.m_ball = mesh(geo_sphere(1.0, 12))
        self.m_pad = mesh(geo_extrude([(1.6 * math.cos(a), 1.6 * math.sin(a)) for a in np.linspace(0.25, TAU - 0.25, 48)] + [(0.0, 0.0)], 0.04))
        cols = self.pal.colors
        self.colors = {"succulent": ((0.4, 0.62, 0.54), (0.9, 0.36, 0.48), (0.26, 0.46, 0.4)),
                       "dahlia": (lighten(cols[0], 0.1), lighten(cols[2 % len(cols)], 0.2), (0.98, 0.88, 0.55)),
                       "lotus": ((0.99, 0.93, 0.95), (0.95, 0.42, 0.66), (0.98, 0.98, 0.9))}

    def _leaves(self, kind, lt):
        """(M, colours) for every leaf at stage time lt, plus their birth times (for sound)."""
        out = []
        if kind == "lotus":
            for ring in range(4):
                n = 8
                t_open = 1.2 + (3 - ring) * (self.Ts - 5.5) / 4
                for j in range(n):
                    az = (j + 0.5 * (ring % 2)) / n * TAU + ring * 0.2
                    closed = math.radians(20 + ring * 4)
                    opened = math.radians(80 - ring * 16)
                    al = closed + (opened - closed) * sm((lt - t_open) / 3.0)
                    size = 1.35 * (1 - 0.12 * ring) * (0.6 + 0.4 * sm(lt / 1.5))
                    out.append((self._M(az, al, size, 0.05, 0.12 + ring * 0.02), ring))
            return out
        n = 70 if kind == "succulent" else 130
        span = (self.Ts - 4.0) * 0.92
        dt = span / n
        amin, amax, tau = (math.radians(6), math.radians(84), 14.0) if kind == "succulent" else (math.radians(4), math.radians(104), 34.0)
        Lmax = 1.15 if kind == "succulent" else 1.05
        lt_e = min(lt, 0.5 + n * dt + 0.4)
        for i in range(n):
            tb = 0.5 + i * dt
            if lt < tb:
                break
            na = (lt_e - tb) / dt
            al = amax - (amax - amin) * math.exp(-na / tau)
            size = Lmax * (0.22 + 0.78 * (1 - math.exp(-na / (6 if kind == "succulent" else 12)))) * eo((lt - tb) / 0.5)
            rb = 0.03 + 0.12 * (1 - math.exp(-na / 25))
            out.append((self._M(i * self.GOLDEN, al, size, rb, 0.12 - 0.002 * min(na, 30)), i))
        return out

    def _M(self, az, al, size, rb, yb):
        d = (math.cos(az), 0.0, math.sin(az))
        a = math.atan2(-d[0], -d[2])
        return T(rb * d[0], yb, rb * d[2]) @ Ry(a) @ Rx(-al) @ S(size)

    def step(self, t, dt):
        t1 = t + dt
        st = min(self.stages - 1, int(t1 / self.Ts))
        kind = self.kinds[st]
        lt0, lt1 = t - st * self.Ts, t1 - st * self.Ts
        if kind == "lotus":
            for ring in range(4):
                te = 1.2 + (3 - ring) * (self.Ts - 5.5) / 4
                if lt0 < te <= lt1:
                    self.sound(t1, "bell", 5 + ring * 2, 0.32)
                    for q in range(3):
                        self.sound(t1 + 0.4 + q * 0.25, "glass", 9 + ring * 2 + q * 2, 0.18)
            return
        n = 70 if kind == "succulent" else 130
        span = (self.Ts - 4.0) * 0.92
        d = span / n
        for i in range(n):
            tb = 0.5 + i * d
            if lt0 < tb <= lt1 and (kind == "succulent" or i % 2 == 0):
                self.sound(t1, "marimba", 2 + MEL[i % len(MEL)] + (i // 16) % 3, 0.26)

    def draw(self, ctx, t):
        r = self.r
        a = 0.09 * t
        st = min(self.stages - 1, int(t / self.Ts))
        kind = self.kinds[st]
        lt = t - st * self.Ts
        h = 4.6 if kind != "lotus" else 3.6
        r.camera((3.4 * math.sin(a), h, 3.4 * math.cos(a)), (0, 0.15, 0), fov=34)
        tip, mid, base = self.colors[kind]
        fade = min(sm(lt / 0.6), sm((self.Ts - lt) / 0.6)) if self.stages > 1 else 1.0
        if kind == "succulent":
            self.floor(color=(0.08, 0.07, 0.07), r0=4, r1=10, y=-1.2)
            r.add(self.m_pot, None, color=(0.72, 0.38, 0.26), rough=0.7)
            r.add(self.m_soil, T(0, 0.04, 0), color=(0.12, 0.08, 0.06), rough=0.95, cast=False)
        elif kind == "lotus":
            self.floor(color=(0.04, 0.08, 0.1), rough=0.15, r0=4, r1=10, y=-0.05)
            r.add(self.m_pad, T(0, 0.0, 0) @ Rx(-math.pi / 2), color=(0.13, 0.4, 0.15), rough=0.32)
            r.add(self.m_pod, T(0, 0.2, 0), color=(0.85, 0.82, 0.35), rough=0.5)
            for j in range(16):
                aa = j / 16 * TAU
                r.add(self.m_ball, T(0.2 * math.cos(aa), 0.24, 0.2 * math.sin(aa)) @ S(0.03), color=(1.0, 0.78, 0.2), rough=0.4, cast=False)
        else:
            self.floor(color=(0.07, 0.07, 0.08), r0=4, r1=10, y=-0.6)
        leaves = self._leaves(kind, lt)
        m = self.m_leaf[kind]
        for M, i in leaves:
            r.add(m, M, color=mid, rough=0.5 if kind == "succulent" else 0.38, pattern=6, pq=(0.45, 0.3, 0, 0), cols=[tip, base], two=True, alpha=fade)
        drops = []
        if kind == "succulent" and lt > self.Ts * 0.72:
            rng = np.random.default_rng(st)
            for M, i in leaves[: max(0, len(leaves) - 25)]:
                if rng.random() < 0.3:
                    tb = self.Ts * 0.72 + rng.random() * 2.5
                    g = eo((lt - tb) / 0.3)
                    if g > 0:
                        pt = M @ np.array([0.0, 0.62, 0.36 * 0.42 * 0.9 + 0.03, 1.0])
                        rad = 0.045 * g * (0.7 + 0.6 * rng.random())
                        r.add(self.m_drop, T(*pt[:3]) @ S(rad, rad * 0.8, rad), color=(0.92, 0.97, 1.0), rough=0.02, pattern=9, alpha=0.95, cast=False)
                        drops.append(pt[:3] + np.array([0, rad * 0.5, 0]))
        r.draw(ctx)
        self.glints(ctx, drops, t, size=18, rate=1.4, rgb=(1, 1, 1))

    def hud(self):
        return None


# =====================================================================================
# Rain on a pond: drops fall on still water at sunset; every drop rings out ripples that cross,
# lily pads bob, the sun's path glitters. Real waves (wave equation) on a reflective surface.
# =====================================================================================

class RainPond(GLScene):
    title = "Rain on a Pond"
    SKIES = {
        "sunset": dict(top=(0.09, 0.1, 0.3), horizon=(0.98, 0.48, 0.3), ground=(0.08, 0.05, 0.08), sun=(1.0, 0.7, 0.4), sun_k=5.0, water=(0.02, 0.04, 0.07)),
        "dawn": dict(top=(0.3, 0.46, 0.82), horizon=(0.98, 0.76, 0.72), ground=(0.16, 0.15, 0.2), sun=(1.0, 0.92, 0.82), sun_k=4.0, water=(0.03, 0.08, 0.11)),
        "golden": dict(top=(0.26, 0.2, 0.17), horizon=(1.0, 0.72, 0.32), ground=(0.12, 0.09, 0.05), sun=(1.0, 0.82, 0.45), sun_k=5.0, water=(0.04, 0.04, 0.03)),
        "night": dict(top=(0.02, 0.03, 0.09), horizon=(0.12, 0.16, 0.32), ground=(0.02, 0.02, 0.04), sun=(0.85, 0.9, 1.0), sun_k=2.2, water=(0.01, 0.02, 0.04)),
    }

    def setup(self):
        p = self.params
        default = {"sunset": "sunset", "gold": "golden", "ocean": "dawn", "pastel": "dawn", "neon": "night"}.get(self.pal.name, "sunset")
        sk = str(p.get("sky") or default)
        self.sky = sk if sk in self.SKIES else "sunset"
        self.rate = P(p, "rain", 1.0, 0.3, 3.0)
        self.gl()
        r = self.r
        c = self.SKIES[self.sky]
        r.sky(c["top"], c["horizon"], c["ground"], c["sun"], c["sun_k"], fog=0.018)
        r.light((0.12, -0.12, 1.0), (0, 0, -2), 9.0, color=c["sun"], power=2.0 if self.sky != "night" else 0.6)
        r.exposure = 1.0
        self.water = c["water"]
        nx, nz = 220, 190
        self.gx = np.linspace(-9.0, 9.0, nx)
        self.gz = np.linspace(-12.0, 6.0, nz)
        self.dx = self.gx[1] - self.gx[0]
        self.dz = self.gz[1] - self.gz[0]
        self.X, self.Z = np.meshgrid(self.gx, self.gz)
        self.h = np.zeros((nz, nx))
        self.v = np.zeros((nz, nx))
        i, j = np.meshgrid(np.arange(nz - 1), np.arange(nx - 1), indexing="ij")
        a = (i * nx + j).ravel()
        self.idx = np.stack([a, a + nx, a + nx + 1, a, a + nx + 1, a + 1], 1).ravel()
        self.m_water = None
        far = [transform(geo_box(200, 0.001, 100), T(0, -0.0005, -12.0 - 50)), transform(geo_box(100, 0.001, 30), T(-9.0 - 50, -0.0005, -3.0)),
               transform(geo_box(100, 0.001, 30), T(9.0 + 50, -0.0005, -3.0))]
        self.m_far = mesh(merge(far))
        self.pending = []   # (t_impact, x, z)
        self.drops = []     # splash droplets: [x, y, z, vx, vy, vz, r]
        self.count = 0
        rng = np.random.default_rng(int(self.rng.integers(0, 10**6)))
        self.pads = []
        tries = 0
        while len(self.pads) < 7 and tries < 200:
            tries += 1
            x, z, s = rng.uniform(-4.5, 4.5), rng.uniform(-7.5, 1.0), rng.uniform(0.35, 0.65)
            if all((x - q[0]) ** 2 + (z - q[1]) ** 2 > (s + q[2] + 0.3) ** 2 for q in self.pads):
                self.pads.append((x, z, s, rng.uniform(0, TAU), (rng.uniform(0.1, 0.2), rng.uniform(0.4, 0.55), rng.uniform(0.08, 0.16))))
        self.m_pad = mesh(geo_extrude([(math.cos(a), math.sin(a)) for a in np.linspace(0.22, TAU - 0.22, 48)] + [(0.0, 0.0)], 0.04))
        self.m_drop = mesh(geo_sphere(1.0, 16))
        self.m_petal = mesh(leaf_geo(0.42, 0.07, 1.3, 0.06, pointy=0.8))
        rs = np.random.default_rng(7)
        self.stars = [(rs.uniform(0, DW), rs.uniform(0, DH * 0.42), rs.uniform(0.6, 1.8), rs.uniform(0, TAU)) for _ in range(140)]

    def _hat(self, x, z):
        i = int(np.clip((z - self.gz[0]) / self.dz, 0, len(self.gz) - 1))
        j = int(np.clip((x - self.gx[0]) / self.dx, 0, len(self.gx) - 1))
        return self.h[i, j], i, j

    def _impulse(self, x, z, amp, sig):
        i0 = int((z - self.gz[0]) / self.dz)
        j0 = int((x - self.gx[0]) / self.dx)
        k = int(4 * sig / self.dx) + 2
        a, b = max(0, i0 - k), min(len(self.gz), i0 + k + 1)
        c, d = max(0, j0 - k), min(len(self.gx), j0 + k + 1)
        if a >= b or c >= d:
            return
        dd = (self.X[a:b, c:d] - x) ** 2 + (self.Z[a:b, c:d] - z) ** 2
        self.h[a:b, c:d] -= amp * np.exp(-dd / (2 * sig * sig))

    def step(self, t, dt):
        t1 = t + dt
        lam = self.rate * (1.6 + 4.5 * clamp01(t / 25.0))
        for _ in range(self.rng.poisson(lam * dt)):
            z = self.rng.uniform(-9.0, 2.6)
            hw = min(8.5, 0.62 * (5.6 - z))
            self.pending.append((t1 + 0.42, self.rng.uniform(-hw, hw), z))
        keep = []
        for (ti, x, z) in self.pending:
            if ti <= t1:
                self.count += 1
                self._impulse(x, z, 0.07, 0.09)
                for _ in range(int(self.rng.integers(5, 9))):
                    a = self.rng.uniform(0, TAU)
                    sp = self.rng.uniform(0.35, 0.9)
                    self.drops.append([x, 0.02, z, sp * math.cos(a), self.rng.uniform(0.9, 1.8), sp * math.sin(a), self.rng.uniform(0.012, 0.022)])
                self.drops.append([x, 0.02, z, 0.0, self.rng.uniform(2.0, 2.6), 0.0, 0.03])
                near = clamp01((z + 9.0) / 11.0)
                X, _, _ = self.r.to2d([(x, 0, z)])
                self.sound(ti, "pop" if self.rng.random() < 0.7 else "pluck", int(self.rng.choice([5, 7, 9, 10, 12, 14])), 0.08 + 0.3 * near ** 1.5, x=float(X[0]))
            else:
                keep.append((ti, x, z))
        self.pending = keep
        alive = []
        for d in self.drops:
            d[4] -= 9.8 * dt
            d[0] += d[3] * dt
            d[1] += d[4] * dt
            d[2] += d[5] * dt
            if d[1] > 0:
                alive.append(d)
            else:
                self._impulse(d[0], d[2], 0.012 * d[6] / 0.02, 0.05)
        self.drops = alive
        c2 = 1.15 ** 2
        for _ in range(2):
            hdt = dt / 2
            hp = np.pad(self.h, 1, mode="edge")
            lap = (hp[1:-1, 2:] + hp[1:-1, :-2] - 2 * self.h) / self.dx ** 2 + (hp[2:, 1:-1] + hp[:-2, 1:-1] - 2 * self.h) / self.dz ** 2
            self.v += (c2 * lap - 0.9 * self.v) * hdt
            self.h += self.v * hdt
        self.h *= 0.9995

    def draw(self, ctx, t):
        r = self.r
        r.camera((0.7 * math.sin(0.05 * t), 1.55, 5.6), (0.0, 0.05, -2.6), fov=42)
        hp = np.pad(self.h, 1, mode="edge")
        gx = (hp[1:-1, 2:] - hp[1:-1, :-2]) / (2 * self.dx)
        gz = (hp[2:, 1:-1] - hp[:-2, 1:-1]) / (2 * self.dz)
        n = np.stack([-gx, np.ones_like(gx), -gz], -1)
        n /= np.linalg.norm(n, axis=-1, keepdims=True)
        pos = np.stack([self.X, self.h, self.Z], -1).reshape(-1, 3)
        geo = (pos, n.reshape(-1, 3), np.zeros((len(pos), 2)))
        if self.m_water is None:
            self.m_water = mesh(geo, self.idx)
        else:
            self.m_water.set(geo, self.idx)
        r.add(self.m_water, None, color=self.water, rough=0.04, pattern=8, cast=False)
        r.add(self.m_far, None, color=self.water, rough=0.04, pattern=8, cast=False)
        for (x, z, s, rot, col) in self.pads:
            hh, i, j = self._hat(x, z)
            r.add(self.m_pad, T(x, hh + 0.02, z) @ Ry(rot) @ Rx(-math.pi / 2) @ S(s, s, 1), color=col, rough=0.3)
        x, z, s, rot, _ = self.pads[0]
        hh, _, _ = self._hat(x, z)
        for ring in range(2):
            for j in range(7):
                az = (j + 0.5 * ring) / 7 * TAU
                d = (math.cos(az), 0.0, math.sin(az))
                a = math.atan2(-d[0], -d[2])
                M = T(x, hh + 0.05, z) @ Ry(a) @ Rx(-math.radians(32 + 18 * (1 - ring))) @ S(0.42 * (1 - 0.15 * ring))
                r.add(self.m_petal, M, color=(0.99, 0.9, 0.94), rough=0.4, pattern=6, pq=(0.45, 0.3, 0, 0), cols=[(0.95, 0.42, 0.66), (0.99, 0.97, 0.9)], two=True)
        for d in self.drops:
            r.add(self.m_drop, T(d[0], d[1], d[2]) @ S(d[6], d[6] * 1.3, d[6]), color=(0.85, 0.92, 1.0), rough=0.02, pattern=9, cast=False)
        r.draw(ctx)
        if self.sky == "night":
            for (sx, sy, sz, ph) in self.stars:
                a = 0.5 + 0.5 * math.sin(t * 1.3 + ph)
                ctx.arc(sx, sy, sz, 0, TAU)
                ctx.set_source_rgba(1, 1, 1, 0.25 + 0.6 * a)
                ctx.fill()
        if self.pending:
            pts = []
            for (ti, x, z) in self.pending:
                y = 10.0 * (ti - t)
                pts += [(x, y, z), (x, y + 0.45, z)]
            X, Y, _ = r.to2d(pts)
            ctx.set_line_cap(cairo.LINE_CAP_ROUND)
            for i in range(0, len(X), 2):
                ctx.move_to(X[i], Y[i])
                ctx.line_to(X[i + 1], Y[i + 1])
                ctx.set_source_rgba(0.92, 0.95, 1.0, 0.55)
                ctx.set_line_width(1.6)
                ctx.stroke()

    def hud(self):
        return None


# =====================================================================================
# Honeycomb: wax cells fill with glossy golden honey one after another, then get capped with wax.
# The comb is a hexagon, a heart or a circle; the order spreads from the middle, sweeps or spirals.
# =====================================================================================

class Honeycomb(GLScene):
    title = "Honeycomb"
    SHAPES = ["hexagon", "heart", "circle"]

    def setup(self):
        p = self.params
        k = max(1, int(round(self.dur / 30)))
        self.stages = int(P(p, "combs", k, 1, 4, int))
        self.Ts = self.dur / self.stages
        s0 = str(p.get("shape") or self.rng.choice(self.SHAPES))
        i0 = self.SHAPES.index(s0) if s0 in self.SHAPES else 0
        self.shapes = [self.SHAPES[(i0 + i) % 3] for i in range(self.stages)]
        self.size = int(P(p, "size", 5, 3, 7, int))
        self.d = 0.36
        self.Rc = self.d / math.sqrt(3)
        self.wall = 0.03
        self.Rin = self.Rc - self.wall / math.cos(math.pi / 6)
        self.depth = 0.5
        self.gl(glow=(0.14, 0.09, 0.02), at=(0.5, 0.5), r=0.55)
        r = self.r
        r.light((0.4, -1.0, -0.35), (0, 0.2, 0), 3.8, color=(1.0, 0.95, 0.85), power=2.8)
        r.floor_y, r.ao_k = -0.1, 0.0
        self.combs = [self._comb(s, sh) for s, sh in enumerate(self.shapes)]
        self.m_honey = mesh(geo_cylinder(self.Rin * 0.985, 1.0, 6, a0=math.pi / 6))
        self.m_cap = mesh(geo_lathe(self.Rin * np.array([1.0, 0.97, 0.75, 0.0]), [0.0, 0.025, 0.06, 0.075], 6, a0=math.pi / 6))

    def _comb(self, s, shape):
        rng = np.random.default_rng(300 + s)
        n = self.size
        cells = []
        for q in range(-n - 3, n + 4):
            for rr in range(-n - 3, n + 4):
                x = self.d * (q + rr / 2)
                z = self.d * math.sqrt(3) / 2 * rr
                if shape == "hexagon":
                    ok = max(abs(q), abs(rr), abs(-q - rr)) <= n
                elif shape == "circle":
                    ok = math.hypot(x, z) <= self.d * (n + 0.4)
                else:
                    sc = self.d * n * 0.62
                    X, Z = x / sc, -z / sc + 0.25
                    ok = (X * X + Z * Z - 1) ** 3 - X * X * Z ** 3 <= 0
                if ok:
                    cells.append((x, z))
        cells = np.array(cells)
        geos = [transform(geo_tube(self.Rc, self.Rin, self.depth, 6, a0=math.pi / 6), T(x, self.depth / 2, z)) for x, z in cells]
        walls = mesh(merge(geos))
        plate = mesh(merge([transform(geo_cylinder(self.Rc * 1.02, 0.1, 6, a0=math.pi / 6), T(x, -0.05, z)) for x, z in cells]))
        mode = s % 3
        ang = np.arctan2(cells[:, 1], cells[:, 0])
        dist = np.hypot(cells[:, 0], cells[:, 1])
        noise = rng.random(len(cells))
        key = [dist + 0.25 * noise, cells[:, 0] + 0.3 * noise, ang / TAU * 2.0 + dist * 0.8 + 0.2 * noise][mode]
        order = np.argsort(np.argsort(key))
        N = len(cells)
        f0, f1 = 0.5, self.Ts * 0.5
        fill = f0 + (f1 - f0 - 1.4) * order / max(1, N - 1)
        key2 = [ang + 0.3 * noise, -dist + 0.3 * noise, cells[:, 1] + 0.3 * noise][mode]
        order2 = np.argsort(np.argsort(key2))
        capped = rng.random(N) < 0.68
        c0, c1 = self.Ts * 0.56, self.Ts - 3.0
        cap = c0 + (c1 - c0) * order2 / max(1, N - 1)
        return dict(cells=cells, walls=walls, plate=plate, fill=fill, cap=np.where(capped, cap, 1e9), dist=dist)

    def step(self, t, dt):
        t1 = t + dt
        st = min(self.stages - 1, int(t1 / self.Ts))
        cb = self.combs[st]
        lt0, lt1 = t - st * self.Ts, t1 - st * self.Ts
        hit = np.nonzero((cb["fill"] > lt0) & (cb["fill"] <= lt1))[0]
        for i in hit[:2]:
            X, _, _ = self.r.to2d([(cb["cells"][i][0], 0.3, cb["cells"][i][1])])
            self.sound(t1, "marimba", 2 + int(cb["dist"][i] / self.d) % 10, 0.24, x=float(X[0]))
        hit = np.nonzero((cb["cap"] > lt0) & (cb["cap"] <= lt1))[0]
        for i in hit[:2]:
            self.sound(t1, "pluck", 10 + int(i) % 5, 0.16)

    def draw(self, ctx, t):
        r = self.r
        a = 0.07 * t + 0.3
        r.camera((4.6 * math.sin(a), 5.2, 4.6 * math.cos(a)), (0, 0.05, 0), fov=34)
        st = min(self.stages - 1, int(t / self.Ts))
        lt = t - st * self.Ts
        cb = self.combs[st]
        fade = min(sm(lt / 0.6), sm((self.Ts - lt) / 0.6)) if self.stages > 1 else 1.0
        self.floor(color=(0.1, 0.07, 0.04), r0=4, r1=10, y=-0.1)
        wax = (0.96, 0.82, 0.5)
        r.add(cb["plate"], None, color=lighten(wax, -0.0), rough=0.5, alpha=fade)
        r.add(cb["walls"], None, color=wax, rough=0.42, alpha=fade)
        tops = []
        for i, (x, z) in enumerate(cb["cells"]):
            g = sm((lt - cb["fill"][i]) / 1.4)
            if g > 0.003:
                lvl = (self.depth - 0.05) * g
                r.add(self.m_honey, T(x, lvl / 2, z) @ S(1, lvl, 1), color=(0.98, 0.52, 0.04), rough=0.04, pattern=7, pp=(0.6, 0, 0, 0), alpha=fade)
                if g > 0.95 and lt < cb["cap"][i]:
                    tops.append((x, lvl + 0.01, z))
            c = lt - cb["cap"][i]
            if c > 0:
                s = eo(c / 0.35) * (1 + 0.12 * math.sin(clamp01(c / 0.35) * math.pi))
                r.add(self.m_cap, T(x, self.depth - 0.035, z) @ S(s, s, s), color=(0.99, 0.92, 0.7), rough=0.38, alpha=fade, cast=False)
        r.draw(ctx)
        self.glints(ctx, tops[::3], t, size=20, rate=0.8)

    def hud(self):
        return None


SCENES = {
    "pipe_cutter": PipeCutter,
    "soap_cutting": SoapCutting,
    "lathe": Lathe,
    "gold_stack": GoldStack,
    "crystals": CrystalGarden,
    "bloom": Bloom,
    "rain_pond": RainPond,
    "honeycomb": Honeycomb,
}
