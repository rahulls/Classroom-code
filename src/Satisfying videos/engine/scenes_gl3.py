"""3D scenes rebuilt on the GPU (gl3d) after Rahul's suggestions (3 Dec 2026): cube wave with shining
balls dropping onto it, polished 3D pipes, a silver-and-gold gyroscope, morphing shapes made of
thousands of glossy beads, a 3D gravity funnel, and a 3D maze. Same scene names as the flat versions."""
import math

import numpy as np

from common import DH, DW, TAU, clamp01, ease_in_out, ease_out_back
from fx import GOLDS, hsv, soft_glow
from gl3d import (METALS, Rx, Ry, Rz, S, T, geo_box, geo_lathe, geo_sphere, geo_torus, instances, merge, mesh, transform)
from scenes import P
from scenes_3d import Pipes3D, _shape3d
from scenes_arcade import banner, confetti
from scenes_gl import MEL, GLScene, lighten, metal_kw
from scenes_gl2 import BALL, ROD, Dyn, orbit, rods

METAL_ORDER = ["chrome", "gold", "rose", "rainbow", "silver", "copper"]


def _rot3(M):
    return np.asarray(M)[:3, :3]


# =====================================================================================
# Cube wave with shining balls: glossy columns rise and fall in waves (radial, diagonal,
# spiral, ripple) and polished metal balls drop onto them, bounce and ride the waves.
# =====================================================================================

