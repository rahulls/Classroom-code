"""Macro snowflakes (Rahul, 4 Dec 2026: "this quality snowflake video ... floating through the entire screen").

Realistic stellar-dendrite ice crystals float through a dark blue night like a macro photo:
- every flake is built procedurally (hex plate core, six fern-like arms with side branches at 60 degrees,
  irregular sub-branches and rime ice beads, small differences between arms like real crystals) into
  maps of cover, surface normal, frost facets, thickness and growth time;
- the GPU lights every flake from its current 3D orientation each frame, so thousands of tiny ice facets
  glitter and twinkle as it turns and tumbles;
- depth of field: far and near flakes are soft and out of focus, the focus racks from one hero flake to
  the next; now and then a hero crystallises in mid-air, its branches growing out with a glowing front;
- soft bokeh discs, fine drifting ice dust, star glints and a bloom finish the look.
All drawing runs on the GPU (moderngl, the same context as gl3d) and is read back once per frame.
"""
import math

import cairo
import moderngl
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

from common import DH, DW, TAU, clamp01
from gl3d import gl
from scenes import P, Scene

HEX_N = [(math.cos(math.radians(30 + 60 * k)), math.sin(math.radians(30 + 60 * k))) for k in range(6)]
APO = math.cos(math.radians(30))  # apothem of the unit hexagon through the arm tips
BIS = (-0.5, APO)  # normal of the 30 degree bisector between arm 0 and arm 1


def _hex_room(px, py, dx, dy, r=1.0):
    """How far you can go from p along d before leaving the hexagon (vertices on the arms, radius r)."""
    best = 9.0
    for nx, ny in HEX_N:
        dn = dx * nx + dy * ny
        if dn > 1e-6:
            best = min(best, (r * APO - (px * nx + py * ny)) / dn)
    return max(0.0, best)


def _bis_room(px, py, dx, dy):
    dn = dx * BIS[0] + dy * BIS[1]
    if dn <= 1e-6:
        return 9.0
    return max(0.0, -(px * BIS[0] + py * BIS[1]) / dn)


# ------------------------------------------------------------------------------------------------
# crystal geometry: tapered segments in flake units (arm length 1), with growth times
# ------------------------------------------------------------------------------------------------

def flake_spec(rng):
    rc = rng.uniform(0.08, 0.2)  # hex plate core
    plate = rng.random() < 0.3  # broad 'stellar plate' arms instead of a fern
    w0 = rng.uniform(0.07, 0.11) if plate else rng.uniform(0.034, 0.054)  # arm width
    spacing = rng.uniform(0.07, 0.11) if plate else rng.uniform(0.04, 0.07)
    full = rng.uniform(0.35, 0.6) if plate else rng.uniform(0.7, 0.98)  # how far the side branches reach
    tert = 0.0 if plate else rng.uniform(0.6, 1.0) if rng.random() < 0.9 else 0.0  # sub-branch fullness
    tip_plate = rng.uniform(0.04, 0.08) if rng.random() < 0.35 else 0.0
    rime = rng.uniform(0.9, 1.8)  # how many ice beads
    ph, fr = rng.uniform(0, TAU), rng.uniform(0.6, 1.4)
    tmpl = []  # one side of one arm: (x, length factor)
    x = rc * rng.uniform(0.75, 1.15) + 0.02
    i = 0
    while x < 0.94:
        f = full * (0.72 + 0.28 * (0.5 + 0.5 * math.sin(i * fr + ph))) * rng.uniform(0.9, 1.08)
        tmpl.append((x, f))
        x += spacing * rng.uniform(0.75, 1.3)
        i += 1
    segs = []  # (level, x0, y0, x1, y1, w0, w1, t0, t1)
    for arm in range(6):
        ca, sa = math.cos(arm * TAU / 6), math.sin(arm * TAU / 6)
        ja = rng.normal(1, 0.025)

        def put(level, x0, y0, x1, y1, a, b, t0, t1):
            segs.append((level, x0 * ca - y0 * sa, x0 * sa + y0 * ca, x1 * ca - y1 * sa, x1 * sa + y1 * ca, a, b, t0, t1))

        L = min(1.0, ja)
        put(0, 0.0, 0.0, L, 0.0, w0, w0 * 0.42, 0.0, L)
        for side in (1, -1):
            js = rng.normal(1, 0.03)
            for k, (bx, f) in enumerate(tmpl):
                if bx > L * 0.95:
                    break
                dx, dy = 0.5, APO * side
                room = min(_hex_room(bx, 0, dx, abs(dy), L), _bis_room(bx, 0, dx, abs(dy)) - 0.012)
                lb = max(0.0, room * f * js * rng.uniform(0.94, 1.06))
                if lb < 0.012:
                    continue
                t0 = bx + 0.02
                t1 = t0 + lb / 0.85
                put(1, bx, 0.0, bx + dx * lb, dy * lb, w0 * (0.75 if plate else 0.6), w0 * (0.2 if plate else 0.3), t0, t1)
                if not tert:
                    continue
                # sub-branches along the side branch, parallel to the arms (0 and 120 degrees), a bit irregular
                nxt = tmpl[k + 1][0] - bx if k + 1 < len(tmpl) else spacing
                cap = 0.8 * min(nxt, spacing)
                s = lb * rng.uniform(0.12, 0.25)
                while s < lb * 0.9:
                    qx, qy = bx + dx * s, abs(dy) * s
                    fade = (1 - s / lb) ** 0.6
                    for ex, ey in ((1.0, 0.0), (-0.5, APO)):
                        if rng.random() < 0.12:
                            continue
                        room3 = min(_hex_room(qx, qy, ex, ey, L * 0.985), _bis_room(qx, qy, ex, ey) - 0.01, cap)
                        l3 = room3 * tert * fade * rng.uniform(0.5, 1.1)
                        if l3 > 0.01:
                            j = rng.normal(0, 0.05)
                            cj, sj = math.cos(j), math.sin(j)
                            fx, fy = ex * cj - ey * sj, ex * sj + ey * cj
                            ts = t0 + s / 0.85
                            put(2, qx, qy * side, qx + fx * l3, (qy + fy * l3) * side, w0 * 0.4, w0 * 0.2, ts, ts + l3 / 0.75)
                    s += spacing * rng.uniform(0.35, 0.6)
    # rime: little ice beads stuck along every branch
    beads = []
    for lv, x0, y0, x1, y1, a, b, t0, t1 in segs:
        L = math.hypot(x1 - x0, y1 - y0)
        n = int(L / max(a, 1e-3) * 1.6 * rime * rng.uniform(0.5, 1.0))
        for _ in range(n):
            u = rng.random()
            w = a + (b - a) * u
            px, py = x0 + (x1 - x0) * u, y0 + (y1 - y0) * u
            nx, ny = -(y1 - y0) / (L or 1), (x1 - x0) / (L or 1)
            off = rng.uniform(-0.55, 0.55) * w
            beads.append((px + nx * off, py + ny * off, w * rng.uniform(0.22, 0.55), t0 + (t1 - t0) * u, rng.uniform(0.75, 1.05)))
    return {"rc": rc, "w0": w0, "tip": tip_plate, "segs": segs, "beads": beads}


