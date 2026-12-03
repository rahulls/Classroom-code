"""Chess ASMR (Rahul's idea, 3 Dec 2026), rendered with gl3d on a polished 3D board:
- knight_tour: a knight starts on any square and hops so it lands on every square exactly once;
  each square lights up with its number and a glowing arc traces the whole tour.
- eight_queens: queens drop in one row at a time; when a row has no safe square the last queen is
  lifted out and moved (backtracking) until all N queens stand with none attacking another."""
import math

import numpy as np

from common import TAU, clamp01, ease_in_out, text
from fx import hsv
from gl3d import METALS, Ry, Rz, S, T, geo_box, geo_lathe, geo_polytube, geo_prism, geo_sphere, instances, merge, mesh, transform
from scenes import P
from scenes_arcade import banner, confetti
from scenes_gl import MEL, GLScene, metal_kw
from scenes_gl2 import Dyn, orbit

KMOVES = [(1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2)]

KNIGHT_POLY = [(-0.17, 0.0), (0.17, 0.0), (0.14, 0.05), (0.07, 0.1), (0.05, 0.17), (0.1, 0.22), (0.2, 0.23), (0.27, 0.27), (0.285, 0.33),
               (0.24, 0.375), (0.14, 0.43), (0.08, 0.5), (0.065, 0.565), (0.012, 0.52), (-0.03, 0.575), (-0.075, 0.5), (-0.13, 0.4),
               (-0.17, 0.28), (-0.19, 0.15), (-0.19, 0.05)]


def _piece_base():
    return geo_lathe([0.0, 0.3, 0.31, 0.3, 0.25, 0.21, 0.19, 0.0], [0.0, 0.0, 0.025, 0.05, 0.085, 0.12, 0.16, 0.16], 64)


def knight_geo():
    head = transform(geo_prism(np.array(KNIGHT_POLY) * 1.12, 0.17), T(0, 0.13, 0))
    eye_l = transform(geo_sphere(0.022, 12), T(0.13, 0.13 + 0.42, 0.085))
    eye_r = transform(geo_sphere(0.022, 12), T(0.13, 0.13 + 0.42, -0.085))
    return merge([_piece_base(), head, eye_l, eye_r])


def queen_geo():
    rs = [0.0, 0.3, 0.31, 0.29, 0.23, 0.18, 0.13, 0.11, 0.105, 0.17, 0.17, 0.12, 0.11, 0.15, 0.2, 0.2, 0.0]
    ys = [0.0, 0.0, 0.03, 0.06, 0.1, 0.14, 0.22, 0.36, 0.48, 0.52, 0.55, 0.58, 0.62, 0.7, 0.78, 0.8, 0.8]
    body = geo_lathe(rs, ys, 64)
    parts = [body]
    for k in range(9):
        a = TAU * k / 9
        parts.append(transform(geo_sphere(0.035, 12), T(0.19 * math.cos(a), 0.82, 0.19 * math.sin(a))))
    parts.append(transform(geo_sphere(0.06, 16), T(0, 0.86, 0)))
    return merge(parts)


