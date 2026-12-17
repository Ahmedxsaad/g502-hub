"""SENSITIVITY page: DPI levels, default and sniper level, report rate."""

from math import log

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QSpinBox, QWidget

from ...device import dpi_range_summary, snap_dpi, step_dpi
from ...onboard import SPECIAL_CODES, Special
from .. import theme
from ..widgets import ChoiceList, ElideButton, heading, muted
from . import Page

TICKS = [100, 400, 800, 1600, 3200, 6400, 12800, 25600]
SNIPER_RED = "#ff5a5f"


MARKER_GAP = 21  # px between level markers (18 px wide), so close levels never cover each other


class DpiTrack(QWidget):
    """Log-scale track with one draggable marker per DPI level."""

    dragging = Signal(int, int)  # level slot, dpi
    committed = Signal(int, int)
    add = Signal(int)  # dpi

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(96)
        self.ranges = [(100, 25600, 50)]
        self.lo, self.hi, self.step = 100, 25600, 50
        self.levels = []  # [(slot, dpi)]
        self.default = self.shift = self.active = None
        self._drag = None
        self.setToolTip(self.tr("Drag a level to change it. Click the track to add a level there."))

    def set_ranges(self, ranges):
        self.ranges = list(ranges)
        self.lo, self.hi, self.step = dpi_range_summary(self.ranges)

    def _x(self, dpi):
        r = self._track()
        if self.hi <= self.lo:
            return r.left()
        clamped = min(max(dpi, self.lo), self.hi)
        return r.left() + r.width() * log(clamped / self.lo) / log(self.hi / self.lo)

    def _dpi(self, x):
        r = self._track()
        frac = min(max((x - r.left()) / r.width(), 0), 1) if r.width() > 0 else 0
        dpi = self.lo * (self.hi / self.lo) ** frac if self.hi > self.lo else self.lo
        return snap_dpi(dpi, self.ranges)

    def _ticks(self):
        ticks = [self.lo]
        for t in TICKS:
            if self.lo < t < self.hi and self._x(t) - self._x(ticks[-1]) >= 26:
                ticks.append(t)
        if self.hi > self.lo:
            if len(ticks) > 1 and self._x(self.hi) - self._x(ticks[-1]) < 26:
                ticks.pop()
            ticks.append(self.hi)
        return ticks

    def _track(self):
        return QRectF(14, 40, self.width() - 28, 4)

    def _positions(self):
        """{slot: x} of each level's marker: at its DPI, nudged apart where levels sit close together."""
        r = self._track()
        clusters = []  # [sum of the levels' x, [slots]], left to right
        for x, slot in sorted((self._x(dpi), slot) for slot, dpi in self.levels):
            clusters.append([x, [slot]])
            while len(clusters) > 1:
                (a_sum, a), (b_sum, b) = clusters[-2], clusters[-1]
                a_right = a_sum / len(a) + (len(a) - 1) * MARKER_GAP / 2
                b_left = b_sum / len(b) - (len(b) - 1) * MARKER_GAP / 2
                if b_left - a_right >= MARKER_GAP:
                    break
                clusters[-2:] = [[a_sum + b_sum, a + b]]
        out = {}
        for total, slots in clusters:
            span = (len(slots) - 1) * MARKER_GAP
            start = min(max(total / len(slots) - span / 2, r.left()), r.right() - span)
            for i, slot in enumerate(slots):
                out[slot] = start + i * MARKER_GAP
        return out

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self._track()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.BORDER))
        p.drawRoundedRect(r, 2, 2)
        f = QFont(theme.FONT_FAMILY)
        f.setPixelSize(10)
        p.setFont(f)
        for t in self._ticks():
            x = self._x(t)
            p.setPen(QPen(QColor(theme.FAINT), 1))
            p.drawLine(QPointF(x, r.bottom() + 4), QPointF(x, r.bottom() + 8))
            label = f"{t // 1000}k" if t >= 10000 else str(t)
            p.drawText(QRectF(x - 20, r.bottom() + 10, 40, 14), Qt.AlignmentFlag.AlignCenter, label)
        f.setPixelSize(10)
        f.setWeight(QFont.Weight.Bold)
        p.setFont(f)
        spots = self._positions()
        for n, (slot, dpi) in enumerate(self.levels):
            c = QPointF(spots[slot], r.center().y())
            if slot == self.shift:
                p.setPen(QPen(QColor(SNIPER_RED), 2))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(c, 13, 13)
            is_default = slot == self.default
            p.setPen(QPen(QColor(theme.ACCENT if is_default else "#5c6470"), 1.4))
            p.setBrush(QColor(theme.ACCENT if is_default else theme.RAISED))
            p.drawEllipse(c, 9, 9)
            p.setPen(QColor("#001018" if is_default else theme.TEXT))
            p.drawText(QRectF(c.x() - 9, c.y() - 9, 18, 18), Qt.AlignmentFlag.AlignCenter, str(n + 1))
            if slot == self.active:
                p.setPen(QColor(theme.ACCENT))
                p.drawText(QRectF(c.x() - 30, c.y() - 34, 60, 14), Qt.AlignmentFlag.AlignCenter, f"{dpi}")
                p.drawText(QRectF(c.x() - 30, c.y() - 24, 60, 12), Qt.AlignmentFlag.AlignCenter, "▼")

    def mousePressEvent(self, e):
        x = e.position().x()
        near = [(abs(spot - x), slot) for slot, spot in self._positions().items()]
        if near and min(near)[0] < 14:
            self._drag = min(near)[1]
        elif len(self.levels) < 5 and abs(e.position().y() - self._track().center().y()) < 16:
            self.add.emit(self._dpi(x))

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            dpi = self._dpi(e.position().x())
            self.levels = [(s, dpi if s == self._drag else d) for s, d in self.levels]
            self.update()
            self.dragging.emit(self._drag, dpi)

    def mouseReleaseEvent(self, e):
        if self._drag is not None:
            slot, self._drag = self._drag, None
            self.committed.emit(slot, dict(self.levels)[slot])


