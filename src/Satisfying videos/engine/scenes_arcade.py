"""Self-playing arcade games that end perfectly (classic genre mechanics, our own glossy 3D look):
brick breaker, a snake that fills the whole board, falling blocks clearing lines, a stack tower.
Rendered with gl3d (scenes_gl.GLScene). Every game is played out in advance or steered so it always
reaches its satisfying finish inside the scene's time."""
import math
from collections import deque

import numpy as np

from common import DW, TAU, clamp01, text
from fx import glow_stroke, hsv, soft_glow
from gl3d import METALS, Rx, Rz, S, T, geo_box, geo_sphere, mesh
from scenes import P
from scenes_gl import MEL, GLScene, eo, lighten, sm


def banner(ctx, msg, age, rgb=(1.0, 0.86, 0.3), y=430, size=124, life=2.4):
    """A big arcade message that pops in and fades out."""
    if age < 0 or age > life:
        return
    s = max(0.01, eo(age / 0.3) * (1 + 0.12 * math.sin(clamp01(age / 0.3) * math.pi)))
    a = min(1.0, (life - age) / 0.5)
    ctx.save()
    ctx.translate(DW / 2, y)
    ctx.scale(s, s)
    soft_glow(ctx, 0, 0, size * 3.0, rgb, 0.2 * a)
    text(ctx, msg, 0, 0, size, rgb, a=a, outline=((0.07, 0.04, 0.12), size * 0.14))
    ctx.restore()


def confetti(scene, t, centre, n=40, spread=3.0):
    for i in range(n):
        c = scene.pal.color(i)
        v = (scene.rng.uniform(-spread, spread), scene.rng.uniform(2.5, 6.0), scene.rng.uniform(-spread, spread) * 0.6)
        scene.fx.emit(t, centre, v, scene.rng.uniform(1.0, 1.8), c, 0.05, "crumb")


# =====================================================================================
# Brick breaker: a chrome ball (later three) clears every brick; the paddle aims each shot at the
# bricks that are left, so combos ring up a rising scale. Layouts: full wall, heart, diamond…
# =====================================================================================

