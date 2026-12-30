import { Mouse, PHOTOS } from "./mouse.js";

const root = document.documentElement;
const $ = (s, from = document) => from.querySelector(s), $$ = (s, from = document) => [...from.querySelectorAll(s)];
const el = (tag, props = {}, ...children) => { const e = Object.assign(document.createElement(tag), props); e.append(...children); return e; };
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const small = matchMedia("(max-width: 960px)");
const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
const mix = (a, b, t) => a + (b - a) * t;
const rgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255);
const hex = (c) => "#" + c.map((x) => Math.round(clamp(x) * 255).toString(16).padStart(2, "0")).join("");
const press = (all, on, name = "aria-pressed") => all.forEach((b) => b.setAttribute(name, b === on));

// ------------------------------------------------------------------ day and night
const themeButton = $("#theme");
const showTheme = () => {
  const dark = root.dataset.theme === "dark";
  themeButton.setAttribute("aria-pressed", dark);
  $$('meta[name="theme-color"]').forEach((m) => { m.content = dark ? "#11141b" : "#eef1f4"; });
  wake();
};
function setTheme(theme, keep) {
  const change = () => { root.dataset.theme = theme; if (keep) try { localStorage.theme = theme; } catch { /* private window */ } showTheme(); frame(performance.now()); };
  if (calm || !keep || !document.startViewTransition) return change();
  const at = themeButton.getBoundingClientRect(), x = at.x + at.width / 2, y = at.y + at.height / 2;
  root.classList.add("switching");   // the new theme opens like a lamp from the button
  const move = document.startViewTransition(change);
  move.ready.then(() => root.animate(
    { clipPath: [`circle(0 at ${x}px ${y}px)`, `circle(${Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y))}px at ${x}px ${y}px)`] },
    { duration: 650, easing: "cubic-bezier(.4, 0, .2, 1)", pseudoElement: "::view-transition-new(root)" })).catch(() => {});
  move.finished.finally(() => root.classList.remove("switching"));
}
themeButton.addEventListener("click", () => setTheme(root.dataset.theme === "dark" ? "light" : "dark", true));
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", (e) => {
  let kept; try { kept = localStorage.theme; } catch { /* private window */ }
  if (!kept) setTheme(e.matches ? "dark" : "light", false);
});

// ------------------------------------------------------------------ what's on the page
const MODELS = {
  hero: ["hero", "It works, lights included."],
  lightspeed: ["hero", "It works by cable or wireless, lights and battery included."],
  spectrum: ["hero", "It works, lights included."],
  core: ["hero", "It works. Its lights can’t be changed yet."],
  x: ["x", "It works. This one has no lights to set."],
  xls: ["x", "It works by cable or wireless, battery included."],
  xplus: ["x", "It works by cable or wireless, lights and battery included."],
  other: [null, "Not yet."],
};
const COLORS = { Blue: "#14b4ff", Pink: "#ff2d7a", Orange: "#ff8a00", Green: "#30d158", White: "#ffffff" };
const RULES = [
  { name: "Counter-Strike 2", color: "#30d158", facts: { Buttons: "G5 throws a grenade", DPI: "800", Lights: "Your health" } },
  { name: "Spotify", color: "#8e5bff", second: "#ff5fa2", facts: { Buttons: "G7 and G8 skip songs", DPI: "Yours", Lights: "The album cover" } },
  { name: "Blender", color: "#ff8a00", facts: { Buttons: "G4 undoes, G5 redoes", DPI: "1600", Lights: "Orange" } },
  { name: "Any Steam game", color: "#ff3b5c", second: "#ffb020", facts: { Buttons: "Your gaming set", DPI: "1200", Lights: "The game’s cover" } },
  { name: "Nothing special", color: "#14b4ff", facts: { Buttons: "Yours", DPI: "2400", Lights: "Yours" } },
];
const KEYS = [   // button, alone, with G-Shift, side
  ["G1", "Left click", "Copy", "l"], ["G8", "DPI up", "Volume up", "l"], ["G7", "DPI down", "Volume down", "l"],
  ["G6", "Sniper", "Mute", "l"], ["G5", "Forward", "Redo", "l"], ["G4", "Back", "Undo", "l"],
  ["G2", "Right click", "Paste", "r"], ["Wheel", "Middle click", "Close tab", "r"], ["Tilt", "Scroll sideways", "Switch tabs", "r"], ["G9", "G-Shift", "G-Shift", "r"],
];
const PAGES = [
  ["Profiles", "profiles", null, "The mouse holds up to five profiles. Keep as many more as you like on your computer, one for every game."],
  ["Sensitivity", "sensitivity-panel", "#14b4ff", "Up to five DPI levels, a sniper speed while you hold a button, and the report rate."],
  ["Buttons", "assignments-panel", "#14b4ff", "Pick a button, then what it does: keys, shortcuts, media, macros. Search instead of scrolling."],
  ["Lighting", "lighting-live-panel", "#ff2d7a", "Follow the screen, the sound or the DPI level. Or pick a simple effect the mouse remembers."],
  ["Games & apps", "games-panel", "#ff1e1e", "Rules for games, apps and what’s playing. The first one that matches wins."],
];

