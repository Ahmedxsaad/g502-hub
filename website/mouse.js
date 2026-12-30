// The mouse on the page, in 3D. The shape and its moving parts are ours, measured by hand below. The
// surface is Logitech's product photo, laid over it: loaded from their server, never hosted here.

const LOGITECH = (crop, file) =>
  `https://resource.logitechg.com/c_crop,${crop}/c_scale,w_824/f_webp/content/dam/gaming/en/${file}`;
const MM = 8.15;   // photo pixels in a millimetre: a G502 is 132 mm long

// Everything is in the app's picture of each mouse (g502hub/gui/photo.py), `size` pixels.
// `heights`: how high the surface is, [x, y, mm]; `rails`: the same along the steep right side. `parts`: outline, how deep it goes (mm), and
// where it goes when the mouse comes apart (mm to the right, down and up).
export const MICE = {
  hero: {
    url: LOGITECH("x_730,y_130,w_1030,h_1850", "non-braid/hyjal-g502-hero/2025/g502-hero-mouse-top-angle-gallery-1.png"),
    size: [618, 1110], cable: [350, 168], hide: [[318, 0, 374, 160]],
    leds: [{ box: [112, 529, 41, 116], at: [132, 586], r: 80 }, { box: [202, 704, 98, 100], at: [251, 754], r: 130 }],
    heights: [
      [352, 165, 17], [352, 240, 24], [352, 420, 32], [352, 520, 35], [352, 600, 37], [352, 700, 38.5], [352, 800, 36], [352, 900, 30], [352, 1000, 20], [352, 1060, 11], [370, 1106, 4],
      [302, 84, 13], [170, 159, 13], [230, 200, 19], [170, 300, 23], [240, 350, 28], [160, 480, 27.5], [240, 500, 33], [200, 600, 34],
      [382, 62, 12], [450, 180, 18], [470, 350, 26], [470, 500, 31],
      [152, 172, 13], [109, 314, 17.5], [163, 300, 23], [114, 351, 19], [140, 450, 24], [88, 350, 13], [84, 404, 14], [175, 640, 33], [97, 440, 20], [125, 620, 26], [110, 530, 23],
      [83, 455, 16], [97, 600, 19], [121, 610, 24], [103, 640, 19], [126, 761, 21], [150, 768, 27], [74, 520, 9], [25, 640, 6], [14, 720, 5], [40, 795, 5.5], [82, 700, 9.5], [102, 790, 11], [62, 830, 6],
      [76, 876, 5], [177, 1015, 5], [253, 1090, 4], [480, 1070, 4], [560, 960, 4], [606, 820, 4], [250, 760, 37], [200, 700, 34], [170, 800, 26], [200, 880, 23], [250, 950, 22],
      [450, 700, 36], [540, 700, 28], [450, 850, 31], [540, 850, 20], [450, 1000, 15], [612, 740, 7], [572, 720, 20], [580, 790, 14]],
    rails: [[[520, 155, 12], [532, 190, 14.5], [541, 240, 17.5], [548, 300, 20], [552, 370, 22.2], [553, 440, 24], [552, 520, 25.5], [547, 586, 26.5], [555, 650, 24.5]], [[531, 155, 9], [552, 190, 9.6], [567, 240, 10], [576, 300, 10.5], [581, 370, 11], [582, 440, 11.4], [584, 520, 11.4], [594, 586, 10.4], [604, 650, 9]]],
    well: [317, 238, 393, 410], wheel: { x: [330, 381], y: 318, r: 12.6, up: 4.6, ribs: 24, slant: 0, tone: .46 },
    parts: {
      G1: { deep: 3, go: [-3, -4, 15], at: [236, 250], shape: [[170, 159], [302, 84], [304, 95], [300, 150], [297, 230], [298, 330], [302, 420], [309, 510], [317, 573], [182, 638], [176, 610], [165, 560], [157, 500], [161, 420], [163, 330], [167, 240]] },
      G2: { deep: 3, go: [3, -4, 15], at: [474, 250], shape: [[382, 62], [440, 94], [500, 135], [520, 155], [532, 190], [541, 240], [548, 300], [552, 370], [553, 440], [552, 520], [547, 586], [480, 566], [403, 541], [409, 500], [412, 440], [412, 370], [408, 290], [400, 200], [390, 130]] },
      G8: { deep: 3, go: [-10, -4, 17], at: [142, 270], shape: [[109, 314], [152, 172], [165, 163], [164, 250], [163, 300], [159, 332], [150, 331]] },
      G7: { deep: 3, go: [-10, 1, 14], at: [140, 390], shape: [[114, 351], [158, 339], [160, 400], [158, 480], [153, 502], [140, 450]] },
      mode: { deep: 3, go: [0, 0, 15], at: [358, 467], shape: [[330, 448], [386, 448], [386, 487], [330, 487]] },
      G9: { deep: 3, go: [0, 2, 21], at: [361, 547], shape: [[334, 517], [386, 517], [382, 570], [342, 581]] },
      G6: { deep: 9, go: [-15, -5, 4], at: [90, 420], shape: [[84, 404], [96, 396], [100, 420], [95, 422], [97, 438], [89, 438], [85, 445]] },
      G5: { deep: 10, go: [-15, 0, 4], at: [97, 525], shape: [[80, 457], [89, 439], [97, 439], [121, 610], [109, 611], [97, 599]] },
      G4: { deep: 10, go: [-15, 5, 4], at: [122, 698], shape: [[102, 639], [111, 626], [122, 625], [138, 700], [152, 768], [140, 777], [124, 761]] },
    },
    Tilt: [432, 322],
  },
  x: {
    url: LOGITECH("x_725,y_140,w_1055,h_1850", "products/g502x-lightspeed/gallery/g502-x-lightspeed-mouse-top-angle-black-gallery-1.png"),
    size: [633, 1110], hide: [], leds: [],
    heights: [
      [355, 45, 14], [360, 200, 24], [362, 400, 32], [362, 560, 36], [355, 700, 38], [355, 850, 34], [355, 980, 24], [355, 1060, 13], [345, 1088, 8],
      [298, 60, 13.5], [180, 96, 13], [165, 280, 23], [240, 300, 27], [130, 540, 28], [220, 560, 34], [122, 615, 28], [411, 38, 13], [500, 250, 23], [480, 480, 32],
      [142, 122, 12], [110, 274, 16], [79, 440, 18], [123, 527, 26], [90, 290, 12], [62, 460, 14], [57, 487, 9], [5, 730, 5], [17, 770, 5], [60, 650, 9], [90, 700, 11], [112, 800, 11], [90, 850, 5], [140, 935, 5], [170, 1000, 5], [230, 1050, 5],
      [66, 475, 15], [90, 602, 19], [104, 616, 24], [98, 636, 19], [140, 785, 21], [165, 784, 27], [220, 700, 35], [200, 860, 25], [260, 960, 22], [450, 700, 36], [560, 600, 27], [520, 850, 26], [480, 980, 18],
      [600, 900, 7], [555, 975, 8], [548, 860, 18], [530, 1010, 8], [460, 1070, 6]],
    rails: [[[528, 110, 12], [535, 128, 12.6], [556, 200, 15.8], [575, 290, 19], [588, 380, 21.4], [594, 465, 23], [586, 560, 22.6], [576, 650, 21.6], [562, 760, 20.6]], [[540, 110, 8.6], [552, 128, 8.8], [576, 200, 9.4], [596, 290, 9.9], [609, 380, 10], [614, 465, 9.9], [612, 560, 9.5], [619, 650, 8.7], [620, 760, 7.8]]],
    well: [321, 206, 401, 387], wheel: { x: [333, 391], y: 298, r: 13.6, up: 4.4, ribs: 58, slant: 2.6, tone: .3 },
    parts: {
      G1: { deep: 3, go: [-3, -4, 15], at: [228, 250], shape: [[180, 96], [298, 59], [300, 140], [302, 300], [303, 555], [122, 615], [130, 540], [145, 420], [160, 280], [173, 160]] },
      G2: { deep: 3, go: [3, -4, 15], at: [496, 250], shape: [[411, 38], [470, 68], [528, 110], [535, 128], [556, 200], [575, 290], [588, 380], [594, 465], [428, 517], [425, 400], [420, 250], [415, 140]] },
      G8: { deep: 3, go: [-10, -4, 17], at: [146, 196], shape: [[110, 274], [142, 122], [155, 112], [175, 99], [172, 140], [163, 210], [153, 281]] },
      G7: { deep: 3, go: [-10, 1, 14], at: [114, 400], shape: [[102, 311], [151, 288], [140, 380], [130, 470], [123, 527], [105, 500], [85, 470], [79, 440], [87, 380]] },
      mode: { deep: 3, go: [0, 0, 15], at: [364, 446], shape: [[345, 422], [383, 418], [385, 463], [345, 475]] },
      G9: { deep: 3, go: [0, 2, 21], at: [365, 526], shape: [[345, 507], [386, 497], [385, 545], [365, 556], [345, 552]] },
      G6: { deep: 6, go: [-13, -5, 4], at: [42, 525], shape: [[57, 487], [36, 505], [26, 570], [45, 562]] },
      G5: { deep: 10, go: [-15, 0, 4], at: [84, 550], shape: [[66, 470], [73, 471], [104, 618], [90, 602], [80, 550]] },
      G4: { deep: 10, go: [-15, 5, 4], at: [128, 710], shape: [[97, 634], [106, 623], [165, 786], [146, 787], [132, 776]] },
    },
    Tilt: [437, 296],
  },
};

