#!/usr/bin/env python3
"""Take the README / website screenshots in a demo setup.

    QT_QPA_PLATFORM=offscreen tools/screenshots.py
    QT_QPA_PLATFORM=offscreen tools/screenshots.py --models

Needs no mouse and opens no /dev: a G502 HERO is simulated from its memory dump in
tests/fixtures, with made-up macros, rules, scripts, activity and screen (no screen sharing;
the scripts don't run, so lupa isn't needed). Settings
go to a throwaway folder. Every page is saved as the full window in docs/screenshots/ (for the
README). For the website, pages that show the mouse are saved as just the rail and settings
panel (website/screenshots/NAME-panel.webp), shown there next to Logitech's photo loaded live
from logitechg.com, and Profiles as the full window.

--hero lays three of the saved windows out as the README's first picture (docs/screenshots/hero.webp).

--models saves the Buttons page of every supported model, for the README's "Supported mice"
table (docs/screenshots/models/<model.slug>.webp). --model SLUG does one of them.
"""

import json
import os
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="g502hub-shots-")
os.environ.setdefault("QT_SCALE_FACTOR", "2")

import numpy as np  # noqa: E402
from PySide6.QtCore import QRectF, QSize, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from g502hub import backup, computer, context, device, onboard, scripts, settings  # noqa: E402
from g502hub.effects import luaenv, screen  # noqa: E402
from g502hub.macros import Macro, Step  # noqa: E402
from g502hub.rules import Rule  # noqa: E402

FULL = ROOT / "docs" / "screenshots"
SITE = ROOT / "website" / "screenshots"

device.G502.set_led = lambda self, *a, **k: None  # screenshots never touch the lights

if "--models" in sys.argv:
    for m in device.ALL_MODELS:
        subprocess.run([sys.executable, __file__, "--model", m.slug], check=True)
    sys.exit()
ONE = "--model" in sys.argv
MODEL = device.ALL_MODELS[0]
if "--model" in sys.argv:
    MODEL = next((m for m in device.ALL_MODELS if m.slug == sys.argv[sys.argv.index("--model") + 1]), None)
    if MODEL is None:
        sys.exit("--model takes one of: " + ", ".join(m.slug for m in device.ALL_MODELS))