class BrickBreaker(GLScene):
    title = "Brick Breaker"
    LAYOUTS = ["full", "heart", "diamond", "waves", "pyramid"]
    W, H, COLS, ROWS = 9.0, 10.0, 10, 8
    BR = 0.13

    def setup(self):
        p = self.params
        self.speed0 = P(p, "speed", 9.5, 5, 14)
        self.Tl = max(16.0, self.dur / max(1, round(self.dur / 30)) - 3.0)  # seconds to clear one level
        l0 = str(p.get("layout") or self.rng.choice(self.LAYOUTS))
        i0 = self.LAYOUTS.index(l0) if l0 in self.LAYOUTS else 0
        self.layouts = [self.LAYOUTS[(i0 + i) % len(self.LAYOUTS)] for i in range(12)]
        self.gl(glow=(0.06, 0.05, 0.1), at=(0.5, 0.4), r=0.6)
        r = self.r
        r.light((0.3, -1.0, -0.6), (0, 0, 0), 8.0, power=2.4)
        self.m_brick = mesh(geo_box(0.82, 0.3, 0.38, 0.07))
        self.m_ball = mesh(geo_sphere(1.0, 32))
        self.m_paddle = mesh(geo_box(1.7, 0.26, 0.3, 0.12))
        self.m_unit = mesh(geo_box(1, 1, 1))
        self.pz, self.pw, self.px = 4.4, 1.7, 0.0
        self.level, self.score, self.combo = -1, 0, 0
        self.phase, self.cleared_at, self.shield_at = "play", -9.0, -9.0
        self.sweep = 0.0
        self._new_level(0.0)

    def _mask(self, name, rr, c):
        if name == "heart":
            X, Y = (c - 4.5) / 4.6, (3.0 - rr) / 3.4 + 0.2
            return (X * X + Y * Y - 1) ** 3 - X * X * Y ** 3 <= 0
        if name == "diamond":
            return abs(c - 4.5) / 5.2 + abs(rr - 3.5) / 4.2 <= 1
        if name == "waves":
            return rr < 4.2 + 3.0 * math.sin(c / 9 * TAU)
        if name == "pyramid":
            return abs(c - 4.5) < rr * 0.72 + 0.8
        return True

    def _new_level(self, t):
        self.level += 1
        name = self.layouts[self.level % len(self.layouts)]
        bx, bz, cols, hp, gold = [], [], [], [], []
        for rr in range(self.ROWS):
            for c in range(self.COLS):
                if not self._mask(name, rr, c):
                    continue
                bx.append(-self.W / 2 + (c + 0.5) * 0.9)
                bz.append(-self.H / 2 + 0.8 + rr * 0.46)
                g = self.rng.random() < 0.1
                gold.append(g)
                hp.append(2 if g else 1)
                cols.append(METALS["gold"][0] if g else lighten(self.pal.at(rr / (self.ROWS - 1)), 0.08))
        self.bx, self.bz = np.array(bx), np.array(bz)
        self.alive = np.ones(len(bx), bool)
        self.hp = np.array(hp)
        self.gold = np.array(gold)
        self.bcol = cols
        self.broke = np.full(len(bx), -9.0)
        self.total = len(bx)
        self.extra = 0
        self.balls = []
        self._launch(t)
        self._launch(t)
        self.phase = "play"
        self.level_at = t

    def _launch(self, t):
        a = math.radians(self.rng.uniform(-28, 28))
        self.balls.append([self.px, self.pz - 0.35, math.sin(a) * self.speed0, -math.cos(a) * self.speed0])

    def _pop(self, i, t, x=None):
        self.alive[i] = False
        self.broke[i] = t
        self.combo += 1
        self.score += 10 * self.combo
        self.sound(t, "marimba", min(18, 3 + self.combo), 0.3, x=x)
        c = self.bcol[i]
        for _ in range(8):
            self.fx.emit(t, (self.bx[i], 0.2, self.bz[i]), (self.rng.uniform(-1.5, 1.5), self.rng.uniform(1.5, 3.5), self.rng.uniform(-1.2, 1.2)), 0.7, c, 0.035, "crumb")

    def step(self, t, dt):
        t1 = t + dt
        left = self.dur - t1
        if self.phase == "clear":
            self.px += (0.0 - self.px) * min(1.0, dt * 3)
            if t1 - self.cleared_at > 2.6 and left > 14:
                self._new_level(t1)
            return
        remaining = int(self.alive.sum())
        frac = 1 - remaining / max(1, self.total)
        if len(self.balls) < 2 + (frac > 0.2) + (frac > 0.4) + (frac > 0.6) and self.extra < 3:
            self.extra += 1
            self._launch(t1)
            self.sound(t1, "bell", 9, 0.25)
        lv = t1 - self.level_at
        behind = clamp01((lv / self.Tl) - frac - 0.05)  # behind schedule -> faster balls
        sp = self.speed0 * (1 + 0.3 * frac) * (1 + 1.2 * behind)
        due = min(self.level_at + self.Tl, self.dur - 2.6)
        if due - t1 < 2.3 and remaining:  # the finale: whatever is left pops in a quick chain
            self.sweep += remaining / max(0.15, due - t1) * dt
            order = np.argsort(-self.bz + 0.01 * self.bx)
            while self.sweep >= 1 and self.alive.any():
                self.sweep -= 1
                i = next(j for j in order if self.alive[j])
                self._pop(i, t1)
        n = max(1, int(dt * 240) + 1)
        h = dt / n
        r = self.BR
        for _ in range(n):
            for b in self.balls:
                b[0] += b[2] * h
                b[1] += b[3] * h
                if b[0] < -self.W / 2 + r or b[0] > self.W / 2 - r:
                    b[0] = min(max(b[0], -self.W / 2 + r), self.W / 2 - r)
                    b[2] = -b[2]
                    self.sound(t1, "tick", 3, 0.06)
                if b[1] < -self.H / 2 + r:
                    b[1] = -self.H / 2 + r
                    b[3] = abs(b[3])
                    self.sound(t1, "tick", 3, 0.06)
                if self.alive.any():
                    cx = np.clip(b[0], self.bx - 0.41, self.bx + 0.41)
                    cz = np.clip(b[1], self.bz - 0.19, self.bz + 0.19)
                    d2 = np.where(self.alive, (b[0] - cx) ** 2 + (b[1] - cz) ** 2, 1e9)
                    i = int(np.argmin(d2))
                    if d2[i] < r * r:
                        nx, nz = b[0] - cx[i], b[1] - cz[i]
                        if abs(nx) > abs(nz):
                            b[2] = abs(b[2]) * (1 if nx > 0 else -1)
                        else:
                            b[3] = abs(b[3]) * (1 if nz > 0 else -1)
                        self.hp[i] -= 1
                        if self.hp[i] <= 0:
                            self._pop(i, t1)
                        else:
                            self.sound(t1, "bell", 8, 0.25)
                if b[3] > 0 and self.pz - 0.15 - r <= b[1] <= self.pz + 0.1 and abs(b[0] - self.px) <= self.pw / 2 + r:
                    u = max(-1.0, min(1.0, (b[0] - self.px) / (self.pw / 2)))
                    a = u * math.radians(60)
                    b[2], b[3] = math.sin(a) * sp, -math.cos(a) * sp
                    b[1] = self.pz - 0.15 - r
                    self.combo = 0
                    self.sound(t1, "pluck", 2, 0.22)
                elif b[1] > self.pz + 0.45:
                    b[1] = self.pz + 0.45
                    b[3] = -abs(b[3])
                    self.shield_at = t1
                    self.sound(t1, "glass", 4, 0.12)
                s = math.hypot(b[2], b[3]) or 1.0
                b[2], b[3] = b[2] / s * sp, b[3] / s * sp
        # the paddle: catch the most urgent ball and aim it at the lowest brick still standing
        coming = [b for b in self.balls if b[3] > 0]
        target_x = 0.0
        if coming:
            b = min(coming, key=lambda q: (self.pz - q[1]) / q[3])
            tt = max(0.0, (self.pz - 0.15 - r - b[1]) / b[3])
            L = self.W - 2 * r
            u = (b[0] + b[2] * tt + self.W / 2 - r) % (2 * L)
            xh = -self.W / 2 + r + (2 * L - u if u > L else u)
            if self.alive.any():
                idx = np.nonzero(self.alive)[0]
                j = idx[np.argmax(self.bz[idx] - 0.05 * np.abs(self.bx[idx] - xh))]
                a = math.atan2(self.bx[j] - xh, self.pz - self.bz[j])
                a = max(-math.radians(55), min(math.radians(55), a))
                target_x = xh - a / math.radians(60) * self.pw / 2
            else:
                target_x = xh
        target_x = max(-self.W / 2 + self.pw / 2, min(self.W / 2 - self.pw / 2, target_x))
        self.px += max(-16 * dt, min(16 * dt, target_x - self.px))
        if not self.alive.any():
            self.phase, self.cleared_at = "clear", t1
            self.balls = []
            for q, idx in enumerate((7, 9, 11, 14)):
                self.sound(t1 + q * 0.12, "bell", idx, 0.3)
            confetti(self, t1, (0, 0.5, -2.0))

    def draw(self, ctx, t):
        r = self.r
        r.camera((0.6 * math.sin(0.05 * t), 10.2, 7.6), (0, 0, 0.55), fov=40)
        bg = self.pal.bg[0]
        r.add(self.m_unit, T(0, -0.07, 0) @ S(self.W + 0.4, 0.12, self.H + 0.4), color=lighten(bg, 0.1), rough=0.3)
        wc = self.pal.color(1)
        glow = tuple(c * 0.5 for c in wc)
        for M in (T(-self.W / 2 - 0.1, 0.17, 0) @ S(0.2, 0.36, self.H + 0.4), T(self.W / 2 + 0.1, 0.17, 0) @ S(0.2, 0.36, self.H + 0.4),
                  T(0, 0.17, -self.H / 2 - 0.1) @ S(self.W + 0.4, 0.36, 0.2)):
            r.add(self.m_unit, M, color=wc, rough=0.2, emit=glow)
        for i in range(self.total):
            age = t - self.broke[i]
            if not self.alive[i] and age > 0.16:
                continue
            s = 1.0 if self.alive[i] else (1 + 0.5 * age / 0.16) * (1 - age / 0.16)
            if s <= 0.01:
                continue
            kw = dict(color=self.bcol[i], metal=1.0, rough=0.14) if self.gold[i] else dict(color=self.bcol[i], rough=0.2)
            if self.gold[i] and self.hp[i] == 1:
                kw["rough"] = 0.35
            r.add(self.m_brick, T(self.bx[i], 0.15, self.bz[i]) @ S(s), **kw)
        r.add(self.m_paddle, T(self.px, 0.13, self.pz), color=METALS["chrome"][0], metal=1.0, rough=0.1)
        sa = max(0.0, 1 - (t - self.shield_at) / 0.4)
        sc = self.pal.color(2)
        r.add(self.m_unit, T(0, 0.02, self.pz + 0.55) @ S(self.W, 0.02, 0.05), color=sc, emit=tuple(c * (0.25 + 1.2 * sa) for c in sc), cast=False)
        for b in self.balls:
            r.add(self.m_ball, T(b[0], self.BR, b[1]) @ S(self.BR), color=METALS["chrome"][0], metal=1.0, rough=0.06)
        r.draw(ctx)
        if self.balls:
            X, Y, _ = r.to2d([(b[0], self.BR, b[1]) for b in self.balls])
            for x, y in zip(X, Y):
                soft_glow(ctx, x, y, 34, (1, 1, 1), 0.25)
        self.fx.draw(ctx, r, t, floor=-0.1)
        if self.phase == "clear":
            banner(ctx, "LEVEL CLEAR!", t - self.cleared_at)

    def hud(self):
        return f"Score {self.score:,}  ·  Level {self.level + 1}"