const VERTEX = `#version 300 es
in vec3 position; in vec3 normal; in vec2 map; in float kind;
uniform mat3 turn, part; uniform vec3 middle, moved, pivot; uniform float size, far; uniform vec2 at, view;
out vec3 n, seen; out vec2 uv; flat out int what; out vec3 place;
void main() {
  vec3 p = part * (position - middle) + middle + moved;
  vec3 v = turn * (p - pivot) * size;
  n = turn * part * normal; uv = map; what = int(kind + .5); place = p; seen = v;
  float w = 1. - v.z / far;   // perspective around the mouse itself, wherever it is on the page
  gl_Position = vec4((vec2(at.x / view.x, 1. - at.y / view.y) * 2. - vec2(1., 1.)) * w + vec2(v.x, -v.y) / view * 2., -v.z / 4000. * w, w);
}`;

const FRAGMENT = `#version 300 es
precision highp float;
in vec3 n, seen, place; in vec2 uv; flat in int what;
uniform sampler2D photo, lit, soft;
uniform float reach, far, night, room, glow, sweep, shade, tone, ribs, slant;
uniform vec2 led0, led1, ledR, size2;
uniform vec3 z0, z1, accent;
out vec4 color;

float strip(float x, float at, float wide) { float d = (x - at) / wide; return exp(-d * d); }
void main() {
  if (what == 5) { float a = texture(soft, uv).r * shade; color = vec4(vec3(.03, .04, .06) * a, a); return; }

  vec3 N = normalize(n), V = normalize(vec3(-seen.xy / far, 1. - seen.z / far));
  vec3 base; float a = 1., gloss = .5, plastic = 1.;
  vec2 led = vec2(0.);
  if (what <= 1) {          // the photo, on the body (0) or on a button (1)
    vec4 c = texture(photo, uv); base = c.rgb;
    if (what == 0) { a = c.a; led = texture(lit, uv).rg; }
    vec2 d = 1.3 / size2;   // its small dents and seams
    float l = dot(texture(photo, uv - vec2(d.x, 0.)).rgb - texture(photo, uv + vec2(d.x, 0.)).rgb, vec3(.33));
    float t = dot(texture(photo, uv - vec2(0., d.y)).rgb - texture(photo, uv + vec2(0., d.y)).rgb, vec3(.33));
    if (gl_FrontFacing) N = normalize(N + vec3(l, t, 0.) * -.9 * step(.99, c.a));
    else base = vec3(.05, .055, .065) + accent * .5 * glow;
  } else if (what == 2) { base = vec3(.06, .063, .07); gloss = .35; }                        // sides
  else if (what == 3) {     // the wheel: uv is (across, around)
    float r = fract(uv.y * ribs + uv.x * slant), across = abs(uv.x - .5) * 2., rim = smoothstep(.84, .88, across);
    float tooth = smoothstep(.0, .16, r) * smoothstep(1., .72, r);
    base = mix(vec3(mix(tone * .22, tone, tooth)), vec3(slant > 0. ? .62 : tone * .8), rim); gloss = mix(.55, 1.3, rim); if (across > 1.3) { base = vec3(.07); gloss = .3; }
    N = normalize(N + vec3(0., (tooth - .5) * .25 * (1. - rim), 0.));
  } else { base = vec3(.085, .088, .095) * (.75 + .25 * step(.5, fract(uv.y * 40.))); gloss = .25; a = 1. - smoothstep(reach * .4, reach, uv.y); }   // the cable
  if (!gl_FrontFacing) N = -N;
  if (a < .02) discard;

  // A small photo studio: a soft key light, and two long lamps whose reflections slide as it turns
  vec3 R = reflect(-V, N);
  float key = max(dot(N, normalize(vec3(-.35, -.6, .72))), 0.), fresnel = .05 + .6 * pow(1. - max(dot(N, V), 0.), 4.);
  float lamps = strip(R.x, -.46 + sweep, .13) * smoothstep(-.35, .35, R.z) * smoothstep(.75, -.3, R.y) + .55 * strip(R.x, .62 + sweep, .1) * smoothstep(-.2, .5, R.z);
  float top = strip(R.y, -.62, .16) * smoothstep(.95, .2, abs(R.x));
  vec3 c = base * (mix(.62, .5, night) + mix(.72, .66, night) * key);
  c += vec3(.95, .97, 1.) * (lamps * .17 + top * .12) * gloss * (1. + fresnel * 3.) * mix(1., .8, night);
  c += vec3(.5, .54, .6) * fresnel * .16 * (1. - night);

  // At night the two lights color the room, and the room colors the edges
  vec3 around = z0 * pow(max(dot(N, normalize(vec3(-.86, .35, .05))), 0.), 3.4) + z1 * pow(max(dot(N, normalize(vec3(.88, -.3, .02))), 0.), 3.4);
  c += around * night * mix(.4, .72, room);
  c += (z0 * strip(R.x, -.75, .22) + z1 * strip(R.x, .8, .22)) * gloss * room * .3;

  // Its own two lights, and what they throw on the plastic around them
  vec2 p = place.xy, d0 = (p - led0) / ledR.x, d1 = (p - led1) / ledR.y;
  c += (z0 * exp(-dot(d0, d0) * 3.) + z1 * exp(-dot(d1, d1) * 3.)) * (what == 2 ? .15 : .36);
  c = mix(c, min(z0 * 1.06 + .12 * max(z0.r, max(z0.g, z0.b)), 1.), led.x);
  c = mix(c, min(z1 * 1.06 + .12 * max(z1.r, max(z1.g, z1.b)), 1.), led.y);

  if (what == 2) c += accent * glow * (.4 + .85 * key + fresnel);                      // a part that's picked glows along its sides
  else if (what == 1 || what == 3) c += accent * glow * (.1 + .5 * fresnel);
  if (what != 4) a = clamp((a - .5) / max(fwidth(a), .001) + .5, 0., 1.);
  color = vec4(min(c, 1.) * a, a);
}`;