class DpiSpinBox(QSpinBox):
    """QSpinBox that steps cleanly across piecewise DPI ranges (0x2201 and 0x2202)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.ranges = [(100, 25600, 50)]

    def set_ranges(self, ranges):
        self.ranges = list(ranges)
        lo, hi, step = dpi_range_summary(self.ranges)
        self.setRange(lo, hi)
        self.setSingleStep(step)

    def stepBy(self, steps):
        self.setValue(step_dpi(self.value(), steps, self.ranges))


class LevelRow(QWidget):
    changed = Signal(int, int)
    make_default = Signal(int)
    make_shift = Signal(int)
    remove = Signal(int)

    def __init__(self):
        super().__init__()
        self.slot = 0
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(6)
        self.name = QLabel()  # the level's number, like its marker on the track
        self.name.setFixedSize(22, 22)
        self.name.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.name)
        self.spin = DpiSpinBox()
        self.spin.setKeyboardTracking(False)
        self.spin.setSuffix(" DPI")
        self.spin.setMinimumWidth(90)
        self.spin.valueChanged.connect(self._on_value)
        row.addWidget(self.spin)
        self.default_btn = ElideButton(self.tr("Default"))
        self.default_btn.setCheckable(True)
        self.default_btn.clicked.connect(lambda: self.make_default.emit(self.slot))
        row.addWidget(self.default_btn)
        self.shift_btn = ElideButton(self.tr("Sniper"))
        self.shift_btn.setCheckable(True)
        self.shift_btn.clicked.connect(lambda: self.make_shift.emit(self.slot))
        row.addWidget(self.shift_btn)
        self.remove_btn = QPushButton("✕")
        self.remove_btn.setObjectName("Flat")
        self.remove_btn.setToolTip(self.tr("Remove this level"))
        self.remove_btn.clicked.connect(lambda: self.remove.emit(self.slot))
        row.addWidget(self.remove_btn)

    def _on_value(self, value):
        snapped = snap_dpi(value, self.spin.ranges)
        if snapped != value:
            self.spin.blockSignals(True)
            self.spin.setValue(snapped)
            self.spin.blockSignals(False)
        self.changed.emit(self.slot, snapped)

    def show_level(self, n, slot, dpi, rng, is_default, is_shift, active, removable):
        self.slot = slot
        self.name.setText(str(n))
        self.name.setToolTip(self.tr("Level {n}").format(n=n))
        self.name.setStyleSheet(
            f"border-radius: 11px; font-size: 11px; font-weight: 700; border: 1px solid "
            + (f"{theme.ACCENT}; background: {theme.ACCENT}; color: #001018;" if active
               else f"#5c6470; background: {theme.RAISED}; color: {theme.TEXT};"))
        ranges = [rng] if (len(rng) == 3 and isinstance(rng[0], int)) else list(rng)
        self.spin.blockSignals(True)
        self.spin.set_ranges(ranges)
        self.spin.setValue(dpi)
        self.spin.blockSignals(False)
        self.default_btn.setChecked(is_default)
        self.default_btn.setStyleSheet(f"color: {theme.ACCENT};" if is_default else "")
        self.shift_btn.setChecked(is_shift)
        self.shift_btn.setStyleSheet(f"color: {SNIPER_RED};" if is_shift else "")
        self.remove_btn.setEnabled(removable)


class SensitivityPage(Page):
    icon = "sensitivity"
    mouse_mode = "plain"

    @property
    def title(self):
        return self.tr("SENSITIVITY")

    def __init__(self, *args):
        super().__init__(*args)
        title = QLabel(self.tr("Sensitivity"))
        title.setObjectName("Title")
        self.layout.addWidget(title)
        self.layout.addWidget(muted(self.tr("Up to 5 DPI levels. G7/G8 step through them by default; "
                                            "the sniper level applies while DPI shift is held."), "Faint"))
        self.track = DpiTrack()
        self.track.dragging.connect(self._dragging)
        self.track.committed.connect(self._set_dpi)
        self.track.add.connect(self._add_at)
        self.layout.addWidget(self.track)

        self.layout.addWidget(heading(self.tr("DPI levels")))
        self.rows = []
        for _ in range(5):
            row = LevelRow()
            row.changed.connect(self._set_dpi)
            row.make_default.connect(lambda s: self.state.edit(lambda p: setattr(p, "default_dpi_index", s)))
            row.make_shift.connect(lambda s: self.state.edit(lambda p: setattr(p, "shift_dpi_index", s)))
            row.remove.connect(self._remove)
            self.rows.append(row)
            self.layout.addWidget(row)
        self.add_btn = QPushButton(self.tr("+  Add level"))
        self.add_btn.clicked.connect(self._add)
        self.layout.addWidget(self.add_btn)
        self.shift_hint = muted("", "Faint")
        self.layout.addWidget(self.shift_hint)

        self.layout.addWidget(heading(self.tr("Report rate")))
        self.rate = ChoiceList([(ms, f"{1000 // ms} Hz") for ms in (8, 4, 2, 1)], columns=4)
        self.rate.changed.connect(lambda ms: self.state.edit(lambda p: setattr(p, "report_interval_ms", ms)))
        self.layout.addWidget(self.rate)
        self.layout.addWidget(muted(self.tr("1000 Hz is the most responsive. Lower rates use slightly less CPU."), "Faint"))
        self.layout.addStretch()

    def _dragging(self, slot, dpi):
        if slot == self.state.dpi_index:
            self.state.preview_dpi(dpi)

    def _set_dpi(self, slot, dpi):
        self.state.edit(lambda p: p.dpi.__setitem__(slot, dpi))

    def _relevel(self, values):
        """Store levels contiguously, keeping default, sniper and the active level on the same DPI."""
        profile = self.state.profile()
        remap = {s: i for i, (s, _) in enumerate(values)}
        default = remap.get(profile.default_dpi_index, 0)
        shift = remap.get(profile.shift_dpi_index, 0)

        def change(p):
            p.dpi = [d for _, d in values] + [0] * (5 - len(values))
            p.default_dpi_index, p.shift_dpi_index = default, shift
        self.state.edit(change, dpi_index=remap.get(self.state.dpi_index, default))

    def _remove(self, slot):
        self._relevel([(s, d) for s, d in self.state.profile().dpi_levels() if s != slot])

    def _dpi_ranges(self):
        ranges = getattr(self.state, "dpi_ranges", None)
        if isinstance(ranges, (list, tuple)) and ranges and isinstance(ranges[0], (list, tuple)):
            return ranges
        return [self.state.dpi_range]

    def _add(self):
        levels = self.state.profile().dpi_levels()
        last = levels[-1][1] if levels else 800
        self._relevel(levels + [(10, snap_dpi(last * 2, self._dpi_ranges()))])

    def _add_at(self, dpi):
        levels = self.state.profile().dpi_levels()
        at = next((i for i, (_, d) in enumerate(levels) if d > dpi), len(levels))
        self._relevel(levels[:at] + [(10, dpi)] + levels[at:])

    def refresh(self):
        profile = self.state.profile()
        if profile is None:
            return
        levels = profile.dpi_levels()
        ranges = self._dpi_ranges()
        t = self.track
        t.set_ranges(ranges)
        t.levels = levels
        t.default, t.shift, t.active = profile.default_dpi_index, profile.shift_dpi_index, self.state.dpi_index
        t.update()
        for i, row in enumerate(self.rows):
            if i < len(levels):
                slot, dpi = levels[i]
                row.show_level(i + 1, slot, dpi, ranges, slot == profile.default_dpi_index,
                               slot == profile.shift_dpi_index, slot == self.state.dpi_index, len(levels) > 1)
                row.show()
            else:
                row.hide()
        self.add_btn.setEnabled(len(levels) < 5)
        self.rate.set_value(profile.report_interval_ms)
        has_shift = any(isinstance(b, Special) and b.function == SPECIAL_CODES["dpi-shift"]
                        for b in profile.buttons)
        self.shift_hint.setText("" if has_shift else
                                self.tr("No button is set to DPI shift in this profile, so the sniper "
                                        "level isn't used. Assign DPI shift to G6 under Assignments."))
        self.shift_hint.setVisible(not has_shift)