# =====================================================================================
# Snake fill: a snake eats and grows until it fills every square of the board — a perfect game,
# played out in advance (Hamiltonian cycle with safe shortcuts), sped up as it gets longer.
# =====================================================================================

class SnakeFill(GLScene):
    title = "Snake Fill"

    def setup(self):
        p = self.params
        k = max(1, int(round(self.dur / 45)))
        self.stages = int(P(p, "games", k, 1, 3, int))
        self.Ts = self.dur / self.stages
        n = int(P(p, "board", 10 if self.Ts >= 90 else (8 if self.Ts >= 45 else 6), 6, 12, int))
        self.N = n - n % 2
        self.cell = 0.7
        N = self.N
        cyc = [(0, c) for c in range(N)]
        for rr in range(1, N):
            cols = range(N - 1, 0, -1) if rr % 2 == 1 else range(1, N)
            cyc += [(rr, c) for c in cols]
        cyc += [(rr, 0) for rr in range(N - 1, 0, -1)]
        self.cyc = [rr * N + c for rr, c in cyc]
        self.ordv = np.zeros(N * N, int)
        for i, c in enumerate(self.cyc):
            self.ordv[c] = i
        self.games = [self._play(s) for s in range(self.stages)]
        self.gl(glow=(0.05, 0.08, 0.06), at=(0.5, 0.5), r=0.6)
        self.r.light((0.35, -1.0, -0.5), (0, 0, 0), N * self.cell * 0.8, power=2.4)
        self.m_seg = mesh(geo_box(0.58, 0.4, 0.58, 0.15))
        self.m_unit = mesh(geo_box(1, 1, 1))
        self.m_tile = mesh(geo_box(0.66, 0.08, 0.66, 0.03))
        self.m_ball = mesh(geo_sphere(1.0, 28))
        self.last_m = None

    def _play(self, s):
        N, NN = self.N, self.N * self.N
        rng = np.random.default_rng(500 + s)
        ordv, cyc = self.ordv, self.cyc
        body = deque(cyc[:3])
        occ = set(body)

        def dist(a, b):
            return (ordv[b] - ordv[a]) % NN

        def food_at():
            free = [c for c in range(NN) if c not in occ]
            return free[int(rng.integers(len(free)))] if free else -1

        food = food_at()
        heads, lens, eats, foods = list(cyc[:3]), [1, 2, 3], [False] * 3, [food] * 3
        while len(body) < NN and len(heads) < 40000:
            h, tail = body[-1], body[0]
            L = len(body)
            empty = NN - L - 1
            avail = dist(h, tail) - 4
            if empty < NN / 2:
                avail = 0
            elif food >= 0 and dist(h, food) < dist(h, tail):
                avail -= 1
                if (dist(h, tail) - dist(h, food)) * 4 > empty:
                    avail -= 10
            if food >= 0:
                avail = min(avail, dist(h, food))
            avail = max(avail, 0)
            r0, c0 = divmod(h, N)
            nxt, best = cyc[(ordv[h] + 1) % NN], 1
            for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                rr, cc = r0 + dr, c0 + dc
                if 0 <= rr < N and 0 <= cc < N:
                    q = rr * N + cc
                    d = dist(h, q)
                    if q not in occ and best < d <= avail:
                        nxt, best = q, d
            ate = nxt == food
            if not ate:
                occ.discard(body.popleft())
            if nxt in occ:
                raise RuntimeError("snake ran into itself")
            body.append(nxt)
            occ.add(nxt)
            if ate:
                food = food_at()
            heads.append(nxt)
            lens.append(len(body))
            eats.append(ate)
            foods.append(food)
        return dict(heads=heads, lens=lens, eats=eats, foods=foods, M=len(heads) - 3)

    def _pm(self, g, lt):
        """Float move index at stage time lt: slow at first, faster and faster."""
        play = self.Ts - 4.0
        u = clamp01((lt - 0.6) / play)
        return 2 + (0.55 * u + 0.45 * u * u) * g["M"]

    def _xz(self, cell):
        rr, c = divmod(cell, self.N)
        return (c - (self.N - 1) / 2) * self.cell, (rr - (self.N - 1) / 2) * self.cell

    def step(self, t, dt):
        t1 = t + dt
        st = min(self.stages - 1, int(t1 / self.Ts))
        g = self.games[st]
        lt = t1 - st * self.Ts
        m = int(self._pm(g, lt))
        prev = self.last_m if self.last_m is not None and self.last_m[0] == st else (st, 2)
        rate = g["M"] / (self.Ts - 4.0) * 1.0
        for k in range(prev[1] + 1, m + 1):
            if g["eats"][k]:
                L = g["lens"][k]
                self.sound(t1, "marimba", 2 + MEL[L % len(MEL)] + (L * 12 // (self.N * self.N)), 0.28)
            elif rate < 9 and k % 2 == 0:
                self.sound(t1, "tick", 6, 0.05)
        self.last_m = (st, m)
        te = st * self.Ts + 0.6 + (self.Ts - 4.0)
        if t < te <= t1:
            for q, idx in enumerate((7, 9, 11, 14, 16)):
                self.sound(te + q * 0.12, "bell", idx, 0.3)

    def draw(self, ctx, t):
        r = self.r
        N, cs = self.N, self.cell
        span = N * cs
        r.camera((0.5 * math.sin(0.06 * t), span * 1.32, span * 0.98), (0, 0, 0.25 * cs), fov=38)
        st = min(self.stages - 1, int(t / self.Ts))
        lt = t - st * self.Ts
        g = self.games[st]
        pm = min(self._pm(g, lt), len(g["heads"]) - 1.0)
        m = int(pm)
        f = pm - m if m + 1 < len(g["heads"]) else 0.0
        bg = self.pal.bg[0]
        a1, a2 = lighten(bg, 0.12), lighten(bg, 0.2)
        r.add(self.m_unit, T(0, -0.12, 0) @ S(span + 0.5, 0.16, span + 0.5), color=METALS["gold"][0], metal=1.0, rough=0.2)
        for cell in range(N * N):
            x, z = self._xz(cell)
            rr, c = divmod(cell, N)
            r.add(self.m_tile, T(x, -0.04, z), color=a1 if (rr + c) % 2 else a2, rough=0.3, cast=False)
        L = g["lens"][m]
        cells = g["heads"][m - L + 1: m + 1]
        grow = m + 1 < len(g["lens"]) and g["lens"][m + 1] > L
        pts = []
        for i, cell in enumerate(cells):
            x, z = self._xz(cell)
            if i == len(cells) - 1 and f > 0:
                x2, z2 = self._xz(g["heads"][m + 1])
                x, z = x + (x2 - x) * f, z + (z2 - z) * f
            elif i == 0 and f > 0 and not grow and len(cells) > 1:
                x2, z2 = self._xz(cells[1])
                x, z = x + (x2 - x) * f, z + (z2 - z) * f
            pts.append((x, z))
        done_age = lt - (0.6 + self.Ts - 4.0)
        nb = len(pts)
        for i, (x, z) in enumerate(pts):
            k = nb - 1 - i
            col = METALS["gold"][0] if k == 0 else hsv(k / max(nb, 8) * 0.85 + 0.02 * t, 0.7, 1.0)
            em = (0, 0, 0)
            if done_age > 0:
                w = max(0.0, math.sin(done_age * 5 - k * 0.12)) ** 6
                em = tuple(c * 0.8 * w for c in col)
            kw = dict(color=col, metal=1.0, rough=0.15) if k == 0 else dict(color=col, rough=0.22, emit=em)
            r.add(self.m_seg, T(x, 0.2, z), **kw)
            if i > 0:
                px, pz = pts[i - 1]
                dx, dz = x - px, z - pz
                ln = math.hypot(dx, dz)
                if ln > 0.05:
                    r.add(self.m_unit, T((x + px) / 2, 0.2, (z + pz) / 2) @ S(max(abs(dx), 0.4), 0.3, max(abs(dz), 0.4)), **kw)
        hx, hz = pts[-1]
        fd = g["foods"][m]
        glints = []
        if fd >= 0 and done_age < 0:
            fx_, fz = self._xz(fd)
            y = 0.28 + 0.06 * math.sin(t * 4)
            r.add(self.m_ball, T(fx_, y, fz) @ S(0.2), color=(1.0, 0.25, 0.35), rough=0.06, emit=(0.25, 0.02, 0.05))
            glints.append((fx_ + 0.07, y + 0.12, fz + 0.07))
        r.draw(ctx)
        self.glints(ctx, glints, t, size=22, rate=2.0, sharp=4)
        if done_age > 0:
            banner(ctx, "PERFECT!", done_age, life=3.0)

    def hud(self):
        if self.last_m is None:
            return None
        st, m = self.last_m
        g = self.games[st]
        return f"Length {g['lens'][min(m, len(g['lens']) - 1)]} / {self.N * self.N}"


# =====================================================================================
# Block drop: glossy jelly blocks fall, turn and slide into place; full lines flash and pop.
# The player is a simple placement AI (height, holes, bumpiness). Finale: everything pops.
# =====================================================================================

SHAPES = [[(0, 0), (0, 1), (0, 2), (0, 3)], [(0, 0), (0, 1), (1, 0), (1, 1)], [(0, 0), (0, 1), (0, 2), (1, 1)],
          [(0, 0), (0, 1), (1, 1), (1, 2)], [(0, 1), (0, 2), (1, 0), (1, 1)], [(0, 0), (1, 0), (1, 1), (1, 2)], [(0, 2), (1, 0), (1, 1), (1, 2)]]


def _rotations(cells):
    out, cur = [], cells
    for _ in range(4):
        mr, mc = min(r for r, c in cur), min(c for r, c in cur)
        norm = sorted((r - mr, c - mc) for r, c in cur)
        if norm not in out:
            out.append(norm)
        cur = [(c, -r) for r, c in cur]
    return out


ROTS = [_rotations(s) for s in SHAPES]


class BlockDrop(GLScene):
    title = "Block Drop"
    C, R = 10, 18

    def setup(self):
        p = self.params
        self.pt = P(p, "piece_s", 1.0, 0.4, 1.6)
        self.cs = 0.48
        self.K = max(10, int((self.dur - 4.5) / self.pt))
        self.game = self._play()
        self.gl(glow=(0.06, 0.05, 0.1), at=(0.5, 0.45), r=0.55)
        self.r.light((0.4, -0.8, -0.9), (0, 4.5, 0), 6.0, power=2.4)
        self.m_cube = mesh(geo_box(0.44, 0.44, 0.44, 0.08))
        self.m_unit = mesh(geo_box(1, 1, 1))
        self.cols = [lighten(self.pal.color(i), 0.05) for i in range(7)]
        self.lines = 0

    def _drop_row(self, g, cells, col):
        row = self.R - 1
        best = None
        for row in range(self.R - 1, -1, -1):
            ok = all(0 <= row + r < self.R + 4 and 0 <= col + c < self.C and (row + r >= self.R or g[row + r, col + c] == 0) for r, c in cells)
            if not ok:
                break
            best = row
        return best

    def _score(self, g):
        filled = g > 0
        heights = np.array([(np.nonzero(filled[:, c])[0].max() + 1) if filled[:, c].any() else 0 for c in range(self.C)])
        holes = sum(int((~filled[: heights[c], c]).sum()) for c in range(self.C))
        bump = int(np.abs(np.diff(heights)).sum())
        return -0.51 * heights.sum() - 0.36 * holes - 0.18 * bump - 2.0 * max(0, heights.max() - 12)

    def _play(self):
        rng = np.random.default_rng(int(self.rng.integers(0, 10**6)))
        g = np.zeros((self.R + 4, self.C), np.int8)
        bag, out = [], []
        for k in range(self.K):
            if not bag:
                bag = list(rng.permutation(7))
            sid = int(bag.pop())
            best = None
            for ri, cells in enumerate(ROTS[sid]):
                w = max(c for r, c in cells) + 1
                for col in range(self.C - w + 1):
                    row = self._drop_row(g, cells, col)
                    if row is None:
                        continue
                    g2 = g.copy()
                    for r, c in cells:
                        g2[row + r, col + c] = sid + 1
                    full = [rr for rr in range(self.R) if (g2[rr] > 0).all()]
                    g3 = np.delete(g2, full, axis=0)
                    g3 = np.vstack([g3, np.zeros((len(full), self.C), np.int8)])
                    sc = self._score(g3[: self.R]) + 0.76 * len(full) * 1.3
                    if row + max(r for r, c in cells) >= self.R:
                        sc -= 100
                    if best is None or sc > best[0]:
                        best = (sc, ri, col, row, g2, full, g3)
            if best is None:
                g = np.zeros_like(g)
                continue
            _, ri, col, row, g2, full, g3 = best
            out.append(dict(sid=sid, cells=ROTS[sid][ri], ri=ri, col=col, row=row, before=g.copy(), lock=g2, full=full, after=g3))
            g = g3
        return out

    def _cell_xyz(self, row, col):
        return ((col - (self.C - 1) / 2) * self.cs, 0.4 + (row + 0.5) * self.cs, 0.0)

    def step(self, t, dt):
        t1 = t + dt
        for k, pc in enumerate(self.game):
            tl = 0.5 + k * self.pt + 0.6 * self.pt
            if t < tl <= t1:
                self.sound(tl, "thud", 0, 0.14)
                self.sound(tl, "pluck", 2 + MEL[(pc["col"] + k) % len(MEL)] % 9, 0.22)
                n = len(pc["full"])
                if n:
                    self.lines += n
                    for q in range(n):
                        self.sound(tl + 0.05 + q * 0.07, "glass", 7 + q * 2 + (self.lines % 5), 0.26)
                    if n >= 3:
                        self.sound(tl + 0.1, "bell", 11, 0.3)
        end = 0.5 + len(self.game) * self.pt
        g = self.game[-1]["after"] if self.game else None
        if g is not None:
            rows = [rr for rr in range(self.R) if (g[rr] > 0).any()]
            for i, rr in enumerate(rows):
                te = end + 0.4 + i * 0.12
                if t < te <= t1:
                    self.sound(te, "marimba", 4 + i, 0.25)
            te = end + 0.4 + len(rows) * 0.12 + 0.1
            if t < te <= t1:
                for q, idx in enumerate((7, 9, 11, 14)):
                    self.sound(te + q * 0.12, "bell", idx, 0.28)

    def draw(self, ctx, t):
        r = self.r
        r.camera((1.4 + 0.5 * math.sin(0.06 * t), 5.4, 10.6), (0, 4.6, 0), fov=46)
        Wb, Hb = self.C * self.cs, self.R * self.cs
        r.add(self.m_unit, T(0, 0.4 + Hb / 2, -0.32) @ S(Wb + 0.1, Hb + 0.1, 0.12), color=lighten(self.pal.bg[0], 0.08), rough=0.35)
        gold = METALS["gold"]
        for M in (T(-Wb / 2 - 0.08, 0.4 + Hb / 2, 0) @ S(0.16, Hb + 0.3, 0.6), T(Wb / 2 + 0.08, 0.4 + Hb / 2, 0) @ S(0.16, Hb + 0.3, 0.6),
                  T(0, 0.32, 0) @ S(Wb + 0.32, 0.16, 0.6)):
            r.add(self.m_unit, M, color=gold[0], metal=1.0, rough=gold[1])
        self.floor(r0=6, r1=14)
        k = int((t - 0.5) // self.pt)
        end = 0.5 + len(self.game) * self.pt
        banners = []
        if t >= end and self.game:
            g = self.game[-1]["after"]
            rows = [rr for rr in range(self.R) if (g[rr] > 0).any()]
            for i, rr in enumerate(rows):
                age = t - (end + 0.4 + i * 0.12)
                s = 1.0 if age < 0 else max(0.0, 1 - age / 0.18) * (1 + 0.4 * min(1.0, age / 0.09))
                if s <= 0.01:
                    continue
                for c in range(self.C):
                    if g[rr, c]:
                        col = self.cols[g[rr, c] - 1]
                        r.add(self.m_cube, T(*self._cell_xyz(rr, c)) @ S(s), color=col, rough=0.18, emit=tuple(x * 0.6 * (1 - s) for x in col))
            banners.append(("ALL CLEAR!", t - (end + 0.4 + len(rows) * 0.12 + 0.1)))
        elif k >= 0 and self.game:
            k = min(k, len(self.game) - 1)
            pc = self.game[k]
            u = (t - 0.5 - k * self.pt) / self.pt
            if u < 0.6:
                self._grid(r, pc["before"])
                self._falling(r, pc, u)
            elif u < 0.8 or not pc["full"]:
                self._grid(r, pc["lock"], clearing=pc["full"], v=(u - 0.6) / 0.2)
            else:
                self._grid(r, pc["lock"], clearing=pc["full"], v=1.0, fall=(u - 0.8) / 0.2)
            if len(pc["full"]) >= 3 and u > 0.6:
                banners.append((f"{len(pc['full'])} LINES!", (u - 0.6) * self.pt))
        r.draw(ctx)
        self.fx.draw(ctx, r, t, floor=0.0)
        for msg, age in banners:
            banner(ctx, msg, age, life=2.0 if msg == "ALL CLEAR!" else 0.9)

    def _grid(self, r, g, clearing=(), v=0.0, fall=None):
        clearing = list(clearing)
        for rr in range(self.R):
            for c in range(self.C):
                sid = g[rr, c]
                if not sid:
                    continue
                col = self.cols[sid - 1]
                if rr in clearing:
                    if fall is not None:
                        continue
                    s = max(0.0, 1 - v) * (1 + 0.3 * math.sin(v * math.pi))
                    if s <= 0.01:
                        continue
                    r.add(self.m_cube, T(*self._cell_xyz(rr, c)) @ S(s), color=col, rough=0.18, emit=tuple(0.9 * min(1.0, v * 3) for _ in col))
                    continue
                y_row = rr
                if fall is not None:
                    drop = sum(1 for q in clearing if q < rr)
                    y_row = rr - drop * sm(fall)
                r.add(self.m_cube, T(*self._cell_xyz(y_row, c)), color=col, rough=0.18)

    def _falling(self, r, pc, u):
        cells = pc["cells"]
        cr = sum(a for a, b in cells) / 4
        cc = sum(b for a, b in cells) / 4
        spawn_row, spawn_col = self.R + 0.5, (self.C - 1) / 2 - cc
        if u < 0.35:
            e = sm(u / 0.35)
            col0 = spawn_col + (pc["col"] - spawn_col) * e
            row0 = spawn_row
            ang = (1 - e) * pc["ri"] * math.pi / 2
        else:
            e = clamp01((u - 0.35) / 0.25) ** 2
            col0, row0, ang = pc["col"], spawn_row + (pc["row"] - spawn_row) * e, 0.0
        col = self.cols[pc["sid"]]
        ca, sa = math.cos(ang), math.sin(ang)
        for a, b in cells:
            dr, dc = a - cr, b - cc
            rr, c2 = cr + dr * ca - dc * sa, cc + dr * sa + dc * ca
            r.add(self.m_cube, T(*self._cell_xyz(row0 + rr, col0 + c2)), color=col, rough=0.18)

    def hud(self):
        return f"Lines {self.lines}"


# =====================================================================================
# Stack tower: a slab slides over the tower; drop it — perfect drops flash and ring a rising scale,
# a near miss gets its overhang sliced off and the chunk tumbles away. Then the camera pulls back.
# =====================================================================================

class StackTower(GLScene):
    title = "Stack Tower"
    H = 0.3

    def setup(self):
        p = self.params
        k = max(1, int(round(self.dur / 40)))
        self.stages = int(P(p, "towers", k, 1, 3, int))
        self.Ts = self.dur / self.stages
        self.skill = P(p, "perfect", 0.72, 0.3, 1.0)
        self.towers = [self._build(s) for s in range(self.stages)]
        self.gl(glow=(0.07, 0.06, 0.1), at=(0.5, 0.5), r=0.6)
        self.r.light((0.45, -1.0, -0.35), (0, 0, 0), 7.0, power=2.5)
        self.m_unit = mesh(geo_box(1, 1, 1, 0.02))
        self.m_ped = mesh(geo_box(3.0, 1.2, 3.0, 0.1))

    def _build(self, s):
        rng = np.random.default_rng(900 + s)
        w = d = 2.2
        cx = cz = 0.0
        t = 0.8
        combo = best = 0
        hue = rng.random()
        out = []
        i = 0
        while t < self.Ts - 4.8:
            axis = i % 2
            sgn = 1 if (i // 2) % 2 == 0 else -1
            pw, pd = w, d
            size = w if axis == 0 else d
            Rng = size + 0.9
            v = 3.0 + 0.04 * min(i, 40)
            perfect = rng.random() < self.skill or size < 0.7
            delta = 0.0 if perfect else float(rng.uniform(0.08, 0.3)) * size * (1 if rng.random() < 0.5 else -1)
            o0 = -sgn * Rng
            td = t + (delta - o0) / (sgn * v)
            chunk = None
            if perfect:
                combo += 1
                if combo >= 3:
                    size = min(2.2, size + 0.08)
            else:
                combo = 0
                keep = size - abs(delta)
                ccen = (size / 2 + abs(delta) / 2) * (1 if delta > 0 else -1)
                chunk = (ccen, abs(delta))
                size = keep
            best = max(best, combo)
            base = (cx, cz)
            if axis == 0:
                cx += delta / 2
                w = size
            else:
                cz += delta / 2
                d = size
            out.append(dict(i=i, axis=axis, sgn=sgn, t0=t, td=td, v=v, o0=o0, w=w, d=d, cx=cx, cz=cz, base=base, perfect=perfect, pw=pw, pd=pd,
                            combo=combo, chunk=chunk, delta=delta, col=hsv(hue + i * 0.028, 0.55, 0.97)))
            t = td + 0.24
            i += 1
        return dict(layers=out, end=t, best=best)

    def step(self, t, dt):
        t1 = t + dt
        st = min(self.stages - 1, int(t1 / self.Ts))
        tw = self.towers[st]
        base = st * self.Ts
        for L in tw["layers"]:
            te = base + L["td"]
            if t < te <= t1:
                if L["perfect"]:
                    self.sound(te, "marimba", min(18, 3 + L["combo"]), 0.3)
                    if L["combo"] >= 3:
                        self.sound(te + 0.04, "glass", min(20, 8 + L["combo"]), 0.16)
                else:
                    self.sound(te, "pluck", 5, 0.26)
                    self.sound(te + 0.05, "tick", 9, 0.12)
        te = base + tw["end"] + 0.3
        if t < te <= t1:
            for q, idx in enumerate((5, 7, 9, 11, 14, 16)):
                self.sound(te + q * 0.14, "bell" if q % 2 else "glass", idx, 0.26)

    def draw(self, ctx, t):
        r = self.r
        st = min(self.stages - 1, int(t / self.Ts))
        lt = t - st * self.Ts
        tw = self.towers[st]
        layers = tw["layers"]
        placed = [L for L in layers if L["td"] <= lt]
        top = len(placed) * self.H
        a = 0.12 * t + 0.7
        dist, ty, ey = 7.2, top - 0.6, top + 4.2
        done = lt - tw["end"]
        if done > 0:
            Ht = len(layers) * self.H
            e = sm(done / 2.5)
            dist = dist + (max(8.0, Ht * 1.15) - dist) * e
            ty = ty + (Ht * 0.45 - ty) * e
            ey = ey + (Ht * 0.6 + 2.5 - ey) * e
        r.camera((dist * math.sin(a), ey, dist * math.cos(a)), (0, ty, 0), fov=36)
        r.light((0.45, -1.0, -0.35), (0, ty, 0), max(7.0, dist), power=2.5)
        self.floor(y=-1.2, r0=6, r1=16)
        r.add(self.m_ped, T(0, -0.6, 0), color=METALS["chrome"][0], metal=1.0, rough=0.16)
        rings = []
        for L in placed:
            y = L["i"] * self.H + self.H / 2
            em = (0, 0, 0)
            fl = lt - L["td"]
            if L["perfect"] and fl < 0.35:
                em = tuple(0.8 * (1 - fl / 0.35) for _ in range(3))
                rings.append((L, y, fl))
            if done > 0:
                w = max(0.0, math.sin(done * 4 - L["i"] * 0.25)) ** 8
                em = tuple(c * 0.9 * w for c in L["col"])
            r.add(self.m_unit, T(L["cx"], y, L["cz"]) @ S(L["w"], self.H, L["d"]), color=L["col"], rough=0.22, emit=em)
            if L["chunk"] is not None and fl < 2.5:
                ccen, csz = L["chunk"]
                ft = fl
                yy = y - 4.9 * ft * ft
                bx, bz = L["base"]
                if L["axis"] == 0:
                    M = T(bx + ccen + 0.6 * ft * np.sign(ccen), yy, L["cz"]) @ Rz(-np.sign(ccen) * 2.2 * ft) @ S(csz, self.H, L["d"])
                else:
                    M = T(L["cx"], yy, bz + ccen + 0.6 * ft * np.sign(ccen)) @ Rx(np.sign(ccen) * 2.2 * ft) @ S(L["w"], self.H, csz)
                r.add(self.m_unit, M, color=L["col"], rough=0.22)
        moving = next((L for L in layers if L["t0"] <= lt < L["td"]), None)
        if moving is not None:
            o = moving["o0"] + moving["sgn"] * moving["v"] * (lt - moving["t0"])
            y = moving["i"] * self.H + self.H / 2
            bx, bz = moving["base"]
            pos = (bx + o, y, bz) if moving["axis"] == 0 else (bx, y, bz + o)
            r.add(self.m_unit, T(*pos) @ S(moving["pw"], self.H, moving["pd"]), color=moving["col"], rough=0.22)
        r.draw(ctx)
        for L, y, fl in rings:
            g = 1 + fl * 0.6
            hw, hd = L["w"] / 2 * g, L["d"] / 2 * g
            pts = [(L["cx"] - hw, y + self.H / 2, L["cz"] - hd), (L["cx"] + hw, y + self.H / 2, L["cz"] - hd),
                   (L["cx"] + hw, y + self.H / 2, L["cz"] + hd), (L["cx"] - hw, y + self.H / 2, L["cz"] + hd)]
            X, Y, _ = r.to2d(pts)
            ctx.new_path()
            for x, yy in zip(X, Y):
                ctx.line_to(x, yy)
            ctx.close_path()
            glow_stroke(ctx, (1, 1, 1), 3.0, a=1 - fl / 0.35, layers=1)
        if done > 0:
            banner(ctx, f"PERFECT x{tw['best']}" if tw["best"] >= 3 else f"{len(layers)} FLOORS!", done - 0.3, life=3.0)

    def hud(self):
        return None


SCENES = {
    "brick_breaker": BrickBreaker,
    "snake_fill": SnakeFill,
    "block_drop": BlockDrop,
    "stack_tower": StackTower,
}