// ------------------------------------------------------------------ shapes
function surface(points, [width, height]) {   // the smooth sheet through all the points (a thin plate spline)
  const n = points.length, m = n + 3, A = Array.from({ length: m }, () => new Float64Array(m + 1));
  const bend = (dx, dy) => { const r = (dx * dx + dy * dy) / 1e4; return r ? r * Math.log(r) : 0; };
  points.forEach(([x, y, z], i) => {
    points.forEach(([u, v], j) => { A[i][j] = bend(x - u, y - v); });
    A[i][i] += .05; A[i][n] = A[n][i] = 1; A[i][n + 1] = A[n + 1][i] = x / 100; A[i][n + 2] = A[n + 2][i] = y / 100; A[i][m] = z * MM;
  });
  for (let c = 0; c < m; c++) {
    let best = c; for (let r = c + 1; r < m; r++) if (Math.abs(A[r][c]) > Math.abs(A[best][c])) best = r;
    [A[c], A[best]] = [A[best], A[c]];
    for (let r = 0; r < m; r++) if (r !== c) { const f = A[r][c] / A[c][c]; if (f) for (let k = c; k <= m; k++) A[r][k] -= f * A[c][k]; }
  }
  const w = A.map((row, i) => row[m] / row[i]);
  const exact = (x, y) => { let z = w[n] + w[n + 1] * x / 100 + w[n + 2] * y / 100; for (let i = 0; i < n; i++) z += w[i] * bend(x - points[i][0], y - points[i][1]); return Math.max(2 * MM, z); };
  const g = 8, edge = 40, nx = Math.ceil((width + edge * 2) / g) + 2, ny = Math.ceil((height + edge * 2) / g) + 2, grid = new Float32Array(nx * ny);   // worked out once, then read
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) grid[j * nx + i] = exact(i * g - edge, j * g - edge);
  return (x, y) => {
    const u = Math.min(nx - 1.001, Math.max(0, (x + edge) / g)), v = Math.min(ny - 1.001, Math.max(0, (y + edge) / g)), i = u | 0, j = v | 0, a = u - i, b = v - j, o = j * nx + i;
    return (grid[o] * (1 - a) + grid[o + 1] * a) * (1 - b) + (grid[o + nx] * (1 - a) + grid[o + nx + 1] * a) * b;
  };
}
const slope = (z) => (x, y) => { const a = z(x - 9, y) - z(x + 9, y), b = z(x, y - 9) - z(x, y + 9), l = Math.hypot(a, b, 18); return [a / l, b / l, 18 / l]; };
const inside = (shape, x, y) => {
  let hit = false;
  for (let i = 0, j = shape.length - 1; i < shape.length; j = i++) { const [a, b] = shape[i], [c, d] = shape[j]; if (b > y !== d > y && x < (c - a) * (y - b) / (d - b) + a) hit = !hit; }
  return hit;
};
const within = (shape, x, y) => {   // how far inside the outline, below zero outside
  let best = 1e9;
  for (let i = 0, j = shape.length - 1; i < shape.length; j = i++) {
    const [a, b] = shape[j], dx = shape[i][0] - a, dy = shape[i][1] - b, t = Math.min(1, Math.max(0, ((x - a) * dx + (y - b) * dy) / (dx * dx + dy * dy)));
    best = Math.min(best, Math.hypot(x - a - dx * t, y - b - dy * t));
  }
  return inside(shape, x, y) ? best : -best;
};
class Mesh {
  constructor() { this.points = []; this.faces = []; }
  add(p, n, u, v, kind) { this.points.push(...p, ...n, u, v, kind); return this.points.length / 9 - 1; }
  band(a, b, closed = true) { const n = a.length; for (let i = 0; i < (closed ? n : n - 1); i++) { const j = (i + 1) % n; this.faces.push(a[i], b[i], a[j], a[j], b[i], b[j]); } }
}
function along(shape, step) {   // the outline, with points close enough together to bend
  const out = [];
  shape.forEach(([x, y], i) => { const [u, v] = shape[(i + 1) % shape.length], n = Math.max(1, Math.round(Math.hypot(u - x, v - y) / step)); for (let k = 0; k < n; k++) out.push([x + (u - x) * k / n, y + (v - y) * k / n]); });
  return out;
}
const evenly = (line) => line.slice(1).flatMap((b, i) => { const a = line[i], n = Math.max(1, Math.round((b[1] - a[1]) / 32)); return Array.from({ length: n + (i === line.length - 2) }, (_, k) => a.map((v, e) => v + (b[e] - v) * k / n)); });
const outward = (line) => {
  let area = 0; line.forEach(([x, y], i) => { const [u, v] = line[(i + 1) % line.length]; area += x * v - u * y; });
  return line.map((_, i) => { const n = line.length, a = line[(i + n - 1) % n], b = line[(i + 1) % n], dx = b[0] - a[0], dy = b[1] - a[1], l = (Math.hypot(dx, dy) || 1) * Math.sign(area); return [dy / l, -dx / l]; });
};

