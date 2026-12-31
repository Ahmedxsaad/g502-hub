"""Widgets that keep long translations from widening the side panel."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

from g502hub.gui.pages.assignments import AssignmentsPage  # noqa: E402
from g502hub.gui.widgets import CheckBox, ElideButton  # noqa: E402
from g502hub.keylabels import KeyLabels  # noqa: E402
from g502hub.onboard import Binding, Disabled, MouseButton, Unassigned  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_a_long_check_box_label_wraps_instead_of_widening(app):
    box = CheckBox("Beim Schließen des Fensters in der Systemleiste weiterlaufen lassen, damit alles weiterläuft")
    assert box.minimumSizeHint().width() < 150
    assert box.heightForWidth(180) > box.heightForWidth(2000)  # more lines when narrow
    box.show()
    box.resize(180, box.heightForWidth(180))
    app.processEvents()
    assert not box.isChecked()
    box.click()
    assert box.isChecked() and box.text().startswith("Beim")
    assert box.hitButton(QPoint(170, box.height() - 2))  # the text toggles it too
    box.setText("Kurz")
    assert box.text() == "Kurz"


def test_a_button_shortens_its_label_rather_than_its_panel(app):
    b = ElideButton("Restaurar predeterminado de fábrica")
    assert b.minimumSizeHint().width() == ElideButton.MIN_WIDTH
    full = b.sizeHint().width()
    b.show()  # a hidden widget only hears about its size once shown
    b.resize(100, 34)
    app.processEvents()
    shown = QPushButton.text(b)
    assert shown.endswith("…") and b.toolTip() == b.text() == "Restaurar predeterminado de fábrica"
    b.resize(full + 10, 34)
    app.processEvents()
    assert QPushButton.text(b) == b.text() and b.toolTip() == ""
    b.close()


def test_f13_to_f24_can_be_put_on_a_button(app):
    """They're on no keyboard to press them on, so the Keys page lists them (#25)."""
    profile = SimpleNamespace(buttons=[MouseButton(1 << i) for i in range(5)] + [Disabled()] * 6,
                              gshift=[Unassigned()] * 11)
    state = MagicMock(active_slot=1, positions=tuple(range(11)), factory=[])
    state.profile.return_value = profile
    state.edit.side_effect = lambda change: change(profile)
    engine = MagicMock(macros=[], toggle_on=lambda *a: None, macro_on=lambda *a: None)
    page = AssignmentsPage(state, MagicMock(), KeyLabels(), engine)
    page.on_view_click(6)
    listed = {b.text(): b for lst in page.choice_lists for b in lst.group.buttons()}
    for n in range(13, 25):
        listed[f"F{n}"].click()
        assert profile.buttons[6].encode() == Binding.parse(f"key:f{n}").encode() == bytes([0x80, 2, 0, 0x68 + n - 13])
        page.refresh()
        assert page.current.text() == f"F{n}" and listed[f"F{n}"].isChecked()


ESC, CTRL, SHIFT, ALT, KEY_W, KEY_LEFT = 1, 29, 42, 56, 17, 105  # as Linux numbers the keys


@pytest.fixture
def record(app):
    """Click the key recorder, then press (a key) and let go of (minus the key): what it reports."""
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QKeyEvent
    from g502hub.gui.widgets import KeyCapture
    capture, got = KeyCapture(), []
    capture.captured.connect(lambda mods, usage: got.append((mods, usage)))
    capture.show()

    def run(*codes):
        got.clear()
        capture.setChecked(False)
        capture.setChecked(True)
        for code in codes:
            kind = QEvent.Type.KeyPress if code > 0 else QEvent.Type.KeyRelease
            # It goes by the scan code (X11's: 8 more), whatever the layout says the key is
            app.sendEvent(capture, QKeyEvent(kind, Qt.Key.Key_unknown, Qt.KeyboardModifier.NoModifier, abs(code) + 8, 0, 0))
        return list(got), capture.isChecked()
    yield run
    capture.setChecked(False)
    capture.close()


@pytest.mark.parametrize("codes, combo", [((ALT, KEY_LEFT), (4, 80)), ((CTRL, KEY_W), (1, 26)),
                                          ((CTRL, SHIFT, KEY_W), (3, 26))])
def test_a_recorded_key_keeps_its_modifiers(record, codes, combo):
    assert record(*codes) == ([combo], False)
    assert record(KEY_W) == ([(0, 26)], False)  # and the next one doesn't get them


def test_a_modifier_let_go_before_the_key_isnt_recorded(record):
    assert record(CTRL, SHIFT, -SHIFT, KEY_W) == ([(1, 26)], False)


def test_recording_a_key_or_a_modifier_alone_and_giving_up(record):
    assert record(KEY_LEFT) == ([(0, 80)], False)
    assert record(SHIFT) == ([], True)  # there may be more to come
    assert record(SHIFT, -SHIFT) == ([(2, 0)], False)
    assert record(CTRL, SHIFT, -SHIFT, -CTRL) == ([(3, 0)], False)
    assert record(ESC) == ([], False)
    assert record(CTRL, ESC) == ([(1, 41)], False)  # with a modifier it's a key like any other


def test_a_long_status_ends_in_an_ellipsis_and_shows_whole_on_hover(app):
    from g502hub.gui.widgets import ElideLabel
    label = ElideLabel("Rule “YouTube”: Color #ff1e1e, and then some more")
    label.show()  # a hidden widget only hears about its size once shown
    label.resize(80, 20)
    app.processEvents()
    assert QLabel_text(label).endswith("…") and label.toolTip() == label.text()
    label.resize(2000, 20)
    app.processEvents()
    assert QLabel_text(label) == label.text() and label.toolTip() == ""
    label.clear()
    label.resize(90, 20)
    app.processEvents()
    assert label.text() == "" and QLabel_text(label) == ""
    label.close()


def QLabel_text(label):
    from PySide6.QtWidgets import QLabel
    return QLabel.text(label)
