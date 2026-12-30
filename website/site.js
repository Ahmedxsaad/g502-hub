import { Mouse, MICE } from "./mouse.js";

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
const MODELS = {   // its look (mouse.js), its screenshots (docs/screenshots/), what works
  hero: ["hero", "", "It works, lights included."],
  lightspeed: ["lightspeed", "g502-lightspeed", "It works by cable or wireless, lights and battery included."],
  spectrum: ["spectrum", "g502-proteus-spectrum", "It works, lights included."],
  core: ["core", "g502-proteus-core", "It works. Its lights can’t be changed yet."],
  x: ["x", "g502-x", "It works. This one has no lights to set."],
  xls: ["xls", "g502-x-lightspeed", "It works by cable or wireless, battery included."],
  xplus: ["xplus", "g502-x-plus", "It works by cable or wireless, lights and battery included."],
  other: [null, null, "Not yet."],
};
const LIT = ["hero", "lightspeed", "spectrum", "xplus"];   // the ones with a Lighting page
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
  ["Lighting", "lighting-live", "Follow the screen, the sound or the DPI level. Or pick a simple effect the mouse remembers."],
  ["Buttons", "assignments", "Pick a button, then what it does: keys, shortcuts, media, macros. Search instead of scrolling."],
  ["Sensitivity", "sensitivity", "Up to five DPI levels, a sniper speed while you hold a button, and the report rate."],
  ["Profiles", "profiles", "The mouse holds up to five profiles. Keep as many more as you like on your computer, one for every game."],
  ["Games & apps", "games", "Rules for games, apps and what’s playing. The first one that matches wins."],
  ["Macros", "macros", "Record keys as you type them, or build a macro step by step. Short ones are saved in the mouse."],
  ["Scripts", "scripts", "Your G HUB Lua scripts, one for each profile. They can’t reach your files or the network."],
];

// ------------------------------------------------------------------ the mouse: where it is and how it looks
const rig = $("#rig"), halos = $(".halos", rig), sheet = $("#mouse"), slots = $$(".slot"), CYAN = rgb(COLORS.Blue), PARTS = ["G1", "G2", "G8", "G7", "mode", "G9", "G6", "G5", "G4", "Wheel"];
let mouse = null, model = "hero", chosen = CYAN, section = "top", rule = 0, live = "film";
const now = { x: 0, y: 0, night: 0, room: 0, z0: [0, 0, 0], z1: [0, 0, 0], apart: 1.7, gone: 0, wheel: 0, head: 0, pitch: 0 }, speed = { apart: 0, head: 0, pitch: 0 };
const aim = { x: 0, y: 0, wheel: 0, gone: 0 }, at = { x: 0, y: 0 }, shown = {};
const parts = Object.fromEntries(PARTS.map((k) => [k, { down: 0, glow: 0, flip: 0 }])), down = new Set(), lit = new Set();
let running = false, sheen = 0, swing = 0, last = 0, started = 0, touched = 0, grab = null, shifted = false, shiftedAt = -1e9;

function wake() { if (!running && mouse) { running = true; last = performance.now(); pace.n = 0; requestAnimationFrame(loop); } }
function loop(ms) { if (frame(ms) && !document.hidden) requestAnimationFrame(loop); else running = false; }

const pace = { n: 0, sum: 0, before: 0, done: false };
function keepPace(dt) {   // a slow graphics card gets a softer picture, if that makes it faster; with none at all, the plain photo
  if (pace.done || document.hidden || ++pace.n < 12) return;
  pace.sum += dt; if (pace.n < 40) return;
  const mean = pace.sum / 29; pace.n = pace.sum = 0;
  if (pace.before && mean > pace.before * .9) { if (mean > .09) return plain("drawing it is too slow here"); mouse.quality = Math.min(1, mouse.quality / .7); pace.done = true; }
  else if (mean > .023 && mouse.quality > .45) { pace.before = mean; mouse.quality *= .7; }
  else if (mean > .09) plain("drawing it is too slow here"); else pace.before = 0;
}

