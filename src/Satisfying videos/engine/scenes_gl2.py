"""Pattern & drawing scenes rebuilt in real 3D on the GPU (gl3d), with the camera moving around them
(Rahul's suggestions, 3 Dec 2026): fractal tree, Koch snowflake in 3D pieces, dragon curve folding in
3D, a true 3D Hilbert curve, golden spiral of 3D blocks, a 3D harmonograph, a times-table string dome.
They replace the flat versions under the same scene names."""
import math

import cairo
import numpy as np

from common import DH, DW, TAU, clamp01, ease_in_out, ease_out_back
from fx import GOLDS, hsv, mix, soft_glow
from gl3d import (METALS, Mesh, Ry, S, T, align_many, geo_box, geo_cylinder, geo_lathe, geo_polytube, geo_sphere, geo_torus,
                  geo_tri_prisms, instances, merge, mesh, tube_frames)
from scenes import P
from scenes_gl import GLScene, lighten, metal_kw

PHI = (1 + 5 ** 0.5) / 2


def _lifted(geo, dy):
    p, n, uv = geo
    return p + np.array([0.0, dy, 0.0]), n, uv


BOX = geo_box(1, 1, 1)
BOX_DOWN = _lifted(geo_box(1, 1, 1, 0.07, 3), -0.5)
BALL = geo_sphere(1.0, 10)
TAPER = geo_lathe([1.0, 0.7], [-0.5, 0.5], 10)
ROD = geo_cylinder(1.0, 1.0, 12, caps=False)


class Dyn:
    """A mesh whose geometry is rebuilt every frame."""

    def __init__(self):
        self.m = None

    def __call__(self, geo):
        if self.m is None:
            self.m = Mesh(geo)
        else:
            self.m.set(geo)
        return self.m


def orbit(r, target, dist, az, el, fov=34.0):
    tx, ty, tz = target
    ce = math.cos(el)
    r.camera((tx + dist * ce * math.sin(az), ty + dist * math.sin(el), tz + dist * ce * math.cos(az)), target, fov=fov)


def seg_boxes(A, B, w, uv=None, h=None):
    """Axis-aligned segments A -> B as boxes w thick; they overlap at the corners, so turns stay solid."""
    A, B = np.asarray(A, float), np.asarray(B, float)
    size = np.abs(B - A) + w
    if h is not None:
        size[:, 1] = h
    return instances(BOX, (A + B) / 2, scale=size, uv=uv)


def rods(A, B, r, uv=None):
    """Round rods between point pairs (any direction)."""
    A, B = np.asarray(A, float), np.asarray(B, float)
    d = B - A
    ln = np.linalg.norm(d, axis=1)
    ok = ln > 1e-6
    rr = np.broadcast_to(np.asarray(r, float), (len(A),))[ok]
    return instances(ROD, ((A + B) / 2)[ok], scale=np.column_stack([rr, ln[ok], rr]), rot=align_many(d[ok]),
                     uv=None if uv is None else np.asarray(uv)[ok])


def chrome_frame(half, r=0.016):
    """The 12 edges of a cube (with little balls on the corners): a chrome cage."""
    c = np.array([[x, y, z] for x in (-half, half) for y in (-half, half) for z in (-half, half)])
    A, B = [], []
    for i in range(8):
        for j in range(i + 1, 8):
            if np.sum(np.abs(c[i] - c[j]) > 1e-9) == 1:
                A.append(c[i])
                B.append(c[j])
    return merge([rods(A, B, r), instances(BALL, c, scale=np.full(8, r * 2.2))])


# =====================================================================================
# Fractal tree in 3D: every branch splits in two, turned around the stem by the golden angle,
# so the crown fills out in all directions. Blossoms pop at the tips; the camera circles it.
# =====================================================================================

