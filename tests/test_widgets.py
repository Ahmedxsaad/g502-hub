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