def _seg_path(ctx, x0, y0, x1, y1, a, b):
    dx, dy = x1 - x0, y1 - y0
    L = math.hypot(dx, dy) or 1e-6
    nx, ny = -dy / L, dx / L
    ctx.move_to(x0 + nx * a / 2, y0 + ny * a / 2)
    ctx.line_to(x1 + nx * b / 2, y1 + ny * b / 2)
    ctx.line_to(x1 - nx * b / 2, y1 - ny * b / 2)
    ctx.line_to(x0 - nx * a / 2, y0 - ny * a / 2)
    ctx.close_path()


def _hexagon(ctx, r, rot=0.0):
    for k in range(6):
        a = rot + k * TAU / 6
        (ctx.move_to if k == 0 else ctx.line_to)(r * math.cos(a), r * math.sin(a))
    ctx.close_path()


def _rasterise(spec, size):
    """-> thick (0..1 per level), cover, ridge, bead bumps, arrival time (0..1) as float arrays."""
    R = size * 0.47
    out = {}
    tmax = max(s[8] for s in spec["segs"])
    order = sorted(spec["segs"], key=lambda s: -s[0])  # sub-branches first, arms last on top
    rc, tip = spec["rc"], spec["tip"]
    lvl_v = {0: 1.0, 1: 0.78, 2: 0.58}

    def grad(c, x0, y0, x1, y1, t0, t1):
        g = cairo.LinearGradient(x0, y0, x1, y1)
        g.add_color_stop_rgb(0, t0 / tmax, t0 / tmax, t0 / tmax)
        g.add_color_stop_rgb(1, t1 / tmax, t1 / tmax, t1 / tmax)
        c.set_source(g)

    for what in ("thick", "time", "ridge", "beads"):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
        c = cairo.Context(surf)
        c.translate(size / 2, size / 2)
        c.scale(R, R)
        if what == "ridge":
            c.set_source_rgba(1, 1, 1, 1)
            c.set_line_cap(cairo.LINE_CAP_ROUND)
            for lv, x0, y0, x1, y1, a, b, t0, t1 in order:
                c.set_line_width(a * (0.22 if lv < 2 else 0.3))
                c.move_to(x0, y0)
                c.line_to(x1, y1)
                c.stroke()
            for f in (0.38, 0.7, 0.96):
                c.set_line_width(spec["w0"] * 0.18)
                _hexagon(c, rc * f)
                c.stroke()
        elif what == "beads":
            for x, y, r, t, v in spec["beads"]:
                g = cairo.RadialGradient(x, y, 0, x, y, r)
                g.add_color_stop_rgba(0, v, v, v, 1)
                g.add_color_stop_rgba(0.7, v * 0.7, v * 0.7, v * 0.7, 1)
                g.add_color_stop_rgba(1, 0, 0, 0, 0)
                c.set_source(g)
                c.arc(x, y, r, 0, TAU)
                c.fill()
        else:
            for lv, x0, y0, x1, y1, a, b, t0, t1 in order:
                if lv == 0:
                    continue
                if what == "time":
                    grad(c, x0, y0, x1, y1, t0, t1)
                else:
                    c.set_source_rgb(lvl_v[lv], lvl_v[lv], lvl_v[lv])
                _seg_path(c, x0, y0, x1, y1, a, b)
                c.fill()
                if what != "time":
                    c.arc(x1, y1, b / 2, 0, TAU)
                    c.fill()
            if what == "time":  # beads appear with their branch
                for x, y, r, t, v in spec["beads"]:
                    c.set_source_rgb(t / tmax, t / tmax, t / tmax)
                    c.arc(x, y, r * 0.8, 0, TAU)
                    c.fill()
            if what == "time":
                g = cairo.RadialGradient(0, 0, 0, 0, 0, rc)
                g.add_color_stop_rgb(0, 0, 0, 0)
                g.add_color_stop_rgb(1, rc / tmax, rc / tmax, rc / tmax)
                c.set_source(g)
            else:
                c.set_source_rgb(0.86, 0.86, 0.86)
            _hexagon(c, rc)
            c.fill()
            for lv, x0, y0, x1, y1, a, b, t0, t1 in order:
                if lv != 0:
                    continue
                if what == "time":
                    grad(c, x0, y0, x1, y1, t0, t1)
                else:
                    c.set_source_rgb(1, 1, 1)
                _seg_path(c, x0, y0, x1, y1, a, b)
                c.fill()
                if tip:
                    c.save()
                    c.translate(x1, y1)
                    _hexagon(c, tip, math.atan2(y1, x1))
                    c.restore()
                    if what == "time":
                        c.set_source_rgb(1, 1, 1)
                    c.fill()
        surf.flush()
        a = np.ndarray((size, size, 4), np.uint8, surf.get_data()).astype(np.float32) / 255.0
        if what == "ridge":
            out["ridge"] = a[..., 3]
        elif what == "beads":
            out["beads"] = a[..., 2]
            out["bead_cover"] = a[..., 3]
        elif what == "thick":
            out["cover"] = a[..., 3]
            out["thick"] = a[..., 2]
        else:
            out["time"] = np.where(a[..., 3] > 0.01, a[..., 2] / np.maximum(a[..., 3], 1e-3), 1.0)
    out["cover"] = np.maximum(out["cover"], out["bead_cover"])
    return out