class ChessScene(GLScene):
    LIGHT, DARK = (0.92, 0.88, 0.8), (0.36, 0.22, 0.13)

    def _setup_gl(self):
        self.gl(glow=(0.09, 0.07, 0.05), at=(0.5, 0.45), r=0.6)
        self.r.light((0.4, -1.0, -0.45), (0, 0.2, 0), 3.8, power=2.5)
        self.r.studio(top=(0.5, 0.5, 0.54), horizon=(0.5, 0.48, 0.47), ground=(0.16, 0.14, 0.13), boxes=2.6)
        self.r.exposure = 1.15
        self.boards = {}
        self.tiles = Dyn()

    def _cs(self, N):
        return min(0.62, 5.0 / N)

    def _board(self, N):
        if N not in self.boards:
            cs = self._cs(N)
            ii, jj = np.meshgrid(np.arange(N), np.arange(N), indexing="ij")
            ii, jj = ii.ravel(), jj.ravel()
            pos = np.column_stack([(jj - (N - 1) / 2) * cs, np.full(N * N, -0.05), (ii - (N - 1) / 2) * cs])
            sq = geo_box(cs, 0.1, cs, 0.006, 2)
            light = (ii + jj) % 2 == 0
            L = N * cs
            self.boards[N] = (mesh(instances(sq, pos[light])), mesh(instances(sq, pos[~light])),
                              mesh(transform(geo_box(L + 0.42, 0.2, L + 0.42, 0.07, 4), T(0, -0.115, 0))))
        return self.boards[N]

    def _xz(self, N, rc):
        cs = self._cs(N)
        return np.array([(rc[1] - (N - 1) / 2) * cs, 0.0, (rc[0] - (N - 1) / 2) * cs])

    def _draw_board(self, N):
        r = self.r
        lt, dk, rim = self._board(N)
        r.add(lt, color=self.LIGHT, metal=0.0, rough=0.22)
        r.add(dk, color=self.DARK, metal=0.0, rough=0.24)
        r.add(rim, color=(0.2, 0.11, 0.06), metal=0.0, rough=0.3, pattern=1, pp=(90, 0, 0, 0))

    def _tiles(self, N, cells, u, glow, cols=None, lift=0.0, alpha=1.0, dyn=None):
        """Glowing glass tiles over some squares: cells (K,2) rows/cols, u colour (0..1), glow."""
        if not len(cells):
            return
        cs = self._cs(N)
        pos = np.array([self._xz(N, c) for c in cells]) + np.array([0, 0.008 + lift, 0])
        geo = instances(geo_box(cs * 0.86, 0.014, cs * 0.86, 0.006, 2), pos, uv=np.column_stack([u, glow]))
        self.r.add((dyn or self.tiles)(geo), color=(1, 1, 1), metal=0.0, rough=0.15, pattern=10, cols=cols, pp=(0.15, 0.9, 0.0, 0), cast=False,
                   alpha=alpha)

    def _numbers(self, ctx, N, cells, labels, alpha=1.0):
        if not len(cells):
            return
        cs = self._cs(N)
        pts = np.array([self._xz(N, c) for c in cells]) + np.array([0, 0.03, 0])
        X, Y, Sc = self.r.to2d(pts)
        f = self.r.focal()
        for x, y, s, lab in zip(X, Y, Sc, labels):
            size = s * f * cs * 0.34
            if size >= 9:
                text(ctx, lab, x, y + size * 0.36, size, (1, 1, 1), a=alpha, outline=((0.1, 0.06, 0.04), size * 0.16))


# =====================================================================================
# Knight's tour
# =====================================================================================

def knight_tour(N, start, rng, tries=150, want_closed=True):
    best = None
    for _ in range(tries):
        seen = np.zeros((N, N), bool)
        cur = start
        seen[cur] = True
        path = [cur]
        for _k in range(N * N - 1):
            cand = []
            for dr, dc in KMOVES:
                nr, nc = cur[0] + dr, cur[1] + dc
                if 0 <= nr < N and 0 <= nc < N and not seen[nr, nc]:
                    deg = sum(1 for er, ec in KMOVES if 0 <= nr + er < N and 0 <= nc + ec < N and not seen[nr + er, nc + ec])
                    cand.append((deg, rng.random(), (nr, nc)))
            if not cand:
                break
            cand.sort()
            cur = cand[0][2]
            seen[cur] = True
            path.append(cur)
        if len(path) == N * N:
            d = (abs(path[-1][0] - start[0]), abs(path[-1][1] - start[1]))
            closed = d in ((1, 2), (2, 1))
            if closed or not want_closed:
                return path, closed
            best = best or (path, False)
    return best if best else (None, False)


