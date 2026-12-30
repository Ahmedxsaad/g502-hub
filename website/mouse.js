// The mouse on the page. The G502 (HERO, LIGHTSPEED, Proteus) is a real 3D model: heraSK's, public domain (CC0),
// split into its parts and packed for this page in 3d/. The G502 X family is Logitech's product photo, loaded
// from their server and never hosted here. Everything is in the app's picture of each mouse
// (g502hub/gui/photo.py): x to the right, y toward the hand, z up, 8.15 units in a millimetre.

const LOGITECH = (crop, file) => `https://resource.logitechg.com/c_crop,${crop}/c_scale,w_824/f_webp/content/dam/gaming/en/${file}`;
const MM = 8.15;
// Where each button is on the picture
const G502 = {
  size: [618, 1110], leds: 2, url: LOGITECH("x_730,y_130,w_1030,h_1850", "non-braid/hyjal-g502-hero/2025/g502-hero-mouse-top-angle-gallery-1.png"),
  spots: { G1: [236, 250], G2: [474, 250], G8: [142, 270], G7: [135, 400], G6: [90, 462], G5: [112, 540], G4: [136, 712], G9: [361, 547], Wheel: [355, 318], Tilt: [432, 322] },
};
const X = {
  size: [633, 1110], leds: 0, photo: true, url: LOGITECH("x_725,y_140,w_1055,h_1850", "products/g502x-lightspeed/gallery/g502-x-lightspeed-mouse-top-angle-black-gallery-1.png"),
  spots: { G1: [228, 250], G2: [496, 250], G8: [146, 196], G7: [114, 400], G6: [42, 525], G5: [84, 550], G4: [128, 710], G9: [365, 526], Wheel: [362, 298], Tilt: [437, 296] },
};
export const MICE = {   // the Proteus mice still have the older, rounded logo, and the Core its blue edge
  hero: { ...G502, cable: true }, lightspeed: G502, spectrum: { ...G502, cable: true, old: true }, core: { ...G502, cable: true, old: true, blue: true },
  x: X, xls: X, xplus: X,
};
// Where each part goes when the mouse comes apart: millimetres to the right, toward the hand, and up
const APART = { G1: [-5, -7, 17], G2: [6, -7, 17], G8: [-20, -9, 13], G7: [-20, -2, 9], G6: [-24, 2, 2], G5: [-22, 8, 7], G4: [-20, 15, 7], mode: [0, -2, 22], G9: [0, 5, 26], Wheel: [0, -15, 21], shell: [0, 17, 12], panel: [-7, 5, 10] };

const VERTEX = `#version 300 es
in vec4 position; in vec4 normal; in vec2 map; in vec2 shade;
uniform mat3 turn, part; uniform vec3 middle, moved, pivot; uniform float size, far, apart, unit; uniform vec2 at, view;
out vec3 n, seen, place; out vec2 uv; out float ao; flat out int what;
void main() {
  vec3 home = position.xyz * unit, p = part * (home - middle) + middle + moved, v = turn * (p - pivot) * size;
  n = turn * part * normal.xyz; uv = map; what = int(position.w + .5) / 256; place = home; seen = v; ao = mix(shade.x, shade.y, clamp(apart * 1.4, 0., 1.));
  float w = 1. - v.z / far;   // perspective around the mouse itself, wherever it is on the page
  gl_Position = vec4((vec2(at.x / view.x, 1. - at.y / view.y) * 2. - 1.) * w + vec2(v.x, -v.y) / view * 2., -v.z / 5000. * w, w);
}`;

