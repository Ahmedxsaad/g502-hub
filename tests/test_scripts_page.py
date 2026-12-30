"""The Scripts page: a script per profile, saved and run only on Apply."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication  # noqa: E402

from g502hub import scripts  # noqa: E402
from g502hub.gui import chrome  # noqa: E402
from g502hub.gui.pages import scripts as page_mod  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def page(app, monkeypatch):
    monkeypatch.setattr(page_mod.luaenv, "check_syntax", lambda src: "script:1: oops" if "bad" in src else None)
    saved = {n: scripts.ProfileScript() for n in range(1, 6)}
    saved[1] = scripts.ProfileScript(True, "-- one")
    engine = MagicMock(available=True, running=True, running_slot=1, error=None, loading=False, keyboard_error=None)
    engine.get.side_effect = saved.__getitem__
    engine.log_tail.return_value = ["12:00:00 hello"]

    def set_script(slot, enabled=None, source=None, apply_now=True):
        saved[slot].enabled = saved[slot].enabled if enabled is None else enabled
        saved[slot].source = saved[slot].source if source is None else source
    engine.set_script.side_effect = set_script
    profiles = [SimpleNamespace(label=n, name=n or "PROFILE_NAME_DEFAULT") for n in ("Desktop", None, "Aim")]
    state = MagicMock(active_slot=1, profiles=profiles)
    state.profile.side_effect = lambda n: profiles[n - 1]
    return page_mod.ScriptsPage(state, MagicMock(), MagicMock(), engine)


def test_a_card_per_profile_the_mouse_has(page):
    assert [c.name.text() for c in page.cards] == ["Desktop", "Profile 2", "Aim"]
    assert page.cards[0].tag.text() == "RUNNING" and page.cards[1].tag.isHidden()
    assert page.editor.toPlainText() == "-- one" and "hello" in page.log_view.toPlainText()


def test_typing_waits_for_apply_and_discard_drops_it(page):
    page.editor.setPlainText("-- two")
    page._on_syntax_timer()
    page.engine.set_script.assert_not_called()
    assert not page.discard_btn.isHidden() and "Unapplied" in page.cards[0].sub.text()
    page.discard_btn.click()
    assert page.editor.toPlainText() == "-- one" and page.discard_btn.isHidden()
    page.editor.setPlainText("-- two")
    page.reload_btn.click()
    assert page.engine.get(1).source == "-- two"
    page.engine.reload_active.assert_called_once()


def test_a_profile_keeps_its_draft_while_another_is_open(page):
    page.editor.setPlainText("-- draft")
    page.open_slot(3)
    assert page.editor.toPlainText() == ""
    page.open_slot(1)
    assert page.editor.toPlainText() == "-- draft"
    page.state.active_slot = 2
    page.reset()  # G9: the draft in front stays
    assert page._slot == 1


def test_a_first_script_is_turned_on_by_apply(page):
    page.open_slot(3)
    page._insert_example("-- x")
    page.reload_btn.click()
    assert page.engine.get(3).enabled and page.enable_chk.isChecked()
    page.engine.reload_active.assert_not_called()  # it isn't the active profile


def test_a_syntax_error_says_where(page):
    page.editor.setPlainText("bad")
    page._on_syntax_timer()
    assert page.runtime_status.text() == "script:1: oops" and page.runtime_status.property("kind") == "error"


def test_the_rail_buttons_get_shorter_in_a_low_window(app):
    b = chrome.RailButton("SCRIPTS", "scripts")
    b.set_compact(True)
    assert b.height() == 54 and not b.grab().isNull()
    b.set_compact(False)
    assert b.height() == 62