class KnightTour(ChessScene):
    title = "Knight's Tour"

    def setup(self):
        p = self.params
        rng = self.rng
        k = max(1, int(round(self.dur / 40)))
        self.stages = int(P(p, "tours", k, 1, 4, int))
        self.Ts = self.dur / self.stages
        n0 = int(P(p, "board", 8, 5, 10, int))
        sizes = [n0] + [s for s in (6, 8, 10, 7) if s != n0]
        self.metal = str(p.get("piece") or rng.choice(["gold", "gold", "silver", "rose"]))
        self.tours = []
        for i in range(self.stages):
            N = sizes[i % len(sizes)]
            path, closed = None, False
            for _ in range(12):
                start = (int(rng.integers(0, N)), int(rng.integers(0, N)))
                path, closed = knight_tour(N, start, rng, tries=120 if N <= 8 else 40)
                if path:
                    break
            if not path:
                N = 8
                path, closed = knight_tour(8, (0, 0), rng, tries=400, want_closed=False)
            self.tours.append(self._prep(N, path, closed))
        self._setup_gl()
        self.m_knight = mesh(knight_geo())
        self.trail, self.part = Dyn(), Dyn()
        self.landed = -1
        self.done_at = [None] * self.stages
        self.cur = -1

    def _prep(self, N, path, closed):
        cs = self._cs(N)
        arcs = []
        nseg = 6
        pts = [self._xz(N, rc) + np.array([0, 0.03, 0]) for rc in path]
        if closed:
            pts.append(pts[0])
        M = len(pts) - 1
        for k in range(M):
            A, B = pts[k], pts[k + 1]
            s = np.linspace(0, 1, 14)
            q = A[None] + (B - A)[None] * s[:, None]
            q[:, 1] += 0.32 * cs * np.sin(math.pi * s)
            arcs.append(geo_polytube(q, 0.024 * cs / 0.62, nseg, u=np.full(14, k / max(1, M - 1) * 0.85), glow=np.ones(14)))
        per = len(arcs[0][0]) if arcs else 0
        return dict(N=N, path=path, closed=closed, pts=pts, trail=merge(arcs) if arcs else None, per=per, M=len(path) - 1)

    def _yaw(self, tour, k):
        N, M = tour["N"], tour["M"]
        d = self._xz(N, tour["path"][min(k + 1, M)]) - self._xz(N, tour["path"][k])
        return math.atan2(-d[2], d[0]) if np.hypot(d[0], d[2]) > 1e-6 else 0.0

    def _j(self, tour, lt):
        play = self.Ts - 4.8
        u = clamp01((lt - 0.8) / play)
        return tour["M"] * (0.3 * u + 0.7 * u * u)

    def step(self, t, dt):
        t1 = t + dt
        st = min(self.stages - 1, int(t1 / self.Ts))
        if st != self.cur:
            self.cur = st
            self.landed = 0
            self.sound(t1, "whoosh", 1, 0.35)
            self.sound(t1 + 0.3, "thud", 2, 0.3)
        tour = self.tours[st]
        lt = t1 - st * self.Ts
        j = self._j(tour, lt)
        land = int(j + 0.2)
        N2 = tour["N"] ** 2
        while self.landed < min(land, tour["M"]):
            self.landed += 1
            k = self.landed
            octv = int(k * 14 / N2)
            self.sound(t1, "marimba", 2 + MEL[k % len(MEL)] % 7 + octv, 0.34)
            self.sound(t1, "tick", 5, 0.12)
            if k == tour["M"] and self.done_at[st] is None:
                self.done_at[st] = t1
                for q, s in enumerate((9, 11, 13, 16, 18)):
                    self.sound(t1 + 0.25 + q * 0.1, "bell", s, 0.36)
                c = self._xz(tour["N"], tour["path"][-1]) + np.array([0, 0.4, 0])
                confetti(self, t1 + 0.25, c, n=50, spread=2.2)

    def draw(self, ctx, t):
        r = self.r
        st = min(self.stages - 1, int(t / self.Ts))
        tour = self.tours[st]
        N = tour["N"]
        cs = self._cs(N)
        lt = t - st * self.Ts
        j = self._j(tour, lt)
        M = tour["M"]
        done = self.done_at[st]
        pull = ease_in_out(clamp01((t - done) / 2.5)) if done is not None else 0.0
        size = N * cs
        orbit(r, (0, 0.1, 0.0), size * 1.45 + 3.0 + 1.2 * pull, 0.5 + 0.11 * t, 0.92 + 0.12 * math.sin(t * 0.17) + 0.15 * pull, 34)
        self.floor(r0=size * 1.2, r1=size * 2.6, y=-0.215)
        self._draw_board(N)
        k = min(M - 1, int(j)) if M > 0 else 0
        f = j - k if j < M else 1.0
        visited = min(M, int(j + 0.2)) + 1
        idx = np.arange(visited)
        age = j - (idx - 0.2)
        glow = np.clip(1 - age / 2.0, 0, 1) * 0.9 + 0.12
        if done is not None:
            wave = (t - done) * 22.0
            glow = glow + np.clip(1 - np.abs(wave - idx) / 4.0, 0, 1) * 0.9
        self._tiles(N, tour["path"][:visited], idx / max(1, M) * 0.85, glow)
        if tour["trail"] is not None:
            per = tour["per"]
            nd = min(visited - 1, M)
            if nd > 0:
                r.add(self.trail(tuple(a[:nd * per] for a in tour["trail"])), color=(1, 1, 1), metal=0.0, rough=0.3, pattern=10,
                      pp=(0.15, 0.6, 0, 0), cast=False)
            if tour["closed"] and done is not None and t - done > 1.2:
                r.add(self.part(tuple(a[(len(tour["pts"]) - 2) * per:] for a in tour["trail"])), color=(1, 1, 1), metal=0.0, rough=0.3,
                      pattern=10, pp=(0.15, 0.6, 0, 0), cast=False)
        A = self._xz(N, tour["path"][k])
        B = self._xz(N, tour["path"][min(k + 1, M)])
        e = ease_in_out(clamp01((f - 0.15) / 0.65))
        pos = A + (B - A) * e
        pos[1] += 0.75 * cs * math.sin(math.pi * e)
        yaw = self._yaw(tour, k)
        if k > 0:
            y0 = self._yaw(tour, k - 1)
            dy = (yaw - y0 + math.pi) % TAU - math.pi
            yaw = y0 + dy * ease_in_out(clamp01(f / 0.15))
        tilt = 0.25 * math.sin(math.pi * e)
        sc = cs * 1.3
        M4 = T(*pos) @ Ry(yaw) @ Rz(-tilt) @ S(sc)
        kw = metal_kw(self.metal)
        kw["rough"] = max(kw["rough"], 0.26)
        r.add(self.m_knight, M4, **kw)
        r.draw(ctx)
        labels = [str(i + 1) for i in range(visited)]
        cells = list(tour["path"][:visited])
        keep = [i for i in range(visited) if i != k + 1 and i != k]
        self._numbers(ctx, N, [cells[i] for i in keep], [labels[i] for i in keep])
        self.fx.draw(ctx, r, t)
        self.glints(ctx, [pos + np.array([0.05 * cs, 0.62 * cs, 0.05 * cs])], t, size=22, rate=0.7)
        if done is not None:
            banner(ctx, "CLOSED TOUR!" if tour["closed"] else "TOUR COMPLETE!", t - done - 0.2, y=250, size=104, life=3.0)

    def hud(self):
        st = max(0, self.cur)
        tour = self.tours[st]
        return f"Squares: {min(tour['N'] ** 2, self.landed + 1)}/{tour['N'] ** 2}"


