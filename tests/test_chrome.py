"""The window's frame: rail, top bar pills and menus (gui/chrome.py, gui/app.py)."""

import sys
from types import SimpleNamespace

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QImage, QMouseEvent, QPainter  # noqa: E402
from PySide6.QtCore import QEvent, QPointF, QRectF  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from g502hub import device  # noqa: E402
from g502hub.gui import app as app_mod, chrome, theme  # noqa: E402
from g502hub.gui.pages.lighting import LightingPage  # noqa: E402
from g502hub.gui.pages.assignments import AssignmentsPage  # noqa: E402
from g502hub.gui.pages.profiles import ProfilesPage  # noqa: E402
from g502hub.gui.pages.sensitivity import SensitivityPage  # noqa: E402
from g502hub.onboard import LedEffect  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_the_logo_is_the_same_in_the_app_and_its_icon(app, monkeypatch):
    """chrome.paint_logo() against the SVG that the menus show, drawn by Qt."""
    svg = pytest.importorskip("PySide6.QtSvg")
    for size in (38, 76, 256):
        ours, theirs = (QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied) for _ in range(2))
        for image, draw in ((ours, chrome.paint_logo),
                            (theirs, lambda p, r: svg.QSvgRenderer(theme.ASSETS + "/logo.svg").render(p, r))):
            image.fill(0)
            p = QPainter(image)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            draw(p, QRectF(0, 0, size, size))
            p.end()
        far = sum(max(abs(a - b) for a, b in zip(ours.pixelColor(x, y).getRgb(), theirs.pixelColor(x, y).getRgb())) > 60
                  for x in range(size) for y in range(size))
        assert far < size * size * 0.01
    monkeypatch.setitem(sys.modules, "PySide6.QtSvg", None)  # it can be missing: the logo is still there
    chrome._logo.cache_clear()
    assert chrome.app_icon().pixmap(64, 64).toImage().pixelColor(18, 32).lightness() > 240


def test_battery_is_green_then_amber_then_red_and_green_while_charging():
    assert chrome.battery_color(80, False) == theme.OK
    assert chrome.battery_color(40, False) == theme.AMBER
    assert chrome.battery_color(15, False) == theme.DANGER
    assert chrome.battery_color(5, True) == theme.OK


def test_the_battery_pill_says_the_level_and_marks_it_low(app):
    pill = chrome.BatteryPill()
    pill.show_battery(72, False)
    assert not pill.low and "72" in pill.toolTip()
    pill.show_battery(12, False)
    assert pill.low
    pill.show_battery(12, True)
    assert not pill.low and pill.sizeHint().width() > chrome.BatteryPill().sizeHint().width() - 1


def test_the_dpi_pill_shows_the_level(app):
    r = chrome.Readout()
    r.show_dpi(1600, 3, 4)
    assert (r.dpi, r.level, r.total) == (1600, 3, 4) and "3" in r.toolTip() and "4" in r.toolTip()
    assert r.sizeHint().width() > chrome.Readout().sizeHint().width()  # room for its dots


def mouse(product_id, index):
    dev = device.G502.__new__(device.G502)
    dev.product_id, dev.index = product_id, index
    return dev


def test_the_window_says_how_the_mouse_is_connected():
    assert mouse(0xC08B, device.CORDED).connection == "cable"
    assert mouse(0xC547, 1).connection == "receiver"
    assert mouse(device.POWERPLAY, 1).connection == "powerplay"
    assert mouse(0x409F, 1).connection == "wireless"  # the kernel's node doesn't say which receiver


def test_the_rail_starts_with_the_profiles_and_ends_its_first_part_with_lighting():
    """Lighting is hidden on mice without lights: there, it doesn't move the pages above it."""
    assert app_mod.RAIL[:4] == (ProfilesPage, SensitivityPage, AssignmentsPage, LightingPage)
    assert app_mod.RAIL_DIVIDER_AFTER is LightingPage and app_mod.FIRST_PAGE is SensitivityPage
    assert app_mod.RAIL[-2:] == app_mod.RAIL_BOTTOM


def test_rail_names_fit_before_being_cut(app):
    b = chrome.RailButton("GAMES & APPS", "games")
    font, text = b.label_font()
    assert text == "GAMES & APPS" and chrome.text_width(font, text) <= b.width()
    long = chrome.RailButton("EINSTELLUNGEN UND ANDERES", "settings")
    assert long.label_font()[1].endswith("…")  # only past the smallest size


