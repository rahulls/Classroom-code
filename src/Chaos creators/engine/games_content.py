"""Puzzle content for the Chaos game videos (ideas.md "Chosen: first batch", 7 Dec 2026).

Pure functions with a seeded random.Random, so a video's content can be made ahead (the CSV/JSON
that waits for its render slot) and checked by code:
- Make the target: one of 4 equations makes the target, and the other three never do.
- Speed maths: whole numbers at every step; one wrong option is the "missed a step" answer.
- Memory chain: the chain sits exactly once in the grid, on touching cells, in order.
- Slow change / Broken mirror: scenes built from the free Noto emoji in games/emoji.
"""
import json
import math
import pathlib
import re
import random

GAMES_DIR = pathlib.Path(__file__).resolve().parent.parent / "games"
EMOJI_DIR = GAMES_DIR / "emoji"

# ============================== 1. Make the target ==============================
TARGET_LEVELS = {
    1: dict(name="Plus & minus", time=15, tmin=5, tmax=20),
    2: dict(name="Bigger numbers", time=14, tmin=10, tmax=50),
    3: dict(name="Times", time=13, tmin=8, tmax=60),
    4: dict(name="Divide", time=12, tmin=5, tmax=100),
    5: dict(name="Powers", time=12, tmin=10, tmax=150),
    6: dict(name="Square roots", time=11, tmin=10, tmax=150),
    7: dict(name="Factorials", time=11, tmin=5, tmax=150),
    8: dict(name="Percent", time=10, tmin=10, tmax=200),
}
SQUARES = [k * k for k in range(2, 13)]
FACT = {3: 6, 4: 24, 5: 120}


def _pm(r, lo, hi):
    a, b, c = r.randint(lo, hi), r.randint(lo, hi), r.randint(lo, hi)
    o1, o2 = r.choice("+−"), r.choice("+−")
    v1 = a + b if o1 == "+" else a - b
    if v1 < 0:
        return None
    return f"{a} {o1} {b} {o2} {c}", (v1 + c if o2 == "+" else v1 - c)


