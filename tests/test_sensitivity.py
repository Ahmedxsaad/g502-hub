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
