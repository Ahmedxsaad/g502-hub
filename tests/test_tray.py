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