const slotAt = (s) => {
  const r = s.getBoundingClientRect(), [pitch, yaw, head] = s.dataset.pose.split(" ").map(Number);
  return { s, x: r.x + r.width / 2, y: r.y + r.height / 2, h: r.height * s.dataset.size, pitch, yaw, head, open: +(s === stageSlot) };
};
function place() {   // between two resting places, it travels along as the page scrolls
  const mid = innerHeight / 2, all = slots.filter((s) => s.offsetParent !== null).map(slotAt), i = all.findIndex((a) => a.y > mid);
  if (i === 0) return all[0];
  if (i < 0) return all[all.length - 1];
  const a = all[i - 1], b = all[i], u = (mid - a.y) / (b.y - a.y);
  if (small.matches || calm) return { ...(u < .5 ? a : b), fade: calm ? 1 : clamp(Math.abs(u - .5) * 9) };
  let t = clamp((u - .2) / .6); t = t * t * (3 - 2 * t);
  return Object.fromEntries(["x", "y", "h", "pitch", "yaw", "head", "open"].map((k) => [k, mix(a[k], b[k], t)]));
}

function lights(ms) {   // the two colors wanted right now
  const t = ms / 1000;
  if (!mouse.info.leds && section !== "lights") return [[.5, .56, .62], [.5, .56, .62]];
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
  return model === "core" ? [CYAN, CYAN] : [chosen, chosen];   // the first G502 is only ever blue
}

