"""The Buttons page: the picked button's card, search, the toggle switch."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication  # noqa: E402

from g502hub.gui.pages.assignments import AssignmentsPage  # noqa: E402
from g502hub.gui.widgets import ActionList, Switch  # noqa: E402
from g502hub.keylabels import KeyLabels  # noqa: E402
from g502hub.onboard import Disabled, Key, MouseButton, Unassigned  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def page_with(binding):
    profile = SimpleNamespace(buttons=[MouseButton(1 << i) for i in range(5)] + [binding] + [Disabled()] * 5,
                              gshift=[Unassigned()] * 11)
    state = MagicMock(active_slot=1, active_key=1, positions=tuple(range(11)), factory=[])
    state.profile.return_value = profile
    state.edit.side_effect = lambda change: change(profile)
    engine = MagicMock(macros=[], toggle_on=lambda *a: None, macro_on=lambda *a: None)
    page = AssignmentsPage(state, MagicMock(), KeyLabels(), engine)
    page.refresh()
    return page, profile


def test_the_card_shows_the_buttons_badge_and_a_shortcut_by_name(app):
    page, profile = page_with(Key(0x01, 0x06))  # Ctrl+C on G6
    assert page.keycap.text() == "G6"
    assert page.current.text() == "Copy" and page.detail.currentWidget() is page.detail_keys
    page.on_view_click(0)
    assert page.keycap.text() == "G1" and page.detail.currentWidget() is page.button_name


def test_search_finds_actions_in_any_kind(app):
    page, _ = page_with(Disabled())
    page.search.setText("paste")
    assert page.stack.currentIndex() == 1  # Keys, where Paste is
    visible = [b.text() for lst in page.choice_lists if isinstance(lst, ActionList)
               for b in lst.group.buttons() if not b.isHidden()]
    assert visible == ["Paste"]
    page.search.setText("zzzz")
    assert not page.no_match.isHidden()
    page.search.setText("")
    assert page.no_match.isHidden() and all(not b.isHidden() for lst in page.choice_lists for b in lst.group.buttons())


def test_the_switch_is_a_checkable_button(app):
    s = Switch()
    seen = []
    s.toggled.connect(seen.append)
    s.click()
    s.click()
    assert seen == [True, False] and not s.grab().isNull()


def test_long_labels_leave_the_buttons_as_icons(app, monkeypatch):
    from PySide6.QtCore import QCoreApplication
    real = QCoreApplication.translate
    long = {"Reset": "Auf die Werkseinstellung zurücksetzen", "Disable": "Diese Taste komplett deaktivieren"}
    monkeypatch.setattr(QCoreApplication, "translate", staticmethod(lambda c, t, *a: long.get(t) or real(c, t, *a)))
    page, _ = page_with(Disabled())
    assert page.default_btn.text() == "" and page.default_btn.toolTip()
    assert page.disable_btn.text() == ""
