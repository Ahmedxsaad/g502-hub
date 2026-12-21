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