// ------------------------------------------------------------------ the mouse: where it is and how it looks
const rig = $("#rig"), slots = $$(".slot"), BASE = 900;
let mouse = null, broken = false, model = "hero", chosen = rgb(COLORS.Blue), section = "top", rule = 0, live = "film";
const now = { x: 0, y: 0, lampX: .3, lampY: .1, lampK: 0, rimK: 0, z0: [0, 0, 0], z1: [0, 0, 0], left: 0, right: 0, wheel: 0, h: 0, turn: 0, up: 0 };
const aim = { x: 0, y: 0, lampX: .3, lampY: .1, wheel: 0, left: 0, right: 0 };
const shown = {};
let running = false, swing = 0, last = 0, started = 0, touched = 0;

function wake() { if (!running && mouse) { running = true; last = performance.now(); requestAnimationFrame(loop); } }
function loop(ms) { if (frame(ms) && !document.hidden) requestAnimationFrame(loop); else running = false; }

function place() {   // between two resting places, it travels along as the page scrolls
  const mid = innerHeight / 2;
  const at = slots.filter((s) => s.offsetParent !== null).map((s) => {
    const r = s.getBoundingClientRect();
    return { s, x: r.x + r.width / 2, y: r.y + r.height / 2, h: r.height, turn: +s.dataset.turn, tilt: +s.dataset.tilt };
  });
  let i = at.findIndex((a) => a.y > mid);
  if (i === 0) return { ...at[0], near: at[0].s, t: 0 };
  if (i < 0) { const a = at[at.length - 1]; return { ...a, near: a.s, t: 0 }; }
  const a = at[i - 1], b = at[i], u = (mid - a.y) / (b.y - a.y);
  if (small.matches || calm) { const c = u < .5 ? a : b; return { ...c, near: c.s, t: 0, fade: calm ? 1 : clamp(Math.abs(u - .5) * 9) }; }
  let t = clamp((u - .22) / .56); t = t * t * (3 - 2 * t);
  const p = { near: t < .5 ? a.s : b.s, t: Math.min(t, 1 - t) };
  for (const k of ["x", "y", "h", "turn", "tilt"]) p[k] = mix(a[k], b[k], t);
  return p;
}

function lights(ms) {   // the two colors wanted right now
  const t = ms / 1000;
  if (!PHOTOS[mouse.name].leds.length && section !== "lights") return [[.5, .56, .62], [.5, .56, .62]];
  if (section === "games") {
    const r = RULES[rule], a = rgb(r.color);
    if (rule === 0) {   // health going down, then a new round
      const hp = clamp(1.15 - ((t - ruleSince / 1000) / 5) * 1.05, .08, 1), c = [clamp(2 - 2 * hp), clamp(2 * hp), .05];
      const beat = hp < .3 ? .55 + .45 * Math.sin(t * 11) : 1;
      return [c.map((v) => v * beat), c.map((v) => v * beat)];
    }
    return [a, rgb(r.second ?? r.color)];
  }
  if (section === "lights") return filmColors(t);
  return [chosen, chosen];
}

