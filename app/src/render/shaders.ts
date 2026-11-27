/**
 * Shader sources for the AETHER rendering layer.
 *
 * Two backends, one visual language:
 *   - WGSL  → WebGPU (primary)
 *   - GLSL  → WebGL2 (automatic fallback)
 *
 * The rendering layer is deliberately dumb: it knows nothing about
 * semantics. It receives typed instance buffers (nodes, edges) produced by
 * the semantic engine and paints them. That separation is architectural law.
 */

export const NODE_STRIDE = 12 // floats per node instance
export const EDGE_STRIDE = 12 // floats per edge instance

/**
 * Node instance layout:
 *  0 x, 1 y, 2 radius, 3 alpha,
 *  4 r, 5 g, 6 b, 7 selected,
 *  8 phase, 9 shape, 10 angle, 11 glow
 */
export function pushNode(
  arr: Float32Array,
  i: number,
  x: number,
  y: number,
  radius: number,
  alpha: number,
  r: number,
  g: number,
  b: number,
  selected: number,
  phase: number,
  shape: number,
  angle: number,
  glow: number,
): void {
  const o = i * NODE_STRIDE
  arr[o] = x
  arr[o + 1] = y
  arr[o + 2] = radius
  arr[o + 3] = alpha
  arr[o + 4] = r
  arr[o + 5] = g
  arr[o + 6] = b
  arr[o + 7] = selected
  arr[o + 8] = phase
  arr[o + 9] = shape
  arr[o + 10] = angle
  arr[o + 11] = glow
}

/**
 * Edge instance layout:
 *  0 x0, 1 y0, 2 x1, 3 y1,
 *  4 width, 5 r, 6 g, 7 b,
 *  8 alpha, 9 phase, 10 hasArrow, 11 glow
 */
export function pushEdge(
  arr: Float32Array,
  i: number,
  x0: number,
  y0: number,
  x1: number,
  y1: number,
  width: number,
  r: number,
  g: number,
  b: number,
  alpha: number,
  phase: number,
  hasArrow: number,
  glow: number,
): void {
  const o = i * EDGE_STRIDE
  arr[o] = x0
  arr[o + 1] = y0
  arr[o + 2] = x1
  arr[o + 3] = y1
  arr[o + 4] = width
  arr[o + 5] = r
  arr[o + 6] = g
  arr[o + 7] = b
  arr[o + 8] = alpha
  arr[o + 9] = phase
  arr[o + 10] = hasArrow
  arr[o + 11] = glow
}

export interface RenderFrame {
  time: number
  camX: number
  camY: number
  zoom: number
  viewW: number
  viewH: number
  nodes: Float32Array<ArrayBuffer>
  nodeCount: number
  edges: Float32Array<ArrayBuffer>
  edgeCount: number
}

// ------------------------------------------------------------------ GLSL (WebGL2)

const GLSL_COMMON = `
float sdCircle(vec2 p){ return length(p) - 0.80; }
float sdHex(vec2 p){
  p = abs(p);
  float d = max(max(dot(p, vec2(0.8660254, 0.5)), dot(p, vec2(0.8660254, -0.5))), p.x);
  return d - 0.80;
}
float sdRoundBox(vec2 p, vec2 b, float r){
  vec2 q = abs(p) - b + r;
  return min(max(q.x, q.y), 0.0) + length(max(q, 0.0)) - r;
}
float sdDiamond(vec2 p){ p = abs(p); return (p.x + p.y - 0.86) * 0.70710678; }
float sdRing(vec2 p){ return abs(length(p) - 0.60) - 0.20; }
float sdCore(vec2 p){ return max(length(p) - 0.80, -(length(p) - 0.34)); }
float sdTri(vec2 p){
  float a = dot(vec2(0.5, 0.8660254), p - vec2(1.0, 0.0));
  float b = dot(vec2(0.5, -0.8660254), p - vec2(-0.5, 0.8660254));
  float c = dot(vec2(-1.0, 0.0), p - vec2(-0.5, -0.8660254));
  return max(max(a, b), c);
}
float shapeSdf(vec2 p, float shape){
  int s = int(shape + 0.5);
  if (s == 1) return sdHex(p);
  if (s == 2) return sdRoundBox(p, vec2(0.74), 0.16);
  if (s == 3) return sdDiamond(p);
  if (s == 4) return sdRing(p);
  if (s == 5) return sdCore(p);
  if (s == 6) return sdTri(p * 1.05);
  return sdCircle(p);
}
`

