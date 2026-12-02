"""3D scenes: cube wave, 3D pipes, golden gyroscope, morphing point-cloud shapes, neon tunnel.
Plain numpy 3D: rotate, project with perspective, sort back to front, draw with cairo."""
import math

import cairo
import numpy as np

from common import DH, DW, TAU, circle, clamp01, darker, ease_in_out, lighter
from fx import CHROME, GOLD, GOLDS, glow_stroke, hsv, metal_ball, mix, project, rot3, soft_glow, sparkle
from scenes import P, Scene


# =====================================================================================
# Cube wave: a field of columns rising and falling in waves (radial, diagonal, spiral).
# =====================================================================================

class CubeWave(Scene):
    title = "Cube Wave"

    MODES = ["radial", "diagonal", "spiral", "ripple"]

    def setup(self):
        p = self.params
        self.n = int(P(p, "grid", 11, 7, 15, int))
        self.gold = str(p.get("colors") or ("gold" if self.rng.random() < 0.45 else "palette")) == "gold"
        m0 = int(self.rng.integers(0, 4))
        k = max(1, min(4, int(self.dur // 15)))
        self.modes = [self.MODES[(m0 + i) % 4] for i in range(k)]
        self.sl = self.dur / k
        n = self.n
        i, j = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
        self.i, self.j = i.ravel(), j.ravel()
        c = (n - 1) / 2
        self.d = np.hypot(self.i - c, self.j - c)
        self.a = np.arctan2(self.j - c, self.i - c)
        self.order = np.argsort(self.i + self.j, kind="stable")
        self.cw = min(64.0, 660.0 / n)
        self.ch = self.cw * 0.5
        self.w = 2.2
        self.prev = None
        self.cur = -1

    def _phase(self, mode):
        n = self.n
        if mode == "radial":
            return self.d * 0.75
        if mode == "diagonal":
            return (self.i + self.j) * 0.45
        if mode == "spiral":
            return self.d * 0.5 + self.a
        return np.sin(self.i * 0.9) * 1.2 + np.cos(self.j * 0.9) * 1.2

    def _h(self, t):
        k = min(len(self.modes) - 1, int(t / self.sl))
        ph = self._phase(self.modes[k])
        h = 0.5 + 0.5 * np.sin(self.w * t - ph)
        if k > 0 and t - k * self.sl < 1.5:
            u = ease_in_out((t - k * self.sl) / 1.5)
            h0 = 0.5 + 0.5 * np.sin(self.w * t - self._phase(self.modes[k - 1]))
            h = h0 + (h - h0) * u
        return h, k

    def step(self, t, dt):
        h, k = self._h(t + dt)
        if k != self.cur:
            self.cur = k
            if t > 0:
                self.sound(t + dt, "whoosh", 1, 0.45)
        crest = h > 0.985
        if self.prev is not None:
            new = np.nonzero(crest & ~self.prev)[0]
            if len(new):
                rings = sorted(set(int(self.d[x] * 1.3) for x in new))
                for r in rings[:3]:
                    self.sound(t + dt, "marimba", 3 + r % 14, 0.45)
        self.prev = crest

    def draw(self, ctx, t):
        h, _ = self._h(t)
        cw, ch = self.cw, self.ch
        cx, cy = 960, 545 - self.n * ch / 2 + 80
        H = 170 + 0 * h
        for idx in self.order:
            i, j = self.i[idx], self.j[idx]
            x = cx + (i - j) * cw
            y = cy + (i + j) * ch
            hh = 30 + 230 * h[idx]
            top = y - hh
            if self.gold:
                col = mix(GOLDS[3], GOLDS[2], h[idx])
            else:
                col = self.pal.at(h[idx] * 0.85 + 0.075)
            # left face
            ctx.new_path()
            ctx.move_to(x - cw, top)
            ctx.line_to(x, top + ch)
            ctx.line_to(x, y + ch)
            ctx.line_to(x - cw, y)
            ctx.close_path()
            ctx.set_source_rgb(*darker(col, 0.3))
            ctx.fill()
            ctx.new_path()
            ctx.move_to(x + cw, top)
            ctx.line_to(x, top + ch)
            ctx.line_to(x, y + ch)
            ctx.line_to(x + cw, y)
            ctx.close_path()
            ctx.set_source_rgb(*darker(col, 0.52))
            ctx.fill()
            ctx.new_path()
            ctx.move_to(x, top - ch)
            ctx.line_to(x + cw, top)
            ctx.line_to(x, top + ch)
            ctx.line_to(x - cw, top)
            ctx.close_path()
            g = cairo.LinearGradient(x - cw, top - ch, x + cw, top + ch)
            g.add_color_stop_rgb(0, *lighter(col, 0.45))
            g.add_color_stop_rgb(1, *col)
            ctx.set_source(g)
            ctx.fill()
            ctx.new_path()
            ctx.move_to(x - cw, top)
            ctx.line_to(x, top - ch)
            ctx.line_to(x + cw, top)
            ctx.set_source_rgba(1, 1, 1, 0.35 + 0.4 * h[idx])
            ctx.set_line_width(1.5)
            ctx.stroke()
            if self.gold and h[idx] > 0.97:
                sparkle(ctx, x, top - ch * 0.2, 16, (h[idx] - 0.97) / 0.03)

    def hud(self):
        return None


# =====================================================================================
# 3D pipes: shiny pipes grow through a 3D grid, turning corners, filling the space.
# =====================================================================================

DIRS = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]])