function frame(ms) {
  if (!mouse) return false;
  const gap = (ms - last) / 1000, dt = clamp(gap || .016, .001, .05); last = ms; keepPace(gap); if (!mouse) return false;
  let moving = !!grab;
  const go = (from, key, to, quick) => {
    const next = calm ? to : mix(from[key], to, 1 - Math.exp(-dt * quick)), there = Math.abs(to - next) < .001;
    if (!there) moving = true;
    from[key] = there ? to : next;
  };
  const spring = (key, to, pull, drag) => {
    if (calm) { now[key] = to; return; }
    speed[key] += ((to - now[key]) * pull - speed[key] * drag) * dt; now[key] += speed[key] * dt;
    if (Math.abs(to - now[key]) + Math.abs(speed[key]) > .002) moving = true; else { now[key] = to; speed[key] = 0; }
  };
  const p = place(), dark = root.dataset.theme === "dark" || root.dataset.room === "dark", intro = calm ? 1 : clamp((ms - started) / 1300), ease = 1 - (1 - intro) ** 4;
  if (intro < 1) moving = true;
  const [a, b] = ms - started > 500 || calm ? lights(ms) : [[0, 0, 0], [0, 0, 0]];
  const quick = section === "lights" || (section === "games" && rule === 0) ? 12 : 6;
  for (const [z, to, late] of [["z0", a, 700], ["z1", b, 950]]) for (let i = 0; i < 3; i++) {
    const want = ms - started > late || calm ? to[i] : 0, next = calm ? want : mix(now[z][i], want, 1 - Math.exp(-dt * quick));
    if (Math.abs(want - next) > .002) moving = true;
    now[z][i] = Math.abs(want - next) > .002 ? next : want;
  }
  for (const z of ["z0", "z1"]) { const c = hex(now[z]); if (c !== shown[z]) root.style.setProperty(`--${z}`, shown[z] = c); }
  const busy = moving || section === "games" || section === "lights";

  const out = p.y + p.h * .8 < 0;   // scrolled away: nothing to draw
  if (out !== shown.out) sheet.style.visibility = halos.style.visibility = (shown.out = out) ? "hidden" : "";
  if (out) return busy;

  go(now, "x", aim.x, 6); go(now, "y", aim.y, 6); go(now, "night", +dark, 4); go(now, "room", +(root.dataset.room === "dark"), 4); go(now, "wheel", aim.wheel, 9); go(now, "gone", aim.gone, 8);
  spring("apart", ms - started < 420 && !calm ? 1.7 : p.open > .85 ? 1 : 0, 62, 10.5);
  if (!grab) { spring("head", Math.round(now.head / 360) * 360, 22, 5); spring("pitch", 0, 22, 6); }
  for (const [i, key] of PARTS.entries()) {
    const part = parts[key], here = section === "buttons";
    go(part, "down", +(down.has(key) || (key === "G9" && shifted)), down.has(key) ? 40 : 16);
    go(part, "glow", !here ? 0 : lit.has(key) || down.has(key) || (key === "G9" && shifted) ? 1 : shifted && key !== "mode" ? .4 : 0, 14);
    const k = calm ? 1 : clamp((ms - shiftedAt - i * 38) / 620);   // G-Shift turns every button over
    part.flip = k < 1 && k > 0 && !["G9", "mode"].includes(key) ? (shifted ? 360 : -360) * k * k * (3 - 2 * k) : 0;
    if (k < 1) moving = true;
  }
  if (ms - sheen < 1100) moving = true;
  if (!calm) swing += dt;
  const drift = calm ? 0 : clamp(4 - (ms - touched) / 2000);   // floats a little, then rests
  const away = now.gone ** 2, float = Math.sin(swing * 1.1) * drift, start = 1 - ease, tilt = p.open > .5 ? .55 : 1;
  const look = {
    x: p.x + away * innerWidth * .75, y: p.y + start * innerHeight * .24 + Math.sin(swing * .8) * 5 * drift, h: p.h,
    pitch: clamp(p.pitch - now.y * 9 * tilt + now.pitch + start * 24, -8, 84), yaw: p.yaw + now.x * 13 * tilt + float * 1.6, heading: p.head + now.head + now.x * 4 * tilt - start * 120 + away * 140,
    apart: Math.max(-.02, now.apart + away * .9), wheel: now.wheel, sweep: now.x * .32 + Math.sin(swing * .5) * .06 * drift, shade: (1 - now.night) * ease * (1 - .35 * clamp(now.apart)) * clamp(p.y / p.h * 4),   // no shadow left behind by a mouse that has scrolled away
   
    reach: small.matches ? .16 : mix(2.5, .12, clamp((-Math.sin((p.head + now.head) * Math.PI / 180) - .55) * 4)),   // no cable across the words
    night: now.night, room: now.room, z0: now.z0, z1: now.z1, accent: mouse.info.leds ? chosen : CYAN, parts, shine: calm ? 0 : clamp((ms - sheen) / 1100),
  };
  rig.style.opacity = (p.fade ?? 1) * Math.min(1, ease * 1.6);
  halos.style.transform = `translate3d(${look.x}px, ${look.y}px, 0) scale(${p.h / 900})`;
  mouse.draw(look);

  const ready = small.matches || (p.open > .996 && now.apart > .8 && intro === 1 && now.gone < .02);
  if (ready !== shown.ready) { stage.classList.toggle("ready", shown.ready = ready); if (ready) { arrange(); demo(); } }
  if (ready && !small.matches) trace();
  return moving || busy || drift > 0;
}