export const GLSL_NODE_VS = `#version 300 es
precision highp float;
layout(location = 0) in vec2 corner;
layout(location = 1) in vec4 a0;
layout(location = 2) in vec4 a1;
layout(location = 3) in vec4 a2;
uniform vec2 u_cam;
uniform vec2 u_viewport;
uniform float u_zoom;
uniform float u_time;
out vec2 v_local;
out vec4 v_color;
out float v_selected;
out float v_shape;
out float v_phase;
out float v_glow;
void main(){
  vec2 c = corner;
  float ang = a2.z;
  if (ang != 0.0){
    float s = sin(ang), k = cos(ang);
    c = vec2(c.x * k - c.y * s, c.x * s + c.y * k);
  }
  float radiusPx = max(a0.z * u_zoom, 1.7);
  vec2 world = vec2(a0.x, a0.y) + c * (radiusPx / u_zoom);
  vec2 screen = (world - u_cam) * u_zoom + u_viewport * 0.5;
  vec2 clip = vec2(screen.x / u_viewport.x * 2.0 - 1.0, 1.0 - screen.y / u_viewport.y * 2.0);
  gl_Position = vec4(clip, 0.0, 1.0);
  v_local = c;
  v_color = vec4(a1.rgb, a0.w);
  v_selected = a1.w;
  v_phase = a2.x;
  v_shape = a2.y;
  v_glow = a2.w;
}
`

export const GLSL_NODE_FS = `#version 300 es
precision highp float;
in vec2 v_local;
in vec4 v_color;
in float v_selected;
in float v_shape;
in float v_phase;
in float v_glow;
uniform float u_time;
out vec4 fragColor;
${GLSL_COMMON}
void main(){
  float d = shapeSdf(v_local, v_shape);
  float aa = 0.035;
  float mask = 1.0 - smoothstep(-aa, aa, d);
  float pulse = 0.5 + 0.5 * sin(u_time * 2.2 + v_phase * 6.2831853);
  vec3 col = v_color.rgb;
  float a = v_color.a * mask;

  // state glow halo
  float halo = (1.0 - smoothstep(-0.05, 0.34, d)) * v_glow * (0.45 + 0.55 * pulse);
  a = max(a, halo * 0.55);

  // selection / hover ring
  if (v_selected > 0.5){
    float ring = smoothstep(-0.02, 0.04, d) * (1.0 - smoothstep(0.12, 0.20, d));
    a = max(a, ring);
    col = mix(col, vec3(1.0), 0.18);
  }
  if (a <= 0.004) discard;
  fragColor = vec4(col, a);
}
`

export const GLSL_EDGE_VS = `#version 300 es
precision highp float;
layout(location = 0) in vec2 corner;
layout(location = 1) in vec4 a0;
layout(location = 2) in vec4 a1;
layout(location = 3) in vec4 a2;
uniform vec2 u_cam;
uniform vec2 u_viewport;
uniform float u_zoom;
uniform float u_time;
out vec2 v_uv;
out vec4 v_color;
out float v_phase;
out float v_dash;
void main(){
  vec2 sa = (vec2(a0.x, a0.y) - u_cam) * u_zoom + u_viewport * 0.5;
  vec2 sb = (vec2(a0.z, a0.w) - u_cam) * u_zoom + u_viewport * 0.5;
  vec2 delta = sb - sa;
  float len = max(length(delta), 1e-4);
  vec2 dir = delta / len;
  vec2 nrm = vec2(-dir.y, dir.x);
  float hw = max(a1.x * u_zoom * 0.5, 0.6);
  float t0 = corner.x * 0.5 + 0.5;
  float endTrim = a2.z > 0.5 ? clamp((14.0 * a1.x + 6.0) / len, 0.0, 0.5) : 0.0;
  float t = mix(t0, t0 * (1.0 - endTrim), a2.z);
  vec2 p = mix(sa, sb, t) + nrm * corner.y * hw + dir * (corner.x * hw * 0.5);
  vec2 clip = vec2(p.x / u_viewport.x * 2.0 - 1.0, 1.0 - p.y / u_viewport.y * 2.0);
  gl_Position = vec4(clip, 0.0, 1.0);
  v_uv = vec2(t0, corner.y);
  v_color = vec4(a1.rgb, a2.x);
  v_phase = a2.y;
  v_dash = a2.w;
}
`

