"""The Macros page: the list beside the editor."""

from unittest.mock import MagicMock

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import QObject, Qt, Signal  # noqa: E402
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


def combos(page):
    return [s.args["combo"] for s in page._part()]


def select(page, *rows):
    page.steps.clearSelection()
    for row in rows:
        page.steps.item(row).setSelected(True)


def test_several_steps_go_at_once_and_come_back(app):
    m = Macro("m", keys(*"abcdef"), target="app")
    page, _ = page_with(m)
    toasts = []
    page.toast = lambda text, undo: toasts.append((text, undo))
    page.edit(m)
    assert not page.remove_btn.isEnabled()
    select(page, 1, 2, 4)
    page.remove_btn.click()
    assert combos(page) == ["a", "d", "f"] and page._selected() == [1]
    assert "3" in toasts[0][0]
    page._add(Step("key", {"combo": "x"}))  # added since: it stays
    toasts[0][1]()
    assert combos(page) == ["a", "b", "c", "d", "e", "x", "f"] and page._selected() == [1, 2, 4]
    page.steps.selectAll()
    page._remove()
    assert page._part() == [] and not page.remove_btn.isEnabled()
    page._remove()
    assert len(toasts) == 2
    assert [s.args["combo"] for s in m.steps] == list("abcdef")  # nothing is saved yet


def test_one_step_goes_without_a_note(app):
    m = Macro("m", keys("a", "b", "c"), target="app")
    page, _ = page_with(m)
    page.toast = lambda *a: pytest.fail("a note for one step")
    page.edit(m)
    select(page, 0, 1)
    page.steps.itemWidget(page.steps.item(2)).removed.emit()  # the row's own x, whatever is selected
    assert combos(page) == ["a", "b"]


def test_undo_after_the_macro_was_closed_changes_nothing(app):
    m, other = Macro("m", keys(*"abc"), target="app"), Macro("n", keys("z"), target="app")
    page, _ = page_with(m, other)
    undo = []
    page.toast = lambda text, back: undo.append(back)
    page.edit(m)
    page.steps.selectAll()
    page._remove()
    page.edit(other)
    undo[0]()
    assert combos(page) == ["z"]
    page._close()
    undo[0]()
    assert page.editing is None


@pytest.mark.parametrize("leave", ["_close", "_save", "other"])
def test_the_note_about_removed_steps_goes_with_the_editor(app, leave):
    from PySide6.QtWidgets import QWidget
    from g502hub.gui.chrome import Toast
    m = Macro("m", keys(*"abcd"), target="app")
    page, _ = page_with(m)
    window = QWidget()
    window.resize(900, 600)
    toast = Toast(window)
    page.toast, page.close_toast = toast.show_message, toast.dismiss
    page.edit(m)
    select(page, 0, 1)
    page._remove()
    assert not toast.isHidden()
    page.edit(Macro("n", keys("z"))) if leave == "other" else getattr(page, leave)()
    assert toast.isHidden()
    page.edit(m)
    select(page, 0, 1)
    page._remove()
    toast.show_message("Macro deleted", lambda: None)  # another note meanwhile
    page._close()
    assert not toast.isHidden()


def test_undo_puts_steps_back_in_the_part_they_were_in(app):
    m = Macro("m", keys("a"), mode="sequence", target="app", hold_steps=keys("b", "c"), release_steps=keys("d"))
    page, _ = page_with(m)
    undo = []
    page.toast = lambda text, back: undo.append(back)
    page.edit(m)
    page.part_tabs.set_index(1)
    page._show_steps()
    page.steps.selectAll()
    page._remove()
    page.part_tabs.set_index(2)
    page._show_steps()
    undo[0]()
    assert combos(page) == ["d"] and [s.args["combo"] for s in page.editing.hold_steps] == ["b", "c"]


