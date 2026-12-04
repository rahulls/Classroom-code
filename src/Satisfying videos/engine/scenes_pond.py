"""Rain on a pond, built for realism after Rahul's reference picture (4 Dec 2026).

An old weathered rowboat (real scanned plank textures) with a scanned hurricane lantern and a heap of
cut lotus flowers lies in a lily pond. Colonies of water-lily pads (real size, 22–38 cm) with pink
water lilies cover parts of the dark water, which reflects a real photographed sky with white clouds
(CC0 HDRI). Raindrops ring out ripples that bend the reflections; drops tap on pads and the boat.

Real CC0 assets from Poly Haven, kept in SAT_HOME/assets (downloaded on first use):
  sky   kloofendal_48d_partly_cloudy_puresky (4k HDRI): reflections, sky light, sun
  wood  weathered_brown_planks (2k: colour, normal, roughness, AO)
  lamp  Lantern_01 (glTF, 2k textures)

GPU pipeline (moderngl): sun shadow map -> planar reflection (mirrored camera, clipped at the water)
-> main pass (4x MSAA, half floats): objects (PBR with image-based light), instanced lily pads, water
(Fresnel, reflection bent by analytic raindrop ripples + fine wind ripples, dark pond body), glass
-> rain streaks + splashes -> bloom, filmic tone map -> cairo.
"""
import json
import math
import os
import urllib.request

import cairo
import moderngl
import numpy as np
from PIL import Image

from common import DH, DW, TAU, clamp01
from gl3d import Rx, Ry, Rz, S, T, _grid_tris, geo_box, geo_cylinder, geo_extrude, geo_lathe, geo_polytube, geo_sphere, gl, look_at, merge, mesh, ortho, perspective, transform
from hdr import read_hdr
from scenes import P, Scene
from scenes_gl import leaf_geo

BOAT_L, BOAT_B = 4.0, 0.74
MAXD = 96          # ripples followed at once
RIPPLE_V = 0.26    # ring speed (m/s)
RIPPLE_LIFE = 3.2  # seconds a ripple is followed

ASSETS = os.environ.get("SAT_ASSETS") or os.path.join(os.environ.get("LOCALAPPDATA", ""), "RSC Classroom", "satisfy", "assets")
PH = "https://dl.polyhaven.org/file/ph-assets/"
FILES = {
    "hdri/kloofendal_48d_partly_cloudy_puresky_4k.hdr": PH + "HDRIs/hdr/4k/kloofendal_48d_partly_cloudy_puresky_4k.hdr",
    "wood/weathered_brown_planks_diff_2k.jpg": PH + "Textures/jpg/2k/weathered_brown_planks/weathered_brown_planks_diff_2k.jpg",
    "wood/weathered_brown_planks_nor_gl_2k.jpg": PH + "Textures/jpg/2k/weathered_brown_planks/weathered_brown_planks_nor_gl_2k.jpg",
    "wood/weathered_brown_planks_rough_2k.jpg": PH + "Textures/jpg/2k/weathered_brown_planks/weathered_brown_planks_rough_2k.jpg",
    "wood/weathered_brown_planks_ao_2k.jpg": PH + "Textures/jpg/2k/weathered_brown_planks/weathered_brown_planks_ao_2k.jpg",
    "lantern/Lantern_01_2k.gltf": PH + "Models/gltf/2k/Lantern_01/Lantern_01_2k.gltf",
    "lantern/Lantern_01.bin": PH + "Models/gltf/4k/Lantern_01/Lantern_01.bin",
    "lantern/textures/Lantern_01_brass_diff_2k.jpg": PH + "Models/jpg/2k/Lantern_01/Lantern_01_brass_diff_2k.jpg",
    "lantern/textures/Lantern_01_brass_nor_gl_2k.jpg": PH + "Models/jpg/2k/Lantern_01/Lantern_01_brass_nor_gl_2k.jpg",
    "lantern/textures/Lantern_01_brass_arm_2k.jpg": PH + "Models/jpg/2k/Lantern_01/Lantern_01_brass_arm_2k.jpg",
}