function frame(ms) {
  if (!mouse) return false;
  const dt = Math.min(.05, (ms - last) / 1000 || .016); last = ms;
  let moving = false;
  const go = (key, to, speed) => {
    const next = calm ? to : mix(now[key], to, 1 - Math.exp(-dt * speed));
    if (Math.abs(to - next) > .0008) moving = true;
    now[key] = Math.abs(to - next) > .0004 ? next : to;
  };
  const p = place(), dark = root.dataset.theme === "dark" || root.dataset.room === "dark", intro = calm ? 1 : clamp((ms - started) / 1100);
  const ease = 1 - (1 - intro) ** 4;
  if (intro < 1) moving = true;
  go("x", aim.x * p.tilt, 7); go("y", aim.y * p.tilt, 7);
  go("lampX", aim.lampX, 9); go("lampY", aim.lampY, 9); go("lampK", dark ? 1.5 : 1, 4); go("rimK", root.dataset.room === "dark" ? 1.1 : dark ? .8 : .06, 4);
  go("left", aim.left, 26); go("right", aim.right, 26); go("wheel", aim.wheel, 10);
  const [a, b] = ms - started > 500 || calm ? lights(ms) : [[0, 0, 0], [0, 0, 0]];
  const quick = section === "lights" || (section === "games" && rule === 0) ? 12 : 6;
  for (const [z, to, late] of [["z0", a, 500], ["z1", b, 750]]) for (let i = 0; i < 3; i++) {
    const want = ms - started > late || calm ? to[i] : 0, next = calm ? want : mix(now[z][i], want, 1 - Math.exp(-dt * quick));
    if (Math.abs(want - next) > .002) moving = true;
    now[z][i] = Math.abs(want - next) > .002 ? next : want;
  }
  if (!calm) swing += dt;
  const sway = Math.sin(swing / 1.9) * 1.1;
  mouse.draw({ tilt: [now.x, now.y], lamp: [now.lampX, now.lampY, .42], lampK: now.lampK, rimK: now.rimK, z0: now.z0, z1: now.z1, press: [now.left, now.right], wheel: now.wheel });
  const w = BASE * mouse.aspect;
  rig.style.width = `${w}px`; rig.style.opacity = (p.fade ?? 1) * ease;
  rig.style.transform = `translate3d(${p.x - w / 2 + now.x * 16}px, ${p.y - BASE / 2 + now.y * 12 + (1 - ease) * 150}px, 0) scale(${p.h / BASE}) perspective(1500px) ` +
    `rotateX(${-now.y * 9}deg) rotateY(${now.x * 12}deg) rotateZ(${p.turn + sway * (p.tilt ? 1 : 0) * .4 - (1 - ease) * 16}deg)`;
  $(".shadow", rig).style.transform = `translate(${-now.x * 34}px, ${26 - now.y * 26}px)`;
  for (const z of ["z0", "z1"]) { const c = hex(now[z]); if (c !== shown[z]) root.style.setProperty(`--${z}`, shown[z] = c); }
  stage.classList.toggle("ready", small.matches || (p.near === stageSlot && p.t < .004 && intro === 1));
  return moving || section === "games" || section === "lights" || ms - touched < 200;
}