class Pipes3D(Scene):
    title = "3D Pipes"

    def setup(self):
        p = self.params
        self.G = int(P(p, "grid", 9, 6, 12, int))
        self.np = int(P(p, "pipes", 5, 2, 8, int))
        self.speed = P(p, "speed", 7.0, 3.0, 14.0)
        self.metal = bool(self.rng.random() < 0.5)
        k = max(1, int(self.dur // 22))
        self.rounds = [(i * self.dur / k, (i + 1) * self.dur / k) for i in range(k)]
        self.cur = -1
        self.sim = 0.0

    def _start_round(self, t):
        self.occ = np.zeros((self.G,) * 3, bool)
        self.segs = []  # (p0, p1, col_index, t_start, t_end)
        self.joints = []  # (pos, col_index, t)
        self.pipes = []
        self.ncol = 0
        self.t_round = t
        for _ in range(self.np):
            self._new_pipe(t)

    def _new_pipe(self, t):
        free = np.argwhere(~self.occ)
        if not len(free):
            return
        pos = free[int(self.rng.integers(0, len(free)))]
        self.occ[tuple(pos)] = True
        ci = self.ncol
        self.ncol += 1
        self.pipes.append({"pos": pos, "dir": int(self.rng.integers(0, 6)), "col": ci, "t": t, "alive": True})
        self.joints.append((pos.copy(), ci, t))
        self.sound(t, "bell", 6 + ci % 8, 0.35)

    def _advance(self, pp, t):
        opts = [pp["dir"]] if self.rng.random() < 0.65 else []
        opts += [d for d in self.rng.permutation(6) if d != pp["dir"]]
        for d in opts:
            nxt = pp["pos"] + DIRS[d]
            if np.all(nxt >= 0) and np.all(nxt < self.G) and not self.occ[tuple(nxt)]:
                if d != pp["dir"]:
                    self.joints.append((pp["pos"].copy(), pp["col"], t))
                    self.sound(t, "pluck", 4 + (pp["col"] * 3 + len(self.segs)) % 12, 0.35)
                self.occ[tuple(nxt)] = True
                self.segs.append((pp["pos"].copy(), nxt.copy(), pp["col"], t, t + 1 / self.speed))
                pp["pos"], pp["dir"] = nxt, d
                return True
        self.joints.append((pp["pos"].copy(), pp["col"], t))
        pp["alive"] = False
        return False

    def step(self, t, dt):
        r = min(len(self.rounds) - 1, int((t + dt) / (self.dur / len(self.rounds))))
        if r != self.cur:
            self.cur = r
            self._start_round(t + dt)
        end = self.rounds[r][1]
        if t + dt > end - 2.5:
            return
        self.sim += dt
        while self.sim >= 1 / self.speed:
            self.sim -= 1 / self.speed
            ts = t + dt - self.sim
            for pp in list(self.pipes):
                if pp["alive"]:
                    self._advance(pp, ts)
            alive = sum(pp["alive"] for pp in self.pipes)
            while alive < self.np and self.occ.mean() < 0.55:
                self._new_pipe(ts)
                alive += 1

    def _col(self, ci):
        if self.metal:
            return [GOLD, CHROME, (1.0, 0.55, 0.3), (0.6, 0.8, 1.0)][ci % 4]
        return self.pal.color(ci)

    def draw(self, ctx, t):
        if self.cur < 0:
            return
        r0, r1 = self.rounds[self.cur]
        a = clamp01(min((t - r0) / 0.5, (r1 - t) / 1.2))
        sp = 70.0
        off = (self.G - 1) / 2
        ay = 0.18 * t + 0.6
        ax = -0.5
        items = []
        if self.segs:
            P0 = np.array([s[0] for s in self.segs], float)
            P1 = np.array([s[1] for s in self.segs], float)
            u = np.clip((t - np.array([s[3] for s in self.segs])) / (1 / self.speed), 0, 1)
            P1 = P0 + (P1 - P0) * u[:, None]
            Q0 = rot3((P0 - off) * sp, ax, ay)
            Q1 = rot3((P1 - off) * sp, ax, ay)
            x0, y0, s0 = project(Q0, 960, 545, 1500, 1400)
            x1, y1, s1 = project(Q1, 960, 545, 1500, 1400)
            z = (Q0[:, 2] + Q1[:, 2]) / 2
            for k in range(len(self.segs)):
                items.append((z[k], 0, k, x0[k], y0[k], x1[k], y1[k], (s0[k] + s1[k]) / 2))
        if self.joints:
            J = np.array([j[0] for j in self.joints], float)
            Qj = rot3((J - off) * sp, ax, ay)
            xj, yj, sj = project(Qj, 960, 545, 1500, 1400)
            for k in range(len(self.joints)):
                if self.joints[k][2] <= t:
                    items.append((Qj[k, 2] - 1, 1, k, xj[k], yj[k], 0, 0, sj[k]))
        items.sort(key=lambda it: -it[0])
        ctx.set_line_cap(cairo.LINE_CAP_BUTT)
        for z, kind, k, xa, ya, xb, yb, s in items:
            w = 24 * s
            if kind == 0:
                col = self._col(self.segs[k][2])
                fog = clamp01(0.55 + (-z) / 900)
                ctx.new_path()
                ctx.move_to(xa, ya)
                ctx.line_to(xb, yb)
                ctx.set_source_rgba(*darker(col, 0.65), a)
                ctx.set_line_width(w)
                ctx.stroke()
                ctx.new_path()
                ctx.move_to(xa, ya)
                ctx.line_to(xb, yb)
                ctx.set_source_rgba(*mix(darker(col, 0.5), col, fog), a)
                ctx.set_line_width(w * 0.7)
                ctx.stroke()
                dx, dy = xb - xa, yb - ya
                L = math.hypot(dx, dy) + 1e-6
                nx, ny = -dy / L, dx / L
                if ny > 0:
                    nx, ny = -nx, -ny
                ctx.new_path()
                ctx.move_to(xa + nx * w * 0.18, ya + ny * w * 0.18)
                ctx.line_to(xb + nx * w * 0.18, yb + ny * w * 0.18)
                ctx.set_source_rgba(*lighter(col, 0.7), 0.85 * a)
                ctx.set_line_width(w * 0.16)
                ctx.stroke()
            else:
                metal_ball(ctx, xa, ya, w * 0.62, self._col(self.joints[k][1]), a)

    def hud(self):
        return f"Pipes: {getattr(self, 'ncol', 0)}"


# =====================================================================================
# Golden gyroscope: nested rings spinning on different axes around a glowing core.
# =====================================================================================

class Gyroscope(Scene):
    title = "Golden Gyroscope"

    def setup(self):
        p = self.params
        self.n = int(P(p, "rings", 6, 3, 9, int))
        self.gold = str(p.get("colors") or "gold") != "palette"
        self.R = np.linspace(440, 150, self.n)
        self.spd = self.rng.uniform(0.25, 0.9, (self.n, 2)) * np.where(self.rng.random((self.n, 2)) < 0.5, -1, 1)
        self.ph = self.rng.uniform(0, TAU, (self.n, 2))
        ang = np.linspace(0, TAU, 97)
        self.circle = np.stack([np.cos(ang), np.sin(ang), np.zeros_like(ang)], 1)
        self.L = np.array([-0.45, -0.65, -0.6])
        self.L /= np.linalg.norm(self.L)
        self.prev = np.zeros(self.n)

    def _rings(self, t):
        out = []
        for k in range(self.n):
            ax = self.ph[k, 0] + self.spd[k, 0] * t
            ay = self.ph[k, 1] + self.spd[k, 1] * t * 0.8
            pts = rot3(self.circle * self.R[k], ax, ay, 0.0)
            nrm = rot3(np.array([[0.0, 0.0, 1.0]]), ax, ay, 0.0)[0]
            out.append((pts, nrm))
        return out

    def step(self, t, dt):
        rings = self._rings(t + dt)
        for k, (_, nrm) in enumerate(rings):
            face = abs(nrm[2])
            if face > 0.985 and self.prev[k] <= 0.985:
                self.sound(t + dt, "bell", 3 + 2 * k, 0.45)
                self.sound(t + dt, "glass", 10 + k, 0.2)
            if face < 0.06 and self.prev[k] >= 0.06:
                self.sound(t + dt, "pluck", 8 + 2 * k, 0.3)
            self.prev[k] = face

    def draw(self, ctx, t):
        rings = self._rings(t)
        segs = []
        for k, (pts, nrm) in enumerate(rings):
            x, y, s = project(pts, 960, 545, 1700, 1700)
            rad = pts / self.R[k]
            spec = np.clip(rad @ (-self.L), 0, 1) ** 10
            face = abs(nrm[2])
            for i in range(len(pts) - 1):
                z = (pts[i, 2] + pts[i + 1, 2]) / 2
                segs.append((z, k, x[i], y[i], x[i + 1], y[i + 1], (s[i] + s[i + 1]) / 2, (spec[i] + spec[i + 1]) / 2, face))
        segs.sort(key=lambda q: -q[0])
        core = 0.5 + 0.5 * math.sin(t * 2.0)
        drew_core = False
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        for z, k, xa, ya, xb, yb, s, spec, face in segs:
            if not drew_core and z < 0:
                soft_glow(ctx, 960, 545, 200, GOLD if self.gold else self.pal.color(0), 0.25 + 0.15 * core)
                metal_ball(ctx, 960, 545, 70, GOLD if self.gold else self.pal.color(0), 1.0, glow=0.8)
                drew_core = True
            col = GOLDS[k % len(GOLDS)] if self.gold else self.pal.color(k)
            depth = clamp01(0.55 - z / 900)
            base = mix(darker(col, 0.55), col, depth)
            ctx.new_path()
            ctx.move_to(xa, ya)
            ctx.line_to(xb, yb)
            ctx.set_source_rgb(*mix(base, (1, 1, 1), spec * 0.85))
            ctx.set_line_width((10 + 6 * k / self.n) * s)
            ctx.stroke()
        if not drew_core:
            soft_glow(ctx, 960, 545, 200, GOLD if self.gold else self.pal.color(0), 0.25 + 0.15 * core)
            metal_ball(ctx, 960, 545, 70, GOLD if self.gold else self.pal.color(0), 1.0, glow=0.8)
        for z, k, xa, ya, xb, yb, s, spec, face in segs:
            if spec > 0.93 and z < 0:
                sparkle(ctx, xa, ya, 22 * spec, (spec - 0.93) / 0.07)
                break

    def hud(self):
        return None


# =====================================================================================
# Morphing 3D shapes: a cloud of glowing points turns from sphere to cube to torus to helix…
# =====================================================================================

def _shape3d(kind, n, rng):
    i = np.arange(n) + 0.5
    if kind == "sphere":
        phi = np.arccos(1 - 2 * i / n)
        th = math.pi * (1 + 5 ** 0.5) * i
        p = np.stack([np.cos(th) * np.sin(phi), np.cos(phi), np.sin(th) * np.sin(phi)], 1)
    elif kind == "cube":
        f = rng.integers(0, 6, n)
        u, v = rng.uniform(-1, 1, n), rng.uniform(-1, 1, n)
        p = np.zeros((n, 3))
        ax = f // 2
        sgn = np.where(f % 2 == 0, 1.0, -1.0)
        for a in range(3):
            m = ax == a
            b, c = (a + 1) % 3, (a + 2) % 3
            p[m, a] = sgn[m]
            p[m, b] = u[m]
            p[m, c] = v[m]
        p *= 0.75
    elif kind == "torus":
        a, b = TAU * i / n * 23, TAU * i / n
        p = np.stack([(0.75 + 0.3 * np.cos(a)) * np.cos(b), 0.3 * np.sin(a), (0.75 + 0.3 * np.cos(a)) * np.sin(b)], 1)
    elif kind == "helix":
        s = i / n
        strand = (np.arange(n) % 2) * math.pi
        a = s * TAU * 3 + strand
        p = np.stack([0.45 * np.cos(a), (s - 0.5) * 2, 0.45 * np.sin(a)], 1)
    elif kind == "star":
        a = TAU * i / n * 1
        k = 5
        r = 0.45 + 0.55 * np.abs(np.cos(k * a / 2)) ** 3
        h = rng.uniform(-0.18, 0.18, n)
        p = np.stack([r * np.cos(a), r * np.sin(a), h], 1)
    else:  # galaxy
        arm = np.arange(n) % 3
        s = rng.random(n) ** 0.7
        a = s * 5 + arm * TAU / 3
        p = np.stack([s * np.cos(a), rng.normal(0, 0.04, n), s * np.sin(a)], 1)
        p += rng.normal(0, 0.03, (n, 3))
    key = np.arctan2(p[:, 2], p[:, 0]) + p[:, 1] * 4
    return p[np.argsort(key)]


class Morph3D(Scene):
    title = "Morphing Shapes"

    def setup(self):
        p = self.params
        self.n = int(P(p, "points", 900, 300, 1500, int))
        kinds = ["sphere", "cube", "torus", "helix", "star", "galaxy"]
        k = max(2, min(6, int(self.dur // 8)))
        first = int(self.rng.integers(0, 6))
        self.kinds = [kinds[(first + i) % 6] for i in range(k)]
        self.shapes = [_shape3d(kd, self.n, self.rng) * 380 for kd in self.kinds]
        self.sl = self.dur / k
        self.hue = np.linspace(0, 1, self.n)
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
            self.sound(t + dt, "glass", 10 + int((t + dt) / 0.7) % 7, 0.18)
        if k + 1 < len(self.shapes) and lt > self.sl - mt and self.m != k:
            self.m = k
            self.sound(t + dt, "whoosh", 1, 0.5)
            end = (k + 1) * self.sl
            for j, s in enumerate((7, 9, 11)):
                self.sound(end + j * 0.06, "bell", s + k % 4, 0.4)

    def draw(self, ctx, t):
        pts, k, u = self._pts(t)
        q = rot3(pts, 0.35 * math.sin(t * 0.3) - 0.25, 0.45 * t, 0.0)
        x, y, s = project(q, 960, 545, 1500, 1500)
        order = np.argsort(-q[:, 2])
        for i in order:
            depth = clamp01(0.5 - q[i, 2] / 800)
            col = hsv(self.hue[i] * 0.8 + 0.05 * t, 0.7, 0.55 + 0.45 * depth)
            circle(ctx, x[i], y[i], 3.2 * s[i] + 1.2, col, 0.55 + 0.45 * depth)
        if u == 0:
            rng = np.random.default_rng(int(t * 4))
            for i in rng.integers(0, self.n, 4):
                if q[i, 2] < 0:
                    tw = 0.5 + 0.5 * math.sin(t * 5 + i)
                    sparkle(ctx, x[i], y[i], 12 * tw, tw)

    def hud(self):
        return None


# =====================================================================================
# Neon tunnel: flying through rings of light along a winding path.
# =====================================================================================

class NeonTunnel(Scene):
    title = "Neon Tunnel"

    def setup(self):
        p = self.params
        self.sides = int(P(p, "sides", 6, 0, 8, int))
        self.space = 140.0
        self.count = 28
        self.speed = P(p, "speed", 600, 250, 1200)
        self.passed = 0

    def _dist(self, t):
        return self.speed * (t + 0.25 * math.sin(t * 0.4) / 0.4)

    def _center(self, z):
        return 260 * math.sin(z * 0.0011), 170 * math.cos(z * 0.0008)

    def step(self, t, dt):
        k = int(self._dist(t + dt) / self.space)
        while self.passed < k:
            self.passed += 1
            m = self.passed
            self.sound(t + dt, "tick", 12, 0.25)
            if m % 2 == 0:
                melody = [0, 2, 4, 7, 9, 7, 4, 2]
                self.sound(t + dt, "marimba", 5 + melody[(m // 2) % 8], 0.45)
            if m % 16 == 0:
                self.sound(t + dt, "bell", 12, 0.4)

    def draw(self, ctx, t):
        d = self._dist(t)
        k0 = int(d / self.space)
        cam = self._center(d)
        n = self.sides if self.sides >= 3 else 40
        rot = 0.15 * t
        prev = None
        for m in range(k0 + self.count, k0, -1):
            z = m * self.space - d
            if z <= 20:
                continue
            cx, cy = self._center(m * self.space)
            f = 700 / z
            R = 520
            ang = rot + m * 0.06 + TAU * np.arange(n + 1) / n
            xs = 960 + ((cx - cam[0]) + R * np.cos(ang)) * f
            ys = 545 + ((cy - cam[1]) + R * np.sin(ang)) * f
            fade = clamp01(1 - z / (self.count * self.space)) * clamp01(z / 300)
            col = hsv(m * 0.035 + 0.02 * t, 0.8, 1.0)
            ctx.new_path()
            ctx.move_to(xs[0], ys[0])
            for x, y in zip(xs[1:], ys[1:]):
                ctx.line_to(x, y)
            glow_stroke(ctx, col, max(1.0, 5 * f), fade, layers=2 if z < 1500 else 1)
            if prev is not None and self.sides >= 3:
                px, py, pf = prev
                ctx.new_path()
                for i in range(n):
                    ctx.move_to(px[i], py[i])
                    ctx.line_to(xs[i], ys[i])
                ctx.set_source_rgba(*col, 0.35 * fade)
                ctx.set_line_width(max(0.8, 2 * f))
                ctx.stroke()
            prev = (xs, ys, f)

    def hud(self):
        return None


SCENES = {
    "cube_wave": CubeWave,
    "pipes_3d": Pipes3D,
    "gyroscope": Gyroscope,
    "morph_3d": Morph3D,
    "neon_tunnel": NeonTunnel,
}