function button(info, part, z, up) {   // a plate with rounded edges and real sides
  const m = new Mesh(), [w, h] = info.size, thin = part.deep > 5, line = along(part.shape, 11), out = outward(line);
  const cx = line.reduce((s, p) => s + p[0], 0) / line.length, cy = line.reduce((s, p) => s + p[1], 0) / line.length, rings = [];
  for (const [inset, drop, lean] of [[0, 7, 1.6], [thin ? .5 : 1.6, 2.5, .8], [thin ? 1.2 : 4.5, 0, .1]])
    rings.push(line.map(([x, y], i) => { const X = x - out[i][0] * inset, Y = y - out[i][1] * inset, n = up(X, Y), v = [n[0] + out[i][0] * lean, n[1] + out[i][1] * lean, n[2]], l = Math.hypot(...v); return m.add([X, Y, z(X, Y) - drop], v.map((e) => e / l), X / w, Y / h, 1); }));
  for (const s of [.78, .52, .26, 0]) rings.push(line.map(([x, y]) => { const X = cx + (x - cx) * s, Y = cy + (y - cy) * s; return m.add([X, Y, z(X, Y)], up(X, Y), X / w, Y / h, 1); }));
  for (let i = 0; i + 1 < rings.length; i++) m.band(rings[i], rings[i + 1]);
  const sides = [7, 7 + part.deep * MM].map((drop) => line.map(([x, y], i) => m.add([x, y, z(x, y) - drop], [...out[i], 0], 0, 0, 2)));
  m.band(sides[1], sides[0]);
  m.band(sides[1], [...line].map(() => m.add([cx, cy, z(cx, cy) - 7 - part.deep * MM], [0, 0, -1], 0, 0, 2)));
  return { mesh: m, middle: [cx, cy, z(cx, cy) - part.deep * MM / 2] };
}

