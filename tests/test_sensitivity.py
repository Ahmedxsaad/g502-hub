"""The Sensitivity page: its labels, rows and their ⋯ menus."""

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication, QWidgetAction  # noqa: E402

from g502hub.gui.pages.sensitivity import DpiNow, LevelRow, dpi_label  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_the_track_labels_shorten_big_numbers():
    assert [dpi_label(d) for d in (100, 1600, 6400, 12800, 25600, 44000)] == \
        ["100", "1600", "6400", "12.8k", "25.6k", "44k"]


def test_a_row_tags_its_default_and_sniper_level(app):
    row = LevelRow()
    row.show_level(2, 1, 1600, [(100, 25600, 50)], True, False, True, True)
    assert not row.default_tag.isHidden() and row.sniper_tag.isHidden()
    assert row.property("active") == "true" and row.spin.value() == 1600
    row.show_level(1, 0, 400, [(100, 25600, 50)], False, True, False, True)
    assert row.default_tag.isHidden() and not row.sniper_tag.isHidden() and row.property("active") == "false"


def menu_rows(row):
    row._menu()
    rows = [a.defaultWidget() for a in row._open_menu.actions() if isinstance(a, QWidgetAction)]
    row._open_menu.close()
    return rows


def test_the_more_menu_sets_default_sniper_or_removes(app):
    row = LevelRow()
    row.show_level(3, 2, 3200, [(100, 25600, 50)], False, False, False, True)
    got = []
    row.make_default.connect(lambda s: got.append(("default", s)))
    row.make_shift.connect(lambda s: got.append(("sniper", s)))
    row.remove.connect(lambda s: got.append(("remove", s)))
    for r in menu_rows(row):
        r.clicked.emit()
    assert got == [("default", 2), ("sniper", 2), ("remove", 2)]


def test_the_last_level_cant_be_removed(app):
    row = LevelRow()
    row.show_level(1, 0, 800, [(100, 25600, 50)], True, True, True, False)
    remove = menu_rows(row)[-1]
    assert not remove.isEnabled()


def test_the_big_number_says_which_level_it_is(app):
    now = DpiNow()
    now.show_dpi(1600, 3, 4, True)
    assert (now.dpi, now.level, now.total, now.default) == (1600, 3, 4, True)
    assert not now.grab().isNull()


def draft_page():
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    from g502hub.gui.pages.sensitivity import SensitivityPage
    from g502hub.onboard import Unassigned

    class Profile(SimpleNamespace):
        def dpi_levels(self):
            return [(i, d) for i, d in enumerate(self.dpi) if d not in (0, 0xFFFF)]
    profile = Profile(dpi=[800, 1600, 3200, 0, 0], default_dpi_index=1, shift_dpi_index=0,
                      report_interval_ms=1, buttons=[Unassigned()] * 11)
    state = MagicMock(dpi_ranges=[(100, 25600, 50)], dpi_range=(100, 25600, 50), dpi_index=1, active_slot=1)
    state.profile.return_value = profile
    state.edit.side_effect = lambda fn, **kw: fn(profile)
    page = SensitivityPage(state, MagicMock(), MagicMock())
    page.refresh()
    return page, profile, state


def test_dpi_changes_wait_for_apply(app):
    page, profile, state = draft_page()
    pending = []
    page.on_pending = pending.append
    page._set_dpi(1, 2000)
    page._set_dpi(1, 2400)  # trying values: the mouse isn't touched
    page.rate.changed.emit(2)
    state.edit.assert_not_called()
    state.preview_dpi.assert_not_called()
    assert profile.dpi[1] == 1600 and not page.apply_bar.isHidden() and pending[-1] is True
    assert page.rows[1].spin.value() == 2400  # the page shows the draft
    page.apply()
    state.edit.assert_called_once()  # one write with everything
    state.flush.assert_called_once()
    assert profile.dpi[1] == 2400 and profile.report_interval_ms == 2
    assert page.apply_bar.isHidden() and pending[-1] is False


def test_discard_goes_back_to_whats_on_the_mouse(app):
    page, profile, state = draft_page()
    page._remove(0)
    assert [d for _, d in page._profile().dpi_levels()] == [1600, 3200]
    page.discard()
    state.edit.assert_not_called()
    assert page.rows[0].spin.value() == 800 and page.apply_bar.isHidden()


def test_a_profile_switch_drops_the_draft(app):
    page, profile, state = draft_page()
    page._set_dpi(0, 1000)
    state.active_slot = 2
    page._slot_changed()
    assert not page.pending and page.apply_bar.isHidden()
    state.status.emit.assert_called()
    state.edit.assert_not_called()


def test_dragging_a_level_no_longer_changes_the_mouse(app):
    page, profile, state = draft_page()
    page.track.dragging.emit(1, 5000)
    state.preview_dpi.assert_not_called()


def test_one_level_with_both_tags_fits_its_row(app):
    row = LevelRow()
    row.sniper_tag.setText("СНАЙПЕРСКИЙ")
    row.default_tag.setText("ПО УМОЛЧАНИЮ")
    row.show_level(1, 0, 25600, [(100, 25600, 50)], True, True, True, True)
    assert row.sniper_tag.short and row.sniper_tag.toolTip() and row.minimumSizeHint().width() <= 376
    row.show_level(1, 0, 25600, [(100, 25600, 50)], False, True, True, True)
    assert not row.sniper_tag.short  # alone, it says its name
