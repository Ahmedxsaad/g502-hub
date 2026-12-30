"""Started with --tray before there's a tray, as at login before the panel is up (#32)."""

from types import SimpleNamespace

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import QObject
from PySide6.QtWidgets import QApplication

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


def test_the_battery_icon_is_the_desktops_own(monkeypatch):
    from g502hub.gui import chrome
    themes = {"breeze": lambda n: n[8:11].isdigit(), "adwaita": lambda n: "level" in n, "plain": lambda n: n.count("-") < 3 and not any(c.isdigit() for c in n)}

    def name(theme, *battery):
        monkeypatch.setattr(chrome, "QIcon", SimpleNamespace(hasThemeIcon=themes[theme], fromTheme=lambda n: n))
        return chrome.battery_icon(*battery)
    assert [name("breeze", p, False) for p in (0, 4, 16, 84, 100, 130)] == [
        "battery-000", "battery-000", "battery-020", "battery-080", "battery-100", "battery-100"]
    assert name("breeze", 52, True) == "battery-050-charging"
    assert (name("adwaita", 52, False), name("adwaita", 52, True), name("adwaita", 100, True)) == (
        "battery-level-50-symbolic", "battery-level-50-charging-symbolic", "battery-level-100-charged-symbolic")
    assert [name("plain", p, c) for p, c in ((90, False), (50, True), (20, False), (5, False))] == [
        "battery-full", "battery-good-charging", "battery-low", "battery-caution"]


@pytest.mark.parametrize("percent", [-1, 0, 3, 50, 100, 255])
def test_a_theme_without_battery_icons_gets_one_drawn(monkeypatch, percent):
    from g502hub.gui import chrome
    monkeypatch.setattr(chrome.QIcon, "hasThemeIcon", staticmethod(lambda n: False))
    for charging in (False, True):
        icon = chrome.battery_icon(percent, charging)
        for size in (16, 22, 32, 48, 64):
            image = icon.pixmap(size, size).toImage()
            assert not image.isNull() and any(image.pixelColor(x, image.height() // 2).alpha() for x in range(image.width()))
