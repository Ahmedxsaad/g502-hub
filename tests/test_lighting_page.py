"""The Lighting page: one control for the zones, effect tiles, live effect cards."""

import copy
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication  # noqa: E402

from g502hub.gui import live as live_mod  # noqa: E402
from g502hub.gui.pages.lighting import LightingPage  # noqa: E402
from g502hub.onboard import LedEffect  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def page_with(leds):
    profile = SimpleNamespace(leds=list(leds), alt_leds=list(leds))
    state = MagicMock()
    state.profile.return_value = profile
    state.edit.side_effect = lambda change, **kw: change(profile)
    live = MagicMock(options=copy.deepcopy(live_mod.DEFAULTS), running=False, selected="screen", effect="screen")
    page = LightingPage(state, MagicMock(), MagicMock(), live)
    page.reset()
    return page, profile


def test_the_zone_control_starts_on_both_when_they_match(app):
    page, _ = page_with([LedEffect.fixed((255, 0, 0))] * 2)
    assert page.both and page.zone_bar.value() == "both" and page._targets() == [0, 1]


def test_picking_one_zone_edits_only_it(app):
    page, profile = page_with([LedEffect.fixed((255, 0, 0)), LedEffect.fixed((0, 0, 255))])
    assert not page.both
    page.zone_bar.changed.emit(1)
    assert page._targets() == [1]
    page.effects.group.button(3).click()  # Off
    assert profile.leds[1].effect == 0x00 and profile.leds[0].effect == 0x01


def test_both_zones_copies_the_shown_effect_to_the_other(app):
    page, profile = page_with([LedEffect.fixed((255, 0, 0)), LedEffect.cycle(5000, 100)])
    page.zone_bar.changed.emit(0)
    page.zone_bar.changed.emit("both")
    assert profile.leds[0] == profile.leds[1]


def test_the_color_shows_only_for_effects_that_have_one(app):
    page, _ = page_with([LedEffect.cycle(5000, 100)] * 2)
    assert page.color_block.isHidden() and not page.rate.isHidden()
    page, _ = page_with([LedEffect.fixed((0, 255, 0))] * 2)
    assert not page.color_block.isHidden() and page.rate.isHidden()


def test_a_running_live_effect_says_so_on_its_card(app):
    page, _ = page_with([LedEffect.fixed((255, 0, 0))] * 2)
    page.live.running, page.live.effect, page.live.selected = True, "audio", "audio"
    page._show_live_state()
    tiles = dict(zip(page.live_effects.values, page.live_effects.group.buttons()))
    assert tiles["audio"].property("live") and not tiles["screen"].property("live")
    assert page.live_toggle.text() == "Turn off"


def test_the_stage_shows_what_the_screen_sampler_sees(app):
    import numpy as np
    from unittest.mock import MagicMock
    from g502hub.gui.pages.lighting import ScreenMap
    page = MagicMock()
    page.panel.isVisible.return_value = True
    page.mode.index.return_value = 1
    page.live.active = "screen"
    page.live.options = {"screen": {"dpi_area": "left", "logo_area": "center", "vivid": True}}
    frame = np.zeros((36, 64, 3), np.uint8)
    frame[:, :20] = (200, 40, 160)
    page.live.screen.frame.return_value = frame
    from PySide6.QtWidgets import QWidget
    page.view = QWidget()
    page.view.resize(900, 700)
    m = ScreenMap(page)
    assert not m._timer.isActive()  # nothing runs until it's wanted
    assert m.wanted()
    m.sync()
    assert m._timer.isActive()
    assert not m.isHidden() and m.x() == 900 - m.width() - 28 and not m.grab().isNull()
    m.other.click()
    page.live.choose_another_screen.assert_called_once()
    page.mode.index.return_value = 0  # the saved lighting tab: no screen to show
    m.sync()
    assert m.isHidden() and not m._timer.isActive()
    page.mode.index.return_value = 1
    page.live.active = "audio"
    assert not m.wanted()


def test_while_live_the_picture_says_what_each_light_follows(app):
    from types import SimpleNamespace
    from g502hub.gui.app import MainWindow
    view = MagicMock()
    w = SimpleNamespace(live=SimpleNamespace(active="screen", options={"screen": {"dpi_area": "left", "logo_area": "center"}}),
                        view=view)
    MainWindow._live_notes(w, {0: "red", 1: "blue"})
    view.set_notes.assert_called_with({0: "Left edge", 1: "Center (video)"})
    w.live.active = "audio"
    MainWindow._live_notes(w, {0: "red", 1: "blue"})
    view.set_notes.assert_called_with({0: "Audio visualizer", 1: "Audio visualizer"})
    MainWindow._live_notes(w, {})  # back to the saved lighting: its own effect names
    view.set_notes.assert_called_with({})
