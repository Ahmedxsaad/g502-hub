"""The Lighting page: one control for the zones, effect tiles, live effect cards."""

import copy
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication  # noqa: E402

from g502hub.device import RGB_EFFECTS, LedZone  # noqa: E402
from g502hub.gui import live as live_mod  # noqa: E402
from g502hub.gui.pages.lighting import LightingPage  # noqa: E402
from g502hub.onboard import LedEffect, Profile  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def page_with(leds, zones=None):
    profile = Profile.decode(bytes(255))
    profile.leds, profile.alt_leds = list(leds), list(leds)
    state = MagicMock(zones=zones or [LedZone(0, 1, {}), LedZone(1, 2, {})])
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


def test_a_mouse_with_one_light_has_no_zones_to_choose(app):
    """The X PLUS: its light is LED block 1, and an edit shows by reloading the profile."""
    dpi, cycle = LedEffect.fixed((1, 2, 3)), LedEffect.cycle()
    page, profile = page_with([dpi, cycle], [LedZone(0, 1, {}, feature=RGB_EFFECTS)])
    assert page.zone_bar.isHidden() and page.logo_area.isHidden() and page._targets() == [0]
    assert page.dpi_area.title.text() == "THE LIGHTS FOLLOW"
    assert page.effects.group.checkedId() == page.effects.values.index(0x03)
    page.on_view_click("zone1")
    assert page.zone == 0
    page.effects.set_value(0x00)
    page._apply(final=True)
    assert profile.leds[1].effect == 0x00 and profile.leds[0] is dpi
    assert page.state.edit.call_args.kwargs["reload"] is True
    page, _ = page_with([cycle, cycle])
    assert not page.zone_bar.isHidden() and page._targets() == [0, 1]


def test_live_effects_only_send_to_lights_the_mouse_has(app):
    jobs, sent = [], []
    state = SimpleNamespace(zones=[LedZone(0, 1, {}, feature=RGB_EFFECTS)], connected=True, dpi_index=0,
                            bridge=SimpleNamespace(pending=False, call=lambda job, done=None: jobs.append(job)))
    live = live_mod.LiveLighting(state)
    live.effect = "wave"
    live._tick()
    jobs[0](SimpleNamespace(set_led=lambda z, e: sent.append(z)))
    assert sent == [0]


def test_when_live_ends_the_x_plus_gets_its_lights_back(app):
    state = MagicMock(zones=[LedZone(0, 1, {}, feature=RGB_EFFECTS)], connected=True)
    live_mod.LiveLighting(state)._restore_saved_lighting()
    state.release_lighting.assert_called_once()
    state.preview_led.assert_not_called()