export const GLSL_EDGE_FS = `#version 300 es
precision highp float;
in vec2 v_uv;
in vec4 v_color;
in float v_phase;
in float v_dash;
uniform float u_time;
out vec4 fragColor;
void main(){
  float across = abs(v_uv.y);
  float a = v_color.a * (1.0 - smoothstep(0.68, 1.0, across));
  if (v_dash > 0.5){
    float flow = 0.78 + 0.22 * sin(v_uv.x * 26.0 - u_time * 3.4 + v_phase * 6.2831853);
    a *= flow;
  }
  if (a <= 0.004) discard;
  fragColor = vec4(v_color.rgb, a);
}
`

// ------------------------------------------------------------------ WGSL (WebGPU)

export const WGSL_COMMON = `
fn sdCircle(p: vec2<f32>) -> f32 { return length(p) - 0.80; }
fn sdHex(p0: vec2<f32>) -> f32 {
  let p = abs(p0);
  return max(max(dot(p, vec2<f32>(0.8660254, 0.5)), dot(p, vec2<f32>(0.8660254, -0.5))), p.x) - 0.80;
}
fn sdRoundBox(p: vec2<f32>, b: vec2<f32>, r: f32) -> f32 {
  let q = abs(p) - b + r;
  return min(max(q.x, q.y), 0.0) + length(max(q, vec2<f32>(0.0))) - r;
}
fn sdDiamond(p0: vec2<f32>) -> f32 { let p = abs(p0); return (p.x + p.y - 0.86) * 0.70710678; }
fn sdRing(p: vec2<f32>) -> f32 { return abs(length(p) - 0.60) - 0.20; }
fn sdCore(p: vec2<f32>) -> f32 { return max(length(p) - 0.80, -(length(p) - 0.34)); }
fn sdTri(p: vec2<f32>) -> f32 {
  let a = dot(vec2<f32>(0.5, 0.8660254), p - vec2<f32>(1.0, 0.0));
  let b = dot(vec2<f32>(0.5, -0.8660254), p - vec2<f32>(-0.5, 0.8660254));
  let c = dot(vec2<f32>(-1.0, 0.0), p - vec2<f32>(-0.5, -0.8660254));
  return max(max(a, b), c);
}
fn shapeSdf(p: vec2<f32>, shape: f32) -> f32 {
  let s = i32(shape + 0.5);
  if (s == 1) { return sdHex(p); }
  if (s == 2) { return sdRoundBox(p, vec2<f32>(0.74), 0.16); }
  if (s == 3) { return sdDiamond(p); }
  if (s == 4) { return sdRing(p); }
  if (s == 5) { return sdCore(p); }
  if (s == 6) { return sdTri(p * 1.05); }
  return sdCircle(p);
}
`

export const WGSL_UNIFORMS = `
struct U {
  cam: vec2<f32>,
  viewport: vec2<f32>,
  zoom: f32,
  time: f32,
  pad0: f32,
  pad1: f32,
}
@group(0) @binding(0) var<uniform> u: U;
`

