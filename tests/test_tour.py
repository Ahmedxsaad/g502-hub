"""The guided tour, and the DPI track keeping close levels apart."""

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import QPoint, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QKeyEvent  # noqa: E402
from PySide6.QtCore import QEvent  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton, QWidget  # noqa: E402

from g502hub.gui.pages.sensitivity import MARKER_GAP, DpiSpinBox, DpiTrack, LevelRow, SensitivityPage  # noqa: E402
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


def test_a_step_as_big_as_the_window_keeps_its_card_on_top(app, window):
    """A full-width page leaves no room beside it: the card sits inside the lit area, and still shows."""
    whole = QPushButton("page", window)
    whole.setGeometry(0, 0, 1000, 700)
    whole.show()
    tour = Tour(window, [Step("Page", "all of it", lambda: whole)])
    tour.start()
    tour._anim.stop()
    card = tour.card.geometry()
    assert QRectF(card).intersects(tour.hole)
    assert tour.mask().contains(card.center())  # not cut out with the lit area
    assert not tour.mask().contains(QPoint(card.left() - 30, card.top() - 30))  # the rest lets clicks through
    tour.skip()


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


def test_sensitivity_page_handles_piecewise_44k_dpi(app):
    from types import SimpleNamespace
    from unittest.mock import MagicMock
    from g502hub.device import valid_dpi
    from g502hub.onboard import Unassigned

    ranges = [
        (100, 200, 1), (200, 500, 2), (500, 1000, 5), (1000, 2000, 10),
        (2000, 5000, 20), (5000, 10000, 50), (10000, 20000, 100),
        (20000, 32000, 125), (32000, 44000, 200),
    ]
    # Track scales ticks up to 44k and snaps drags to valid piecewise DPI values
    track = DpiTrack()
    track.resize(360, 96)
    assert track._ticks() == [100, 400, 1600, 6400, 25600]  # every other octave: room for each label
    track.set_ranges(ranges)
    assert track._ticks()[-1] == 44000
    track.levels = [(0, 150), (1, 1600), (2, 25625), (3, 44000)]
    track.default, track.shift, track.active = 1, 0, 1
    assert not track.grab().isNull()  # exercises paintEvent with 44k ticks and markers
    assert track._dpi(track._track().left()) == 100
    assert track._dpi(track._track().right()) == 44000
    for frac in (0.0, 0.15, 0.3, 0.5, 0.75, 0.9, 1.0):
        x = track._track().left() + track._track().width() * frac
        assert valid_dpi(track._dpi(x), ranges)

    # Spinbox steps cleanly across segment boundaries
    spin = DpiSpinBox()
    spin.set_ranges(ranges)
    assert spin.minimum() == 100 and spin.maximum() == 44000
    spin.setValue(200)
    spin.stepBy(1)
    assert spin.value() == 202
    spin.stepBy(-2)
    assert spin.value() == 199
    spin.setValue(20000)
    spin.stepBy(1)
    assert spin.value() == 20125
    spin.stepBy(-2)
    assert spin.value() == 19900

    # LevelRow snaps invalid typed values and emits valid ones
    row = LevelRow()
    emitted = []
    row.changed.connect(lambda slot, dpi: emitted.append((slot, dpi)))
    row.show_level(1, 0, 1600, ranges, True, False, True, True)
    row.spin.setValue(25600)
    assert row.spin.value() == 25625 and emitted[-1] == (0, 25625)
    row.spin.setValue(44000)
    assert row.spin.value() == 44000 and emitted[-1] == (0, 44000)

    # SensitivityPage refreshes with 44k ranges and _add() snaps & clamps cleanly
    profile = SimpleNamespace(
        dpi=[800, 24000, 0, 0, 0], default_dpi_index=0, shift_dpi_index=0,
        report_interval_ms=1, buttons=[Unassigned()] * 11,
        dpi_levels=lambda: [(i, d) for i, d in enumerate(profile.dpi) if d not in (0, 0xFFFF)],
    )
    state = MagicMock(dpi_ranges=ranges, dpi_range=(100, 44000, 1), dpi_index=0)
    state.profile.return_value = profile
    state.edit.side_effect = lambda fn, **kw: fn(profile)
    page = SensitivityPage(state, MagicMock(), MagicMock())
    page.refresh()
    assert page.track.hi == 44000 and page.rows[0].spin.maximum() == 44000
    page._add()
    assert profile.dpi[:3] == [800, 24000, 0]  # a draft until Apply
    page.apply()
    assert profile.dpi[:3] == [800, 24000, 44000]