const FRAGMENT = `#version 300 es
precision highp float;
in vec3 n, seen, place; in vec2 uv; in float ao; flat in int what;
uniform sampler2D grip, labels, flatmap;
uniform int kind; uniform float far, night, room, glow, sweep, old, blue, reach, press, alpha, shine;
uniform vec3 z0, z1, accent;
out vec4 color;

// ---- a photo studio: big soft lamps, whose reflections blur with the roughness of what they hit
float lamp(vec3 R, vec3 c, vec3 up, vec2 half_, float rough) {
  float d = dot(R, c); if (d <= .02) return 0.;
  vec3 u = normalize(cross(up, c)), v = cross(c, u); vec2 p = abs(vec2(dot(R, u), dot(R, v)) / d), b = vec2(.05 + rough * rough * 2.6);
  vec2 e = 1. - smoothstep(half_ - b, half_ + b, p); return e.x * e.y * smoothstep(.02, .3, d);
}
vec3 studio(vec3 R, float rough) {
  float s = sweep; vec3 c = vec3(0.);
  float white = mix(1., .5, night) * mix(1., .55, room);
  c += white * 3.6 * lamp(R, normalize(vec3(-.28 + s, -.62, .74)), vec3(1., 0., 0.), vec2(.34, .62), rough);                          // the big one above
  c += white * 2.3 * lamp(R, normalize(vec3(.72 + s, -.2, .52)), vec3(0., 1., .2), vec2(.13, .9), rough);                             // a strip on the right
  c += white * 1.5 * lamp(R, normalize(vec3(-.93 + s, .25, .3)), vec3(0., 1., .2), vec2(.12, .8), rough);                             // and on the left
  c += mix(vec3(.4, .42, .46) * mix(1.15, .22, smoothstep(-.7, .5, R.y)), vec3(.018, .021, .03), night);                               // the walls
  float a = .35 + .65 * room;                                                                                                         // at night, the mouse's own two colors
  c += night * a * (z0 * 4.6 * lamp(R, normalize(vec3(-.9, .16, .22)), vec3(0., 1., 0.), vec2(.3, 1.1), rough) + z1 * 4.6 * lamp(R, normalize(vec3(.88, -.1, .16)), vec3(0., 1., 0.), vec2(.3, 1.1), rough));
  return c;
}
vec3 around(vec3 N) {   // the same lamps, on something matte
  float white = mix(1., .42, night) * mix(1., .5, room);
  vec3 c = white * (1.5 * max(dot(N, normalize(vec3(-.28, -.62, .74))), 0.) + .5 * max(dot(N, normalize(vec3(.72, -.2, .52))), 0.)) + mix(vec3(.5, .52, .56), vec3(.03, .035, .05), night);
  return c + night * (.25 + .75 * room) * (z0 * 1.5 * max(dot(N, normalize(vec3(-.9, .16, .22))), 0.) + z1 * 1.5 * max(dot(N, normalize(vec3(.88, -.1, .16))), 0.));
}

// ---- the logo, drawn as geometry so it stays sharp at any size; 1 inside, 0 outside
float edge(float d) { return clamp(.5 - d / max(fwidth(d), .01), 0., 1.); }
float box(vec2 p, vec2 a, vec2 b) { vec2 q = abs(p - (a + b) * .5) - (b - a) * .5; return max(q.x, q.y); }
float line(vec2 p, vec2 a, vec2 b) { vec2 d = b - a; return length(p - a - d * clamp(dot(p - a, d) / dot(d, d), 0., 1.)); }
float logo(vec2 p) {
  p -= vec2(253.3, 754.);
  if (old > .5) {   // the older, rounded one
    p.x += 1.; float r = length(p), arc = p.x < 0. ? abs(r - 36.) : min(length(p - vec2(0., 36.)), line(p, vec2(0., -36.), vec2(35., -36.)));
    float seven = min(line(p, vec2(0., 0.), vec2(35., 0.)), line(p, vec2(35., 0.), vec2(35., 36.))) - 8.; vec2 k = p - vec2(4., 31.);
    float fill = max(box(p, vec2(4., 7.), vec2(27.5, 31.)), 23. - length(k));
    return edge(min(min(arc - 8., seven), fill));
  }
  float ring = max(abs(length(p) - 35.1) - 9.1, p.x), seven = min(box(p, vec2(.2, -7.7), vec2(39.7, 10.5)), box(p, vec2(21.4, -7.7), vec2(39.7, 31.7)));
  return edge(min(ring, seven));
}

float hash(vec3 p) { p = fract(p * .3183099 + .1); p *= 17.; return fract(p.x * p.y * p.z * (p.x + p.y + p.z)); }
vec3 bumps(vec3 N, vec2 t, vec3 map) {   // a normal map without stored tangents
  vec3 a = dFdx(seen), b = dFdy(seen), q = cross(b, N), r = cross(N, a); vec2 u = dFdx(t), v = dFdy(t);
  vec3 T = q * u.x + r * v.x, B = q * u.y + r * v.y; float s = inversesqrt(max(max(dot(T, T), dot(B, B)), 1e-12)); return normalize(T * s * map.x + B * s * map.y + N * map.z);
}

void main() {
  if (kind == 1) { float a = texture(flatmap, uv).r * alpha; a *= .72; color = vec4(vec3(.02, .03, .05) * a, a); return; }                      // the shadow on the table
  if (kind == 2) { vec2 p = uv * 2. - 1.; float d = dot(p, p); color = vec4(accent * alpha * pow(max(0., 1. - d), 3.), 0.); return; }  // light in the air around the lamps
  if (kind == 3) {                                                                                                                    // a photo, with a light passing over it
    vec4 c = texture(flatmap, uv); float band = uv.x * .9 + uv.y * .5 - shine * 2.4 + .5;
    c.rgb *= mix(1., .82, night) + .55 * exp(-band * band * 60.) + .06 * sweep; c.rgb += accent * glow * .16 * exp(-band * band * 40.);
    c.rgb += night * room * .1 * c.a * (z0 * (1. - uv.x) * (1. - uv.x) + z1 * uv.x * uv.x) * (.25 + c.g * 2.);
    color = vec4(min(c.rgb, 1.) * c.a, c.a) * alpha; return;
  }
  vec3 N = normalize(n), V = normalize(vec3(-seen.xy / far, 1. - seen.z / far)); if (dot(N, V) < 0. && !gl_FrontFacing) N = -N;
  vec3 base = vec3(.012), f0 = vec3(.04), light = vec3(0.); float rough = .4, a = 1., grain = 0., shade = ao;
  if (what == 0) { vec2 t = vec2(uv.x, 1. - uv.y); vec3 m = texture(grip, t).xyz * 2. - 1.; N = bumps(N, t, vec3(m.x, -m.y, m.z) * vec3(1.2, 1.2, 1.)); base = vec3(.0085, .0087, .0095); rough = .56; }       // rubber sides
  else if (what == 1) { base = vec3(.0098, .01, .0108); rough = .4; grain = 1.; }                                                    // the matte shell and main buttons
  else if (what == 2) { base = vec3(.003); rough = .17; }                                                                              // glossy black in between
  else if (what == 3) { float t = texture(labels, vec2(uv.x, 1. - uv.y)).r; base = mix(vec3(.0075), vec3(.2), t); rough = mix(.29, .5, t); }              // the small buttons and their names
  else if (what == 4) { base = vec3(0.); f0 = vec3(.5, .51, .53); rough = .3; }                                                       // the metal wheel
  else if (what == 5) { base = vec3(.045, .046, .049) * mix(1., .35, night); f0 = vec3(mix(.16, .035, night)); rough = .34; }                                                   // the grey panel
  else if (what == 6) { base = vec3(.01); light = z0 * 3.4; }                                                                         // the three DPI lights
  else if (what == 7) { base = vec3(.011); rough = .55; a = 1. - smoothstep(reach * .4, reach, uv.y); if (uv.y > 0.) { vec2 w = vec2(uv.x * 14., uv.y * 300.); float t = abs(fract(w.x + w.y) - .5) + abs(fract(w.x - w.y) - .5); base *= .55 + .8 * t; } }   // the cable
  else if (what == 8) { base = mix(vec3(.011), vec3(.01, .22, .62), blue); rough = .34; }                                             // the edge under the thumb
  if (grain > 0.) { vec3 q = floor(place * 2.2); float far_ = 1. - smoothstep(.35, 1.4, length(fwidth(place * 2.2)) * .35); N = normalize(N + (vec3(hash(q), hash(q + 7.), hash(q + 13.)) - .5) * .05 * far_); }

  float nv = clamp(dot(N, V), 0., 1.); vec3 R = reflect(-V, N);
  vec4 e = rough * vec4(-1., -.0275, -.572, .022) + vec4(1., .0425, 1.04, -.04); float k = min(e.x * e.x, exp2(-9.28 * nv)) * e.x + e.y;
  vec3 spec = f0 * (-1.04 * k + e.z) + (1.04 * k + e.w) * clamp(50. * f0.g, 0., 1.);
  float occ = clamp(pow(nv + shade, exp2(-16. * rough - 1.)) - 1. + shade, 0., 1.);
  vec3 c = base * around(N) * shade + studio(R, rough) * spec * occ;

  // Its lights, and what they throw on the plastic next to them
  vec2 d0 = (place.xy - vec2(134., 588.)) / 62., d1 = (place.xy - vec2(256., 754.)) / 92.; float on = what == 1 && place.y > 640. ? logo(place.xy) : 0.;
  c += (min(base, vec3(.02)) * 4. + .01) * mix(.62, 1.15, night) * (z0 * exp(-dot(d0, d0) * 2.8) * 2.2 + z1 * exp(-dot(d1, d1) * 2.6) * 1.7) * smoothstep(120., 200., place.z);
  if (on > 0.) c = mix(c, base * .6 + z1 * 3.4 + .05 * z1.g, on);
  c += light;

  c += accent * glow * (.05 + .5 * pow(1. - nv, 2.) + .1 * shade) * (1. - on);                                                        // a button that's picked
  c = c * 1.16; c = clamp(c * (2.51 * c + .03) / (c * (2.43 * c + .59) + .14), 0., 1.);                                                // film-like highlights
  c = pow(c, vec3(1. / 2.2)); color = vec4(c * a, a);
}`;

