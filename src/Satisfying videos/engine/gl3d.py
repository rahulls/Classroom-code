"""A small GPU renderer (OpenGL 3.3 through moderngl) for the polished 3D scenes.

Physically based shading (metals reflect a soft studio or a sky), soft shadows from a shadow map,
8x anti-aliasing, filmic tone mapping. A scene queues meshes with `add()` and calls `draw(ctx)`:
the frame is rendered at the output resolution and painted into the cairo canvas, so 2D overlays
(sparks, glints, labels) still go on top. `to2d()` maps 3D points to the 1920x1080 design space.
"""
import math

import cairo
import moderngl
import numpy as np

from common import DH, DW

_GL = None
_PROGS = {}
_TARGETS = {}


def gl():
    global _GL
    if _GL is None:
        _GL = moderngl.create_standalone_context(require=330)
    return _GL


def lin(c):
    """sRGB 0..1 -> linear light."""
    return tuple(float(max(0.0, x)) ** 2.2 for x in c)


# ------------------------------------------------------------------------------ matrices

def perspective(fov, aspect, near, far):
    f = 1.0 / math.tan(math.radians(fov) / 2)
    m = np.zeros((4, 4))
    m[0, 0], m[1, 1] = f / aspect, f
    m[2, 2], m[2, 3] = (far + near) / (near - far), 2 * far * near / (near - far)
    m[3, 2] = -1.0
    return m


def ortho(r, near, far):
    m = np.eye(4)
    m[0, 0] = m[1, 1] = 1.0 / r
    m[2, 2], m[2, 3] = -2.0 / (far - near), -(far + near) / (far - near)
    return m


def look_at(eye, target, up=(0, 1, 0)):
    eye, target = np.asarray(eye, float), np.asarray(target, float)
    f = target - eye
    f /= np.linalg.norm(f)
    up = np.asarray(up, float)
    if abs(np.dot(f, up)) > 0.999:
        up = np.array([0.0, 0.0, 1.0])
    s = np.cross(f, up)
    s /= np.linalg.norm(s)
    u = np.cross(s, f)
    m = np.eye(4)
    m[0, :3], m[1, :3], m[2, :3] = s, u, -f
    m[:3, 3] = -m[:3, :3] @ eye
    return m


def T(x=0.0, y=0.0, z=0.0):
    m = np.eye(4)
    m[:3, 3] = (x, y, z)
    return m


def S(x=1.0, y=None, z=None):
    return np.diag([x, x if y is None else y, x if z is None else z, 1.0])


def Rx(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[1, 0, 0, 0], [0, c, -s, 0], [0, s, c, 0], [0, 0, 0, 1.0]])


def Ry(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, 0, s, 0], [0, 1, 0, 0], [-s, 0, c, 0], [0, 0, 0, 1.0]])


def Rz(a):
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, -s, 0, 0], [s, c, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1.0]])


def Raxis(axis, a):
    x, y, z = np.asarray(axis, float) / (np.linalg.norm(axis) or 1.0)
    c, s, C = math.cos(a), math.sin(a), 1 - math.cos(a)
    m = np.eye(4)
    m[:3, :3] = [[c + x * x * C, x * y * C - z * s, x * z * C + y * s],
                 [y * x * C + z * s, c + y * y * C, y * z * C - x * s],
                 [z * x * C - y * s, z * y * C + x * s, c + z * z * C]]
    return m


def align_y(d):
    """A rotation that turns +y into direction d."""
    d = np.asarray(d, float)
    d = d / np.linalg.norm(d)
    axis = np.cross([0.0, 1.0, 0.0], d)
    n = np.linalg.norm(axis)
    if n < 1e-9:
        return np.eye(4) if d[1] > 0 else Rx(math.pi)
    return Raxis(axis / n, math.acos(max(-1.0, min(1.0, d[1]))))


def chain(*ms):
    out = np.eye(4)
    for m in ms:
        out = out @ m
    return out


# ------------------------------------------------------------------------------ geometry
# A geometry is (pos (N,3), nrm (N,3), uv (N,2)): a plain triangle list.

def _grid_tris(P, N, UV):
    a, b = P.shape[:2]
    i, j = np.meshgrid(np.arange(a - 1), np.arange(b - 1), indexing="ij")
    i, j = i.ravel(), j.ravel()
    idx = np.stack([i * b + j, (i + 1) * b + j, (i + 1) * b + j + 1, i * b + j, (i + 1) * b + j + 1, i * b + j + 1], 1).ravel()
    return P.reshape(-1, 3)[idx], N.reshape(-1, 3)[idx], UV.reshape(-1, 2)[idx]


def merge(geos):
    geos = [g for g in geos if g is not None and len(g[0])]
    return tuple(np.concatenate([g[k] for g in geos]) for k in range(3))


def transform(geo, M):
    p, n, uv = geo
    p2 = p @ M[:3, :3].T + M[:3, 3]
    nm = np.linalg.inv(M[:3, :3]).T
    n2 = n @ nm.T
    n2 /= np.maximum(np.linalg.norm(n2, axis=1, keepdims=True), 1e-12)
    return p2, n2, uv