class FixtureMouse(device.G502):
    """A model simulated from its memory dump in tests/fixtures . Slots the dump doesn't
    hold get a copy of its first profile; writes stay in memory."""

    def __init__(self, *a, **k):
        from g502hub.gui.photo import PHOTOS
        pid = MODEL.device_id.split(":")[1]
        fixtures = ROOT / "tests" / "fixtures"
        dump = next(p for p in (fixtures / f"onboard-{pid}.json", fixtures / f"onboard-{pid}-probe.json") if p.exists())
        dump = json.loads(dump.read_text())
        r = bytes.fromhex(dump["description"])
        self._onboard_info = device.OnboardInfo(*r[:7], int.from_bytes(r[7:9], "big"), r[9], r[10])
        size = self._onboard_info.sector_size
        self.sectors = {int(k, 16): bytes.fromhex(v) for k, v in dump["sectors"].items()}
        # A mouse G HUB never set up runs its factory profile, and the app copies it over (#19)
        first = self.sectors.get(1) or onboard.seal(self.sectors[device.ROM + 1])
        directory = onboard.Directory.decode(self.sectors[0])
        for entry in directory.entries if directory else ():
            self.sectors.setdefault(entry.sector, first)
        if device.ROM not in self.sectors:
            rom = [onboard.DirEntry(device.ROM + n + 1, True) for n in range(self._onboard_info.rom_profile_count)]
            self.sectors[device.ROM] = onboard.Directory(rom).encode(size)
            self.sectors.update({e.sector: first for e in rom})
        self.blank = b"\xff" * size
        effects = {0x00: 0, 0x01: 1, 0x03: 2, 0x0A: 3}
        # RGB (0x8070), from the owner's report when the fixture has its features
        rgb = "0x8071" in dump.get("features", ())  # the X PLUS: one light
        lights = rgb or "0x8070" in dump["features"] if "features" in dump else bool(PHOTOS[MODEL.photo].leds)
        self.zones = [device.LedZone(0, 1, effects), device.LedZone(1, 2, effects)] if lights else []
        if rgb:
            self.zones = [device.LedZone(0, 1, effects, feature=device.RGB_EFFECTS)]
        # A battery level, made up, where the app would show one (0x1004, or 0x1001 through the kernel)
        features = set(dump.get("features", ()))
        self.has_battery = bool(features & {"0x1004", "0x1001"} if features else MODEL.receivers)
        self.product_id = (MODEL.cable or MODEL.nodes)[0]
        profile = onboard.Profile.decode(first)  # it starts at its default DPI level
        levels = [n for n, _ in profile.dpi_levels()]
        self.dpi_index = profile.default_dpi_index if profile.default_dpi_index in levels else levels[0]
        self.index, self.path, self.current = 0xFF, "/dev/null", 1
        self.hidpp = SimpleNamespace(index=0xFF, feature_index=lambda f: None, close=lambda: None, path="/dev/null")
        if directory is None:  # copied already, as the app does on first use, so the picture shows no notice
            self.current = device.ROM + 1
            self.init_user_profiles()

    def exclusive(self, timeout=10.0):
        from contextlib import nullcontext
        return nullcontext()

    def close(self):
        pass

    def name(self):
        return MODEL.name

    def firmware(self):
        return [(0, "U1  69.00.B0009" if MODEL is device.ALL_MODELS[0] else "U1  01.00.B0001")]

    def dpi_ranges(self, sensor=0):
        return [(100, 25600, 50)]

    def report_intervals(self):
        return [1, 2, 4, 8]

    def get_report_interval(self):
        return 1

    def set_report_interval(self, ms):
        pass

    def led_zones(self):
        return self.zones

    def set_led_software_control(self, on):
        pass

    def battery(self):
        return (80, False) if self.has_battery else None  # made up, like the demo activity

    def get_mode(self):
        return device.MODE_ONBOARD

    def set_mode(self, mode):
        pass

    def read_sector(self, sector):
        return self.sectors.get(sector, self.blank)

    def _write_once(self, sector, data, sealed):
        self.sectors[sector] = bytes(data)

    def get_current_profile(self):
        return self.current

    def set_current_profile(self, sector):
        self.current = sector

    def get_current_dpi_index(self):
        return self.dpi_index

    def set_current_dpi_index(self, index):
        self.dpi_index = index

    has_button_spy = True  # so Profiles shows the ones kept on the computer; none is turned on here

    def spy_button_count(self):
        return 11

    def spy_start(self):
        raise OSError("no button spy for a simulated mouse")

    def spy_stop(self):
        pass


from g502hub.gui import state as gui_state  # noqa: E402

gui_state.G502 = FixtureMouse
backup.save = lambda *a, **k: None  # never into the real backups folder


class DemoScreen:
    """A made-up screen for the sampler: a sunset, pink at the left and blue in the middle."""

    def __init__(self, restore_token=None, size=(64, 36), fps=30):
        self.restore_token, self.state, self.error, self.source_size = None, "running", None, (2560, 1440)
        y, x = np.mgrid[0:36, 0:64]
        middle = np.exp(-(((x - 34) / 15) ** 2 + ((y - 18) / 11) ** 2))[..., None]
        side = np.stack([255 - x * 1.5, 30 + y * 1.0, 130 + x * 1.2], -1)
        self._frame = (side * (1 - middle) + np.array([0, 190, 255]) * middle).clip(0, 255).astype(np.uint8)

    def start(self):
        pass

    stop = start

    def frame(self):
        return self._frame


screen.ScreenCapture = DemoScreen


def demo_art():
    """A drawn cover for the video that "plays" (nobody's artwork)."""
    art = QImage(240, 240, QImage.Format.Format_RGB32)
    p = QPainter(art)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    sky = QLinearGradient(0, 0, 0, 240)
    for at, color in ((0, "#2b1b4d"), (0.55, "#c2476b"), (1, "#ffb067")):
        sky.setColorAt(at, QColor(color))
    p.fillRect(art.rect(), sky)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#ffe2a8"))
    p.drawEllipse(80, 90, 80, 80)
    p.setBrush(QColor("#1a1230"))
    p.drawRect(0, 172, 240, 68)
    p.end()
    path = Path(os.environ["XDG_CONFIG_HOME"]) / "art.png"
    art.save(str(path))
    return path.as_uri()


DEMO = context.Context(
    app="firefox", title="lofi hip hop radio 📚 beats to relax/study to - YouTube — Mozilla Firefox", pid=None,
    game=None, media=(context.Media(player="plasma-browser-integration", identity="Firefox",
                                    title="lofi hip hop radio 📚 beats to relax/study to", artist="Lofi Girl",
                                    album="", url="https://www.youtube.com/watch?v=jfKfPfyJRdk",
                                    status="Playing", art=demo_art()),))