// ------------------------------------------------------------------ it feels your mouse
const stir = () => { touched = performance.now(); wake(); };
addEventListener("pointermove", (e) => {
  if (grab && e.pointerId === grab.id) {   // turning it by hand
    const dx = e.clientX - grab.x, dy = e.clientY - grab.y, t = performance.now(), dt = Math.max(8, t - grab.t) / 1000; Object.assign(grab, { x: e.clientX, y: e.clientY, t });
    now.head -= dx * .45; now.pitch = clamp(now.pitch - dy * .25, -60, 45); speed.head = mix(speed.head, clamp(-dx * .45 / dt, -900, 900), .4); speed.pitch = 0;
    return stir();
  }
  if (e.pointerType === "touch") return;
  aim.x = clamp((e.clientX - innerWidth * .6) / (innerWidth * .5), -1, 1); aim.y = clamp((e.clientY - innerHeight / 2) / (innerHeight / 2), -1, 1); stir();
}, { passive: true });
slots.forEach((s) => s.addEventListener("pointerdown", (e) => {
  if (e.button || !mouse || e.target.closest("button")) return;
  s.setPointerCapture(e.pointerId); grab = { id: e.pointerId, x: e.clientX, y: e.clientY, t: performance.now() }; s.classList.add("held"); $(".hint").classList.add("known"); stir();
}));
for (const end of ["pointerup", "pointercancel"]) addEventListener(end, (e) => { if (grab?.id === e.pointerId) { if (performance.now() - grab.t > 90) speed.head = 0; grab = null; $$(".held").forEach((s) => s.classList.remove("held")); stir(); } });

// What a page can see of a real mouse: the clicks, the wheel, and the two thumb buttons. G-Shift, DPI
// and sniper never leave the mouse, so those are on the page's own button and labels.
const REAL = { 0: "G1", 1: "Wheel", 2: "G2", 3: "G4", 4: "G5" };
const overStage = (e) => section === "buttons" && !!e.target.closest?.("#stage");
addEventListener("mousedown", (e) => {
  const key = REAL[e.button]; if (!key) return;
  if (!e.target.closest?.("#shift")) { down.add(key); light(key, true); if (overStage(e)) stopDemo(); }
  if (e.button && overStage(e)) e.preventDefault();   // over the picture they only show themselves
  stir();
});
addEventListener("mouseup", (e) => {
  const key = REAL[e.button]; if (!key) return;
  setTimeout(() => { down.delete(key); wake(); }, 90); setTimeout(() => light(key, false), 420);
  if (e.button && overStage(e)) e.preventDefault();
});
for (const name of ["contextmenu", "auxclick"]) addEventListener(name, (e) => { if (overStage(e)) e.preventDefault(); });
addEventListener("blur", () => { down.clear(); if (shifted) setShift(false); wake(); });
addEventListener("wheel", (e) => {
  if (section !== "buttons") return;
  const key = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? "Tilt" : "Wheel";
  light(key, true); clearTimeout(light[key]); light[key] = setTimeout(() => light(key, false), 450);
}, { passive: true });
let scrolled = scrollY;
addEventListener("scroll", () => {
  aim.wheel -= (scrollY - scrolled) * .28; scrolled = scrollY;
  if (small.matches) aim.y = clamp((scrollY % 900) / 900 - .5, -.5, .5);
  look(); stir();
}, { passive: true });
addEventListener("resize", () => { arrange(); look(); stir(); });
document.addEventListener("visibilitychange", wake);

// ------------------------------------------------------------------ which section we're in
const sections = $$("section"), nav = $("nav");
function look() {
  const mid = innerHeight / 2, at = sections.find((s) => { const r = s.getBoundingClientRect(); return r.top <= mid && r.bottom > mid; });
  if (at && at.id !== section) { section = at.id; if (section === "games") pickRule(0); if (section === "buttons") demo(); else if (shifted) setShift(false); }
  const room = section === "lights" ? "dark" : "";
  if ((root.dataset.room ?? "") !== room) { if (room) root.dataset.room = room; else delete root.dataset.room; }
  nav.classList.toggle("on-band", sections.some((s) => { const r = s.getBoundingClientRect(); return r.top <= 34 && r.bottom > 34 && s.classList.contains("band"); }));
}