const linear = (c) => c.map((v) => v ** 2.2);
const image = (url, cross) => new Promise((done, failed) => { const i = new Image(); if (cross) i.crossOrigin = "anonymous"; i.onload = () => done(i); i.onerror = () => failed(new Error(`${url} didn’t load`)); i.src = url; });

// ------------------------------------------------------------------ drawing
const times = (a, b) => { const o = new Float32Array(9); for (let c = 0; c < 3; c++) for (let r = 0; r < 3; r++) o[c * 3 + r] = a[r] * b[c * 3] + a[3 + r] * b[c * 3 + 1] + a[6 + r] * b[c * 3 + 2]; return o; };
const apply = (m, [x, y, z]) => [0, 1, 2].map((r) => m[r] * x + m[3 + r] * y + m[6 + r] * z);
const turned = (axis, deg) => { const c = Math.cos(deg * Math.PI / 180), s = Math.sin(deg * Math.PI / 180); return new Float32Array({ x: [1, 0, 0, 0, c, s, 0, -s, c], y: [c, 0, -s, 0, 1, 0, s, 0, c], z: [c, s, 0, -s, c, 0, 0, 0, 1] }[axis]); };
const STILL = turned("x", 0), UNIT = 1 / 24;

export class Mouse {
  constructor(canvas) {
    this.canvas = canvas; this.quality = 1; this.places = {}; this.photos = {}; this.loads = {};
    const gl = this.gl = canvas.getContext("webgl2", { premultipliedAlpha: true, antialias: true, powerPreference: "low-power" });
    if (!gl) throw new Error("no WebGL");
    const program = this.program = gl.createProgram();
    for (const [type, code] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, FRAGMENT]]) {
      const shader = gl.createShader(type); gl.shaderSource(shader, code); gl.compileShader(shader); gl.attachShader(program, shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader));
    }
    ["position", "normal", "map", "shade"].forEach((name, i) => gl.bindAttribLocation(program, i, name));
    gl.linkProgram(program); if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program)); gl.useProgram(program);
    ["flatmap", "grip", "labels"].forEach((name, unit) => gl.uniform1i(gl.getUniformLocation(program, name), unit));
    gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LEQUAL);
    this.plate = this.shape(new Int16Array([[0, 0], [1, 0], [0, 1], [1, 1]].flatMap(([u, v]) => [u, v, 0, 0, 0, 127, -u, -v, 0, 0])), new Uint16Array([0, 2, 1, 1, 2, 3]));
  }

  set(name, ...v) {
    const at = this.places[name] ??= this.gl.getUniformLocation(this.program, name);
    if (v[0].length === 9) this.gl.uniformMatrix3fv(at, false, v[0]); else { v = v.flat(); this.gl[`uniform${v.length}f`](at, ...v); }
  }
  kind(k) { this.gl.uniform1i(this.places.kind ??= this.gl.getUniformLocation(this.program, "kind"), k); }

  shape(points, faces) {   // 20 bytes a point: place (3 short) + material, normal (4 byte), map (2 short), shade (2 byte)
    const gl = this.gl, vao = gl.createVertexArray(); gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, points, gl.STATIC_DRAW);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, faces, gl.STATIC_DRAW);
    [[4, gl.SHORT, false, 0], [4, gl.BYTE, true, 8], [2, gl.UNSIGNED_SHORT, true, 12], [2, gl.UNSIGNED_BYTE, true, 16]].forEach(([n, type, norm, at], i) => { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, n, type, norm, 20, at); });
    return { vao, count: faces.length };
  }

  picture(source, w, h) {
    const gl = this.gl, t = gl.createTexture(), sharp = gl.getExtension("EXT_texture_filter_anisotropic"); gl.activeTexture(gl.TEXTURE4); gl.bindTexture(gl.TEXTURE_2D, t); gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    if (w) gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, w, h, 0, gl.RED, gl.UNSIGNED_BYTE, source); else gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, source);
    gl.generateMipmap(gl.TEXTURE_2D); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    for (const wrap of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, wrap, w || source.crossOrigin ? gl.CLAMP_TO_EDGE : gl.REPEAT);
    if (sharp) gl.texParameterf(gl.TEXTURE_2D, sharp.TEXTURE_MAX_ANISOTROPY_EXT, 8);
    return t;
  }

  async model() {   // the 3D G502, once
    const [data, grip, labels] = await Promise.all([fetch("3d/g502.bin.gz").then((r) => { if (!r.ok) throw new Error("the 3D model didn’t load"); return new Response(r.body.pipeThrough(new DecompressionStream("gzip"))).arrayBuffer(); }), image("3d/grip.webp"), image("3d/labels.webp")]);
    const n = new DataView(data).getUint32(0, true), head = JSON.parse(new TextDecoder().decode(new Uint8Array(data, 4, n))), base = 4 + n, parts = {};
    for (const { name, verts, faces, at, idx, lo, hi } of head.parts) {
      const middle = lo.map((v, i) => (v + hi[i]) / 2); if (name === "Wheel") middle[0] = 356;
      parts[name] = { ...this.shape(new Uint8Array(data, base + at, verts * 20), new Uint16Array(data, base + idx, faces)), middle, top: hi[2], go: (APART[name] ?? [0, 0, 0]).map((v) => v * MM) };
    }
    const { w, h, pad, at } = head.shadow;
    return { parts, cable: cable(this, 351, 44, 52), pad, shadow: this.picture(new Uint8Array(data, base + at, w * h), w, h), grip: this.picture(grip), labels: this.picture(labels) };
  }

  load(name) {   // each photo, and the model, once; one that failed can be tried again
    const { photo, url } = MICE[name], key = photo ? url : "model";
    return this.loads[key] ??= (photo ? image(url, true).then((i) => { this.photos[url] = { front: this.picture(i), ...footprint(this, i) }; }) : this.model().then((m) => { this.three = m; })).catch((e) => { delete this.loads[key]; throw e; });
  }

  async show(name) {
    const info = MICE[name]; await this.load(name);
    Object.assign(this, { name, info });
    if (this.three) for (const [unit, t] of [[1, this.three.grip], [2, this.three.labels]]) { this.gl.activeTexture(this.gl.TEXTURE0 + unit); this.gl.bindTexture(this.gl.TEXTURE_2D, t); }
    this.set("pivot", info.size[0] / 2, 600, 120); this.set("old", +!!info.old); this.set("blue", +!!info.blue);
  }

  // look: x, y, h: where and how tall on the page; pitch, yaw, heading: degrees; apart: 0..1; wheel: degrees; parts: { G1: { down, glow, flip } };
  // z0, z1, accent: colors; night, room, shade, sweep: 0..1; reach: how much of the cable shows; shine: 0..1, a light passing over a photo
  draw(look, width = this.canvas.clientWidth, height = this.canvas.clientHeight) {
    const gl = this.gl, { info } = this, scale = Math.min(devicePixelRatio || 1, 2, Math.sqrt(5e6 / (width * height))) * this.quality, W = Math.round(width * scale), H = Math.round(height * scale);
    if (this.canvas.width !== W || this.canvas.height !== H) { this.canvas.width = W; this.canvas.height = H; }
    gl.viewport(0, 0, W, H); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    if (info.photo) look = { ...look, pitch: look.pitch * .32, yaw: look.yaw * .5, heading: look.heading * .55, h: look.h * .87 };   // a photo is flat: it only leans a little
    const size = look.h / info.size[1], far = look.h * 3, turn = times(times(turned("x", look.pitch), turned("y", look.yaw)), turned("z", look.heading));
    Object.assign(this, { look, turn, scaled: size, far });
    this.set("turn", turn); this.set("size", size); this.set("far", far); this.set("at", look.x, look.y); this.set("view", width, height); this.set("apart", look.apart);
    for (const k of ["z0", "z1", "accent"]) this.set(k, ...linear(look[k])); for (const k of ["night", "room", "sweep", "reach", "shine"]) this.set(k, look[k]);
    const put = (shape) => { gl.bindVertexArray(shape.vao); gl.drawElements(gl.TRIANGLES, shape.count, gl.UNSIGNED_SHORT, 0); };
    const map = (t) => { gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, t); };
    const plate = (x, y, z, w, h) => { this.set("part", new Float32Array([w, 0, 0, 0, h, 0, 0, 0, 1])); this.set("middle", 0, 0, 0); this.set("moved", x, y, z); put(this.plate); };
    this.set("unit", 1); this.set("glow", 0);
    if (info.photo) return this.drawPhoto(look, map, plate);

    const { parts, cable, shadow, pad } = this.three;
    if (look.shade > .01) { this.kind(1); this.set("alpha", look.shade); gl.depthMask(false); map(shadow); plate(-pad + 16, -pad + 30, -20, info.size[0] + 2 * pad, info.size[1] + 2 * pad); gl.depthMask(true); }
    this.kind(0); this.set("unit", UNIT);
    for (const [key, part] of Object.entries(parts)) {
      if (key === "cord" && !info.cable) continue;
      const { down = 0, glow = 0, flip = 0 } = look.parts?.[key] ?? {}; part.moved = part.go.map((v, i) => v * look.apart - (i === 2 ? down * 14 : 0));
      this.set("part", key === "Wheel" ? turned("x", look.wheel) : flip ? turned("y", flip) : STILL); this.set("middle", ...part.middle); this.set("moved", ...part.moved); this.set("glow", glow); put(part);
    }
    this.set("part", STILL); this.set("middle", 0, 0, 0); this.set("moved", 0, 0, 0); this.set("glow", 0);
    if (info.cable) put(cable);
    // the glow in the air over the two lights, stronger in the dark
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE); gl.depthMask(false); gl.disable(gl.DEPTH_TEST); this.kind(2); this.set("unit", 1);
    const facing = Math.max(0, turn[8]), air = .5 * look.night * facing;
    for (const [c, key, x, y, z, r] of [[look.z1, "shell", 256, 754, parts.shell.top, 165], [look.z0, "panel", 134, 588, 250, 105]]) {
      const [a, b, up] = parts[key].moved; this.set("accent", ...linear(c)); this.set("alpha", air); plate(x + a - r, y + b - r, z + up, r * 2, r * 2);
    }
    gl.disable(gl.BLEND); gl.depthMask(true); gl.enable(gl.DEPTH_TEST);
  }

  drawPhoto(look, map, plate) {
    const gl = this.gl, [w, h] = this.info.size; gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.disable(gl.DEPTH_TEST);
    const { front, shadow, pad } = this.photos[this.info.url];
    if (look.shade > .01) { this.kind(1); this.set("alpha", look.shade * .8); map(shadow); plate(-pad * w + 12, -pad * w + 34, 40, w * (1 + 2 * pad), h + 2 * pad * w); }
    map(front); this.kind(3); this.set("alpha", 1); this.set("glow", look.parts?.G9?.glow ?? 0); plate(0, 0, 100, w, h);
    gl.disable(gl.BLEND); gl.enable(gl.DEPTH_TEST);
  }

  spot(key, apart) {   // where a button is on the page right now, or would be that far apart
    const [x, y] = this.info.spots[key], part = this.info.photo ? null : this.three.parts[key === "Tilt" ? "G2" : key];
    const p = part ? [x, y, key === "Wheel" ? part.top : key === "Tilt" ? 290 : part.top - 14] : [x, y, 100], moved = !part ? [0, 0, 0] : apart === undefined ? part.moved ?? [0, 0, 0] : part.go.map((v) => v * apart);
    const v = apply(this.turn, [p[0] + moved[0] - this.info.size[0] / 2, p[1] + moved[1] - 600, p[2] + moved[2] - 120]).map((e) => e * this.scaled), w = 1 - v[2] / this.far;
    return [this.look.x + v[0] / w, this.look.y + v[1] / w];
  }
}

