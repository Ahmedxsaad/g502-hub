"""Widgets that keep long translations from widening the side panel."""

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

from g502hub.gui.widgets import CheckBox, ElideButton  # noqa: E402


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