// ------------------------------------------------------------------ it feels your mouse
addEventListener("pointermove", (e) => {
  if (e.pointerType === "touch") return;
  const r = rig.getBoundingClientRect();
  aim.x = clamp((e.clientX - (r.x + r.width / 2)) / (innerWidth * .55), -1, 1); aim.y = clamp((e.clientY - (r.y + r.height / 2)) / (innerHeight * .6), -1, 1);
  aim.lampX = clamp((e.clientX - r.x) / r.width, -.6, 1.6); aim.lampY = clamp((e.clientY - r.y) / r.height, -.4, 1.4);
  wake();
}, { passive: true });
const REAL = { 0: "G1", 1: "Wheel", 2: "G2", 3: "G4", 4: "G5" };
const overStage = (e) => section === "buttons" && e.target.closest?.("#stage");
addEventListener("mousedown", (e) => {
  if (e.button === 0) aim.left = 1; if (e.button === 2) aim.right = 1;
  if (section === "buttons") light(REAL[e.button], true);
  if (e.button > 2 && overStage(e)) e.preventDefault();   // over the picture, Back and Forward only show themselves
  wake();
});
addEventListener("mouseup", (e) => {
  if (e.button === 0) setTimeout(() => { aim.left = 0; wake(); }, 70); if (e.button === 2) setTimeout(() => { aim.right = 0; wake(); }, 70);
  setTimeout(() => light(REAL[e.button], false), 260);
  if (e.button > 2 && overStage(e)) e.preventDefault();
  wake();
});
addEventListener("blur", () => { aim.left = aim.right = 0; wake(); });
addEventListener("wheel", (e) => {
  if (section !== "buttons") return;
  const key = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? "Tilt" : "Wheel";
  light(key, true); clearTimeout(light[key]); light[key] = setTimeout(() => light(key, false), 350);
}, { passive: true });
let scrolled = scrollY;
addEventListener("scroll", () => {
  aim.wheel -= (scrollY - scrolled) / 700; scrolled = scrollY; touched = performance.now();
  if (small.matches) aim.y = clamp((scrollY % 900) / 900 - .5, -.5, .5);
  look(); wake();
}, { passive: true });
addEventListener("resize", () => { drawLines(); look(); wake(); });
document.addEventListener("visibilitychange", wake);

// ------------------------------------------------------------------ which section we're in
const sections = $$("section"), nav = $("nav");
function look() {
  const mid = innerHeight / 2, at = sections.find((s) => { const r = s.getBoundingClientRect(); return r.top <= mid && r.bottom > mid; });
  if (at && at.id !== section) { section = at.id; if (section === "games") pickRule(0); }
  const room = section === "lights" ? "dark" : "";
  if ((root.dataset.room ?? "") !== room) { if (room) root.dataset.room = room; else delete root.dataset.room; }
  nav.classList.toggle("on-band", sections.some((s) => { const r = s.getBoundingClientRect(); return r.top <= 34 && r.bottom > 34 && s.classList.contains("band"); }));
}

// ------------------------------------------------------------------ first screen
const answer = $("#answer"), dots = $(".dots");
const TICK = '<svg viewBox="0 0 18 18" fill="none" stroke="#1f9d4d" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 9.6l4 4L15 4.8"/></svg>';
for (const [name, c] of Object.entries(COLORS)) {
  const b = el("button", { type: "button", ariaLabel: name }); b.style.setProperty("--c", c);
  b.addEventListener("click", () => { chosen = rgb(c); press($$("button", dots), b); wake(); });
  b.setAttribute("aria-pressed", name === "Blue"); dots.append(b);
}
async function pickModel(name) {
  model = name;
  const [photo, says] = MODELS[name];
  answer.innerHTML = photo ? `${TICK}<span>${says}</span>` : `<span>${says} <a class="link" href="https://github.com/Ahmedxsaad/g502-hub/blob/main/docs/get-your-mouse-supported.md">Two safe commands help add it</a></span>`;
  dots.hidden = !["hero", "lightspeed", "spectrum"].includes(name);
  if (!mouse || !photo || mouse.name === photo) return;
  try {
    const other = photo; await swapTo(other);
  } catch { /* the other photo didn't load: keep this one */ }
}
async function swapTo(photo) {   // slides out, comes back as the other one
  if (!calm) await rig.animate([{ translate: "0" }, { translate: `${innerWidth * .6}px`, opacity: 0 }], { duration: 260, easing: "ease-in" }).finished;
  await mouse.show(photo);
  root.style.setProperty("--ar", mouse.aspect); drawLines(); wake();
  if (!calm) rig.animate([{ translate: `${innerWidth * .5}px`, opacity: 0 }, { translate: "0" }], { duration: 480, easing: "cubic-bezier(.2, .9, .3, 1)" });
}
$("#model").addEventListener("change", (e) => pickModel(e.target.value));