class Design:
    """One crystal: (cover, nx, ny, nz), (facet x, facet y, thickness, growth time), tint -> GPU textures."""

    def __init__(self, rng, size=1024):
        spec = flake_spec(rng)
        r = _rasterise(spec, size)
        cover = r["cover"]
        px = size / 1024.0
        base = np.maximum(r["thick"], r["beads"] * 0.95)
        thick = gaussian_filter(base, 2.0 * px)
        h = gaussian_filter(base, 5.0 * px) * 0.8 + thick * 0.6 + gaussian_filter(r["ridge"], 0.9 * px) * 0.45 + gaussian_filter(r["beads"], 1.2 * px) * 0.7
        grain = gaussian_filter(rng.standard_normal((size, size)).astype(np.float32), 1.1 * px)
        grain /= grain.std() + 1e-6
        h = h + 0.07 * grain * cover
        k = 2.6 / px
        hy, hx = np.gradient(h)
        nx, ny = -hx * k, -hy * k
        inv = 1.0 / np.sqrt(nx * nx + ny * ny + 1.0)
        fx = gaussian_filter(rng.standard_normal((size, size)).astype(np.float32), 0.9 * px)
        fy = gaussian_filter(rng.standard_normal((size, size)).astype(np.float32), 0.9 * px)
        fs = 0.5 / (math.sqrt((fx.var() + fy.var()) / 2) + 1e-6)
        tint = gaussian_filter(rng.random((size, size)).astype(np.float32), 2.0 * px)
        tint = (tint - tint.min()) / (np.ptp(tint) + 1e-6)
        self.texA = np.stack([cover, nx * inv, ny * inv, inv], -1).astype("f2")
        self.texB = np.stack([fx * fs * cover, fy * fs * cover, thick * cover, r["time"]], -1).astype("f2")
        self.texC = tint.astype("f2")
        self.size = size
        self.gpu = None
        # star glint candidates: points on the crystal, each with its own facet normal
        ys, xs = np.nonzero(r["thick"] > 0.5)
        pick = rng.choice(len(xs), size=min(80, len(xs)), replace=False)
        self.glint_xy = np.stack([(xs[pick] + 0.5) / size - 0.5, (ys[pick] + 0.5) / size - 0.5], -1)
        g = rng.normal(0, 0.5, (len(pick), 2))
        gn = np.concatenate([g, np.ones((len(pick), 1))], -1)
        self.glint_n = gn / np.linalg.norm(gn, axis=1, keepdims=True)
        self.glint_time = r["time"][ys[pick], xs[pick]]

    def textures(self, g):
        if self.gpu is None:
            ts = []
            for arr, comp in ((self.texA, 4), (self.texB, 4), (self.texC, 1)):
                t = g.texture((self.size, self.size), comp, np.ascontiguousarray(arr).tobytes(), dtype="f2")
                t.build_mipmaps()
                t.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
                t.anisotropy = 8.0
                t.repeat_x = t.repeat_y = False
                ts.append(t)
            self.gpu = ts
            self.texA = self.texB = self.texC = None  # free the CPU copies
        return self.gpu


def _rot(phi, a, b):
    cz, sz = math.cos(phi), math.sin(phi)
    cx, sx = math.cos(a), math.sin(a)
    cy, sy = math.cos(b), math.sin(b)
    Rz = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    Rx = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Ry = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    return Rz @ Rx @ Ry


