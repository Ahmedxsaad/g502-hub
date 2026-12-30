// The mouse on the page. It's Logitech's product photo, loaded from their server and never hosted
// here, given depth, light and moving parts: the shader shifts it by a height map as it tilts, a lamp
// follows the pointer, both lights take any color, the main buttons go down and the wheel turns.

const LOGITECH = (crop, file) =>
  `https://resource.logitechg.com/c_crop,${crop}/c_scale,w_824/f_webp/content/dam/gaming/en/${file}`;

// Positions are in the app's picture of each mouse (g502hub/gui/photo.py), `size` pixels
export const PHOTOS = {
  hero: {
    url: LOGITECH("x_730,y_130,w_1030,h_1850", "non-braid/hyjal-g502-hero/2025/g502-hero-mouse-top-angle-gallery-1.png"),
    size: [618, 1110],
    leds: [{ box: [112, 529, 41, 116], at: [132, 586], r: 80 }, { box: [202, 704, 98, 100], at: [251, 754], r: 130 }],
    wheel: [331, 243, 380, 393],
    left: [[165, 127], [303, 50], [318, 578], [172, 634]],
    right: [[385, 22], [538, 123], [563, 574], [414, 531]],
    spots: { G1: [236, 215], G2: [470, 215], Tilt: [432, 322], Wheel: [355, 300], G9: [363, 548], G8: [136, 294],
             G7: [132, 368], G6: [91, 418], G5: [93, 525], G4: [124, 695] },
  },
  x: {
    url: LOGITECH("x_725,y_140,w_1055,h_1850", "products/g502x-lightspeed/gallery/g502-x-lightspeed-mouse-top-angle-black-gallery-1.png"),
    size: [633, 1110],
    leds: [],
    wheel: [334, 214, 390, 385],
    left: [[178, 97], [298, 60], [304, 563], [122, 615]],
    right: [[413, 38], [528, 108], [591, 465], [430, 520]],
    spots: { G1: [232, 215], G2: [500, 215], Tilt: [437, 296], Wheel: [361, 292], G9: [363, 523], G8: [146, 196],
             G7: [116, 400], G6: [36, 515], G5: [82, 540], G4: [124, 700] },
  },
};

const VERTEX = `attribute vec2 a; varying vec2 uv; void main() { uv = vec2(.5 + a.x * .5, .5 - a.y * .5); gl_Position = vec4(a, 0., 1.); }`;
const FRAGMENT = `
precision highp float;
varying vec2 uv;
uniform sampler2D photo, lit, shape, keys;
uniform float aspect, lampK, wheel, rimK;
uniform vec2 tilt, press, led0, led1, ledR;
uniform vec3 lamp, z0, z1;
uniform vec4 wheelBox;
void main() {
  // Depth: look the height up twice, so high parts slide further than low ones
  vec2 p = uv - tilt * (texture2D(shape, uv).b - .55) * .022;
  p = uv - tilt * (texture2D(shape, p).b - .55) * .022;

  // Main buttons: the whole plate moves a hair and gets darker
  vec2 key = texture2D(keys, p).ra;
  float down = dot(key, press);
  p.y -= down * .0035;

  // The wheel: the photo's own ridges, wrapped around a cylinder
  float turn = 1.;
  if (p.x > wheelBox.x && p.x < wheelBox.z && p.y > wheelBox.y && p.y < wheelBox.w) {
    float v = (p.y - wheelBox.y) / (wheelBox.w - wheelBox.y) * 2. - 1.;
    float a = asin(clamp(v * .98, -1., 1.)) / 1.371;
    float b = mod(a + wheel + 1., 2.) - 1.;
    float v2 = sin(b * 1.371) / .98;
    p.y = wheelBox.y + (v2 * .5 + .5) * (wheelBox.w - wheelBox.y);
    turn = (1. - .38 * smoothstep(-.4, 1., v)) / (1. - .38 * smoothstep(-.4, 1., v2));
  }

  vec4 c = texture2D(photo, p);
  c.rgb *= turn * (1. - .28 * down);
  vec4 s = texture2D(shape, p);
  vec3 n = normalize(vec3((s.rg * 2. - 1.) * 2.2, 1.));

  // A lamp that follows the pointer
  vec3 to = vec3(lamp.x - p.x, (lamp.y - p.y) * aspect, lamp.z);
  float fall = 1. / (1. + dot(to, to) * 3.2);
  vec3 l = normalize(to);
  float diffuse = max(dot(n, l), 0.);
  float shine = pow(max(dot(normalize(l + vec3(0., 0., 1.)), n), 0.), 26.);
  c.rgb += (c.rgb * diffuse * 1.5 * (1. - .85 * smoothstep(.25, .7, c.g)) + vec3(.13, .135, .15) * shine) * fall * lampK * c.a;

  // The room's color, caught by the edges that face it: one light low on the left, one high on the right
  float edge = smoothstep(.2, .85, 1. - n.z);
  vec2 out_ = normalize(n.xy + 1e-5);
  vec3 room = z0 * pow(max(dot(out_, vec2(-.9, .43)), 0.), 2.6) + z1 * pow(max(dot(out_, vec2(.92, -.39)), 0.), 2.6);
  c.rgb += (room * .85 + vec3(.2, .22, .26) * pow(max(-out_.y, 0.), 3.)) * edge * rimK * c.a;

  // Its own two lights
  vec2 m = texture2D(lit, p).ra;
  vec2 d0 = vec2(p.x - led0.x, (p.y - led0.y) * aspect), d1 = vec2(p.x - led1.x, (p.y - led1.y) * aspect);
  float g0 = exp(-dot(d0, d0) / (ledR.x * ledR.x) * 3.2), g1 = exp(-dot(d1, d1) / (ledR.y * ledR.y) * 3.2);
  c.rgb += (z0 * g0 + z1 * g1) * .34 * c.a;
  c.rgb = mix(c.rgb, min(z0 * 1.04 + .1 * m.x * max(z0.r, max(z0.g, z0.b)), 1.), m.x);
  c.rgb = mix(c.rgb, min(z1 * 1.04 + .1 * m.y * max(z1.r, max(z1.g, z1.b)), 1.), m.y);
  gl_FragColor = vec4(min(c.rgb, c.a), c.a);
}`;

