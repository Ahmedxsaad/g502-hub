"""SENSITIVITY page: DPI levels, default and sniper level, report rate."""

import copy
from math import log

from PySide6.QtCore import QPoint, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSpinBox, QToolButton, QVBoxLayout, QWidget

from ...device import dpi_range_summary, snap_dpi, step_dpi
from ...onboard import SPECIAL_CODES, Special
from .. import theme
from ..chrome import Flip, Menu, caps, dot, glow, text_width
from ..widgets import Hint, LinkButton, SegmentBar, Tag, page_heading, section
from . import Page

TICKS = [100, 400, 800, 1600, 3200, 6400, 12800, 25600]
SNIPER_RED = "#ff5a5f"
TICK_GAP = 50  # px between the track's labels
MARKER_GAP = 21  # px between level markers (18 px wide), so close levels never cover each other


def dpi_label(dpi):
    """100, 1600, 25.6k, 44k: the track's labels."""
    if dpi < 10000:
        return str(dpi)
    k = dpi / 1000
    return f"{k:.0f}k" if k == int(k) else f"{k:.1f}k"


class DpiNow(Flip, QWidget):
    """The one big thing on the page: the DPI the mouse is at, and which level that is."""

    def __init__(self):
        super().__init__()
        self.dpi, self.level, self.total, self.default = 0, 0, 0, False
        self.setFixedHeight(104)

    def show_dpi(self, dpi, level, total, default):
        self.dpi, self.level, self.total, self.default = dpi, level, total, default
        self.update()

    def sizeHint(self):
        return QSize(300, 104)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        number = theme.font(72, QFont.Weight.Light)
        number.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, -3)
        p.setFont(number)
        p.setPen(QColor(theme.TEXT))
        text = str(self.dpi)
        nw = text_width(number, text)
        p.drawText(self.fr(-4, 0, nw + 8, 76), self.lead(Qt.AlignmentFlag.AlignBottom), text)
        unit = caps(13, QFont.Weight.Bold, 2)
        p.setFont(unit)
        p.setPen(QColor(theme.ACCENT))
        p.drawText(self.fr(nw + 10, 0, 60, 66), self.lead(Qt.AlignmentFlag.AlignBottom), "DPI")
        dot(p, self.fp(4, 94), 7, theme.ACCENT)
        p.setFont(theme.font(13, QFont.Weight.Medium))
        p.setPen(QColor(theme.MUTED))
        line = (self.tr("Level {level} of {total} · default") if self.default
                else self.tr("Level {level} of {total}")).format(level=self.level, total=self.total)
        p.drawText(self.fr(15, 84, self.width() - 15, 20), self.lead(), line)


class DpiTrack(QWidget):
    """Log-scale track with one draggable marker per DPI level."""

    dragging = Signal(int, int)  # level slot, dpi
    committed = Signal(int, int)
    add = Signal(int)  # dpi

    def __init__(self):
        super().__init__()
        self.setFixedHeight(52)
        self.ranges = [(100, 25600, 50)]
        self.lo, self.hi, self.step = 100, 25600, 50
        self.levels = []  # [(slot, dpi)]
        self.default = self.shift = self.active = None
        self._drag = None
        self.setCursor(Qt.CursorShape.PointingHandCursor)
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
            if self.lo < t < self.hi and self._x(t) - self._x(ticks[-1]) >= TICK_GAP:
                ticks.append(t)
        if self.hi > self.lo:
            if len(ticks) > 1 and self._x(self.hi) - self._x(ticks[-1]) < TICK_GAP:
                ticks.pop()
            ticks.append(self.hi)
        return ticks

    def _track(self):
        return QRectF(9, 13, self.width() - 18, 2)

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
        p.drawRoundedRect(r, 1, 1)
        active = dict(self.levels).get(self.active)
        if active is not None:
            fill = QRectF(r.left() - 9, r.top(), self._x(active) - r.left() + 9, r.height())
            g = QLinearGradient(fill.topLeft(), fill.topRight())
            g.setColorAt(0, QColor(theme.ACCENT).darker(220))
            g.setColorAt(1, QColor(theme.ACCENT))
            glow(p, QPointF(self._x(active), r.center().y()), 10, theme.ACCENT, 0.25)
            p.setBrush(g)
            p.drawRoundedRect(fill, 1, 1)
        f = theme.font(11, QFont.Weight.Medium)
        p.setFont(f)
        p.setPen(QColor(theme.FAINT))
        ticks = self._ticks()
        for t in ticks:
            x = self._x(t)
            label = dpi_label(t)
            if t == ticks[0]:
                rect, align = QRectF(r.left() - 9, 30, 60, 16), Qt.AlignmentFlag.AlignLeft
            elif t == ticks[-1]:
                rect, align = QRectF(r.right() + 9 - 60, 30, 60, 16), Qt.AlignmentFlag.AlignRight
            else:
                rect, align = QRectF(x - 30, 30, 60, 16), Qt.AlignmentFlag.AlignHCenter
            p.drawText(rect, align | Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignVCenter, label)
        spots = self._positions()
        for slot, dpi in self.levels:
            c = QPointF(spots[slot], r.center().y())
            if slot == self.active:
                glow(p, c, 18, theme.ACCENT, 0.55)
                p.setPen(QPen(QColor("#ffffff"), 2))
                p.setBrush(QColor(theme.ACCENT))
                p.drawEllipse(c, 8, 8)
            else:
                p.setPen(QPen(QColor(SNIPER_RED if slot == self.shift else "#5b6273"), 1.5))
                p.setBrush(QColor(theme.BG))
                p.drawEllipse(c, 5.25, 5.25)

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