def _unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


LIGHT = _unit([-0.42, -0.58, 0.7])
LIGHT2 = _unit([0.55, 0.35, 0.76])  # softer fill light from the lower right
VIEW = np.array([0.0, 0.0, 1.0])

# ------------------------------------------------------------------------------------------------
# GPU programs
# ------------------------------------------------------------------------------------------------

VS_QUAD = """
#version 330
in vec2 c;
uniform vec2 pos; uniform mat2 M; uniform vec2 origin; uniform float k; uniform vec2 tsize;
out vec2 uv;
void main() {
    vec2 p = (pos + M * c - origin) * k;
    uv = c + 0.5;
    gl_Position = vec4(p / tsize * 2.0 - 1.0, 0.0, 1.0);
}
"""

FS_FLAKE = """
#version 330
in vec2 uv; out vec4 o;
uniform sampler2D tA; uniform sampler2D tB; uniform sampler2D tC;
uniform vec3 V; uniform vec3 H1; uniform vec3 H2;
uniform float sparkle; uniform float grow; uniform float dim; uniform float gexp;
const vec3 ICE = vec3(0.62, 0.77, 1.0);
const vec3 WHITE = vec3(0.93, 0.96, 1.0);
const vec3 COOL = vec3(0.78, 0.9, 1.0);
const vec3 WARM = vec3(1.0, 0.94, 0.86);
void main() {
    vec4 A = texture(tA, uv);
    float cover = A.r;
    if (cover < 0.003) discard;
    vec4 B = texture(tB, uv);
    float tint = texture(tC, uv).r;
    float inv = 1.0 / max(cover, 0.05);
    vec3 n = normalize(A.gba);
    float ndv = abs(dot(n, V));
    float edge = pow(clamp(1.0 - ndv, 0.0, 1.0), 1.25);
    float thick = B.b * inv;
    vec3 col = (0.06 + 1.45 * edge + 0.34 * thick) * mix(ICE, WHITE, clamp(0.2 + edge * 1.3, 0.0, 0.8));
    vec3 g = normalize(vec3(n.xy + B.rg * inv, n.z));
    vec3 Hs[2] = vec3[2](H1, H2);
    float gains[2] = float[2](1.0, 0.45);
    for (int i = 0; i < 2; i++) {
        float sheen = pow(max(dot(n, Hs[i]), 0.0), 22.0);
        float glit = pow(max(dot(g, Hs[i]), 0.0), gexp);
        col += gains[i] * 0.6 * sheen * WHITE + gains[i] * sparkle * 3.4 * glit * mix(COOL, WARM, tint);
    }
    float a = cover;
    vec3 extra = vec3(0.0);
    if (grow > -0.5) {
        float t = B.a;
        a *= clamp((grow - t) / 0.018, 0.0, 1.0);
        float d = (grow - t) / 0.03;
        extra = (grow < 1.05 ? 1.0 : 0.0) * exp(-d * d) * cover * 1.5 * vec3(0.6, 0.85, 1.0);
    }
    o = vec4((col * a + extra) * dim, a * dim);
}
"""

FS_COPY = """
#version 330
in vec2 uv; out vec4 o; uniform sampler2D src; uniform float gain;
void main() { o = texture(src, uv) * gain; }
"""

FS_BLUR = """
#version 330
in vec2 uv; out vec4 o; uniform sampler2D src; uniform vec2 dir; uniform float sigma;
void main() {
    int r = min(int(ceil(sigma * 3.0)), 48);
    vec4 s = vec4(0.0); float w = 0.0;
    for (int i = -r; i <= r; i++) {
        float g = exp(-0.5 * float(i * i) / (sigma * sigma));
        s += texture(src, uv + dir * float(i)) * g; w += g;
    }
    o = s / w;
}
"""

FS_BRIGHT = """
#version 330
in vec2 uv; out vec4 o; uniform sampler2D src; uniform vec2 px; uniform float thr;
void main() {
    vec3 c = 0.25 * (texture(src, uv + px * vec2(-1, -1)).rgb + texture(src, uv + px * vec2(1, -1)).rgb
                   + texture(src, uv + px * vec2(-1, 1)).rgb + texture(src, uv + px * vec2(1, 1)).rgb);
    o = vec4(max(c - thr, 0.0), 1.0);
}
"""

FS_FINAL = """
#version 330
in vec2 uv; out vec4 o;
uniform sampler2D frame; uniform sampler2D g1; uniform sampler2D g2;
vec3 shoulder(vec3 c) { return mix(c, 0.8 + 0.2 * (1.0 - exp(-(c - 0.8) / 0.2)), step(0.8, c)); }
void main() {
    vec3 c = texture(frame, uv).rgb + 0.5 * texture(g1, uv).rgb + 0.6 * texture(g2, uv).rgb;
    c = clamp(shoulder(c), 0.0, 1.0);
    o = vec4(c.b, c.g, c.r, 1.0);  // BGRA for cairo
}
"""

VS_INST = """
#version 330
in vec2 c; in vec4 inst; in vec3 icol;
uniform vec2 tsize;
out vec2 q; out vec3 col; out float al;
void main() {
    vec2 p = inst.xy + c * inst.z * 2.0;
    q = c * 2.0; col = icol; al = inst.w;
    gl_Position = vec4(p / tsize * 2.0 - 1.0, 0.0, 1.0);
}
"""