class FractalTree3D(GLScene):
    title = "Fractal Tree"

    def setup(self):
        p = self.params
        rng = self.rng
        self.D = D = min(10, int(P(p, "depth", 9, 7, 13, int)))
        spread = math.radians(P(p, "angle", 27, 12, 45))
        self.gold = str(p.get("colors") or ("gold" if rng.random() < 0.4 else "palette")) == "gold"
        dirs, lens = [np.array([[0.0, 1.0, 0.0]])], [np.array([1.0])]
        for L in range(1, D + 1):
            pd = np.repeat(dirs[-1], 2, 0)
            n = len(pd)
            ref = np.where(np.abs(pd[:, 1:2]) < 0.9, np.array([[0.0, 1.0, 0.0]]), np.array([[1.0, 0.0, 0.0]]))
            a = np.cross(pd, ref)
            a /= np.linalg.norm(a, axis=1, keepdims=True)
            b = np.cross(pd, a)
            phi = L * 2.39996 + np.tile([0.0, math.pi], n // 2) + rng.uniform(-0.35, 0.35, n)
            ang = spread * rng.uniform(0.8, 1.2, n)
            d = pd * np.cos(ang)[:, None] + (np.cos(phi)[:, None] * a + np.sin(phi)[:, None] * b) * np.sin(ang)[:, None]
            d[:, 1] += 0.1
            d /= np.linalg.norm(d, axis=1, keepdims=True)
            dirs.append(d)
            lens.append(np.repeat(lens[-1], 2) * rng.uniform(0.7, 0.8, n))
        self.dirs, self.lens = dirs, lens
        self.rad = [0.09 * 0.69 ** L for L in range(D + 1)]
        self.grow_end = self.dur * 0.55
        self.slot = self.grow_end / (D + 1)
        self.bloom = self.grow_end + 0.6
        self.tip_t = self.bloom + rng.uniform(0, self.dur * 0.15, 2 ** D)
        self.tip_u = rng.random(2 ** D)
        pts = np.zeros((1, 3))
        self.frames = []
        for a, b, g in self._segs(1e9):
            pts = np.vstack([pts, b])
            c = (pts.min(0) + pts.max(0)) / 2
            self.frames.append((c, max(0.9, float(np.linalg.norm(pts - c, axis=1).max()))))
        cF, rF = self.frames[-1]
        self.gl(glow=(0.07, 0.06, 0.05), at=(0.5, 0.42), r=0.6)
        self.r.light((0.45, -1.0, -0.35), tuple(cF), rF * 1.15, power=2.6)
        self.r.floor_y, self.r.ao_k = 0.0, 0.3
        tipc = (0.98, 0.78, 0.36) if self.gold else lighten(self.pal.color(1), 0.1)
        self.bark = [(0.3, 0.19, 0.11), (0.42, 0.28, 0.16), (0.52, 0.37, 0.22), tipc]
        self.tipcols = list(GOLDS) if self.gold else list(self.pal.colors[:8])
        self.m_br, self.m_jt, self.m_tip = Dyn(), Dyn(), Dyn()
        self.level_now = 0

    def _segs(self, t, sway=0.0):
        out = []
        base = np.zeros((1, 3))
        for L in range(self.D + 1):
            g = ease_in_out(clamp01((t - L * self.slot) / self.slot))
            if g <= 0:
                break
            if L:
                base = np.repeat(out[-1][1], 2, 0)
            d = self.dirs[L]
            if sway:
                a = sway * L / self.D
                c, s = math.cos(a), math.sin(a)
                d = np.column_stack([d[:, 0] * c - d[:, 1] * s, d[:, 0] * s + d[:, 1] * c, d[:, 2]])
            out.append((base, base + d * (self.lens[L] * g)[:, None], g))
            if g < 1:
                break
        return out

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
        r = self.r
        sway = 0.05 * math.sin((t - self.grow_end) * 0.9) * clamp01((t - self.grow_end) / 3) if t > self.grow_end else 0.0
        segs = self._segs(t, sway)
        lv = clamp01(t / self.grow_end) * self.D
        i0 = min(self.D, int(lv))
        i1 = min(self.D, i0 + 1)
        f = lv - int(lv)
        c = self.frames[i0][0] + (self.frames[i1][0] - self.frames[i0][0]) * f
        rad = self.frames[i0][1] + (self.frames[i1][1] - self.frames[i0][1]) * f
        fov = 34.0
        dist = rad / math.sin(math.radians(fov / 2)) * 1.05
        orbit(r, (c[0], c[1] * 0.95, c[2]), dist, 0.6 + 0.16 * t, 0.16 + 0.12 * math.sin(t * 0.21), fov)
        self.floor(r0=max(4.0, rad * 1.6), r1=max(10.0, rad * 4))
        A = np.vstack([s[0] for s in segs])
        B = np.vstack([s[1] for s in segs])
        lev = np.concatenate([np.full(len(s[0]), L) for L, s in enumerate(segs)])
        rr = np.array(self.rad)[lev]
        d = B - A
        ln = np.linalg.norm(d, axis=1)
        ok = ln > 1e-5
        if ok.any():
            geo = instances(TAPER, ((A + B) / 2)[ok], scale=np.column_stack([rr, ln, rr])[ok], rot=align_many(d[ok]),
                            uv=np.column_stack([lev / self.D, np.zeros(len(lev))])[ok])
            r.add(self.m_br(geo), color=(1, 1, 1), metal=0.1, rough=0.5, pattern=10, cols=self.bark)
            jt = ok & (lev <= 5)
            if jt.any():
                r.add(self.m_jt(instances(BALL, B[jt], scale=rr[jt] * 0.72, uv=np.column_stack([lev[jt] / self.D, np.zeros(jt.sum())]))),
                      color=(1, 1, 1), metal=0.1, rough=0.5, pattern=10, cols=self.bark, cast=False)
        tips = []
        if t > self.bloom and len(segs) == self.D + 1:
            on = np.nonzero(self.tip_t <= t)[0]
            if len(on):
                age = t - self.tip_t[on]
                size = 0.06 * np.array([ease_out_back(clamp01(a / 0.35)) for a in age])
                glow = np.clip(1 - age / 0.6, 0, 1)
                tips = B[-2 ** self.D:][on]
                geo = instances(BALL, tips, scale=np.maximum(size, 1e-4), uv=np.column_stack([self.tip_u[on], glow]))
                r.add(self.m_tip(geo), color=(1, 1, 1), metal=1.0 if self.gold else 0.0, rough=0.16 if self.gold else 0.3,
                      pattern=10, cols=self.tipcols, pp=(0.06, 0.9, 0, 0))
        r.draw(ctx)
        if len(tips):
            self.glints(ctx, tips[:: max(1, len(tips) // 16)], t, size=22, rate=0.8)

    def hud(self):
        return f"Branches: {2 ** (min(self.D, self.level_now) + 1) - 1:,}"


# =====================================================================================
# Koch snowflake in 3D pieces: a thick crystal triangle, then every edge pushes out a new
# triangular piece, level after level (ice crystal or gold/silver/rose metal), camera circling.
# =====================================================================================

class Koch3D(GLScene):
    title = "Koch Snowflake"

    def setup(self):
        p = self.params
        self.N = N = int(P(p, "levels", 5, 3, 5, int))
        self.look = str(p.get("look") or ("ice" if self.rng.random() < 0.55 else "gold"))
        self.stage = self.dur * 0.72 / N
        self.grow = min(1.8, self.stage * 0.6)
        R = 2.25
        ang = -math.pi / 2 + TAU * np.arange(3) / 3
        poly = np.stack([np.cos(ang), np.sin(ang)], 1) * R
        a, b = poly, np.roll(poly, -1, 0)
        m0 = (a + b)[0] / 2
        n0 = np.array([(b - a)[0, 1], -(b - a)[0, 0]])
        self.sgn = 1.0 if np.dot(n0, m0) > 0 else -1.0
        self.polys = [poly]
        self.pieces = [None]
        for _ in range(N):
            a = self.polys[-1]
            b = np.roll(a, -1, 0)
            d = b - a
            p1, p3 = a + d / 3, a + 2 * d / 3
            m = (p1 + p3) / 2
            nn = np.stack([d[:, 1], -d[:, 0]], 1) * (math.sqrt(3) / 6) * self.sgn
            pk = m + nn
            out = np.empty((len(a) * 4, 2))
            out[0::4], out[1::4], out[2::4], out[3::4] = a, p1, pk, p3
            self.polys.append(out)
            self.pieces.append((p1, m, nn, p3))
        self.h = [0.24 + 0.035 * k for k in range(N + 1)]
        self.start = [0.0] + [0.8 + (j - 1) * self.stage for j in range(1, N + 1)]
        self.done = self.start[N] + self.grow
        self.gl(glow=(0.05, 0.08, 0.11) if self.look == "ice" else (0.1, 0.08, 0.04), at=(0.5, 0.45), r=0.55)
        r = self.r
        r.light((0.3, -1.0, -0.5), (0, 0, 0), 3.2, power=2.6)
        if self.look == "ice":
            r.studio(top=(0.62, 0.7, 0.82), horizon=(0.48, 0.52, 0.6), ground=(0.2, 0.22, 0.28), boxes=2.2)
        self.cache = {}
        self.dyns = {}
        self.k = -1

    def _geo(self, j, x):
        if j == 0:
            a, b, c = (self.polys[0][i:i + 1] for i in range(3))
            return geo_tri_prisms(*_shrink(a, b, c, 0.985), 0.0, self.h[0] * sm01(x * 1.4))
        p1, m, nn, p3 = self.pieces[j]
        tip = m + nn * ease_out_back(clamp01(x))
        return geo_tri_prisms(*_shrink(p1, tip, p3, 0.9), 0.0, self.h[j] * sm01(x * 1.6))

    def _mat(self, j):
        if self.look == "ice":
            c = [(0.45, 0.72, 1.0), (0.62, 0.9, 1.0), (0.78, 0.7, 1.0), (0.55, 0.95, 0.92), (0.92, 0.8, 1.0), (0.7, 0.88, 1.0)][j % 6]
            return dict(color=c, metal=0.0, rough=0.05, pattern=9)
        name = ["gold", "silver", "rose"][j % 3]
        return metal_kw(name)

    def step(self, t, dt):
        for j in range(self.N + 1):
            ts = self.start[j]
            if t < ts <= t + dt:
                self.k = j
                if j < self.N or self.N == 0:
                    self.sound(ts, "bell", 6 + 2 * j, 0.5)
                    for q in range(5):
                        self.sound(ts + 0.05 + q * 0.06, "glass", 10 + j + q, 0.2)
                else:
                    self.sound(ts, "bell", 6 + 2 * j, 0.45)
        if t < self.done <= t + dt:
            for q, s in enumerate((10, 12, 14, 17, 19)):
                self.sound(self.done + q * 0.1, "bell", s, 0.4)

    def draw(self, ctx, t):
        r = self.r
        orbit(r, (0, 0.05, 0), 8.3, 0.4 + 0.13 * t, 0.95 + 0.25 * math.sin(t * 0.19), 34)
        self.floor(r0=3.8, r1=9)
        for j in range(self.N + 1):
            x = (t - self.start[j]) / (self.grow if j else 0.7)
            if x <= 0:
                break
            if x >= 1.5:
                if j not in self.cache:
                    self.cache[j] = mesh(self._geo(j, 1.0))
                m = self.cache[j]
            else:
                m = self.dyns.setdefault(j, Dyn())(self._geo(j, x))
            r.add(m, **self._mat(j))
        r.draw(ctx)
        if t > self.done:
            pts = self.polys[self.N][2::4]
            sel = pts[(np.arange(len(pts)) * 37 + int(t * 2)) % len(pts)][:8]
            self.glints(ctx, np.column_stack([sel[:, 0], np.full(len(sel), self.h[self.N]), sel[:, 1]]), t, size=24, rate=0.9,
                        rgb=(0.85, 0.95, 1.0) if self.look == "ice" else (1.0, 0.95, 0.8))

    def _growing(self, t):
        g = -1
        for j in range(self.N + 1):
            if t >= self.start[j]:
                g = j
        return g

    def hud(self):
        k = max(0, min(self.N, self.k))
        return f"Level {k + 1} · {3 * 4 ** k:,} edges"


def sm01(x):
    return ease_in_out(clamp01(x))


def _shrink(a, b, c, k):
    """Shrinks triangles towards their centres, so every piece shows as its own tile."""
    m = (a + b + c) / 3
    return m + (a - m) * k, m + (b - m) * k, m + (c - m) * k


# =====================================================================================
# Dragon curve in 3D: glossy rainbow walls; each fold swings the copy up through the air and
# lays it down beside the rest. The camera circles and tilts so you see it as a sculpture.
# =====================================================================================

class Dragon3D(GLScene):
    title = "Dragon Curve Folds"

    def setup(self):
        p = self.params
        self.N = N = min(13, int(P(p, "folds", 12, 9, 15, int)))
        self.gold = str(p.get("colors") or "rainbow") == "gold"
        pts = [np.array([[0.0, 0.0], [1.0, 0.0]])]
        for _ in range(N):
            q = pts[-1]
            piv = q[-1]
            rot = (q[:-1][::-1] - piv) @ np.array([[0, 1], [-1, 0]]) + piv
            pts.append(np.vstack([q, rot]))
        self.pts = pts
        self.boxes = [(q.min(0), q.max(0)) for q in pts]
        self.slot = self.dur * 0.82 / N
        self.k = -1
        self.ck = -1
        self.gl(glow=(0.06, 0.05, 0.09), at=(0.5, 0.45), r=0.55)
        self.r.light((0.35, -1.0, -0.45), (0, 0, 0), 3.6, power=2.5)
        self.r.floor_y, self.r.ao_k = 0.0, 0.2

    def _scale(self, k, u):
        lo0, hi0 = self.boxes[k]
        lo1, hi1 = self.boxes[k + 1]
        lo, hi = lo0 + (lo1 - lo0) * u, hi0 + (hi1 - hi0) * u
        return 5.2 / max(1e-6, float(np.max(hi - lo))), (lo + hi) / 2

    def _build(self, k):
        q = self.pts[k]
        A, B = q[:-1], q[1:]
        n = len(A)
        s1, _ = self._scale(k, 1.0)
        w = min(0.42, 0.26 / s1)
        A3 = np.column_stack([A[:, 0], np.full(n, 0.5), A[:, 1]])
        B3 = np.column_stack([B[:, 0], np.full(n, 0.5), B[:, 1]])
        i = np.arange(n)
        ua = np.column_stack([i, np.zeros(n)])
        ub = np.column_stack([2 * n - 1 - i, np.zeros(n)])
        self.ma = mesh(seg_boxes(A3, B3, w, ua, h=1.0))
        self.mb = mesh(seg_boxes(A3, B3, w, ub, h=1.0))
        self.ck = k

    def step(self, t, dt):
        k = int((t + dt) / self.slot)
        if k != self.k and k < self.N:
            self.k = k
            ts = k * self.slot
            self.sound(ts, "whoosh", 1, 0.45)
            self.sound(ts + self.slot * 0.6, "bell", 5 + k, 0.5)
            self.sound(ts + self.slot * 0.6, "pluck", 10 + k, 0.3)

    def draw(self, ctx, t):
        r = self.r
        k = min(self.N - 1, int(t / self.slot))
        u = ease_in_out(clamp01((t - k * self.slot) / (self.slot * 0.6)))
        if t >= self.N * self.slot:
            k, u = self.N - 1, 1.0
        if k != self.ck:
            self._build(k)
        s, c = self._scale(k, u)
        hy = min(0.06 + 0.5 * s, 0.42)
        Mw = T(-c[0] * s, 0, -c[1] * s) @ S(s, hy, s)
        piv = self.pts[k][-1]
        lift = 1.1 * math.sin(math.pi * u)
        Mc = T(0, lift, 0) @ Mw @ T(piv[0], 0, piv[1]) @ Ry(-u * math.pi / 2) @ T(-piv[0], 0, -piv[1])
        orbit(r, (0, 0.15, 0), 8.0, 0.3 + 0.12 * t, 0.92 + 0.2 * math.sin(t * 0.17), 34)
        self.floor(r0=4.2, r1=10)
        n = len(self.pts[k]) - 1
        scale = 0.85 / (n * (1 + u))
        if self.gold:
            kw = dict(color=(1, 1, 1), metal=1.0, rough=0.2, pattern=10, cols=list(GOLDS), pq=(scale, 0, 0, 0))
        else:
            kw = dict(color=(1, 1, 1), metal=0.0, rough=0.24, pattern=10, pp=(0.05, 0, 0, 0), pq=(scale, 0, 0, 0))
        r.add(self.ma, Mw, **kw)
        if u > 0:
            r.add(self.mb, Mc, **kw)
        r.draw(ctx)

    def hud(self):
        k = min(self.N, self.k + 1)
        return f"Folds: {k} · {2 ** k:,} pieces"


# =====================================================================================
# Hilbert curve in 3D: one line that visits every cell of a cube, order after order,
# drawn as a glossy rainbow pipe inside a chrome cage while the camera turns around it.
# =====================================================================================

def hilbert3(order):
    """Points of the 3D Hilbert curve (Skilling's transpose method), in path order."""
    n = 3
    tot = 1 << (3 * order)
    out = np.zeros((tot, 3), int)
    M = 1 << (order - 1)
    for h in range(tot):
        X = [0, 0, 0]
        for b in range(order):
            for d in range(n):
                bit = (h >> (n * (order - 1 - b) + (n - 1 - d))) & 1
                X[d] |= bit << (order - 1 - b)
        Nn = 2 << (order - 1)
        t = X[n - 1] >> 1
        for i in range(n - 1, 0, -1):
            X[i] ^= X[i - 1]
        X[0] ^= t
        Q = 2
        while Q != Nn:
            Pm = Q - 1
            for i in range(n - 1, -1, -1):
                if X[i] & Q:
                    X[0] ^= Pm
                else:
                    t = (X[0] ^ X[i]) & Pm
                    X[0] ^= t
                    X[i] ^= t
            Q <<= 1
        out[h] = X
    del M
    return out


class Hilbert3D(GLScene):
    title = "Space-Filling Curve"
    SIZE = 3.0

    def setup(self):
        orders = [1, 2, 3, 4] if self.dur >= 24 else [2, 3, 4]
        self.curves = []
        for k in orders:
            n = 1 << k
            cell = self.SIZE / n
            pts = (hilbert3(k) + 0.5) * cell - self.SIZE / 2
            w = cell * (0.46 if k < 3 else 0.42)
            m = len(pts) - 1
            uv = np.column_stack([np.arange(m) / m * 0.85, np.zeros(m)])
            self.curves.append((k, pts, seg_boxes(pts[:-1], pts[1:], w, uv), w))
        wts = np.array([1.0 + i * 0.6 for i in range(len(orders))])
        self.slots = np.concatenate([[0], np.cumsum(wts / wts.sum() * self.dur * 0.88)])
        self.gl(glow=(0.06, 0.06, 0.1), at=(0.5, 0.45), r=0.55)
        self.r.light((0.35, -1.0, -0.4), (0, -0.4, 0), 3.0, power=2.4)
        self.m_cage = mesh(chrome_frame(self.SIZE / 2 + 0.14))
        self.m_ball = mesh(geo_sphere(1.0, 32))
        self.dyn, self.part, self.ghost = Dyn(), Dyn(), Dyn()
        self.last_k = -1
        self.last_tick = -1

    def _where(self, t):
        k = int(np.searchsorted(self.slots, t, side="right") - 1)
        k = max(0, min(len(self.curves) - 1, k))
        u = clamp01((t - self.slots[k]) / ((self.slots[k + 1] - self.slots[k]) * 0.8))
        return k, u

    def step(self, t, dt):
        k, u = self._where(t + dt)
        pts = self.curves[k][1]
        n = len(pts)
        i = int(u * (n - 1))
        if k != self.last_k:
            self.last_k = k
            self.last_tick = -1
            self.sound(self.slots[k], "bell", 4 + 2 * k, 0.45)
        step = max(1, n // int(max(4, 6 * (self.slots[k + 1] - self.slots[k]))))
        tick = i // step
        if tick != self.last_tick and u < 1:
            self.last_tick = tick
            q = pts[min(i, n - 1)]
            self.sound(t + dt, "pluck", 6 + int((q[0] + q[1] + q[2] + 4.5) * 2) % 14, 0.35, x=960 + q[0] * 300)

    def draw(self, ctx, t):
        r = self.r
        orbit(r, (0, 0, 0), 9.2, 0.5 + 0.22 * t, 0.42 + 0.3 * math.sin(t * 0.2), 34)
        self.floor(y=-self.SIZE / 2 - 0.45, r0=3.6, r1=9)
        r.add(self.m_cage, color=METALS["chrome"][0], metal=1.0, rough=0.12)
        k, u = self._where(t)
        order, pts, geo, w = self.curves[k]
        n = len(pts)
        x = u * (n - 1)
        i = min(n - 2, int(x))
        f = x - i if u < 1 else 1.0
        kw = dict(color=(1, 1, 1), metal=0.0, rough=0.2, pattern=10, pp=(0.06, 0, 0, 0))
        if i > 0:
            r.add(self.dyn(tuple(a[:i * 36] for a in geo)), **kw)
        head = pts[i] + (pts[i + 1] - pts[i]) * f
        if f > 0.02:
            r.add(self.part(seg_boxes(pts[i:i + 1], head[None], w, np.array([[i / (n - 1) * 0.85, 0.0]]))), **kw)
        if k > 0 and t - self.slots[k] < 1.2:
            g = self.curves[k - 1][2]
            r.add(self.ghost(g), alpha=0.6 * (1 - (t - self.slots[k]) / 1.2), cast=False, **kw)
        if u < 1:
            r.add(self.m_ball, T(*head) @ S(max(0.05, w * 0.85)), color=METALS["chrome"][0], metal=1.0, rough=0.08)
        r.draw(ctx)

    def hud(self):
        k = max(0, self.last_k)
        order = self.curves[k][0]
        return f"Order {order} · {8 ** order:,} cells"


# =====================================================================================
# Golden spiral of 3D blocks: golden squares land one by one as polished metal tiles, then a
# slow, endless zoom into the spiral with the camera tilted over it.
# =====================================================================================

class GoldenSpiral3D(GLScene):
    title = "Golden Spiral"
    FW = 7.2 / 1920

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
        self.build = self.dur * 0.36
        self.nb = 10
        self.zoom_t = self.build + 1.2
        self.S0 = 1450 / PHI
        self.crossed = 0
        self.metals = ["gold", "rose", "brass", "copper", "silver"]
        self.gl(glow=(0.1, 0.08, 0.04), at=(0.5, 0.45), r=0.6)
        self.r.light((0.4, -1.0, -0.3), (0, 0, 0), 4.5, power=2.4)
        if self.gold:
            self.r.studio(top=(0.4, 0.38, 0.38), horizon=(0.46, 0.43, 0.4), ground=(0.12, 0.1, 0.1), boxes=3.0)
            self.r.exposure = 1.25
        self.m_box = mesh(BOX_DOWN)
        self.spiral = Dyn()

    def _Z(self, t):
        if t < self.zoom_t:
            return 0.0
        x = t - self.zoom_t
        return 0.22 * x * clamp01(x / 4)

    def step(self, t, dt):
        for k in range(self.nb):
            tk = 0.4 + k * self.build / self.nb
            if t < tk <= t + dt:
                self.sound(tk, "marimba", 2 + k, 0.6)
                self.sound(tk + 0.35, "tick", 14, 0.2)
        z = self._Z(t + dt)
        if int(z) > self.crossed:
            self.crossed = int(z)
            self.sound(t + dt, "glass", 8 + (self.crossed * 3) % 10, 0.4)
            self.sound(t + dt, "bell", 5 + self.crossed % 5, 0.2)

    def draw(self, ctx, t):
        r = self.r
        Z = self._Z(t)
        f = clamp01((t - self.zoom_t) / 5)
        Ls = np.array([960 - self.S0 * PHI / 2, 545 - self.S0 / 2]) + self.L * self.S0
        C = Ls + (np.array([960, 545]) - Ls) * ease_in_out(f)
        scale = self.S0 * PHI ** Z
        th = -self.rot * Z
        cs, sn = math.cos(th), math.sin(th)
        FW = self.FW

        def tr(px, py):
            dx, dy = px - self.L[0], py - self.L[1]
            X = C[0] + scale * (dx * cs - dy * sn)
            Y = C[1] + scale * (dx * sn + dy * cs)
            return (X - 960) * FW, (Y - 545) * FW

        orbit(r, (0, 0, 0.15), 7.6, 0.28 * math.sin(t * 0.12), 1.02 + 0.08 * math.sin(t * 0.15), 38)
        k0 = int(Z)
        shown = int(clamp01((t - 0.4) / self.build) * self.nb) + 1 if t < self.zoom_t else 60
        Rot = Ry(-th)
        tops = []
        for k in range(max(0, k0 - 2), min(len(self.sq), k0 + 26, shown)):
            x, y, s, d = self.sq[k]
            side = s * scale * FW
            if side < 0.004:
                break
            tk = 0.4 + k * self.build / self.nb
            pop = ease_out_back(clamp01((t - tk) / 0.6)) if t < self.zoom_t + 1 else 1.0
            if pop <= 0.001:
                continue
            cx, cz = tr(x + s / 2, y + s / 2)
            hgt = min(0.34 * side, 0.7)
            drop = (1 - clamp01((t - tk) / 0.45)) * 1.2 if t < self.zoom_t + 1 else 0.0
            M = T(cx, drop, cz) @ Rot @ S(side * 0.965 * pop, hgt, side * 0.965 * pop)
            if self.gold:
                r.add(self.m_box, M, **metal_kw(self.metals[k % len(self.metals)]))
            else:
                r.add(self.m_box, M, color=self.pal.color(k), metal=0.0, rough=0.22)
            if side > 0.25 and pop > 0.98:
                tops.append((cx, 0.0, cz))
        pts = []
        for k in range(max(0, k0 - 2), min(len(self.sq), k0 + 30, shown)):
            x, y, s, d = self.sq[k]
            if s * scale * FW < 0.002:
                break
            cx, cy, a0 = [(x + s, y + s, math.pi), (x, y + s, 1.5 * math.pi), (x, y, 0.0), (x + s, y, 0.5 * math.pi)][d]
            for j in range(13):
                a = a0 + (math.pi / 2) * j / 12
                wx, wz = tr(cx + s * math.cos(a), cy + s * math.sin(a))
                pts.append((wx, 0.012, wz))
        if len(pts) > 3:
            pts = np.array(pts)
            keep = np.concatenate([[True], np.linalg.norm(np.diff(pts, axis=0), axis=1) > 1e-5])
            pts = pts[keep]
            if len(pts) > 3:
                r.add(self.spiral(geo_polytube(pts, 0.022, 8)), color=(1.0, 0.95, 0.82), metal=0.0, rough=0.3,
                      emit=(0.9, 0.75, 0.45), cast=False)
        r.draw(ctx)
        if tops and t > self.build * 0.5:
            self.glints(ctx, tops[:6], t, size=24, rate=0.8)

    def hud(self):
        return None


# =====================================================================================
# Harmonograph in 3D: three decaying pendulums steer a pen through space; the glowing line
# fills the screen and the camera swings round it.
# =====================================================================================

class Harmonograph3D(GLScene):
    title = "Harmonograph"
    TAU_END = 160.0
    NP = 5000

    def setup(self):
        rng = self.rng
        self.n = 2 if self.dur >= 40 else 1
        self.sl = self.dur / self.n
        self.figs = []
        for _ in range(self.n):
            a, b, c = [(2, 3, 4), (3, 4, 5), (1, 2, 3), (2, 3, 5), (3, 5, 4), (1, 3, 2)][int(rng.integers(0, 6))]
            det = float(rng.uniform(0.006, 0.018))
            fg = {"f": (a + det, a * 2, b, b * 2 + det, c - det, c * 2), "ph": rng.uniform(0, TAU, 6), "d": float(rng.uniform(0.012, 0.02)),
                  "hue": float(rng.random())}
            tau = np.linspace(0, self.TAU_END, self.NP)
            pts = self._pos(fg, tau)
            pts -= pts.mean(0)
            pts *= np.array([2.45, 2.3, 2.45]) / np.maximum(np.abs(pts).max(0), 1e-6)
            fg["pts"] = pts
            u = fg["hue"] + tau / self.TAU_END * 0.8
            fg["geo"] = geo_polytube(pts, 0.016, 6, u=u, glow=np.ones(self.NP), frames=tube_frames(pts))
            self.figs.append(fg)
        self.gl(glow=(0.06, 0.05, 0.09), at=(0.5, 0.5), r=0.6)
        self.r.light((0.3, -1.0, -0.4), (0, 0, 0), 3.5, power=2.0)
        self.m_pen = mesh(geo_sphere(1.0, 28))
        self.line, self.old = Dyn(), Dyn()
        self.cur = -1
        self.tau = 0.0
        self.prev_sign = 1.0

    def _pos(self, fg, tau):
        f1, f2, f3, f4, f5, f6 = fg["f"]
        p = fg["ph"]
        e = np.exp(-fg["d"] * tau)
        x = (np.sin(f1 * tau + p[0]) + 0.18 * np.sin(f2 * tau + p[1])) * e
        y = (np.sin(f3 * tau + p[2]) + 0.18 * np.sin(f4 * tau + p[3])) * e
        z = (np.sin(f5 * tau + p[4]) + 0.18 * np.sin(f6 * tau + p[5])) * e
        return np.stack([x, y, z], -1)

    def step(self, t, dt):
        i = min(self.n - 1, int((t + dt) / self.sl))
        if i != self.cur:
            self.cur = i
            self.tau = 0.0
            self.sound(t + dt, "whoosh", 1, 0.4)
        fg = self.figs[i]
        new = min(self.TAU_END, self.tau + self.TAU_END / (self.sl * 0.9) * dt)
        f1 = fg["f"][0]
        for a in np.linspace(self.tau, new, 12):
            s = 1.0 if math.sin(f1 * a + fg["ph"][0]) >= 0 else -1.0
            if s != self.prev_sign:
                self.prev_sign = s
                e = math.exp(-fg["d"] * a)
                self.sound(t + dt, "marimba", 4 + int(a / 9) % 12, 0.55 * e + 0.08)
        self.tau = new

    def draw(self, ctx, t):
        r = self.r
        orbit(r, (0, 0, 0), 8.4, 0.3 + 0.2 * t, 0.25 + 0.38 * math.sin(t * 0.15), 34)
        if self.cur < 0:
            r.draw(ctx)
            return
        fg = self.figs[self.cur]
        tau = self.tau
        i = int(tau / self.TAU_END * (self.NP - 1))
        kw = dict(color=(1, 1, 1), metal=0.0, rough=0.3, pattern=10, pp=(0.12, 0.35, 0.0, 0), cast=False)
        if i > 1:
            r.add(self.line(tuple(a[:i * 6 * 6] for a in fg["geo"])), **kw)
        lt = t - self.cur * self.sl
        if self.cur > 0 and lt < 1.2:
            r.add(self.old(self.figs[self.cur - 1]["geo"]), alpha=1 - lt / 1.2, **kw)
        head = fg["pts"][min(i, self.NP - 1)]
        r.add(self.m_pen, T(*head) @ S(0.055), color=METALS["chrome"][0], metal=1.0, rough=0.08, cast=False)
        r.draw(ctx)
        X, Y, _ = r.to2d(head[None])
        hue = (fg["hue"] + tau / self.TAU_END * 0.8) % 1.0
        soft_glow(ctx, X[0], Y[0], 40, hsv(hue, 0.7, 1.0), 0.7)

    def hud(self):
        return None


# =====================================================================================
# Times-table dome: pins on a gold ring; a glowing string from every pin n to pin n×k arches
# up into a dome (cardioid, nephroid…), k slides up while the camera circles and tilts.
# =====================================================================================

class TimesTable3D(GLScene):
    title = "Times Table Circle"
    R = 2.4
    NS = 15

    def setup(self):
        p = self.params
        self.N = int(P(p, "points", 200, 80, 400, int))
        self.k_end = P(p, "k_end", min(2 + self.dur * 0.17, 21), 4, 80)
        self.gold = str(p.get("colors") or ("gold" if self.rng.random() < 0.5 else "rainbow")) == "gold"
        self.gl(glow=(0.08, 0.06, 0.05) if self.gold else (0.05, 0.05, 0.1), at=(0.5, 0.5), r=0.6)
        self.r.light((0.35, -1.0, -0.4), (0, 0, 0), 3.2, power=2.2)
        a = TAU * np.arange(self.N) / self.N
        self.pins = np.column_stack([self.R * np.cos(a), np.full(self.N, 0.05), self.R * np.sin(a)])
        self.m_ring = mesh(geo_torus(self.R, 0.045, 160, 16))
        self.m_pins = mesh(instances(BALL, self.pins, scale=np.full(self.N, 0.032)))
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
        r = self.r
        orbit(r, (0, 0.45, 0), 7.6, 0.2 + 0.16 * t, 0.62 + 0.3 * math.sin(t * 0.19), 36)
        self.floor(color=(0.05, 0.05, 0.06), rough=0.3, r0=3.5, r1=9)
        r.add(self.m_ring, T(0, 0.05, 0), **metal_kw("gold" if self.gold else "silver"))
        r.add(self.m_pins, **metal_kw("gold" if self.gold else "chrome"))
        r.draw(ctx)
        k = self._k(t)
        N = self.N
        i = np.arange(N)
        a0 = TAU * i / N
        a1 = TAU * ((i * k) % N) / N
        A = np.column_stack([self.R * np.cos(a0), np.full(N, 0.07), self.R * np.sin(a0)])
        B = np.column_stack([self.R * np.cos(a1), np.full(N, 0.07), self.R * np.sin(a1)])
        s = np.linspace(0, 1, self.NS)
        H = 0.42 * np.linalg.norm(B - A, axis=1)
        pts = A[:, None, :] + (B - A)[:, None, :] * s[None, :, None]
        pts[..., 1] += H[:, None] * np.sin(math.pi * s)[None, :]
        X, Y, Sc = r.to2d(pts.reshape(-1, 3))
        X, Y = X.reshape(N, -1), Y.reshape(N, -1)
        mirror = pts.copy()
        mirror[..., 1] *= -1
        Xm, Ym, _ = r.to2d(mirror.reshape(-1, 3))
        Xm, Ym = Xm.reshape(N, -1), Ym.reshape(N, -1)
        f = r.focal()
        lw = max(1.2, float(np.median(Sc)) * f * 0.006)
        ctx.save()
        ctx.set_operator(cairo.OPERATOR_ADD)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        groups = 12
        for (XX, YY, alpha, width) in ((Xm, Ym, 0.1, lw), (X, Y, 0.42, lw)):
            ctx.set_line_width(width)
            for g in range(groups):
                col = mix(GOLDS[3], GOLDS[2], g / groups) if self.gold else hsv(g / groups + 0.02 * t, 0.75, 1.0)
                ctx.new_path()
                for m in range(g, N, groups):
                    ctx.move_to(XX[m, 0], YY[m, 0])
                    for j in range(1, self.NS):
                        ctx.line_to(XX[m, j], YY[m, j])
                ctx.set_source_rgba(*col, alpha)
                ctx.stroke()
        ctx.restore()

    def hud(self):
        return f"× {self._k(getattr(self, '_t', 0.0)):.2f}"


SCENES = {
    "fractal_tree": FractalTree3D,
    "koch_snowflake": Koch3D,
    "dragon_curve": Dragon3D,
    "hilbert_curve": Hilbert3D,
    "golden_spiral": GoldenSpiral3D,
    "harmonograph": Harmonograph3D,
    "times_table": TimesTable3D,
}