function body(info, z, up, alpha, aw, ah) {
  const m = new Mesh(), [w, h] = info.size, step = 4.5, nx = Math.ceil(w / step) + 1, ny = Math.ceil(h / step) + 1, ids = [];
  const [l, t, r, b] = info.well, k = aw / w;
  const shapes = Object.values(info.parts).map(({ shape }) => ({ shape, box: [0, 1].map((e) => [Math.min(...shape.map((p) => p[e])) - 7, Math.max(...shape.map((p) => p[e])) + 7]) }));
  const recess = (x, y) => { let deep = 0; for (const { shape, box: [[l, r], [t, b]] } of shapes) if (x > l && x < r && y > t && y < b) deep = Math.max(deep, Math.min(1, Math.max(0, (within(shape, x, y) + 6) / 8)) * 17); return deep; };
  const solid = (x, y) => alpha[Math.min(ah - 1, Math.max(0, Math.round(y * k))) * aw + Math.min(aw - 1, Math.max(0, Math.round(x * k)))] > .5;
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) {
    const x = Math.min(w, i * step), y = Math.min(h, j * step);   // under each button, a recess
    const hole = x > l + 4 && x < r - 4 && y > t + 4 && y < b - 4 ? 70 : recess(x, y);
    ids.push(m.add([x, y, z(x, y) - hole], up(x, y), x / w, y / h, 0));
  }
  for (let j = 0; j + 1 < ny; j++) for (let i = 0; i + 1 < nx; i++) {
    const x = i * step, y = j * step; if (![0, step].some((a) => [0, step].some((c) => solid(x + a, y + c)))) continue;
    const a = ids[j * nx + i], q = ids[j * nx + i + 1], c = ids[(j + 1) * nx + i], d = ids[(j + 1) * nx + i + 1]; m.faces.push(a, c, q, q, c, d);
  }
  // From the outline down to the table: walk around the mouse, then round it under
  const g = 4, gw = Math.ceil(w / g) + 2, gh = Math.ceil(h / g) + 2, on = (i, j) => i > 0 && j > 0 && i < gw - 1 && j < gh - 1 && solid((i - 1) * g, (j - 1) * g);
  let start; for (let j = gh - 2; j > 0 && !start; j--) for (let i = 1; i < gw - 1; i++) if (on(i, j)) { start = [i, j]; break; }
  const D = [[1, 0], [1, 1], [0, 1], [-1, 1], [-1, 0], [-1, -1], [0, -1], [1, -1]]; let [i, j] = start, dir = 0, line = [];
  for (let n = 0; n < 6000; n++) {
    line.push([(i - 1) * g, (j - 1) * g]); let moved = false;
    for (let s = 0; s < 8; s++) { const d = (dir + 5 + s) % 8, [a, c] = D[d]; if (on(i + a, j + c)) { i += a; j += c; dir = d; moved = true; break; } }
    if (!moved || (i === start[0] && j === start[1])) break;
  }
  for (let pass = 0; pass < 3; pass++) line = line.map((p, q) => { const a = line[(q + line.length - 1) % line.length], c = line[(q + 1) % line.length]; return [(a[0] + 2 * p[0] + c[0]) / 4, (a[1] + 2 * p[1] + c[1]) / 4]; });
  line = line.filter((_, q) => q % 2 === 0);
  const out = outward(line), rings = [[-1.5, 1, .35], [-1, .72, .1], [-6, .3, -.35], [-20, 0, -.8]].map(([push, high, tip]) =>
    line.map(([x, y], q) => m.add([x + out[q][0] * push, y + out[q][1] * push, z(x, y) * high], [out[q][0], out[q][1], tip], 0, 0, 2)));
  for (let q = 0; q + 1 < rings.length; q++) m.band(rings[q + 1], rings[q]);
  m.band(line.map(() => m.add([w / 2, h * .55, 0], [0, 0, -1], 0, 0, 2)), rings[3]);
  return m;
}

