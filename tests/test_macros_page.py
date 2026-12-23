"""The Macros page: the list beside the editor."""

from unittest.mock import MagicMock

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import QObject, Signal  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from g502hub.gui.pages.macros import MacroCard, MacrosPage  # noqa: E402
from g502hub.keylabels import KeyLabels  # noqa: E402
from g502hub.macros import Macro, Step  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


class Engine(QObject):
    changed = Signal()

    def __init__(self, macros):
        super().__init__()
        self.macros, self.deleted, self.saved = macros, [], []

    def uses(self, macro_id):
        return []

    def delete(self, macro_id):
        self.deleted.append(macro_id)
        self.macros = [m for m in self.macros if m.id != macro_id]

    def save(self, macro):
        self.saved.append(macro)


def page_with(*macros):
    engine = Engine(list(macros))
    page = MacrosPage(MagicMock(positions=tuple(range(11))), MagicMock(), KeyLabels(), engine)
    page.refresh()
    return page, engine


def keys(*combos):
    return [Step("key", {"combo": c}) for c in combos]


def test_a_card_opens_its_macro_in_the_editor(app):
    m = Macro("Copy line", keys("home", "ctrl+c"), target="mouse")
    page, _ = page_with(m)
    cards = [page.list_col.itemAt(i).widget() for i in range(page.list_col.count())]
    assert isinstance(cards[0], MacroCard)
    page.edit(m)
    assert page.pages.currentIndex() == 1 and page.name.text() == "Copy line"
    assert not page.delete_btn.isHidden() and page.steps.count() == 2


def test_a_new_macro_has_nothing_to_delete_and_delete_removes_one(app):
    m = Macro("GG", [Step("text", {"text": "gg"})], target="app")
    page, engine = page_with(m)
    page.edit(Macro("New macro", []), new=True)
    assert page.delete_btn.isHidden()
    page.edit(m)
    page.delete_btn.click()
    assert engine.deleted == [m.id] and page.pages.currentIndex() == 0


def test_a_mouse_macro_only_plays_once(app):
    m = Macro("Spam", keys("q"), mode="while-held", target="app")
    page, _ = page_with(m)
    page.edit(m)
    page.target.group.button(0).click()  # Saved on the mouse
    assert page.mode.value() == "once"
    disabled = [v for i, v in enumerate(page.mode.values) if not page.mode.model().item(i).isEnabled()]
    assert disabled == ["while-held", "toggle", "sequence"]


def test_steps_can_be_put_in_another_order(app):
    m = Macro("ABC", keys("a", "b", "c"), target="app")
    page, _ = page_with(m)
    page.edit(m)
    page.steps.setCurrentRow(0)
    page._move(1)
    assert [s.args["combo"] for s in page.editing.steps] == ["b", "a", "c"]
    # a drag reorders the list's rows; the steps follow
    item = page.steps.takeItem(2)
    page.steps.insertItem(0, item)
    page._dragged()
    assert [s.args["combo"] for s in page.editing.steps] == ["c", "b", "a"]


def test_macros_and_steps_are_described_in_the_window_language(app):
    from g502hub.gui import labels
    from g502hub.macros import Macro, Step
    steps = [Step("key", {"combo": "ctrl+s"}), Step("delay", {"ms": 1500}), Step("click", {"button": "left", "hold_ms": 150}),
             Step("button-down", {"button": "back"}), Step("scroll", {"amount": -3}), Step("move", {"dx": 4, "dy": -2}),
             Step("text", {"text": "gg"}), Step("media", {"key": "volume-up"}), Step("key", {"combo": "w", "hold_ms": 2000})]
    name = lambda mods, usage: "Ctrl + S" if mods else "W"  # noqa: E731
    assert [labels.step_text(s, name) for s in steps] == [
        "Press Ctrl + S", "Wait 1.5 s", "Left click for 150 ms", "Hold the back button", "Scroll down 3",
        "Move the pointer 4, -2", "Type “gg”", "Volume up", "Press W for 2 s"]
    assert labels.macro_summary(Macro("m", steps[:2], target="mouse")) == "2 steps · plays once · stored in the mouse"
    assert labels.macro_summary(Macro("m", steps[:1])) == "1 step · plays once · run by the app"
    seq = Macro("m", steps[:2], mode="sequence", hold_steps=steps[:1], release_steps=steps[:2])
    assert labels.macro_summary(seq).startswith("2 + 1 + 2 steps · plays on press")


def test_a_macro_card_leaves_where_it_runs_to_its_tag(app):
    from g502hub.gui import labels
    from g502hub.macros import Macro, Step
    m = Macro("m", [Step("delay", {"ms": 30})], target="mouse")
    assert labels.macro_summary(m, where=False) == "1 step · plays once"


def test_a_key_or_click_step_says_where_to_hold_with_no_time_limit(app):
    """#33: the hold time has a limit, a toggle on the Buttons page doesn't."""
    macro = Macro("m", [Step("key", {"combo": "w"}), Step("delay", {"ms": 100}), Step("click", {"button": "left"})])
    page, _ = page_with(macro)
    page.edit(macro)
    for row, says in ((0, "Toggle"), (1, "Select a key or click"), (2, "Toggle")):
        page.steps.setCurrentRow(row)
        assert says in page.hold_hint.text()
        assert not page.hold_hint.isHidden()
