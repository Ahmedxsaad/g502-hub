"""The Profiles page: slot cards with their DPI bars, color, cycle switch and actions."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication  # noqa: E402

from g502hub.gui import theme  # noqa: E402
from g502hub.gui.pages.profiles import ProfilesPage, SlotCard, led_color  # noqa: E402
from g502hub.onboard import LedEffect  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def profile(levels, leds, hz=1000, name=None):
    dpi = [d for d in levels] + [0] * (5 - len(levels))
    return SimpleNamespace(label=name, dpi=dpi, default_dpi_index=0, report_rate_hz=hz, leds=leds,
                           dpi_levels=lambda: [(i, d) for i, d in enumerate(dpi) if d])


def test_a_card_wears_its_profiles_light(app):
    page = MagicMock()
    card = SlotCard(page, 2)
    card.show_profile(profile([800, 1600], [LedEffect.fixed((255, 0, 64))] * 2), True, False)
    assert card.color == "#ff0040" and not card.activate_btn.isHidden() and card.edit_btn.isHidden()
    assert card.summary.text() == "1000 Hz · 2 DPI levels" and card.bars.levels == [(0, 800), (1, 1600)]
    card.show_profile(profile([400], [LedEffect.cycle(5000, 100)] * 2), False, True)
    assert card.color == theme.ACCENT and card.summary.text() == "1000 Hz · 1 DPI level"
    assert card.activate_btn.isHidden() and not card.edit_btn.isHidden() and not card.cycle.isChecked()
    assert not card.grab().isNull()


def test_an_empty_slot_says_what_activating_it_does(app):
    card = SlotCard(MagicMock(), 3)
    card.show_profile(profile([800], [LedEffect.off()] * 2), True, False, empty=True)
    assert "factory" in card.summary.text() and card.bars.isHidden() and card.lights.isHidden()


def test_led_color_is_only_for_fixed_and_breathing():
    assert led_color(LedEffect.breathing((0, 255, 0), 4000, 100)) == "#00ff00"
    assert led_color(LedEffect.cycle(4000, 100)) is None and led_color(LedEffect.off()) is None


def test_the_page_takes_the_whole_width_and_edit_opens_the_editor(app):
    assert ProfilesPage.full
    page = ProfilesPage(MagicMock(), MagicMock(), MagicMock())
    opened = []
    page.open_editor = lambda: opened.append(1)
    page.cards[0].edit_btn.click()
    assert opened == [1]


def test_an_unnamed_profile_shows_its_default_name_and_keeps_it_unnamed():
    from unittest.mock import MagicMock
    from g502hub.gui.pages.profiles import SlotCard
    card = SlotCard.__new__(SlotCard)
    card.default_name, card.slot = "Profile 2", 2
    card.name = MagicMock()
    card.page = MagicMock()
    card.page.state.profile.return_value = MagicMock(label=None)
    card.name.text.return_value = "Profile 2"
    SlotCard._renamed(card)
    card.page.state.edit.assert_not_called()  # showing the default name doesn't save it as a name
    card.name.text.return_value = "Aim"
    SlotCard._renamed(card)
    card.page.state.edit.assert_called_once()
