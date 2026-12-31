"""Started with --tray before there's a tray, as at login before the panel is up (#32)."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication, QWidget

from g502hub.gui import app as app_mod


@pytest.fixture(autouse=True)
def qapp():
    return QApplication.instance() or QApplication([])


class Window(QObject):
    def __init__(self):
        super().__init__()
        self.visible, self.trays, self.shown = False, 0, 0

    def isVisible(self):
        return self.visible

    def _add_tray(self):
        self.trays += 1

    def _show_window(self):
        self.shown += 1
        self.visible = True


def tray_after(monkeypatch, checks):
    """A tray that shows up on the `checks`-th look (never, if None)."""
    looks = []

    def available():
        looks.append(1)
        return checks is not None and len(looks) >= checks
    monkeypatch.setattr(app_mod, "QSystemTrayIcon", SimpleNamespace(isSystemTrayAvailable=available))


def tick(timer, n):
    for _ in range(n):
        if timer.isActive():
            timer.timeout.emit()


def test_the_icon_is_added_when_the_tray_turns_up(monkeypatch):
    tray_after(monkeypatch, 3)
    window = Window()
    timer = app_mod._wait_for_tray(window, timeout_ms=5000, every_ms=500)
    tick(timer, 20)
    assert (window.trays, window.shown) == (1, 0) and not timer.isActive()


def test_the_window_opens_when_no_tray_turns_up(monkeypatch):
    tray_after(monkeypatch, None)
    window = Window()
    timer = app_mod._wait_for_tray(window, timeout_ms=5000, every_ms=500)
    tick(timer, 9)
    assert window.shown == 0 and timer.isActive()  # still waiting
    tick(timer, 20)
    assert (window.trays, window.shown) == (0, 1) and not timer.isActive()


def test_a_window_opened_meanwhile_is_left_alone(monkeypatch):
    tray_after(monkeypatch, None)
    window = Window()
    timer = app_mod._wait_for_tray(window, timeout_ms=5000, every_ms=500)
    window._show_window()  # started again from the app menu: the window came up
    tick(timer, 20)
    assert window.shown == 1 and not timer.isActive()


def test_a_late_tray_gets_the_menu_in_the_right_state():
    calls = []
    window = SimpleNamespace(
        state=SimpleNamespace(zones=["primary", "logo"]), live=SimpleNamespace(running=True),
        tray_live=SimpleNamespace(setVisible=lambda on: calls.append(("lights", on))),
        _make_tray=lambda: "tray", _live_changed=lambda running: calls.append(("live", running)))
    app_mod.MainWindow._add_tray(window)
    assert window.tray == "tray" and calls == [("lights", True), ("live", True)]


# ------------------------------------------------------------ the battery in the tray (#38)

class Tray:
    def setToolTip(self, text):
        self.tip = text

    def setIcon(self, icon):
        self.icon = icon


@pytest.fixture
def tray(monkeypatch, tmp_path):
    """A window with nothing but a tray icon; show(battery, ...) says what it shows."""
    from g502hub import settings
    monkeypatch.setattr(settings, "PATH", tmp_path / "settings.json")
    monkeypatch.setattr(app_mod, "battery_icon", lambda *battery: ("battery", *battery))
    window = SimpleNamespace(tray=Tray(), tr=lambda t: t, live=SimpleNamespace(running=False, effect="wave"),
                             state=SimpleNamespace(connected=True, asleep=None, battery=None))

    def show(battery, wanted=True, connected=True, asleep=None, live=False):
        settings.update(tray_battery=wanted)
        window.state.battery, window.state.connected, window.state.asleep = battery, connected, asleep
        window.live.running = live
        app_mod.MainWindow._show_tray(window)
        return window.tray.icon, window.tray.tip
    return show


def test_the_tray_icon_is_a_battery_only_if_wanted(tray):
    assert tray((87, False)) == (("battery", 87, False), "G502 Hub · Battery: 87 %")
    icon, tip = tray((87, True), wanted=False)
    assert not isinstance(icon, tuple) and tip == "G502 Hub · Battery: 87 %, charging"
    assert tray((87, True), live=True)[1].count("·") == 2  # the effect that's on, too


def test_a_mouse_without_a_battery_keeps_its_icon(tray):
    icon, tip = tray(None)
    assert not isinstance(icon, tuple) and tip == "G502 Hub"


def test_asleep_the_tray_shows_the_last_level_and_unplugged_none(tray):
    assert tray((40, False), connected=False, asleep="G502 X LIGHTSPEED")[0] == ("battery", 40, False)
    icon, tip = tray((40, False), connected=False)
    assert not isinstance(icon, tuple) and tip == "G502 Hub"


@pytest.fixture
def panel(monkeypatch, tmp_path):
    """panel(desktop, scheme, plasmarc, the look-and-feel's plasmarc) -> is the panel taken for a dark one?"""
    from g502hub.gui import chrome

    def is_dark(desktop, scheme="Dark", own=None, default=None):
        monkeypatch.setenv("XDG_CURRENT_DESKTOP", desktop)
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
        (tmp_path / "kdedefaults").mkdir(exist_ok=True)
        for path, text in ((tmp_path / "plasmarc", own), (tmp_path / "kdedefaults" / "plasmarc", default)):
            path.unlink(missing_ok=True)
            if text is not None:
                path.write_text(text)
        hints = SimpleNamespace(colorScheme=lambda: getattr(Qt.ColorScheme, scheme))
        monkeypatch.setattr(chrome, "QGuiApplication", SimpleNamespace(styleHints=lambda: hints))
        return chrome.panel_is_dark()
    return is_dark


def test_the_panel_follows_the_color_scheme(panel):
    assert panel("KDE", "Dark") and not panel("KDE", "Light")
    assert not panel("XFCE", "Light") and panel("sway", "Unknown")
    assert panel("GNOME", "Light") and panel("ubuntu:GNOME", "Light")  # its top bar is black anyway


def test_a_plasma_theme_of_its_own_decides(panel):
    assert panel("KDE", "Light", own="[Theme]\nname=breeze-dark\n")
    assert not panel("KDE", "Dark", own="[Theme]\nname=breeze-light\n")
    assert panel("KDE", "Light", default="[Theme]\nname=breeze-dark\n")  # Breeze Twilight
    assert not panel("KDE", "Light", own="[Theme]\nname=default\n", default="[Theme]\nname=breeze-dark\n")
    assert not panel("KDE", "Light", own="[Wallpapers]\nname=/dark.png\n")
    assert panel("KDE", "Light", own="[Wallpapers]\nusersWallpapers=/a.png\n\n[Theme]\nx=1\nname=McSur-dark\n")


@pytest.mark.parametrize("dark", [True, False])
@pytest.mark.parametrize("percent", [-1, 0, 3, 15, 16, 50, 100, 255])
def test_the_battery_can_be_seen_on_its_panel(monkeypatch, percent, dark):
    from g502hub.gui import chrome
    monkeypatch.setattr(chrome, "panel_is_dark", lambda: dark)
    behind = QColor("#1b1e20" if dark else "#eff0f1")
    for charging in (False, True):
        icon = chrome.battery_icon(percent, charging)
        for size in (16, 22, 24, 32, 44, 48, 64):
            image = QImage(size, size, QImage.Format.Format_RGB32)
            image.fill(behind)
            p = QPainter(image)
            p.drawPixmap(0, 0, icon.pixmap(size, size))
            p.end()
            row = [image.pixelColor(x, size // 2) for x in range(size)]
            assert max(abs(c.lightness() - behind.lightness()) for c in row) > 50


@pytest.mark.parametrize("dark", [True, False])
def test_the_logo_can_be_seen_on_its_panel(monkeypatch, dark):
    from g502hub.gui import chrome, theme
    monkeypatch.setattr(chrome, "panel_is_dark", lambda: dark)
    behind = QColor("#1b1e20" if dark else "#eff0f1")
    icon = chrome.tray_icon()
    for size in (16, 22, 24, 32, 44, 48, 64):
        image = QImage(size, size, QImage.Format.Format_RGB32)
        image.fill(behind)
        p = QPainter(image)
        p.drawPixmap(0, 0, icon.pixmap(size, size))
        p.end()
        half = [image.pixelColor(x, size // 2) for x in range(size)]
        assert sum(abs(c.lightness() - behind.lightness()) > 100 for c in half) >= size * 0.4  # its two sides
        cyan = QColor(theme.ACCENT).hue()
        assert any(abs(image.pixelColor(size // 2, y).hue() - cyan) < 12 and image.pixelColor(size // 2, y).saturation() > 150
                   for y in range(size // 2))  # the wheel, lit
        assert image.pixelColor(size // 2, size - 1 - size // 6) == behind  # the slit at the back: an H, not a blob


def test_the_battery_fills_with_the_level(monkeypatch):
    from g502hub.gui import chrome, theme

    def filled(percent, color):
        image = chrome._battery_pixmap(22, percent, False, False).toImage()
        return sum(image.pixelColor(x, 11).name() == QColor(color).name() for x in range(3, 17))
    assert [filled(p, theme.OK) for p in (50, 100)] == [7, 14]
    assert filled(30, theme.AMBER) == 4 and filled(10, theme.DANGER) == 2


def test_another_color_scheme_redraws_the_tray_icon(monkeypatch):
    changed, shown = [], []
    hints = SimpleNamespace(colorSchemeChanged=SimpleNamespace(connect=changed.append))
    monkeypatch.setattr(app_mod, "QGuiApplication", SimpleNamespace(styleHints=lambda: hints))
    monkeypatch.setattr(app_mod.QSystemTrayIcon, "isSystemTrayAvailable", staticmethod(lambda: True))

    class Main(QWidget):
        _show_window = _tray_live_toggled = quit = lambda self, *_: None

        def _show_tray(self, tray=None):
            shown.append(tray)
    window = Main()
    app_mod.MainWindow._make_tray(window).hide()
    changed[0]("Light")
    assert len(shown) == 2


# ------------------------------------------------------------ while the mouse is away

class Told(Tray):
    """A tray that counts what it's told: each time, the desktop's panel fetches all of it again."""

    def __init__(self):
        self.times = {"icon": 0, "tip": 0}

    def setToolTip(self, text):
        super().setToolTip(text)
        self.times["tip"] += 1

    def setIcon(self, icon):
        super().setIcon(icon)
        self.times["icon"] += 1


@pytest.fixture
def away(monkeypatch, tmp_path):
    """A window with a tray on Plasma, whose mouse is asleep at 80 %. away.look(n) -> how often the tray was told
    something while the app looked for the mouse n times, as it does every two seconds: it says that it looks, then
    that the mouse is asleep. away.reads counts how often the settings were read for it."""
    from g502hub import settings
    monkeypatch.setattr(settings, "PATH", tmp_path / "g502-hub" / "settings.json")
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    monkeypatch.setattr(app_mod.system, "udev_rule_status", lambda: "current")
    w = MagicMock(tr=lambda text: text, tray=Told(), live=SimpleNamespace(running=False, effect="wave"),
                  state=SimpleNamespace(connected=False, asleep="G502 X PLUS", battery=(80, False), connection="receiver",
                                        asleep_since=0, no_permission=False))
    for name in ("_status", "_show_away", "_show_battery", "_show_tray"):
        setattr(w, name, getattr(app_mod.MainWindow, name).__get__(w))
    a = SimpleNamespace(window=w, state=w.state, panel=tmp_path / "plasmarc", reads=0, load=settings.load)

    def load():
        a.reads += 1
        return a.load()
    monkeypatch.setattr(settings, "load", load)

    def look(times=1):
        w.tray.times.update(icon=0, tip=0)
        a.reads = 0
        for _ in range(times):
            w._status("busy", "Looking for the mouse…")
            w._status("info", "The G502 X PLUS is asleep or out of range.")
        return w.tray.times["icon"], w.tray.times["tip"]
    a.look = look
    w._show_battery()  # the mouse fell asleep (MainWindow._connected)
    assert w.tray.times == {"icon": 1, "tip": 1} and w.tray.tip == "G502 Hub · Battery: 80 %"
    return a


def test_looking_for_a_mouse_thats_away_leaves_the_tray_alone(away):
    assert away.look(30) == (0, 0) and away.reads == 0
    assert away.window.placeholder.show_asleep.call_count == 60  # the window goes on counting the minutes


def test_the_tray_is_told_once_of_each_thing_that_changed(away):
    away.state.battery = (79, False)
    assert away.look(5) == (1, 1) and away.window.tray.tip == "G502 Hub · Battery: 79 %"
    before = away.window.tray.icon.pixmap(22, 22).toImage()
    away.panel.write_text("[Theme]\nname=breeze-light\n")  # the panel's own theme, not the color scheme
    assert away.look(5) == (1, 1) and away.window.tray.icon.pixmap(22, 22).toImage() != before
    away.window.live.running = True
    away.window._show_tray()
    assert away.window.tray.tip.count("·") == 2 and away.look(5) == (0, 0)
    away.window.live.effect = "audio"  # another live effect
    assert away.look(5) == (1, 1)
    away.state.asleep = None  # its receiver was pulled out: the level is no longer known
    assert away.look(5) == (1, 1) and "Battery" not in away.window.tray.tip


def test_the_battery_icon_can_be_switched_on_while_the_mouse_is_away(away):
    from g502hub import settings
    tray = away.window.tray
    plain = tray.icon.pixmap(22, 22).toImage()
    for wanted in (True, False):
        settings.update(tray_battery=wanted)
        away.look(0)
        away.window._show_battery()  # what the switch in Settings asks for
        assert tray.times == {"icon": 1, "tip": 1}
        assert (tray.icon.pixmap(22, 22).toImage() != plain) == wanted
        assert away.look(5) == (0, 0)


def test_a_tray_that_turns_up_late_is_told_everything(away):
    late = away.window.tray = Told()  # what there is to say is the same, but this one hasn't heard it
    assert away.look(5) == (1, 1) and late.tip == "G502 Hub · Battery: 80 %"