def test_several_steps_move_together(app):
    m = Macro("m", keys(*"abcde"), target="app")
    page, _ = page_with(m)
    page.edit(m)
    select(page, 1, 3)
    page._move(-1)
    assert combos(page) == list("badce") and page._selected() == [0, 2]
    page._move(-1)  # the first is at the top
    assert combos(page) == list("badce")
    page._move(1)
    page._move(1)
    assert combos(page) == list("acbed") and page._selected() == [2, 4]
    page._move(1)
    assert combos(page) == list("acbed")


def test_several_steps_dragged_together_keep_every_step(app):
    """Qt moves them one at a time: the list isn't rebuilt until it's done."""
    m = Macro("m", keys(*"abcdef"), target="app")
    page, _ = page_with(m)
    page.edit(m)
    select(page, 0, 1)
    model, top = page.steps.model(), page.steps.rootIndex()
    assert model.moveRow(top, 0, top, 5) and model.moveRow(top, 0, top, 5)
    assert combos(page) == list("abcdef")
    app.processEvents()
    assert combos(page) == list("cdeabf") and page._selected() == [3, 4]


def test_a_drop_that_ends_after_the_editor_closed_is_dropped(app):
    m = Macro("m", keys(*"abc"), target="app")
    page, _ = page_with(m)
    page.edit(m)
    top = page.steps.rootIndex()
    page.steps.model().moveRow(top, 0, top, 3)
    page._close()
    app.processEvents()
    assert page.editing is None


def test_the_hold_time_goes_to_every_selected_step_that_has_one(app):
    m = Macro("m", [*keys("a", "b"), Step("delay", {"ms": 30}), Step("click", {"button": "left"})], target="app")
    page, _ = page_with(m)
    page.edit(m)
    assert not page.hold.isEnabled()
    select(page, 1, 2, 3)
    assert page.hold.isEnabled() and page.hold.value() == 0
    page.hold.setValue(150)
    assert [s.args.get("hold_ms") for s in page.editing.steps] == [None, 150, None, 150]
    assert page._selected() == [1, 2, 3] and page.hold.value() == 150
    select(page, 2)
    assert not page.hold.isEnabled() and page.hold.value() == 0


def test_a_hold_time_can_be_typed(app):
    from PySide6.QtTest import QTest
    m = Macro("m", keys(*"abc"), target="app")
    page, _ = page_with(m)
    page.edit(m)
    page.center.resize(1200, 900)
    page.center.show()
    page.center.activateWindow()
    page.steps.setCurrentRow(1)
    page.hold.setFocus()
    page.hold.selectAll()
    app.processEvents()
    for digit in "150":  # each one changes the step, and the list with it
        QTest.keyClicks(app.focusWidget(), digit)
        app.processEvents()
    assert page.editing.steps[1].args["hold_ms"] == 150 and page.hold.hasFocus() and page._selected() == [1]
    page.center.hide()


def test_the_keyboard_and_mouse_select_and_delete_steps(app):
    from PySide6.QtTest import QTest
    m = Macro("m", keys(*"abcdef"), target="app")
    page, _ = page_with(m)
    page.edit(m)
    page.center.resize(1200, 900)
    page.center.show()
    app.processEvents()
    page.center.activateWindow()
    at = lambda row: page.steps.visualItemRect(page.steps.item(row)).center()
    port, left = page.steps.viewport(), Qt.MouseButton.LeftButton
    QTest.mouseClick(port, left, Qt.KeyboardModifier.NoModifier, at(1))
    QTest.mouseClick(port, left, Qt.KeyboardModifier.ShiftModifier, at(3))
    QTest.mouseClick(port, left, Qt.KeyboardModifier.ControlModifier, at(2))
    assert page._selected() == [1, 3]
    page.steps.setFocus()
    app.processEvents()
    QTest.keyClick(page.steps, Qt.Key.Key_Delete)
    assert combos(page) == ["a", "c", "e", "f"]
    QTest.keyClick(page.steps, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClick(page.steps, Qt.Key.Key_Delete)
    assert combos(page) == []
    page.center.hide()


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