function blur(src, w, h, r) {   // two box passes, close to a gaussian and quick
  let a = src;
  for (let pass = 0; pass < 2; pass++) {
    for (const [n, lines, step, next] of [[w, h, 1, w], [h, w, w, 1]]) {
      const b = new Float32Array(a.length);
      for (let line = 0; line < lines; line++) {
        const o = line * next;
        let sum = 0;
        for (let i = -r; i <= r; i++) sum += a[o + Math.min(n - 1, Math.max(0, i)) * step];
        for (let i = 0; i < n; i++) {
          b[o + i * step] = sum / (2 * r + 1);
          sum += a[o + Math.min(n - 1, i + r + 1) * step] - a[o + Math.max(0, i - r) * step];
        }
      }
      a = b;
    }
  }
  return a;
}

// "Lights off" photo, one mask per light, and the shape (normals and height) worked out from its outline
function prepare(img, info) {
  const w = img.naturalWidth, h = img.naturalHeight, k = w / info.size[0];
  const canvas = Object.assign(document.createElement("canvas"), { width: w, height: h });
  const g = canvas.getContext("2d", { willReadFrequently: true });
  g.drawImage(img, 0, 0);
  const all = g.getImageData(0, 0, w, h), px = all.data, lit = new Uint8Array(w * h * 4);
  info.leds.forEach(({ box }, zone) => {   // same maths as the app
    const [x0, y0, bw, bh] = box.map((v) => Math.round(v * k));
    let peak = 1e-6;
    const each = (f) => { for (let y = y0; y < y0 + bh; y++) for (let x = x0; x < x0 + bw; x++) f((y * w + x) * 4); };
    each((o) => { peak = Math.max(peak, px[o] / 255, px[o + 1] / 255, px[o + 2] / 255); });
    each((o) => {
      const r = px[o] / 255, gr = px[o + 1] / 255, b = px[o + 2] / 255, mx = Math.max(r, gr, b), mn = Math.min(r, gr, b);
      const sat = mx ? (mx - mn) / mx : 0;
      if (b - Math.max(r, gr) * .55 <= .05) return;
      const s = Math.min(1, Math.max(0, (sat - .18) / .35)) * Math.min(1, Math.max(0, (mx - .08) / .3)), off = (mx * .28 + .05) * s;
      px[o] = (r * (1 - s) + off * .94) * 255; px[o + 1] = (gr * (1 - s) + off * .98) * 255; px[o + 2] = (b * (1 - s) + off) * 255;
      lit[o + (zone ? 3 : 0)] = Math.min(1, s * (.55 + .45 * mx / peak)) * 255;
    });
  });
  g.putImageData(all, 0, 0);

  const sw = w >> 1, sh = h >> 1, alpha = new Float32Array(sw * sh), lum = new Float32Array(sw * sh);
  for (let y = 0; y < sh; y++) for (let x = 0; x < sw; x++) {
    const o = (y * 2 * w + x * 2) * 4, a = px[o + 3] / 255;
    alpha[y * sw + x] = a; lum[y * sw + x] = a * (px[o] + px[o + 1] + px[o + 2]) / 765;
  }
  const near = blur(alpha, sw, sh, 8), mid = blur(alpha, sw, sh, 24), far = blur(alpha, sw, sh, 52);
  const height = new Float32Array(sw * sh), fine = blur(lum, sw, sh, 1), coarse = blur(lum, sw, sh, 7);
  for (let i = 0; i < height.length; i++) {
    const v = Math.max(0, (near[i] * .3 + mid[i] * .35 + far[i] * .35 - .45) / .55);
    height[i] = Math.sqrt(1 - (1 - v) ** 2) * alpha[i];
  }
  const smooth = blur(height, sw, sh, 3), shape = new Uint8Array(sw * sh * 4), keys = new Uint8Array(sw * sh * 4);
  const inside = (quad, x, y) => quad.every(([ax, ay], i) => {
    const [bx, by] = quad[(i + 1) % 4]; return (bx - ax) * (y - ay) - (by - ay) * (x - ax) >= 0;
  });
  for (let y = 0; y < sh; y++) for (let x = 0; x < sw; x++) {
    const i = y * sw + x, o = i * 4, l = Math.max(0, x - 1), r = Math.min(sw - 1, x + 1), u = Math.max(0, y - 1), d = Math.min(sh - 1, y + 1);
    const detail = (a, b) => (fine[a] - coarse[a]) - (fine[b] - coarse[b]);
    const nx = -(smooth[y * sw + r] - smooth[y * sw + l]) * 22 + detail(y * sw + r, y * sw + l) * -1.6;
    const ny = -(smooth[d * sw + x] - smooth[u * sw + x]) * 22 + detail(d * sw + x, u * sw + x) * -1.6;
    shape[o] = 127.5 + 127.5 * Math.max(-1, Math.min(1, nx)); shape[o + 1] = 127.5 + 127.5 * Math.max(-1, Math.min(1, ny));
    shape[o + 2] = smooth[i] * 255; shape[o + 3] = 255;
    const X = x * 2 / k, Y = y * 2 / k;
    keys[o] = inside(info.left, X, Y) ? 255 : 0; keys[o + 3] = inside(info.right, X, Y) ? 255 : 0;
  }
  return { w, h, sw, sh, canvas, lit, shape, keys };
}