def asset(rel):
    path = os.path.join(ASSETS, *rel.split("/"))
    if not os.path.exists(path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        req = urllib.request.Request(FILES[rel], headers={"User-Agent": "satisfy-engine"})
        with urllib.request.urlopen(req, timeout=120) as r, open(path + ".part", "wb") as f:
            f.write(r.read())
        os.replace(path + ".part", path)
    return path


def lin(c):
    return tuple(float(x) ** 2.2 for x in c)


# ------------------------------------------------------------------------------ shaders

GLSL_COMMON = """
uniform sampler2D env; uniform float env_rot; uniform float env_k; uniform vec3 sun_dir; uniform vec3 sun_E;
uniform float time; uniform vec3 shc[9];
const float PI = 3.14159265;
float hash(vec2 p) { vec3 p3 = fract(vec3(p.xyx) * 0.1031); p3 += dot(p3, p3.yzx + 33.33); return fract((p3.x + p3.y) * p3.z); }
float noise(vec2 p) {
  vec2 i = floor(p); vec2 f = fract(p); f = f * f * (3.0 - 2.0 * f);
  return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
}
float fbm(vec2 p) { float s = 0.0, a = 0.5; for (int i = 0; i < 5; i++) { s += a * noise(p); p = p * 2.03 + vec2(1.7, 9.2); a *= 0.5; } return s; }
vec2 env_uv(vec3 d) {
  float c = cos(env_rot), s = sin(env_rot);
  d = vec3(c * d.x - s * d.z, d.y, s * d.x + c * d.z);
  return vec2(0.5 + atan(d.x, -d.z) / (2.0 * PI), acos(clamp(d.y, -1.0, 1.0)) / PI);
}
const vec3 POND = vec3(0.004, 0.008, 0.007);
vec3 envL(vec3 d, float lod) {     // the photographed sky above; the dark pond (reflecting a little sky) below
  d = normalize(d);
  if (d.y < 0.0) return textureLod(env, env_uv(vec3(d.x, -d.y, d.z)), lod + 1.0).rgb * env_k * 0.05 + POND * env_k;
  return textureLod(env, env_uv(d), lod).rgb * env_k;
}
vec3 irr(vec3 n) {                 // sky light (spherical harmonics, already divided by pi)
  return max(shc[0] + shc[1] * n.y + shc[2] * n.z + shc[3] * n.x + shc[4] * n.x * n.y + shc[5] * n.y * n.z
             + shc[6] * (3.0 * n.z * n.z - 1.0) + shc[7] * n.x * n.z + shc[8] * (n.x * n.x - n.y * n.y), vec3(0.0)) * env_k;
}
"""

VS_OBJ = """
#version 330
uniform mat4 M; uniform mat3 Nm; uniform mat4 VP; uniform vec4 inst;
in vec3 in_pos; in vec3 in_nrm; in vec2 in_uv;
out vec3 w_pos; out vec3 w_nrm; out vec2 v_uv; out vec3 o_pos; out vec3 o_nrm; out vec4 v_inst;
void main() {
  vec4 wp = M * vec4(in_pos, 1.0);
  w_pos = wp.xyz; w_nrm = Nm * in_nrm; v_uv = in_uv; o_pos = in_pos; o_nrm = in_nrm; v_inst = inst;
  gl_Position = VP * wp;
}
"""

VS_PAD = """
#version 330
uniform mat4 VP;
in vec3 in_pos; in vec3 in_nrm; in vec2 in_uv; in vec4 i0; in vec4 i1; in vec4 i2; in vec4 i3; in vec4 ip;
out vec3 w_pos; out vec3 w_nrm; out vec2 v_uv; out vec3 o_pos; out vec3 o_nrm; out vec4 v_inst;
void main() {
  mat4 M = mat4(i0, i1, i2, i3);
  vec4 wp = M * vec4(in_pos, 1.0);
  w_pos = wp.xyz; w_nrm = mat3(M) * in_nrm; v_uv = in_uv; o_pos = in_pos; o_nrm = in_nrm; v_inst = ip;
  gl_Position = VP * wp;
}
"""

FS_OBJ = """
#version 330
uniform vec3 cam; uniform int mat; uniform vec3 c1; uniform vec3 c2; uniform vec3 c3; uniform vec4 pr; uniform float clip_y; uniform float ao;
uniform sampler2D smap; uniform mat4 LVP;
uniform sampler2D w_diff; uniform sampler2D w_nor; uniform sampler2D w_rough; uniform sampler2D w_ao;
uniform sampler2D b_diff; uniform sampler2D b_nor; uniform sampler2D b_arm;
in vec3 w_pos; in vec3 w_nrm; in vec2 v_uv; in vec3 o_pos; in vec3 o_nrm; in vec4 v_inst;
out vec4 frag;
""" + GLSL_COMMON + """
float shadowF(vec3 N) {
  vec4 lp = LVP * vec4(w_pos + N * 0.004, 1.0);
  vec3 p = lp.xyz / lp.w * 0.5 + 0.5;
  if (p.x < 0.0 || p.x > 1.0 || p.y < 0.0 || p.y > 1.0 || p.z > 1.0) return 1.0;
  vec2 ts = 1.3 / vec2(textureSize(smap, 0)); float s = 0.0;
  for (int i = -2; i <= 2; i++) for (int j = -2; j <= 2; j++) s += (p.z - 0.0006 > texture(smap, p.xy + vec2(i, j) * ts).r) ? 0.0 : 1.0;
  return s / 25.0;
}
mat3 cotangent(vec3 N, vec3 p, vec2 uv) {
  vec3 dp1 = dFdx(p), dp2 = dFdy(p); vec2 duv1 = dFdx(uv), duv2 = dFdy(uv);
  vec3 dp2perp = cross(dp2, N), dp1perp = cross(N, dp1);
  vec3 Tt = dp2perp * duv1.x + dp1perp * duv2.x; vec3 Bb = dp2perp * duv1.y + dp1perp * duv2.y;
  float im = inversesqrt(max(max(dot(Tt, Tt), dot(Bb, Bb)), 1e-20));
  return mat3(Tt * im, Bb * im, N);
}
vec3 srgb(vec3 c) { return pow(c, vec3(2.2)); }
void main() {
  if (w_pos.y < clip_y) discard;
  vec3 N = normalize(w_nrm); vec3 V = normalize(cam - w_pos);
  bool back = dot(N, V) < 0.0;
  if (back) N = -N;
  vec3 alb = c1; float rough = 0.6; float metal = 0.0; float occ = ao; float trans = 0.0; float alpha = 1.0;
  if (mat == 0) {                       // weathered planks (scanned): uv in metres / tile
    vec2 uv = v_uv;
    if (pr.x > 0.5) {                   // planar projection from the part's own coordinates
      vec3 a = abs(o_nrm);
      if (a.y > a.x && a.y > a.z) uv = pr.y > 0.5 ? o_pos.zx : o_pos.xz;
      else if (a.x > a.z) uv = pr.y > 0.5 ? o_pos.zy : o_pos.yz;
      else uv = o_pos.xy;
      uv = uv / 1.3 + pr.zw;
    }
    alb = srgb(texture(w_diff, uv).rgb) * c1;
    rough = texture(w_rough, uv).r;
    occ *= texture(w_ao, uv).r;
    vec3 tn = texture(w_nor, uv).rgb * 2.0 - 1.0;
    N = normalize(cotangent(N, w_pos, uv) * vec3(tn.xy * 1.2, tn.z));
    float wl = smoothstep(0.10, -0.02, w_pos.y);            // wet, slimy band at the waterline
    alb = mix(alb, alb * vec3(0.42, 0.5, 0.34), wl * 0.85);
    rough = mix(rough, 0.35, wl);
    if (c2.x > 0.5) occ *= mix(0.35, 1.0, smoothstep(-0.2, 0.35, w_pos.y - c2.y));   // inside the hull: darker low down
  } else if (mat == 1) {                // petal: uv.y base -> tip; c1 base, c2 middle, c3 tip
    float u = v_uv.y;
    alb = mix(c1, c2, smoothstep(0.25, 0.7, u));
    alb = mix(alb, c3, smoothstep(0.62, 1.0, u));
    float vein = pow(abs(sin(v_uv.x * PI * 2.0 * 11.0)), 6.0);
    alb = mix(alb, alb * vec3(0.93, 0.8, 0.86), vein * 0.35 * smoothstep(0.1, 0.5, u));
    alb *= 0.94 + 0.1 * noise(vec2(v_uv.x * 40.0, u * 12.0) + pr.x * 9.0);
    if (back) alb = mix(alb, c1, 0.25);
    rough = 0.62; trans = 0.45;
  } else if (mat == 2 || mat == 3) {    // lily pad: uv = (angle 0..1, radius 0..1); v_inst = (seed, age, damage, -)
    float rho = v_uv.y; float a = v_uv.x; float sd = v_inst.x * 17.0;
    vec2 q = o_pos.xz;
    if (v_inst.z > 0.0) {               // a few insect bites near the rim
      float hole = noise(q * 26.0 + sd) * smoothstep(0.55, 1.0, rho);
      if (hole > 0.9 - 0.06 * v_inst.z) discard;
    }
    if (mat == 3) {                     // underside: purple-red
      alb = mix(vec3(0.07, 0.012, 0.018), vec3(0.11, 0.03, 0.025), noise(q * 9.0 + sd));
      rough = 0.5; trans = 0.3;
    } else {
      float age = v_inst.y;
      vec3 young = vec3(0.035, 0.075, 0.014);                  // linear-light greens
      vec3 old = vec3(0.075, 0.10, 0.018);
      alb = mix(young, old, age);
      alb = mix(alb, vec3(0.09, 0.05, 0.025), smoothstep(0.65, 0.9, fbm(q * 2.2 + sd)) * 0.5);   // bronze young patches
      float n1 = fbm(q * 5.0 + sd);
      alb *= 0.8 + 0.4 * n1;
      // primary veins radiate from the centre and fork; a fine net between them
      float nv = 22.0 + floor(v_inst.x * 6.0);
      float ang = a * nv;
      float v1 = pow(1.0 - abs(fract(ang) - 0.5) * 2.0, 18.0) * smoothstep(0.04, 0.2, rho);
      float v2 = pow(1.0 - abs(fract(ang * 2.0 + 0.5) - 0.5) * 2.0, 22.0) * smoothstep(0.45, 0.65, rho);
      vec2 cell = q * 55.0;
      float net = smoothstep(0.08, 0.0, abs(noise(cell) - 0.5)) * 0.5;
      alb *= 1.0 + (v1 + v2 * 0.7) * 0.22 + net * 0.06;
      // yellowing and brown spots with age, a dry rim on old pads
      float yel = smoothstep(0.55, 0.85, fbm(q * 3.0 + sd + 4.0)) * age;
      alb = mix(alb, vec3(0.24, 0.20, 0.035), yel * 0.8);
      float spot = smoothstep(0.82, 0.9, noise(q * 14.0 + sd * 3.0)) * (0.3 + age);
      alb = mix(alb, vec3(0.06, 0.035, 0.015), clamp(spot, 0.0, 0.8));
      alb = mix(alb, vec3(0.10, 0.06, 0.02), smoothstep(0.955, 0.995, rho) * (0.35 + 0.6 * age));
      rough = 0.18 + 0.16 * fbm(q * 7.0 + sd) + 0.12 * age;
      // a slightly bumpy, waxy surface
      vec2 g = vec2(noise(q * 40.0 + 1.0) - noise(q * 40.0 + vec2(1.3, 1.0)), noise(q * 40.0 + 2.0) - noise(q * 40.0 + vec2(2.0, 2.3)));
      N = normalize(N + vec3(g.x, 0.0, g.y) * 0.35);
      trans = 0.25;
    }
  } else if (mat == 4 || mat == 5) {    // scanned brass lantern (glTF uv) / its glass
    vec3 arm = texture(b_arm, v_uv).rgb;
    alb = srgb(texture(b_diff, v_uv).rgb);
    occ *= arm.r; rough = arm.g; metal = arm.b;
    vec3 tn = texture(b_nor, v_uv).rgb * 2.0 - 1.0;
    N = normalize(cotangent(N, w_pos, v_uv) * tn);
    if (mat == 5) { alb = vec3(0.6, 0.62, 0.6); rough = 0.04; metal = 0.0; }
  } else if (mat == 6) {                // plain: c1 -> c2 by noise, pr.x roughness, pr.y translucency
    alb = mix(c1, c2, noise(o_pos.xz * 300.0 + o_pos.y * 200.0));
    rough = pr.x; trans = pr.y;
  } else if (mat == 7) {                // water bead
    alb = vec3(0.02, 0.03, 0.02); rough = 0.03;
  } else if (mat == 8) {                // lotus leaf: blue-green, matte-waxy, pale navel
    float rho = v_uv.y;
    alb = mix(vec3(0.045, 0.075, 0.035), vec3(0.03, 0.055, 0.028), smoothstep(0.1, 1.0, rho));
    alb = mix(vec3(0.16, 0.18, 0.07), alb, smoothstep(0.02, 0.09, rho));
    float ang = v_uv.x * 20.0;
    alb *= 1.0 + 0.18 * pow(1.0 - abs(fract(ang) - 0.5) * 2.0, 16.0) * smoothstep(0.08, 0.3, rho);
    alb *= 0.85 + 0.3 * fbm(o_pos.xz * 6.0 + pr.x);
    rough = 0.62; trans = 0.2;
  }
  // ---- light: sun (shadowed) + sky
  vec3 L = sun_dir; vec3 H = normalize(L + V);
  float NdL = max(dot(N, L), 0.0); float NdV = max(dot(N, V), 1e-3); float NdH = max(dot(N, H), 0.0); float VdH = max(dot(V, H), 0.0);
  float r2 = max(rough * rough, 0.002); float a2 = r2 * r2;
  float D = a2 / (PI * pow(NdH * NdH * (a2 - 1.0) + 1.0, 2.0));
  float kk = (rough + 1.0) * (rough + 1.0) / 8.0;
  float G = NdL / (NdL * (1.0 - kk) + kk) * NdV / (NdV * (1.0 - kk) + kk);
  vec3 F0 = mix(vec3(0.04), alb, metal);
  vec3 F = F0 + (1.0 - F0) * pow(1.0 - VdH, 5.0);
  vec3 spec = D * G * F / max(4.0 * NdL * NdV, 1e-3);
  float sh = shadowF(N);
  vec3 kd = (1.0 - F) * (1.0 - metal);
  vec3 col = (kd * alb / PI + spec) * sun_E * NdL * sh;
  col += trans * alb * sun_E * max(dot(-N, L), 0.0) * sh / PI * 0.8;
  vec3 Fa = F0 + (max(vec3(1.0 - rough), F0) - F0) * pow(1.0 - NdV, 5.0);
  col += irr(N) * alb * (1.0 - metal) * (1.0 - Fa) * occ * (1.0 + trans * 0.3);
  col += envL(reflect(-V, N), rough * 7.0) * Fa * occ * mix(0.4, 1.0, sh);
  if (mat == 7) {                       // bead: bright rim + sparkle, see-through middle
    col += sun_E * pow(NdH, 900.0) * 3.0 * sh;
    alpha = 0.35 + 0.65 * pow(1.0 - NdV, 2.0);
  }
  if (mat == 5) alpha = clamp(0.06 + Fa.r * 1.6, 0.0, 0.9);
  frag = vec4(col, alpha);
}
"""

VS_FULL = """
#version 330
out vec2 ndc;
void main() { vec2 p = vec2((gl_VertexID == 1) ? 3.0 : -1.0, (gl_VertexID == 2) ? 3.0 : -1.0); ndc = p; gl_Position = vec4(p, 0.999, 1.0); }
"""

FS_SKY = """
#version 330
uniform mat4 invVP;
in vec2 ndc; out vec4 frag;
""" + GLSL_COMMON + """
void main() {
  vec4 a = invVP * vec4(ndc, -1.0, 1.0); vec4 b = invVP * vec4(ndc, 1.0, 1.0);
  vec3 d = normalize(b.xyz / b.w - a.xyz / a.w);
  frag = vec4(envL(d, 0.0) + vec3(1.0, 0.95, 0.85) * pow(max(dot(d, sun_dir), 0.0), 3000.0) * 400.0 * env_k, 1.0);
}
"""

FS_WATER = """
#version 330
uniform vec3 cam; uniform sampler2D refl; uniform vec2 size; uniform vec4 drops[%d]; uniform int nd; uniform float distort;
uniform mat4 boat_inv; uniform vec2 boat_lb; uniform sampler2D smap; uniform mat4 LVP;
in vec3 w_pos; in vec3 w_nrm; in vec2 v_uv; in vec3 o_pos; in vec3 o_nrm; in vec4 v_inst;
out vec4 frag;
""" % MAXD + GLSL_COMMON + """
float sheer(float u) { return 0.36 + 0.22 * pow(clamp((u - 0.45) / 0.55, 0.0, 1.0), 2.0) + 0.07 * pow(clamp((0.45 - u) / 0.45, 0.0, 1.0), 2.0); }
float keel(float u) { return -0.17 + 0.36 * pow(clamp((u - 0.7) / 0.3, 0.0, 1.0), 2.2) + 0.05 * clamp((0.12 - u) / 0.12, 0.0, 1.0); }
float beamf(float u) { return u < 0.42 ? 1.0 - 0.3 * pow((0.42 - u) / 0.42, 2.0) : pow(clamp(1.0 - pow((u - 0.42) / 0.58, 2.1), 0.0, 1.0), 0.6); }
bool in_boat(vec3 wp) {          // no water inside the hull
  vec3 lp = (boat_inv * vec4(wp, 1.0)).xyz;
  float u = lp.x / boat_lb.x + 0.5;
  if (u < 0.0 || u > 1.0) return false;
  float k = keel(u), sh = sheer(u);
  if (lp.y <= k) return false;
  float c = pow(clamp((lp.y - k) / (sh - k), 0.0, 1.0), 1.0 / 0.72);
  float ph = acos(clamp(1.0 - c, -1.0, 1.0));
  float z = boat_lb.y * beamf(u) * (sin(ph) * 0.86 + 0.14 * c);
  return abs(lp.z) < z * 0.97;
}
float shadowW() {
  vec4 lp = LVP * vec4(w_pos, 1.0);
  vec3 p = lp.xyz / lp.w * 0.5 + 0.5;
  if (p.x < 0.0 || p.x > 1.0 || p.y < 0.0 || p.y > 1.0 || p.z > 1.0) return 1.0;
  vec2 ts = 2.5 / vec2(textureSize(smap, 0)); float s = 0.0;
  for (int i = -1; i <= 1; i++) for (int j = -1; j <= 1; j++) s += (p.z - 0.001 > texture(smap, p.xy + vec2(i, j) * ts).r) ? 0.0 : 1.0;
  return s / 9.0;
}
vec2 ripples(vec2 p) {
  vec2 g = vec2(0.0);
  for (int i = 0; i < nd; i++) {
    vec4 d = drops[i];
    float a = time - d.z;
    if (a <= 0.0) continue;
    vec2 r = p - d.xy;
    float dist = length(r) + 1e-4;
    float s = dist - (%.3f * a + 0.01);
    float w = s < 0.0 ? 0.035 + 0.09 * a : 0.012 + 0.012 * a;
    if (abs(s) > 4.0 * w) continue;
    float env_ = exp(-s * s / (w * w));
    float lam = 0.032 + 0.022 * a;
    float A = d.w * exp(-a / 1.1) * min(1.0, a * 12.0) / (1.0 + dist * 4.0);
    g += r / dist * (A * env_ * -sin(6.2832 / lam * s));
  }
  return g;
}
vec2 wind(vec2 p) {                    // fine, slowly moving wind ripples (gradient of a few noise octaves)
  vec2 g = vec2(0.0); float amp = 0.006; vec2 q = p * 2.2; vec2 v = vec2(0.05, 0.02);
  for (int i = 0; i < 4; i++) {
    vec2 x = q + v * time * float(i + 1);
    float e = 0.07;
    float n0 = noise(x);
    g += amp * vec2(noise(x + vec2(e, 0.0)) - n0, noise(x + vec2(0.0, e)) - n0) / e;
    q = q * 2.3 + vec2(3.1, 1.7); amp *= 0.55;
  }
  return g;
}
void main() {
  if (in_boat(w_pos)) discard;
  vec2 p = w_pos.xz;
  vec2 gr = ripples(p);
  vec2 g = gr + wind(p);
  vec3 N = normalize(vec3(-g.x, 1.0, -g.y));
  vec3 V = normalize(cam - w_pos);
  float dist = length(cam - w_pos);
  vec2 uv = gl_FragCoord.xy / size;
  vec2 off = vec2(N.x, -N.z) * distort / max(dist, 1.0);
  vec3 r = textureLod(refl, uv + off, 0.0).rgb;
  // steep ring crests look far down the sky (brighter towards the horizon): use the true reflected ray there
  vec3 Rr = reflect(-V, N);
  r = mix(r, envL(Rr, 0.5), clamp(length(gr) * 2.2, 0.0, 1.0));
  float nv = max(dot(N, V), 0.0);
  float F = 0.02 + 0.98 * pow(1.0 - nv, 5.0);
  // the pond itself: dark, a little green-brown, lit by the sky; darker in the boat's shadow
  float sh = shadowW();
  float murk = 0.75 + 0.5 * fbm(p * 0.35);
  vec3 body = vec3(0.026, 0.045, 0.030) * murk * (irr(vec3(0.0, 1.0, 0.0)) * 0.6 + sun_E * 0.02 * mix(0.35, 1.0, sh));
  vec3 col = body * (1.0 - F) + r * F;
  vec3 H = normalize(sun_dir + V);
  col += sun_E * pow(max(dot(N, H), 0.0), 2500.0) * 6.0 * sh * F;
  col += 1e-9 * (w_nrm + vec3(v_uv, o_pos.x) + o_nrm + v_inst.xyz);
  frag = vec4(col, 1.0);
}
""" % RIPPLE_V

VS_SH = """
#version 330
uniform mat4 M; uniform mat4 LVP;
in vec3 in_pos;
void main() { gl_Position = LVP * M * vec4(in_pos, 1.0); }
"""

VS_SH_PAD = """
#version 330
uniform mat4 LVP;
in vec3 in_pos; in vec4 i0; in vec4 i1; in vec4 i2; in vec4 i3;
void main() { gl_Position = LVP * mat4(i0, i1, i2, i3) * vec4(in_pos, 1.0); }
"""

VS_STREAK = """
#version 330
uniform vec2 tsize;
in vec2 c; in vec4 seg; in vec2 wa;
out vec2 lc; out float al;
void main() {
  vec2 p0 = seg.xy, p1 = seg.zw;
  vec2 d = p1 - p0; float L = length(d); vec2 t = L > 1e-3 ? d / L : vec2(0.0, 1.0); vec2 n = vec2(-t.y, t.x);
  float w = wa.x;
  vec2 p = mix(p0 - t * w, p1 + t * w, c.x + 0.5) + n * c.y * w * 2.0;
  lc = c * 2.0; al = wa.y;
  gl_Position = vec4(p / tsize * 2.0 - 1.0, 0.0, 1.0);
}
"""

FS_STREAK = """
#version 330
uniform vec3 tint;
in vec2 lc; in float al; out vec4 frag;
void main() {
  float a = al * pow(max(1.0 - abs(lc.y), 0.0), 1.6) * (1.0 - smoothstep(0.75, 1.0, abs(lc.x)));
  frag = vec4(tint * a, a);
}
"""

VS_Q = """
#version 330
in vec2 c; out vec2 uv;
void main() { uv = c + 0.5; gl_Position = vec4(c * 2.0, 0.0, 1.0); }
"""

FS_BRIGHT = """
#version 330
uniform sampler2D src; uniform float thr; in vec2 uv; out vec4 frag;
void main() { vec3 c = texture(src, uv).rgb; float l = max(c.r, max(c.g, c.b)); frag = vec4(c * smoothstep(thr, thr * 2.5, l), 1.0); }
"""

FS_BLUR = """
#version 330
uniform sampler2D src; uniform vec2 dir; uniform float sigma; in vec2 uv; out vec4 frag;
void main() {
  vec3 s = vec3(0.0); float wsum = 0.0;
  for (int i = -12; i <= 12; i++) { float x = float(i) * sigma / 4.0; float w = exp(-x * x / (2.0 * sigma * sigma)); s += texture(src, uv + dir * x).rgb * w; wsum += w; }
  frag = vec4(s / wsum, 1.0);
}
"""

FS_FINAL = """
#version 330
uniform sampler2D frame; uniform sampler2D glow; uniform float exposure; uniform float seed; in vec2 uv; out vec4 frag;
vec3 aces(vec3 x) { return clamp(x * (2.51 * x + 0.03) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0); }
float rnd(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
void main() {
  vec3 c = texture(frame, uv).rgb + texture(glow, uv).rgb * 0.25;
  c = aces(c * exposure);
  c = pow(c, vec3(1.0 / 2.2));
  vec2 w = uv - 0.5; c *= 1.0 - 0.28 * dot(w, w) * 1.5;
  c += (rnd(gl_FragCoord.xy + seed) - 0.5) * 0.012;
  frag = vec4(c.bgr, 1.0);
}
"""


# ------------------------------------------------------------------------------ geometry

def _normals(Pp):
    du = np.gradient(Pp, axis=0)
    dv = np.gradient(Pp, axis=1)
    n = np.cross(du, dv)
    return n / np.maximum(np.linalg.norm(n, axis=-1, keepdims=True), 1e-12)


def _orient(n, Pp, centre, outward=True):
    flip = np.sum(n * (Pp - centre), -1) < 0
    if not outward:
        flip = ~flip
    n = n.copy()
    n[flip] *= -1
    return n


class Boat:
    """An old rowboat, bow towards local +x, waterline y = 0. Plank uv in metres / 1.3 m tile."""

    TILE = 1.3

    def __init__(self, L=BOAT_L, B=BOAT_B):
        self.L, self.B = L, B
        nu, nv = 120, 48
        u = np.linspace(0.0, 1.0, nu)
        beam, sheer, keel = self.beam(u), self.sheer(u), self.keel(u)
        v = np.linspace(-1.0, 1.0, nv)
        av = np.abs(v)
        ang = av * math.pi / 2

        def surf(scale, kadd):
            b = beam[:, None] * scale
            z = b * np.sign(v)[None, :] * (np.sin(ang)[None, :] * 0.86 + 0.14 * (1 - np.cos(ang))[None, :])
            k = keel[:, None] + kadd
            y = k + (sheer[:, None] - k) * (1 - np.cos(ang)[None, :]) ** 0.72
            x = np.repeat(((u - 0.5) * L)[:, None], nv, 1)
            return np.stack([x, y, z], -1)

        def uvs(Pp):
            seg = np.linalg.norm(np.diff(Pp, axis=1), axis=-1)
            s = np.concatenate([np.zeros((nu, 1)), np.cumsum(seg, 1)], 1)
            s = np.abs(s - s[:, nv // 2][:, None])
            return np.stack([Pp[..., 0] / self.TILE, s / self.TILE + 0.13], -1)

        centre = np.stack([np.repeat(((u - 0.5) * L)[:, None], nv, 1), np.full((nu, nv), 0.25), np.zeros((nu, nv))], -1)
        Po = surf(1.0, 0.0)
        Pi = surf(0.93, 0.05)
        self.outer = _grid_tris(Po, _orient(_normals(Po), Po, centre, True), uvs(Po))
        self.inner = _grid_tris(Pi, _orient(_normals(Pi), Pi, centre, False), uvs(Pi))
        # gunwale: a flat cap between the two skins, a rubbing strake outside, the stem post
        caps = []
        for side in (0, -1):
            Pc = np.stack([Po[:, side], Pi[:, side]], 1) + np.array([0.0, 0.004, 0.0])
            nc = np.zeros_like(Pc)
            nc[..., 1] = 1
            caps.append(_grid_tris(Pc, nc, np.stack([Pc[..., 0] / self.TILE, Pc[..., 2] / self.TILE], -1)))
        side = lambda s, dy: np.stack([(u - 0.5) * L, sheer + dy, s * beam], -1)
        rail = np.concatenate([side(1, -0.03)[::-1], side(-1, -0.03)[1:]])
        stem_u = np.linspace(0.9, 1.0, 10)
        stem = np.stack([(stem_u - 0.5) * L + 0.015, self.sheer(stem_u) + np.linspace(0.0, 0.06, 10), np.zeros(10)], -1)
        self.rails = merge(caps + [geo_polytube(rail, 0.022, seg=8), geo_polytube(stem, 0.035, seg=8)])
        # transom
        x0 = -0.5 * L
        poly = [(p[2], p[1]) for p in Po[0]] + [(0.0, sheer[0] + 0.01)]
        tr = geo_extrude(poly, 0.05)
        Mx = np.array([[0, 0, 1, x0 - 0.005], [0, 1, 0, 0], [1, 0, 0, 0], [0, 0, 0, 1]], float)
        self.transom = transform(tr, Mx)
        # seats, floor boards, oars, ribs, bow deck (planar-mapped planks)
        across, along = [], []
        for us in (0.2, 0.78):
            ua = np.array([us])
            w = 2 * self.beam(ua)[0] * 0.91
            y = self.sheer(ua)[0] - 0.12
            across.append(transform(geo_box(0.26, 0.04, w, r=0.008, seg=2), T((us - 0.5) * L, y, 0)))
        kf = self.keel(np.array([0.45]))[0] + 0.07
        for k in (-1, 0, 1):
            along.append(transform(geo_box(L * 0.62, 0.022, 0.14, r=0.006, seg=2), T(-0.04 * L, kf, k * 0.18)))
        self.seats = merge(across)
        self.floor = merge(along)
        self.floor_y = kf + 0.011
        oars = []
        for (z, rot, dy) in ((0.42, 0.06, 0.0), (-0.30, -0.04, 0.045)):
            shaft = transform(geo_cylinder(0.022, 2.3, 16), Rz(math.pi / 2))
            blade = transform(geo_box(0.55, 0.012, 0.15, r=0.005, seg=2), T(1.38, 0, 0))
            grip = transform(geo_cylinder(0.026, 0.14, 16), T(-1.2, 0, 0) @ Rz(math.pi / 2))
            y = self.sheer(np.array([0.2]))[0] - 0.12 + 0.045 + dy
            oars.append(transform(merge([shaft, blade, grip]), T(-0.05 * L, y, z) @ Ry(rot)))
        self.oars = merge(oars)
        ribs = []
        for us in np.arange(0.07, 0.88, 0.065):
            j = int(round(us * (nu - 1)))
            pts = Pi[j][4:-4] + np.array([0.0, 0.012, 0.0])
            ribs.append(geo_polytube(pts, 0.014, seg=6))
        self.ribs = merge(ribs)
        ud = np.linspace(0.85, 0.985, 12)
        yd = self.sheer(np.array([0.85]))[0] - 0.025
        bd = self.beam(ud) * 0.95
        poly = [((uu - 0.5) * L, -b) for uu, b in zip(ud, bd)] + [((uu - 0.5) * L, b) for uu, b in zip(ud[::-1], bd[::-1])]
        deck = geo_extrude(poly, 0.035)
        self.deck = transform(deck, np.array([[1, 0, 0, 0], [0, 0, 1, yd], [0, 1, 0, 0], [0, 0, 0, 1]], float))
        self.deck_y = yd + 0.0175

    def beam(self, u):
        u = np.asarray(u, float)
        aft = 1 - 0.3 * ((0.42 - u) / 0.42) ** 2
        fwd = np.clip(1 - (np.clip(u - 0.42, 0, None) / 0.58) ** 2.1, 0, 1) ** 0.6
        return self.B * np.where(u < 0.42, aft, fwd)

    def sheer(self, u):
        u = np.asarray(u, float)
        return 0.36 + 0.22 * np.clip((u - 0.45) / 0.55, 0, 1) ** 2 + 0.07 * np.clip((0.45 - u) / 0.45, 0, 1) ** 2

    def keel(self, u):
        u = np.asarray(u, float)
        return -0.17 + 0.36 * np.clip((u - 0.7) / 0.3, 0, 1) ** 2.2 + 0.05 * np.clip((0.12 - u) / 0.12, 0, 1)


def load_lantern():
    """The scanned Poly Haven lantern: [(geo, material index)] (0 brass, 1 glass), ~0.29 m tall."""
    path = asset("lantern/Lantern_01_2k.gltf")
    asset("lantern/Lantern_01.bin")
    for k in ("diff", "nor_gl", "arm"):
        asset("lantern/textures/Lantern_01_brass_%s_2k.jpg" % k)
    with open(path, encoding="utf-8") as f:
        d = json.load(f)
    with open(os.path.join(os.path.dirname(path), d["buffers"][0]["uri"]), "rb") as f:
        raw = f.read()

    def acc(i):
        a = d["accessors"][i]
        bv = d["bufferViews"][a["bufferView"]]
        n = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        dt = {5126: np.float32, 5125: np.uint32, 5123: np.uint16}[a["componentType"]]
        off = bv.get("byteOffset", 0) + a.get("byteOffset", 0)
        x = np.frombuffer(raw, dt, a["count"] * n, off)
        return x.reshape(a["count"], n) if n > 1 else x

    out = []
    for m in d["meshes"]:
        for p in m["primitives"]:
            idx = acc(p["indices"]).astype(np.int64)
            geo = tuple(acc(p["attributes"][k])[idx].astype(np.float64) for k in ("POSITION", "NORMAL", "TEXCOORD_0"))
            out.append((geo, p.get("material", 0)))
    return out


def flower_geo(rng, kind="lily", open_=1.0):
    """Water lily (Nymphaea) or lotus (Nelumbo): petals mesh, centre mesh. Base at y = 0, metres."""
    if kind == "lotus":
        petal = leaf_geo(0.36, 0.05, 1.1, 0.04, pointy=0.9)
        rings = [(6, 0.105, 70), (7, 0.10, 52), (7, 0.092, 36), (5, 0.08, 20)]
    else:
        petal = leaf_geo(0.19, 0.05, 1.5, 0.03, pointy=0.75)
        rings = [(4, 0.078, 84), (8, 0.072, 66), (8, 0.068, 50), (8, 0.062, 34), (6, 0.052, 20)]
    parts = []
    for ri, (n, ln, tilt) in enumerate(rings):
        off = rng.uniform(0, TAU)
        for j in range(n):
            az = off + (j + 0.5 * (ri % 2)) / n * TAU + rng.normal(0, 0.07)
            d = (math.cos(az), math.sin(az))
            a = math.atan2(-d[0], -d[1])
            tl = math.radians(tilt * open_ + rng.normal(0, 5))
            sc = ln * rng.uniform(0.9, 1.08)
            M = T(d[0] * 0.006, 0.004 * ri, d[1] * 0.006) @ Ry(a) @ Rx(-tl) @ Rz(rng.normal(0, 0.06)) @ S(sc, sc, sc * rng.uniform(0.9, 1.1))
            parts.append(transform(petal, M))
    petals = merge(parts)
    c = []
    if kind == "lotus":
        c.append(geo_lathe([0.0, 0.026, 0.028, 0.018, 0.0], [0.042, 0.045, 0.036, 0.012, 0.01], 24))
        for j in range(50):
            az = j / 50 * TAU + rng.normal(0, 0.05)
            tip = (math.cos(az) * 0.042, 0.05 + rng.uniform(-0.005, 0.005), math.sin(az) * 0.042)
            c.append(geo_polytube([(math.cos(az) * 0.026, 0.012, math.sin(az) * 0.026), tip], 0.0018, seg=4))
    else:
        c.append(geo_lathe([0.0, 0.014, 0.016, 0.0], [0.03, 0.03, 0.024, 0.02], 20))
        for j in range(60):
            az = j / 60 * TAU + rng.normal(0, 0.05)
            r0, r1 = 0.016, 0.022 + 0.006 * (j % 3)
            tip = (math.cos(az) * r1, 0.045 + 0.006 * (j % 3), math.sin(az) * r1)
            mid = (math.cos(az) * (r0 + 0.002), 0.03, math.sin(az) * (r0 + 0.002))
            c.append(geo_polytube([(math.cos(az) * r0, 0.012, math.sin(az) * r0), mid, tip], [0.0012, 0.0016, 0.0024], seg=4))
    return petals, merge(c)


def pad_geo(rng, curl=0.0, slit=0.06, nr=26, na=140):
    """Lily pad of radius 1 lying on y = 0: (top, underside). A narrow slit towards +x."""
    a = np.linspace(slit, TAU - slit, na)
    rho = np.linspace(0.0, 1.0, nr) ** 0.85
    A, R = np.meshgrid(a, rho, indexing="ij")
    ph = rng.uniform(0, TAU, 3)
    wav = (0.010 * np.sin(A * 3 + ph[0]) + 0.006 * np.sin(A * 7 + ph[1]) + 0.004 * np.sin(A * 13 + ph[2])) * R ** 3
    lift = curl * np.clip((R - 0.72) / 0.28, 0, 1) ** 2 * (0.6 + 0.4 * np.sin(A * 2 + ph[0]) ** 2)
    y = 0.004 + wav + lift - 0.004 * (1 - R) ** 2
    Pp = np.stack([R * np.cos(A), y, R * np.sin(A)], -1)
    n = _normals(Pp)
    n[n[..., 1] < 0] *= -1
    n[:, 0] = (0, 1, 0)
    UV = np.stack([(A - slit) / (TAU - 2 * slit), R], -1)
    top = _grid_tris(Pp, n, UV)
    under = _grid_tris(Pp - np.array([0.0, 0.0025, 0.0]), -n, UV)
    return top, under


def lotus_leaf_geo(rng, nr=20, na=90):
    a = np.linspace(0, TAU, na)
    rho = np.linspace(0, 1, nr)
    A, R = np.meshgrid(a, rho, indexing="ij")
    ph = rng.uniform(0, TAU, 2)
    y = 0.18 * R ** 2 + 0.03 * np.sin(A * 6 + ph[0]) * R ** 3 + 0.015 * np.sin(A * 11 + ph[1]) * R ** 3
    Pp = np.stack([R * np.cos(A), y, R * np.sin(A)], -1)
    n = _normals(Pp)
    n[n[..., 1] < 0] *= -1
    n[:, 0] = (0, 1, 0)
    return _grid_tris(Pp, n, np.stack([A / TAU, R], -1))


# ------------------------------------------------------------------------------ sky

class Sky:
    """The HDRI as a mipmapped texture, its sun pulled out into a directional light, sky light as SH9."""

    def __init__(self, g):
        im = read_hdr(asset("hdri/kloofendal_48d_partly_cloudy_puresky_4k.hdr"))
        H, W = im.shape[:2]
        lum = im @ np.array([0.2126, 0.7152, 0.0722], np.float32)
        theta = (np.arange(H) + 0.5) / H * math.pi
        dw = (math.pi / H) * (TAU / W) * np.sin(theta)[:, None]
        sky_med = float(np.median(lum[: H // 2]))
        thr = sky_med * 25.0
        hot = lum > thr
        ys, xs = np.nonzero(hot)
        w = (lum[ys, xs] - thr) * dw[ys, 0]
        th = (ys + 0.5) / H * math.pi
        phi = ((xs + 0.5) / W - 0.5) * TAU
        dirs = np.stack([np.sin(th) * np.sin(phi), np.cos(th), -np.sin(th) * np.cos(phi)], -1)
        sd = (dirs * w[:, None]).sum(0)
        self.sun_env = sd / np.linalg.norm(sd)
        excess = np.where(hot[..., None], im * (1 - thr / np.maximum(lum, 1e-6))[..., None], 0.0).astype(np.float32)
        self.sun_E = (excess * dw[..., None]).sum((0, 1))
        im = im - excess
        self.k = 0.9 / sky_med        # exposure: the open sky sits around 0.9 in linear light
        # sky light as SH9 from a small copy, with the pond (dark, a hint of mirrored sky) below
        sm = im[::32, ::32].astype(np.float64).copy()
        h2, w2 = sm.shape[:2]
        sm[h2 // 2:] = sm[: h2 // 2][::-1] * 0.05 + np.array([0.004, 0.008, 0.007]) / self.k
        TH, PHI = np.meshgrid((np.arange(h2) + 0.5) / h2 * math.pi, ((np.arange(w2) + 0.5) / w2 - 0.5) * TAU, indexing="ij")
        x, y, z = np.sin(TH) * np.sin(PHI), np.cos(TH), -np.sin(TH) * np.cos(PHI)
        dA = (math.pi / h2) * (TAU / w2) * np.sin(TH)
        Y = [(0.282095, np.ones_like(x), math.pi), (0.488603, y, 2 * math.pi / 3), (0.488603, z, 2 * math.pi / 3), (0.488603, x, 2 * math.pi / 3),
             (1.092548, x * y, math.pi / 4), (1.092548, y * z, math.pi / 4), (0.315392, 3 * z * z - 1, math.pi / 4), (1.092548, x * z, math.pi / 4),
             (0.546274, x * x - y * y, math.pi / 4)]
        # irradiance/pi = sum_l A_l/pi * L_lm * Y_lm(n); the shader multiplies the bare polynomial, so fold c^2 in here
        self.sh_env = np.array([(sm * (c * b * dA)[..., None]).sum((0, 1)) * a / math.pi * c for c, b, a in Y], "f4")
        self.tex = g.texture((W, H), 3, np.ascontiguousarray(im.astype("f2")).tobytes(), dtype="f2")
        self.tex.repeat_x, self.tex.repeat_y = True, False
        self.tex.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
        self.tex.build_mipmaps()
        self.rot = 0.0
        self.sh_world = self.sh_env

    def aim(self, want):
        """Turn the sky so its sun comes from the `want` side (horizontal). Returns the world sun direction."""
        want = np.asarray(want, float)
        wh = want[[0, 2]] / np.linalg.norm(want[[0, 2]])
        se = self.sun_env
        best = None
        for rot in np.linspace(0, TAU, 1440, endpoint=False):
            c, s = math.cos(rot), math.sin(rot)
            # shader: env = R(rot) world  ->  world = R(rot)^T env
            d = np.array([c * se[0] + s * se[2], se[1], -s * se[0] + c * se[2]])
            h = d[[0, 2]] / max(1e-9, np.linalg.norm(d[[0, 2]]))
            if best is None or h @ wh > best[0]:
                best = (h @ wh, rot, d)
        self.rot = best[1]
        c, s = math.cos(self.rot), math.sin(self.rot)
        sh = self.sh_env.copy()
        ex, ez = self.sh_env[3], self.sh_env[2]
        sh[3] = c * ex + s * ez
        sh[2] = -s * ex + c * ez
        self.sh_world = sh
        return best[2] / np.linalg.norm(best[2])


# ------------------------------------------------------------------------------ GPU

def _tex(g, path):
    im = Image.open(path).convert("RGB")
    t = g.texture(im.size, 3, im.tobytes())
    t.repeat_x = t.repeat_y = True
    t.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
    t.build_mipmaps()
    t.anisotropy = 8.0
    return t


class GPU:
    def __init__(self, W, H):
        g = self.g = gl()
        self.W, self.H = W, H
        self.p_obj = g.program(vertex_shader=VS_OBJ, fragment_shader=FS_OBJ)
        self.p_pad = g.program(vertex_shader=VS_PAD, fragment_shader=FS_OBJ)
        self.p_water = g.program(vertex_shader=VS_OBJ, fragment_shader=FS_WATER)
        self.p_sky = g.program(vertex_shader=VS_FULL, fragment_shader=FS_SKY)
        self.vao_sky = g.vertex_array(self.p_sky, [])
        self.p_streak = g.program(vertex_shader=VS_STREAK, fragment_shader=FS_STREAK)
        self.p_bright = g.program(vertex_shader=VS_Q, fragment_shader=FS_BRIGHT)
        self.p_blur = g.program(vertex_shader=VS_Q, fragment_shader=FS_BLUR)
        self.p_final = g.program(vertex_shader=VS_Q, fragment_shader=FS_FINAL)
        self.p_sh = g.program(vertex_shader=VS_SH, fragment_shader="#version 330\nvoid main() {}\n")
        self.p_sh_pad = g.program(vertex_shader=VS_SH_PAD, fragment_shader="#version 330\nvoid main() {}\n")
        self.sh_tex = g.depth_texture((4096, 4096))
        self.sh_tex.compare_func = ""
        self.sh_tex.repeat_x = self.sh_tex.repeat_y = False
        self.sh_fbo = g.framebuffer(depth_attachment=self.sh_tex)
        quad = np.array([[-0.5, -0.5], [0.5, -0.5], [-0.5, 0.5], [0.5, 0.5]], "f4")
        self.vbo = g.buffer(quad.tobytes())
        self.vaos = {p: g.vertex_array(p, [(self.vbo, "2f", "c")]) for p in (self.p_bright, self.p_blur, self.p_final)}
        self.inst = g.buffer(reserve=4096 * 6 * 4, dynamic=True)
        self.vao_streak = g.vertex_array(self.p_streak, [(self.vbo, "2f", "c"), (self.inst, "4f 2f/i", "seg", "wa")])
        self.refl_t = g.texture((W, H), 4, dtype="f2")
        self.refl_t.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.refl_t.repeat_x = self.refl_t.repeat_y = False
        self.refl = g.framebuffer([self.refl_t], g.depth_renderbuffer((W, H)))
        self.ms = g.framebuffer([g.renderbuffer((W, H), 4, samples=4, dtype="f2")], g.depth_renderbuffer((W, H), samples=4))
        self.frame_t = g.texture((W, H), 4, dtype="f2")
        self.frame_t.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.frame = g.framebuffer([self.frame_t])
        self.qs = (max(1, W // 4), max(1, H // 4))
        self.glow = []
        for _ in range(2):
            t = g.texture(self.qs, 4, dtype="f2")
            t.filter = (moderngl.LINEAR, moderngl.LINEAR)
            t.repeat_x = t.repeat_y = False
            self.glow.append((t, g.framebuffer([t])))
        self.out = g.framebuffer([g.renderbuffer((W, H), 4)])
        self.sky = Sky(g)
        self.tex = {k: _tex(g, asset("wood/weathered_brown_planks_%s_2k.jpg" % k)) for k in ("diff", "nor_gl", "rough", "ao")}
        for k in ("diff", "nor_gl", "arm"):
            self.tex["b_" + k] = _tex(g, asset("lantern/textures/Lantern_01_brass_%s_2k.jpg" % k))

    def bind(self):
        self.sky.tex.use(0)
        self.sh_tex.use(1)
        for i, k in enumerate(("diff", "nor_gl", "rough", "ao", "b_diff", "b_nor_gl", "b_arm")):
            self.tex[k].use(2 + i)

    def q(self, prog, fbo):
        fbo.use()
        self.vaos[prog].render(moderngl.TRIANGLE_STRIP)


def _set(prog, name, v):
    if name in prog:
        if isinstance(v, np.ndarray):
            prog[name].write(np.ascontiguousarray(v, "f4").tobytes())
        else:
            prog[name].value = v


def _mat(m):
    return np.ascontiguousarray(np.asarray(m, float).T, "f4")


# ------------------------------------------------------------------------------ the scene

class RainPondReal(Scene):
    title = "Rain on a Pond"

    def setup(self):
        p = self.params
        self.rate = P(p, "rain", 1.0, 0.3, 3.0)
        rng = np.random.default_rng(int(self.rng.integers(0, 10 ** 6)))
        self.grng = rng
        self.gpu = None
        self.meshes = None
        self.boat_pos = np.array([-1.25, 0.0, -0.9])
        self.boat_yaw = math.radians(158)
        self.sun = np.array([-0.5, 0.75, 0.42])
        self.sun /= np.linalg.norm(self.sun)
        self.pads = []
        self._layout(rng)
        self.drops = []      # (x, z, t0, amp)
        self.falling = []    # (t_impact, x, z, kind, pad)
        self.splash = []     # (t0, x, y, z, vx, vy, vz)
        self.pad_hit = {}    # pad index -> time of the last drop on it
        self.count = 0

    # ---- where things float
    def _layout(self, rng):
        """Colonies of lily pads (packed inside a few patches), water lilies at their edges."""
        patches = [(3.2, 0.6, 2.6, 1.9), (-3.6, 2.2, 2.4, 1.4), (5.0, -4.5, 3.0, 2.0), (-5.5, -4.0, 2.6, 2.4), (0.8, 2.6, 1.6, 0.8),
                   (1.5, -6.5, 2.4, 1.2), (-1.0, -8.5, 3.0, 1.5), (7.0, 2.5, 1.8, 2.5), (-7.5, 1.0, 1.6, 2.0)]
        pads = []
        for (cx, cz, rx, rz) in patches:
            for _ in range(2600):
                x, z = cx + rng.normal(0, rx * 0.55), cz + rng.normal(0, rz * 0.55)
                if ((x - cx) / rx) ** 2 + ((z - cz) / rz) ** 2 > 1.0:
                    continue
                r = rng.uniform(0.12, 0.2)
                if self._near_boat(x, z, r + 0.25):
                    continue
                if any((x - q[0]) ** 2 + (z - q[1]) ** 2 < ((r + q[2]) * 0.86) ** 2 for q in pads):
                    continue
                # (x, z, radius, turn, seed, age, damaged, shape variant, height step against z-fighting)
                pads.append((x, z, r, rng.uniform(0, TAU), rng.uniform(0, 1), rng.beta(2, 3), 1.0 if rng.random() < 0.12 else 0.0,
                             int(rng.integers(0, 6)), 0.0009 * (len(pads) % 7)))
        self.pads = pads
        self.pad_arr = np.array([(q[0], q[1], q[2]) for q in pads])
        fl = []
        for _k in range(34):
            for _ in range(200):
                i = int(rng.integers(0, len(pads)))
                x, z, r = pads[i][:3]
                a = rng.uniform(0, TAU)
                fx, fz = x + math.cos(a) * (r + 0.05), z + math.sin(a) * (r + 0.05)
                if self._on_pad(fx, fz) < 0 and not self._near_boat(fx, fz, 0.2) and all((fx - f[0]) ** 2 + (fz - f[1]) ** 2 > 0.45 ** 2 for f in fl):
                    fl.append((fx, fz, rng.uniform(1.25, 1.55), int(rng.integers(0, 3)), rng.random() < 0.25, rng.uniform(0, TAU)))
                    break
        self.flowers = fl

    def _near_boat(self, x, z, margin):
        c, s = math.cos(self.boat_yaw), math.sin(self.boat_yaw)
        dx, dz = x - self.boat_pos[0], z - self.boat_pos[2]
        lx, lz = dx * c - dz * s, dx * s + dz * c
        u = lx / BOAT_L + 0.5
        if u < -margin / BOAT_L or u > 1 + margin / BOAT_L:
            return False
        uc = min(1.0, max(0.0, u))
        b = BOAT_B * (1 - 0.3 * ((0.42 - uc) / 0.42) ** 2 if uc < 0.42 else max(0.0, 1 - ((uc - 0.42) / 0.58) ** 2.1) ** 0.6)
        return abs(lz) < b + margin

    def _on_pad(self, x, z):
        if not self.pads:
            return -1
        d2 = (self.pad_arr[:, 0] - x) ** 2 + (self.pad_arr[:, 1] - z) ** 2
        i = int(np.argmin(d2 - self.pad_arr[:, 2] ** 2))
        return i if d2[i] < (self.pad_arr[i, 2] * 0.95) ** 2 else -1

    # ---- geometry (needs the GL context)
    def _build(self):
        rng = self.grng
        G = self.gpu
        boat = Boat()
        self.boat = boat
        m = {k: mesh(getattr(boat, k)) for k in ("outer", "inner", "rails", "transom", "seats", "floor", "oars", "ribs", "deck")}
        self.lantern = [(mesh(geo), mat) for geo, mat in load_lantern()]
        self.flower_m = {"lily": [tuple(mesh(x) for x in flower_geo(rng, "lily", o)) for o in (1.0, 0.85, 1.1)],
                         "bud": [tuple(mesh(x) for x in flower_geo(rng, "lily", 0.18))],
                         "lotus": [tuple(mesh(x) for x in flower_geo(rng, "lotus", o)) for o in (1.0, 0.8, 0.6)]}
        self.pad_m = []
        for curl in (0.0, 0.0, 0.0, 0.012, 0.0, 0.03):
            top, under = pad_geo(rng, curl=curl, slit=rng.uniform(0.035, 0.07))
            self.pad_m.append((mesh(top), mesh(under)))
        self.leaf_m = mesh(lotus_leaf_geo(rng))
        m["bead"] = mesh(geo_sphere(1.0, 14))
        m["water"] = mesh(_grid_tris(np.array([[[-300, 0, -300], [-300, 0, 300]], [[300, 0, -300], [300, 0, 300]]], float),
                                     np.tile(np.array([0, 1.0, 0]), (2, 2, 1)), np.zeros((2, 2, 2))))
        self.meshes = m
        # cut lotus heaped on lotus leaves between the seats (boat-local u, side, size, tilt, yaw, design, height)
        self.cargo = sorted([(rng.uniform(0.3, 0.68), rng.uniform(-0.75, 0.75), rng.uniform(1.25, 1.5), rng.normal(0, 0.18), rng.uniform(0, TAU),
                              int(rng.integers(0, 3)), rng.uniform(0.0, 0.2)) for _ in range(30)], key=lambda c: c[6])
        self.leaves = [(0.40, 0.25, 0.27, 0.3), (0.58, -0.2, 0.30, 1.9), (0.5, 0.05, 0.25, 4.0)]
        self.beads = [(int(rng.integers(0, len(self.pads))), rng.uniform(0.2, TAU - 0.2), rng.uniform(0.15, 0.8), rng.uniform(0.004, 0.009)) for _ in range(160)]
        n = max(1, len(self.pads))
        self.pad_buf = G.g.buffer(reserve=n * 80, dynamic=True)
        self.pad_vaos = []
        for top, under in self.pad_m:
            fmt = (self.pad_buf, "4f 4f 4f 4f 4f/i", "i0", "i1", "i2", "i3", "ip")
            vt = G.g.vertex_array(G.p_pad, [(top.vbo, "3f 3f 2f", "in_pos", "in_nrm", "in_uv"), fmt])
            vu = G.g.vertex_array(G.p_pad, [(under.vbo, "3f 3f 2f", "in_pos", "in_nrm", "in_uv"), fmt])
            vs = G.g.vertex_array(G.p_sh_pad, [(top.vbo, "3f 20x", "in_pos"), (self.pad_buf, "4f 4f 4f 4f 16x/i", "i0", "i1", "i2", "i3")])
            self.pad_vaos.append((vt, vu, vs))
        self.sun = G.sky.aim(np.array([-0.55, 0.0, 0.45]))

    # ---- camera
    def _cam(self, t):
        sw = math.sin(t * TAU / 80.0)
        target = np.array([0.1 + 0.25 * sw, 0.0, -1.6])
        el, az = math.radians(34.0 + 0.8 * math.cos(t * TAU / 95.0)), 0.04 * sw
        eye = target + 8.4 * np.array([math.sin(az) * math.cos(el), math.sin(el), math.cos(az) * math.cos(el)])
        return eye, target

    def _vp(self, eye, target):
        V = look_at(eye, target)
        Pm = perspective(38.0, DW / DH, 0.1, 800.0)
        return np.diag([1.0, -1.0, 1.0, 1.0]) @ Pm @ V

    def _to2d(self, pts, eye, target):
        c = np.column_stack([pts, np.ones(len(pts))]) @ self._vp(eye, target).T
        w = np.maximum(c[:, 3], 1e-6)
        return np.column_stack([(c[:, 0] / w * 0.5 + 0.5) * DW, (c[:, 1] / w * 0.5 + 0.5) * DH]), w

    # ---- ripple height and slope at many points (for bobbing pads and flowers)
    def _wave(self, X, Z, t):
        h = np.zeros(len(X))
        gx = np.zeros(len(X))
        gz = np.zeros(len(X))
        for (dx, dz, t0, amp) in self.drops:
            a = t - t0
            if a <= 0:
                continue
            rx, rz = X - dx, Z - dz
            dist = np.sqrt(rx * rx + rz * rz) + 1e-4
            s = dist - (RIPPLE_V * a + 0.01)
            w = np.where(s < 0, 0.035 + 0.09 * a, 0.012 + 0.012 * a)
            env = np.exp(-s * s / (w * w)) * (np.abs(s) < 4 * w)
            lam = 0.032 + 0.022 * a
            A = amp * math.exp(-a / 1.1) * min(1.0, a * 12) / (1 + dist * 4.0)
            h += A * lam / TAU * env * np.cos(TAU / lam * s)
            sl = A * env * -np.sin(TAU / lam * s)
            gx += rx / dist * sl
            gz += rz / dist * sl
        return h, gx, gz

    # ---- simulation
    def step(self, t, dt):
        t1 = t + dt
        lam = self.rate * (8.0 + 20.0 * clamp01(t / 20.0))
        n_new = self.rng.poisson(lam * dt)
        if n_new:
            eye, tgt = self._cam(t1)
            inv = np.linalg.inv(self._vp(eye, tgt))
        for _ in range(n_new):
            # evenly over the picture: a random pixel, followed down to the water
            nx, ny = self.rng.uniform(-1.05, 1.05), self.rng.uniform(-1.05, 1.05)
            a4 = inv @ np.array([nx, ny, -1.0, 1.0])
            b4 = inv @ np.array([nx, ny, 1.0, 1.0])
            a3, b3 = a4[:3] / a4[3], b4[:3] / b4[3]
            d3 = b3 - a3
            if d3[1] >= -1e-6:
                continue
            k = -a3[1] / d3[1]
            x, z = a3[0] + d3[0] * k, a3[2] + d3[2] * k
            if self._near_boat(x, z, -0.02):
                kind, pi = 2, -1
            else:
                pi = self._on_pad(x, z)
                kind = 1 if pi >= 0 else 0
            self.falling.append((t1 + 0.6, x, z, kind, pi))
        keep = []
        for f in self.falling:
            ti, x, z, kind, pi = f
            if ti > t1:
                keep.append(f)
                continue
            self.count += 1
            eye, target = self._cam(ti)
            X = self._to2d(np.array([[x, 0.0, z]]), eye, target)[0][0, 0]
            near = clamp01((z + 10.0) / 12.0)
            if kind == 0:
                self.drops.append((x, z, ti, float(self.rng.uniform(1.1, 1.6))))
                for _ in range(int(self.rng.integers(3, 7))):
                    a = self.rng.uniform(0, TAU)
                    sp = self.rng.uniform(0.1, 0.35)
                    self.splash.append((ti, x, 0.0, z, sp * math.cos(a), self.rng.uniform(0.5, 1.0), sp * math.sin(a)))
                self.splash.append((ti + 0.05, x, 0.0, z, 0.0, self.rng.uniform(0.9, 1.3), 0.0))
                if self.rng.random() < 0.3:
                    self.sound(ti, "pop" if self.rng.random() < 0.75 else "pluck", int(self.rng.choice([5, 7, 9, 10, 12, 14])), 0.04 + 0.16 * near ** 1.5, x=float(X))
            else:
                y0 = 0.01 if kind == 1 else 0.3
                for _ in range(int(self.rng.integers(3, 6))):
                    a = self.rng.uniform(0, TAU)
                    sp = self.rng.uniform(0.15, 0.45)
                    self.splash.append((ti, x, y0, z, sp * math.cos(a), self.rng.uniform(0.4, 0.9), sp * math.sin(a)))
                if kind == 1:
                    self.pad_hit[pi] = ti
                if self.rng.random() < 0.4:
                    self.sound(ti, "tick", int(self.rng.choice([9, 12, 14, 16])), 0.03 + 0.08 * near, x=float(X))
        self.falling = keep
        self.drops = [d for d in self.drops if t1 - d[2] < RIPPLE_LIFE][-MAXD:]
        self.splash = [s for s in self.splash if t1 - s[0] < 0.6]

    # ---- per-frame object list
    def _boat_m(self, t):
        roll = 0.010 * math.sin(t * 0.55) + 0.004 * math.sin(t * 1.3 + 1)
        pitch = 0.005 * math.sin(t * 0.41 + 2)
        heave = 0.008 * math.sin(t * 0.7)
        return T(self.boat_pos[0], heave, self.boat_pos[2]) @ Ry(self.boat_yaw) @ Rx(roll) @ Rz(pitch)

    def _items(self, t):
        """(mesh, M, mat, c1, c2, c3, pr, ao) for every non-instanced object this frame."""
        m = self.meshes
        it = []
        B = self._boat_m(t)
        bo = self.boat
        one = (1.0, 1.0, 1.0)
        z3 = (0.0, 0.0, 0.0)
        inside = (1.0, float(bo.keel(np.array([0.45]))[0]), 0.0)
        it += [(m["outer"], B, 0, one, z3, z3, (0, 0, 0, 0), 1.0),
               (m["inner"], B, 0, (0.92, 0.9, 0.88), inside, z3, (0, 0, 0, 0), 1.0),
               (m["transom"], B, 0, one, z3, z3, (1, 0, 0.3, 0.1), 0.9),
               (m["rails"], B, 0, (0.85, 0.82, 0.8), z3, z3, (1, 0, 0.6, 0.2), 1.0),
               (m["seats"], B, 0, (1.05, 1.0, 0.95), z3, z3, (1, 1, 0.1, 0.4), 0.95),
               (m["floor"], B, 0, (0.8, 0.78, 0.75), inside, z3, (1, 0, 0.7, 0.3), 0.8),
               (m["oars"], B, 0, (1.1, 1.05, 1.0), z3, z3, (1, 0, 0.45, 0.8), 1.0),
               (m["ribs"], B, 0, (0.8, 0.78, 0.75), inside, z3, (1, 0, 0.2, 0.6), 0.85),
               (m["deck"], B, 0, one, z3, z3, (1, 0, 0.9, 0.5), 1.0)]
        Lm = B @ T(0.385 * bo.L, bo.deck_y, -0.02) @ Ry(2.2) @ S(1.6, 1.6, 1.6)
        for mm, mat in self.lantern:
            it.append((mm, Lm, 4 if mat == 0 else 5, z3, z3, z3, (0, 0, 0, 0), 1.0))
        fy = bo.floor_y
        for (u, side, r, yaw) in self.leaves:
            Mf = B @ T((u - 0.5) * bo.L, fy + 0.01, side * bo.beam(np.array([u]))[0] * 0.6) @ Ry(yaw) @ Rx(0.05) @ S(r, r, r)
            it.append((self.leaf_m, Mf, 8, z3, z3, z3, (yaw, 0, 0, 0), 0.8))
        lotus_cols = (lin((0.97, 0.95, 0.88)), lin((0.95, 0.76, 0.82)), lin((0.80, 0.22, 0.45)))
        for (u, side, sz, tilt, yaw, d, h) in self.cargo:
            Mf = B @ T((u - 0.5) * bo.L, fy + 0.04 + h, side * bo.beam(np.array([u]))[0] * 0.78) @ Rz(tilt) @ Rx(-side * 0.3 + tilt * 0.3) @ Ry(yaw) @ S(sz, sz, sz)
            pe, ce = self.flower_m["lotus"][d]
            it.append((pe, Mf, 1, *lotus_cols, (yaw, 0, 0, 0), 0.8))
            it.append((ce, Mf, 6, lin((0.82, 0.78, 0.25)), lin((0.98, 0.78, 0.2)), z3, (0.6, 0.3, 0, 0), 0.8))
        if self.flowers:
            Fx = np.array([(f[0], f[1]) for f in self.flowers])
            h, gx, gz = self._wave(Fx[:, 0], Fx[:, 1], t)
            lily_white = (lin((0.99, 0.97, 0.95)), lin((0.98, 0.86, 0.89)), lin((0.94, 0.62, 0.74)))
            lily_pink = (lin((0.98, 0.88, 0.90)), lin((0.95, 0.60, 0.72)), lin((0.86, 0.32, 0.52)))
            for k, (x, z, sz, d, bud, yaw) in enumerate(self.flowers):
                Mf = T(x, 0.004 + h[k] * 0.8, z) @ Rx(-gz[k] * 0.4) @ Rz(gx[k] * 0.4) @ Ry(yaw + 0.05 * math.sin(t * 0.2 + k)) @ S(sz, sz, sz)
                pe, ce = self.flower_m["bud"][0] if bud else self.flower_m["lily"][d]
                it.append((pe, Mf, 1, *(lily_pink if k % 2 else lily_white), (k, 0, 0, 0), 1.0))
                it.append((ce, Mf, 6, lin((0.98, 0.82, 0.2)), lin((1.0, 0.66, 0.12)), z3, (0.55, 0.3, 0, 0), 1.0))
        return it

    def _pad_instances(self, t):
        h, gx, gz = self._wave(self.pad_arr[:, 0], self.pad_arr[:, 1], t)
        rows = [[] for _ in self.pad_m]
        for i, (x, z, r, rot, seed, age, dmg, var, yo) in enumerate(self.pads):
            dip = 0.0
            a = t - self.pad_hit.get(i, -99.0)
            if 0 <= a < 1.2:
                dip = -0.006 * math.exp(-a * 4) * math.cos(a * 18)
            M = T(x, h[i] * 0.9 + dip + yo, z) @ Rx(-gz[i] * 0.5) @ Rz(gx[i] * 0.5) @ Ry(rot) @ S(r, 1.0, r)
            rows[var].append(np.concatenate([M.T.ravel(), [seed, age, dmg, 0.0]]))
        beads = []
        for (pi, ang, fr, sz) in self.beads:
            x, z, r, rot = self.pads[pi][:4]
            a = ang + rot
            beads.append(T(x + math.cos(-a) * fr * r, h[pi] * 0.9 + 0.005 + sz * 0.3, z + math.sin(-a) * fr * r) @ S(sz, sz * 0.55, sz))
        return [np.asarray(r_, "f4") for r_ in rows], beads

    def _common(self, prog, G, t):
        sky = G.sky
        _set(prog, "sun_dir", tuple(map(float, self.sun)))
        _set(prog, "sun_E", tuple(float(c) * sky.k for c in sky.sun_E))
        _set(prog, "env_rot", float(sky.rot))
        _set(prog, "env_k", float(sky.k))
        _set(prog, "shc", np.asarray(sky.sh_world, "f4"))
        _set(prog, "time", float(t))
        _set(prog, "env", 0)
        _set(prog, "smap", 1)
        for i, k in enumerate(("w_diff", "w_nor", "w_rough", "w_ao", "b_diff", "b_nor", "b_arm")):
            _set(prog, k, 2 + i)

    def _draw_items(self, G, items, VP, cam, clip_y, LVP, glass):
        p = G.p_obj
        _set(p, "VP", _mat(VP))
        _set(p, "cam", tuple(map(float, cam)))
        _set(p, "clip_y", float(clip_y))
        _set(p, "LVP", _mat(LVP))
        _set(p, "inst", (0.0, 0.0, 0.0, 0.0))
        for (mm, M, mat, c1, c2, c3, pr, ao) in items:
            if mm.count == 0 or (mat == 5) != glass:
                continue
            _set(p, "M", _mat(M))
            _set(p, "Nm", np.ascontiguousarray(np.linalg.inv(M[:3, :3]), "f4"))
            _set(p, "mat", int(mat))
            _set(p, "c1", tuple(map(float, c1)))
            _set(p, "c2", tuple(map(float, c2)))
            _set(p, "c3", tuple(map(float, c3)))
            _set(p, "pr", tuple(map(float, pr)))
            _set(p, "ao", float(ao))
            mm.vao(p).render()

    def draw(self, ctx, t):
        target = ctx.get_target()
        W, H = target.get_width(), target.get_height()
        if self.gpu is None or (self.gpu.W, self.gpu.H) != (W, H):
            self.gpu = GPU(W, H)
            self.meshes = None
        G = self.gpu
        if self.meshes is None:
            self._build()
        g = G.g
        G.bind()
        g.disable(moderngl.CULL_FACE)
        g.disable(moderngl.BLEND)
        eye, tgt = self._cam(t)
        VP = self._vp(eye, tgt)
        VPr = VP @ np.diag([1.0, -1.0, 1.0, 1.0])
        items = self._items(t)
        rows, beads = self._pad_instances(t)
        z3, z4 = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 0.0)
        bead_items = [(self.meshes["bead"], M, 7, z3, z3, z3, z4, 1.0) for M in beads]
        for prog in (G.p_obj, G.p_pad, G.p_water, G.p_sky):
            self._common(prog, G, t)
        # 0. sun shadow map round the boat
        c = np.array([self.boat_pos[0] + 1.2, 0.0, self.boat_pos[2] + 0.6])
        LVP = ortho(6.5, 0.1, 40.0) @ look_at(c + self.sun * 15.0, c)
        G.sh_fbo.use()
        G.sh_fbo.clear(depth=1.0)
        g.enable(moderngl.DEPTH_TEST)
        _set(G.p_sh, "LVP", _mat(LVP))
        for (mm, M, *_r) in items + bead_items:
            if mm.count:
                _set(G.p_sh, "M", _mat(M))
                mm.vao(G.p_sh, True).render()
        _set(G.p_sh_pad, "LVP", _mat(LVP))
        for (vt, vu, vs), r in zip(self.pad_vaos, rows):
            if len(r):
                self.pad_buf.write(r.tobytes())
                vs.render(instances=len(r))
        # 1. reflection: sky, boat, lantern, flowers (pads lie flat on the water)
        G.refl.use()
        G.refl.clear(0, 0, 0, 1, depth=1.0)
        g.disable(moderngl.DEPTH_TEST)
        _set(G.p_sky, "invVP", _mat(np.linalg.inv(VPr)))
        G.vao_sky.render(moderngl.TRIANGLES, vertices=3)
        g.enable(moderngl.DEPTH_TEST)
        mirror_eye = eye * np.array([1.0, -1.0, 1.0])
        self._draw_items(G, items, VPr, mirror_eye, 0.0, LVP, False)
        g.enable(moderngl.BLEND)
        g.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
        self._draw_items(G, items, VPr, mirror_eye, 0.0, LVP, True)
        g.disable(moderngl.BLEND)
        # 2. main pass: objects, pads, water, then glass and rain beads
        G.ms.use()
        G.ms.clear(0, 0, 0, 1, depth=1.0)
        g.disable(moderngl.DEPTH_TEST)
        _set(G.p_sky, "invVP", _mat(np.linalg.inv(VP)))
        G.vao_sky.render(moderngl.TRIANGLES, vertices=3)
        g.enable(moderngl.DEPTH_TEST)
        self._draw_items(G, items, VP, eye, -10.0, LVP, False)
        p = G.p_pad
        _set(p, "VP", _mat(VP))
        _set(p, "cam", tuple(map(float, eye)))
        _set(p, "clip_y", -10.0)
        _set(p, "LVP", _mat(LVP))
        _set(p, "ao", 1.0)
        for (vt, vu, vs), r in zip(self.pad_vaos, rows):
            if len(r):
                self.pad_buf.write(r.tobytes())
                _set(p, "mat", 2)
                vt.render(instances=len(r))
                _set(p, "mat", 3)
                vu.render(instances=len(r))
        pw = G.p_water
        _set(pw, "VP", _mat(VP))
        _set(pw, "M", _mat(np.eye(4)))
        _set(pw, "Nm", np.eye(3, dtype="f4"))
        _set(pw, "cam", tuple(map(float, eye)))
        _set(pw, "size", (float(W), float(H)))
        _set(pw, "distort", 0.8)
        _set(pw, "boat_inv", _mat(np.linalg.inv(self._boat_m(t))))
        _set(pw, "boat_lb", (BOAT_L, BOAT_B))
        _set(pw, "LVP", _mat(LVP))
        dd = np.zeros((MAXD, 4), "f4")
        for i, d in enumerate(self.drops[-MAXD:]):
            dd[i] = d
        _set(pw, "drops", dd)
        _set(pw, "nd", len(self.drops[-MAXD:]))
        G.refl_t.use(9)
        _set(pw, "refl", 9)
        self.meshes["water"].vao(pw).render()
        g.enable(moderngl.BLEND)
        g.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
        self._draw_items(G, items, VP, eye, -10.0, LVP, True)
        self._draw_items(G, bead_items, VP, eye, -10.0, LVP, False)
        g.disable(moderngl.BLEND)
        g.disable(moderngl.DEPTH_TEST)
        g.copy_framebuffer(G.frame, G.ms)
        # 3. rain streaks and splashes
        sx = W / DW
        rows_s = []
        for (ti, x, z, kind, pi) in self.falling:
            y0 = 9.0 * (ti - t) + (0.3 if kind == 2 else 0.0)
            if y0 > 6.0:
                continue
            pts, w = self._to2d(np.array([[x, y0, z], [x, y0 + 0.5, z]]), eye, tgt)
            rows_s.append((pts[0, 0] * sx, pts[0, 1] * sx, pts[1, 0] * sx, pts[1, 1] * sx, 0.7 * sx * 8.0 / w[0], 0.07))
        for (t0, x, y, z, vx, vy, vz) in self.splash:
            a = t - t0
            if a < 0:
                continue
            yy = y + vy * a - 4.9 * a * a
            if yy < y - 0.005:
                continue
            p0 = np.array([x + vx * a, yy, z + vz * a])
            a2 = max(0.0, a - 0.02)
            p1 = np.array([x + vx * a2, y + vy * a2 - 4.9 * a2 * a2, z + vz * a2])
            pts, w = self._to2d(np.array([p0, p1]), eye, tgt)
            rows_s.append((pts[0, 0] * sx, pts[0, 1] * sx, pts[1, 0] * sx, pts[1, 1] * sx, 0.9 * sx * 8.0 / w[0], 0.35 * (1 - a / 0.6)))
        if rows_s:
            data = np.ascontiguousarray(np.asarray(rows_s, "f4")[:4096])
            G.inst.write(data.tobytes())
            G.frame.use()
            g.enable(moderngl.BLEND)
            g.blend_func = moderngl.ONE, moderngl.ONE
            _set(G.p_streak, "tsize", (float(W), float(H)))
            _set(G.p_streak, "tint", (0.9, 0.95, 1.0))
            G.vao_streak.render(moderngl.TRIANGLE_STRIP, instances=len(data))
            g.disable(moderngl.BLEND)
        # 4. bloom + tone map + read back
        G.frame_t.use(0)
        _set(G.p_bright, "src", 0)
        _set(G.p_bright, "thr", 3.0)
        G.q(G.p_bright, G.glow[0][1])
        for d in ((1.0 / G.qs[0], 0.0), (0.0, 1.0 / G.qs[1])):
            src, dst = (G.glow[0], G.glow[1]) if d[1] == 0.0 else (G.glow[1], G.glow[0])
            src[0].use(0)
            _set(G.p_blur, "src", 0)
            _set(G.p_blur, "dir", d)
            _set(G.p_blur, "sigma", 4.0)
            G.q(G.p_blur, dst[1])
        G.frame_t.use(0)
        G.glow[0][0].use(1)
        _set(G.p_final, "frame", 0)
        _set(G.p_final, "glow", 1)
        _set(G.p_final, "exposure", 0.62)
        _set(G.p_final, "seed", float(t * 37.0 % 101.0))
        G.q(G.p_final, G.out)
        data = bytearray(G.out.read(components=4, alignment=1))
        surf = cairo.ImageSurface.create_for_data(data, cairo.FORMAT_RGB24, W, H, W * 4)
        ctx.save()
        ctx.identity_matrix()
        ctx.set_source_surface(surf, 0, 0)
        ctx.set_operator(cairo.OPERATOR_SOURCE)
        ctx.paint()
        ctx.restore()
        surf.finish()

    def hud(self):
        return None


SCENES = {"rain_pond": RainPondReal}