// ------------------------------------------------------------------ what it costs: the bars fill the first time they're seen
if (!calm) { const load = $(".load"); load.classList.add("waiting"); new IntersectionObserver(([e], o) => { if (e.isIntersecting) { load.classList.remove("waiting"); o.disconnect(); } }, { threshold: .6 }).observe(load); }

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
  const [skin, , says] = MODELS[name];
  answer.innerHTML = skin ? `${TICK}<span>${says}</span>` : `<span>${says} <a class="link" href="https://github.com/Ahmedxsaad/g502-hub/blob/main/docs/get-your-mouse-supported.md">Two safe commands help add it</a></span>`;
  dots.hidden = !["hero", "lightspeed", "spectrum"].includes(name);
  showApp();
  if (!mouse || !skin || mouse.name === skin) return;
  try { await swapTo(skin); } catch { /* it didn't load: keep this one */ }
  aim.gone = 0; stir();
}
async function swapTo(skin) {   // flies out in pieces, comes back as the other one, unless another was picked meanwhile
  const wanted = () => MODELS[model][0] === skin; await mouse.load(skin); if (!wanted()) return;
  if (!calm) { aim.gone = 1; stir(); await new Promise((r) => setTimeout(r, 420)); }
  if (!wanted()) return;
  await mouse.show(skin); sheen = performance.now() + 250;
  if (stage.classList.contains("ready")) arrange();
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
  li.addEventListener("pointerenter", () => { stopDemo(); light(key, true); }); li.addEventListener("pointerleave", () => light(key, false));
  const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
  g.innerHTML = '<path pathLength="1"/><circle/>'; lines.append(g); callouts[key] = { li, g, side };
}
function light(key, on) { const c = callouts[key]; if (!c) return; c.li.classList.toggle("on", on); c.g.classList.toggle("on", on); lit[on ? "add" : "delete"](key); wake(); }
function spots() {   // where each button is, inside the stage
  const box = stage.getBoundingClientRect(), s = stageSlot.getBoundingClientRect(), [w, h] = MICE.hero.size;
  return Object.fromEntries(KEYS.map(([key]) => {
    const [x, y] = mouse ? mouse.spot(key, 1) : MICE.hero.spots[key];
    return [key, mouse ? [x - box.x, y - box.y] : [s.x - box.x + x / w * s.width, s.y - box.y + y / h * s.height]];
  }));
}
function arrange() {   // the names line up beside the mouse, in the order of the buttons
  if (small.matches || (mouse && !mouse.look)) return;
  const where = spots();
  for (const side of ["l", "r"]) {
    let y = 30;
    Object.keys(callouts).filter((k) => callouts[k].side === side).sort((a, b) => where[a][1] - where[b][1]).forEach((key, n) => {
      const c = callouts[key], late = `${n * 60 + (side === "r" ? 100 : 0)}ms`;
      c.y = y = Math.max(y, where[key][1] - 40); y += 74;
      c.li.style.setProperty("--y", `${c.y}px`); c.li.style.setProperty("--late", late); c.g.style.setProperty("--late", late);
    });
  }
  trace(where);
}
function trace(where) {   // the lines stay on the buttons while the mouse moves
  const box = stage.getBoundingClientRect();
  for (const [key, { g, side, y }] of Object.entries(callouts)) {
    let [px, py] = where?.[key] ?? mouse.spot(key); if (!where) { px -= box.x; py -= box.y; }
    const edge = side === "l" ? 276 : box.width - 276, bend = side === "l" ? Math.min(px - 14, edge + 60) : Math.max(px + 14, edge - 60);
    g.firstChild.setAttribute("d", `M${edge} ${y}L${bend.toFixed(1)} ${y}L${px.toFixed(1)} ${py.toFixed(1)}`);
    g.lastChild.setAttribute("cx", px.toFixed(1)); g.lastChild.setAttribute("cy", py.toFixed(1));
  }
}

