"""The picture's color cycle and breathing run in step with the mouse's."""

import time
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication  # noqa: E402

from g502hub.gui import mouse_view  # noqa: E402
from g502hub.gui.state import MouseState  # noqa: E402
from g502hub.onboard import LedEffect  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def fake_state(leds, live=False):
    profile = SimpleNamespace(leds=leds)
    s = SimpleNamespace(connected=True, zones=[0, 1], live_leds=live, led_epoch={}, preview_led=MagicMock())
    s.profile = lambda: profile
    return s


def test_only_animated_lights_are_restarted(app):
    cycle = LedEffect.cycle(4000)
    fixed = LedEffect.fixed((255, 0, 0))
    s = fake_state([fixed, cycle])
    MouseState.sync_leds(s)
    s.preview_led.assert_called_once_with(1, cycle)  # the logo's cycle starts over; a fixed color has no phase


def test_live_lighting_is_left_alone(app):
    s = fake_state([SimpleNamespace(effect=0x0A)] * 2, live=True)
    MouseState.sync_leds(s)
    s.preview_led.assert_not_called()


def test_drift_is_caught_up_only_after_a_while(app):
    breathing = SimpleNamespace(effect=0x0A)
    s = fake_state([breathing, breathing])
    s.led_epoch = {0: time.monotonic(), 1: time.monotonic() - 3600}
    MouseState.sync_leds(s, older_than=900)
    s.preview_led.assert_called_once_with(1, breathing)


def test_a_restart_on_the_mouse_restarts_the_picture(app):
    sent = []
    s = SimpleNamespace(_led_pending={0: "cycle"}, connected=True, led_epoch={}, ledsSynced=MagicMock(),
                        live_leds=False)
    dev = SimpleNamespace(set_led=lambda z, e, persistence: sent.append((z, e, persistence)))
    s.bridge = SimpleNamespace(call=lambda job, done=None: done(job(dev), None))
    before = time.monotonic()
    MouseState._send_led_preview(s)
    assert sent == [(0, "cycle", 0)]  # RAM only: nothing saved
    assert s.led_epoch[0] >= before
    s.ledsSynced.emit.assert_called_once()


def test_the_saved_lighting_never_pushes_a_rule_off_the_mouse(app):
    sent = []
    s = SimpleNamespace(_led_pending={0: "fixed"}, connected=True, led_epoch={}, ledsSynced=MagicMock(),
                        live_leds=True)  # a rule's lighting is showing
    dev = SimpleNamespace(set_led=lambda z, e, persistence: sent.append(z))
    s.bridge = SimpleNamespace(call=lambda job, done=None: done(job(dev), None))
    MouseState._send_led_preview(s)
    assert sent == [] and s.led_epoch == {}


def test_a_profile_load_makes_live_lighting_resend_at_once(app):
    from g502hub.gui.live import LiveLighting
    live = LiveLighting.__new__(LiveLighting)
    live._sent = {0: (255, 0, 0), 1: (255, 0, 0)}
    LiveLighting._resend(live)
    assert live._sent == {}  # the next frame sends the rule's color again, not a second later


def test_the_picture_counts_from_when_the_mouse_started(app):
    view = mouse_view.MouseView()
    effect = SimpleNamespace(effect=0x03, period_ms=4000, brightness=100, color=(255, 0, 0))
    now = time.monotonic()
    view.set_epochs({1: now - 1.0})  # a quarter of the way around
    hue = mouse_view.effect_color(effect, time.monotonic() - view.epochs[1]).hueF()
    assert abs(hue - 0.25) < 0.02


def test_the_room_follows_live_colors_loosely(app, monkeypatch):
    from PySide6.QtGui import QColor
    from g502hub.gui import app as app_mod
    clock = SimpleNamespace(now=10.0)
    monkeypatch.setattr(app_mod.time, "monotonic", lambda: clock.now)
    timer = MagicMock()
    timer.isActive.return_value = False
    w = SimpleNamespace(_live_color=None, _live_color_at=0.0, _light_timer=timer)
    app_mod.MainWindow._live_light(w, {1: QColor("#ff0000")})
    assert w._live_color == "#ff0000"  # the first color shows at once
    clock.now += 0.5
    app_mod.MainWindow._live_light(w, {1: QColor("#00ff00")})
    assert w._live_color == "#ff0000"  # not twice within 2 s
    clock.now += 2.0
    app_mod.MainWindow._live_light(w, {1: QColor("#fa0505")})
    assert w._live_color == "#ff0000"  # a color this close isn't worth redrawing the room
    app_mod.MainWindow._live_light(w, {1: QColor("#00ff00")})
    assert w._live_color == "#00ff00"
    app_mod.MainWindow._live_light(w, {})
    assert w._live_color is None  # the live effect ended: back to the saved light


def test_cover_colors_come_from_any_picture(app, tmp_path, monkeypatch):
    from PySide6.QtGui import QColor, QImage
    from g502hub.gui.live import LiveLighting
    art = QImage(64, 64, QImage.Format.Format_RGB32)
    art.fill(QColor("#e01020"))
    art.save(str(tmp_path / "album.png"))
    live = LiveLighting.__new__(LiveLighting)
    live._art, live._art_net = {}, None
    colors = LiveLighting._art_colors(live, f"file://{tmp_path}/album.png")
    assert colors and colors[1][0] > colors[1][2]  # red from a red cover
    fetched = []
    monkeypatch.setattr(LiveLighting, "_fetch_art", lambda self, url: fetched.append(url))
    url = "https://i.scdn.co/image/b"
    assert LiveLighting._art_colors(live, url) is None and fetched == [url]  # in the background
    assert LiveLighting._waiting_for_art(live, url)  # meanwhile the lights keep their colors
    LiveLighting._art_colors(live, url)
    assert fetched == [url]  # asked once