function wheel({ x: [a, b], r }) {
  const m = new Mesh(), R = r * MM, c = (a + b) / 2, n = 96, rings = [[-.5, 0], [-.5, .66], [0, .7], [0, .93], [.05, .985], [.1, 1], [.5, 1.012], [.9, 1], [.95, .985], [1, .93], [1, .7], [1.5, .66], [1.5, 0]];
  const made = rings.map(([u, s], q) => Array.from({ length: n + 1 }, (_, i) => {
    const t = i / n * 2 * Math.PI, side = q < 4 ? -1 : q > 8 ? 1 : (u - .5) * .5; const l = Math.hypot(side, 1);
    return m.add([a + (b - a) * Math.min(.97, Math.max(.03, u)) - c, Math.cos(t) * R * s, Math.sin(t) * R * s], [side / l, Math.cos(t) / l, Math.sin(t) / l], u, i / n, 3);
  }));
  for (let q = 0; q + 1 < made.length; q++) m.band(made[q], made[q + 1], false);
  return m;
}

function cable([x, y], z) {   // out of the front, down to the table and away
  const m = new Mesh(), path = [], n = 90, top = z(x, y) * .62;
  for (let i = 0; i <= n; i++) { const t = i / n, s = t * t * (3 - 2 * t); path.push([x + Math.sin(t * 2.6) * 170 * t, y + 26 - t * 2100, top * (1 - Math.min(1, s * 2.4)) + 15]); }
  const made = path.map(([px, py, pz], i) => Array.from({ length: 13 }, (_, k) => {
    const t = k / 12 * 2 * Math.PI, ribbed = i < 8 ? 21 - (i % 2) * 5 : 13; return m.add([px + Math.cos(t) * ribbed, py, pz + Math.sin(t) * ribbed], [Math.cos(t), 0, Math.sin(t)], k / 12, i / n, 4);
  }));
  for (let i = 0; i < n; i++) m.band(made[i], made[i + 1], false);
  return m;
}

function blur(src, w, h, r) {   // two box passes, close to a gaussian and quick
  let a = src;
  for (let pass = 0; pass < 2; pass++) for (const [n, lines, step, next] of [[w, h, 1, w], [h, w, w, 1]]) {
    const b = new Float32Array(a.length);
    for (let line = 0; line < lines; line++) {
      const o = line * next; let sum = 0;
      for (let i = -r; i <= r; i++) sum += a[o + Math.min(n - 1, Math.max(0, i)) * step];
      for (let i = 0; i < n; i++) { b[o + i * step] = sum / (2 * r + 1); sum += a[o + Math.min(n - 1, i + r + 1) * step] - a[o + Math.max(0, i - r) * step]; }
    }
    a = b;
  }
  return a;
}

// The photo with its lights off and the places under the parts painted dark, and a mask for each light
function prepare(img, info) {
  const w = img.naturalWidth, h = img.naturalHeight, k = w / info.size[0], make = () => Object.assign(document.createElement("canvas"), { width: w, height: h });
  const whole = make(), g = whole.getContext("2d", { willReadFrequently: true }); g.drawImage(img, 0, 0);
  for (const [a, b, c, d] of info.hide) g.clearRect(a * k, b * k, (c - a) * k, (d - b) * k);
  const all = g.getImageData(0, 0, w, h), px = all.data, lit = new Uint8Array(w * h * 4);
  info.leds.forEach(({ box }, zone) => {   // same maths as the app
    const [x0, y0, bw, bh] = box.map((v) => Math.round(v * k)); let peak = 1e-6;
    const each = (f) => { for (let y = y0; y < y0 + bh; y++) for (let x = x0; x < x0 + bw; x++) f((y * w + x) * 4); };
    each((o) => { peak = Math.max(peak, px[o] / 255, px[o + 1] / 255, px[o + 2] / 255); });
    each((o) => {
      const r = px[o] / 255, gr = px[o + 1] / 255, b = px[o + 2] / 255, mx = Math.max(r, gr, b), mn = Math.min(r, gr, b), sat = mx ? (mx - mn) / mx : 0;
      if (b - Math.max(r, gr) * .55 <= .05) return;
      const s = Math.min(1, Math.max(0, (sat - .18) / .35)) * Math.min(1, Math.max(0, (mx - .08) / .3)), off = (mx * .28 + .05) * s;
      px[o] = (r * (1 - s) + off * .94) * 255; px[o + 1] = (gr * (1 - s) + off * .98) * 255; px[o + 2] = (b * (1 - s) + off) * 255; lit[o + zone] = Math.min(1, s * (.55 + .45 * mx / peak)) * 255;
    });
  });
  g.putImageData(all, 0, 0);
  const sw = w >> 1, sh = h >> 1, alpha = new Float32Array(sw * sh);
  for (let y = 0; y < sh; y++) for (let x = 0; x < sw; x++) alpha[y * sw + x] = px[(y * 2 * w + x * 2) * 4 + 3] / 255;
  // The body is drawn from a copy where the parts are gone; the parts keep the whole photo
  const rest = make(), r = rest.getContext("2d"); r.drawImage(whole, 0, 0); r.globalCompositeOperation = "source-atop"; r.fillStyle = "#08090b"; r.strokeStyle = "#08090b"; r.lineWidth = 3 * k; r.lineJoin = "round";
  const [a, b, c, d] = info.well, holes = [[[a, b], [c, b], [c, d], [a, d]], ...Object.values(info.parts).map((p) => p.shape)];
  for (const s of holes) { r.beginPath(); s.forEach(([x, y], i) => r[i ? "lineTo" : "moveTo"](x * k, y * k)); r.closePath(); r.fill(); r.stroke(); }
  const pad = 40, mw = 140 + pad * 2, mh = Math.round(140 * h / w) + pad * 2, small = new Float32Array(mw * mh);   // its shadow
  for (let y = 0; y < mh - pad * 2; y++) for (let x = 0; x < 140; x++) small[(y + pad) * mw + x + pad] = alpha[Math.floor(y / (mh - pad * 2) * sh) * sw + Math.floor(x / 140 * sw)];
  const shadow = Uint8Array.from(blur(small, mw, mh, 13), (v) => v * 255);
  return { w, h, whole, rest, lit, alpha, sw, sh, shadow, mw, mh, pad: pad / 140 * info.size[0] };
}