IDLE = context.Context(app="firefox", title="Mozilla Firefox", pid=None, game=None, media=())
NOW = [IDLE]  # what the demo "is doing" for the current shot


class DemoWatcher:
    errors = {}

    def start(self):
        pass

    def stop(self):
        pass

    def current(self):
        return NOW[0]


context.ContextWatcher = DemoWatcher


def demo_profiles():
    """Three profiles on the computer, made from the mouse's first one; returns their ids by name."""
    first, ids = onboard.Profile.decode(FixtureMouse().read_sector(1)), {}
    for name, color, levels in (("Blender", (255, 138, 0), (800, 1600, 0, 0, 0)),
                                ("Counter-Strike 2", (255, 30, 30), (400, 800, 1600, 0, 0)),
                                ("Might and Magic", (0, 200, 120), (1200, 2400, 3200, 6400, 0))):
        p = onboard.Profile.decode(first.encode())
        p.name, p.dpi, p.default_dpi_index, p.shift_dpi_index = name, list(levels), 1, 0
        for block in range(2):
            p.set_led(block, onboard.LedEffect(0x01, color))
        ids[name] = computer.Store().add(p, MODEL.device_id).id
    return ids


ON_COMPUTER = demo_profiles()
settings.update(tour_done=True, macros=[m.to_dict() for m in (
    Macro("Copy line", [Step("key", {"combo": "home"}), Step("key", {"combo": "shift+end"}),
                        Step("delay", {"ms": 30}), Step("key", {"combo": "ctrl+c"})], target="mouse"),
    Macro("Build and edit", [Step("key", {"combo": "q"}), Step("delay", {"ms": 40}), Step("key", {"combo": "f"})],
          mode="while-held", target="app"),
    Macro("GG", [Step("text", {"text": "gg wp"})], target="app"))], rules=[
    Rule("YouTube", "media", "youtube", lighting="color", color="#ff1e1e").to_dict(),
    Rule("Anime night", "media", "one piece", lighting="breathing", color="#ff8a00").to_dict(),
    Rule("Any Steam game", "game", "any", lighting="art", slot=1).to_dict(),
    Rule("Counter-Strike 2", "game", "730", lighting="game", profile=ON_COMPUTER["Counter-Strike 2"]).to_dict(),
], live={"effect": "screen", "on": False, "options": {"screen": {"dpi_area": "left"}}}, colors=["#ff2d95", "#7c4dff", "#00e5ff"])

from g502hub.gui import lua_engine, macro_engine, theme, updates  # noqa: E402
from g502hub.gui.pages.scripts import EXAMPLES  # noqa: E402


class DemoScript:
    """A script that looks like it's running, but isn't."""

    loading = stopped = False

    def __init__(self, source, host, name="", *, wait=True, on_loaded=None):
        self.abort = threading.Event()
        on_loaded(None)

    def fire(self, *a):
        pass

    def idle(self):
        return True

    def stop(self, wait=0):
        self.stopped = True


macro_engine.MacroEngine._start = lambda self: None  # nobody presses a button, nothing gets played
lua_engine.LuaScript, lua_engine.lua_available, luaenv.check_syntax = DemoScript, lambda: True, lambda source: None
settings.update(lua_scripts=scripts.dump({1: scripts.ProfileScript(True, EXAMPLES[1][1]),
                                          2: scripts.ProfileScript(True, EXAMPLES[2][1])}))

updates.Updates.check_if_due = lambda self: None  # no network
from g502hub.gui.app import RAIL, MainWindow  # noqa: E402

app = QApplication(sys.argv[:1])
app.setStyle("Fusion")
app.setPalette(theme.palette())
app.setStyleSheet(theme.STYLESHEET)
w = MainWindow()
w.resize(1280, 800)
w.show()
(FULL / "models").mkdir(parents=True, exist_ok=True)
SITE.mkdir(parents=True, exist_ok=True)