function footprint(mouse, img) {   // a photo's soft shadow
  const pad = .16, w = 160, h = Math.round(w * img.naturalHeight / img.naturalWidth), p = w * pad, c = Object.assign(document.createElement("canvas"), { width: w + 2 * p, height: h + 2 * p }), g = c.getContext("2d");
  Object.assign(g, { shadowColor: "#000", shadowBlur: 24, shadowOffsetX: 1000 }); g.drawImage(img, p - 1000, p, w, h);
  const px = g.getImageData(0, 0, c.width, c.height); return { pad, shadow: mouse.picture(Uint8Array.from({ length: c.width * c.height }, (_, i) => px.data[i * 4 + 3]), c.width, c.height) };
}

function cable(mouse, x, y, z) {   // out of the front, down to the table and away
  const n = 110, sides = 14, points = new DataView(new ArrayBuffer((n + 1) * (sides + 1) * 20)), faces = [];
  for (let i = 0; i <= n; i++) {
    const t = i / n, s = Math.min(1, t * 5), low = z * (1 - s * s * (3 - 2 * s)) + 15, px = x + Math.sin(t * 2.4) * 150 * t, py = y - t * 1290;
    for (let k = 0; k <= sides; k++) {
      const a = k / sides * 2 * Math.PI, o = (i * (sides + 1) + k) * 20, c = Math.cos(a), d = Math.sin(a);
      [px + c * 13, py, low + d * 13].forEach((v, e) => points.setInt16(o + e * 2, v / UNIT, true)); points.setInt16(o + 6, 7 * 256, true);
      [c, 0, d].forEach((v, e) => points.setInt8(o + 8 + e, v * 127)); points.setUint16(o + 12, k / sides * 65535, true); points.setUint16(o + 14, (t * .999 + .001) * 65535, true); points.setUint8(o + 16, 150 + 105 * Math.max(0, d)); points.setUint8(o + 17, 230);
      if (i < n && k < sides) { const q = i * (sides + 1) + k; faces.push(q, q + sides + 1, q + 1, q + 1, q + sides + 1, q + sides + 2); }
    }
  }
  return mouse.shape(points, new Uint16Array(faces));
}
