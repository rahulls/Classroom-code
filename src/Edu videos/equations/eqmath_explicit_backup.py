"""Maths for the equation videos: read a typed equation in x safely, check it over a range, and find its axis crossings.

Accepted: numbers, x, pi, e, + - * / ^ ** ( ), implicit multiplication (2x, x(x+1), 3sin(x)),
and sin cos tan exp log sqrt abs. Anything else is refused.
"""

import math
import re

import numpy as np

FUNCS = {
    "sin": np.sin, "cos": np.cos, "tan": np.tan, "exp": np.exp, "log": np.log, "sqrt": np.sqrt, "abs": np.abs,
}
CONSTS = {"pi": math.pi, "e": math.e}
TOKEN = re.compile(r"\s*(\d+\.?\d*|\.\d+|x|pi|e|sin|cos|tan|exp|log|sqrt|abs|\*\*|[+\-*/()])\s*")
MAX_CROSSINGS = 8  # each crossing is a 2-second hold, so more would make the video too long


def normalise(text: str) -> str:
    s = text.strip().replace("^", "**").replace("\u2212", "-").replace("\u00d7", "*").replace("\u00b7", "*")
    # implicit multiplication: 2x, 2(x+1), x(x-1), )x, )(, 3sin, 2pi
    s = re.sub(r"(\d|\)|x|pi|e)\s*(x|\(|pi\b|e\b|sin|cos|tan|exp|log|sqrt|abs)", r"\1*\2", s)
    s = re.sub(r"(\d|\))\s*(x|\()", r"\1*\2", s)
    return s


def check_tokens(s: str) -> None:
    pos = 0
    while pos < len(s):
        m = TOKEN.match(s, pos)
        if not m or m.end() == pos:
            raise ValueError(f"Not understood near \"{s[pos:pos + 10]}\". Use x, numbers, + - * / ^ and brackets.")
        pos = m.end()


def compile_expr(text: str):
    """Returns f(x) that works on numpy arrays. Raises ValueError with a message for the teacher."""
    s = normalise(text)
    if not s:
        raise ValueError("Type an equation in x, for example 2x^3 - 5x^2 + 2.")
    check_tokens(s)
    if "=" in s:
        raise ValueError("Type the right-hand side only, for example 2x^3 - 5x^2 + 2 (not y = ...).")
    code = compile(s, "<equation>", "eval")
    names = {**FUNCS, **CONSTS}

    def f(x):
        with np.errstate(all="ignore"):
            return eval(code, {"__builtins__": {}}, {**names, "x": np.asarray(x, dtype=float)})

    return f


def _grid(x0, x1, n=20001):
    """Points for checking: dense near the origin (the warp used for wide ranges, see equation_scene)."""
    if max(abs(x0), abs(x1)) > 20:
        return np.sinh(np.linspace(np.arcsinh(x0), np.arcsinh(x1), n))
    return np.linspace(x0, x1, n)


def analyse(text: str, x_min: float, x_max: float) -> dict:
    """Check the equation over the range and list the axis crossings (sorted), or say why it cannot be used."""
    try:
        if not (x_max > x_min):
            raise ValueError("The range needs x max greater than x min.")
        if max(abs(x_min), abs(x_max)) > 1e6:
            raise ValueError("Keep the range within plus or minus 1,000,000.")
        f = compile_expr(text)
        xs = _grid(x_min, x_max)
        ys = np.asarray(f(xs), dtype=float)
        if ys.shape != xs.shape:
            ys = np.broadcast_to(ys, xs.shape).astype(float)
        bad = ~np.isfinite(ys)
        if bad.any():
            where = float(xs[bad][0])
            raise ValueError(f"The equation is not finite at x = {where:.4g} (division by zero or a square root of a negative number). Choose a range that avoids it.")
        roots = []
        sgn = np.sign(ys)
        idx = np.where(sgn[:-1] * sgn[1:] < 0)[0]
        for i in idx:
            a, b = float(xs[i]), float(xs[i + 1])
            fa = float(f(a))
            for _ in range(80):
                m = 0.5 * (a + b)
                fm = float(f(m))
                if fm == 0:
                    a = b = m
                    break
                if np.sign(fm) == np.sign(fa):
                    a, fa = m, fm
                else:
                    b = m
            roots.append(0.5 * (a + b))
        zeros = xs[np.abs(ys) == 0]
        roots += [float(z) for z in zeros]
        if x_min <= 0 <= x_max:
            roots.append(0.0)  # the y-axis crossing is also a hold
        cross = []
        for r in sorted(roots):
            if not cross or abs(r - cross[-1]) > 1e-9:
                cross.append(r)
        if len(cross) > MAX_CROSSINGS:
            raise ValueError(f"This range has {len(cross)} axis crossings. The video allows up to {MAX_CROSSINGS}, so use a narrower range.")
        ylim = [float(np.min(ys)), float(np.max(ys))]
        return {"ok": True, "crossings": cross, "y_min": ylim[0], "y_max": ylim[1], "normalised": normalise(text)}
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    except (SyntaxError, TypeError, NameError, ZeroDivisionError, OverflowError) as e:
        return {"ok": False, "error": f"Could not read this equation ({type(e).__name__}). Check the brackets and the powers."}