export const WGSL_NODE_SHADER = `
${WGSL_UNIFORMS}
struct VsIn {
  @location(0) corner: vec2<f32>,
  @location(1) a0: vec4<f32>,
  @location(2) a1: vec4<f32>,
  @location(3) a2: vec4<f32>,
}
struct VsOut {
  @builtin(position) pos: vec4<f32>,
  @location(0) local: vec2<f32>,
  @location(1) color: vec4<f32>,
  @location(2) misc: vec4<f32>,
}
@vertex
fn vs_main(in: VsIn) -> VsOut {
  var c = in.corner;
  let ang = in.a2.z;
  if (ang != 0.0) {
    let s = sin(ang);
    let k = cos(ang);
    c = vec2<f32>(c.x * k - c.y * s, c.x * s + c.y * k);
  }
  let radiusPx = max(in.a0.z * u.zoom, 1.7);
  let world = vec2<f32>(in.a0.x, in.a0.y) + c * (radiusPx / u.zoom);
  let screen = (world - u.cam) * u.zoom + u.viewport * 0.5;
  // WebGPU clip space is +Y up (same as WebGL): flip screen-space Y, otherwise
  // the whole universe renders mirrored about the vertical axis centre.
  let clip = vec2<f32>(screen.x / u.viewport.x * 2.0 - 1.0, 1.0 - screen.y / u.viewport.y * 2.0);
  var out: VsOut;
  out.pos = vec4<f32>(clip, 0.0, 1.0);
  out.local = c;
  out.color = vec4<f32>(in.a1.rgb, in.a0.w);
  out.misc = vec4<f32>(in.a1.w, in.a2.x, in.a2.y, in.a2.w);
  return out;
}
${WGSL_COMMON}
@fragment
fn fs_main(in: VsOut) -> @location(0) vec4<f32> {
  let d = shapeSdf(in.local, in.misc.z);
  let aa = 0.035;
  let mask = 1.0 - smoothstep(-aa, aa, d);
  let pulse = 0.5 + 0.5 * sin(u.time * 2.2 + in.misc.y * 6.2831853);
  var col = in.color.rgb;
  var a = in.color.a * mask;
  let halo = (1.0 - smoothstep(-0.05, 0.34, d)) * in.misc.w * (0.45 + 0.55 * pulse);
  a = max(a, halo * 0.55);
  if (in.misc.x > 0.5) {
    let ring = smoothstep(-0.02, 0.04, d) * (1.0 - smoothstep(0.12, 0.20, d));
    a = max(a, ring);
    col = mix(col, vec3<f32>(1.0), 0.18);
  }
  if (a <= 0.004) { discard; }
  return vec4<f32>(col, a);
}
`

export const WGSL_EDGE_SHADER = `
${WGSL_UNIFORMS}
struct VsIn {
  @location(0) corner: vec2<f32>,
  @location(1) a0: vec4<f32>,
  @location(2) a1: vec4<f32>,
  @location(3) a2: vec4<f32>,
}
struct VsOut {
  @builtin(position) pos: vec4<f32>,
  @location(0) uv: vec2<f32>,
  @location(1) color: vec4<f32>,
  @location(2) misc: vec4<f32>,
}
@vertex
fn vs_main(in: VsIn) -> VsOut {
  let sa = (vec2<f32>(in.a0.x, in.a0.y) - u.cam) * u.zoom + u.viewport * 0.5;
  let sb = (vec2<f32>(in.a0.z, in.a0.w) - u.cam) * u.zoom + u.viewport * 0.5;
  let delta = sb - sa;
  let len = max(length(delta), 1e-4);
  let dir = delta / len;
  let nrm = vec2<f32>(-dir.y, dir.x);
  let hw = max(in.a1.x * u.zoom * 0.5, 0.6);
  let t0 = in.corner.x * 0.5 + 0.5;
  let trim = select(0.0, clamp((14.0 * in.a1.x + 6.0) / len, 0.0, 0.5), in.a2.z > 0.5);
  let t = mix(t0, t0 * (1.0 - trim), in.a2.z);
  let p = mix(sa, sb, t) + nrm * in.corner.y * hw + dir * (in.corner.x * hw * 0.5);
  // Same Y flip as the node shader (clip space is +Y up).
  let clip = vec2<f32>(p.x / u.viewport.x * 2.0 - 1.0, 1.0 - p.y / u.viewport.y * 2.0);
  var out: VsOut;
  out.pos = vec4<f32>(clip, 0.0, 1.0);
  out.uv = vec2<f32>(t0, in.corner.y);
  out.color = vec4<f32>(in.a1.rgb, in.a2.x);
  out.misc = vec4<f32>(in.a2.y, in.a2.w, 0.0, 0.0);
  return out;
}
@fragment
fn fs_main(in: VsOut) -> @location(0) vec4<f32> {
  let across = abs(in.uv.y);
  var a = in.color.a * (1.0 - smoothstep(0.68, 1.0, across));
  if (in.misc.x > 0.5) {
    let flow = 0.78 + 0.22 * sin(in.uv.x * 26.0 - u.time * 3.4 + in.misc.y * 6.2831853);
    a = a * flow;
  }
  if (a <= 0.004) { discard; }
  return vec4<f32>(in.color.rgb, a);
}
`