class CubeWave3D(GLScene):
    title = "Cube Wave"
    MODES = ["radial", "diagonal", "spiral", "ripple"]
    CELL, RB = 0.42, 0.16

    def setup(self):
        p = self.params
        rng = self.rng
        self.n = n = int(P(p, "grid", 11, 7, 15, int))
        self.gold = str(p.get("colors") or ("gold" if rng.random() < 0.45 else "palette")) == "gold"
        m0 = int(rng.integers(0, 4))
        k = max(1, min(4, int(self.dur // 15)))
        self.modes = [self.MODES[(m0 + i) % 4] for i in range(k)]
        self.sl = self.dur / k
        i, j = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
        self.i, self.j = i.ravel(), j.ravel()
        c = (n - 1) / 2
        self.c = c
        self.d = np.hypot(self.i - c, self.j - c)
        self.a = np.arctan2(self.j - c, self.i - c)
        self.half = c * self.CELL
        self.pos = np.column_stack([(self.i - c) * self.CELL, np.full(n * n, 0.1), (self.j - c) * self.CELL])
        self.w = 2.2
        self.prev = None
        self.cur = -1
        nb = int(P(p, "balls", 4, 1, 6, int))
        gap = max(3.5, (self.dur - 6) / max(1, nb))
        self.spawn = [(1.0 + q * gap, METAL_ORDER[q % len(METAL_ORDER)]) for q in range(nb) if 1.0 + q * gap < self.dur - 3]
        self.balls = []
        self.gl(glow=(0.09, 0.07, 0.05) if self.gold else (0.06, 0.06, 0.1), at=(0.5, 0.45), r=0.6)
        self.r.light((0.35, -1.0, -0.45), (0, 0.6, 0), self.half * 1.7 + 0.6, power=2.5)
        self.r.floor_y, self.r.ao_k = 0.0, 0.25
        self.col_geo = geo_box(self.CELL * 0.9, 0.2, self.CELL * 0.9, 0.04, 3)
        self.m_cols = Dyn()
        self.m_ball = mesh(geo_sphere(1.0, 40))
        self.cols = list(GOLDS) if self.gold else list(self.pal.colors[:8])
        self.last_snd = -9.0

    def _phase(self, mode):
        if mode == "radial":
            return self.d * 0.75
        if mode == "diagonal":
            return (self.i + self.j) * 0.45
        if mode == "spiral":
            return self.d * 0.5 + self.a
        return np.sin(self.i * 0.9) * 1.2 + np.cos(self.j * 0.9) * 1.2

    def _h(self, t):
        k = min(len(self.modes) - 1, int(t / self.sl))
        h = 0.5 + 0.5 * np.sin(self.w * t - self._phase(self.modes[k]))
        if k > 0 and t - k * self.sl < 1.5:
            u = ease_in_out((t - k * self.sl) / 1.5)
            h0 = 0.5 + 0.5 * np.sin(self.w * t - self._phase(self.modes[k - 1]))
            h = h0 + (h - h0) * u
        return h, k

    @staticmethod
    def _H(h):
        return 0.25 + 1.45 * h

    def _cell(self, x, z):
        ii = int(round(x / self.CELL + self.c))
        jj = int(round(z / self.CELL + self.c))
        return min(self.n - 1, max(0, ii)), min(self.n - 1, max(0, jj))

    def step(self, t, dt):
        h, k = self._h(t + dt)
        if k != self.cur:
            self.cur = k
            if t > 0:
                self.sound(t + dt, "whoosh", 1, 0.4)
        crest = h > 0.985
        if self.prev is not None:
            new = np.nonzero(crest & ~self.prev)[0]
            if len(new):
                rings = sorted(set(int(self.d[x] * 1.3) for x in new))
                for rr in rings[:2]:
                    self.sound(t + dt, "marimba", 3 + rr % 14, 0.32)
        self.prev = crest
        for ts, kind in self.spawn:
            if t < ts <= t + dt:
                x, z = self.rng.uniform(-self.half * 0.55, self.half * 0.55, 2)
                self.balls.append({"p": np.array([x, 4.2, z]), "v": np.zeros(3), "kind": kind})
                self.sound(ts, "whoosh", 2, 0.25)
        n_sub = 4
        hs = dt / n_sub
        for q in range(n_sub):
            tau = t + (q + 1) * hs
            Hn = self._H(self._h(tau)[0]).reshape(self.n, self.n)
            Ho = self._H(self._h(tau - hs)[0]).reshape(self.n, self.n)
            for b in self.balls:
                p, v = b["p"], b["v"]
                v[1] -= 9.8 * hs
                p += v * hs
                for ax in (0, 2):
                    lim = self.half + self.CELL * 0.3
                    if abs(p[ax]) > lim:
                        p[ax] = math.copysign(lim, p[ax])
                        v[ax] *= -0.7
                ii, jj = self._cell(p[0], p[2])
                top = Hn[ii, jj]
                if p[1] - self.RB < top:
                    vc = (Hn[ii, jj] - Ho[ii, jj]) / hs
                    rel = v[1] - vc
                    p[1] = top + self.RB
                    if rel < 0:
                        v[1] = vc - rel * 0.62
                        if -rel > 1.0 and tau - self.last_snd > 0.09:
                            self.last_snd = tau
                            self.sound(tau, "marimba", 4 + MEL[(ii * 3 + jj) % len(MEL)] + int(top * 3), min(0.5, 0.12 + 0.06 * -rel),
                                       x=960 + p[0] * 250)
                    gx = (Hn[min(self.n - 1, ii + 1), jj] - Hn[max(0, ii - 1), jj]) / (2 * self.CELL)
                    gz = (Hn[ii, min(self.n - 1, jj + 1)] - Hn[ii, max(0, jj - 1)]) / (2 * self.CELL)
                    v[0] -= gx * 6.0 * hs
                    v[2] -= gz * 6.0 * hs
                    v[0] *= 1 - 0.4 * hs
                    v[2] *= 1 - 0.4 * hs
            for a in range(len(self.balls)):
                for c in range(a + 1, len(self.balls)):
                    A, B = self.balls[a], self.balls[c]
                    d = B["p"] - A["p"]
                    L = float(np.linalg.norm(d))
                    if 1e-6 < L < 2 * self.RB:
                        nrm = d / L
                        A["p"] -= nrm * (2 * self.RB - L) / 2
                        B["p"] += nrm * (2 * self.RB - L) / 2
                        va, vb = np.dot(A["v"], nrm), np.dot(B["v"], nrm)
                        if va - vb > 0:
                            A["v"] += (vb - va) * nrm
                            B["v"] += (va - vb) * nrm
                            if tau - self.last_snd > 0.09:
                                self.last_snd = tau
                                self.sound(tau, "glass", 12, 0.25)

    def draw(self, ctx, t):
        r = self.r
        h, _ = self._h(t)
        span = self.n * self.CELL
        orbit(r, (0, 0.5, 0), span * 1.75 + 1.8, 0.75 + 0.1 * t, 0.6 + 0.1 * math.sin(t * 0.2), 34)
        self.floor(r0=span * 0.9, r1=span * 2.2)
        H = self._H(h)
        geo = instances(self.col_geo, self.pos, lift=H - 0.2, uv=np.column_stack([h * 0.9 + 0.05, np.zeros(len(h))]))
        if self.gold:
            r.add(self.m_cols(geo), color=(1, 1, 1), metal=1.0, rough=0.2, pattern=10, cols=self.cols)
        else:
            r.add(self.m_cols(geo), color=(1, 1, 1), metal=0.0, rough=0.22, pattern=10, cols=self.cols)
        tips = []
        for b in self.balls:
            r.add(self.m_ball, T(*b["p"]) @ S(self.RB), **metal_kw(b["kind"], int(t)))
            tips.append(b["p"] + np.array([-0.05, 0.1, 0.06]))
        r.draw(ctx)
        self.glints(ctx, tips, t, size=20, rate=0.9)

    def hud(self):
        return None


# =====================================================================================
# 3D pipes, polished: real chrome / gold / copper (or glossy colour) pipes grow through a 3D grid,
# turning corners with ball joints, casting shadows, while the camera circles the cube.
# =====================================================================================

CYL_Y = ROD
CYL_X = transform(ROD, Rz(math.pi / 2))
CYL_Z = transform(ROD, Rx(math.pi / 2))
CYLS = [CYL_X, CYL_Y, CYL_Z]


class PipesGL(Pipes3D, GLScene):
    title = "3D Pipes"
    SP, PR = 0.42, 0.12

    def setup(self):
        Pipes3D.setup(self)
        self.gl(glow=(0.06, 0.06, 0.09), at=(0.5, 0.45), r=0.6)
        span = (self.G - 1) * self.SP
        self.r.light((0.35, -1.0, -0.45), (0, -0.2, 0), span * 0.95 + 0.6, power=2.4)
        self.mats = ["gold", "chrome", "copper", "rose", "brass", "silver"] if self.metal else None
        self.dyn = [Dyn() for _ in range(6)]

    def _kw(self, m):
        if self.metal:
            return metal_kw(self.mats[m])
        return dict(color=lighten(self.pal.color(m), 0.05), metal=0.0, rough=0.16)

    def draw(self, ctx, t):
        r = self.r
        G, sp = self.G, self.SP
        span = (G - 1) * sp
        orbit(r, (0, 0, 0), span * 2.05 + 1.5, 0.6 + 0.17 * t, 0.38 + 0.2 * math.sin(t * 0.2), 34)
        self.floor(y=-span / 2 - 0.55, r0=span * 1.1, r1=span * 2.6)
        if self.cur < 0:
            r.draw(ctx)
            return
        r0, r1 = self.rounds[self.cur]
        a = clamp01(min((t - r0) / 0.5, (r1 - t) / 1.2))
        off = (G - 1) / 2
        nm = 6
        parts = [[] for _ in range(nm)]
        if self.segs:
            P0 = (np.array([s[0] for s in self.segs], float) - off) * sp
            P1 = (np.array([s[1] for s in self.segs], float) - off) * sp
            u = np.clip((t - np.array([s[3] for s in self.segs])) / (1 / self.speed), 0, 1)
            P1 = P0 + (P1 - P0) * u[:, None]
            ci = np.array([s[2] for s in self.segs]) % nm
            ax = np.argmax(np.abs(np.array([s[1] for s in self.segs]) - np.array([s[0] for s in self.segs])), axis=1)
            L = np.linalg.norm(P1 - P0, axis=1)
            for m in range(nm):
                for k in range(3):
                    sel = (ci == m) & (ax == k) & (L > 1e-4)
                    if sel.any():
                        sc = np.full((sel.sum(), 3), self.PR)
                        sc[:, 1] = L[sel]
                        geo = CYLS[k]
                        if k == 0:
                            sc = sc[:, [1, 0, 2]]
                        elif k == 2:
                            sc = sc[:, [0, 2, 1]]
                        parts[m].append(instances(geo, (P0[sel] + P1[sel]) / 2, scale=sc))
        if self.joints:
            J = (np.array([j[0] for j in self.joints], float) - off) * sp
            cj = np.array([j[1] for j in self.joints]) % nm
            on = np.array([j[2] <= t for j in self.joints])
            for m in range(nm):
                sel = (cj == m) & on
                if sel.any():
                    parts[m].append(instances(BALL, J[sel], scale=np.full(sel.sum(), self.PR * 1.3)))
        tips = []
        for m in range(nm):
            if parts[m]:
                r.add(self.dyn[m](merge(parts[m])), alpha=a, **self._kw(m))
        if self.joints and a > 0.5:
            J = (np.array([j[0] for j in self.joints[-12:]], float) - off) * sp
            tips = list(J + np.array([-0.06, 0.12, 0.08]))
        r.draw(ctx)
        self.glints(ctx, tips[::3], t, size=20, rate=0.8)


# =====================================================================================
# Silver & gold gyroscope: nested rings, alternately silver and gold, each spinning on its own
# pivot inside the one around it (a real gimbal), a glowing gold core, the camera circling in 3D.
# =====================================================================================

class Gyroscope3D(GLScene):
    title = "Golden Gyroscope"

    def setup(self):
        p = self.params
        rng = self.rng
        self.n = n = int(P(p, "rings", 6, 3, 9, int))
        self.Rs = np.linspace(2.05, 0.78, n)
        self.rs = np.linspace(0.085, 0.05, n)
        self.spd = rng.uniform(0.35, 0.95, n) * np.where(rng.random(n) < 0.5, -1, 1)
        self.ph = rng.uniform(0, TAU, n)
        first = str(p.get("colors") or "gold")
        self.mat = [("gold" if (k % 2 == 0) == (first != "silver") else "silver") for k in range(n)]
        self.gl(glow=(0.1, 0.08, 0.05), at=(0.5, 0.45), r=0.6)
        self.r.light((0.4, -1.0, -0.35), (0, -0.4, 0), 3.2, power=2.4)
        self.r.studio(top=(0.42, 0.42, 0.46), horizon=(0.5, 0.48, 0.47), ground=(0.14, 0.12, 0.12), boxes=3.0)
        self.r.exposure = 1.22
        self.m_rings = [mesh(geo_torus(self.Rs[k], self.rs[k], 128, 18)) for k in range(n)]
        self.m_core = mesh(geo_sphere(1.0, 48))
        self.floor_y = -self.Rs[0] - 0.75
        base = geo_lathe([0.0, 0.62, 0.66, 0.62, 0.14, 0.1, 0.0], [0.0, 0.0, 0.05, 0.12, 0.18, 0.3, 0.3], 64)
        self.m_base = mesh(base)
        self.m_post = mesh(ROD)
        self.pins = Dyn()
        self.prev = np.zeros(n)

    def _frames(self, t):
        out = []
        O = Ry(self.ph[0] + self.spd[0] * t) @ Rx(math.pi / 2)
        out.append(O)
        for k in range(1, self.n):
            a = self.ph[k] + self.spd[k] * t
            O = O @ (Rx(a) if k % 2 else Rz(a))
            out.append(O)
        return out

    def step(self, t, dt):
        F = self._frames(t + dt)
        for k, O in enumerate(F):
            face = abs(O[1, 1])
            if face > 0.985 and self.prev[k] <= 0.985:
                self.sound(t + dt, "bell", 3 + 2 * k, 0.4)
                self.sound(t + dt, "glass", 10 + k, 0.18)
            if face < 0.06 and self.prev[k] >= 0.06:
                self.sound(t + dt, "pluck", 8 + 2 * k, 0.26)
            self.prev[k] = face

    def draw(self, ctx, t):
        r = self.r
        orbit(r, (0, -0.15, 0), 9.3, 0.25 * t + 0.4, 0.3 + 0.3 * math.sin(t * 0.17), 34)
        fy = self.floor_y
        self.floor(y=fy, r0=4.0, r1=10)
        r.add(self.m_base, T(0, fy, 0), **metal_kw("gold" if self.mat[0] == "silver" else "silver"))
        R0 = self.Rs[0]
        lo, hi = fy + 0.28, -R0 - self.rs[0] * 0.5
        r.add(self.m_post, T(0, (lo + hi) / 2, 0) @ S(0.05, hi - lo, 0.05), **metal_kw("chrome"))
        r.add(self.m_post, T(0, R0 + 0.1, 0) @ S(0.05, 0.2, 0.05), **metal_kw("chrome"))
        F = self._frames(t)
        A, B = [], []
        for k, O in enumerate(F):
            r.add(self.m_rings[k], O, **metal_kw(self.mat[k]))
            if k:
                ax = np.array([1.0, 0, 0]) if k % 2 else np.array([0, 0, 1.0])
                Op = _rot3(F[k - 1])
                for sgn in (1, -1):
                    A.append(Op @ (ax * sgn * (self.Rs[k] + self.rs[k] * 0.5)))
                    B.append(Op @ (ax * sgn * (self.Rs[k - 1] - self.rs[k - 1] * 0.5)))
        if A:
            r.add(self.pins(rods(A, B, 0.028)), **metal_kw("chrome"))
        pulse = 0.5 + 0.5 * math.sin(t * 2.0)
        r.add(self.m_core, S(0.42), color=METALS["gold"][0], metal=1.0, rough=0.12, emit=(0.32 + 0.2 * pulse, 0.2 + 0.12 * pulse, 0.04))
        r.draw(ctx)
        X, Y, _ = r.to2d(np.zeros((1, 3)))
        soft_glow(ctx, X[0], Y[0], 170, (1.0, 0.8, 0.3), 0.18 + 0.1 * pulse)
        pts = []
        for k, O in enumerate(F[: min(3, self.n)]):
            ang = t * 0.6 + k * 2.1
            pts.append(O[:3, :3] @ np.array([self.Rs[k] * math.cos(ang), 0, self.Rs[k] * math.sin(ang)]))
        self.glints(ctx, pts, t, size=24, rate=0.8)

    def hud(self):
        return None


# =====================================================================================
# Morphing shapes made of thousands of glossy beads: sphere, cube, torus, helix, star, galaxy;
# the cloud fills the screen while the camera flies round it.
# =====================================================================================

class Morph3DGL(GLScene):
    title = "Morphing Shapes"

    def setup(self):
        p = self.params
        self.n = n = int(P(p, "points", 2600, 300, 4000, int))
        kinds = ["sphere", "cube", "torus", "helix", "star", "galaxy"]
        k = max(2, min(6, int(self.dur // 8)))
        first = int(self.rng.integers(0, 6))
        self.kinds = [kinds[(first + i) % 6] for i in range(k)]
        self.shapes = [_shape3d(kd, n, self.rng) * 1.95 for kd in self.kinds]
        self.sl = self.dur / k
        self.uv = np.column_stack([np.linspace(0, 0.85, n), np.zeros(n)])
        self.bead = geo_sphere(0.036 * (2600 / n) ** (1 / 3), 8)
        self.gl(glow=(0.07, 0.05, 0.1), at=(0.5, 0.5), r=0.65)
        self.r.light((0.3, -1.0, -0.5), (0, 0, 0), 3.0, power=2.4)
        self.dyn = Dyn()
        self.still = {}
        self.m = -1

    def _pts(self, t):
        k = min(len(self.shapes) - 1, int(t / self.sl))
        lt = t - k * self.sl
        mt = self.sl * 0.35
        if k + 1 < len(self.shapes) and lt > self.sl - mt:
            u = ease_in_out((lt - (self.sl - mt)) / mt)
            return self.shapes[k] * (1 - u) + self.shapes[k + 1] * u, k, u
        return self.shapes[k], k, 0.0

    def step(self, t, dt):
        k = min(len(self.shapes) - 1, int((t + dt) / self.sl))
        lt = t + dt - k * self.sl
        mt = self.sl * 0.35
        if int((t + dt) / 0.7) != int(t / 0.7):
            self.sound(t + dt, "glass", 10 + int((t + dt) / 0.7) % 7, 0.16)
        if k + 1 < len(self.shapes) and lt > self.sl - mt and self.m != k:
            self.m = k
            self.sound(t + dt, "whoosh", 1, 0.45)
            end = (k + 1) * self.sl
            for j, s in enumerate((7, 9, 11)):
                self.sound(end + j * 0.06, "bell", s + k % 4, 0.38)

    def draw(self, ctx, t):
        r = self.r
        orbit(r, (0, 0, 0), 7.0, 0.35 * t, 0.15 + 0.32 * math.sin(t * 0.25), 34)
        pts, k, u = self._pts(t)
        if u == 0:
            if k not in self.still:
                self.still = {k: mesh(instances(self.bead, pts, uv=self.uv))}
            m = self.still[k]
        else:
            m = self.dyn(instances(self.bead, pts, uv=self.uv))
        r.add(m, color=(1, 1, 1), metal=0.25, rough=0.2, pattern=10,
              pp=(0.1, 0, 0, 0), pq=(1.0, 0.03 * t, 0, 0), cast=False)
        r.draw(ctx)
        if u == 0:
            sel = (np.arange(6) * 397 + int(t * 1.5) * 131) % self.n
            self.glints(ctx, pts[sel], t, size=16, rate=1.0)

    def hud(self):
        return None


# =====================================================================================
# 3D gravity funnel: gold coins roll round and round a polished funnel, spiralling faster and
# faster until they drop into the hole (or glossy marbles). Camera circles and tilts.
# =====================================================================================

class CoinFunnel3D(GLScene):
    title = "Gravity Funnel"
    R, R0 = 3.0, 0.32

    def setup(self):
        p = self.params
        rng = self.rng
        kind = str(p.get("items") or rng.choice(["coins", "marbles"]))
        self.coins = kind != "marbles"
        target = int(P(p, "count", 34, 10, 70, int))
        gap = 11.0 / target
        sp, t = [], 0.0
        while t < self.dur - 2.5:
            sp.append((t, float(rng.uniform(0, TAU)), float(rng.uniform(7, 15)), float(rng.uniform(0.6, 1.0))))
            t += float(rng.exponential(gap)) if t > 1.5 else gap * 0.5
        R15, r15 = self.R ** 1.5, self.R0 ** 1.5
        self.ts = np.array([s[0] for s in sp])
        self.th0 = np.array([s[1] for s in sp])
        self.w0 = np.array([s[3] for s in sp])
        self.a = np.array([(R15 - r15) / (1.5 * s[2]) for s in sp])
        self.tdrop = self.ts + np.array([s[2] for s in sp])
        self.metal_u = (np.arange(len(sp)) % 4) / 3.0
        self.done = 0
        self.flash = -10.0
        self.gl(glow=(0.08, 0.06, 0.05), at=(0.5, 0.5), r=0.6)
        self.r.light((0.35, -1.0, -0.4), (0, -1.0, 0), 3.6, power=2.4)
        self.r.exposure = 1.1
        self.r.studio(top=(0.36, 0.36, 0.4), horizon=(0.3, 0.29, 0.31), ground=(0.08, 0.07, 0.08), boxes=2.4)
        rr = self.R0 + (self.R - self.R0) * np.linspace(0, 1, 70) ** 1.6
        rr = np.concatenate([rr, [self.R + 0.28]])
        yy = self._y(rr)
        yy[-1] = 0.0
        self.m_funnel = mesh(geo_lathe(rr[::-1], yy[::-1], 128))  # rim -> hole, so the normals face up/in
        self.m_hole = mesh(geo_lathe([self.R0, self.R0, 0.0], [self._y(self.R0), self._y(self.R0) - 0.5, self._y(self.R0) - 0.5], 64))
        self.m_rim = mesh(geo_torus(self.R + 0.28, 0.07, 128, 16))
        self.m_lip = mesh(geo_torus(self.R0, 0.03, 64, 12))
        prof = [0.0, 0.17, 0.18, 0.18, 0.17, 0.0]
        ys = [-0.022, -0.022, -0.014, 0.014, 0.022, 0.022]
        self.coin = geo_lathe(prof, ys, 40)
        self.marble = geo_sphere(0.13, 24)
        self.dyn = Dyn()
        base = self.pal.color(0)
        self.funnel_col = (0.12, 0.14, 0.32) if self.coins else tuple(c * 0.6 + 0.05 for c in base)
        self.cols = [METALS["gold"][0], METALS["gold"][0], METALS["rose"][0], METALS["silver"][0]] if self.coins else list(self.pal.colors[:8])

    def _y(self, r):
        r = np.asarray(r, float)
        return -0.6 * np.maximum(self.R / r - 1, 0) ** 0.72

    def _dy(self, r):
        e = 1e-3
        return (self._y(r + e) - self._y(r - e)) / (2 * e)

    def _pos(self, i, t):
        tau = np.clip(t - self.ts[i], 0, None)
        R15 = self.R ** 1.5
        q = np.clip(1 - 1.5 * self.a[i] * tau / R15, 1e-4, 1)
        r = self.R * q ** (2 / 3)
        th = self.th0[i] - self.w0[i] * R15 / (1.5 * self.a[i]) * np.log(q)
        return np.maximum(r, self.R0), th

    def step(self, t, dt):
        for i in np.nonzero((self.tdrop > t) & (self.tdrop <= t + dt))[0]:
            self.done += 1
            self.flash = self.tdrop[i]
            self.sound(self.tdrop[i], "glass", 6 + (i * 7) % 12, 0.5)
            self.sound(self.tdrop[i], "tick", 15, 0.25)
        for i in np.nonzero((self.ts > t) & (self.ts <= t + dt))[0]:
            self.sound(self.ts[i], "pluck", 10 + (i % 5), 0.16, x=960 + 400 * math.cos(self.th0[i]))

    def draw(self, ctx, t):
        r = self.r
        orbit(r, (0, -0.9, 0), 9.6, 0.15 * t, 0.82 + 0.14 * math.sin(t * 0.2), 34)
        r.add(self.m_funnel, color=self.funnel_col, metal=0.0, rough=0.4, pattern=1, pp=(46, 0, 0, 0))
        r.add(self.m_hole, color=(0.0, 0.0, 0.0), metal=0.0, rough=0.9, cast=False)
        r.add(self.m_rim, **metal_kw("gold" if self.coins else "chrome"))
        f = clamp01(1 - (t - self.flash) / 0.35)
        r.add(self.m_lip, T(0, float(self._y(self.R0)), 0), color=(1.0, 0.85, 0.4), metal=1.0, rough=0.2, emit=(0.6 * f, 0.45 * f, 0.15 * f))
        alive = np.nonzero((self.ts <= t) & (self.tdrop > t))[0]
        if len(alive):
            rr, th = self._pos(alive, t)
            er = np.column_stack([np.cos(th), np.zeros(len(th)), np.sin(th)])
            et = np.column_stack([-np.sin(th), np.zeros(len(th)), np.cos(th)])
            y = self._y(rr)
            dy = self._dy(rr)
            nrm = -dy[:, None] * er + np.array([0.0, 1.0, 0.0])
            nrm /= np.linalg.norm(nrm, axis=1, keepdims=True)
            contact = er * rr[:, None] + np.column_stack([np.zeros(len(y)), y, np.zeros(len(y))])
            grow = np.clip((t - self.ts[alive]) / 0.3, 0.05, 1.0)
            uv = np.column_stack([self.metal_u[alive] if self.coins else (alive % 8) / 7.0, np.zeros(len(alive))])
            if self.coins:
                up = nrm * math.cos(0.22) - er * math.sin(0.22)
                up /= np.linalg.norm(up, axis=1, keepdims=True)
                ax = np.cross(et, up)
                ax /= np.linalg.norm(ax, axis=1, keepdims=True)
                z = np.cross(et, ax)
                rot = np.stack([et, ax, z], axis=2)
                centre = contact + up * 0.18 * grow[:, None]
                geo = instances(self.coin, centre, scale=grow, rot=rot, uv=uv)
                r.add(self.dyn(geo), color=(1, 1, 1), metal=1.0, rough=0.16, pattern=10, cols=self.cols)
            else:
                centre = contact + nrm * 0.13 * grow[:, None]
                geo = instances(self.marble, centre, scale=grow, uv=uv)
                r.add(self.dyn(geo), color=(1, 1, 1), metal=0.0, rough=0.08, pattern=10, cols=self.cols, pp=(0.04, 0, 0, 0))
        r.draw(ctx)
        X, Y, _ = r.to2d(np.array([[0.0, float(self._y(self.R0)), 0.0]]))
        soft_glow(ctx, X[0], Y[0], 120, (1.0, 0.8, 0.35), 0.12 + 0.45 * f)

    def hud(self):
        return f"In the hole: {self.done}"


# =====================================================================================
# 3D maze: a field of glossy blocks; paths sink into the floor as the maze is carved, a rainbow
# flood spreads from the start, then a chrome ball rolls the shortest way out. Camera sweeps over.
# =====================================================================================

class Maze3D(GLScene):
    title = "Maze Build & Solve"
    B = 0.17
    WALL = 0.24

    def setup(self):
        p = self.params
        rng = self.rng
        cell = P(p, "cell", 44, 26, 80) * 1.5
        C = self.C = int(1760 // cell)
        R = self.R = int(940 // cell)
        seen = np.zeros((R, C), bool)
        stack = [(0, 0)]
        seen[0, 0] = True
        carve = []
        adj = {(0, 0): []}
        while stack:
            r_, c_ = stack[-1]
            nb = [(r_ + dr, c_ + dc) for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)) if 0 <= r_ + dr < R and 0 <= c_ + dc < C and not seen[r_ + dr, c_ + dc]]
            if nb:
                q = nb[int(rng.integers(0, len(nb)))]
                seen[q] = True
                carve.append(((r_, c_), q))
                adj.setdefault((r_, c_), []).append(q)
                adj.setdefault(q, []).append((r_, c_))
                stack.append(q)
            else:
                stack.pop()
        dist = {(0, 0): 0}
        order = [(0, 0)]
        prev = {}
        for cur in order:
            for q in adj.get(cur, []):
                if q not in dist:
                    dist[q] = dist[cur] + 1
                    prev[q] = cur
                    order.append(q)
        end = (R - 1, C - 1)
        path = [end]
        while path[-1] != (0, 0):
            path.append(prev[path[-1]])
        path = path[::-1]
        self.maxd = max(dist.values())
        d = self.dur
        self.t_carve = (0.4, d * 0.45)
        self.t_flood = (d * 0.47, d * 0.67)
        self.t_path = (d * 0.69, d * 0.88)
        H, W = 2 * R + 1, 2 * C + 1
        self.H, self.W = H, W
        inf = 1e9
        self.sink = np.full((H, W), inf)
        self.fd = np.full((H, W), -1.0)
        self.pathi = np.full((H, W), -1.0)
        self.sink[1, 1] = self.t_carve[0]
        self.fd[1, 1] = 0
        span = self.t_carve[1] - self.t_carve[0]
        for j, (a, b) in enumerate(carve):
            tc = self.t_carve[0] + (j + 1) / len(carve) * span
            mr, mc = a[0] + b[0] + 1, a[1] + b[1] + 1
            self.sink[mr, mc] = tc
            self.sink[2 * b[0] + 1, 2 * b[1] + 1] = tc
            self.fd[2 * b[0] + 1, 2 * b[1] + 1] = dist[b]
            self.fd[mr, mc] = (dist[a] + dist[b]) / 2
        self.lpath = []
        for i, (a) in enumerate(path):
            self.lpath.append((2 * a[0] + 1, 2 * a[1] + 1))
            if i + 1 < len(path):
                b = path[i + 1]
                self.lpath.append((a[0] + b[0] + 1, a[1] + b[1] + 1))
        for i, (rr, cc) in enumerate(self.lpath):
            self.pathi[rr, cc] = i
        self.carve_n = len(carve)
        rr, cc = np.meshgrid(np.arange(H), np.arange(W), indexing="ij")
        self.rr, self.cc = rr.ravel(), cc.ravel()
        self.xz = np.column_stack([(self.cc - (W - 1) / 2) * self.B, np.full(H * W, 0.02), (self.rr - (H - 1) / 2) * self.B])
        self.tile = geo_box(self.B * 0.97, 0.04, self.B * 0.97)
        self.cols = [lighten(self.pal.color(0), 0.72), (0.08, 0.08, 0.1), (1.0, 0.8, 0.32),
                     (1.0, 0.3, 0.3), (1.0, 0.85, 0.25), (0.3, 0.95, 0.45), (0.25, 0.75, 1.0), (0.7, 0.4, 1.0)]
        self.gl(glow=(0.06, 0.06, 0.09), at=(0.5, 0.45), r=0.6)
        self.r.light((0.3, -1.0, -0.55), (0, 0, 0), W * self.B * 0.6, power=2.4)
        self.r.floor_y, self.r.ao_k = 0.0, 0.15
        self.dyn = Dyn()
        self.m_ball = mesh(geo_sphere(1.0, 32))
        self.k_carve, self.k_flood, self.k_path = 0, -1, 0
        self.path_cells = path
        self.solved = None

    def _u(self, span, t):
        return clamp01((t - span[0]) / (span[1] - span[0]))

    def step(self, t, dt):
        k = int(self._u(self.t_carve, t + dt) * self.carve_n)
        if k > self.k_carve:
            stp = max(1, self.carve_n // int(10 * (self.t_carve[1] - self.t_carve[0])))
            for j in range(self.k_carve, k):
                if j % stp == 0:
                    self.sound(t + dt, "tick", 10 + j % 10, 0.22)
            self.k_carve = k
        f = int(self._u(self.t_flood, t + dt) * self.maxd)
        if f > self.k_flood and t + dt > self.t_flood[0]:
            stepd = max(1, self.maxd // 40)
            for j in range(self.k_flood + 1, f + 1):
                if j % stepd == 0:
                    self.sound(t + dt, "marimba", 3 + (j // stepd) % 15, 0.28)
            self.k_flood = f
        n = len(self.lpath) - 1
        pth = int(self._u(self.t_path, t + dt) * n)
        if pth > self.k_path:
            for j in range(self.k_path + 1, pth + 1):
                if j % 4 == 0:
                    self.sound(t + dt, "pluck", 6 + (j // 4) % 12, 0.36)
            self.k_path = pth
            if pth == n and self.solved is None:
                self.solved = t + dt
                for j, s in enumerate((8, 10, 12, 15, 17)):
                    self.sound(t + dt + j * 0.08, "bell", s, 0.42)
                confetti(self, t + dt, self._world(self.lpath[-1]) + np.array([0, 0.3, 0]), n=50, spread=2.0)

    def _world(self, rc):
        return np.array([(rc[1] - (self.W - 1) / 2) * self.B, 0.0, (rc[0] - (self.H - 1) / 2) * self.B])

    def draw(self, ctx, t):
        r = self.r
        width = self.W * self.B
        orbit(r, (0, 0, 0.1), width * 0.98 + 1.2, 0.28 * math.sin(t * 0.1), 1.12 + 0.1 * math.sin(t * 0.13), 38)
        self.floor(r0=width * 0.7, r1=width * 1.6, y=-0.002)
        sink = self.sink.ravel()
        u = np.clip((t - sink) / 0.3, 0, 1)
        h = self.WALL * (1 - ease_in_out_arr(u)) + 0.04 * ease_in_out_arr(u)
        col = np.zeros(len(h))
        glow = np.zeros(len(h))
        sunk = u >= 1
        col[sunk] = 1 / 7
        fd = self.fd.ravel()
        if t > self.t_flood[0]:
            front = self._u(self.t_flood, t) * self.maxd
            fl = sunk & (fd >= 0) & (fd <= front)
            col[fl] = 3 / 7 + (fd[fl] / max(1, self.maxd)) * (4 / 7)
            glow[fl] = np.clip(1 - (front - fd[fl]) / 4, 0, 1) * 0.8
        pi = self.pathi.ravel()
        n = len(self.lpath) - 1
        if t > self.t_path[0]:
            pos = self._u(self.t_path, t) * n
            on = (pi >= 0) & (pi <= pos)
            col[on] = 2 / 7
            glow[on] = 0.5 + 0.5 * np.clip(1 - (pos - pi[on]) / 6, 0, 1)
            h[on] = 0.06
        geo = instances(self.tile, self.xz, lift=h - 0.04, uv=np.column_stack([col, glow]))
        r.add(self.dyn(geo), color=(1, 1, 1), metal=0.0, rough=0.3, pattern=10, cols=self.cols, pp=(0.0, 0.6, 0, 0))
        tips = []
        if t > self.t_path[0] - 0.4:
            pos = self._u(self.t_path, t) * n
            i = min(n - 1, int(pos))
            fr = pos - i
            a, b = self._world(self.lpath[i]), self._world(self.lpath[i + 1])
            pball = a + (b - a) * fr + np.array([0, 0.06 + 0.065 + 0.02 * abs(math.sin(pos * math.pi)), 0])
            r.add(self.m_ball, T(*pball) @ S(0.065), color=METALS["chrome"][0], metal=1.0, rough=0.06)
            tips.append(pball + np.array([-0.02, 0.04, 0.02]))
        r.draw(ctx)
        self.fx.draw(ctx, r, t)
        self.glints(ctx, tips, t, size=18, rate=1.2)
        if self.solved is not None:
            banner(ctx, "SOLVED!", t - self.solved, y=300, size=110)

    def hud(self):
        return None


def ease_in_out_arr(u):
    return u * u * (3 - 2 * u)


SCENES = {
    "cube_wave": CubeWave3D,
    "pipes_3d": PipesGL,
    "gyroscope": Gyroscope3D,
    "morph_3d": Morph3DGL,
    "coin_funnel": CoinFunnel3D,
    "maze": Maze3D,
}
