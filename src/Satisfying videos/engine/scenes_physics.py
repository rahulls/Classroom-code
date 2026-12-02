"""Physics scenes (set 2): double pendulums, Newton's cradle, gravity funnel, spinning polygon,
break-the-rings, domino run, sand art and ball sort. Same contract as scenes.py."""
import math

import numpy as np

from common import DH, DW, TAU, Particles, circle, clamp01, darker, ease_in_out, glossy, lighter, ring, text
from fx import CHROME, GOLD, GOLDS, glow_stroke, hsv, metal_ball, metal_fill, paint_array, polyline, rounded_rect, soft_glow, sparkle
from scenes import P, Scene, mmss


# =====================================================================================
# Double pendulums 0.001° apart: one pendulum… until chaos fans them into a rainbow.
# =====================================================================================

class DoublePendulums(Scene):
    title = "Chaos Pendulums"

    def setup(self):
        p = self.params
        self.n = int(P(p, "count", 128, 16, 256, int))
        self.spread = P(p, "spread_deg", 0.000001, 0.00000001, 0.01)
        self.start = P(p, "start_deg", 135, 60, 178)
        self.rounds = 2 if self.dur >= 50 else 1
        self.rl = self.dur / self.rounds
        self.L = 190.0
        self.cx, self.cy = 960.0, 440.0
        self.voices = max(1, self.n // 12)
        self._reset(0)

    def _reset(self, r):
        self.round = r
        self.t0 = r * self.rl
        th = math.radians(self.start + (17 if r else 0))
        eps = math.radians(self.spread) * (0.1 if r else 1.0)
        k = np.arange(self.n)
        self.y = np.zeros((self.n, 4))
        self.y[:, 0] = th + k * eps
        self.y[:, 1] = th + k * eps + (0.3 if r else 0.0)
        self.prev = np.sign(np.sin(self.y[:, 0]))
        self.trail = []
        self.eps_now = self.spread * (0.1 if r else 1.0)

    @staticmethod
    def _f(y):
        g = 9.81
        t1, t2, w1, w2 = y[:, 0], y[:, 1], y[:, 2], y[:, 3]
        d = t1 - t2
        den = 3 - np.cos(2 * d)
        a1 = (-3 * g * np.sin(t1) - g * np.sin(t1 - 2 * t2) - 2 * np.sin(d) * (w2 * w2 + w1 * w1 * np.cos(d))) / den
        a2 = (2 * np.sin(d) * (2 * w1 * w1 + 2 * g * np.cos(t1) + w2 * w2 * np.cos(d))) / den
        return np.stack([w1, w2, a1, a2], 1)

    def step(self, t, dt):
        if self.round + 1 < self.rounds and t + dt >= (self.round + 1) * self.rl:
            self._reset(self.round + 1)
            self.sound(t + dt, "whoosh", 1, 0.6)
            return
        n = max(1, int(math.ceil(dt * 300)))
        h = dt / n
        for i in range(n):
            y = self.y
            k1 = self._f(y)
            k2 = self._f(y + h / 2 * k1)
            k3 = self._f(y + h / 2 * k2)
            k4 = self._f(y + h * k3)
            self.y = y + h / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
            s = np.sign(np.sin(self.y[:, 0]))
            cross = np.nonzero((s != self.prev) & (np.cos(self.y[:, 0]) > 0))[0]
            for k in cross[cross % self.voices == 0][:6]:
                self.sound(t + (i + 1) * h, "pluck", 4 + (k * 11) // self.n, 0.3, x=self.cx + self.L * math.sin(self.y[k, 0]))
            self.prev = s

    def draw(self, ctx, t):
        a = min(1.0, (t - self.t0) / 0.6, (self.t0 + self.rl - t) / 0.5) if self.rounds > 1 else min(1.0, t / 0.6)
        a = max(0.0, a)
        t1, t2 = self.y[:, 0], self.y[:, 1]
        x1 = self.cx + self.L * np.sin(t1)
        y1 = self.cy + self.L * np.cos(t1)
        x2 = x1 + self.L * np.sin(t2)
        y2 = y1 + self.L * np.cos(t2)
        self.trail.append((x2.copy(), y2.copy()))
        del self.trail[:-14]
        cols = [hsv(k / self.n * 0.9 + 0.02 * self.round, 0.8, 1.0) for k in range(self.n)]
        if len(self.trail) > 2:
            for k in range(0, self.n, max(2, self.n // 64)):
                polyline(ctx, [tr[0][k] for tr in self.trail], [tr[1][k] for tr in self.trail])
                ctx.set_source_rgba(*cols[k], 0.22 * a)
                ctx.set_line_width(3)
                ctx.stroke()
        ctx.set_line_width(2.2)
        for k in range(self.n):
            ctx.new_path()
            ctx.move_to(self.cx, self.cy)
            ctx.line_to(x1[k], y1[k])
            ctx.line_to(x2[k], y2[k])
            ctx.set_source_rgba(*cols[k], 0.45 * a)
            ctx.stroke()
        for k in range(self.n):
            circle(ctx, x2[k], y2[k], 6.5, cols[k], 0.9 * a)
        metal_ball(ctx, self.cx, self.cy, 13, CHROME, a)

    def hud(self):
        e = f"{self.eps_now:.10f}".rstrip("0").rstrip(".")
        return f"{self.n} pendulums · {e}° apart"


# =====================================================================================
# Newton's cradle: polished balls, clicks passed down the line, 1-2-3 balls lifted.
# =====================================================================================

class NewtonsCradle(Scene):
    title = "Newton's Cradle"

    def setup(self):
        p = self.params
        self.n = int(P(p, "balls", 5, 5, 9, int))
        metal = str(p.get("metal") or self.rng.choice(["chrome", "gold", "gold", "rainbow"]))
        self.metal = metal if metal in ("chrome", "gold", "rainbow") else "chrome"
        self.r = 360 / self.n if self.n > 6 else 58.0
        self.L = 420.0
        self.py = 190.0
        self.xs = 960 + (np.arange(self.n) - (self.n - 1) / 2) * 2 * self.r
        self.T = 1.35
        pats = [1, 2, 1, 3, 2, (self.n - 1) // 2, 1, 4 if self.n >= 7 else 2]
        self.pats = []
        t = 0.6
        i = 0
        while t < self.dur:
            ln = 8.5 + 2 * (i % 2)
            self.pats.append((t, min(self.n - 1, pats[i % len(pats)]), ln))
            t += ln
            i += 1
        self.hits = 0
        self.flash = -10.0
        self.A0 = math.radians(33)

    def _state(self, t):
        cur = None
        for st, k, ln in self.pats:
            if st <= t:
                cur = (st, k, ln)
        if cur is None:
            return 0, 0.0, 0.0, -1
        st, k, ln = cur
        tau = t - st
        lift = 1.0
        if tau < lift:
            return k, -self.A0 * ease_in_out(tau / lift), 0.0, -1
        tau -= lift
        A = self.A0 * math.exp(-0.06 * tau)
        if tau > ln - lift - 0.6:  # settle before the next lift
            A *= max(0.0, (ln - lift - tau) / 0.6)
        phi = -A * math.cos(TAU * tau / self.T)
        n_hits = int(math.floor((tau - self.T / 4) / (self.T / 2))) + 1 if tau >= self.T / 4 else 0
        return k, phi, A, n_hits + 1000 * self.pats.index(cur)

    def step(self, t, dt):
        k, phi, A, hid = self._state(t + dt)
        self._t = t + dt
        self._k = k
        if hid >= 0 and hid != self.hits and A > 0.02:
            if hid > self.hits and hid % 1000 >= 1:
                # exact time of the latest zero crossing
                st = [s for s in self.pats if s[0] <= t + dt][-1][0] + 1.0
                m = hid % 1000 - 1
                th = st + self.T / 4 + m * self.T / 2
                g = min(1.0, A / self.A0)
                self.sound(th, "glass", 12 + k, 0.55 * g, x=960)
                self.sound(th, "tick", 18, 0.5 * g, x=960)
                self.flash = th
                self.flash_x = self.xs[k - 1] + self.r if m % 2 == 0 else self.xs[self.n - k] - self.r
            self.hits = hid

    def _col(self, i):
        if self.metal == "gold":
            return GOLD
        if self.metal == "rainbow":
            return hsv(i / self.n, 0.55, 1.0)
        return CHROME

    def draw(self, ctx, t):
        k, phi, A, _ = self._state(t)
        frame = GOLD if self.metal == "gold" else CHROME
        # frame: top bar, two posts, a glossy base
        top, base = self.py - 26, self.py + self.L + self.r + 60
        x0, x1 = self.xs[0] - self.r - 290, self.xs[-1] + self.r + 290
        rounded_rect(ctx, x0, base, x1 - x0, 36, 12)
        ctx.set_source(metal_fill(ctx, x0, base, x0, base + 36, darker(frame, 0.55)))
        ctx.fill()
        for x in (x0 + 40, x1 - 40):
            rounded_rect(ctx, x - 9, top, 18, base - top, 9)
            ctx.set_source(metal_fill(ctx, x - 9, 0, x + 9, 0, frame))
            ctx.fill()
        rounded_rect(ctx, x0 + 31, top - 10, x1 - x0 - 62, 22, 11)
        ctx.set_source(metal_fill(ctx, 0, top - 10, 0, top + 12, frame))
        ctx.fill()
        angs = np.zeros(self.n)
        if phi < 0:
            angs[:k] = phi
        else:
            angs[self.n - k:] = phi
        bx = self.xs + self.L * np.sin(angs)
        by = self.py + self.L * np.cos(angs)
        for i in range(self.n):
            for dx in (-34, 34):
                ctx.new_path()
                ctx.move_to(self.xs[i] + dx, self.py)
                ctx.line_to(bx[i], by[i] - self.r * 0.9)
                ctx.set_source_rgba(0.85, 0.85, 0.9, 0.55)
                ctx.set_line_width(1.6)
                ctx.stroke()
        # reflections in the base
        ctx.save()
        ctx.rectangle(0, base, DW, 40)
        ctx.clip()
        for i in range(self.n):
            metal_ball(ctx, bx[i], 2 * base - by[i] - 2 * self.r + 30, self.r, self._col(i), 0.18)
        ctx.restore()
        for i in range(self.n):
            metal_ball(ctx, bx[i], by[i], self.r, self._col(i), 1.0, glow=0.35 if self.metal == "gold" else 0.0)
        f = clamp01(1 - (t - self.flash) / 0.3)
        if f > 0:
            sparkle(ctx, getattr(self, "flash_x", 960), self.py + self.L, 40 * f, f)

    def hud(self):
        k = getattr(self, "_k", 0)
        return f"{k} ball{'s' if k != 1 else ''} lifted" if k else None


# =====================================================================================
# Gravity funnel: marbles / gold coins spiral faster and faster into the hole.
# =====================================================================================

class CoinFunnel(Scene):
    title = "Gravity Funnel"

    def setup(self):
        p = self.params
        kind = str(p.get("items") or self.rng.choice(["coins", "marbles"]))
        self.coins = kind != "marbles"
        self.cx, self.cy, self.R, self.r0 = 960.0, 560.0, 470.0, 40.0
        target = int(P(p, "count", 34, 10, 70, int))
        mean_fall = 11.0
        gap = mean_fall / target
        rng = self.rng
        sp = []
        t = 0.0
        while t < self.dur - 2.5:
            fall = float(rng.uniform(7, 15))
            sp.append((t, float(rng.uniform(0, TAU)), fall, float(rng.uniform(0.6, 1.0)), len(sp)))
            t += float(rng.exponential(gap)) if t > 1.5 else gap * 0.5
        self.spawns = sp
        R15, r15 = self.R ** 1.5, self.r0 ** 1.5
        self.a = np.array([(R15 - r15) / (1.5 * s[2]) for s in sp])
        self.ts = np.array([s[0] for s in sp])
        self.th0 = np.array([s[1] for s in sp])
        self.w0 = np.array([s[3] for s in sp])
        self.tdrop = self.ts + np.array([s[2] for s in sp])
        self.cols = [(GOLDS[i % len(GOLDS)] if self.coins else self.pal.color(i)) for i in range(len(sp))]
        self.done = 0
        self.flash = -10.0

    def _pos(self, i, t):
        tau = np.clip(t - self.ts[i], 0, None)
        R15 = self.R ** 1.5
        q = np.clip(1 - 1.5 * self.a[i] * tau / R15, 1e-4, 1)
        r = self.R * q ** (2 / 3)
        th = self.th0[i] - self.w0[i] * R15 / (1.5 * self.a[i]) * np.log(q)
        return r, th

    def step(self, t, dt):
        hit = np.nonzero((self.tdrop > t) & (self.tdrop <= t + dt))[0]
        for i in hit:
            self.done += 1
            self.flash = self.tdrop[i]
            self.sound(self.tdrop[i], "glass", 6 + (i * 7) % 12, 0.55, x=self.cx)
            self.sound(self.tdrop[i], "tick", 15, 0.3, x=self.cx)
        sp = np.nonzero((self.ts > t) & (self.ts <= t + dt))[0]
        for i in sp:
            self.sound(self.ts[i], "pluck", 10 + (i % 5), 0.18, x=self.cx + self.R * math.cos(self.th0[i]))

    def draw(self, ctx, t):
        cx, cy, R = self.cx, self.cy, self.R
        # the funnel: a deep radial gradient with grooves
        import cairo

        g = cairo.RadialGradient(cx, cy, self.r0 * 0.5, cx, cy, R + 30)
        base = self.pal.bg[1]
        g.add_color_stop_rgb(0, 0, 0, 0)
        g.add_color_stop_rgb(0.12, *darker(base, 0.6))
        g.add_color_stop_rgb(1, *lighter(base, 0.12))
        ctx.new_path()
        ctx.arc(cx, cy, R + 30, 0, TAU)
        ctx.set_source(g)
        ctx.fill()
        for k in range(1, 14):
            rr = self.r0 + (R - self.r0) * (k / 13) ** 1.6
            ring(ctx, cx, cy, rr, self.pal.ink, 1.2, 0.05 + 0.02 * k / 13)
        ctx.new_path()
        ctx.arc(cx, cy, R + 30, 0, TAU)
        ctx.set_line_width(14)
        ctx.set_source(metal_fill(ctx, cx - R, cy - R, cx + R, cy + R, GOLD if self.coins else CHROME))
        ctx.stroke()
        f = clamp01(1 - (t - self.flash) / 0.35)
        soft_glow(ctx, cx, cy, self.r0 * 2.6, GOLD if self.coins else self.pal.color(0), 0.25 + 0.5 * f)
        circle(ctx, cx, cy, self.r0, (0, 0, 0))
        alive = np.nonzero((self.ts <= t) & (self.tdrop > t))[0]
        if not len(alive):
            return
        # trails
        for j in range(3, 0, -1):
            r, th = self._pos(alive, t - j * 0.035)
            xs, ys = cx + r * np.cos(th), cy + r * np.sin(th)
            for m, i in enumerate(alive):
                circle(ctx, xs[m], ys[m], 16 * (r[m] / R) ** 0.25, self.cols[i], 0.09 * (4 - j) / 3)
        r, th = self._pos(alive, t)
        xs, ys = cx + r * np.cos(th), cy + r * np.sin(th)
        for m in np.argsort(-r):
            i = alive[m]
            size = 22 * min(1.0, (r[m] / (self.r0 * 1.6))) ** 0.7 * min(1.0, (t - self.ts[i]) / 0.3 + 0.3)
            if self.coins:
                metal_ball(ctx, xs[m], ys[m], size, self.cols[i], 1.0)
                ring(ctx, xs[m], ys[m], size * 0.7, darker(self.cols[i], 0.3), 1.2, 0.7)
            else:
                glossy(ctx, xs[m], ys[m], size, self.cols[i])

    def hud(self):
        return f"In the hole: {self.done}"


# =====================================================================================
# A ball in a spinning polygon: real bounces off moving walls; sides and balls added.
# =====================================================================================

class SpinPolygon(Scene):
    title = "Ball in a Spinning Shape"

    def setup(self):
        p = self.params
        self.s0 = int(P(p, "sides", 6, 3, 8, int))
        self.spin = P(p, "spin", 0.7, 0.1, 2.0)
        self.g = P(p, "gravity", 1300, 400, 2600)
        self.R = 410.0
        self.c = np.array([960.0, 548.0])
        self.stages = 4 if self.dur >= 40 else 2
        self.br = 24.0
        self.stage = -1
        self.bounces = 0
        self.hits = {}
        self.balls = []
        self._next_stage(0.0)

    def _next_stage(self, t):
        self.stage += 1
        self.sides = min(12, self.s0 + self.stage)
        while len(self.balls) < 1 + self.stage:
            k = len(self.balls)
            ang = self.rng.uniform(0, TAU)
            self.balls.append({"p": self.c + np.array([math.cos(ang), math.sin(ang)]) * 60, "v": np.array([self.rng.uniform(-500, 500), -300.0]), "col": self.pal.color(k + 1), "tr": []})
        if t > 0:
            self.sound(t, "whoosh", 1, 0.6)
            self.sound(t, "bell", 10 + self.stage, 0.5)

    def _verts(self, t):
        a = self.spin * t
        k = np.arange(self.sides)
        ang = a + TAU * k / self.sides - math.pi / 2
        return self.c + self.R * np.stack([np.cos(ang), np.sin(ang)], 1)

    def step(self, t, dt):
        if self.stage + 1 < self.stages and t + dt >= (self.stage + 1) * self.dur / self.stages:
            self._next_stage(t + dt)
        n = max(1, int(math.ceil(dt * 480)))
        h = dt / n
        for i in range(n):
            tt = t + (i + 1) * h
            V = self._verts(tt)
            for b in self.balls:
                b["v"][1] += self.g * h
                b["p"] += b["v"] * h
                for j in range(self.sides):
                    a, bb = V[j], V[(j + 1) % self.sides]
                    e = bb - a
                    nrm = np.array([-e[1], e[0]])
                    nrm /= np.linalg.norm(nrm)
                    if np.dot(self.c - a, nrm) < 0:
                        nrm = -nrm
                    d = np.dot(b["p"] - a, nrm)
                    if d < self.br:
                        q = b["p"] - nrm * d
                        r = q - self.c
                        vw = self.spin * np.array([-r[1], r[0]])
                        vr = b["v"] - vw
                        vn = np.dot(vr, nrm)
                        if vn < 0:
                            vr = vr - 2.0 * vn * nrm
                            b["v"] = vr + vw
                            sp = np.linalg.norm(b["v"])
                            if sp < 900:
                                b["v"] *= 900 / sp
                            elif sp > 2600:
                                b["v"] *= 2600 / sp
                            self.bounces += 1
                            self.hits[j] = tt
                            self.sound(tt, "marimba", 4 + (self.bounces * 3) % 13, 0.7, x=b["p"][0])
                        b["p"] += nrm * (self.br - d)
            # balls bounce off each other
            for x in range(len(self.balls)):
                for y in range(x + 1, len(self.balls)):
                    A, B = self.balls[x], self.balls[y]
                    d = B["p"] - A["p"]
                    dist = np.linalg.norm(d)
                    if 0 < dist < 2 * self.br:
                        nn = d / dist
                        rel = np.dot(A["v"] - B["v"], nn)
                        if rel > 0:
                            A["v"] -= rel * nn
                            B["v"] += rel * nn
                            self.sound(tt, "tick", 16, 0.4, x=A["p"][0])
                        A["p"] -= nn * (2 * self.br - dist) / 2
                        B["p"] += nn * (2 * self.br - dist) / 2

    def draw(self, ctx, t):
        V = self._verts(t)
        for j in range(self.sides):
            a, b = V[j], V[(j + 1) % self.sides]
            f = clamp01(1 - (t - self.hits.get(j, -10)) / 0.35)
            ctx.new_path()
            ctx.move_to(*a)
            ctx.line_to(*b)
            glow_stroke(ctx, lighter(self.pal.color(0), 0.5 * f), 6 + 6 * f, 0.85 + 0.15 * f)
        for b in self.balls:
            b["tr"].append(tuple(b["p"]))
            del b["tr"][:-26]
            tr = b["tr"]
            for i in range(1, len(tr)):
                ctx.new_path()
                ctx.move_to(*tr[i - 1])
                ctx.line_to(*tr[i])
                ctx.set_source_rgba(*b["col"], 0.5 * i / len(tr))
                ctx.set_line_width(self.br * 1.6 * i / len(tr))
                ctx.set_line_cap(1)
                ctx.stroke()
            glossy(ctx, b["p"][0], b["p"][1], self.br, b["col"])

    def hud(self):
        return f"{self.sides} sides · {self.bounces} bounces"


# =====================================================================================
# Break every ring: one ball, nested spinning rings with gaps; each escape shatters a ring.
# =====================================================================================

class BreakRings(Scene):
    title = "Break Every Ring"

    def setup(self):
        p = self.params
        self.n = int(P(p, "rings", 12, 5, 24, int))
        self.gap = math.radians(P(p, "gap_deg", 38, 22, 70))
        self.spin = P(p, "spin", 1.1, 0.3, 2.5)
        self.c = np.array([960.0, 545.0])
        self.br = 16.0
        self.parts = Particles(900)
        self.round = 0
        self.total_broken = 0
        self._build(0.0)

    def _build(self, t):
        self.radii = np.linspace(70, 490, self.n)
        self.a0 = self.rng.uniform(0, TAU, self.n)
        self.dirs = np.where(np.arange(self.n) % 2 == 0, 1.0, -1.0) * (1 + 0.12 * np.arange(self.n) / self.n)
        self.k = 0
        self.born = t
        self.p = self.c.copy()
        ang = self.rng.uniform(0, TAU)
        self.v = np.array([math.cos(ang), math.sin(ang)]) * 650
        self.done_at = None
        self.tr = []
        if t > 0:
            for i in range(self.n):
                self.sound(t + i * 0.05, "pluck", 6 + i % 10, 0.3)

    def _ang(self, i, t):
        return self.a0[i] + self.dirs[i] * self.spin * t

    def step(self, t, dt):
        self.parts.step(dt)
        if self.done_at is not None:
            if t + dt - self.done_at > 1.6 and t + dt < self.dur - 3:
                self.round += 1
                self._build(t + dt)
            else:
                self.v[1] += 900 * dt
                self.p += self.v * dt
            return
        n = max(1, int(math.ceil(dt * 480)))
        h = dt / n
        for i in range(n):
            tt = t + (i + 1) * h
            self.v[1] += 700 * h
            self.p += self.v * h
            d = self.p - self.c
            dist = np.linalg.norm(d)
            R = self.radii[self.k]
            if dist + self.br > R:
                ang = math.atan2(d[1], d[0])
                rel = (ang - self._ang(self.k, tt)) % TAU
                if rel < self.gap and dist > R - self.br:
                    if dist > R + self.br:
                        self._break(tt)
                        if self.done_at is not None:
                            return
                else:
                    nn = d / dist
                    vn = np.dot(self.v, nn)
                    if vn > 0:
                        self.v -= 2 * vn * nn
                        sp = np.linalg.norm(self.v)
                        if sp < 750:
                            self.v *= 760 / sp
                        self.sound(tt, "marimba", 3 + (self.k * 2 + int(tt * 7)) % 14, 0.65, x=self.p[0])
                    self.p = self.c + nn * (R - self.br)

    def _break(self, t):
        R = self.radii[self.k]
        col = self.pal.at(self.k / max(1, self.n - 1))
        for j in range(26):
            a = TAU * j / 26
            self.parts.burst(self.c[0] + R * math.cos(a), self.c[1] + R * math.sin(a), col, 3, 260, 5, 1.1, self.rng)
        self.sound(t, "pop", 12 + self.k % 8, 0.7, x=self.p[0])
        self.sound(t, "bell", 8 + self.k % 10, 0.45)
        self.k += 1
        self.total_broken += 1
        if self.k >= self.n:
            self.done_at = t
            for j, s in enumerate((10, 12, 14, 17)):
                self.sound(t + 0.1 + j * 0.08, "bell", s, 0.5)

    def draw(self, ctx, t):
        grow = clamp01((t - self.born) / 0.6)
        for i in range(self.k, self.n):
            a = self._ang(i, t)
            col = self.pal.at(i / max(1, self.n - 1))
            ctx.new_path()
            ctx.arc(self.c[0], self.c[1], self.radii[i] * (0.6 + 0.4 * ease_in_out(grow)), a + self.gap, a + TAU)
            glow_stroke(ctx, col, 6 if i == self.k else 4, 1.0 if i == self.k else 0.75)
        self.parts.draw(ctx)
        self.tr.append(tuple(self.p))
        del self.tr[:-18]
        for i, (x, y) in enumerate(self.tr[:-1]):
            circle(ctx, x, y, self.br * (0.3 + 0.7 * i / len(self.tr)), (1, 1, 1), 0.06 + 0.25 * i / len(self.tr))
        metal_ball(ctx, self.p[0], self.p[1], self.br, (1, 1, 1), 1.0, glow=0.8)

    def hud(self):
        return f"Rings broken: {self.total_broken}"


# =====================================================================================
# Domino run: hundreds of dominoes along a spiral / heart / wave, a click each, then rewind.
# =====================================================================================

def _path_points(kind, n_target, spacing):
    t = np.linspace(0, 1, 6000)
    if kind == "spiral":
        a = 3.2 * TAU * t
        r = 60 + 400 * t
        x, y = 960 + r * np.cos(a), 560 + 0.78 * r * np.sin(a)
    elif kind == "heart":
        a = TAU * t
        x = 960 + 26 * (16 * np.sin(a) ** 3)
        y = 520 - 23 * (13 * np.cos(a) - 5 * np.cos(2 * a) - 2 * np.cos(3 * a) - np.cos(4 * a))
    elif kind == "wave":
        rows = 4
        u = t * rows
        row = np.minimum(np.floor(u), rows - 1)
        f = u - row
        xx = np.where(row % 2 == 0, f, 1 - f)
        x = 260 + 1400 * xx
        y = 300 + row * 170 + 50 * np.sin(xx * TAU * 3)
    else:  # flower
        a = TAU * t
        r = 330 + 120 * np.sin(5 * a)
        x, y = 960 + r * np.cos(a), 550 + 0.85 * r * np.sin(a)
    d = np.hypot(np.diff(x), np.diff(y))
    s = np.concatenate([[0], np.cumsum(d)])
    n = int(min(n_target, s[-1] / spacing))
    q = np.linspace(0, s[-1] * 0.999, n)
    px, py = np.interp(q, s, x), np.interp(q, s, y)
    tx, ty = np.gradient(px), np.gradient(py)
    L = np.hypot(tx, ty) + 1e-9
    return px, py, tx / L, ty / L


class DominoRun(Scene):
    title = "Domino Run"

    def setup(self):
        p = self.params
        self.delay = P(p, "delay", 0.055, 0.03, 0.12)
        self.n_target = int(P(p, "dominoes", 260, 60, 420, int))
        shapes = ["spiral", "heart", "wave", "flower"]
        first = str(p.get("shape") or shapes[int(self.rng.integers(len(shapes)))])
        self.shapes = [first] + [s for s in self.rng.permutation(shapes) if s != first]
        self.cycles = []
        runs = max(1, round(self.dur / 24))
        budget = (self.dur - 0.8) / runs - 0.5
        t = 0.8
        i = 0
        while t < self.dur - 4:
            n = int(min(self.n_target, max(40, (budget - 3.0) / (self.delay * 4 / 3))))
            px, py, tx, ty = _path_points(self.shapes[i % 4], n, 24)
            n = len(px)
            fall_end = t + n * self.delay + 0.3
            rewind = fall_end + 1.4
            end = rewind + n * self.delay / 3 + 0.8
            if end > self.dur - 0.5 and i > 0:
                break
            self.cycles.append({"t": t, "n": n, "px": px, "py": py, "tx": tx, "ty": ty, "fall_end": fall_end, "rewind": rewind, "end": end})
            t = end + 0.5
            i += 1
        self.cur = 0
        self.fallen = 0

    def _phi(self, c, t):
        i = np.arange(c["n"])
        if t < c["rewind"]:
            u = np.clip((t - c["t"] - i * self.delay) / 0.24, 0, 1)
            return math.radians(80) * u * u
        d = self.delay / 3
        u = np.clip((t - c["rewind"] - (c["n"] - 1 - i) * d) / 0.12, 0, 1)
        return math.radians(80) * (1 - u)

    def step(self, t, dt):
        for c in self.cycles:
            i = np.arange(c["n"])
            hit = c["t"] + i * self.delay + 0.17
            for k in np.nonzero((hit > t) & (hit <= t + dt))[0]:
                self.fallen += 1
                self.sound(hit[k], "tick", 10 + (k % 10), 0.42, x=c["px"][k])
                if k % 8 == 0:
                    self.sound(hit[k], "marimba", 4 + (k // 8) % 10, 0.25, x=c["px"][k])
                if k == c["n"] - 1:
                    for j, s in enumerate((8, 10, 12, 15)):
                        self.sound(hit[k] + 0.15 + j * 0.09, "bell", s, 0.45)
            up = c["rewind"] + (c["n"] - 1 - i) * self.delay / 3 + 0.1
            for k in np.nonzero((up > t) & (up <= t + dt))[0]:
                if k % 3 == 0:
                    self.sound(up[k], "pluck", 6 + (k // 3) % 12, 0.15, x=c["px"][k])

    def draw(self, ctx, t):
        c = None
        for cc in self.cycles:
            if cc["t"] - 0.5 <= t < cc["end"] + 0.5:
                c = cc
        if c is None:
            return
        a = clamp01(min((t - c["t"] + 0.5) / 0.5, (c["end"] + 0.5 - t) / 0.5))
        phi = self._phi(c, t)
        th, w, h = 7.0, 30.0, 58.0
        order = np.argsort(c["py"])
        for k in order:
            x, y, ux, uy = c["px"][k], c["py"][k], c["tx"][k], c["ty"][k]
            vx, vy = -uy, ux
            f = phi[k]
            cf, sf = math.cos(f), math.sin(f)
            pts = []
            for du in (-th / 2, th / 2):
                for dv in (-w / 2, w / 2):
                    for z in (0.0, h):
                        u2 = th / 2 + (du - th / 2) * cf + z * sf
                        z2 = -(du - th / 2) * sf + z * cf
                        pts.append((x + u2 * ux + dv * vx, (y + u2 * uy + dv * vy) - z2 * 0.62, z2))
            hull = _hull([(p[0], p[1]) for p in pts])
            col = self.pal.at(k / max(1, c["n"] - 1))
            ctx.new_path()
            ctx.move_to(*hull[0])
            for q in hull[1:]:
                ctx.line_to(*q)
            ctx.close_path()
            ctx.set_source_rgba(*darker(col, 0.25), a)
            ctx.fill_preserve()
            ctx.set_source_rgba(*darker(col, 0.6), 0.6 * a)
            ctx.set_line_width(1)
            ctx.stroke()
            top = [pts[i] for i in (1, 3, 7, 5)]
            ctx.new_path()
            ctx.move_to(top[0][0], top[0][1])
            for q in top[1:]:
                ctx.line_to(q[0], q[1])
            ctx.close_path()
            ctx.set_source_rgba(*lighter(col, 0.35), a)
            ctx.fill()

    def hud(self):
        return f"Dominoes: {self.fallen}"


def _hull(pts):
    pts = sorted(set(pts))
    if len(pts) <= 2:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lo, up = [], []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


# =====================================================================================
# Sand art: coloured sand pours into a glass flask and settles in wavy layers.
# =====================================================================================

class SandArt(Scene):
    title = "Sand Art"

    def setup(self):
        p = self.params
        self.layers = int(P(p, "layers", 8, 4, 14, int))
        self.W, self.H, self.cell = 192, 108, 10
        W, H = self.W, self.H
        yy, xx = np.mgrid[0:H, 0:W]
        u = np.clip((yy - 10) / (H - 12), 0, 1)
        hw = 46 + 18 * np.sin(np.pi * u) ** 1.5 - 8 * np.clip((u - 0.9) / 0.1, 0, 1) ** 2
        self.inside = (np.abs(xx - W / 2) < hw) & (yy >= 10) & (yy < H - 2)
        self.hw = hw[:, 0]
        self.g = np.where(self.inside, 0, -1).astype(np.int16)
        self.shade = np.zeros((H, W))
        self.cap = int(self.inside.sum())
        self.rate = self.cap * 0.94 / max(4.0, self.dur - 2.5)
        self.acc = 0.0
        self.sim = 0.0
        self.placed = 0
        self.layer = 0
        self.cols = np.array([self.pal.color(i) for i in range(len(self.pal.colors))] + list(GOLDS[:2]))
        self.last_tick = 0.0
        self.glass = darker(self.pal.ink, 0.1) if self.pal.light else (0.85, 0.95, 1.0)
        self.surface = H - 3

    def _nozzle(self, t):
        filled = np.nonzero((self.g > 0).any(1))[0]
        top = int(filled.min()) if len(filled) else self.H - 3
        span = max(4.0, self.hw[max(10, top - 2)] - 6)
        return int(self.W / 2 + span * (0.75 * math.sin(t * 1.3) + 0.25 * math.sin(t * 3.7 + 1)))

    def _update(self):
        g, s = self.g, self.shade
        d = 1 if self.rng.random() < 0.5 else -1
        for y in range(self.H - 2, 0, -1):
            row, below = g[y], g[y + 1]
            mv = (row > 0) & (below == 0)
            if mv.any():
                below[mv] = row[mv]
                s[y + 1][mv] = s[y][mv]
                row[mv] = 0
            for dd in (d, -d):
                tgt = np.roll(below, -dd)
                side = np.roll(row, -dd)
                mv = (row > 0) & (tgt == 0) & (side == 0)
                if dd == 1:
                    mv[-1] = False
                else:
                    mv[0] = False
                if mv.any():
                    idx = np.nonzero(mv)[0]
                    below[idx + dd] = row[idx]
                    s[y + 1][idx + dd] = s[y][idx]
                    row[idx] = 0

    def step(self, t, dt):
        self.sim += dt
        while self.sim >= 1 / 60:
            self.sim -= 1 / 60
            tt = t + dt - self.sim
            self.acc += self.rate / 60
            layer = min(self.layers - 1, int(self.placed / self.cap * self.layers / 0.94))
            if layer != self.layer:
                self.layer = layer
                self.sound(tt, "bell", 8 + layer % 8, 0.45)
            x0 = self._nozzle(tt)
            while self.acc >= 1 and self.placed < self.cap * 0.97:
                x = x0 + int(self.rng.integers(-1, 2))
                if self.g[10, x] == 0:
                    self.g[10, x] = 1 + layer % len(self.cols)
                    self.shade[10, x] = self.rng.uniform(-0.12, 0.12)
                    self.placed += 1
                self.acc -= 1
            self._update()
            if tt - self.last_tick > 0.09 and self.placed < self.cap * 0.96:
                self.last_tick = tt
                self.sound(tt, "tick", 14 + int(self.rng.integers(0, 5)), 0.1, x=x0 * self.cell)

    def draw(self, ctx, t):
        g = self.g
        filled = g > 0
        ci = np.clip(g - 1, 0, len(self.cols) - 1)
        rgb = self.cols[ci] * (1 + self.shade[..., None])
        ox, oy = (DW - self.W * self.cell) / 2, (DH - self.H * self.cell) / 2
        # glass back
        m = self.inside.astype(float) * 0.06
        paint_array(ctx, np.ones((self.H, self.W, 3)), ox, oy, self.W * self.cell, self.H * self.cell, alpha=m, smooth=True)
        paint_array(ctx, rgb, ox, oy, self.W * self.cell, self.H * self.cell, alpha=filled.astype(float), smooth=False)
        # glass outline + shine
        cols = np.nonzero(self.inside.any(0))[0]
        prof = []
        for y in range(8, self.H - 2):
            xs = np.nonzero(self.inside[y])[0]
            if len(xs):
                prof.append((y, xs[0], xs[-1] + 1))
        for side in (1, 2):
            polyline(ctx, [ox + q[side] * self.cell for q in prof], [oy + q[0] * self.cell for q in prof])
            glow_stroke(ctx, self.glass, 3, 0.7, core=False)
        ctx.new_path()
        ctx.move_to(ox + prof[-1][1] * self.cell, oy + prof[-1][0] * self.cell + 10)
        ctx.line_to(ox + prof[-1][2] * self.cell, oy + prof[-1][0] * self.cell + 10)
        glow_stroke(ctx, self.glass, 3, 0.7, core=False)
        sh = [q for q in prof if (q[0] - 8) / (self.H - 10) > 0.2]
        polyline(ctx, [ox + (q[1] + 4 + (q[2] - q[1]) * 0.08) * self.cell for q in sh[:len(sh) // 2]], [oy + q[0] * self.cell for q in sh[:len(sh) // 2]])
        ctx.set_source_rgba(1, 1, 1, 0.18)
        ctx.set_line_width(10)
        ctx.stroke()
        # the pouring stream
        if self.placed < self.cap * 0.96:
            x0 = ox + (self._nozzle(t) + 0.5) * self.cell
            col = self.cols[self.layer % len(self.cols)]
            ctx.rectangle(x0 - 5, 0, 10, oy + 11 * self.cell)
            ctx.set_source_rgba(*col, 0.9)
            ctx.fill()

    def hud(self):
        return f"{min(100, int(100 * self.placed / (self.cap * 0.94)))}% full"


# =====================================================================================
# Ball sort: tubes of mixed balls sorted move by move until every tube is one colour.
# =====================================================================================

def _solve(tubes, cap, limit=60000):
    start = tuple(tuple(x) for x in tubes)

    def done(st):
        return all(len(t) == 0 or (len(t) == cap and len(set(t)) == 1) for t in st)

    seen = {start}
    stack = [(start, [])]
    nodes = 0
    while stack:
        st, path = stack.pop()
        if done(st):
            return path
        nodes += 1
        if nodes > limit:
            return None
        moves = []
        for i, a in enumerate(st):
            if not a or (len(a) == cap and len(set(a)) == 1):
                continue
            top = a[-1]
            run = 1
            while run < len(a) and a[-1 - run] == top:
                run += 1
            for j, b in enumerate(st):
                if i == j or len(b) >= cap:
                    continue
                if b and b[-1] != top:
                    continue
                if not b and run == len(a):
                    continue  # pointless: moving a whole uniform tube into an empty one
                score = (3 if b else 0) + (2 if len(b) + 1 == cap and len(set(b)) <= 1 else 0)
                moves.append((score, i, j))
        moves.sort()
        for _, i, j in moves:
            nst = [list(x) for x in st]
            nst[j].append(nst[i].pop())
            key = tuple(tuple(x) for x in nst)
            if key in seen:
                continue
            seen.add(key)
            stack.append((key, path + [(i, j)]))
    return None


class BallSort(Scene):
    title = "Ball Sort"

    def setup(self):
        p = self.params
        self.m = int(P(p, "colors", 7, 4, 10, int))
        self.cap = 4
        self.nt = self.m + 2
        self.puzzles = []
        t = 0.6
        while t < self.dur - 6:
            pz = self._make()
            per = max(0.26, min(0.55, (self.dur / max(1, round(self.dur / 26)) - 3) / max(1, len(pz["moves"]))))
            pz.update({"t": t, "mt": per})
            pz["end"] = t + per * len(pz["moves"]) + 2.2
            if pz["end"] > self.dur - 0.3 and self.puzzles:
                break
            self.puzzles.append(pz)
            t = pz["end"] + 0.4
        vivid = [(1.0, 0.25, 0.3), (1.0, 0.6, 0.1), (1.0, 0.88, 0.15), (0.3, 0.85, 0.35), (0.1, 0.85, 0.95), (0.25, 0.45, 1.0), (0.65, 0.35, 1.0), (1.0, 0.45, 0.8), (0.95, 0.95, 0.95), (0.6, 1.0, 0.3)]
        self.cols = vivid[: self.m]
        self.moves_done = 0
        self.cur = 0

    def _make(self):
        for _ in range(30):
            balls = [c for c in range(self.m) for _ in range(self.cap)]
            self.rng.shuffle(balls)
            tubes = [balls[i * self.cap:(i + 1) * self.cap] for i in range(self.m)] + [[], []]
            mv = _solve(tubes, self.cap)
            if mv:
                return {"start": tubes, "moves": mv}
        tubes = [[c] * self.cap for c in range(self.m)] + [[], []]
        return {"start": tubes, "moves": []}

    def _layout(self):
        n = self.nt
        gap = min(150, 1500 / n)
        xs = 960 + (np.arange(n) - (n - 1) / 2) * gap
        return xs, 930.0, min(44.0, gap * 0.31)

    def _state(self, pz, t):
        tubes = [list(x) for x in pz["start"]]
        k = int((t - pz["t"]) // pz["mt"])
        k = max(0, min(len(pz["moves"]), k))
        for i, j in pz["moves"][:k]:
            tubes[j].append(tubes[i].pop())
        frac = (t - pz["t"]) / pz["mt"] - k
        cur = pz["moves"][k] if k < len(pz["moves"]) and t >= pz["t"] else None
        return tubes, cur, frac, k

    def step(self, t, dt):
        for pz in self.puzzles:
            for k, (i, j) in enumerate(pz["moves"]):
                land = pz["t"] + (k + 0.86) * pz["mt"]
                if t < land <= t + dt:
                    tubes, _, _, _ = self._state(pz, pz["t"] + (k + 1) * pz["mt"] + 1e-6)
                    c = tubes[j][-1]
                    self.moves_done += 1
                    xs, _, _ = self._layout()
                    self.sound(land, "pluck", 5 + c * 2 % 14, 0.55, x=xs[j])
                    if len(tubes[j]) == self.cap and len(set(tubes[j])) == 1:
                        self.sound(land + 0.05, "bell", 10 + c % 8, 0.5, x=xs[j])
                lift = pz["t"] + (k + 0.05) * pz["mt"]
                if t < lift <= t + dt:
                    self.sound(lift, "tick", 17, 0.2)
            solved = pz["t"] + len(pz["moves"]) * pz["mt"] + 0.2
            if t < solved <= t + dt:
                for q, s in enumerate((10, 12, 14, 17, 19)):
                    self.sound(solved + q * 0.07, "bell", s, 0.4)

    def draw(self, ctx, t):
        pz = None
        for p in self.puzzles:
            if p["t"] - 0.5 <= t < p["end"] + 0.4:
                pz = p
        if pz is None:
            return
        a = clamp01(min((t - pz["t"] + 0.5) / 0.5, (pz["end"] + 0.4 - t) / 0.4))
        tubes, cur, frac, k = self._state(pz, t)
        xs, base, r = self._layout()
        tw, th = r * 2.5, self.cap * r * 2.15 + r * 1.2
        top = base - th
        lift_y = top - r * 2.2
        solved = t >= pz["t"] + len(pz["moves"]) * pz["mt"]
        for i in range(self.nt):
            full = len(tubes[i]) == self.cap and len(set(tubes[i])) == 1
            rounded_rect(ctx, xs[i] - tw / 2, top, tw, th, tw / 2)
            ctx.set_source_rgba(1, 1, 1, 0.06 * a)
            ctx.fill_preserve()
            if full:
                ctx.set_source_rgba(*self.cols[tubes[i][0]], 0.9 * a)
                ctx.set_line_width(4)
            else:
                ctx.set_source_rgba(0.85, 0.92, 1.0, 0.55 * a)
                ctx.set_line_width(3)
            ctx.stroke()
            moving = cur is not None and cur[0] == i
            for q, c in enumerate(tubes[i]):
                if moving and q == len(tubes[i]) - 1:
                    continue
                glossy(ctx, xs[i], base - r * 1.15 - q * r * 2.15, r, self.cols[c], a=a)
            if full:
                sparkle(ctx, xs[i] + tw * 0.3, top + 10, 14 + 6 * math.sin(t * 5 + i), 0.8 * a)
        if cur is not None and not solved:
            i, j = cur
            c = tubes[i][-1]
            y0 = base - r * 1.15 - (len(tubes[i]) - 1) * r * 2.15
            y1 = base - r * 1.15 - len(tubes[j]) * r * 2.15
            if frac < 0.3:
                u = ease_in_out(frac / 0.3)
                x, y = xs[i], y0 + (lift_y - y0) * u
            elif frac < 0.65:
                u = ease_in_out((frac - 0.3) / 0.35)
                x, y = xs[i] + (xs[j] - xs[i]) * u, lift_y - math.sin(math.pi * u) * 40
            else:
                u = clamp01((frac - 0.65) / 0.21) ** 2
                x, y = xs[j], lift_y + (y1 - lift_y) * u
            glossy(ctx, x, y, r, self.cols[c], a=a)
        if solved:
            f = clamp01((t - pz["t"] - len(pz["moves"]) * pz["mt"]) / 0.4)
            text(ctx, "Sorted!", 960, 200, 70, self.pal.ink, f * a)

    def hud(self):
        return f"Moves: {self.moves_done}"


SCENES = {
    "double_pendulums": DoublePendulums,
    "newtons_cradle": NewtonsCradle,
    "coin_funnel": CoinFunnel,
    "spin_polygon": SpinPolygon,
    "break_rings": BreakRings,
    "domino_run": DominoRun,
    "sand_art": SandArt,
    "ball_sort": BallSort,
}