FS_INST = """
#version 330
in vec2 q; in vec3 col; in float al; out vec4 o;
uniform int kind;
void main() {
    float r = length(q);
    float v;
    if (kind == 0) {          // bokeh disc: soft edge, slightly brighter towards the rim
        float body = smoothstep(1.0, 0.86, r);
        v = (0.5 + 0.22 * r * r) * body + 0.08 * exp(-pow((r - 0.88) / 0.08, 2.0)) * body;
    } else if (kind == 1) {   // ice dust
        v = exp(-r * r * 5.0);
    } else {                  // star glint: two long rays, two short ones and a hot core
        float cs = cos(0.35), sn = sin(0.35);
        vec2 p = vec2(cs * q.x - sn * q.y, sn * q.x + cs * q.y);
        float ray = exp(-abs(p.y) * 70.0) * max(0.0, 1.0 - abs(p.x)) + exp(-abs(p.x) * 70.0) * max(0.0, 1.0 - abs(p.y));
        vec2 d = vec2(p.x + p.y, p.x - p.y) * 0.7071;
        ray += 0.4 * (exp(-abs(d.y) * 70.0) * max(0.0, 1.0 - 2.2 * abs(d.x)) + exp(-abs(d.x) * 70.0) * max(0.0, 1.0 - 2.2 * abs(d.y)));
        v = ray + 1.4 * exp(-r * r * 60.0);
    }
    if (v < 0.002) discard;
    o = vec4(col * al * v, 0.0);
}
"""