// ------------------------------------------------------------------ games
let ruleSince = 0, ruleTimer = 0;
const list = $("#rules"), rows = RULES.map((r, i) => {
  const facts = el("dl"); for (const [k, v] of Object.entries(r.facts)) facts.append(el("div", {}, el("dt", { textContent: k }), el("dd", { textContent: v })));
  const b = el("button", { type: "button" }, el("strong", { textContent: r.name }), facts);
  b.style.setProperty("--c", r.color);
  b.addEventListener("click", () => pickRule(i, true)); b.addEventListener("pointerenter", (e) => { if (e.pointerType === "mouse") pickRule(i, true); });
  list.append(el("li", {}, b)); return b;
});
function pickRule(i, byHand) {
  if (byHand && i === rule && ruleTimer === 0) return;
  rule = i; ruleSince = performance.now(); press(rows, rows[i], "aria-current"); wake();
  clearTimeout(ruleTimer); ruleTimer = 0;
  if (!byHand && !calm) ruleTimer = setTimeout(() => { if (section === "games") pickRule((rule + 1) % RULES.length); }, i ? 2800 : 5400);
}
list.addEventListener("pointerleave", () => { clearTimeout(ruleTimer); if (!calm) ruleTimer = setTimeout(() => pickRule((rule + 1) % RULES.length), 2500); });

// ------------------------------------------------------------------ buttons
const stage = $("#stage"), stageSlot = $(".slot", stage), lines = $("svg.lines", stage), shift = $("#shift"), callouts = {};
for (const [key, alone, shifted, side] of KEYS) {
  const li = el("li", {}, el("b", { textContent: key }), el("span", { textContent: alone }));
  li.dataset.alone = alone; li.dataset.shifted = shifted; $(`.keys.${side}`, stage).append(li);
  li.addEventListener("pointerenter", () => light(key, true)); li.addEventListener("pointerleave", () => light(key, false));
  const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
  g.innerHTML = '<path pathLength="1"/><circle/>'; lines.append(g); callouts[key] = { li, g, side };
}
function light(key, on) { const c = callouts[key]; if (c) { c.li.classList.toggle("on", on); c.g.classList.toggle("on", on); } }
function drawLines() {
  if (small.matches) return;
  const { size: [w, h], spots } = mouse?.info ?? PHOTOS.hero, box = stage.getBoundingClientRect(), s = stageSlot.getBoundingClientRect();
  for (const side of ["l", "r"]) {
    const keys = Object.keys(callouts).filter((k) => callouts[k].side === side).sort((a, b) => spots[a][1] - spots[b][1]);
    let y = 30;
    keys.forEach((key, n) => {
      const { li, g } = callouts[key], [sx, sy] = spots[key];
      const px = s.x - box.x + sx / w * s.width, py = s.y - box.y + sy / h * s.height;
      y = Math.max(y, py - 40); const edge = side === "l" ? 276 : box.width - 276;
      li.style.setProperty("--y", `${y}px`); const late = `${n * 70 + (side === "r" ? 120 : 0)}ms`; li.style.setProperty("--late", late); g.style.setProperty("--late", late);
      const bend = side === "l" ? Math.min(px - 14, edge + 60) : Math.max(px + 14, edge - 60);
      $("path", g).setAttribute("d", `M${edge} ${y}L${bend} ${y}L${px} ${py}`);
      $("circle", g).setAttribute("cx", px); $("circle", g).setAttribute("cy", py);
      y += 74;
    });
  }
}
function setShift(on) {
  if ((shift.getAttribute("aria-pressed") === "true") === on) return;
  shift.setAttribute("aria-pressed", on); light("G9", on);
  Object.values(callouts).forEach(({ li }) => {
    $("span", li).textContent = on ? li.dataset.shifted : li.dataset.alone;
    li.classList.remove("flip"); void li.offsetWidth; if (li.dataset.alone !== li.dataset.shifted) li.classList.add("flip");
  });
}
shift.addEventListener("click", () => setShift(shift.getAttribute("aria-pressed") !== "true"));
addEventListener("keydown", (e) => { if (e.key === "Shift" && section === "buttons" && !e.repeat) setShift(true); });
addEventListener("keyup", (e) => { if (e.key === "Shift" && section === "buttons") setShift(false); });