const loaded = {};
const load = (name) => loaded[name] ??= new Promise((done, failed) => {
  const img = new Image(); img.crossOrigin = "anonymous";
  img.onload = () => { try { done(prepare(img, MICE[name])); } catch (error) { failed(error); } };
  img.onerror = () => failed(new Error("the photo didn’t load"));
  img.src = MICE[name].url;
});

// ------------------------------------------------------------------ drawing
const times = (a, b) => { const o = new Float32Array(9); for (let c = 0; c < 3; c++) for (let r = 0; r < 3; r++) o[c * 3 + r] = a[r] * b[c * 3] + a[3 + r] * b[c * 3 + 1] + a[6 + r] * b[c * 3 + 2]; return o; };
const apply = (m, [x, y, z]) => [0, 1, 2].map((r) => m[r] * x + m[3 + r] * y + m[6 + r] * z);
const rad = Math.PI / 180, about = {
  x: (d) => { const c = Math.cos(d * rad), s = Math.sin(d * rad); return new Float32Array([1, 0, 0, 0, c, s, 0, -s, c]); },
  y: (d) => { const c = Math.cos(d * rad), s = Math.sin(d * rad); return new Float32Array([c, 0, -s, 0, 1, 0, s, 0, c]); },
  z: (d) => { const c = Math.cos(d * rad), s = Math.sin(d * rad); return new Float32Array([c, s, 0, -s, c, 0, 0, 0, 1]); },
};
const STILL = about.x(0);