def flat_normals(geo):
    p, _, uv = geo
    t = p.reshape(-1, 3, 3)
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    return p, np.repeat(n, 3, axis=0), uv


def orient_out(geo, centre=(0, 0, 0)):
    """Flips normals that point towards the centre (for flat-shaded convex solids)."""
    p, n, uv = geo
    flip = np.einsum("ij,ij->i", n, p - np.asarray(centre)) < 0
    n = n.copy()
    n[flip] *= -1
    return p, n, uv


def geo_box(sx, sy, sz, r=0.0, seg=5):
    """A box centred on the origin; r > 0 rounds the edges."""
    h = np.array([sx, sy, sz], float) / 2
    r = min(r, float(h.min()) * 0.98)
    inner = h - r

    def vals(k):
        if r <= 0:
            return np.array([-h[k], h[k]])
        a = np.linspace(0, math.pi / 2, seg)
        return np.concatenate([-inner[k] - r * np.sin(a[::-1]), inner[k] + r * np.sin(a)])

    parts = []
    for ax in range(3):
        ua, va = [k for k in range(3) if k != ax]
        for sgn in (-1, 1):
            U, V = np.meshgrid(vals(ua), vals(va), indexing="ij")
            P = np.zeros(U.shape + (3,))
            P[..., ua], P[..., va], P[..., ax] = U, V, sgn * h[ax]
            if r > 0:
                C = np.clip(P, -inner, inner)
                D = P - C
                Nn = D / np.maximum(np.linalg.norm(D, axis=-1, keepdims=True), 1e-12)
                P = C + Nn * r
            else:
                Nn = np.zeros_like(P)
                Nn[..., ax] = sgn
            UV = np.stack([(U + h[ua]) / (2 * h[ua]), (V + h[va]) / (2 * h[va])], -1)
            parts.append(_grid_tris(P, Nn, UV))
    return merge(parts)


def geo_lathe(rs, ys, seg=64, uvx=None, uvy=None, a0=0.0, flat=False):
    """Revolves the profile (r, y) around the y axis. uv = (uvx or y, uvy or profile position)."""
    rs, ys = np.asarray(rs, float), np.asarray(ys, float)
    th = a0 + np.linspace(0, 2 * math.pi, seg + 1)
    dr, dy = np.gradient(rs), np.gradient(ys)
    nr, ny = dy, -dr
    ln = np.maximum(np.hypot(nr, ny), 1e-12)
    nr, ny = nr / ln, ny / ln
    C, Sn = np.cos(th)[None, :], np.sin(th)[None, :]
    P = np.stack([rs[:, None] * C, np.repeat(ys[:, None], len(th), 1), rs[:, None] * Sn], -1)
    N = np.stack([nr[:, None] * C, np.repeat(ny[:, None], len(th), 1), nr[:, None] * Sn], -1)
    ux = ys if uvx is None else np.asarray(uvx, float)
    uy = np.linspace(0, 1, len(rs)) if uvy is None else np.asarray(uvy, float)
    UV = np.stack([np.repeat(ux[:, None], len(th), 1), np.repeat(uy[:, None], len(th), 1)], -1)
    g = _grid_tris(P, N, UV)
    return orient_out(flat_normals(g)) if flat else g


def geo_disc(r0, r1, y, up=True, seg=64, a0=0.0):
    th = a0 + np.linspace(0, 2 * math.pi, seg + 1)
    rr = np.array([r0, r1], float)
    P = np.stack([rr[:, None] * np.cos(th)[None], np.full((2, len(th)), y), rr[:, None] * np.sin(th)[None]], -1)
    N = np.zeros_like(P)
    N[..., 1] = 1.0 if up else -1.0
    UV = np.stack([P[..., 0], P[..., 2]], -1)
    return _grid_tris(P, N, UV)


def geo_cylinder(r, h, seg=64, caps=True, a0=0.0):
    side = geo_lathe([r, r], [-h / 2, h / 2], seg, a0=a0)
    side = (side[0], side[1] * np.array([1, 0, 1]) / np.maximum(np.linalg.norm(side[1] * np.array([1, 0, 1]), axis=1, keepdims=True), 1e-9), side[2])
    if not caps:
        return side
    return merge([side, geo_disc(0, r, h / 2, True, seg, a0), geo_disc(0, r, -h / 2, False, seg, a0)])


def geo_tube(ro, ri, h, seg=64, a0=0.0):
    """A hollow pipe along y (outer wall, inner wall, two rings)."""
    outer = geo_cylinder(ro, h, seg, caps=False, a0=a0)
    p, n, uv = geo_cylinder(ri, h, seg, caps=False, a0=a0)
    return merge([outer, (p, -n, uv), geo_disc(ri, ro, h / 2, True, seg, a0), geo_disc(ri, ro, -h / 2, False, seg, a0)])


