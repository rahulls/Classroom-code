"""Mechanism scenes: a brass gear train, sorting algorithms with sound, maze build & solve."""
import math

import cairo
import numpy as np

from common import DH, DW, TAU, circle, clamp01, darker, ease_in_out, ease_out_back, glossy, lighter, text
from fx import BRASS, CHROME, GOLD, glow_stroke, hsv, metal_ball, metal_fill, polyline, soft_glow, sparkle
from scenes import P, Scene


# =====================================================================================
# Gear train: brass, gold and chrome gears pop in, mesh, and spin faster and faster.
# =====================================================================================

class GearTrain(Scene):
    title = "Gear Train"

    def setup(self):
        p = self.params
        n = int(P(p, "gears", 7, 4, 10, int))
        rng = self.rng
        pitch = 34.0
        teeth = [int(rng.choice([12, 16, 20, 24, 30, 36, 44])) for _ in range(n)]
        r = [N * pitch / TAU for N in teeth]
        pos = [np.array([0.0, 0.0])]
        ang = []
        for i in range(1, n):
            a = math.radians(float(rng.uniform(-40, 40)))
            ang.append(a)
            pos.append(pos[-1] + (r[i - 1] + r[i]) * np.array([math.cos(a), math.sin(a)]))
        P_ = np.array(pos)
        lo = (P_ - np.array(r)[:, None]).min(0)
        hi = (P_ + np.array(r)[:, None]).max(0)
        s = min(1700 / (hi[0] - lo[0]), 900 / (hi[1] - lo[1]), 1.4)
        c = (lo + hi) / 2
        self.pos = (P_ - c) * s + np.array([960, 545])
        self.r = np.array(r) * s
        self.N = teeth
        self.mod = pitch * s / math.pi
        # angular speed ratios and meshing phases
        self.ratio = [1.0]
        self.phase = [0.0]
        for i in range(1, n):
            self.ratio.append(-self.ratio[-1] * teeth[i - 1] / teeth[i])
            th = ang[i - 1]
            ph = th + math.pi - (teeth[i - 1] / teeth[i]) * (self.phase[-1] - th) + math.pi / teeth[i]
            self.phase.append(ph)
        mats = [BRASS, GOLD, CHROME, (0.85, 0.5, 0.3)]
        self.mat = [mats[int(rng.integers(0, 4))] for _ in range(n)]
        self.appear = [0.4 + i * min(0.7, self.dur * 0.25 / n) for i in range(n)]
        self.start = self.appear[-1] + 0.8
        self.profile = []
        for N in teeth:
            k = np.arange(N * 8)
            a = TAU * k / (N * 8)
            f = (k % 8) / 8
            tooth = np.where((f > 0.12) & (f < 0.5), 1.0, np.where((f >= 0.5) & (f < 0.62), 1 - (f - 0.5) / 0.12, np.where(f <= 0.12, f / 0.12, 0.0)))
            self.profile.append((a, tooth))
        self.clicks = 0

    def _theta(self, t):
        if t < self.start:
            return 0.0
        x = t - self.start
        w0 = 1.0 + 2.2 * clamp01(x / (self.dur - self.start))
        return 0.5 * x * x * 0.08 + 0.5 * x if x < 3 else 0.5 * 9 * 0.08 + 1.5 + (x - 3) * w0

    def step(self, t, dt):
        for i, ta in enumerate(self.appear):
            if t < ta <= t + dt:
                self.sound(ta, "thud", 1, 0.6, x=self.pos[i][0])
                self.sound(ta, "marimba", 3 + int(30 / self.N[i] * 3), 0.5, x=self.pos[i][0])
        if t < self.start <= t + dt:
            self.sound(self.start, "whoosh", 1, 0.5)
        big = int(np.argmax(self.N))
        th = abs(self._theta(t + dt) * self.ratio[big])
        k = int(th / (TAU / self.N[big]))
        if k > self.clicks:
            self.clicks = k
            self.sound(t + dt, "tick", 15 + k % 3, 0.4, x=self.pos[big][0])
            if k % self.N[big] == 0:
                self.sound(t + dt, "bell", 9, 0.35)

    def _gear(self, ctx, i, rot, scale):
        a, tooth = self.profile[i]
        r = self.r[i] * scale
        rr = r - self.mod * 0.6 * scale + tooth * self.mod * 1.25 * scale
        cx, cy = self.pos[i]
        xs = cx + rr * np.cos(a + rot)
        ys = cy + rr * np.sin(a + rot)
        polyline(ctx, xs, ys, close=True)
        ctx.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
        ctx.new_sub_path()
        ctx.arc(cx, cy, r * 0.18, 0, TAU)
        holes = 5 if self.N[i] >= 20 else 0
        for h in range(holes):
            ha = rot + TAU * h / holes
            hx, hy = cx + r * 0.5 * math.cos(ha), cy + r * 0.5 * math.sin(ha)
            ctx.new_sub_path()
            ctx.arc(hx, hy, r * 0.17, 0, TAU)
        col = self.mat[i]
        ctx.set_source(metal_fill(ctx, cx - r, cy - r, cx + r, cy + r, col))
        ctx.fill_preserve()
        ctx.set_source_rgba(*darker(col, 0.6), 0.9)
        ctx.set_line_width(2)
        ctx.stroke()
        ctx.set_fill_rule(cairo.FILL_RULE_WINDING)
        ctx.new_path()
        ctx.arc(cx, cy, r * 0.72, 0, TAU)
        ctx.set_source_rgba(*darker(col, 0.5), 0.35)
        ctx.set_line_width(3)
        ctx.stroke()
        metal_ball(ctx, cx, cy, r * 0.13, CHROME, 1.0)

    def draw(self, ctx, t):
        th = self._theta(t)
        for i in range(len(self.N)):
            s = ease_out_back(clamp01((t - self.appear[i]) / 0.45))
            if s <= 0:
                continue
            self._gear(ctx, i, self.phase[i] + th * self.ratio[i], s)
        if t > self.start:
            big = int(np.argmax(self.N))
            cx, cy = self.pos[big]
            tw = 0.5 + 0.5 * math.sin(t * 3)
            sparkle(ctx, cx - self.r[big] * 0.4, cy - self.r[big] * 0.55, 20 * tw, tw)

    def hud(self):
        return f"{len(self.N)} gears"