export class Mouse {
  constructor(canvas) {
    this.canvas = canvas;
    const gl = this.gl = canvas.getContext("webgl2", { premultipliedAlpha: true, antialias: true, powerPreference: "low-power" });
    if (!gl) throw new Error("no WebGL");
    const program = this.program = gl.createProgram();
    for (const [type, code] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, FRAGMENT]]) {
      const shader = gl.createShader(type); gl.shaderSource(shader, code); gl.compileShader(shader); gl.attachShader(program, shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader));
    }
    ["position", "normal", "map", "kind"].forEach((name, i) => gl.bindAttribLocation(program, i, name));
    gl.linkProgram(program); if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(program)); gl.useProgram(program);
    ["photo", "lit", "soft"].forEach((name, unit) => gl.uniform1i(gl.getUniformLocation(program, name), unit));
    gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LEQUAL); this.places = {}; this.shown = {}; this.quality = 1;
  }

  set(name, ...v) {
    const at = this.places[name] ??= this.gl.getUniformLocation(this.program, name);
    if (v[0].length === 9) this.gl.uniformMatrix3fv(at, false, v[0]); else { v = v.flat(); this.gl[`uniform${v.length}f`](at, ...v); }
  }

  shape(mesh) {
    const gl = this.gl, vao = gl.createVertexArray(); gl.bindVertexArray(vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(mesh.points), gl.STATIC_DRAW);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint32Array(mesh.faces), gl.STATIC_DRAW);
    let at = 0; [3, 3, 2, 1].forEach((n, i) => { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, n, gl.FLOAT, false, 36, at); at += n * 4; });
    return { vao, count: mesh.faces.length };
  }

  picture(source, w, h) {
    const gl = this.gl, t = gl.createTexture(), sharp = gl.getExtension("EXT_texture_filter_anisotropic"); gl.activeTexture(gl.TEXTURE3); gl.bindTexture(gl.TEXTURE_2D, t); gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1);
    if (w && source.length === w * h) gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, w, h, 0, gl.RED, gl.UNSIGNED_BYTE, source);
    else if (w) gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, source);
    else gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, source);
    gl.generateMipmap(gl.TEXTURE_2D); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    for (const wrap of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, wrap, gl.CLAMP_TO_EDGE);
    if (sharp) gl.texParameterf(gl.TEXTURE_2D, sharp.TEXTURE_MAX_ANISOTROPY_EXT, 8);
    return t;
  }

  async show(name) {
    const photo = await load(name), info = MICE[name];
    this.shown[name] ??= (() => {
      const z = surface([...info.heights, ...info.rails.flatMap(evenly)], info.size), up = slope(z), [w, h] = info.size, parts = {}, c = (info.wheel.x[0] + info.wheel.x[1]) / 2;
      for (const [key, part] of Object.entries(info.parts)) { const b = button(info, part, z, up); parts[key] = { ...this.shape(b.mesh), middle: b.middle, go: part.go.map((v) => v * MM), at: [...part.at, z(...part.at)] }; }
      const axle = z(c, info.wheel.y) - (info.wheel.r - info.wheel.up) * MM;
      parts.Wheel = { ...this.shape(wheel(info.wheel)), middle: [0, 0, 0], home: [c, info.wheel.y, axle], go: [0, -3 * MM, 15 * MM], at: [0, 0, info.wheel.r * MM], round: true };
      const flat = new Mesh(), p = photo.pad, ids = [[-p, -p, 0, 0], [w + p, -p, 1, 0], [-p, h + p, 0, 1], [w + p, h + p, 1, 1]].map(([x, y, u, v]) => flat.add([x, y, 0], [0, 0, 1], u, v, 5)); flat.faces.push(ids[0], ids[2], ids[1], ids[1], ids[2], ids[3]);
      return { parts, body: this.shape(body(info, z, up, photo.alpha, photo.sw, photo.sh)), shadow: this.shape(flat), cable: info.cable && this.shape(cable(info.cable, z)),
        whole: this.picture(photo.whole), rest: this.picture(photo.rest), lit: this.picture(photo.lit, photo.w, photo.h), soft: this.picture(photo.shadow, photo.mw, photo.mh), tilt: [...info.Tilt, z(...info.Tilt)] };
    })();
    const [a = { at: [-9e3, -9e3], r: 1 }, b = { at: [-9e3, -9e3], r: 1 }] = info.leds;
    Object.assign(this, { name, info, aspect: info.size[0] / info.size[1], now: this.shown[name] });
    this.set("led0", a.at); this.set("led1", b.at); this.set("ledR", a.r, b.r); this.set("size2", photo.w, photo.h); this.set("pivot", info.size[0] / 2, 585, 120);
    this.set("tone", info.wheel.tone); this.set("ribs", info.wheel.ribs); this.set("slant", info.wheel.slant);
  }

  // look: x, y, h: where and how tall on the page; pitch, yaw, heading: degrees; apart: 0..1; wheel: degrees;
  // parts: { G1: { down, glow, flip } }; z0, z1, accent: colors; night, room, shade, sweep: 0..1; reach: how much of the cable shows
  draw(look, width = this.canvas.clientWidth, height = this.canvas.clientHeight) {
    const gl = this.gl, now = this.now, scale = Math.min(devicePixelRatio || 1, 2, Math.sqrt(5e6 / (width * height))) * this.quality, W = Math.round(width * scale), H = Math.round(height * scale);
    if (this.canvas.width !== W || this.canvas.height !== H) { this.canvas.width = W; this.canvas.height = H; }
    gl.viewport(0, 0, W, H); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    const size = look.h / this.info.size[1], far = look.h * 2.7, turn = times(times(about.x(look.pitch), about.y(look.yaw)), about.z(look.heading));
    Object.assign(this, { look, turn, scaled: size, far });
    this.set("turn", turn); this.set("size", size); this.set("far", far); this.set("at", look.x, look.y); this.set("view", width, height);
    for (const k of ["z0", "z1", "accent"]) this.set(k, ...look[k]); for (const k of ["night", "room", "sweep", "shade", "reach"]) this.set(k, look[k]);
    const bind = (unit, t) => { gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, t); };
    const put = (shape) => { gl.bindVertexArray(shape.vao); gl.drawElements(gl.TRIANGLES, shape.count, gl.UNSIGNED_INT, 0); };
    bind(1, now.lit); bind(2, now.soft); bind(0, now.rest);
    this.set("part", STILL); this.set("middle", 0, 0, 0); this.set("moved", 0, 0, 0); this.set("glow", 0);
    if (look.shade > .01) { gl.depthMask(false); this.set("moved", 26, 40, -30); put(now.shadow); gl.depthMask(true); this.set("moved", 0, 0, 0); }
    gl.enable(gl.SAMPLE_ALPHA_TO_COVERAGE); put(now.body); gl.disable(gl.SAMPLE_ALPHA_TO_COVERAGE);
    if (now.cable) put(now.cable);
    bind(0, now.whole);
    for (const [key, part] of Object.entries(now.parts)) {
      const { down = 0, glow = 0, flip = 0 } = look.parts?.[key] ?? {}, spin = part.round ? about.x(look.wheel) : flip ? about.y(flip) : STILL;
      part.moved = part.go.map((v, i) => v * look.apart + (part.home?.[i] ?? 0) - (i === 2 ? down * 13 : 0));
      this.set("part", spin); this.set("middle", ...part.middle); this.set("moved", ...part.moved); this.set("glow", glow); put(part);
    }
  }

  spot(key, apart) {   // where a part is on the page right now, or would be that far apart
    const part = this.now.parts[key], moved = part && (apart === undefined ? part.moved : part.go.map((v, i) => v * apart + (part.home?.[i] ?? 0)));
    const p = part ? part.at.map((v, i) => v + moved[i]) : this.now.tilt, { x, y } = this.look;
    const v = apply(this.turn, [p[0] - this.info.size[0] / 2, p[1] - 585, p[2] - 120]).map((e) => e * this.scaled), w = 1 - v[2] / this.far;
    return [x + v[0] / w, y + v[1] / w];
  }
}
