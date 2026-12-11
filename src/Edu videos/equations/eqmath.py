"""Maths for the equation videos.

Two kinds of equation, both read safely from typed text:
  explicit:   y = f(x)            over an x range
  parametric: x = X(t), y = Y(t)  over a t range (for example Lissajous curves)

Accepted: numbers, the variable (x or t), pi, e, + - * / ^ ** ( ), implicit multiplication (2x, 2(t+1), 3sin(t)),
sin cos tan exp log sqrt abs, and named parameters (a, b, delta or the letter δ) given with their values.
Anything else is refused.
"""

import math
import re

import numpy as np

FUNCS = {"sin": np.sin, "cos": np.cos, "tan": np.tan, "exp": np.exp, "log": np.log, "sqrt": np.sqrt, "abs": np.abs}
CONSTS = {"pi": math.pi, "e": math.e}
MAX_CROSSINGS = 8        # explicit: each axis crossing is a 2-second hold
MAX_PARAM_HOLDS = 12     # parametric: each moment on an axis is a 2-second hold


def token_re(var: str):
    return re.compile(r"\s*(\d+\.?\d*|\.\d+|" + var + r"|pi|e|sin|cos|tan|exp|log|sqrt|abs|\*\*|[+\-*/()])\s*")


def apply_params(text: str, params: dict) -> str:
    """Puts parameter values into the text: a -> (3), delta -> (0.5). δ is accepted as delta."""
    s = text.replace("\u03b4", "delta")
    for name, val in (params or {}).items():
        s = re.sub(r"(?<![A-Za-z])" + re.escape(name) + r"(?![A-Za-z])", "(" + repr(float(val)) + ")", s)
    return s


def normalise(text: str, var: str = "x") -> str:
    s = text.strip()
    s = re.sub(r"^\s*[xyXY]\s*(\(\s*t\s*\))?\s*=\s*", "", s)  # a leading "x =", "y =", "x(t) ="
    s = s.replace("^", "**").replace("\u2212", "-").replace("\u00d7", "*").replace("\u00b7", "*")
    s = re.sub(r"(\d|\)|" + var + r"|pi|e)\s*(" + var + r"|\(|pi\b|e\b|sin|cos|tan|exp|log|sqrt|abs)", r"\1*\2", s)
    s = re.sub(r"(\d|\))\s*(" + var + r"|\()", r"\1*\2", s)
    return s


def check_tokens(s: str, var: str) -> None:
    tok = token_re(var)
    pos = 0
    while pos < len(s):
        m = tok.match(s, pos)
        if not m or m.end() == pos:
            raise ValueError(f"Not understood near \"{s[pos:pos + 10]}\". Use {var}, numbers, + - * / ^ and brackets.")
        pos = m.end()


def compile_expr(text: str, var: str = "x"):
    """Returns f(v) that works on numpy arrays, v being the variable (x or t). Raises ValueError for the teacher."""
    s = normalise(text, var)
    if not s:
        raise ValueError(f"Type an expression in {var}, for example 2{var}^3 - 5{var}^2 + 2.")
    check_tokens(s, var)
    if "=" in s:
        raise ValueError("Type the right-hand side only, for example 2x^3 - 5x^2 + 2 (not y = ...).")
    code = compile(s, "<equation>", "eval")
    names = {**FUNCS, **CONSTS}

    def f(v):
        with np.errstate(all="ignore"):
            return eval(code, {"__builtins__": {}}, {**names, var: np.asarray(v, dtype=float)})

    return f


def _grid(x0, x1, n=20001):
    """Points for checking: dense near the origin (the warp used for wide ranges, see equation_scene)."""
    if max(abs(x0), abs(x1)) > 20:
        return np.sinh(np.linspace(np.arcsinh(x0), np.arcsinh(x1), n))
    return np.linspace(x0, x1, n)


def _as_array(v, shape):
    return np.broadcast_to(np.asarray(v, dtype=float), shape).astype(float)


def _bisect_root(f, a, b, fa, iters=80):
    for _ in range(iters):
        m = 0.5 * (a + b)
        fm = float(f(m))
        if fm == 0:
            return m
        if np.sign(fm) == np.sign(fa):
            a, fa = m, fm
        else:
            b = m
    return 0.5 * (a + b)