def geo_sphere(r, seg=48):
    phi = np.linspace(0, math.pi, seg // 2 + 1)
    return geo_lathe(r * np.sin(phi), -r * np.cos(phi), seg)


def geo_plane(sx, sz, y=0.0):
    P = np.array([[[-sx / 2, y, -sz / 2], [-sx / 2, y, sz / 2]], [[sx / 2, y, -sz / 2], [sx / 2, y, sz / 2]]])
    N = np.zeros_like(P)
    N[..., 1] = 1
    return _grid_tris(P, N, P[..., [0, 2]])


def geo_extrude(poly, depth):
    """A flat polygon (star-shaped around its centre, in x/y) extruded along z."""
    poly = np.asarray(poly, float)
    c = poly.mean(0)
    n = len(poly)
    nxt = np.roll(poly, -1, 0)
    tris = []
    for z, sgn in ((depth / 2, 1), (-depth / 2, -1)):
        a = np.column_stack([np.repeat(c[None], n, 0), np.full(n, z)])
        b = np.column_stack([poly, np.full(n, z)])
        d = np.column_stack([nxt, np.full(n, z)])
        t = np.stack([a, b, d], 1).reshape(-1, 3)
        nn = np.zeros_like(t)
        nn[:, 2] = sgn
        tris.append((t, nn, t[:, :2]))
    z0, z1 = -depth / 2, depth / 2
    q = np.stack([np.column_stack([poly, np.full(n, z0)]), np.column_stack([nxt, np.full(n, z0)]), np.column_stack([nxt, np.full(n, z1)]),
                  np.column_stack([poly, np.full(n, z0)]), np.column_stack([nxt, np.full(n, z1)]), np.column_stack([poly, np.full(n, z1)])], 1).reshape(-1, 3)
    side = orient_out(flat_normals((q, q, q[:, :2])), (c[0], c[1], 0))
    return merge(tris + [side])


def geo_hull(top, bottom, ytop, ybot):
    """A solid between two convex polygons (x/z) at two heights: ingots, frustums. Flat shaded."""
    top, bottom = np.asarray(top, float), np.asarray(bottom, float)
    n = len(top)
    T3 = np.column_stack([top[:, 0], np.full(n, ytop), top[:, 1]])
    B3 = np.column_stack([bottom[:, 0], np.full(n, ybot), bottom[:, 1]])
    tris = []
    for i in range(1, n - 1):
        tris += [T3[0], T3[i], T3[i + 1], B3[0], B3[i + 1], B3[i]]
    for i in range(n):
        j = (i + 1) % n
        tris += [B3[i], B3[j], T3[j], B3[i], T3[j], T3[i]]
    p = np.array(tris)
    g = orient_out(flat_normals((p, p, p[:, [0, 2]])), (0, (ytop + ybot) / 2, 0))
    return g


# ------------------------------------------------------------------------------ meshes

class Mesh:
    def __init__(self, geo, idx=None):
        self.vbo = self.ibo = None
        self.vaos = {}
        self.set(geo, idx)

    def set(self, geo, idx=None):
        p, n, uv = geo
        data = np.hstack([np.asarray(p, "f4"), np.asarray(n, "f4"), np.asarray(uv, "f4")]).astype("f4").tobytes()
        ctx = gl()
        if self.vbo is not None and self.vbo.size == len(data):
            self.vbo.write(data)
        else:
            if self.vbo is not None:
                self.vbo.release()
            self.vbo = ctx.buffer(data, dynamic=True)
            self.vaos = {}
        if idx is not None:
            ib = np.asarray(idx, "u4").tobytes()
            if self.ibo is None or self.ibo.size != len(ib):
                self.ibo = ctx.buffer(ib)
                self.vaos = {}
            else:
                self.ibo.write(ib)
            self.count = len(idx)
        else:
            self.count = len(p)

    def vao(self, prog, depth_only=False):
        k = (id(prog), depth_only)
        if k not in self.vaos:
            fmt = ("3f 20x", "in_pos") if depth_only else ("3f 3f 2f", "in_pos", "in_nrm", "in_uv")
            self.vaos[k] = gl().vertex_array(prog, [(self.vbo, *fmt)], index_buffer=self.ibo, index_element_size=4)
        return self.vaos[k]


def mesh(geo, idx=None):
    return Mesh(geo, idx)


# ------------------------------------------------------------------------------ shaders

_ENV = """
uniform vec3 sky_top; uniform vec3 sky_hor; uniform vec3 env_gnd;
uniform float box_k; uniform vec3 Ldir; uniform vec3 sun_col; uniform float sun_k;
float softbox(vec3 d, vec3 c, vec2 sz, float s) {
  vec3 up = abs(c.y) > 0.95 ? vec3(1.0, 0.0, 0.0) : vec3(0.0, 1.0, 0.0);
  vec3 Tt = normalize(cross(up, c)); vec3 Bb = cross(c, Tt);
  float f = dot(d, c); if (f <= 0.05) return 0.0;
  vec2 p = abs(vec2(dot(d, Tt), dot(d, Bb)) / f);
  vec2 q = 1.0 - smoothstep(sz - s, sz + s, p);
  return q.x * q.y;
}
vec3 env(vec3 d, float r) {
  d = normalize(d);
  vec3 c = mix(env_gnd, sky_hor, smoothstep(-0.2 - r * 0.4, 0.03 + r * 0.25, d.y));
  c = mix(c, sky_top, smoothstep(0.06, 0.9, d.y));
  float s = 0.025 + r * 0.7; float e = 1.0 / (1.0 + r * 4.0);
  c += box_k * e * (softbox(d, normalize(vec3(-0.55, 0.78, 0.42)), vec2(0.6, 0.3), s) * 1.0
                  + softbox(d, normalize(vec3(0.8, 0.32, 0.38)), vec2(0.16, 0.6), s) * 0.75
                  + softbox(d, normalize(vec3(0.05, 0.4, -0.95)), vec2(1.1, 0.1), s) * 0.55
                  + softbox(d, normalize(vec3(-0.2, 0.42, 1.0)), vec2(0.95, 0.38), s) * 0.5);
  float cs = max(dot(d, normalize(-Ldir)), 0.0);
  c += sun_col * sun_k * (pow(cs, mix(3000.0, 10.0, r)) * mix(30.0, 0.6, r) + pow(cs, 16.0) * 0.06);
  return c;
}
vec3 aces(vec3 x) { return clamp(x * (2.51 * x + 0.03) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0); }
"""

_VS = """
#version 330
uniform mat4 M; uniform mat3 Nm; uniform mat4 VP; uniform mat4 LVP;
in vec3 in_pos; in vec3 in_nrm; in vec2 in_uv;
out vec3 w_pos; out vec3 w_nrm; out vec2 v_uv; out vec4 l_pos; out vec3 o_pos;
void main() {
  vec4 wp = M * vec4(in_pos, 1.0);
  w_pos = wp.xyz; w_nrm = Nm * in_nrm; v_uv = in_uv; o_pos = in_pos; l_pos = LVP * wp;
  gl_Position = VP * wp;
}
"""

_FS = """
#version 330
uniform vec3 cam; uniform vec3 Lcol;
uniform vec3 base; uniform float metal; uniform float rough; uniform vec3 emit; uniform float alpha;
uniform int pattern; uniform vec4 pp; uniform vec4 pq; uniform vec3 cols[8]; uniform int ncols; uniform int twosided;
uniform sampler2D shadow_map; uniform float use_shadow; uniform float shadow_soft; uniform float shadow_off; uniform mat4 LVP;
uniform vec3 fog_col; uniform float fog_k; uniform float exposure; uniform float floor_y; uniform float ao_k;
in vec3 w_pos; in vec3 w_nrm; in vec2 v_uv; in vec4 l_pos; in vec3 o_pos;
out vec4 frag;
""" + _ENV + """
vec3 lin(vec3 c) { return pow(max(c, vec3(0.0)), vec3(2.2)); }
float hash1(float n) { return fract(sin(n) * 43758.5453); }
float hash3(vec3 p) { return fract(sin(dot(p, vec3(12.9898, 78.233, 37.719))) * 43758.5453); }
float vnoise(vec3 p) {
  vec3 i = floor(p); vec3 f = fract(p); f = f * f * (3.0 - 2.0 * f);
  float a = mix(mix(hash3(i), hash3(i + vec3(1, 0, 0)), f.x), mix(hash3(i + vec3(0, 1, 0)), hash3(i + vec3(1, 1, 0)), f.x), f.y);
  float b = mix(mix(hash3(i + vec3(0, 0, 1)), hash3(i + vec3(1, 0, 1)), f.x), mix(hash3(i + vec3(0, 1, 1)), hash3(i + vec3(1, 1, 1)), f.x), f.y);
  return mix(a, b, f.z);
}
vec3 irr(vec3 n) {
  vec3 c = mix(env_gnd, sky_top, n.y * 0.5 + 0.5) * 0.9 + sky_hor * 0.25;
  c += box_k * 0.22 * max(dot(n, normalize(vec3(-0.55, 0.78, 0.42))), 0.0);
  c += sun_col * sun_k * 0.08 * max(dot(n, normalize(-Ldir)), 0.0);
  return c;
}
float shadowF(vec3 N) {
  vec4 lp = LVP * vec4(w_pos + N * shadow_off, 1.0);
  vec3 p = lp.xyz / lp.w * 0.5 + 0.5;
  if (p.x < 0.0 || p.x > 1.0 || p.y < 0.0 || p.y > 1.0 || p.z > 1.0) return 1.0;
  float bias = 0.0006 + 0.0025 * (1.0 - abs(dot(N, normalize(-Ldir))));
  vec2 ts = shadow_soft / vec2(textureSize(shadow_map, 0));
  float s = 0.0;
  for (int i = -2; i <= 2; i++) for (int j = -2; j <= 2; j++)
    s += (p.z - bias > texture(shadow_map, p.xy + vec2(i, j) * ts).r) ? 0.0 : 1.0;
  return s / 25.0;
}
void main() {
  vec3 N = normalize(w_nrm); vec3 V = normalize(cam - w_pos);
  if (twosided == 1 && dot(N, V) < 0.0) N = -N;
  vec3 alb = lin(base); float m = metal; float rg = rough; float a = alpha; float f0s = 0.04; float wrap = 0.0;
  vec3 extra = vec3(0.0); float dscale = 1.0;
  float NdV0 = abs(dot(N, V));
  if (pattern == 1) {            // brushed metal: fine lines across uv.y
    float s = hash1(floor(v_uv.y * pp.x) + 0.37);
    alb *= 0.9 + 0.12 * s; rg = clamp(rg + (s - 0.5) * 0.1, 0.03, 1.0);
  } else if (pattern == 2) {     // a block made of coloured layers / marble / cubes (3D, so cut faces show it)
    vec3 q = (o_pos + pp.xyz) * pq.x;
    int mode = int(pq.y + 0.5);
    float band;
    if (mode == 0) band = q.y + 0.07 * sin(q.x * 3.0 + q.z * 2.0);
    else if (mode == 1) band = q.y * 1.1 + 0.5 * sin(q.x * 1.7 + 1.5 * sin(q.z * 2.1 + q.y * 1.6)) + 0.3 * sin(q.z * 2.6 + q.x * 1.2);
    else band = floor(q.x) + floor(q.y) + floor(q.z) + 0.5;
    int i = int(mod(floor(band), float(max(ncols, 1))));
    alb = lin(cols[i]);
    float fb = fract(band);
    if (mode < 2) alb *= 0.88 + 0.12 * smoothstep(0.0, 0.05, fb) * smoothstep(1.0, 0.95, fb);
    wrap = 0.35;
  } else if (pattern == 3) {     // thin-film rainbow (bismuth, anodised titanium)
    float h = pp.x * o_pos.y + pp.y * (1.0 - NdV0) + pp.z + 0.18 * vnoise(o_pos * pp.w);
    vec3 rb = 0.6 + 0.4 * cos(6.2832 * (h + vec3(0.0, 0.33, 0.67)));
    alb = lin(mix(vec3(0.8), rb, 0.9)); m = 1.0;
  } else if (pattern == 4) {     // lathe work: uv.y = machined (0 rough stock .. 1 turned)
    float mc = clamp(v_uv.y, 0.0, 1.0);
    float ang = atan(o_pos.z, o_pos.y);
    float nz = vnoise(vec3(o_pos.x * 7.0, cos(ang) * 4.0, sin(ang) * 4.0));
    alb = mix(alb * (0.35 + 0.25 * nz), alb * (0.96 + 0.04 * sin(v_uv.x * pp.x)), mc);
    rg = mix(0.62, rg, mc);
  } else if (pattern == 5) {     // floor that fades into the background
    float d = length(w_pos.xz - pp.xy);
    a *= 1.0 - smoothstep(pp.z, pp.w, d);
  } else if (pattern == 6) {     // leaf / petal: colour from base to tip along uv.y
    float u = clamp(v_uv.y, 0.0, 1.0);
    alb = lin(mix(base, cols[0], smoothstep(pq.x, 1.0, u)));
    if (ncols > 1) alb = mix(alb, lin(cols[1]), (1.0 - smoothstep(0.0, pq.y, u)) * 0.8);
    wrap = 0.55;
    extra = alb * 0.12 * pow(1.0 - NdV0, 2.0);
  } else if (pattern == 7) {     // honey: glossy, glowing amber
    f0s = 0.045;
    extra = alb * (0.18 + 0.5 * pow(1.0 - NdV0, 1.5)) * pp.x;
  } else if (pattern == 8) {     // water
    f0s = 0.02;
  } else if (pattern == 9) {     // gem / crystal
    f0s = 0.09; dscale = 0.22;
    vec3 Rr = refract(-V, N, 0.67);
    extra = env(Rr, 0.12) * alb * 1.35 + alb * 0.05;
    extra += alb * pow(abs(dot(N, normalize(vec3(0.3, 0.85, 0.45)))), 6.0) * 0.6;
    extra += alb * pow(1.0 - NdV0, 3.0) * 0.5;
  }
  float ao = 1.0;
  if (ao_k > 0.0) ao = 0.55 + 0.45 * smoothstep(0.0, ao_k, w_pos.y - floor_y);
  vec3 L = normalize(-Ldir); vec3 H = normalize(L + V);
  float NdL = dot(N, L); float NdV = max(dot(N, V), 1e-3); float NdH = max(dot(N, H), 0.0); float VdH = max(dot(V, H), 0.0);
  float dl = max((NdL + wrap) / (1.0 + wrap), 0.0); float sl = max(NdL, 0.0);
  float r2 = max(rg * rg, 0.0025); float a2 = r2 * r2;
  float D = a2 / (3.14159 * pow(NdH * NdH * (a2 - 1.0) + 1.0, 2.0));
  float k = (rg + 1.0) * (rg + 1.0) / 8.0;
  float G = (sl / (sl * (1.0 - k) + k)) * (NdV / (NdV * (1.0 - k) + k));
  vec3 F0 = mix(vec3(f0s), alb, m);
  vec3 F = F0 + (1.0 - F0) * pow(1.0 - VdH, 5.0);
  vec3 spec = D * G * F / max(4.0 * sl * NdV, 1e-3);
  float sh = use_shadow > 0.5 ? shadowF(N) : 1.0;
  vec3 kd = (1.0 - F) * (1.0 - m) * dscale;
  vec3 col = (kd * alb / 3.14159 * dl + spec * sl) * Lcol * sh;
  vec3 R = reflect(-V, N);
  vec3 Fa = F0 + (max(vec3(1.0 - rg), F0) - F0) * pow(1.0 - NdV, 5.0);
  col += env(R, rg) * Fa * mix(0.6, 1.0, sh) * ao;
  col += irr(N) * alb * (1.0 - m) * (1.0 - Fa) * ao * dscale;
  col += extra + emit;
  if (fog_k > 0.0) col = mix(col, fog_col, 1.0 - exp(-fog_k * length(cam - w_pos)));
  col = pow(aces(col * exposure), vec3(1.0 / 2.2));
  frag = vec4(col.bgr, a);
}
"""

_BG_VS = """
#version 330
out vec2 uv;
void main() { vec2 p = vec2((gl_VertexID == 1) ? 3.0 : -1.0, (gl_VertexID == 2) ? 3.0 : -1.0); uv = p * 0.5 + 0.5; gl_Position = vec4(p, 0.0, 1.0); }
"""

_BG_FS = """
#version 330
uniform int mode; uniform vec3 top; uniform vec3 bottom; uniform vec3 glow; uniform vec2 glow_at; uniform float glow_r;
uniform mat4 invVP; uniform float exposure; uniform vec3 fog_col; uniform float fog_k;
in vec2 uv; out vec4 frag;
""" + _ENV + """
float rnd(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
void main() {
  vec3 c;
  if (mode == 0) {      // palette gradient (sRGB) + a soft glow behind the subject + vignette
    float v = uv.y;     // 0 = top of the picture
    c = mix(top, bottom, smoothstep(0.0, 1.0, v));
    vec2 d = (uv - glow_at) * vec2(1.7778, 1.0);
    c += glow * exp(-dot(d, d) / (glow_r * glow_r));
    vec2 w = uv - 0.5;
    c *= 1.0 - 0.45 * dot(w, w) * 1.6;
  } else {              // sky from the environment, tone mapped like the scene
    vec4 a = invVP * vec4(uv * 2.0 - 1.0, -1.0, 1.0); vec4 b = invVP * vec4(uv * 2.0 - 1.0, 1.0, 1.0);
    vec3 d = normalize(b.xyz / b.w - a.xyz / a.w);
    c = env(d, 0.0);
    if (fog_k > 0.0 && d.y < 0.02) c = mix(c, fog_col, smoothstep(0.02, -0.05, d.y));
    c = pow(aces(c * exposure), vec3(1.0 / 2.2));
  }
  c += (rnd(gl_FragCoord.xy) - 0.5) / 255.0;
  frag = vec4(c.bgr, 1.0);
}
"""

_SH_VS = """
#version 330
uniform mat4 M; uniform mat4 LVP;
in vec3 in_pos;
void main() { gl_Position = LVP * M * vec4(in_pos, 1.0); }
"""
_SH_FS = "#version 330\nvoid main() {}\n"


def _progs():
    if not _PROGS:
        c = gl()
        _PROGS["main"] = c.program(vertex_shader=_VS, fragment_shader=_FS)
        _PROGS["bg"] = c.program(vertex_shader=_BG_VS, fragment_shader=_BG_FS)
        _PROGS["shadow"] = c.program(vertex_shader=_SH_VS, fragment_shader=_SH_FS)
        _PROGS["bg_vao"] = c.vertex_array(_PROGS["bg"], [])
    return _PROGS


def _set(prog, name, v):
    if name not in prog:
        return
    u = prog[name]
    if isinstance(v, np.ndarray):
        u.write(np.ascontiguousarray(v, "f4").tobytes())
    else:
        u.value = v


def _mat(m):
    return np.ascontiguousarray(np.asarray(m).T, "f4")


def _targets(W, H, samples):
    k = (W, H, samples)
    if k not in _TARGETS:
        c = gl()
        ms = c.framebuffer(color_attachments=[c.renderbuffer((W, H), 4, samples=samples)], depth_attachment=c.depth_renderbuffer((W, H), samples=samples))
        rs = c.framebuffer(color_attachments=[c.renderbuffer((W, H), 4)])
        _TARGETS[k] = (ms, rs)
    if "shadow" not in _TARGETS:
        c = gl()
        tex = c.depth_texture((2048, 2048))
        tex.compare_func = ""
        tex.repeat_x = tex.repeat_y = False
        _TARGETS["shadow"] = (tex, c.framebuffer(depth_attachment=tex))
    return _TARGETS[k]


# ------------------------------------------------------------------------------ renderer

class Renderer:
    def __init__(self, samples=8):
        self.samples = samples
        self.items = []
        self.eye, self.target, self.fov, self.near, self.far = (0.0, 2.0, 8.0), (0.0, 0.5, 0.0), 32.0, 0.1, 200.0
        self.ldir, self.lcol = np.array([-0.4, -1.0, -0.5]), (3.0, 3.0, 3.0)
        self.shadow_c, self.shadow_r, self.shadow_soft = (0.0, 0.0, 0.0), 6.0, 1.6
        self.env_top, self.env_hor, self.env_gnd = lin((0.55, 0.58, 0.66)), lin((0.45, 0.44, 0.48)), lin((0.24, 0.22, 0.22))
        self.box_k, self.sun_col, self.sun_k = 1.7, (1.0, 0.9, 0.75), 0.0
        self.bg_mode, self.bg_top, self.bg_bottom = 0, (0.05, 0.05, 0.08), (0.12, 0.08, 0.15)
        self.glow, self.glow_at, self.glow_r = (0.0, 0.0, 0.0), (0.5, 0.45), 0.5
        self.fog_col, self.fog_k = (0.0, 0.0, 0.0), 0.0
        self.exposure, self.floor_y, self.ao_k = 1.0, 0.0, 0.0

    # -------- setup helpers
    def camera(self, eye, target, fov=32.0, near=0.1, far=200.0):
        self.eye, self.target, self.fov, self.near, self.far = tuple(eye), tuple(target), fov, near, far

    def light(self, direction, centre=(0, 0, 0), radius=6.0, color=(1, 1, 1), power=3.0, soft=1.6):
        d = np.asarray(direction, float)
        self.ldir = d / np.linalg.norm(d)
        self.lcol = tuple(float(c) * power for c in lin(color))
        self.shadow_c, self.shadow_r, self.shadow_soft = tuple(centre), float(radius), soft

    def studio(self, top=(0.68, 0.7, 0.76), horizon=(0.54, 0.53, 0.57), ground=(0.38, 0.36, 0.36), boxes=1.9):
        self.env_top, self.env_hor, self.env_gnd, self.box_k = lin(top), lin(horizon), lin(ground), boxes

    def sky(self, top, horizon, ground, sun=(1.0, 0.85, 0.6), sun_k=1.0, fog=0.0):
        self.env_top, self.env_hor, self.env_gnd = lin(top), lin(horizon), lin(ground)
        self.box_k, self.sun_col, self.sun_k = 0.0, lin(sun), sun_k
        self.bg_mode = 1
        self.fog_col, self.fog_k = lin(horizon), fog

    def backdrop(self, pal, glow=None, at=(0.5, 0.45), r=0.5):
        self.bg_mode = 0
        self.bg_top, self.bg_bottom = tuple(pal.bg[0]), tuple(pal.bg[1])
        self.glow = tuple(glow) if glow is not None else (0.0, 0.0, 0.0)
        self.glow_at, self.glow_r = at, r

    def add(self, m, M=None, color=(1, 1, 1), metal=0.0, rough=0.5, pattern=0, pp=(0, 0, 0, 0), pq=(0, 0, 0, 0),
            emit=(0, 0, 0), alpha=1.0, cast=True, two=False, cols=None):
        if M is not None and abs(np.linalg.det(M[:3, :3])) < 1e-12:
            return  # zero-size (just born / fully shrunk): nothing to draw
        self.items.append((m, np.eye(4) if M is None else M, tuple(color), float(metal), float(rough), int(pattern), tuple(pp), tuple(pq),
                           tuple(emit), float(alpha), bool(cast), bool(two), cols))

    # -------- cameras
    def _vp(self):
        V = look_at(self.eye, self.target)
        P = perspective(self.fov, DW / DH, self.near, self.far)
        P = np.diag([1.0, -1.0, 1.0, 1.0]) @ P  # rows come back top-first, the way cairo wants them
        return P @ V

    def focal(self):
        """Design pixels per world unit at distance 1 (multiply by to2d's scale)."""
        return DH / 2 / math.tan(math.radians(self.fov) / 2)

    def to2d(self, pts):
        """(N,3) world points -> design-space x, y and the depth scale (bigger = nearer)."""
        p = np.atleast_2d(np.asarray(pts, float))
        c = np.column_stack([p, np.ones(len(p))]) @ self._vp().T
        w = np.maximum(c[:, 3], 1e-6)
        return (c[:, 0] / w * 0.5 + 0.5) * DW, (c[:, 1] / w * 0.5 + 0.5) * DH, 1.0 / w

    # -------- rendering
    def render(self, W, H):
        ctx = gl()
        pr = _progs()
        ms, rs = _targets(W, H, self.samples)
        sh_tex, sh_fbo = _TARGETS["shadow"]
        VP = self._vp()
        c = np.asarray(self.shadow_c, float)
        LV = look_at(c - self.ldir * self.shadow_r * 2, c)
        LVP = ortho(self.shadow_r, 0.05, self.shadow_r * 4) @ LV
        casters = [it for it in self.items if it[10] and it[9] > 0.02]

        ctx.enable(moderngl.DEPTH_TEST)
        ctx.disable(moderngl.CULL_FACE)
        sh = pr["shadow"]
        sh_fbo.use()
        sh_fbo.clear(depth=1.0)
        ctx.disable(moderngl.BLEND)
        if casters:
            _set(sh, "LVP", _mat(LVP))
            for it in casters:
                _set(sh, "M", _mat(it[1]))
                it[0].vao(sh, True).render()

        ms.use()
        ms.clear(0.0, 0.0, 0.0, 1.0)
        bg = pr["bg"]
        env = dict(sky_top=self.env_top, sky_hor=self.env_hor, env_gnd=self.env_gnd, box_k=float(self.box_k),
                   Ldir=tuple(map(float, self.ldir)), sun_col=tuple(self.sun_col), sun_k=float(self.sun_k))
        for k, v in env.items():
            _set(bg, k, v)
        _set(bg, "mode", self.bg_mode)
        _set(bg, "top", tuple(map(float, self.bg_top)))
        _set(bg, "bottom", tuple(map(float, self.bg_bottom)))
        _set(bg, "glow", tuple(map(float, self.glow)))
        _set(bg, "glow_at", tuple(map(float, self.glow_at)))
        _set(bg, "glow_r", float(self.glow_r))
        _set(bg, "invVP", _mat(np.linalg.inv(VP)))
        _set(bg, "exposure", float(self.exposure))
        _set(bg, "fog_col", tuple(self.fog_col))
        _set(bg, "fog_k", float(self.fog_k))
        ctx.disable(moderngl.DEPTH_TEST)
        pr["bg_vao"].render(moderngl.TRIANGLES, vertices=3)
        ctx.enable(moderngl.DEPTH_TEST)

        mp = pr["main"]
        for k, v in env.items():
            _set(mp, k, v)
        _set(mp, "VP", _mat(VP))
        _set(mp, "LVP", _mat(LVP))
        _set(mp, "cam", tuple(map(float, self.eye)))
        _set(mp, "Lcol", tuple(self.lcol))
        _set(mp, "use_shadow", 1.0 if casters else 0.0)
        _set(mp, "shadow_soft", float(self.shadow_soft))
        _set(mp, "shadow_off", float(self.shadow_r) * 0.006)
        _set(mp, "fog_col", tuple(self.fog_col))
        _set(mp, "fog_k", float(self.fog_k))
        _set(mp, "exposure", float(self.exposure))
        _set(mp, "floor_y", float(self.floor_y))
        _set(mp, "ao_k", float(self.ao_k))
        _set(mp, "shadow_map", 0)
        sh_tex.use(0)
        ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
        eye = np.asarray(self.eye, float)
        floors = [it for it in self.items if it[5] == 5]
        solid = [it for it in self.items if it[5] != 5 and it[9] >= 0.999]
        glassy = sorted([it for it in self.items if it[5] != 5 and 0.0 < it[9] < 0.999], key=lambda it: -np.linalg.norm(it[1][:3, 3] - eye))
        for group, blend in ((floors, True), (solid, False), (glassy, True)):
            if blend:
                ctx.enable(moderngl.BLEND)
            else:
                ctx.disable(moderngl.BLEND)
            for (m, M, color, metal, rough, pattern, pp, pq, emit, alpha, cast, two, cols) in group:
                _set(mp, "M", _mat(M))
                _set(mp, "Nm", np.ascontiguousarray(np.linalg.inv(M[:3, :3]), "f4"))  # (inverse transpose), column-major = transpose
                _set(mp, "base", tuple(map(float, color)))
                _set(mp, "metal", metal)
                _set(mp, "rough", rough)
                _set(mp, "pattern", pattern)
                _set(mp, "pp", tuple(map(float, pp)))
                _set(mp, "pq", tuple(map(float, pq)))
                _set(mp, "emit", tuple(map(float, emit)))
                _set(mp, "alpha", alpha)
                _set(mp, "twosided", 1 if two else 0)
                if cols is not None:
                    a = np.zeros((8, 3), "f4")
                    cc = np.asarray(cols, "f4")[:8]
                    a[:len(cc)] = cc
                    _set(mp, "cols", a)
                    _set(mp, "ncols", len(cc))
                m.vao(mp).render()
        ctx.disable(moderngl.BLEND)
        ctx.copy_framebuffer(rs, ms)
        return rs.read(components=4, alignment=1)

    def draw(self, ctx):
        m = ctx.get_matrix()
        k = max(0.2, min(2.0, math.hypot(m.xx, m.yx)))
        W, H = max(16, int(round(DW * k))), max(16, int(round(DH * k)))
        data = bytearray(self.render(W, H))
        self.items = []
        surf = cairo.ImageSurface.create_for_data(data, cairo.FORMAT_RGB24, W, H, W * 4)
        ctx.save()
        ctx.scale(DW / W, DH / H)
        ctx.set_source_surface(surf, 0, 0)
        ctx.get_source().set_filter(cairo.FILTER_GOOD)
        ctx.paint()
        ctx.restore()
        surf.finish()


# ------------------------------------------------------------------------------ shared bits

FLOOR = None


def floor_mesh():
    global FLOOR
    if FLOOR is None:
        FLOOR = mesh(geo_plane(80, 80))
    return FLOOR


METALS = {
    "chrome": ((0.80, 0.81, 0.84), 0.1),
    "steel": ((0.72, 0.73, 0.75), 0.26),
    "gold": ((1.0, 0.8, 0.4), 0.14),
    "rose": ((0.98, 0.76, 0.70), 0.16),
    "copper": ((0.98, 0.70, 0.56), 0.18),
    "brass": ((0.95, 0.84, 0.56), 0.2),
    "silver": ((0.97, 0.96, 0.94), 0.1),
}