class GPU:
    def __init__(self, W, H):
        g = self.g = gl()
        self.W, self.H = W, H
        self.p_flake = g.program(vertex_shader=VS_QUAD, fragment_shader=FS_FLAKE)
        self.p_copy = g.program(vertex_shader=VS_QUAD, fragment_shader=FS_COPY)
        self.p_blur = g.program(vertex_shader=VS_QUAD, fragment_shader=FS_BLUR)
        self.p_bright = g.program(vertex_shader=VS_QUAD, fragment_shader=FS_BRIGHT)
        self.p_final = g.program(vertex_shader=VS_QUAD, fragment_shader=FS_FINAL)
        self.p_inst = g.program(vertex_shader=VS_INST, fragment_shader=FS_INST)
        quad = np.array([[-0.5, -0.5], [0.5, -0.5], [-0.5, 0.5], [0.5, 0.5]], "f4")
        self.vbo = g.buffer(quad.tobytes())
        self.vaos = {p: g.vertex_array(p, [(self.vbo, "2f", "c")]) for p in (self.p_flake, self.p_copy, self.p_blur, self.p_bright, self.p_final)}
        self.inst_buf = g.buffer(reserve=4096 * 7 * 4, dynamic=True)
        self.vao_inst = g.vertex_array(self.p_inst, [(self.vbo, "2f", "c"), (self.inst_buf, "4f 3f/i", "inst", "icol")])
        self.frame_t = g.texture((W, H), 4, dtype="f2")
        self.frame_t.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.frame = g.framebuffer([self.frame_t])
        self.out = g.framebuffer([g.renderbuffer((W, H), 4)])
        q = 4
        self.qs = (max(1, W // q), max(1, H // q))
        self.glow = [self._tex(self.qs) for _ in range(3)]
        self.pool = {}
        self.bg = None

    def _tex(self, size):
        t = self.g.texture(size, 4, dtype="f2")
        t.filter = (moderngl.LINEAR, moderngl.LINEAR)
        t.repeat_x = t.repeat_y = False
        return t, self.g.framebuffer([t])

    def temp(self, n):
        if n not in self.pool:
            self.pool[n] = (self._tex((n, n)), self._tex((n, n)))
        return self.pool[n]

    def quad(self, prog, fbo, tsize, pos, M, origin=(0, 0), k=1.0):
        fbo.use()
        prog["pos"].value = tuple(map(float, pos))
        prog["M"].value = (float(M[0][0]), float(M[1][0]), float(M[0][1]), float(M[1][1]))
        prog["origin"].value = tuple(map(float, origin))
        prog["k"].value = float(k)
        prog["tsize"].value = tuple(map(float, tsize))
        self.vaos[prog].render(moderngl.TRIANGLE_STRIP)

    def full(self, prog, fbo, size):
        self.quad(prog, fbo, size, (size[0] / 2, size[1] / 2), ((size[0], 0), (0, size[1])))

    def blur(self, a, b, size, sigma):
        """a -> (horizontal) b -> (vertical) a"""
        g = self.g
        g.disable(moderngl.BLEND)
        p = self.p_blur
        p["sigma"].value = float(sigma)
        a[0].use(0)
        p["src"].value = 0
        p["dir"].value = (1.0 / size[0], 0.0)
        self.full(p, b[1], size)
        b[0].use(0)
        p["dir"].value = (0.0, 1.0 / size[1])
        self.full(p, a[1], size)

    def instances(self, kind, rows):
        if not len(rows):
            return
        g = self.g
        data = np.ascontiguousarray(np.asarray(rows, "f4")[:4096])
        self.inst_buf.write(data.tobytes())
        self.frame.use()
        g.enable(moderngl.BLEND)
        g.blend_func = moderngl.ONE, moderngl.ONE
        self.p_inst["tsize"].value = (float(self.W), float(self.H))
        self.p_inst["kind"].value = kind
        self.vao_inst.render(moderngl.TRIANGLE_STRIP, instances=len(data))


class Flake:
    def __init__(self, d, x, y, vx, vy, design, rng, born=-1e9, grow_s=0.0, hero=False):
        self.d, self.x, self.y, self.vx, self.vy = d, x, y, vx, vy
        self.design = design
        self.phi = rng.uniform(0, TAU)
        self.spin = rng.uniform(0.04, 0.12) * (1 if rng.random() < 0.5 else -1)
        self.w1, self.w2 = rng.uniform(0.18, 0.4), rng.uniform(0.14, 0.33)
        self.p1, self.p2 = rng.uniform(0, TAU), rng.uniform(0, TAU)
        self.a1, self.a2 = rng.uniform(0.25, 0.5), rng.uniform(0.2, 0.42)
        self.born, self.grow_s, self.hero = born, grow_s, hero
        self.recede = 0.0
        self.alive = True
        self.last_glint = -9.0

    def size(self, D0):
        return D0 / self.d

    def orient(self, t):
        return _rot(self.phi + self.spin * t, self.a1 * math.sin(self.w1 * t + self.p1), self.a2 * math.sin(self.w2 * t + self.p2))


def _background(W, H, rng):
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    cx, cy = W * 0.55, H * 0.45
    d = np.hypot((x - cx) / W, (y - cy) / H)
    top = np.array([0.01, 0.018, 0.05], np.float32)
    mid = np.array([0.035, 0.065, 0.155], np.float32)
    t = np.clip(1.0 - d * 1.6, 0, 1)[..., None]
    img = top + (mid - top) * t ** 1.4
    small = np.zeros((H // 8, W // 8), np.float32)
    for _ in range(26):
        small[rng.integers(0, H // 8), rng.integers(0, W // 8)] += rng.uniform(0.4, 1.0)
    blob = np.array(Image.fromarray(gaussian_filter(small, 7) * 9).resize((W, H), Image.BILINEAR))
    img = img + blob[..., None] * np.array([0.05, 0.09, 0.2], np.float32)
    vig = np.clip(1.15 - 0.55 * np.hypot((x - W / 2) / (W / 2), (y - H / 2) / (H / 2)) ** 2, 0.35, 1)[..., None]
    img = np.clip(img * vig, 0, 1)
    return np.concatenate([img, np.ones_like(img[..., :1])], -1).astype("f2")


class SnowMacro(Scene):
    title = "Macro Snowflakes"

    def setup(self):
        p = self.params
        self.n_bg = int(P(p, "flakes", 12, 4, 24, int))
        self.hero_every = P(p, "hero_every", 22, 12, 45)
        self.sparkle = P(p, "sparkle", 1.0, 0.3, 2.0)
        self.D0 = P(p, "hero_size", 1100, 600, 1500)
        rng = self.rng
        self.designs = [Design(rng) for _ in range(int(P(p, "designs", 7, 3, 12, int)))]
        self.di = 0
        self.flakes = [self._bg_flake(initial=True) for _ in range(self.n_bg)]
        self.next_hero = 0.0
        self.heroes = 0
        self.focus = 1.0
        self.bokeh = [self._bokeh(initial=True) for _ in range(int(P(p, "bokeh", 75, 0, 160, int)))]
        n = 240
        self.dust = np.column_stack([rng.uniform(0, DW, n), rng.uniform(0, DH, n), rng.uniform(0.6, 3.0, n), rng.uniform(0, TAU, n)])
        self.gpu = None
        self._last_glint_sound = -9.0

    # ---- spawning
    def _design(self):
        self.di = (self.di + 1) % len(self.designs)
        return self.designs[self.di]

    def _bg_flake(self, initial=False):
        rng = self.rng
        near = (not initial) and rng.random() < 0.22
        d = rng.uniform(0.42, 0.68) if near else rng.uniform(1.6, 4.5)
        s = self.D0 / d
        vy = rng.uniform(16, 34) / d * (1.8 if near else 1)
        vx = rng.uniform(-12, 18) / d
        if initial:
            x, y = rng.uniform(0, DW), rng.uniform(-s * 0.2, DH)
        else:
            x, y = rng.uniform(-s * 0.3, DW + s * 0.3), -s * 0.55
        return Flake(d, x, y, vx, vy, self._design(), rng)

    def _hero(self, t):
        rng = self.rng
        grow = self.heroes % 2 == 0
        d = rng.uniform(0.95, 1.1)
        if grow:
            x, y = rng.uniform(DW * 0.32, DW * 0.68), rng.uniform(DH * 0.36, DH * 0.58)
            vx, vy = rng.uniform(-12, 12), rng.uniform(4, 12)
        else:
            s = self.D0 / d
            side = rng.choice([-1, 1])
            x = DW / 2 - side * (DW / 2 + s * 0.3)
            y = rng.uniform(DH * 0.3, DH * 0.55)
            vx, vy = side * rng.uniform(150, 175), rng.uniform(3, 10)
        self.heroes += 1
        return Flake(d, x, y, vx, vy, self._design(), rng, born=t, grow_s=rng.uniform(10, 14) if grow else 0.0, hero=True)

    def _bokeh(self, initial=False):
        rng = self.rng
        r = rng.uniform(6, 22) if rng.random() < 0.45 else rng.uniform(18, 64)
        col = [(0.72, 0.84, 1.0), (0.5, 0.68, 1.0), (1.0, 0.92, 0.82), (0.88, 0.94, 1.0)][rng.integers(0, 4)]
        return [rng.uniform(0, DW), rng.uniform(0, DH) if initial else -r, r, rng.uniform(5, 20), rng.uniform(-8, 8), rng.uniform(0.06, 0.3) * (1.6 if r < 22 else 1.0), col, rng.uniform(0, TAU), rng.uniform(0.2, 0.7)]

    # ---- simulation
    def step(self, t, dt):
        if t >= self.next_hero and t < self.dur - 12:
            for f in self.flakes:
                if f.hero and f.recede == 0.0:
                    f.recede = t
            h = self._hero(t)
            self.flakes.append(h)
            self.next_hero = t + self.hero_every
            self.sound(t, "bell", 0, 0.3, h.x)
        for f in self.flakes:
            f.x += f.vx * dt
            f.y += f.vy * dt
            if f.hero and not f.grow_s and not f.recede:
                cruise = math.copysign(22.0, f.vx)
                f.vx += (cruise - f.vx) * min(1.0, dt / 4.5)
            if f.recede:
                f.d += dt * 0.05 * min(1.0, (t - f.recede) / 4)
                f.vx *= 1 - 0.02 * dt
            s = f.size(self.D0)
            if f.y - s * 0.6 > DH or f.x + s * 0.7 < -40 or f.x - s * 0.7 > DW + 40 or (f.recede and f.d > 4.2):
                if not (f.hero and t - f.born < 4):
                    f.alive = False
            if f.grow_s and 0 < t - f.born < f.grow_s:  # a glass note for every new ring of branches
                k0 = int((t - dt - f.born) / f.grow_s * 10)
                k1 = int((t - f.born) / f.grow_s * 10)
                if k1 != k0:
                    self.sound(t, "glass", 2 + k1, 0.15, f.x)
        bg_alive = sum(1 for f in self.flakes if f.alive and not f.hero)
        self.flakes = [f for f in self.flakes if f.alive]
        for _ in range(self.n_bg - bg_alive):
            self.flakes.append(self._bg_flake())
        heroes = [f for f in self.flakes if f.hero and not f.recede]
        target = heroes[-1].d if heroes else 1.2
        self.focus += (target - self.focus) * min(1.0, dt * 0.9)
        for b in self.bokeh:
            b[1] += b[3] * dt
            b[0] += b[4] * dt
            if b[1] - b[2] > DH:
                b[:] = self._bokeh()
        dd = self.dust
        dd[:, 1] += dd[:, 2] * 9 * dt
        dd[:, 0] += np.sin(t * 0.5 + dd[:, 3]) * 6 * dt
        wrap = dd[:, 1] > DH + 10
        dd[wrap, 1] = -10
        dd[wrap, 0] = self.rng.uniform(0, DW, wrap.sum())

    # ---- drawing
    def _blur(self, d):
        """Gaussian sigma on screen (px) for a flake at distance d."""
        return 24.0 * abs(1.0 / d - 1.0 / self.focus) * (self.D0 / 1000.0)

    def draw(self, ctx, t):
        target = ctx.get_target()
        W, H = target.get_width(), target.get_height()
        if self.gpu is None or (self.gpu.W, self.gpu.H) != (W, H):
            self.gpu = GPU(W, H)
            bg = _background(W, H, np.random.default_rng(3))
            self.gpu.bg = self.gpu.g.texture((W, H), 4, np.ascontiguousarray(bg).tobytes(), dtype="f2")
        G = self.gpu
        g = G.g
        g.disable(moderngl.DEPTH_TEST)
        g.disable(moderngl.CULL_FACE)
        sx = W / DW  # design px -> target px
        # background
        g.disable(moderngl.BLEND)
        G.bg.use(0)
        G.p_copy["src"].value = 0
        G.p_copy["gain"].value = 1.0
        G.full(G.p_copy, G.frame, (W, H))
        # bokeh discs
        rows = []
        for bx, by, r, _vy, _vx, a, col, ph, tw in self.bokeh:
            al = a * (1 - tw * 0.5 + tw * 0.5 * math.sin(t * 0.7 + ph))
            rows.append((bx * sx, by * sx, r * sx, al, *col))
        G.instances(0, rows)
        # flakes, far to near
        stars = []
        for f in sorted(self.flakes, key=lambda f: -f.d):
            self._draw_flake(G, f, t, sx, stars)
        # ice dust + star glints
        dust = [(x * sx, y * sx, r * 2.4 * sx, 0.2 + 0.25 * (0.5 + 0.5 * math.sin(t * 2.0 + ph * 3)), 0.8, 0.9, 1.0) for x, y, r, ph in self.dust]
        G.instances(1, dust)
        G.instances(2, stars)
        # bloom + tone + read back
        g.disable(moderngl.BLEND)
        qs = G.qs
        G.frame_t.use(0)
        G.p_bright["src"].value = 0
        G.p_bright["px"].value = (1.0 / W, 1.0 / H)
        G.p_bright["thr"].value = 0.42
        G.full(G.p_bright, G.glow[0][1], qs)
        G.blur(G.glow[0], G.glow[2], qs, 2.5 * sx)
        G.glow[0][0].use(0)
        G.p_copy["gain"].value = 1.0
        G.full(G.p_copy, G.glow[1][1], qs)
        G.blur(G.glow[1], G.glow[2], qs, 11.0 * sx)
        G.frame_t.use(0)
        G.glow[0][0].use(1)
        G.glow[1][0].use(2)
        G.p_final["frame"].value = 0
        G.p_final["g1"].value = 1
        G.p_final["g2"].value = 2
        G.full(G.p_final, G.out, (W, H))
        data = bytearray(G.out.read(components=4, alignment=1))
        surf = cairo.ImageSurface.create_for_data(data, cairo.FORMAT_RGB24, W, H, W * 4)
        ctx.save()
        ctx.identity_matrix()
        ctx.set_source_surface(surf, 0, 0)
        ctx.set_operator(cairo.OPERATOR_SOURCE)
        ctx.paint()
        ctx.restore()
        surf.finish()

    def _draw_flake(self, G, f, t, sx, stars):
        g = G.g
        size = f.size(self.D0) * sx
        sigma = self._blur(f.d) * sx
        fade = 1.0
        if f.hero and not f.grow_s:
            fade = clamp01((t - f.born) / 2.5)
        if f.recede:
            fade *= clamp01(1.0 - (f.d - 2.8) / 1.3)
        if fade <= 0.01:
            return
        R = f.orient(t)
        Rt = R.T
        V = Rt @ VIEW
        H1 = _unit(Rt @ LIGHT + V)
        H2 = _unit(Rt @ LIGHT2 + V)
        unit = size / 0.94  # the texture square on screen (arms reach 0.47 of it)
        M = R[:2, :2] * unit
        grow = -1.0
        if f.grow_s:
            u = (t - f.born) / f.grow_s
            if u < 1.08:
                grow = 1.03 * (1 - (1 - clamp01(u)) ** 1.6) - 0.01
            else:
                grow = 2.0
        sharp = clamp01(1.0 - sigma / (7.0 * sx))
        dim = 0.95 / (1.0 + 0.05 * sigma / sx) * fade * (1.0 if f.d < 1.6 else 0.72 + 0.28 * 1.6 / f.d)
        tA, tB, tC = f.design.textures(g)
        p = G.p_flake
        tA.use(0)
        tB.use(1)
        tC.use(2)
        p["tA"].value, p["tB"].value, p["tC"].value = 0, 1, 2
        p["V"].value = tuple(map(float, V))
        p["H1"].value = tuple(map(float, H1))
        p["H2"].value = tuple(map(float, H2))
        p["sparkle"].value = float(self.sparkle * (0.3 + 0.7 * sharp))
        p["grow"].value = float(grow if grow < 1.9 else -1.0)
        p["dim"].value = float(dim)
        p["gexp"].value = 55.0
        g.enable(moderngl.BLEND)
        g.blend_func = moderngl.ONE, moderngl.ONE
        if sigma < 0.9:
            G.quad(p, G.frame, (G.W, G.H), (f.x * sx, f.y * sx), M)
        else:
            # render small, blur there, then lay it into the frame
            B = size + 6.5 * sigma
            n = int(min(1024, max(64, B / max(1.0, sigma / 2.2))) // 32 * 32)
            k = n / B
            a, b = G.temp(n)
            a[1].clear(0.0, 0.0, 0.0, 0.0)
            ox, oy = f.x * sx - B / 2, f.y * sx - B / 2
            G.quad(p, a[1], (n, n), (f.x * sx, f.y * sx), M, (ox, oy), k)
            G.blur(a, b, (n, n), max(0.6, sigma * k))
            g.enable(moderngl.BLEND)
            g.blend_func = moderngl.ONE, moderngl.ONE
            a[0].use(0)
            G.p_copy["src"].value = 0
            G.p_copy["gain"].value = 1.0
            G.quad(G.p_copy, G.frame, (G.W, G.H), (f.x * sx, f.y * sx), ((B, 0), (0, B)))
        # star glints on sharp flakes
        if sharp > 0.4 and size > 260 * sx:
            des = f.design
            inten = np.clip(des.glint_n @ H1, 0, 1) ** 260
            if 0 <= grow < 1.9:
                inten = inten * (des.glint_time < grow)
            for k_ in np.nonzero(inten > 0.08)[0]:
                gx, gy = M @ des.glint_xy[k_]
                gx += f.x * sx
                gy += f.y * sx
                a_ = float(inten[k_]) * sharp * fade
                stars.append((gx, gy, size * 0.06 * (0.5 + a_), a_, 0.92, 0.96, 1.0))
                if a_ > 0.55 and f.hero and t - f.last_glint > 1.6 and t - self._last_glint_sound > 0.9:
                    f.last_glint = t
                    self._last_glint_sound = t
                    self.sound(t, "glass", 9 + int(self.rng.integers(0, 5)), 0.06, gx / sx)

    def hud(self):
        return None


SCENES = {"snow_macro": SnowMacro}