TAGS_ROOM = 178  # what a level's row leaves for its tags: 376 px less the number, a 5-digit DPI and ⋯


class LevelRow(QFrame):
    """One DPI level: its number, its DPI (type over it), its tags, and a ⋯ menu for the rest."""

    changed = Signal(int, int)
    make_default = Signal(int)
    make_shift = Signal(int)
    remove = Signal(int)

    def __init__(self):
        super().__init__()
        self.setObjectName("LevelRow")
        self.setFixedHeight(44)
        self.slot = 0
        self.is_default = self.is_shift = False
        self.removable = True
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 0, 8, 0)
        row.setSpacing(8)
        self.name = QLabel()  # the level's number
        self.name.setFixedWidth(12)
        row.addWidget(self.name)
        self.spin = DpiSpinBox()
        self.spin.setObjectName("LevelDpi")
        self.spin.setKeyboardTracking(False)
        self.spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.spin.setFixedWidth(72)
        self.spin.valueChanged.connect(self._on_value)
        row.addWidget(self.spin)
        unit = QLabel("DPI")
        unit.setObjectName("Faint")
        row.addWidget(unit)
        row.addStretch()
        self.sniper_tag = Tag(self.tr("Sniper"), SNIPER_RED, "sensitivity", "#ff8a8e")
        row.addWidget(self.sniper_tag)
        self.default_tag = Tag(self.tr("Default"), theme.ACCENT, "star")
        row.addWidget(self.default_tag)
        self.more = QToolButton()
        self.more.setObjectName("More")
        self.more.setText("···")
        self.more.setFixedSize(30, 30)
        self.more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.more.setToolTip(self.tr("More for this level"))
        self.more.clicked.connect(self._menu)
        row.addWidget(self.more)

    def _menu(self):
        menu = Menu(self)
        menu.row(self.tr("Make it the default level"), lambda: self.make_default.emit(self.slot),
                 icon="star", checked=self.is_default)
        menu.row(self.tr("Use it as the sniper level"), lambda: self.make_shift.emit(self.slot),
                 icon="sensitivity", checked=self.is_shift)
        menu.addSeparator()
        menu.row(self.tr("Remove this level"), (lambda: self.remove.emit(self.slot)) if self.removable else None,
                 icon="trash", danger=self.removable)
        menu.adjustSize()
        menu.popup(self.more.mapToGlobal(QPoint(self.more.width() - menu.sizeHint().width(), self.more.height() + 4)))
        self._open_menu = menu

    def _fit(self):
        """As wide as the number it shows, so DPI sits right after it."""
        self.spin.setFixedWidth(text_width(theme.font(15, QFont.Weight.Medium), str(self.spin.value())) + 14)

    def _on_value(self, value):
        snapped = snap_dpi(value, self.spin.ranges)
        if snapped != value:
            self.spin.blockSignals(True)
            self.spin.setValue(snapped)
            self.spin.blockSignals(False)
        self._fit()
        self.changed.emit(self.slot, snapped)

    def show_level(self, n, slot, dpi, rng, is_default, is_shift, active, removable):
        self.slot, self.is_default, self.is_shift, self.removable = slot, is_default, is_shift, removable
        self.name.setText(str(n))
        self.name.setToolTip(self.tr("Level {n}").format(n=n))
        self.name.setStyleSheet(f"font-size: 13px; font-weight: 700; color: {theme.ACCENT if active else theme.FAINT};")
        self.setProperty("active", "true" if active else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        ranges = [rng] if (len(rng) == 3 and isinstance(rng[0], int)) else list(rng)
        self.spin.blockSignals(True)
        self.spin.set_ranges(ranges)
        self.spin.setValue(dpi)
        self.spin.blockSignals(False)
        self._fit()
        self.default_tag.setVisible(is_default)
        self.sniper_tag.setVisible(is_shift)
        # one level can be both: where the two names don't fit beside it, SNIPER is just its crosshair
        both = self.default_tag.sizeHint().width() + self.sniper_tag.full_width()
        self.sniper_tag.set_short(is_default and is_shift and both > TAGS_ROOM)


class SensitivityPage(Page):
    icon = "sensitivity"
    mouse_mode = "plain"
    spacing = 28

    @property
    def title(self):
        return self.tr("SENSITIVITY")

    def __init__(self, *args):
        super().__init__(*args)
        # Changes wait in a draft until Apply: trying values doesn't keep changing the mouse's DPI
        self.pending = []  # edits to the profile, in order
        self.pending_index = None  # the level the mouse should be on once they're applied
        self.pending_slot = None
        self._draft = None
        self.on_pending = None  # set by the window: a dot on the rail while changes wait
        scroll = self.panel
        self.panel = QWidget()
        outer = QVBoxLayout(self.panel)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(scroll, 1)
        self.apply_bar = self._apply_bar()
        outer.addWidget(self.apply_bar)
        if hasattr(self.state, "activeChanged"):
            self.state.activeChanged.connect(self._slot_changed)
        page_heading(self.layout, self.tr("Sensitivity"), self.tr("G7 and G8 step through your levels. Hold G6 for sniper."))
        self.now = DpiNow()
        self.layout.addWidget(self.now)
        self.track = DpiTrack()
        self.track.committed.connect(self._set_dpi)
        self.track.add.connect(self._add_at)
        self.layout.addWidget(self.track)

        levels = QWidget()
        col = QVBoxLayout(levels)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(2)
        head = QWidget()
        hrow = QHBoxLayout(head)
        hrow.setContentsMargins(0, 0, 0, 0)
        self.levels_heading = QLabel()
        self.levels_heading.setObjectName("Heading")
        hrow.addWidget(self.levels_heading)
        hrow.addStretch()
        self.add_btn = LinkButton(self.tr("+  Add level"))
        self.add_btn.clicked.connect(self._add)
        hrow.addWidget(self.add_btn)
        col.addWidget(head)
        col.addSpacing(6)
        self.rows = []
        for _ in range(5):
            row = LevelRow()
            row.changed.connect(self._set_dpi)
            row.make_default.connect(lambda s: self._edit(lambda p: setattr(p, "default_dpi_index", s)))
            row.make_shift.connect(lambda s: self._edit(lambda p: setattr(p, "shift_dpi_index", s)))
            row.remove.connect(self._remove)
            self.rows.append(row)
            col.addWidget(row)
        col.addSpacing(8)
        self.shift_hint = Hint()
        col.addWidget(self.shift_hint)
        self.layout.addWidget(levels)

        rate = QWidget()
        rcol = QVBoxLayout(rate)
        rcol.setContentsMargins(0, 0, 0, 0)
        rcol.setSpacing(10)
        rcol.addWidget(section(self.tr("Report rate")))
        self.rate = SegmentBar([(8, "125"), (4, "250"), (2, "500"), (1, "1000 Hz")])
        self.rate.changed.connect(lambda ms: self._edit(lambda p: setattr(p, "report_interval_ms", ms)))
        rcol.addWidget(self.rate)
        note = QLabel(self.tr("1000 Hz is the most responsive. Lower rates use slightly less CPU."))
        note.setObjectName("Faint")
        note.setWordWrap(True)
        rcol.addWidget(note)
        self.layout.addWidget(rate)
        self.layout.addStretch()

    # ------------------------------------------------------------ the draft

    def _apply_bar(self):
        bar = QFrame()
        bar.setObjectName("ApplyBar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(16, 12, 12, 12)
        row.setSpacing(10)
        mark = QLabel()
        mark.setFixedSize(8, 8)
        mark.setStyleSheet(f"background: {theme.AMBER}; border-radius: 4px;")
        row.addWidget(mark)
        text = QLabel(self.tr("Not applied yet"))
        text.setObjectName("SettingTitle")
        text.setWordWrap(True)
        row.addWidget(text, 1)
        self.discard_btn = QPushButton(self.tr("Discard"))
        self.discard_btn.setObjectName("Quiet")
        self.discard_btn.clicked.connect(self.discard)
        row.addWidget(self.discard_btn)
        self.apply_btn = QPushButton(self.tr("Apply"))
        self.apply_btn.setObjectName("Primary")
        self.apply_btn.clicked.connect(self.apply)
        row.addWidget(self.apply_btn)
        holder = QWidget()
        h = QVBoxLayout(holder)
        h.setContentsMargins(24, 8, 24, 16)
        h.addWidget(bar)
        holder.hide()
        return holder

    def _profile(self):
        """The profile as it will be once applied: the mouse's, with the draft's changes."""
        base = self.state.profile()
        if base is None or not self.pending:
            return base
        if self._draft is None:
            self._draft = copy.deepcopy(base)
            for change in self.pending:
                change(self._draft)
        return self._draft

    def _active_index(self):
        return self.pending_index if self.pending and self.pending_index is not None else self.state.dpi_index

    def _edit(self, change, dpi_index=None):
        if not self.pending:
            self.pending_slot = self.state.active_slot
        self.pending.append(change)
        if dpi_index is not None:
            self.pending_index = dpi_index
        self._draft = None
        self.refresh()
        self._show_pending()

    def apply(self):
        """Save the draft to the mouse: one write, right away."""
        if not self.pending:
            return
        changes, index = list(self.pending), self.pending_index

        def change(p):
            for c in changes:
                c(p)
        self._clear()
        self.state.edit(change, dpi_index=index)
        if callable(getattr(self.state, "flush", None)):
            self.state.flush()
        self.refresh()

    def discard(self):
        self._clear()
        self.refresh()

    def _clear(self):
        self.pending, self.pending_index, self.pending_slot, self._draft = [], None, None, None
        self._show_pending()

    def _show_pending(self):
        self.apply_bar.setVisible(bool(self.pending))
        if self.on_pending is not None:
            self.on_pending(bool(self.pending))

    def _slot_changed(self):
        """Another profile came up (G9, the picker, a rule): the draft was for the one before."""
        if self.pending and self.state.active_slot != self.pending_slot:
            self._clear()
            self.state.status.emit("info", self.tr("The DPI changes weren't applied: the profile changed."))
            self.refresh()

    def reset(self):
        self._slot_changed()
        self.refresh()

    # ------------------------------------------------------------ edits

    def _set_dpi(self, slot, dpi):
        self._edit(lambda p: p.dpi.__setitem__(slot, dpi))

    def _relevel(self, values):
        """Store levels contiguously, keeping default, sniper and the active level on the same DPI."""
        profile = self._profile()
        remap = {s: i for i, (s, _) in enumerate(values)}
        default = remap.get(profile.default_dpi_index, 0)
        shift = remap.get(profile.shift_dpi_index, 0)

        def change(p):
            p.dpi = [d for _, d in values] + [0] * (5 - len(values))
            p.default_dpi_index, p.shift_dpi_index = default, shift
        self._edit(change, dpi_index=remap.get(self._active_index(), default))

    def _remove(self, slot):
        self._relevel([(s, d) for s, d in self._profile().dpi_levels() if s != slot])

    def _dpi_ranges(self):
        ranges = getattr(self.state, "dpi_ranges", None)
        if isinstance(ranges, (list, tuple)) and ranges and isinstance(ranges[0], (list, tuple)):
            return ranges
        return [self.state.dpi_range]

    def _add(self):
        levels = self._profile().dpi_levels()
        last = levels[-1][1] if levels else 800
        self._relevel(levels + [(10, snap_dpi(last * 2, self._dpi_ranges()))])

    def _add_at(self, dpi):
        levels = self._profile().dpi_levels()
        at = next((i for i, (_, d) in enumerate(levels) if d > dpi), len(levels))
        self._relevel(levels[:at] + [(10, dpi)] + levels[at:])

    def refresh(self):
        profile = self._profile()
        if profile is None:
            return
        active = self._active_index()
        levels = profile.dpi_levels()
        ranges = self._dpi_ranges()
        t = self.track
        t.set_ranges(ranges)
        t.levels = levels
        t.default, t.shift, t.active = profile.default_dpi_index, profile.shift_dpi_index, active
        t.update()
        slots = [s for s, _ in levels]
        if active in slots:
            n = slots.index(active)
            self.now.show_dpi(levels[n][1], n + 1, len(levels), active == profile.default_dpi_index)
        self.levels_heading.setText(self.tr("DPI levels · {count} of 5").format(count=len(levels)).upper())
        for i, row in enumerate(self.rows):
            if i < len(levels):
                slot, dpi = levels[i]
                row.show_level(i + 1, slot, dpi, ranges, slot == profile.default_dpi_index,
                               slot == profile.shift_dpi_index, slot == active, len(levels) > 1)
                row.show()
            else:
                row.hide()
        self.add_btn.setEnabled(len(levels) < 5)
        self.rate.set_value(profile.report_interval_ms)
        has_shift = any(isinstance(b, Special) and b.function == SPECIAL_CODES["dpi-shift"]
                        for b in profile.buttons)
        self.shift_hint.setText("" if has_shift else
                                self.tr("No button is set to DPI shift in this profile, so the sniper level "
                                        "isn't used. Set one under Buttons."))
        self.shift_hint.setVisible(not has_shift)