def target_eq(level, r):
    """A random equation for the level: (display text, value) or None when it doesn't fit."""
    R = r.randint
    if level == 1:
        return _pm(r, 1, 10)
    if level == 2:
        return _pm(r, 2, 20)
    if level == 3:
        a, b, c = R(2, 12), R(2, 12), R(1, 20)
        return r.choice([(f"{a} × {b} + {c}", a * b + c), (f"{a} × {b} − {c}", a * b - c), (f"{c} + {a} × {b}", c + a * b),
                         (f"{a} × {b} − {c}", a * b - c)])
    if level == 4:
        b, k, c = R(2, 9), R(2, 12), R(1, 20)
        a = b * k
        f = r.randint(0, 3)
        if f == 0:
            return f"{a} ÷ {b} + {c}", k + c
        if f == 1:
            c2 = R(2, 9)
            return f"{a} ÷ {b} × {c2}", k * c2
        if f == 2:
            return (f"{a} ÷ {b} − {c}", k - c) if k - c >= 1 else None
        x, y, d = R(2, 12), R(2, 12), R(2, 9)
        return (f"{x} × {y} ÷ {d}", x * y // d) if (x * y) % d == 0 else None
    if level == 5:
        f = r.randint(0, 4)
        if f <= 1:
            a, b = R(2, 12), R(1, 30)
            return (f"{a}² + {b}", a * a + b) if f == 0 else (f"{a}² − {b}", a * a - b)
        if f <= 3:
            a, b = R(2, 5), R(1, 30)
            return (f"{a}³ + {b}", a ** 3 + b) if f == 2 else (f"{a}³ − {b}", a ** 3 - b)
        a, b = R(2, 6), R(2, 4)
        return f"{a}² × {b}", a * a * b
    if level == 6:
        s = r.choice(SQUARES)
        k, b, c = int(math.isqrt(s)), R(2, 12), R(1, 20)
        return r.choice([(f"√{s} × {b}", k * b), (f"√{s} + {c}", k + c), (f"√{s} × {b} + {c}", k * b + c),
                         (f"√{s} × {b} − {c}", k * b - c), (f"{b} × √{s} − {c}", b * k - c)])
    if level == 7:
        a = R(3, 5)
        f, b, c = FACT[a], R(1, 60), R(1, 20)
        g = r.randint(0, 4)
        if g == 0:
            return f"{a}! + {b}", f + b
        if g == 1:
            return (f"{a}! − {b}", f - b) if f - b > 0 else None
        if g == 2:
            d = r.choice([x for x in range(2, 7) if f % x == 0])
            return f"{a}! ÷ {d} + {c}", f // d + c
        if g == 3:
            a = R(3, 4)
            m = R(2, 6)
            return f"{a}! × {m}", FACT[a] * m
        x, y = R(3, 5), R(3, 4)
        return f"{x}! + {y}! + {c}", FACT[x] + FACT[y] + c
    if level == 8:
        p = r.choice([10, 20, 25, 50])
        step = {10: 10, 20: 5, 25: 4, 50: 2}[p]
        a = step * R(2, (200 if p in (10, 50) else 120) // step)
        v = a * p // 100
        b = R(1, 40)
        g = r.randint(0, 2)
        if g == 0:
            return f"{p}% of {a} + {b}", v + b
        if g == 1:
            return (f"{p}% of {a} − {b}", v - b) if v - b > 0 else None
        m = R(2, 9)
        return f"{m} × {b} + {p}% of {a}", m * b + v
    raise ValueError(f"no target level {level}")


def bodmas_trap(t, r, avoid):
    """'a + b × c' that gives t when worked left to right ((a+b)×c), but is really a + b×c."""
    opts = []
    for c in range(2, 13):
        if t % c:
            continue
        s = t // c
        for a in range(1, s):
            b = s - a
            if 2 <= b <= 12 and a <= 20:
                real = a + b * c
                if real != t and real not in avoid and real > 0:
                    opts.append((f"{a} + {b} × {c}", real))
    return r.choice(opts) if opts else None


def target_round(level, r, trap=False):
    spec = TARGET_LEVELS[level]
    by = {}
    for _ in range(6000):
        e = target_eq(level, r)
        if e and spec["tmin"] <= e[1] <= spec["tmax"] and e[1] > 0:
            by.setdefault(e[1], set()).add(e[0])
    cands = []
    for t in by:
        near = [v for d in (1, 2, 3) for v in (t - d, t + d) if v in by and v > 0]
        if len(set(near)) >= 3:
            cands.append(t)
    t = r.choice(sorted(cands))
    near = sorted({v for d in (1, 2, 3) for v in (t - d, t + d) if v in by and v > 0})
    vals = r.sample(near, 3)
    correct = r.choice(sorted(by[t]))
    # the options look different from each other (not four "5! ÷ 2 + x" where only the last number changes)
    shape = lambda e: re.sub(r"\d+", "#", e)
    used = {shape(correct)}
    opts = [dict(eq=correct, value=t, ok=True)]
    for v in vals:
        eqs = sorted(by[v])
        fresh = [e for e in eqs if shape(e) not in used]
        e = r.choice(fresh or eqs)
        used.add(shape(e))
        opts.append(dict(eq=e, value=v, ok=False))
    if trap and level >= 3:
        tr = bodmas_trap(t, r, {o["value"] for o in opts})
        if tr:
            opts[1] = dict(eq=tr[0], value=tr[1], ok=False, trap=True)
    r.shuffle(opts)
    assert sum(o["ok"] for o in opts) == 1 and len({o["eq"] for o in opts}) == 4
    assert all((o["value"] == t) == o["ok"] for o in opts)
    return dict(game="target", level=level, target=t, options=opts, answer=[o["ok"] for o in opts].index(True), time=spec["time"])


# ============================== 2. Speed maths ==============================
SPEED_LEVELS = {
    1: dict(name="Plus & minus", ops="+-", steps=3, step=2.0, time=10, nmax=10, cap=30, sig=None),
    2: dict(name="Bigger numbers", ops="+-", steps=3, step=2.0, time=10, nmax=20, cap=60, sig=None),
    3: dict(name="Times", ops="+-x", steps=3, step=1.8, time=10, nmax=12, cap=100, sig="x"),
    4: dict(name="Divide", ops="+-x/", steps=4, step=1.6, time=10, nmax=12, cap=100, sig="/"),
    5: dict(name="Squares", ops="+-x/s", steps=4, step=1.5, time=10, nmax=12, cap=150, sig="s"),
    6: dict(name="Square roots", ops="+-x/r", steps=4, step=1.4, time=10, nmax=12, cap=150, sig="r"),
    7: dict(name="Factorials", ops="+-x/!", steps=5, step=1.3, time=10, nmax=12, cap=150, sig="!"),
    8: dict(name="Percent", ops="+-x/%", steps=5, step=1.2, time=10, nmax=12, cap=200, sig="%"),
    # Rahul, 8 Dec: more levels, with cubes and factorials (numbers up to 5)
    9: dict(name="Cubes", ops="+-x/c", steps=5, step=1.2, time=10, nmax=12, cap=200, sig="c"),
    10: dict(name="Everything mixed", ops="+-x/srcs!%", steps=6, step=1.1, time=10, nmax=12, cap=200, sig="mix"),
}
SPECIAL_OPS = set("src!%")
NUMW = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENSW = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()


def words(n):
    n = int(n)
    if n < 0:
        return "minus " + words(-n)
    if n < 20:
        return NUMW[n]
    if n < 100:
        return TENSW[n // 10] + ("" if n % 10 == 0 else "-" + NUMW[n % 10])
    if n < 1000:
        h, rest = divmod(n, 100)
        return NUMW[h] + " hundred" + ("" if rest == 0 else " and " + words(rest))
    if n < 1000000:
        th, rest = divmod(n, 1000)
        return words(th) + " thousand" + ("" if rest == 0 else (" and " if rest < 100 else " ") + words(rest))
    return str(n)


def _apply(cur, op, n):
    """(new value, shown token, spoken) or None."""
    if op == "+":
        return cur + n, f"+ {n}", f"plus {words(n)}"
    if op == "-":
        return (cur - n, f"− {n}", f"minus {words(n)}") if cur - n >= 1 else None
    if op == "x":
        return cur * n, f"× {n}", f"times {words(n)}"
    if op == "/":
        return (cur // n, f"÷ {n}", f"divided by {words(n)}") if cur % n == 0 and cur // n >= 1 else None
    if op == "s":
        return (cur * cur, "²", "squared") if cur <= 12 else None
    if op == "c":
        return (cur ** 3, "³", "cubed") if 2 <= cur <= 5 else None
    if op == "r":
        k = math.isqrt(cur)
        return (k, "√", "square root") if k * k == cur and k >= 2 else None
    if op == "!":
        return (FACT[cur], "!", "factorial") if cur in FACT else None
    if op == "%":
        return (cur * n // 100, f"{n}%", f"{words(n)} percent of that") if (cur * n) % 100 == 0 and cur * n // 100 >= 1 else None
    raise ValueError(op)


def _arg(op, r, spec):
    if op in "+-":
        return r.randint(1, spec["nmax"] if spec["nmax"] > 10 else 9)
    if op == "x":
        return r.randint(2, 5)
    if op == "/":
        return r.randint(2, 9)
    if op == "%":
        return r.choice([10, 20, 25, 50])
    return None


def speed_round(level, r):
    spec = SPEED_LEVELS[level]
    for _ in range(20000):
        cur = r.randint(2, 9 if level <= 1 else 12)
        start = cur
        steps, vals = [], [cur]
        okc = True
        prev = None
        for i in range(spec["steps"]):
            op = r.choice(spec["ops"])
            # never a step that just undoes the one before (² then √) or repeats a special sign straight away
            if prev and ((prev, op) in (("s", "r"), ("r", "s"), ("x", "/"), ("/", "x")) or (op == prev and op in SPECIAL_OPS | {"c"})):
                okc = False
                break
            prev = op
            res = _apply(cur, op, _arg(op, r, spec))
            if not res or not (1 <= res[0] <= spec["cap"]):
                okc = False
                break
            cur = res[0]
            steps.append(dict(op=op, n=None, show=res[1], say=res[2], value=cur))
            vals.append(cur)
        if not okc:
            continue
        if spec["sig"] == "mix":
            if len({s["op"] for s in steps} & SPECIAL_OPS) < 2:       # at least two different special signs
                continue
        elif spec["sig"] and not any(s["op"] == spec["sig"] for s in steps):
            continue
        # the "missed a step" answer: skip one step (not the last op's own setup if it breaks)
        traps = []
        for skip in range(len(steps)):
            v = start
            good = True
            for j, s in enumerate(steps):
                if j == skip:
                    continue
                n = int("".join(ch for ch in s["show"] if ch in "0123456789") or 0) or None
                res = _apply(v, s["op"], n)
                if not res:
                    good = False
                    break
                v = res[0]
            if good and v != cur and v > 0:
                traps.append(v)
        if not traps:
            continue
        trap = r.choice(traps)
        near = [cur + d for d in (-5, -4, -3, -2, -1, 1, 2, 3, 4, 5, 10, -10) if cur + d > 0 and cur + d not in (trap, cur)]
        others = r.sample(near, 2)
        opts = [dict(value=cur, ok=True), dict(value=trap, ok=False, trap=True)] + [dict(value=v, ok=False) for v in others]
        r.shuffle(opts)
        return dict(game="speed", level=level, start=start, steps=steps, answer_value=cur, options=opts,
                    answer=[o["ok"] for o in opts].index(True), step_seconds=spec["step"], time=spec["time"])
    raise RuntimeError(f"could not make a speed maths round for level {level}")


# ============================== 3. Memory chain ==============================
PALETTE = [("red", (229, 57, 53)), ("blue", (30, 136, 229)), ("yellow", (253, 216, 53)), ("green", (67, 160, 71)),
           ("purple", (142, 36, 170)), ("orange", (251, 140, 0)), ("pink", (244, 143, 177)), ("brown", (121, 85, 72)),
           ("white", (240, 240, 240))]
MEM_LEVELS = {
    1: dict(name="Easy", colours=5, bends=1, search=8),
    2: dict(name="Medium", colours=6, bends=2, search=7),
    3: dict(name="Tricky", colours=7, bends=None, search=6),
    4: dict(name="Soft hard", colours=9, bends=None, search=6),
}


def grid_size(k):
    return 4 if k <= 4 else 5 if k <= 7 else 6


def _walk(k, n, bends, r):
    """A self-avoiding path of k touching cells with at most `bends` turns (None = any)."""
    dirs = [(0, 1), (1, 0), (0, -1), (-1, 0)]
    for _ in range(4000):
        p = [(r.randrange(n), r.randrange(n))]
        d = r.choice(dirs)
        turns = 0
        while len(p) < k:
            choices = [d] if (bends is not None and turns >= bends) else ([d] * 3 + [x for x in dirs if x != d and x != (-d[0], -d[1])])
            r.shuffle(choices)
            moved = False
            for nd in choices:
                q = (p[-1][0] + nd[0], p[-1][1] + nd[1])
                if 0 <= q[0] < n and 0 <= q[1] < n and q not in p:
                    if nd != d and len(p) > 1:
                        turns += 1
                    d = nd
                    p.append(q)
                    moved = True
                    break
            if not moved or (bends is not None and turns > bends):
                break
        if len(p) == k and (bends is None or turns <= bends):
            return p
    raise RuntimeError("no path")


def find_chain(grid, n, seq):
    """Every path of touching cells (no cell twice) that spells seq in order."""
    out = []

    def go(path):
        if len(path) == len(seq):
            out.append(list(path))
            return
        r0, c0 = path[-1]
        for dr, dc in ((0, 1), (1, 0), (0, -1), (-1, 0)):
            q = (r0 + dr, c0 + dc)
            if 0 <= q[0] < n and 0 <= q[1] < n and q not in path and grid[q[0] * n + q[1]] == seq[len(path)]:
                path.append(q)
                go(path)
                path.pop()
    for i, col in enumerate(grid):
        if col == seq[0]:
            go([divmod(i, n)])
    return out


def memory_step(seq, colours, bends, r):
    k = len(seq)
    n = grid_size(k)
    for _ in range(200):
        path = _walk(k, n, bends, r)
        grid = [r.randrange(colours) for _ in range(n * n)]
        for (pr, pc), col in zip(path, seq):
            grid[pr * n + pc] = col
        for _ in range(3000):
            found = find_chain(grid, n, seq)
            extra = [m for m in found if set(m) != set(path)]   # the same cells read backwards is the same chain
            if not extra:
                break
            cells = [c for c in r.choice(extra) if c not in path]
            if not cells:
                break
            cr, cc = r.choice(cells)
            # the colour that leaves the fewest other matches (random among the best), so the repair settles
            best, best_n = [], None
            for col in range(colours):
                grid[cr * n + cc] = col
                cnt = len(find_chain(grid, n, seq))
                if best_n is None or cnt < best_n:
                    best, best_n = [col], cnt
                elif cnt == best_n:
                    best.append(col)
            grid[cr * n + cc] = r.choice(best)
        found = find_chain(grid, n, seq)
        if found and all(set(m) == set(path) for m in found):
            return dict(k=k, n=n, grid=grid, path=[list(p) for p in path], seq=list(seq))
    raise RuntimeError("could not make a fair memory grid")


def memory_chain(level, r, plus=1, upto=9):
    spec = MEM_LEVELS[level]
    seq = []
    while len(seq) < upto:
        c = r.randrange(spec["colours"])
        if not seq or c != seq[-1]:
            seq.append(c)
    sizes = list(range(2, upto + 1)) if plus == 1 else list(range(3, upto + 1, 2))
    return dict(game="memory", level=level, seq=seq, steps=[memory_step(seq[:k], spec["colours"], spec["bends"], r) for k in sizes],
                search=spec["search"], colours=spec["colours"])


# ============================== emoji (slow change, broken mirror) ==============================
THEMES = {
    "fruit stall": [("1f34e", "apple"), ("1f34c", "banana"), ("1f347", "grapes"), ("1f349", "watermelon"), ("1f353", "strawberry"),
                    ("1f34d", "pineapple"), ("1f95d", "kiwi"), ("1f351", "peach"), ("1f352", "cherries"), ("1f34b", "lemon"),
                    ("1f965", "coconut"), ("1f350", "pear"), ("1f34a", "orange"), ("1f96d", "mango")],
    "space": [("1f680", "rocket"), ("1fa90", "planet"), ("1f319", "moon"), ("2b50", "star"), ("2604", "comet"), ("1f6f8", "flying saucer"),
              ("1f30d", "Earth"), ("1f47d", "alien"), ("1f6f0", "satellite"), ("1f31e", "sun"), ("1f52d", "telescope"), ("1f320", "shooting star")],
    "under the sea": [("1f420", "fish"), ("1f419", "octopus"), ("1f42c", "dolphin"), ("1f433", "whale"), ("1f980", "crab"), ("1f41a", "shell"),
                      ("1f422", "turtle"), ("1f988", "shark"), ("1fab8", "coral"), ("1f421", "blowfish"), ("1f99e", "lobster"), ("1f991", "squid"),
                      ("1fabc", "jellyfish")],
    "classroom": [("1f4da", "books"), ("270f", "pencil"), ("1f4cf", "ruler"), ("1f392", "school bag"), ("1f58d", "crayon"), ("1f4d0", "set square"),
                  ("1f9ee", "abacus"), ("1f52c", "microscope"), ("1f30e", "globe"), ("23f0", "alarm clock"), ("2702", "scissors"), ("1f4d3", "notebook"),
                  ("1f9ea", "test tube")],
    "farm": [("1f404", "cow"), ("1f416", "pig"), ("1f413", "rooster"), ("1f411", "sheep"), ("1f69c", "tractor"), ("1f33b", "sunflower"),
             ("1f40e", "horse"), ("1f410", "goat"), ("1f33d", "corn"), ("1f955", "carrot"), ("1f986", "duck"), ("1f414", "chicken")],
    "toy box": [("1f9f8", "teddy bear"), ("26bd", "football"), ("1f388", "balloon"), ("1fa80", "yo-yo"), ("1f3b2", "dice"), ("1f9e9", "puzzle piece"),
                ("1fa81", "kite"), ("1f3a8", "paint palette"), ("1f682", "train"), ("1f3ae", "game controller"), ("1f3c0", "basketball"), ("1f6f9", "skateboard")],
}
# objects that face one way (the mirror's "not flipped" mistake needs one of these)
FACING = [("1f697", "car"), ("1f68c", "bus"), ("1f692", "fire engine"), ("1f6b2", "bicycle"), ("1f69a", "truck"), ("1f681", "helicopter"),
          ("1f6f5", "scooter"), ("1f3cd", "motorbike"), ("1f415", "dog"), ("1f408", "cat"), ("1f40c", "snail"), ("1f40a", "crocodile"),
          ("1f418", "elephant"), ("1f992", "giraffe"), ("1f993", "zebra"), ("1f427", "penguin"), ("1f99c", "parrot"), ("1f996", "T-rex"),
          ("1f995", "dinosaur"), ("1f407", "rabbit"), ("1f680", "rocket"), ("1f420", "fish"), ("1f42c", "dolphin"), ("1f433", "whale"),
          ("1f422", "turtle"), ("1f988", "shark"), ("1f404", "cow"), ("1f416", "pig"), ("1f413", "rooster"), ("1f40e", "horse")]
NAMES = {c: n for lst in list(THEMES.values()) + [FACING] for c, n in lst}

SLOW_LEVELS = {
    1: dict(n=6, changes=["colour"], big=True),
    2: dict(n=9, changes=["colour"], big=True),
    3: dict(n=12, changes=["colour", "size"], big=False),
    4: dict(n=16, changes=["colour", "size", "fade"], big=False),
    5: dict(n=20, changes=["colour", "size", "fade", "turn", "move"], big=False),
    6: dict(n=25, changes=["colour", "size", "fade", "turn", "move"], big=False, small=True),
}


def _cells(n, r):
    cols = math.ceil(math.sqrt(n * 1.9))
    rows = math.ceil(n / cols)
    slots = [(i % cols, i // cols) for i in range(cols * rows)]
    r.shuffle(slots)
    return cols, rows, sorted(slots[:n], key=lambda s: (s[1], s[0]))


def slow_round_v1(level, r, theme=None):
    """The first sample's random layout (replaced by real scenes below, kept for reference)."""
    spec = SLOW_LEVELS[level]
    theme = theme or r.choice(sorted(THEMES))
    pool = THEMES[theme]
    n = spec["n"]
    picks = r.sample(pool, min(n, len(pool)))
    while len(picks) < n:
        picks.append(r.choice(pool))
    cols, rows, slots = _cells(n, r)
    objs = []
    for (c, rr), (code, name) in zip(slots, picks):
        objs.append(dict(code=code, name=name, col=c, row=rr, jx=r.uniform(-0.18, 0.18), jy=r.uniform(-0.18, 0.18),
                         size=r.uniform(0.72, 0.95), rot=r.uniform(-12, 12)))
    change = r.choice(spec["changes"])
    order = sorted(range(n), key=lambda i: objs[i]["size"])
    if spec.get("big") or change == "colour" and level <= 2:
        idx = order[-1]
    elif spec.get("small"):
        idx = r.choice(order[: max(1, n // 2)])
    else:
        idx = r.randrange(n)
    ch = dict(type=change, index=idx)
    if change == "colour":
        ch["hue"] = r.choice([110, 150, 180, 210, 250])
    elif change == "size":
        ch["scale"] = 1.45
    elif change == "turn":
        ch["angle"] = r.choice([-1, 1]) * 50
    elif change == "move":
        ch["dx"], ch["dy"] = r.choice([(0.55, 0), (-0.55, 0), (0, 0.5), (0, -0.5)])
    return dict(game="slow", level=level, theme=theme, cols=cols, rows=rows, objects=objs, change=ch)


MIRROR_LEVELS = {
    1: dict(cols=2, rows=2, faults=["swap"]),
    2: dict(cols=2, rows=3, faults=["swap"]),
    3: dict(cols=3, rows=3, faults=["colour"]),
    4: dict(cols=3, rows=4, faults=["facing"]),
    5: dict(cols=4, rows=4, faults=["move", "bigger"]),
    6: dict(cols=4, rows=5, faults=["swap", "colour", "facing", "move", "bigger"]),
}


def mirror_round(level, r, asym=None):
    """asym(code) -> True when the emoji looks different flipped (checked on the picture by the engine)."""
    spec = MIRROR_LEVELS[level]
    n = spec["cols"] * spec["rows"]
    fault = r.choice(spec["faults"])
    square = {"1f320", "1f5bc", "1f4c5", "1f39e", "1f3b4"}          # emojis drawn as a square picture: no use in a mirror
    everything = sorted(({c for lst in THEMES.values() for c, _ in lst} | {c for c, _ in FACING}) - square)
    facing = [c for c, _ in FACING if asym is None or asym(c)]
    cells = r.sample(everything, n)
    idx = r.randrange(n)
    f = dict(type=fault, index=idx)
    if fault == "swap":
        f["code"] = r.choice([c for c in everything if c not in cells])
    elif fault == "colour":
        f["hue"] = r.choice([120, 160, 200, 240])
    elif fault == "facing":
        cells[idx] = r.choice([c for c in facing if c not in cells])
    elif fault == "move":
        f["dx"], f["dy"] = r.choice([(0.22, 0), (-0.22, 0), (0, 0.22), (0, -0.22)])
    elif fault == "bigger":
        f["scale"] = 1.3
    return dict(game="mirror", level=level, cols=spec["cols"], rows=spec["rows"], cells=cells, fault=f)


# ============================== 4. Guess the country (the sample's 7; Claude writes them in the app) ==============================
SAMPLE_COUNTRIES = [
    dict(code="jp", name="JAPAN", photo="Mount Fuji", clues=["Its oldest company was founded in the year 578.",
         "It sits where four tectonic plates meet.", "Mount Fuji is its tallest peak."]),
    dict(code="mn", name="MONGOLIA", photo="Genghis Khan Equestrian Statue", clues=["It is the most thinly populated country in the world.",
         "Its capital is the coldest capital city on Earth.", "Genghis Khan was born here."]),
    dict(code="br", name="BRAZIL", photo="Christ the Redeemer", clues=["It borders every South American country except two.",
         "Its name comes from a tree used to make red dye.", "Most of the Amazon rainforest is here."]),
    dict(code="is", name="ICELAND", photo="Skógafoss waterfall", clues=["Its parliament first met in the year 930.",
         "Almost all its electricity comes from volcanic heat and rivers.", "Its volcano stopped flights across Europe in 2010."]),
    dict(code="eg", name="EGYPT", photo="Great Pyramid of Giza", clues=["Its ancient people made one of the first 365-day calendars.",
         "About 95% of its people live near one river.", "Cleopatra ruled here."]),
    dict(code="pt", name="PORTUGAL", photo="Belém Tower, Lisbon", clues=["It has the oldest bookshop still open in the world.",
         "It produces about half of the world's cork.", "Cristiano Ronaldo was born here."]),
    dict(code="ca", name="CANADA", photo="Moraine Lake", clues=["It has the longest coastline of any country.",
         "It has more lakes than any other country.", "It shares Niagara Falls with its southern neighbour."]),
]


def country_letters(name, r):
    """Letters to reveal (never the first; one for names of 5 letters or fewer, else two)."""
    idx = [i for i, ch in enumerate(name) if i > 0 and ch.isalpha()]
    k = 1 if len(name.replace(" ", "")) <= 5 else 2
    return sorted(r.sample(idx, k))


# ============================== Make the Target: a whole series for one approval (Rahul, 8 Dec) ==============================
TARGET_HOOKS_RAGE = ["Kids do this faster than adults. Prove them wrong!", "Bet a kid beats you at this!",
                     "Adults, you have ten seconds. Go!", "Most adults give up at level three. Do you?"]
TARGET_HOOKS = ["Can you make the target before time runs out?", "Ten rounds. One target each. Ready?",
                "How far can you get? Let's find out!", "Pick the right equation, fast!"]
TARGET_POLLS = [("Are you faster than a kid?", ["YES", "NO", "I'M A KID"]),
                ("Did you count on your fingers?", ["YES", "NO", "SOMETIMES"]),
                ("Maths: love it or hate it?", ["LOVE IT", "HATE IT", "BOTH"]),
                ("Who is playing with you?", ["JUST ME", "FAMILY", "FRIENDS"]),
                ("How fast were you so far?", ["SUPER FAST", "OKAY", "SLOW"]),
                ("Which sign is the hardest?", ["×", "÷", "√", "!"])]
TARGET_ENDING = "How many did you get right out of ten? Comment your score!"
# Thumbnail lines and titles (Rahul, 8 Dec: not always "get stuck"). {top} = the video's top level.
TARGET_LINES = [("MOST PEOPLE GET STUCK AT LEVEL {stuck}!", "Most People Get Stuck at Level {stuck}!"),
                ("CAN YOU BEAT LEVEL {top}?", "Can You Beat Level {top}?"),
                ("NO CALCULATOR ALLOWED!", "No Calculator Allowed!"),
                ("10 SECONDS. ONE TARGET. CAN YOU?", "10 Seconds, One Target. Can You Do It?"),
                ("KIDS VS ADULTS: WHO'S FASTER?", "Kids vs Adults: Who Is Faster?"),
                ("THINK YOU'RE GOOD AT MATHS?", "Think You're Good at Maths?"),
                ("HOW FAR CAN YOU GET?", "How Far Can You Get?"),
                ("LEVEL {top} IS NO JOKE!", "Level {top} Is No Joke!"),
                ("BEAT THE CLOCK!", "Beat the Clock!"),
                ("ONLY SHARP MINDS REACH LEVEL {top}!", "Only Sharp Minds Reach Level {top}!")]


# ---- tricky pop quizzes (Rahul, 8 Dec: e.g. 99 x 99 = (100-1)x(100-1) = 10000 - 200 + 1): a mental-maths
# trick each, with the steps shown and explained after the countdown
def trick_near100(r):
    k = r.choice([1, 2, 3])
    up = r.random() < 0.4
    n = 100 + k if up else 100 - k
    sg, sw = ("+", "plus") if up else ("−", "minus")
    steps = [f"= (100 {sg} {k}) × (100 {sg} {k})", f"= 10000 {sg} {200 * k} + {k * k}", f"= {n * n}"]
    say = (f"Here's the trick! {words(n).capitalize()} is a hundred {sw} {words(k)}. So it's ten thousand, {sw} {words(200 * k)}, "
           f"plus {words(k * k)}. That's {words(n * n)}!")
    return f"{n} × {n}", n * n, steps, say


def trick_times11(r):
    d1 = r.randint(2, 9)
    d2 = r.randint(max(1, 10 - d1), 9) if r.random() < 0.6 else r.randint(1, 9 - d1 if d1 < 9 else 1)
    a = d1 * 10 + d2
    s_ = d1 + d2
    if s_ >= 10:
        steps = [f"{d1} + {d2} = {s_}", f"{d1} + 1 = {d1 + 1}, then {s_ - 10}, then {d2}", f"= {a * 11}"]
        say = (f"Here's the trick! Add the digits: {words(d1)} plus {words(d2)} is {words(s_)}. Put the {words(s_ - 10)} in the middle "
               f"and carry the one. That's {words(a * 11)}!")
    else:
        steps = [f"{d1} + {d2} = {s_}", f"put {s_} between {d1} and {d2}", f"= {a * 11}"]
        say = f"Here's the trick! Add the digits: {words(s_)}. Put it in the middle. That's {words(a * 11)}!"
    return f"{a} × 11", a * 11, steps, say


def trick_times25(r):
    a = 4 * r.randint(6, 24)
    steps = [f"= {a} ÷ 4 × 100", f"= {a // 4} × 100", f"= {a * 25}"]
    say = f"Here's the trick! Times twenty-five is the same as divide by four, times a hundred. {words(a).capitalize()} divided by four is {words(a // 4)}. That's {words(a * 25)}!"
    return f"{a} × 25", a * 25, steps, say


def trick_square5(r):
    t = r.randint(3, 9)
    n = t * 10 + 5
    steps = [f"{t} × {t + 1} = {t * (t + 1)}", f"then write 25 after it", f"= {n * n}"]
    say = (f"Here's the trick! For a number ending in five, take {words(t)} times {words(t + 1)}, that's {words(t * (t + 1))}, "
           f"then put twenty-five on the end. {words(n * n).capitalize()}!")
    return f"{n} × {n}", n * n, steps, say


def trick_diffsq(r):
    m = 10 * r.randint(2, 9)
    k = r.randint(1, 4)
    steps = [f"= ({m} + {k}) × ({m} − {k})", f"= {m * m} − {k * k}", f"= {(m + k) * (m - k)}"]
    say = (f"Here's the trick! It's {words(m)} plus {words(k)}, times {words(m)} minus {words(k)}. That's {words(m)} squared minus "
           f"{words(k)} squared: {words(m * m)} minus {words(k * k)}, so {words((m + k) * (m - k))}!")
    return f"{m + k} × {m - k}", (m + k) * (m - k), steps, say


def trick_times99(r):
    a = r.randint(12, 89)
    steps = [f"= {a} × 100 − {a}", f"= {a * 100} − {a}", f"= {a * 99}"]
    say = f"Here's the trick! Times ninety-nine is times a hundred, minus once. {words(a * 100).capitalize()} minus {words(a)} is {words(a * 99)}!"
    return f"{a} × 99", a * 99, steps, say


def trick_times5(r):
    a = 2 * r.randint(61, 499)
    steps = [f"= {a} × 10 ÷ 2", f"= {a * 10} ÷ 2", f"= {a * 5}"]
    say = f"Here's the trick! Times five is times ten, then half. {words(a * 10).capitalize()}, halved, is {words(a * 5)}!"
    return f"{a} × 5", a * 5, steps, say


TRICKS = [trick_near100, trick_times11, trick_times25, trick_square5, trick_diffsq, trick_times99, trick_times5]


def pop_trick(fn, r):
    q, ans, steps, say = fn(r)
    spoken_q = q.replace("×", "times")
    for tok in sorted({t for t in q.split() if t.isdigit()}, key=len, reverse=True):
        spoken_q = spoken_q.replace(tok, words(int(tok)))
    return dict(text=f"Pop quiz! What is {q}?", voice=f"Pop quiz! What is {spoken_q}? You have five seconds!", countdown=True,
                seconds=5, answer_text=f"{q} = {ans}", steps=steps, answer_voice=say, tag="POP QUIZ!", question=q, answer=ans)


def target_video(num, r, line=None, trick=None):
    """Video #num of the series: odd videos climb levels 1-5, even ones 4-8, 2 rounds a level.
    Rage bait (the BODMAS trap) in 2 videos out of 4."""
    window = [1, 2, 3, 4, 5] if num % 2 == 1 else [4, 5, 6, 7, 8]
    rage = num % 4 in (2, 3)
    rounds, used = [], set()
    for i, L in enumerate([lv for lv in window for _ in range(2)]):
        for _ in range(30):
            rd = target_round(L, r, trap=rage and i % 2 == 1)
            if rd["target"] not in used:
                break
        used.add(rd["target"])
        rounds.append(rd)
    hook = r.choice(TARGET_HOOKS_RAGE if rage else TARGET_HOOKS)
    pq, chips = TARGET_POLLS[(num - 1) % len(TARGET_POLLS)]
    top = max(window)
    words_ = lambda n: words(n)
    return dict(
        video=num, title=f"Make the Target #{num}: " + line[1].format(top=top, stuck=top - 1), levels=f"{window[0]}-{window[-1]}",
        rage=rage, hook=dict(text=hook, voice=hook), ending=TARGET_ENDING, sub_style=r.randrange(4),
        thumbnail=line[0].format(top=top, stuck=top - 1), rounds=rounds,
        small={"3": pop_trick(trick, r),
               "7": dict(text=pq, voice=pq + " Comment " + ", ".join(c.lower() for c in chips[:-1]) + ", or " + chips[-1].lower() + "!",
                         chips=chips, tag="QUICK POLL!")})


def target_series(count=20, seed=2026):
    """Each video gets its own thumbnail line and pop-quiz trick, cycling through the lists in a shuffled order."""
    r = random.Random(seed)
    lines = TARGET_LINES[:]
    r.shuffle(lines)
    tricks = TRICKS[:]
    r.shuffle(tricks)
    return [target_video(n, r, lines[(n - 1) % len(lines)], tricks[(n - 1) % len(tricks)]) for n in range(1, count + 1)]


def target_series_csv(series, path):
    """One row per round, every video's own data repeated on its rows, so it reads well in Excel."""
    import csv
    cols = ["video", "title", "levels", "rage_bait", "hook", "subscribe_style", "thumbnail_text", "pop_quiz", "pop_quiz_answer",
            "pop_quiz_trick", "poll", "poll_options", "round", "level", "level_name", "seconds", "target", "option_a", "option_b", "option_c", "option_d",
            "answer", "right_equation", "trap_option"]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for v in series:
            pq, pl = v["small"]["3"], v["small"]["7"]
            for i, rd in enumerate(v["rounds"]):
                ok = rd["options"][rd["answer"]]
                trap = [LET for LET, o in zip("ABCD", rd["options"]) if o.get("trap")]
                w.writerow([v["video"], v["title"], v["levels"], "yes" if v["rage"] else "no", v["hook"]["text"], v["sub_style"] + 1,
                            v["thumbnail"], pq["text"], pq["answer_text"], "  ".join(pq.get("steps", [])), pl["text"], " / ".join(pl["chips"]), i + 1, rd["level"],
                            TARGET_LEVELS[rd["level"]]["name"], rd["time"], rd["target"]] + [o["eq"] for o in rd["options"]] +
                           ["ABCD"[rd["answer"]], f"{ok['eq']} = {rd['target']}", trap[0] if trap else ""])


# ============================== Speed Maths: a whole series (8 rounds a video, 4 levels) ==============================
SPEED_HOOKS_RAGE = ["Bet a kid keeps up better than you!", "Adults, no fingers allowed!", "Kids are faster at this. Prove them wrong!"]
SPEED_HOOKS = ["Can you keep up? No calculator. No pausing!", "Numbers flash fast. Can your brain keep up?", "Eight rounds. Faster every time. Ready?"]
SPEED_LINES = [("CAN YOUR BRAIN KEEP UP?", "Can Your Brain Keep Up?"), ("NO CALCULATOR ALLOWED!", "No Calculator Allowed!"),
               ("FASTER EVERY ROUND!", "Faster Every Round!"), ("MOST PEOPLE LOSE COUNT AT LEVEL {stuck}!", "Most People Lose Count at Level {stuck}!"),
               ("KIDS VS ADULTS: WHO'S FASTER?", "Kids vs Adults: Who Is Faster?"), ("10 SECONDS TO ANSWER!", "10 Seconds to Answer!"),
               ("THINK FAST!", "Think Fast!"), ("ONLY SHARP MINDS FINISH LEVEL {top}!", "Only Sharp Minds Finish Level {top}!")]
SPEED_ENDING = "What was your score out of eight? Comment below!"
SPEED_WINDOWS = [[1, 2, 3, 4], [3, 4, 5, 6], [5, 6, 7, 8], [7, 8, 9, 10]]


def speed_video(num, r, line=None, trick=None):
    window = SPEED_WINDOWS[(num - 1) % len(SPEED_WINDOWS)]
    rage = num % 4 in (2, 3)
    rounds = [speed_round(L, r) for L in [lv for lv in window for _ in range(2)]]
    hook = r.choice(SPEED_HOOKS_RAGE if rage else SPEED_HOOKS)
    line = line or SPEED_LINES[0]
    top = max(window)
    return dict(video=num, title=f"Speed Maths #{num}: " + line[1].format(top=top, stuck=top - 1), levels=f"{window[0]}-{window[-1]}",
                rage=rage, hook=dict(text=hook, voice=hook), ending=SPEED_ENDING, sub_style=r.randrange(4),
                thumbnail=line[0].format(top=top, stuck=top - 1), rounds=rounds,
                small={"3": pop_trick(trick or r.choice(TRICKS), r)})


def speed_series(count=20, seed=2027):
    r = random.Random(seed)
    lines = SPEED_LINES[:]
    r.shuffle(lines)
    tricks = TRICKS[:]
    r.shuffle(tricks)
    return [speed_video(n, r, lines[(n - 1) % len(lines)], tricks[(n - 1) % len(tricks)]) for n in range(1, count + 1)]


def speed_series_csv(series, path):
    """One row per round, each video's own data repeated on its rows."""
    import csv
    cols = ["video", "title", "levels", "rage_bait", "hook", "subscribe_style", "thumbnail_text", "pop_quiz", "pop_quiz_answer", "pop_quiz_trick",
            "round", "level", "level_name", "seconds_per_step", "answer_seconds", "start", "steps", "answer", "option_a", "option_b", "option_c",
            "option_d", "right_option", "missed_a_step_option"]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for v in series:
            pq = v["small"]["3"]
            for i, rd in enumerate(v["rounds"]):
                trap = [L for L, o in zip("ABCD", rd["options"]) if o.get("trap")]
                w.writerow([v["video"], v["title"], v["levels"], "yes" if v["rage"] else "no", v["hook"]["text"], v["sub_style"] + 1, v["thumbnail"],
                            pq["text"], pq["answer_text"], "  ".join(pq.get("steps", [])), i + 1, rd["level"], SPEED_LEVELS[rd["level"]]["name"],
                            rd["step_seconds"], rd["time"], rd["start"], "  ".join(s["show"] for s in rd["steps"]), rd["answer_value"]] +
                           [o["value"] for o in rd["options"]] + ["ABCD"[rd["answer"]], trap[0] if trap else ""])


# ============================== Memory Chain: a whole series (one chain from 2 to 9 colours a video) ==============================
MEMORY_HOOKS_RAGE = ["Bet a kid beats you at this!", "Kids remember more than adults. Prove them wrong!"]
MEMORY_HOOKS = ["How long a chain can you remember?", "Nine colours. One chain. Can you keep up?", "Memory test: how far can you get?"]
MEMORY_LINES = [("HOW FAR CAN YOU GET?", "How Far Can You Get?"), ("CAN YOU REMEMBER 9 COLOURS?", "Can You Remember 9 Colours?"),
                ("MOST PEOPLE FORGET AT COLOUR 6!", "Most People Forget at Colour 6!"), ("KIDS VS ADULTS: WHO REMEMBERS MORE?", "Kids vs Adults: Who Remembers More?"),
                ("TEST YOUR MEMORY!", "Test Your Memory!"), ("DON'T BLINK!", "Don't Blink!"), ("ONLY SHARP MINDS REACH 9!", "Only Sharp Minds Reach 9!"),
                ("YOUR BRAIN VS THE GRID", "Your Brain vs the Grid")]
MEMORY_ENDING = "How far did you get? Comment your number!"
ORDINAL = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth"]


def memory_video(num, r, line):
    """Video #num: one chain from 2 to 9 colours; the level (colours used, chain shape, search time) rises through
    the series: videos 1-5 level 1, 6-10 level 2, 11-15 level 3, 16-20 level 4."""
    level = min(4, (num - 1) // 5 + 1)
    rage = num % 4 in (2, 3)
    chain = memory_chain(level, r, plus=1)
    # the memory check after step 4 (the chain of 5): which colour was at one place in the chain
    pos = r.randrange(5)
    right = chain["seq"][pos]
    others = r.sample([i for i in range(chain["colours"]) if i != right], 3)
    opts = others + [right]
    r.shuffle(opts)
    word = ORDINAL[pos]
    small = {"3": dict(text=f"No looking back! What was the {word.upper()} colour?", voice=f"No looking back! What was the {word} colour?",
                       countdown=True, answer_text="", answer_voice=f"It was {PALETTE[right][0]}!", chips=[list(PALETTE[i][1]) for i in opts],
                       answer_index=opts.index(right), tag="MEMORY CHECK!")}
    hook = r.choice(MEMORY_HOOKS_RAGE if rage else MEMORY_HOOKS)
    return dict(video=num, title=f"Memory Chain #{num}: " + line[1], level=level, rage=rage, hook=dict(text=hook, voice=hook),
                ending=MEMORY_ENDING, sub_style=r.randrange(4), thumbnail=line[0], chain=chain, small=small)


def memory_series(count=20, seed=2028):
    r = random.Random(seed)
    lines = MEMORY_LINES[:]
    r.shuffle(lines)
    return [memory_video(n, r, lines[(n - 1) % len(lines)]) for n in range(1, count + 1)]


def memory_series_csv(series, path):
    """One row per step of the chain (2 to 9 colours), each video's own data repeated on its rows."""
    import csv
    cols = ["video", "title", "level", "level_name", "colours_used", "search_seconds", "rage_bait", "hook", "subscribe_style", "thumbnail_text",
            "memory_check", "memory_check_answer", "step", "chain_length", "new_colour", "chain_so_far", "grid", "chain_cells_row_col"]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for v in series:
            ch, mc = v["chain"], v["small"]["3"]
            for i, st in enumerate(ch["steps"]):
                names = [PALETTE[c][0] for c in st["seq"]]
                w.writerow([v["video"], v["title"], v["level"], MEM_LEVELS[v["level"]]["name"], ch["colours"], ch["search"], "yes" if v["rage"] else "no",
                            v["hook"]["text"], v["sub_style"] + 1, v["thumbnail"], mc["voice"], mc["answer_voice"].replace("It was ", "").rstrip("!"),
                            i + 1, st["k"], names[-1] if i else " ".join(names), " ".join(names), f"{st['n']}x{st['n']}",
                            " ".join(f"{a + 1},{b + 1}" for a, b in st["path"])])


# ============================== Guess the Country: a whole series (Rahul, 8 Dec: start with 10 videos) ==============================
COUNTRY_HOOKS = ["Only geography geniuses can answer this!", "Three clues. One country. Can you guess it?", "How well do you know the world?"]
COUNTRY_HOOKS_RAGE = ["Bet a kid knows more countries than you!", "Most adults can't guess all seven!"]
COUNTRY_LINES = [("ONLY GEOGRAPHY GENIUSES GET ALL 7!", "Only Geography Geniuses Get All 7!"), ("3 CLUES. 1 COUNTRY.", "3 Clues, 1 Country: Can You Guess It?"),
                 ("CAN YOU NAME ALL 7?", "Can You Name All 7 Countries?"), ("KIDS VS ADULTS: GEOGRAPHY!", "Kids vs Adults: Geography Quiz!"),
                 ("HOW GOOD IS YOUR GEOGRAPHY?", "How Good Is Your Geography?"), ("NOBODY GETS #6!", "Nobody Gets Country #6!"),
                 ("TEST YOUR WORLD KNOWLEDGE!", "Test Your World Knowledge!"), ("GUESS IT BEFORE THE LAST CLUE!", "Guess It Before the Last Clue!")]
COUNTRY_ENDING = "How many countries did you guess? Comment your score!"
# the bonus question (after country 4): flags that are not in the series' country list
BONUS_FLAGS = [("lb", "LEBANON"), ("cy", "CYPRUS"), ("jm", "JAMAICA"), ("al", "ALBANIA"), ("ug", "UGANDA"), ("dm", "DOMINICA"),
               ("sc", "SEYCHELLES"), ("bz", "BELIZE"), ("mk", "NORTH MACEDONIA"), ("kg", "KYRGYZSTAN")]


def country_list():
    return json.loads((GAMES_DIR / "country" / "countries.json").read_text(encoding="utf-8"))["countries"]


def country_series(count=10, seed=2030):
    """Videos 1..count: 7 countries each, well known and less known taking turns (easy, hard, easy, ...), never
    repeated across the series. Photo credits come from games/country/photos/CREDITS.json."""
    r = random.Random(seed)
    allc = country_list()
    easy = [c for c in allc if c["tier"] == "easy"]
    hard = [c for c in allc if c["tier"] == "hard"]
    r.shuffle(easy)
    r.shuffle(hard)
    if count * 4 > len(easy) or count * 3 > len(hard):
        raise ValueError(f"{count} videos need {count * 4} well-known and {count * 3} less-known countries; the list has {len(easy)} and {len(hard)}.")
    lines = COUNTRY_LINES[:]
    r.shuffle(lines)
    flags = BONUS_FLAGS[:]
    r.shuffle(flags)
    cred_path = GAMES_DIR / "country" / "photos" / "CREDITS.json"
    credits = json.loads(cred_path.read_text(encoding="utf-8")) if cred_path.is_file() else {}
    out = []
    for n in range(1, count + 1):
        e, h = easy[(n - 1) * 4: n * 4], hard[(n - 1) * 3: n * 3]
        picks = [e[0], h[0], e[1], h[1], e[2], h[2], e[3]]
        cs = [dict(code=c["code"], name=c["name"], photo=c["photo"], clues=c["clues"], letters=country_letters(c["name"], r)) for c in picks]
        rage = n % 4 in (2, 3)
        hook = r.choice(COUNTRY_HOOKS_RAGE if rage else COUNTRY_HOOKS)
        fcode, fname = flags[(n - 1) % len(flags)]
        small = {"3": dict(text="Bonus! Which country's flag is this?", voice="Bonus! Which country's flag is this? Three seconds!", countdown=True,
                           answer_text=fname, answer_voice=f"{fname.title()}!", flag=fcode, tag="BONUS!")}
        line = lines[(n - 1) % len(lines)]
        out.append(dict(video=n, title=f"Guess the Country #{n}: {line[1]}", levels="", rage=rage, hook=dict(text=hook, voice=hook),
                        ending=COUNTRY_ENDING, sub_style=r.randrange(4), thumbnail=line[0], countries=cs, small=small,
                        credits={c["code"]: credits[c["code"]] for c in picks if c["code"] in credits}))
    return out


def country_series_csv(series, path):
    """One row per country, each video's own data repeated on its rows."""
    import csv
    cols = ["video", "title", "rage_bait", "hook", "subscribe_style", "thumbnail_text", "bonus_flag", "country_no", "country", "known",
            "clue_1_hard", "clue_2_medium", "clue_3_easy", "letters_shown", "photo", "photo_licence", "photo_by"]
    tiers = {c["code"]: c["tier"] for c in country_list()}
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for v in series:
            for i, ct in enumerate(v["countries"]):
                cr = v["credits"].get(ct["code"], {})
                w.writerow([v["video"], v["title"], "yes" if v["rage"] else "no", v["hook"]["text"], v["sub_style"] + 1, v["thumbnail"],
                            v["small"]["3"]["answer_text"], i + 1, ct["name"], "well known" if tiers.get(ct["code"]) == "easy" else "less known",
                            *ct["clues"], " ".join(ct["name"][k] for k in ct["letters"]), ct["photo"], cr.get("license", ""), cr.get("artist", "")])


# ============================== The Slow Change v3: real scenes (Rahul, 8 Dec) ==============================
# "Make a scene from objects instead of putting them at random. The complete picture should look like a place, with
# people and related objects. The background should look like scenery." Each scene is a place: the engine paints its
# backdrop (sky, hills, sea, road...) and every object stands in a zone where it belongs (kites in the sky, boats on the
# sea, people on the grass), smaller further back. Zones: name -> (y_top, y_bottom, size_at_top, size_at_bottom), in
# the 1920x1080 frame; the scene card is x 140..1780, y 140..1000.
P = "person"
SLOW_SCENES = {
    "park": dict(zones={"sky": (205, 360, 78, 96), "ground": (585, 950, 70, 150)}, objects=[
        ("1fa81", "kite", "sky", ""), ("1f388", "balloon", "sky", ""), ("1f426", "bird", "sky", ""), ("1f98b", "butterfly", "sky", ""),
        ("1f6b6", "walker", "ground", P), ("1f3c3", "runner", "ground", P), ("1f9cd", "boy", "ground", P), ("1f6b6_200d_2640_fe0f", "girl", "ground", P),
        ("1f46b", "couple", "ground", P), ("1f938", "cartwheeling kid", "ground", P), ("1f6b4", "cyclist", "ground", P), ("1f415", "dog", "ground", ""),
        ("1f408", "cat", "ground", ""), ("26bd", "ball", "ground", ""), ("1f333", "tree", "ground", ""), ("1f337", "tulip", "ground", ""),
        ("1f33b", "sunflower", "ground", ""), ("1f366", "ice cream", "ground", ""), ("1f9fa", "picnic basket", "ground", ""),
        ("1f986", "duck", "ground", ""), ("1f407", "rabbit", "ground", ""), ("1f6f9", "skateboard", "ground", ""), ("1f43f", "squirrel", "ground", ""),
        ("1f344", "mushroom", "ground", ""), ("1f94f", "frisbee", "ground", "")]),
    "beach": dict(zones={"sky": (200, 330, 70, 90), "sea": (455, 610, 62, 92), "sand": (690, 955, 84, 150)}, objects=[
        ("1f426", "seagull", "sky", ""), ("1f681", "helicopter", "sky", ""), ("1fa81", "kite", "sky", ""), ("1f388", "balloon", "sky", ""),
        ("26f5", "sailboat", "sea", ""), ("1f6a4", "speedboat", "sea", ""), ("1f3c4", "surfer", "sea", P), ("1f3ca", "swimmer", "sea", P),
        ("1f42c", "dolphin", "sea", ""), ("1f6a3", "rower", "sea", P), ("1f334", "palm tree", "sand", ""), ("26f1", "beach umbrella", "sand", ""),
        ("1f980", "crab", "sand", ""), ("1f41a", "shell", "sand", ""), ("1f3d0", "beach ball", "sand", ""), ("1f6b6", "walker", "sand", P),
        ("1f3c3_200d_2640_fe0f", "runner", "sand", P), ("1f46d", "two friends", "sand", P), ("1f9cd", "boy", "sand", P), ("1f366", "ice cream", "sand", ""),
        ("1f576", "sunglasses", "sand", ""), ("1faa3", "bucket", "sand", ""), ("1f965", "coconut", "sand", ""), ("1f422", "turtle", "sand", ""),
        ("1f415", "dog", "sand", "")]),
    "city": dict(zones={"sky": (200, 320, 72, 92), "back": (575, 640, 62, 74), "road": (688, 805, 105, 135), "front": (868, 960, 110, 140)}, objects=[
        ("1f426", "pigeon", "sky", ""), ("2708", "aeroplane", "sky", ""), ("1f681", "helicopter", "sky", ""), ("1f388", "balloon", "sky", ""),
        ("1f697", "car", "road", ""), ("1f695", "taxi", "road", ""), ("1f68c", "bus", "road", ""), ("1f692", "fire engine", "road", ""),
        ("1f691", "ambulance", "road", ""), ("1f69a", "lorry", "road", ""), ("1f6f5", "scooter", "road", ""), ("1f6b2", "bicycle", "road", ""),
        ("1f6b6", "walker", "back", P), ("1f6b6_200d_2640_fe0f", "woman walking", "back", P), ("1f9cd", "boy", "back", P), ("1f3c3", "runner", "front", P),
        ("1f46b", "couple", "front", P), ("1f9d1_200d_1f9af", "man with a cane", "front", P), ("1f415", "dog", "front", ""), ("1f408", "cat", "back", ""),
        ("1f6a6", "traffic light", "back", ""), ("1f333", "tree", "back", ""), ("1f4ee", "postbox", "front", ""), ("1f6cd", "shopping bags", "front", ""),
        ("1fab4", "plant pot", "front", ""), ("1f6b4", "cyclist", "front", P)]),
    "farm": dict(zones={"sky": (205, 340, 74, 92), "ground": (630, 955, 76, 150)}, objects=[
        ("1f426", "bird", "sky", ""), ("1f41d", "bee", "sky", ""), ("1f98b", "butterfly", "sky", ""), ("2708", "aeroplane", "sky", ""),
        ("1f404", "cow", "ground", ""), ("1f416", "pig", "ground", ""), ("1f413", "rooster", "ground", ""), ("1f414", "hen", "ground", ""),
        ("1f411", "sheep", "ground", ""), ("1f40e", "horse", "ground", ""), ("1f410", "goat", "ground", ""), ("1f986", "duck", "ground", ""),
        ("1f69c", "tractor", "ground", ""), ("1f33b", "sunflower", "ground", ""), ("1f33d", "corn", "ground", ""), ("1f955", "carrot", "ground", ""),
        ("1f333", "tree", "ground", ""), ("1f415", "dog", "ground", ""), ("1f408", "cat", "ground", ""), ("1f407", "rabbit", "ground", ""),
        ("1f6b6", "farmer", "ground", P), ("1f9cd_200d_2640_fe0f", "girl", "ground", P), ("1f9fa", "basket", "ground", ""), ("1f344", "mushroom", "ground", ""),
        ("1f33c", "daisy", "ground", "")]),
    "space": dict(zones={"sky": (195, 690, 70, 125), "moon": (810, 955, 92, 140)}, objects=[
        ("1fa90", "planet", "sky", ""), ("2b50", "star", "sky", ""), ("2604", "comet", "sky", ""), ("1f6f8", "flying saucer", "sky", ""),
        ("1f6f0", "satellite", "sky", ""), ("1f680", "rocket", "sky", ""), ("1f30d", "Earth", "sky", ""),
        ("1f9d1_200d_1f680", "astronaut", "sky", P), ("1f47d", "alien", "sky", ""), ("1f319", "moon", "sky", ""), ("1f31e", "sun", "sky", ""),
        ("1f916", "robot", "moon", ""), ("1f47d", "alien", "moon", ""), ("1faa8", "rock", "moon", ""), ("1f52d", "telescope", "moon", ""),
        ("1f680", "rocket", "moon", ""), ("1f6f8", "flying saucer", "moon", ""), ("1f9d1_200d_1f680", "astronaut", "moon", P)]),
    "under the sea": dict(zones={"water": (215, 740, 72, 125), "floor": (840, 955, 82, 132)}, objects=[
        ("1f420", "fish", "water", ""), ("1f421", "blowfish", "water", ""), ("1f42c", "dolphin", "water", ""), ("1f433", "whale", "water", ""),
        ("1f988", "shark", "water", ""), ("1f419", "octopus", "water", ""), ("1f991", "squid", "water", ""), ("1fabc", "jellyfish", "water", ""),
        ("1f422", "turtle", "water", ""), ("1f9dc", "mermaid", "water", P), ("1f3ca", "swimmer", "water", P), ("1f980", "crab", "floor", ""),
        ("1f99e", "lobster", "floor", ""), ("1f41a", "shell", "floor", ""), ("1fab8", "coral", "floor", ""), ("1f48e", "gem", "floor", ""),
        ("1fa99", "coin", "floor", ""), ("2693", "anchor", "floor", ""), ("1faa8", "rock", "floor", "")]),
    "classroom": dict(zones={"wall": (420, 520, 64, 76), "floor": (760, 955, 92, 142)}, objects=[
        ("23f0", "clock", "wall", ""), ("1f5bc", "picture", "wall", ""), ("1f3a8", "palette", "wall", ""), ("1f30e", "globe", "floor", ""),
        ("1f6b6", "boy", "floor", P), ("1f9cd_200d_2640_fe0f", "girl", "floor", P), ("1f9cd", "pupil", "floor", P), ("1f938", "cartwheeling kid", "floor", P),
        ("1fa91", "chair", "floor", ""), ("1f392", "school bag", "floor", ""), ("1f4da", "books", "floor", ""), ("1f34e", "apple", "floor", ""),
        ("270f", "pencil", "floor", ""), ("1f4cf", "ruler", "floor", ""), ("1f9ee", "abacus", "floor", ""), ("1f52c", "microscope", "floor", ""),
        ("1fab4", "plant", "floor", ""), ("1f408", "cat", "floor", "")]),
}
SCENE_X = (215, 1705)          # where objects may stand, inside the card


def _place(zone, r, placed, tries=300):
    y0, y1, s0, s1 = zone
    for _ in range(tries):
        y = r.uniform(y0, y1)
        k = (y - y0) / max(1, y1 - y0)
        size = (s0 + (s1 - s0) * k) * r.uniform(0.92, 1.08) * 1.15       # a bit bigger so they read well
        x = r.uniform(SCENE_X[0] + size / 2, SCENE_X[1] - size / 2)
        if all(math.hypot(x - p["x"], (y - p["y"]) * 1.35) > (size + p["size"]) * 0.56 for p in placed):
            return x, y, size
    return None


def slow_round(level, r, theme=None, n=None):
    """One round: a scene (a place) with n objects standing where they belong, and one change. Colour changes are
    never on people (a green face looks wrong)."""
    spec = SLOW_LEVELS[level]
    theme = theme if theme in SLOW_SCENES else r.choice(sorted(SLOW_SCENES))
    sc = SLOW_SCENES[theme]
    n = n or spec["n"]
    pool = sc["objects"][:]
    placed = []
    zone_full = set()
    while len(placed) < n:
        cand = [o for o in pool if o[2] not in zone_full] or [o for o in sc["objects"] if o[2] not in zone_full]
        if not cand:
            break
        code, name, zname, kind = r.choice(cand)
        # sky and the classroom wall hold only a few things; the ground holds the most
        if zname in ("sky", "wall") and sum(1 for p in placed if p["zone"] == zname) >= (3 if n <= 9 else 5) and theme != "space":
            zone_full.add(zname)
            continue
        spot = _place(sc["zones"][zname], r, placed)
        if not spot:
            zone_full.add(zname)
            continue
        if (code, name, zname, kind) in pool:
            pool.remove((code, name, zname, kind))
        x, y, size = spot
        placed.append(dict(code=code, name=name, zone=zname, person=kind == P, x=round(x, 1), y=round(y, 1), size=round(size, 1),
                           flip=r.random() < 0.5, rot=round(r.uniform(-5, 5), 1)))
    placed.sort(key=lambda p: p["y"])          # back to front
    change = r.choice(spec["changes"])
    things = [i for i, p in enumerate(placed) if not p["person"]]
    order = sorted(range(len(placed)), key=lambda i: placed[i]["size"])
    if change == "colour":
        pick = [i for i in order if i in things]
    else:
        pick = order
    if spec.get("big"):                        # easy levels: one of the three biggest
        idx = r.choice(pick[-3:])
    elif spec.get("small"):
        idx = r.choice(pick[: max(1, len(pick) // 2)])
    else:
        idx = r.choice(pick)
    ch = dict(type=change, index=idx)
    if change == "colour":
        ch["hue"] = r.choice([110, 150, 180, 210, 250])
    elif change == "size":
        ch["scale"] = 1.45
    elif change == "turn":
        ch["angle"] = r.choice([-1, 1]) * 50
    elif change == "move":
        o = placed[idx]
        zy0, zy1 = sc["zones"][o["zone"]][:2]
        opts = [(dx, dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                if SCENE_X[0] < o["x"] + dx * o["size"] * 0.9 < SCENE_X[1] and zy0 - 20 < o["y"] + dy * o["size"] * 0.6 < zy1 + 20]
        dx, dy = r.choice(opts or [(1, 0)])
        ch["dx"], ch["dy"] = round(dx * o["size"] * 0.9, 1), round(dy * o["size"] * 0.6, 1)
    return dict(game="slow", level=level, theme=theme, objects=placed, change=ch)


# ============================== The Slow Change: a whole series from Rahul's pictures (11 Dec) ==============================
# 10 videos x 8 rounds. Rounds 1-4 come from the easy pictures (levels 1-2), rounds 5-8 from the hard ones (levels 3-4);
# within each half the bigger change comes first. A picture is used at most once per video, and each of its (up to 3)
# objects at most once in the series. Pictures and masks: games/slow/pictures/<group>/, games/slow/masks/<id>_<n>.png.
SLOW_HOOKS = ["Blink and you'll miss it!", "Something is changing. Can you see it?", "Watch closely. Very closely!"]
SLOW_HOOKS_RAGE = ["Most people never notice the change!", "Bet a kid spots it before you do!"]
SLOW_LINES = [("DID YOU SPOT THE CHANGE?", "Did You Spot the Change?"), ("SOMETHING IS CHANGING…", "Something Is Changing... Can You See It?"),
              ("ONLY 1 IN 10 SEE IT!", "Only 1 in 10 People See It!"), ("WATCH VERY CLOSELY!", "Watch Very Closely!"),
              ("KIDS SPOT IT FIRST!", "Kids Spot It First!"), ("YOUR EYES WILL MISS IT!", "Your Eyes Will Miss It!"),
              ("CAN YOU SEE IT CHANGE?", "Can You See It Change?"), ("THE SLOWEST CHANGE EVER", "The Slowest Change Ever")]
SLOW_ENDING = "How many changes did you spot? Comment your score!"
SLOW_POLLS = [("Did you spot it before the replay?", "Did you spot it before the replay? Comment yes or no!", ["YES", "NO"]),
              ("How many have you spotted so far?", "How many have you spotted so far? Comment your score!", ["0", "1", "2", "3", "4"]),
              ("Colour changes: easy or hard?", "Colour changes: easy or hard for you? Comment below!", ["EASY", "HARD"])]


def slow_objects(group):
    """Every object chosen for a group's pictures, with its picture id, file, mask and size (% of the picture)."""
    import numpy as np
    from PIL import Image
    picks = json.loads((GAMES_DIR / "slow" / f"picks_{group}.json").read_text(encoding="utf-8"))
    out = []
    for pid, info in picks.items():
        if pid.startswith("_"):
            continue
        for i, pk in enumerate(info["picks"]):
            mp = GAMES_DIR / "slow" / "masks" / f"{pid}_{i + 1}.png"
            if not mp.is_file():
                continue
            size = float((np.asarray(Image.open(mp)) > 127).mean() * 100)
            if size < 0.02:
                continue
            out.append(dict(pid=pid, n=i + 1, group=group, file=info["file"], place=info["place"], name=pk["name"],
                            hue=pk.get("hue", 150), tint=pk.get("tint"), size=round(size, 2)))
    return out


def slow_series(count=10, seed=2031):
    r = random.Random(seed)
    pools = {g: slow_objects(g) for g in ("easy", "hard")}
    used, uses = set(), {}
    lines = SLOW_LINES[:]
    r.shuffle(lines)
    out = []
    for v in range(1, count + 1):
        rounds, names = [], set()
        for group, levels in (("easy", (1, 1, 2, 2)), ("hard", (3, 3, 4, 4))):
            # the least-used pictures go first (then those with most objects left), so every picture gets used
            left = {}
            for o in pools[group]:
                if (o["pid"], o["n"]) not in used:
                    left.setdefault(o["pid"], []).append(o)
            chosen = []
            for p in sorted(left, key=lambda p: (uses.get(p, 0), -len(left[p]), r.random())):
                fresh = [o for o in left[p] if o["name"].lower() not in names]   # no "Africa" twice in one video
                if not fresh:
                    continue
                o = max(fresh, key=lambda o: o["size"] * (0.7 + 0.6 * r.random()))
                chosen.append(o)
                names.add(o["name"].lower())
                uses[p] = uses.get(p, 0) + 1
                if len(chosen) == 4:
                    break
            chosen.sort(key=lambda o: -o["size"])               # bigger change first: easier
            for o, lvl in zip(chosen, levels):
                used.add((o["pid"], o["n"]))
                ch = dict(type="tint" if o["tint"] else "colour", name=o["name"], mask=f"{o['pid']}_{o['n']}.png", after=o["file"], hue=o["hue"])
                if o["tint"]:
                    ch["tint"] = o["tint"]
                rounds.append(dict(level=lvl, picture=o["file"], group=group, pid=o["pid"], place=o["place"], objects=[], change=ch, size=o["size"]))
        rage = v % 4 in (2, 3)
        hook = r.choice(SLOW_HOOKS_RAGE if rage else SLOW_HOOKS)
        line = lines[(v - 1) % len(lines)]
        q = SLOW_POLLS[(v - 1) % len(SLOW_POLLS)]
        out.append(dict(video=v, title=f"The Slow Change #{v}: {line[1]}", levels="1-4", rage=rage, hook=dict(text=hook, voice=hook),
                        ending=SLOW_ENDING, sub_style=r.randrange(4), thumbnail=line[0], look="image",
                        end_picture=rounds[0]["picture"], rounds=rounds,
                        small={"3": dict(text=q[0], voice=q[1], chips=q[2], tag="QUICK POLL!")}))
    return out


def slow_series_csv(series, path):
    import csv
    cols = ["video", "title", "rage_bait", "hook", "thumbnail_text", "poll", "round", "level", "picture_id", "picture_file", "place",
            "object", "change", "size_percent", "mask"]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for v in series:
            for i, rd in enumerate(v["rounds"]):
                w.writerow([v["video"], v["title"], "yes" if v["rage"] else "no", v["hook"]["text"], v["thumbnail"], v["small"]["3"]["text"],
                            i + 1, rd["level"], rd["pid"], rd["picture"], rd["place"], rd["change"]["name"],
                            "turns pink" if rd["change"]["type"] == "tint" else "changes colour", rd["size"], rd["change"]["mask"]])