// ------------------------------------------------------------------ the film the lights follow
const film = $("#film"), F = film.getContext("2d", { willReadFrequently: true }), tip = $(".tip");
const sun = { x: .16, y: .5, held: false, freed: -1e9 };
const SKY = [   // sun low to high: top, bottom, sun, sea
  [0, "#060817", "#1a2a78", "#dfe6ff", "#081033"], [.22, "#1d1250", "#ff3c96", "#ffd0e4", "#2a1a6b"],
  [.45, "#3b2a8c", "#ff7a3c", "#ffe0a8", "#6b2f6e"], [.7, "#2f7fd6", "#ffd9a0", "#fff4d6", "#2a6fb0"], [1, "#1287ff", "#a8e2ff", "#ffffff", "#0f77c8"]];
const blend = (a, b, t) => rgb(a).map((v, i) => mix(v, rgb(b)[i], t));
function sky(v) {
  let i = SKY.findIndex((s) => s[0] >= v); i = Math.max(1, i);
  const a = SKY[i - 1], b = SKY[i], t = clamp((v - a[0]) / (b[0] - a[0]));
  return [1, 2, 3, 4].map((k) => hex(blend(a[k], b[k], t)));
}
function drawFilm(t) {
  const W = film.width, H = film.height, sea = H * .66;
  if (!sun.held && t - sun.freed > 3 && !calm) { sun.y = mix(sun.y, .46 + .4 * Math.sin(t * .42), .02); sun.x = mix(sun.x, .5 + .36 * Math.sin(t * .23 + 2), .02); }
  const [top, low, ball, water] = sky(clamp(sun.y)), x = sun.x * W, y = sea - (sun.y - .12) * sea * .98;
  let g = F.createLinearGradient(0, 0, 0, sea); g.addColorStop(0, top); g.addColorStop(1, low); F.fillStyle = g; F.fillRect(0, 0, W, sea);
  g = F.createRadialGradient(x, y, 0, x, y, W * .42); g.addColorStop(0, ball + "ee"); g.addColorStop(.1, low + "cc"); g.addColorStop(1, low + "00"); F.fillStyle = g; F.fillRect(0, 0, W, sea);
  F.fillStyle = ball; F.beginPath(); F.arc(x, y, 25, 0, 7); F.fill();
  F.fillStyle = hex(blend(top, "#000000", .55)); F.beginPath(); F.moveTo(W * .5, sea);
  for (let i = 0; i <= 40; i++) F.lineTo(W * (.5 + i / 80), sea - (Math.sin(i * .16) * 34 + Math.sin(i * .61) * 9 + Math.sin(i * 1.7) * 4 + 10) * Math.min(1, i / 9));
  F.lineTo(W, sea); F.fill();
  g = F.createLinearGradient(0, sea, 0, H); g.addColorStop(0, hex(blend(water, low, .35))); g.addColorStop(1, water); F.fillStyle = g; F.fillRect(0, sea, W, H - sea);
  F.fillStyle = ball;
  for (let i = 0; i < 17; i++) { const w = (70 - i * 1.6) * (.6 + .4 * Math.sin(t * 2.1 + i * 1.9)); F.globalAlpha = .5 - i * .025; F.fillRect(x - w / 2 + Math.sin(t * 1.4 + i) * 7, sea + 4 + i * 7, w, 2.6); }
  F.globalAlpha = 1;
}
function drawMusic(t) {
  const W = film.width, H = film.height, beat = (t * 1.9) % 1, kick = (1 - beat) ** 3;
  F.fillStyle = "#07080d"; F.fillRect(0, 0, W, H);
  for (let i = 0; i < 28; i++) {
    const f = i / 27, v = Math.max(.05, (1 - f) ** 1.5 * kick * .85 + Math.abs(Math.sin(t * 5 + i * 1.3) * Math.sin(t * 2.3 + i * .7)) * .42), c = hex(blend("#ff2d7a", "#14b4ff", f));
    F.fillStyle = c; F.beginPath(); F.roundRect(28 + i * 21, H / 2 - v * 140, 12, v * 280, 6); F.fill();
  }
  return kick;
}
function vivid(x0, y0, w, h) {   // like the app: weighted toward the bright, colorful parts
  const d = F.getImageData(x0 * film.width, y0 * film.height, w * film.width, h * film.height).data;
  let r = 0, g = 0, b = 0, sum = 0, scene = 0, n = 0;
  for (let i = 0; i < d.length; i += 148) {
    const R = d[i] / 255, G = d[i + 1] / 255, B = d[i + 2] / 255, mx = Math.max(R, G, B), s = mx ? (mx - Math.min(R, G, B)) / mx : 0, k = s * s * mx * mx + 1e-4;
    r += R * k; g += G * k; b += B * k; sum += k; scene += mx * mx; n++;
  }
  const c = [r / sum, g / sum, b / sum], peak = Math.max(...c) || 1, mn = Math.min(...c) * .75, lit = Math.min(1, .15 + Math.sqrt(scene / n) * 1.5);
  return c.map((v) => (v - mn) / (peak - mn || 1) * lit);
}
function filmColors(t) {
  if (live === "music") { const k = drawMusic(t); return [rgb("#ff2d7a").map((v) => v * (.12 + .88 * k)), rgb("#14b4ff").map((v) => v * (.2 + .8 * k))]; }
  drawFilm(t); film.setAttribute("aria-valuenow", Math.round(sun.y * 100));
  return [vivid(.02, .05, .16, .9), vivid(.3, .22, .4, .56)];
}
const drag = (e) => { const r = film.getBoundingClientRect(); sun.x = clamp((e.clientX - r.x) / r.width, .04, .96); sun.y = clamp((.66 - (e.clientY - r.y) / r.height) / .647 + .12); };
film.addEventListener("pointerdown", (e) => { if (live !== "film") return; sun.held = true; tip.style.opacity = 0; film.setPointerCapture(e.pointerId); drag(e); wake(); });
film.addEventListener("pointermove", (e) => { if (sun.held) drag(e); });
for (const end of ["pointerup", "pointercancel"]) film.addEventListener(end, () => { sun.held = false; sun.freed = performance.now() / 1000; });
film.addEventListener("keydown", (e) => {
  const by = { ArrowUp: .05, ArrowRight: .05, ArrowDown: -.05, ArrowLeft: -.05 }[e.key]; if (!by) return;
  e.preventDefault(); sun.y = clamp(sun.y + by); sun.freed = performance.now() / 1000; wake();
});
$$("[data-live]").forEach((b) => b.addEventListener("click", () => {
  live = b.dataset.live; press($$("[data-live]"), b); $(".zones").hidden = live === "music"; tip.hidden = live === "music"; wake();
}));

