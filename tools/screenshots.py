#!/usr/bin/env python3
"""Take the README / website screenshots in a demo setup.

    QT_QPA_PLATFORM=offscreen tools/screenshots.py
    QT_QPA_PLATFORM=offscreen tools/screenshots.py --models

Needs the mouse plugged in (the pages show its real profiles), but never
changes it: LED writes are switched off and the rules use made-up activity.
Settings go to a throwaway folder. Every page is saved as the full window in
docs/screenshots/ (for the README). For the website, pages that show the mouse
are saved as just the rail and settings panel (website/screenshots/NAME-panel.webp),
shown there next to Logitech's photo loaded live from logitechg.com, and pages
without the mouse as the full window.

--models saves the Assignments page of every supported model, for the README's
"Supported mice" table (docs/screenshots/models/<model.slug>.webp). It needs no
mouse: each model is simulated from its memory dump in tests/fixtures, and nothing
opens /dev. --model SLUG does one of them.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["XDG_CONFIG_HOME"] = tempfile.mkdtemp(prefix="g502hub-shots-")
os.environ.setdefault("QT_SCALE_FACTOR", "2")

from PySide6.QtCore import Qt, QTimer  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from g502hub import backup, context, device, onboard, settings  # noqa: E402
from g502hub.rules import Rule  # noqa: E402

FULL = ROOT / "docs" / "screenshots"
SITE = ROOT / "website" / "screenshots"

device.G502.set_led = lambda self, *a, **k: None  # screenshots never touch the lights

if "--models" in sys.argv:
    for m in device.ALL_MODELS:
        subprocess.run([sys.executable, __file__, "--model", m.slug], check=True)
    sys.exit()
MODEL = None
if "--model" in sys.argv:
    MODEL = next((m for m in device.ALL_MODELS if m.slug == sys.argv[sys.argv.index("--model") + 1]), None)
    if MODEL is None:
        sys.exit("--model takes one of: " + ", ".join(m.slug for m in device.ALL_MODELS))


class FixtureMouse(device.G502):
    """A model simulated from its memory dump in tests/fixtures (--model). Slots the dump doesn't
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
        lights = "0x8070" in dump["features"] if "features" in dump else bool(PHOTOS[MODEL.photo].leds)
        self.zones = [device.LedZone(0, 1, effects), device.LedZone(1, 2, effects)] if lights else []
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
        return [(0, "U1  01.00.B0001")]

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

    def spy_start(self):
        raise OSError("no button spy for a simulated mouse")

    def spy_stop(self):
        pass


if MODEL:
    from g502hub.gui import state as gui_state
    gui_state.G502 = FixtureMouse
    backup.save = lambda *a, **k: None  # never into the real backups folder

DEMO = context.Context(
    app="firefox", title="lofi hip hop radio 📚 beats to relax/study to - YouTube — Mozilla Firefox", pid=None,
    game=None, media=(context.Media(player="plasma-browser-integration", identity="Firefox",
                                    title="lofi hip hop radio 📚 beats to relax/study to", artist="Lofi Girl",
                                    album="", url="https://www.youtube.com/watch?v=jfKfPfyJRdk",
                                    status="Playing"),))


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
settings.update(rules=[
    Rule("YouTube", "media", "youtube", lighting="color", color="#ff1e1e").to_dict(),
    Rule("Anime night", "media", "one piece", lighting="breathing", color="#ff8a00").to_dict(),
    Rule("Any Steam game", "game", "any", lighting="art", slot=1).to_dict(),
    Rule("Counter-Strike 2", "game", "730", lighting="game").to_dict(),
], live={"effect": "screen", "on": False}, colors=["#ff2d95", "#7c4dff", "#00e5ff"])

from g502hub.gui import theme  # noqa: E402
from g502hub.gui.app import MainWindow  # noqa: E402

app = QApplication(sys.argv[:1])
app.setStyle("Fusion")
app.setPalette(theme.palette())
app.setStyleSheet(theme.STYLESHEET)
w = MainWindow()
w.resize(1280, 800)
w.show()
(FULL / "models").mkdir(parents=True, exist_ok=True)
SITE.mkdir(parents=True, exist_ok=True)
NEON = {0: QColor("#ff2d95"), 1: QColor("#00e5ff")}


def shots():
    page = {type(p).__name__: i for i, p in enumerate(w.pages)}
    if MODEL:
        yield f"models/{MODEL.slug}", lambda: w.rail_group.button(page["AssignmentsPage"]).click()
        return
    lp = w.pages[page["LightingPage"]]
    yield "lighting-live", lambda: (w.rail_group.button(page["LightingPage"]).click(), lp.mode.group.button(1).click(),
                                    lp.live_effects.set_value("screen"), lp._live_selected("screen"),
                                    w.view.set_live(NEON), lp.live_toggle.setText("Turn off"),
                                    lp.live_toggle.setObjectName(""), lp.live_toggle.style().polish(lp.live_toggle))
    yield "lighting", lambda: (lp.mode.group.button(0).click(), lp.stack.setCurrentIndex(0), w.view.set_live({}))
    yield "games", lambda: (NOW.__setitem__(0, DEMO), w.rail_group.button(page["GamesPage"]).click())
    yield "sensitivity", lambda: (NOW.__setitem__(0, IDLE), w.rail_group.button(page["SensitivityPage"]).click())
    yield "assignments", lambda: w.rail_group.button(page["AssignmentsPage"]).click()
    yield "profiles", lambda: w.rail_group.button(page["ProfilesPage"]).click()
    yield "about", lambda: w.rail_group.button(page["AboutPage"]).click()


def run(it=None, wait=0):
    if not (w.state.connected and w.state.profiles):
        if wait > 60:
            sys.exit("The mouse isn't connected; plug it in and try again.")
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
        image = w.grab().toImage()
        full = image.scaledToWidth(1920, Qt.TransformationMode.SmoothTransformation)
        full.save(str(FULL / f"{name}.webp"), "WEBP", 88)
        print(f"saved {FULL / name}.webp")
        if MODEL:
            pass  # the README only
        elif w.center.currentWidget() is w.view:
            # The rail and settings panel alone: the website puts Logitech's photo next to it, live
            ratio = image.devicePixelRatio()
            panel = w.side.geometry().right() + 1
            crop = image.copy(0, round(64 * ratio), round(panel * ratio), round((w.height() - 64) * ratio))
            crop.save(str(SITE / f"{name}-panel.webp"), "WEBP", 88)
            print(f"saved {SITE / name}-panel.webp")
        else:
            full.save(str(SITE / f"{name}.webp"), "WEBP", 88)
            print(f"saved {SITE / name}.webp")
        run(it)
    QTimer.singleShot(900, save)


QTimer.singleShot(300, run)
app.exec()