def shots():
    pages = {k.__name__.removesuffix("Page").lower(): k for k in RAIL}

    def show(name):
        w.open_page(pages[name])
        return w.page_of(pages[name])
    if ONE:
        yield f"models/{MODEL.slug}", lambda: show("assignments")
        return
    yield "lighting-live", lambda: (w.live.start("screen"), show("lighting").mode.group.button(1).click())
    yield "lighting", lambda: (w.live.stop(), show("lighting").mode.group.button(0).click())
    yield "games", lambda: (NOW.__setitem__(0, DEMO), show("games"))
    yield "sensitivity", lambda: (NOW.__setitem__(0, IDLE), w.rules.live.set_override(None), show("sensitivity"))
    yield "assignments", lambda: show("assignments")
    yield "profiles", lambda: show("profiles")
    yield "macros", lambda: (m := show("macros")).edit(m.engine.macros[0])
    yield "scripts", lambda: show("scripts")
    yield "about", lambda: show("about")


def hero():
    """Lighting in front, Games & apps and Profiles behind it, on the app's own dark with its light."""
    W, H, card = 2400, 1260, QSize(1600, 1000)
    out = QImage(W, H, QImage.Format.Format_RGB32)
    out.fill(QColor("#07080c"))
    p = QPainter(out)
    p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
    for x, y, r, color, alpha in ((640, 1000, 900, "#ff2d95", 60), (1750, 950, 950, "#14b4ff", 80)):
        g = QRadialGradient(x, y, r)
        c = QColor(color)
        for at, a in ((0, alpha), (0.5, alpha // 3), (1, 0)):
            c.setAlpha(a)
            g.setColorAt(at, c)
        p.fillRect(out.rect(), g)
    for name, x, y, scale, dim in (("games", 40, 95, 0.72, 0.38), ("profiles", 1208, 95, 0.72, 0.38),
                                   ("lighting-live", 400, 158, 1.0, 0)):
        shot = QImage(str(FULL / f"{name}.webp"))
        r = QRectF(x, y, card.width() * scale, card.height() * scale)
        p.setPen(Qt.PenStyle.NoPen)
        for n in range(30, 0, -3):  # a soft shadow
            p.setBrush(QColor(0, 0, 0, 16))
            p.drawRoundedRect(r.adjusted(-n, -n + 14, n, n + 14), 18 + n, 18 + n)
        path = QPainterPath()
        path.addRoundedRect(r, 18, 18)
        p.save()
        p.setClipPath(path)
        p.drawImage(r, shot)
        p.fillRect(r, QColor(7, 8, 12, round(255 * dim)))
        p.restore()
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(255, 255, 255, 38), 2))
        p.drawRoundedRect(r, 18, 18)
    p.end()
    out.save(str(FULL / "hero.webp"), "WEBP", 90)
    print(f"saved {FULL / 'hero'}.webp")


def run(it=None, wait=0):
    if not (w.state.connected and w.state.profiles):
        if wait > 60:
            sys.exit("The simulated mouse didn't load.")
        QTimer.singleShot(250, lambda: run(it, wait + 1))
        return
    it = it or shots()
    try:
        name, action = next(it)
    except StopIteration:
        w.quit()
        return
    action()

    def save(tries=0):
        if not w.view.skin.ready and tries < 60:  # the photo is still downloading
            QTimer.singleShot(500, lambda: save(tries + 1))
            return
        if name != "games":
            w._clear_status()  # what the shot before left there
        image = w.grab().toImage()
        full = image.scaledToWidth(1920, Qt.TransformationMode.SmoothTransformation)
        full.save(str(FULL / f"{name}.webp"), "WEBP", 88)
        print(f"saved {FULL / name}.webp")
        if ONE or name in ("macros", "scripts", "about"):
            pass  # the README only (About shows Logitech's photo, which the site never hosts)
        elif w.center.currentWidget() is w.view:
            # The rail and settings panel alone: the website puts Logitech's photo next to it, live
            ratio = image.devicePixelRatio()
            panel = w.rail.width() + w.side.width()
            crop = image.copy(0, round(72 * ratio), round(panel * ratio), round((w.height() - 72) * ratio))
            crop.save(str(SITE / f"{name}-panel.webp"), "WEBP", 88)
            print(f"saved {SITE / name}-panel.webp")
        else:
            full.save(str(SITE / f"{name}.webp"), "WEBP", 88)
            print(f"saved {SITE / name}.webp")
        run(it)
    # a rule stays 3 s after what it matched ends: let YouTube's color go
    QTimer.singleShot(4500 if name == "sensitivity" else 1200, save)


if "--hero" in sys.argv:
    hero()
    w.quit()
    sys.exit()
QTimer.singleShot(300, run)
app.exec()