const loaded = {};
const load = (name) => loaded[name] ??= new Promise((done, failed) => {
  const img = new Image();
  img.crossOrigin = "anonymous";
  img.onload = () => { try { done(prepare(img, PHOTOS[name])); } catch (error) { failed(error); } };
  img.onerror = () => failed(new Error("the photo didn't load"));
  img.src = PHOTOS[name].url;
});

export class Mouse {
  constructor(canvas) {
    this.canvas = canvas;
    const gl = this.gl = canvas.getContext("webgl", { premultipliedAlpha: true, antialias: false, powerPreference: "low-power" });
    if (!gl) throw new Error("no WebGL");
    const program = this.program = gl.createProgram();
    for (const [type, code] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, FRAGMENT]]) {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, code); gl.compileShader(shader); gl.attachShader(program, shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader));
    }
    gl.linkProgram(program); gl.useProgram(program);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(gl.getAttribLocation(program, "a"));
    gl.vertexAttribPointer(gl.getAttribLocation(program, "a"), 2, gl.FLOAT, false, 0, 0);
    this.at = {};
    ["photo", "lit", "shape", "keys"].forEach((name, unit) => {
      gl.activeTexture(gl.TEXTURE0 + unit); gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
      for (const [what, how] of [["WRAP_S", "CLAMP_TO_EDGE"], ["WRAP_T", "CLAMP_TO_EDGE"], ["MIN_FILTER", "LINEAR"], ["MAG_FILTER", "LINEAR"]])
        gl.texParameteri(gl.TEXTURE_2D, gl[`TEXTURE_${what}`], gl[how]);
      gl.uniform1i(gl.getUniformLocation(program, name), unit);
    });
  }

  async show(name) {
    const photo = await load(name), gl = this.gl, info = PHOTOS[name], [w, h] = info.size;
    this.name = name; this.info = info; this.aspect = w / h;
    this.canvas.width = photo.w; this.canvas.height = photo.h;
    gl.viewport(0, 0, photo.w, photo.h);
    const put = (unit, premultiply, ...what) => {
      gl.activeTexture(gl.TEXTURE0 + unit); gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, premultiply);
      gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, ...what);
    };
    put(0, true, gl.RGBA, gl.UNSIGNED_BYTE, photo.canvas);
    put(1, false, photo.w, photo.h, 0, gl.RGBA, gl.UNSIGNED_BYTE, photo.lit);
    put(2, false, photo.sw, photo.sh, 0, gl.RGBA, gl.UNSIGNED_BYTE, photo.shape);
    put(3, false, photo.sw, photo.sh, 0, gl.RGBA, gl.UNSIGNED_BYTE, photo.keys);
    const [a = { at: [-900, -900], r: 1 }, b = { at: [-900, -900], r: 1 }] = info.leds;
    this.uniform("aspect", h / w);
    this.uniform("led0", a.at[0] / w, a.at[1] / h); this.uniform("led1", b.at[0] / w, b.at[1] / h);
    this.uniform("ledR", a.r / w, b.r / w);
    this.uniform("wheelBox", info.wheel[0] / w, info.wheel[1] / h, info.wheel[2] / w, info.wheel[3] / h);
  }

  uniform(name, ...values) {
    const at = this.at[name] ??= this.gl.getUniformLocation(this.program, name);
    this.gl[`uniform${values.length}f`](at, ...values);
  }

  draw(look) {   // { tilt, lamp, z0, z1, press }: arrays; { lampK, rimK, wheel }: numbers
    for (const [name, value] of Object.entries(look)) this.uniform(name, ...[value].flat());
    this.gl.clear(this.gl.COLOR_BUFFER_BIT);
    this.gl.drawArrays(this.gl.TRIANGLES, 0, 3);
  }
}