function setShift(on) {
  if (shifted === on) return;
  shifted = on; shiftedAt = sheen = performance.now(); shift.setAttribute("aria-pressed", on); light("G9", on);
  Object.values(callouts).forEach(({ li }) => {
    $("span", li).textContent = on ? li.dataset.shifted : li.dataset.alone;
    li.classList.remove("flip"); void li.offsetWidth; if (li.dataset.alone !== li.dataset.shifted) li.classList.add("flip");
  });
  stir();
}
let pressed = 0, stay = false;   // hold it, or tap it to keep it on
shift.addEventListener("pointerdown", (e) => { if (e.button) return; stopDemo(); shift.setPointerCapture(e.pointerId); pressed = performance.now(); stay = !shifted; setShift(true); });
for (const end of ["pointerup", "pointercancel", "lostpointercapture"]) shift.addEventListener(end, () => { if (!pressed) return; if (!stay || performance.now() - pressed > 350) setShift(false); pressed = 0; });
shift.addEventListener("click", (e) => { if (!e.detail) { stopDemo(); setShift(!shifted); } });   // from the keyboard
shift.addEventListener("contextmenu", (e) => e.preventDefault());
addEventListener("keydown", (e) => { if (e.key === "Shift" && section === "buttons" && !e.repeat) { stopDemo(); setShift(true); } });
addEventListener("keyup", (e) => { if (e.key === "Shift" && section === "buttons") setShift(false); });

let showing = 0, seen = false;   // it plays by itself until someone tries it
function demo() {
  clearTimeout(showing); if (seen || calm) return;
  const here = () => !seen && section === "buttons" && stage.classList.contains("ready"), steps = [[900, () => setShift(true)], [1900, () => setShift(false)], [1500, () => light("G5", true)], [700, () => light("G5", false)], [500, () => light("G1", true)], [700, () => light("G1", false)]];
  let i = 0; const next = () => { showing = setTimeout(() => { if (!here()) return; steps[i][1](); i = (i + 1) % steps.length; next(); }, steps[i][0]); };
  next();
}
function stopDemo() { if (seen) return; seen = true; clearTimeout(showing); setShift(false); ["G5", "G1"].forEach((k) => light(k, false)); }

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

// ------------------------------------------------------------------ the app's window: real screenshots, taken with the mouse you picked
const win = $(".window"), appTabs = $("#app .tabs"), say = $("#app .say"); let pageShown = PAGES[0];
const appTab = new Map(PAGES.map((page) => {
  const tab = el("button", { type: "button", textContent: page[0] }); tab.setAttribute("role", "tab"); appTabs.append(tab);
  tab.addEventListener("click", () => { pageShown = page; showApp(); }); return [page, tab];
}));
function showApp() {
  const kind = MODELS[model][0] ? model : "hero", folder = MODELS[kind][1], lit = LIT.includes(kind), title = $(`#model [value="${kind}"]`).textContent;
  appTab.get(PAGES[0]).hidden = !lit; if (!lit && pageShown === PAGES[0]) pageShown = PAGES[1];
  const [name, file, text] = pageShown, src = `screenshots/${folder ? `models/${folder}/` : ""}${file}.webp`;
  press([...appTab.values()], appTab.get(pageShown), "aria-selected"); say.textContent = text;
  let img = $$("img", win).find((e) => e.getAttribute("src") === src);
  if (!img) { img = el("img", { alt: `The ${name} page of G502 Hub with a ${title}`, loading: "lazy", width: 1920, height: 1200 }); img.setAttribute("src", src); win.append(img); }
  $$("img", win).forEach((e) => e.classList.toggle("on", e === img));
}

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
  const m = new Mouse(sheet); await m.show("hero"); mouse = m;
  if (scrollY > innerHeight / 2) now.apart = 0;
  started = touched = performance.now(); look(); wake();
  if (section === "games") pickRule(0);
} catch (error) { plain(error); }
function plain(why) {   // no WebGL: the plain photo. Logitech's server is away: our logo, and the buttons as a list
  console.warn("G502 Hub: showing a plain picture.", why); mouse = null; rig.hidden = true; dots.hidden = true; $(".hint").hidden = true; stage.classList.add("ready");
  slots.forEach((s) => s.append(el("img", { src: MICE.hero.url, alt: "", onerror() { root.classList.add("no-photo"); this.onerror = null; this.src = "logo.svg"; } })));
  arrange();
}