def test_a_profile_wears_its_logo_color(app):
    lit = SimpleNamespace(state=SimpleNamespace(zones=[1, 2]))
    unlit = SimpleNamespace(state=SimpleNamespace(zones=[]))
    profile = SimpleNamespace(leds=[LedEffect(0x01, (0, 0, 255)), LedEffect(0x01, (255, 0, 64))])
    assert app_mod.MainWindow._profile_color(lit, profile) == "#ff0040"
    cycle = SimpleNamespace(leds=[LedEffect(0x03), LedEffect(0x03)])
    assert app_mod.MainWindow._profile_color(lit, cycle) == theme.ACCENT
    assert app_mod.MainWindow._profile_color(unlit, profile) == theme.ACCENT


def test_a_menu_row_runs_its_action_and_closes_the_menu(app):
    menu, ran = chrome.Menu(), []
    row = menu.row("Back up the mouse now", lambda: ran.append(1), icon="shield")
    dead = menu.row("Nothing to do")
    press = QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(5, 5), QPointF(5, 5), Qt.MouseButton.LeftButton,
                        Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    row.mouseReleaseEvent(press)
    assert ran == [1] and not dead.isEnabled()


def test_the_room_light_follows_the_scene_and_its_color(app):
    from PySide6.QtWidgets import QWidget
    back = chrome.Backdrop()
    back.resize(800, 500)
    back.stage = QWidget(back)
    back.stage.setGeometry(300, 60, 500, 440)
    back.stage.show()
    back.set_scene("mouse", "#ff2a4d")
    lit = back._pixmap().toImage()
    middle = lit.pixelColor(550, 330)
    assert middle.red() > middle.blue()  # the room takes the light's color around the mouse
    back.set_scene("page")
    assert back._pixmap().toImage().pixelColor(550, 330) != middle


def test_the_mouse_stands_on_its_light(app):
    from g502hub.gui.mouse_view import MouseView
    view = MouseView()
    view.resize(500, 700)
    view.set_ambient("#14b4ff")
    key = view._backdrop_key
    view._backdrop_pixmap()
    assert view._backdrop_key != key and view._backdrop_key[-1] == "#14b4ff"


def test_an_update_shows_in_the_top_bar_and_on_about(app):
    from g502hub.gui.updates import Release, Updates
    u = Updates()
    about = chrome.RailButton("ABOUT", "about")
    window = SimpleNamespace(updates=u, update_pill=chrome.UpdatePill(), tr=lambda t: t,
                             pages=[app_mod.AboutPage.__new__(app_mod.AboutPage)],
                             rail_group=SimpleNamespace(button=lambda i: about))
    app_mod.MainWindow._show_update_signs(window)
    assert window.update_pill.isHidden() and not about.badge
    u.latest = Release("99.0.0", "https://example.invalid/release")
    app_mod.MainWindow._show_update_signs(window)
    assert not window.update_pill.isHidden() and about.badge and "99.0.0" in window.update_pill.text()


def test_the_status_gets_a_check_when_saved_and_none_when_cleared(app):
    from types import SimpleNamespace
    from g502hub.gui.app import MainWindow
    from g502hub.gui.widgets import ElideLabel
    from PySide6.QtWidgets import QLabel
    from PySide6.QtCore import QTimer
    w = SimpleNamespace(status_label=ElideLabel(), status_icon=QLabel(), _status_timer=QTimer(),
                        state=SimpleNamespace(connected=True))
    MainWindow._status(w, "ok", "Saved to the mouse")
    assert not w.status_icon.isHidden() and w.status_label.text() == "Saved to the mouse"
    MainWindow._status(w, "info", "Reading the mouse…")
    assert w.status_icon.isHidden()
    MainWindow._status(w, "error", "Couldn't save")
    assert not w.status_icon.isHidden()
    MainWindow._clear_status(w)
    assert w.status_icon.isHidden() and w.status_label.text() == ""


def test_the_rail_names_pages_without_building_them(app):
    from g502hub.gui.app import RAIL
    assert [k.rail_title() for k in RAIL][:3] == ["PROFILES", "SENSITIVITY", "BUTTONS"]
    assert all(k.rail_title() for k in RAIL)