def _sign_roots(f, xs, ys):
    """Roots of f between grid points (sign changes, refined), plus grid points where f is exactly 0."""
    out = []
    sgn = np.sign(ys)
    for i in np.where(sgn[:-1] * sgn[1:] < 0)[0]:
        a, b = float(xs[i]), float(xs[i + 1])
        out.append(_bisect_root(f, a, b, float(f(a))))
    out += [float(z) for z in xs[np.abs(ys) == 0]]
    return out


def _merge(values, tol=1e-9):
    cross = []
    for r in sorted(values):
        if not cross or abs(r - cross[-1]) > tol:
            cross.append(r)
    return cross


def analyse(text: str, x_min: float, x_max: float) -> dict:
    """Explicit y = f(x): check over the range and list the axis crossings (sorted), or say why it cannot be used."""
    try:
        if not (x_max > x_min):
            raise ValueError("The range needs x max greater than x min.")
        if max(abs(x_min), abs(x_max)) > 1e6:
            raise ValueError("Keep the range within plus or minus 1,000,000.")
        f = compile_expr(text, "x")
        xs = _grid(x_min, x_max)
        ys = _as_array(f(xs), xs.shape)
        bad = ~np.isfinite(ys)
        if bad.any():
            raise ValueError(f"The equation is not finite at x = {float(xs[bad][0]):.4g} (division by zero or a square root of a negative number). Choose a range that avoids it.")
        roots = _sign_roots(f, xs, ys)
        if x_min <= 0 <= x_max:
            roots.append(0.0)  # the y-axis crossing is also a hold
        cross = _merge(roots)
        if len(cross) > MAX_CROSSINGS:
            raise ValueError(f"This range has {len(cross)} axis crossings. The video allows up to {MAX_CROSSINGS}, so use a narrower range.")
        return {"ok": True, "crossings": cross, "y_min": float(np.min(ys)), "y_max": float(np.max(ys)), "normalised": normalise(text, "x")}
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    except (SyntaxError, TypeError, NameError, ZeroDivisionError, OverflowError) as e:
        return {"ok": False, "error": f"Could not read this equation ({type(e).__name__}). Check the brackets and the powers."}


def analyse_parametric(x_text: str, y_text: str, params: dict, t_min: float, t_max: float) -> dict:
    """Parametric x = X(t), y = Y(t): check over t and list the moments the point is on an axis (sorted)."""
    try:
        if not (t_max > t_min):
            raise ValueError("The t range needs t to be greater than t from.")
        if max(abs(t_min), abs(t_max)) > 1e6:
            raise ValueError("Keep the t range within plus or minus 1,000,000.")
        fx = compile_expr(apply_params(x_text, params), "t")
        fy = compile_expr(apply_params(y_text, params), "t")
        ts = np.linspace(t_min, t_max, 20001)
        xs = _as_array(fx(ts), ts.shape)
        ys = _as_array(fy(ts), ts.shape)
        for name, arr in (("x", xs), ("y", ys)):
            bad = ~np.isfinite(arr)
            if bad.any():
                raise ValueError(f"{name}(t) is not finite at t = {float(ts[bad][0]):.4g}. Choose a t range that avoids it.")
        events = _sign_roots(fx, ts, xs) + _sign_roots(fy, ts, ys)  # x = 0 (on the y-axis) or y = 0 (on the x-axis)
        cross = _merge(events)
        if len(cross) > MAX_PARAM_HOLDS:
            raise ValueError(f"This range has {len(cross)} moments on an axis. The video allows up to {MAX_PARAM_HOLDS}, so use a shorter t range.")
        return {
            "ok": True,
            "crossings": cross,
            "x_min": float(np.min(xs)), "x_max": float(np.max(xs)),
            "y_min": float(np.min(ys)), "y_max": float(np.max(ys)),
            "normalised": [normalise(apply_params(x_text, params), "t"), normalise(apply_params(y_text, params), "t")],
        }
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    except (SyntaxError, TypeError, NameError, ZeroDivisionError, OverflowError) as e:
        return {"ok": False, "error": f"Could not read this equation ({type(e).__name__}). Check the brackets and the powers."}