// ------------------------------------------------------------------ the app's window
const win = $(".window"), appTabs = $("#app .tabs"), say = $("#app .say");
PAGES.forEach(([name, file, color, words], i) => {
  const img = el("img", { src: `screenshots/${file}.webp`, alt: `The ${name} page of G502 Hub`, loading: "lazy", className: color ? "" : "wide" });
  const pic = el("canvas"); win.append(img, pic);
  const tab = el("button", { type: "button", textContent: name }); tab.setAttribute("role", "tab"); appTabs.append(tab);
  tab.addEventListener("click", () => {
    press($$("button", appTabs), tab, "aria-selected"); $$("img, canvas", win).forEach((e) => e.classList.toggle("on", e === img || (e === pic && !!color)));
    say.textContent = words;
    if (color && mouse) {   // our own copy of the mouse, lit in this page's color
      const c = mouse.info.leds.length ? rgb(color) : [.5, .56, .62];
      mouse.draw({ tilt: [0, 0], lamp: [.3, .1, .42], lampK: 1.3, rimK: .7, z0: c, z1: name === "Lighting" ? rgb("#4a6bff") : c, press: [0, 0], wheel: 0 });
      pic.width = mouse.canvas.width; pic.height = mouse.canvas.height; pic.getContext("2d").drawImage(mouse.canvas, 0, 0); wake();
    }
  });
  if (!i) tab.click();
});

