"""The guided tour, and the DPI track keeping close levels apart."""

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import QPoint, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QKeyEvent  # noqa: E402
from PySide6.QtCore import QEvent  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton, QWidget  # noqa: E402

from g502hub.gui.pages.sensitivity import MARKER_GAP, DpiTrack  # noqa: E402
from g502hub.gui.tour import PADDING, Step, Tour  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app):
    w = QWidget()
    w.resize(1000, 700)
    w.left = QPushButton("left", w)
    w.left.setGeometry(20, 80, 200, 500)
    w.top = QPushButton("top", w)
    w.top.setGeometry(400, 10, 200, 40)
    w.show()
    yield w
    w.close()


def steps(w, opened):
    return [Step("Welcome", "hello"),
            Step("Top", "the top", lambda: w.top, side="below"),
            Step("Left", "the left", lambda: w.left, lambda: opened.append("left"))]


def key(tour, k):
    tour.keyPressEvent(QKeyEvent(QEvent.Type.KeyPress, k, Qt.KeyboardModifier.NoModifier))


def test_the_tour_lights_each_part_and_puts_its_card_beside_it(app, window):
    opened = []
    tour = Tour(window, steps(window, opened))
    ends = []
    tour.finished.connect(ends.append)
    tour.start()
    assert tour.hole.isEmpty() and tour.mask().isEmpty()  # the welcome card: nothing lit
    assert tour.back_btn.isHidden() and tour.next_btn.text() == "Show me around"
    tour.next()
    tour._anim.stop()
    tour._set_hole(tour._target_rect())
    assert tour.hole == QRectF(400 - PADDING, 10 - PADDING, 200 + 2 * PADDING, 40 + 2 * PADDING)
    card = QRectF(tour.card.geometry())
    assert card.top() >= tour.hole.bottom() and not card.intersects(tour.hole)  # below it, as asked
    # The lit part lets clicks through to the app; the dimmed part doesn't
    assert not tour.mask().contains(QPoint(500, 30)) and tour.mask().contains(QPoint(900, 650))
    key(tour, Qt.Key.Key_Right)
    assert opened == ["left"] and tour.index == 2 and tour.next_btn.text() == "Done"
    assert not QRectF(tour.card.geometry()).intersects(tour._target_rect())
    assert tour.skip_btn.isHidden()  # the last step only has Back and Done
    key(tour, Qt.Key.Key_Left)
    assert tour.index == 1
    tour.next()
    tour.next()
    assert ends == [True] and tour.isHidden()


def test_escape_skips_the_tour(app, window):
    tour = Tour(window, steps(window, []))
    ends = []
    tour.finished.connect(ends.append)
    tour.start()
    tour.next()
    key(tour, Qt.Key.Key_Escape)
    assert ends == [False]


def test_a_cancelled_tour_isnt_counted_as_seen(app, window):
    tour = Tour(window, steps(window, []))
    ends = []
    tour.finished.connect(ends.append)
    tour.start()
    tour.cancel()  # the mouse went away
    assert ends == [] and tour.isHidden()


def test_the_overlay_follows_the_window_size(app, window):
    tour = Tour(window, steps(window, []))
    tour.start()
    window.resize(1200, 800)
    app.processEvents()
    assert tour.geometry() == window.rect()
    tour.skip()


def test_close_dpi_levels_are_drawn_apart(app):
    track = DpiTrack()
    track.resize(360, 96)
    track.levels = [(0, 1600), (1, 1650), (2, 1700), (3, 6400), (4, 25600)]
    spots = track._positions()
    xs = sorted(spots.values())
    assert all(b - a >= MARKER_GAP - 1e-6 for a, b in zip(xs, xs[1:]))
    r = track._track()
    assert r.left() <= xs[0] and xs[-1] <= r.right()
    assert spots[3] == pytest.approx(track._x(6400))  # a level with room stays at its DPI
    # The three close ones stay centred where they are, in DPI order
    assert spots[0] < spots[1] < spots[2]
    assert spots[1] == pytest.approx((track._x(1600) + track._x(1650) + track._x(1700)) / 3)