# =====================================================================================
# Eight queens
# =====================================================================================

def queens_events(N, rng):
    """Backtracking with a shuffled column order per row: [('place'|'remove', row, col)]."""
    orders = [list(rng.permutation(N)) for _ in range(N)]
    ev = []
    cols = []

    def ok(r, c):
        return all(c != cc and abs(c - cc) != r - rr for rr, cc in enumerate(cols))

    def solve(r):
        if r == N:
            return True
        for c in orders[r]:
            if ok(r, int(c)):
                cols.append(int(c))
                ev.append(("place", r, int(c)))
                if solve(r + 1):
                    return True
                cols.pop()
                ev.append(("remove", r, int(c)))
        return False

    solve(0)
    return ev, cols


class EightQueens(ChessScene):
    title = "Eight Queens"

    def setup(self):
        p = self.params
        rng = self.rng
        k = max(1, int(round(self.dur / 45)))
        self.stages = int(P(p, "puzzles", k, 1, 3, int))
        self.Ts = self.dur / self.stages
        n0 = int(P(p, "board", 8, 6, 10, int))
        self.metal = str(p.get("piece") or rng.choice(["gold", "silver", "rose"]))
        self.puz = []
        for i in range(self.stages):
            N = [n0, 6 if n0 != 6 else 8, 10 if n0 != 10 else 8][i % 3]
            want = (self.Ts - 5.5) * 2.4
            best = None
            for _ in range(250):
                ev, sol = queens_events(N, rng)
                score = abs(len(ev) - want) + (100 if len(ev) < N + 4 else 0)
                if best is None or score < best[0]:
                    best = (score, ev, sol)
            _, ev, sol = best
            E = len(ev)
            play = self.Ts - 4.8
            times = 0.8 + play * (1 - (1 - (np.arange(E) + 1) / E) ** 1.7)
            self.puz.append(dict(N=N, ev=ev, sol=sol, times=times))
        self._setup_gl()
        self.m_queen = mesh(queen_geo())
        self.tiles2 = Dyn()
        self.cur = -1
        self.ei = 0
        self.done_at = [None] * self.stages

    def _state(self, pz, lt):
        """Queens standing (row -> col) after the events up to lt, and the ones moving right now."""
        q = {}
        moving = []
        for (kind, r_, c_), te in zip(pz["ev"], pz["times"]):
            if te - 0.3 > lt:
                break
            age = lt - (te - 0.3)
            if kind == "place":
                q[r_] = c_
                if age < 0.3:
                    moving.append(("in", r_, c_, age / 0.3))
            else:
                if age < 0.35:
                    moving.append(("out", r_, c_, age / 0.35))
                q.pop(r_, None)
        return q, moving

    def step(self, t, dt):
        t1 = t + dt
        st = min(self.stages - 1, int(t1 / self.Ts))
        if st != self.cur:
            self.cur = st
            self.ei = 0
            self.sound(t1, "whoosh", 1, 0.35)
        pz = self.puz[st]
        lt = t1 - st * self.Ts
        while self.ei < len(pz["ev"]) and pz["times"][self.ei] <= lt:
            kind, r_, c_ = pz["ev"][self.ei]
            if kind == "place":
                self.sound(t1, "marimba", 3 + MEL[r_ % len(MEL)] % 7 + r_ // 2, 0.36, x=960 + (c_ - pz["N"] / 2) * 90)
                self.sound(t1, "tick", 6, 0.12)
            else:
                self.sound(t1, "pluck", 2 + r_, 0.2)
            self.ei += 1
            if self.ei == len(pz["ev"]) and self.done_at[st] is None:
                self.done_at[st] = t1
                for q, s in enumerate((8, 10, 12, 15, 17)):
                    self.sound(t1 + 0.2 + q * 0.1, "bell", s, 0.38)
                confetti(self, t1 + 0.2, np.array([0, 0.5, 0]), n=55, spread=2.4)

    def draw(self, ctx, t):
        r = self.r
        st = min(self.stages - 1, int(t / self.Ts))
        pz = self.puz[st]
        N = pz["N"]
        cs = self._cs(N)
        lt = t - st * self.Ts
        done = self.done_at[st]
        pull = ease_in_out(clamp01((t - done) / 2.5)) if done is not None else 0.0
        size = N * cs
        orbit(r, (0, 0.2, 0.0), size * 1.45 + 3.0 + 1.0 * pull, 0.4 + 0.1 * t, 0.9 + 0.12 * math.sin(t * 0.16) + 0.12 * pull, 34)
        self.floor(r0=size * 1.2, r1=size * 2.6, y=-0.215)
        self._draw_board(N)
        q, moving = self._state(pz, lt)
        if done is None:
            att = set()
            for r_, c_ in q.items():
                for rr in range(N):
                    for cc in range(N):
                        if (rr, cc) != (r_, c_) and (rr == r_ or cc == c_ or abs(rr - r_) == abs(cc - c_)):
                            att.add((rr, cc))
            cells = sorted(att - set(q.items()))
            self._tiles(N, cells, np.zeros(len(cells)), np.full(len(cells), 0.1), cols=[(1.0, 0.25, 0.3), (1.0, 0.8, 0.3)], alpha=0.3)
            nxt = len(q)
            if nxt < N:
                safe = [(nxt, c) for c in range(N) if (nxt, c) not in att]
                pulse = 0.5 + 0.5 * math.sin(t * 5.0)
                self._tiles(N, safe, np.ones(len(safe)), np.full(len(safe), 0.4 + 0.5 * pulse), cols=[(1.0, 0.25, 0.3), (1.0, 0.8, 0.3)],
                            alpha=0.85, dyn=self.tiles2)
        else:
            wave = (t - done) * 9.0
            cells = [(rr, cc) for rr in range(N) for cc in range(N)]
            d = np.array([rr + cc for rr, cc in cells], float)
            g = np.clip(1 - np.abs(wave - d) / 2.5, 0, 1)
            on = g > 0.02
            self._tiles(N, [c for c, o in zip(cells, on) if o], np.ones(on.sum()), g[on] * 1.2, cols=[(1.0, 0.25, 0.3), (1.0, 0.8, 0.3)])
        sc = cs * 1.25
        tops = []
        mv = {(m[1], m[2]): m for m in moving}
        for r_, c_ in q.items():
            pos = self._xz(N, (r_, c_))
            m = mv.get((r_, c_))
            if m and m[0] == "in":
                u = m[3]
                pos = pos + np.array([0, 1.4 * cs * (1 - u) ** 2, 0])
            kw = metal_kw(self.metal)
            kw["rough"] = max(kw["rough"], 0.22)
            if done is not None:
                kw["emit"] = tuple(0.25 * x * (0.5 + 0.5 * math.sin((t - done) * 4)) for x in METALS["gold"][0])
            r.add(self.m_queen, T(*pos) @ S(sc), **kw)
            tops.append(pos + np.array([0.03, 0.9 * sc, 0.03]))
        for kind, r_, c_, u in moving:
            if kind == "out":
                pos = self._xz(N, (r_, c_)) + np.array([0, 1.6 * cs * u * u, 0])
                kw = metal_kw(self.metal)
                kw["emit"] = (0.55 * (1 - u), 0.05, 0.05)
                r.add(self.m_queen, T(*pos) @ S(sc), alpha=1 - u * u, **kw)
        r.draw(ctx)
        self.fx.draw(ctx, r, t)
        self.glints(ctx, tops[:: max(1, len(tops) // 3)], t, size=20, rate=0.8)
        if done is not None:
            banner(ctx, "SOLVED!", t - done - 0.15, y=250, size=112, life=3.0)

    def hud(self):
        st = max(0, self.cur)
        pz = self.puz[st]
        placed = sum(1 if k == "place" else -1 for k, _, _ in pz["ev"][: self.ei])
        return f"Queens: {placed}/{pz['N']}"


SCENES = {
    "knight_tour": KnightTour,
    "eight_queens": EightQueens,
}