// ------------------------------------------------------------------ install, feedback
const wayTabs = $$("#install [role=tab]");
wayTabs.forEach((t) => t.addEventListener("click", () => { press(wayTabs, t, "aria-selected"); wayTabs.forEach((o) => { $(`#${o.getAttribute("aria-controls")}`).hidden = o !== t; }); }));
$$("[role=tablist]").forEach((l) => l.addEventListener("keydown", (e) => {
  const by = { ArrowRight: 1, ArrowLeft: -1 }[e.key], all = $$("[role=tab]", l), i = all.indexOf(document.activeElement);
  if (by && i >= 0) { e.preventDefault(); const t = all[(i + by + all.length) % all.length]; t.focus(); t.click(); }
}));
$$("[data-copy]").forEach((b) => b.addEventListener("click", async () => {
  const pre = $("pre", b.parentElement);
  try { await navigator.clipboard.writeText(pre.textContent.trim()); b.textContent = "Copied"; }
  catch { getSelection().selectAllChildren(pre); b.textContent = "Press Ctrl+C"; }
  setTimeout(() => { b.textContent = "Copy"; }, 1800);
}));
const KINDS = {   // GitHub's forms, and the field the words go in (.github/ISSUE_TEMPLATE/)
  idea: ["feature_request.yml", "idea", "I’d love it if…"],
  bug: ["bug_report.yml", "what", "What did you do, and what happened instead?"],
  mouse: ["another_mouse.yml", "mouse", "Which mouse do you have?"],
};
let kind = "idea"; const words = $("#words"); words.placeholder = KINDS.idea[2];
$$("[data-kind]").forEach((b) => b.addEventListener("click", () => { kind = b.dataset.kind; press($$("[data-kind]"), b); words.placeholder = KINDS[kind][2]; words.focus(); }));
$("#tell").addEventListener("submit", (e) => {
  e.preventDefault();
  const [template, field] = KINDS[kind], ask = new URLSearchParams({ template });
  if (words.value.trim()) ask.set(field, words.value.trim().slice(0, 5000));
  open(`https://github.com/Ahmedxsaad/g502-hub/issues/new?${ask}`, "_blank", "noopener");
});

// ------------------------------------------------------------------ start
press(rows, rows[0], "aria-current"); pickModel("hero"); showTheme(); look(); drawFilm(0);
try {
  const m = new Mouse($("#mouse")); await m.show("hero"); mouse = m;
  root.style.setProperty("--ar", m.aspect); started = performance.now(); drawLines(); look(); wake();
  if (section === "games") pickRule(0);
} catch (error) {   // no WebGL: the plain photo. Logitech's server is away: our logo, and the buttons as a list
  console.warn("G502 Hub: showing a plain picture.", error); rig.hidden = true; dots.hidden = true; stage.classList.add("ready");
  slots.forEach((s) => s.append(el("img", { src: PHOTOS.hero.url, alt: "", onerror() { root.classList.add("no-photo"); this.onerror = null; this.src = "logo.svg"; } })));
  drawLines();
}