# =====================================================================================
# Sorting with sound: rainbow bars sorted by different methods, each step a tone.
# =====================================================================================

def _ops(name, a):
    a = list(a)
    ops = []
    n = len(a)

    def swap(i, j):
        a[i], a[j] = a[j], a[i]
        ops.append(("swap", i, j))

    def setv(i, v):
        a[i] = v
        ops.append(("set", i, v))

    if name == "Bubble":
        for e in range(n - 1, 0, -1):
            done = True
            for i in range(e):
                ops.append(("cmp", i, i + 1))
                if a[i] > a[i + 1]:
                    swap(i, i + 1)
                    done = False
            if done:
                break
    elif name == "Insertion":
        for i in range(1, n):
            j = i
            while j > 0 and a[j - 1] > a[j]:
                ops.append(("cmp", j - 1, j))
                swap(j - 1, j)
                j -= 1
    elif name == "Selection":
        for i in range(n - 1):
            m = i
            for j in range(i + 1, n):
                ops.append(("cmp", m, j))
                if a[j] < a[m]:
                    m = j
            if m != i:
                swap(i, m)
    elif name == "Quick":
        def qs(lo, hi):
            if lo >= hi:
                return
            pv = a[hi]
            i = lo
            for j in range(lo, hi):
                ops.append(("cmp", j, hi))
                if a[j] < pv:
                    swap(i, j)
                    i += 1
            swap(i, hi)
            qs(lo, i - 1)
            qs(i + 1, hi)
        qs(0, n - 1)
    elif name == "Merge":
        def ms(lo, hi):
            if hi - lo <= 1:
                return
            mid = (lo + hi) // 2
            ms(lo, mid)
            ms(mid, hi)
            L, R = a[lo:mid], a[mid:hi]
            i = j = 0
            for k in range(lo, hi):
                if j >= len(R) or (i < len(L) and L[i] <= R[j]):
                    setv(k, L[i])
                    i += 1
                else:
                    setv(k, R[j])
                    j += 1
        ms(0, n)
    elif name == "Heap":
        def sift(s, e):
            r = s
            while 2 * r + 1 <= e:
                c = 2 * r + 1
                if c + 1 <= e and a[c] < a[c + 1]:
                    c += 1
                ops.append(("cmp", r, c))
                if a[r] < a[c]:
                    swap(r, c)
                    r = c
                else:
                    return
        for s in range(n // 2 - 1, -1, -1):
            sift(s, n - 1)
        for e in range(n - 1, 0, -1):
            swap(0, e)
            sift(0, e - 1)
    elif name == "Shell":
        g = n // 2
        while g > 0:
            for i in range(g, n):
                j = i
                while j >= g and a[j - g] > a[j]:
                    ops.append(("cmp", j - g, j))
                    swap(j - g, j)
                    j -= g
            g //= 2
    else:  # Radix (LSD, base 4)
        mx = max(a)
        e = 1
        while mx // e > 0:
            buckets = [[] for _ in range(4)]
            for v in a:
                buckets[(v // e) % 4].append(v)
            k = 0
            for b in buckets:
                for v in b:
                    setv(k, v)
                    k += 1
            e *= 4
    return ops


class SortingSounds(Scene):
    title = "Sorting with Sound"

    ALGOS = ["Quick", "Merge", "Heap", "Shell", "Radix", "Insertion", "Bubble", "Selection"]

    def setup(self):
        p = self.params
        self.n = int(P(p, "bars", 90, 30, 180, int))
        k = max(1, min(5, int(self.dur // 14)))
        fast = ["Quick", "Merge", "Heap", "Shell", "Radix"]
        slow = ["Insertion", "Bubble", "Selection"]
        pick = list(self.rng.permutation(fast))[: max(1, k - 1)] + ([str(self.rng.choice(slow))] if k > 1 else [])
        self.rng.shuffle(pick)
        self.runs = []
        sl = self.dur / k
        for i, name in enumerate(pick):
            arr = list(self.rng.permutation(self.n) + 1)
            ops = _ops(name, arr)
            self.runs.append({"name": name, "start": arr, "ops": ops, "t0": i * sl + 0.8, "sort_t": sl * 0.7, "end": (i + 1) * sl})
        self.cur = -1
        self.applied = 0
        self.cmp = 0

    def _run(self, t):
        for i, r in enumerate(self.runs):
            if t < r["end"]:
                return i, r
        return len(self.runs) - 1, self.runs[-1]

    def step(self, t, dt):
        i, r = self._run(t + dt)
        if i != self.cur:
            self.cur = i
            self.a = list(r["start"])
            self.applied = 0
            self.cmp = 0
            self.hl = []
            self.checked = 0
            self.sound(t + dt, "whoosh", 1, 0.4)
        lt = t + dt - r["t0"]
        want = int(clamp01(lt / r["sort_t"]) * len(r["ops"])) if lt > 0 else 0
        self.hl = []
        tones = 0
        while self.applied < want:
            op = r["ops"][self.applied]
            self.applied += 1
            if op[0] == "cmp":
                self.cmp += 1
                self.hl += [op[1], op[2]]
                v = self.a[op[2]]
            elif op[0] == "swap":
                self.a[op[1]], self.a[op[2]] = self.a[op[2]], self.a[op[1]]
                self.hl += [op[1], op[2]]
                v = self.a[op[1]]
            else:
                self.a[op[1]] = op[2]
                self.hl.append(op[1])
                v = op[2]
            if tones < 2:
                tones += 1
                self.sound(t + dt, "pluck", 2 + int(v / self.n * 20), 0.22, x=200 + 1520 * op[1] / self.n)
        if self.applied >= len(r["ops"]) and lt > r["sort_t"]:
            ck = int(clamp01((lt - r["sort_t"]) / 1.2) * self.n)
            while self.checked < ck:
                if self.checked % 3 == 0:
                    self.sound(t + dt, "marimba", 2 + int(self.checked / self.n * 20), 0.3)
                self.checked += 1

    def draw(self, ctx, t):
        if self.cur < 0:
            return
        r = self.runs[self.cur]
        n = self.n
        W = 1640
        bw = W / n
        x0 = 960 - W / 2
        base = 920
        hl = set(self.hl)
        for i, v in enumerate(self.a):
            h = 700 * v / n
            col = hsv(v / n * 0.85, 0.75, 1.0)
            if i < self.checked:
                col = lighter(col, 0.25)
            if i in hl:
                col = (1, 1, 1)
            ctx.rectangle(x0 + i * bw + bw * 0.08, base - h, bw * 0.84, h)
            ctx.set_source_rgb(*col)
            ctx.fill()
        if self.checked >= n:
            tw = 0.5 + 0.5 * math.sin(t * 4)
            sparkle(ctx, x0 + W - 10, base - 700, 24 * tw, tw)

    def hud(self):
        if self.cur < 0:
            return None
        return f"{self.runs[self.cur]['name']} sort · {self.cmp:,} comparisons"


# =====================================================================================
# Maze build & solve: a maze carves itself, a colour wave floods it, a ball takes the way out.
# =====================================================================================

class MazeSolve(Scene):
    title = "Maze Build & Solve"

    def setup(self):
        p = self.params
        cell = P(p, "cell", 44, 26, 80)
        self.cols = int(1760 // cell)
        self.rows = int(940 // cell)
        self.cell = min(1760 / self.cols, 940 / self.rows)
        self.ox = 960 - self.cols * self.cell / 2
        self.oy = 545 - self.rows * self.cell / 2
        C, R = self.cols, self.rows
        seen = np.zeros((R, C), bool)
        stack = [(0, 0)]
        seen[0, 0] = True
        self.carve = []  # (from, to)
        adj = {(0, 0): []}
        while stack:
            r, c = stack[-1]
            nb = [(r + dr, c + dc) for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)) if 0 <= r + dr < R and 0 <= c + dc < C and not seen[r + dr, c + dc]]
            if nb:
                q = nb[int(self.rng.integers(0, len(nb)))]
                seen[q] = True
                self.carve.append(((r, c), q))
                adj.setdefault((r, c), []).append(q)
                adj.setdefault(q, []).append((r, c))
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
        self.dist = dist
        self.maxd = max(dist.values())
        end = (R - 1, C - 1)
        path = [end]
        while path[-1] != (0, 0):
            path.append(prev[path[-1]])
        self.path = path[::-1]
        d = self.dur
        self.t_carve = (0.3, d * 0.45)
        self.t_flood = (d * 0.47, d * 0.67)
        self.t_path = (d * 0.69, d * 0.88)
        self.k_carve = 0
        self.k_flood = -1
        self.k_path = 0

    def _xy(self, rc):
        return self.ox + (rc[1] + 0.5) * self.cell, self.oy + (rc[0] + 0.5) * self.cell

    def _u(self, span, t):
        return clamp01((t - span[0]) / (span[1] - span[0]))

    def step(self, t, dt):
        k = int(self._u(self.t_carve, t + dt) * len(self.carve))
        if k > self.k_carve:
            step = max(1, len(self.carve) // int(10 * (self.t_carve[1] - self.t_carve[0])))
            for j in range(self.k_carve, k):
                if j % step == 0:
                    a, b = self.carve[j]
                    self.sound(t + dt, "tick", 10 + (b[0] + b[1]) % 10, 0.25, x=self._xy(b)[0])
            self.k_carve = k
        f = int(self._u(self.t_flood, t + dt) * self.maxd)
        if f > self.k_flood and t + dt > self.t_flood[0]:
            stepd = max(1, self.maxd // 40)
            for j in range(self.k_flood + 1, f + 1):
                if j % stepd == 0:
                    self.sound(t + dt, "marimba", 3 + (j // stepd) % 15, 0.3)
            self.k_flood = f
        pth = int(self._u(self.t_path, t + dt) * (len(self.path) - 1))
        if pth > self.k_path:
            for j in range(self.k_path + 1, pth + 1):
                if j % 4 == 0:
                    self.sound(t + dt, "pluck", 6 + (j // 4) % 12, 0.4, x=self._xy(self.path[j])[0])
            self.k_path = pth
            if pth == len(self.path) - 1:
                for j, s in enumerate((8, 10, 12, 15, 17)):
                    self.sound(t + dt + j * 0.08, "bell", s, 0.45)

    def draw(self, ctx, t):
        k = int(self._u(self.t_carve, t) * len(self.carve))
        groups = 12
        w = self.cell * 0.62
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_line_width(w)
        f = self._u(self.t_flood, t) * self.maxd if t > self.t_flood[0] else -1
        for g in range(groups):
            ctx.new_path()
            any_ = False
            for j in range(g, k, groups):
                a, b = self.carve[j]
                ctx.move_to(*self._xy(a))
                ctx.line_to(*self._xy(b))
                any_ = True
            if any_:
                ctx.set_source_rgba(*lighter(self.pal.bg[1], 0.18), 1)
                ctx.stroke()
            else:
                ctx.new_path()
        if f >= 0:
            bins = 24
            for g in range(bins):
                ctx.new_path()
                any_ = False
                lo, hi = g * self.maxd / bins, (g + 1) * self.maxd / bins
                for a, b in self.carve:
                    db = self.dist[b]
                    if lo <= db < hi and db <= f:
                        ctx.move_to(*self._xy(a))
                        ctx.line_to(*self._xy(b))
                        any_ = True
                if any_:
                    ctx.set_source_rgb(*hsv(g / bins * 0.85, 0.7, 0.95))
                    ctx.stroke()
                else:
                    ctx.new_path()
        if k < len(self.carve) and k > 0:
            hx, hy = self._xy(self.carve[k - 1][1])
            glossy(ctx, hx, hy, w * 0.45, (1, 1, 1))
        if t > self.t_path[0]:
            u = self._u(self.t_path, t)
            n = max(1, int(u * (len(self.path) - 1)) + 1)
            pts = [self._xy(q) for q in self.path[:n]]
            polyline(ctx, [p[0] for p in pts], [p[1] for p in pts])
            glow_stroke(ctx, (1, 1, 1), w * 0.28, 0.95)
            metal_ball(ctx, pts[-1][0], pts[-1][1], w * 0.42, GOLD, 1.0, glow=0.8)
        sx, sy = self._xy((0, 0))
        ex, ey = self._xy((self.rows - 1, self.cols - 1))
        soft_glow(ctx, sx, sy, w * 1.4, (0.3, 1, 0.5), 0.7)
        soft_glow(ctx, ex, ey, w * 1.4, (1, 0.4, 0.4), 0.7)

    def hud(self):
        return f"{self.cols * self.rows:,} rooms"


SCENES = {
    "gear_train": GearTrain,
    "sorting": SortingSounds,
    "maze": MazeSolve,
}
