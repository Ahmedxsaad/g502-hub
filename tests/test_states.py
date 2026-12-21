"""No mouse, a sleeping one, and undoing a delete."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from g502hub.device import DeviceAsleep  # noqa: E402
from g502hub.gui import chrome  # noqa: E402
from g502hub.gui.app import Placeholder  # noqa: E402
from g502hub.gui.rules_engine import RulesEngine  # noqa: E402
from g502hub.gui.state import MouseState  # noqa: E402
from g502hub.rules import Rule  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_a_sleeping_mouse_is_remembered_until_it_wakes(app):
    state = SimpleNamespace(asleep=None, asleep_since=None)
    MouseState._fell_asleep(state, "G502 X LIGHTSPEED")
    first = state.asleep_since
    MouseState._fell_asleep(state, "G502 X LIGHTSPEED")
    assert state.asleep == "G502 X LIGHTSPEED" and state.asleep_since == first and DeviceAsleep("x").model == "x"


def test_the_placeholder_says_a_mouse_is_asleep_and_what_it_had_left(app):
    p = Placeholder()
    assert p.title.text() == "Connect your mouse" and not p.models.isHidden()
    p.show_asleep("G502 X LIGHTSPEED", (72, False), None)
    assert "asleep" in p.title.text() and p.models.isHidden() and "72" in p.last_seen.text()
    assert p.art.asleep and not p.art.grab().isNull()
    p.show_asleep(None)
    assert p.title.text() == "Connect your mouse" and not p.art.asleep


def test_the_fix_button_comes_with_its_explanation(app):
    p = Placeholder()
    p.fix.setVisible(True)
    assert not p.help.isHidden()
    p.fix.setVisible(False)
    assert p.help.isHidden()


def test_undo_puts_a_deleted_rule_back_in_its_place(app, monkeypatch):
    from g502hub import settings
    monkeypatch.setattr(settings, "update", lambda **kw: None)
    engine = RulesEngine.__new__(RulesEngine)
    a, b, c = (Rule(n, "media", n) for n in "abc")
    engine.rules = [a, b, c]
    engine.save = lambda: None
    engine.remove(b.id)
    engine.insert(b, 1)
    assert [r.name for r in engine.rules] == ["a", "b", "c"]


def test_the_toast_runs_undo_once(app):
    parent = QWidget()
    parent.resize(800, 600)
    toast = chrome.Toast(parent)
    undone = []
    toast.show_message("Rule “a” deleted", lambda: undone.append(1))
    assert not toast.undo.isHidden()
    toast.undo.click()
    toast.undo.click()
    assert undone == [1] and toast.isHidden()
    toast.show_message("Saved")
    assert toast.undo.isHidden()
