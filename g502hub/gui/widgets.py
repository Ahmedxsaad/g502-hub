"""Small reusable widgets: segmented tabs, color picker, slider rows, key capture."""

import html
from functools import lru_cache
from math import atan2, cos, hypot, pi, sin

import numpy as np
from PySide6.QtCore import QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QConicalGradient, QFont, QFontMetrics, QImage, QLinearGradient, QPainter, QPen
from PySide6.QtGui import Qt as GuiQt
from PySide6.QtWidgets import (QAbstractButton, QButtonGroup, QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QSizePolicy, QSlider, QSpinBox, QStyle,
                               QStyleOptionButton, QStylePainter, QVBoxLayout, QWidget)

from .. import keys, settings
from . import theme


def plain(text):
    """For a tooltip or a message box, which would read HTML in it: a name from a shared file, say,
    shows as it's written."""
    return f"<p>{html.escape(text)}</p>" if GuiQt.mightBeRichText(text) else text


def heading(text):
    label = QLabel(text.upper())
    label.setObjectName("Heading")
    label.setWordWrap(True)  # a long translation wraps rather than widening its panel
    return label


def muted(text, name="Muted"):
    label = QLabel(text)
    label.setObjectName(name)
    label.setWordWrap(True)
    return label


def clear_layout(layout):
    """Take the widgets out of a layout and delete them, to fill it again. Not with takeAt(): that hands
    over the layout's own item for each, which from Python nobody deletes."""
    for i in reversed(range(layout.count())):
        widget = layout.itemAt(i).widget()
        if widget is not None:  # a stretch stays
            layout.removeWidget(widget)
            widget.deleteLater()


class Card(QFrame):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(14, 12, 14, 12)
        self.body.setSpacing(8)


class LedSwatch(QWidget):
    """A small dot showing an LedEffect: its color, a rainbow for color cycle, a ring when off."""

    def __init__(self, size=14, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.effect = None

    def set_effect(self, effect):
        self.effect = effect
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        e = self.effect
        if e is None or e.effect == 0x00:
            p.setPen(QPen(QColor(theme.FAINT), 1.2))
            p.setBrush(Qt.BrushStyle.NoBrush)
        elif e.effect == 0x03:
            g = QConicalGradient(r.center(), 90)
            for i in range(7):
                g.setColorAt(i / 6, QColor.fromHsvF((i / 6) % 1.0, 0.85, 1))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(g)
        else:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(*e.color))
        p.drawEllipse(r)


class Switcher(QWidget):
    """Shows one of its pages at a time and takes that page's size (unlike QStackedWidget)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._col = QVBoxLayout(self)
        self._col.setContentsMargins(0, 0, 0, 0)
        self.pages = []
        self._current = 0

    def addWidget(self, page):
        self.pages.append(page)
        self._col.addWidget(page)
        page.setVisible(len(self.pages) - 1 == self._current)

    def setCurrentIndex(self, i):
        self._current = i
        for n, page in enumerate(self.pages):
            page.setVisible(n == i)

    def currentIndex(self):
        return self._current


class CheckBox(QCheckBox):
    """A check box whose label wraps onto more lines. QCheckBox's never does, so a long
    translation made the whole side panel wider than the window gives it."""

    GAP = 8  # between the box and the text, as the stylesheet's QCheckBox spacing

    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self._label = QLabel(text, self)
        self._label.setWordWrap(True)
        self._label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)  # clicks reach the box
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def text(self):
        return self._label.text()

    def setText(self, text):
        self._label.setText(text)
        self.updateGeometry()

    def _indent(self):
        return self.style().pixelMetric(QStyle.PixelMetric.PM_IndicatorWidth, None, self) + self.GAP

    def _box(self):
        return max(self.style().pixelMetric(QStyle.PixelMetric.PM_IndicatorHeight, None, self),
                   self._label.fontMetrics().height())

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return max(self._box(), self._label.heightForWidth(max(1, width - self._indent())))

    def sizeHint(self):
        hint = self._label.sizeHint()
        return QSize(self._indent() + hint.width(), max(self._box(), hint.height()))

    def minimumSizeHint(self):
        return QSize(self._indent() + 80, self._box())

    def hitButton(self, pos):
        return self.rect().contains(pos)  # the text toggles it too

    def resizeEvent(self, e):
        super().resizeEvent(e)
        indent = self._indent()
        rect = QRect(indent, 0, self.width() - indent, self.heightForWidth(self.width()))
        self._label.setGeometry(QStyle.visualRect(self.layoutDirection(), self.rect(), rect))

    def paintEvent(self, _):
        p = QStylePainter(self)
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        opt.text = ""
        opt.rect = QRect(0, 0, self.width(), self._box())  # the box beside the first line
        p.drawControl(QStyle.ControlElement.CE_CheckBox, opt)


class Segmented(QWidget):
    """A row of exclusive tab-like buttons over a hairline."""

    changed = Signal(int)

    def __init__(self, labels, parent=None):
        super().__init__(parent)
        self.setObjectName("Tabs")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        self.group = QButtonGroup(self)
        self.group.setExclusive(True)
        for i, text in enumerate(labels):
            b = QPushButton(text.upper())
            b.setObjectName("Segment")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.group.addButton(b, i)
            row.addWidget(b)
        row.addStretch()
        self.group.button(0).setChecked(True)
        self.group.idClicked.connect(self.changed)

    def index(self):
        return self.group.checkedId()

    def set_index(self, i):
        self.group.button(i).setChecked(True)


class ElideButton(QPushButton):
    """A button that gives up width before its panel does: a label too long for it (a long
    translation) ends in "…", with the whole text in its tooltip."""

    MIN_WIDTH = 56

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self._full = text
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def text(self):
        return self._full

    def setText(self, text):
        self._full = text
        super().setText(text)
        self.updateGeometry()
        self._elide()

    def sizeHint(self):
        super().setText(self._full)  # measured with the whole label
        hint = super().sizeHint()
        self._elide()
        return hint

    def minimumSizeHint(self):
        return QSize(self.MIN_WIDTH, super().minimumSizeHint().height())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._elide()

    def _elide(self):
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        # The room the style leaves for the label (the stylesheet's padding and border taken off)
        room = self.style().subElementRect(QStyle.SubElement.SE_PushButtonContents, opt, self).width()
        shown = self.fontMetrics().elidedText(self._full, Qt.TextElideMode.ElideRight, max(room, 10))
        if shown != super().text():
            super().setText(shown)
        self.setToolTip(self._full if shown != self._full else "")


class ChoiceList(QWidget):
    """Exclusive list of large buttons (effect types, actions...)."""

    changed = Signal(object)

    def __init__(self, choices, columns=1, parent=None, kind="Choice"):
        super().__init__(parent)
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(6)
        self.group = QButtonGroup(self)
        self.values = []
        for i, (value, label) in enumerate(choices):
            b = ElideButton(label)
            b.setObjectName(kind)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.group.addButton(b, i)
            self.values.append(value)
            grid.addWidget(b, i // columns, i % columns)
        for c in range(columns):
            grid.setColumnStretch(c, 1)  # equal columns, whatever the labels' lengths
        self.group.idClicked.connect(lambda i: self.changed.emit(self.values[i]))

    def value(self):
        return self.values[self.group.checkedId()] if self.group.checkedButton() else None

    def set_value(self, value):
        if value in self.values:
            self.group.button(self.values.index(value)).setChecked(True)
        else:
            checked = self.group.checkedButton()
            if checked:
                self.group.setExclusive(False)
                checked.setChecked(False)
                self.group.setExclusive(True)


class SliderRow(QWidget):
    """Label, value text and a slider. `moved` fires while dragging, `committed` on release."""

    moved = Signal(int)
    committed = Signal(int)

    def __init__(self, label, lo, hi, fmt="{}", step=1, parent=None):
        super().__init__(parent)
        self.fmt = fmt if callable(fmt) else fmt.format  # "{} %" or a function of the value
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(12)
        top = QHBoxLayout()
        top.addWidget(heading(label))
        top.addStretch()
        self.value_label = QLabel()
        self.value_label.setObjectName("SliderValue")
        top.addWidget(self.value_label)
        col.addLayout(top)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(lo, hi)
        self.slider.setSingleStep(step)
        self.slider.setPageStep(step * 10)
        col.addWidget(self.slider)
        self.slider.valueChanged.connect(self._changed)
        self.slider.sliderReleased.connect(lambda: self.committed.emit(self.slider.value()))

    def _changed(self, v):
        self.value_label.setText(self.fmt(v))
        self.moved.emit(v)
        if not self.slider.isSliderDown():
            self.committed.emit(v)  # keyboard or click on the groove

    def set_value(self, v):
        self.slider.blockSignals(True)
        self.slider.setValue(v)
        self.slider.blockSignals(False)
        self.value_label.setText(self.fmt(v))


class _HueSatWheel(QWidget):
    """Hue around, saturation outwards, like G HUB's color wheel."""

    picked = Signal(float, float, bool)  # hue, saturation, final

    def __init__(self, size=220):
        super().__init__()
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.hue, self.sat, self.val = 0.0, 1.0, 1.0
        self._image = self._render(size)

    @staticmethod
    @lru_cache(maxsize=4)  # each color picker shows the same wheel: draw it once (QImage is shared, read-only)
    def _render(size, dpr=2):
        n = size * dpr
        y, x = np.mgrid[0:n, 0:n].astype(np.float32)
        c = (n - 1) / 2
        dx, dy = (x - c) / c, (c - y) / c
        r = np.hypot(dx, dy)
        hue6 = (np.arctan2(dy, dx) / (2 * np.pi) % 1.0) * 6
        # HSV -> RGB at full value: f(n) = 1 - S * clamp(min(k, 4 - k), 0, 1), k = (n + H/60) mod 6
        k = (np.array([5, 3, 1], np.float32) + hue6[..., None]) % 6
        rgb = 1 - np.clip(r, 0, 1)[..., None] * np.clip(np.minimum(k, 4 - k), 0, 1)
        alpha = np.clip((1 - r) * c + 0.5, 0, 1)[..., None]  # antialiased rim
        bgra = np.concatenate([rgb[..., ::-1] * alpha, alpha], -1)  # premultiplied, memory order
        data = (bgra * 255 + 0.5).astype(np.uint8).tobytes()
        image = QImage(data, n, n, n * 4, QImage.Format.Format_ARGB32_Premultiplied).copy()
        image.setDevicePixelRatio(dpr)
        return image

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.drawImage(0, 0, self._image)
        if self.val < 1:  # show the chosen brightness over the whole wheel
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, int((1 - self.val) * 255)))
            p.drawEllipse(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5))
        c = self.width() / 2
        a = self.hue * 2 * pi
        pos = QPointF(c + cos(a) * self.sat * (c - 1), c - sin(a) * self.sat * (c - 1))
        p.setPen(QPen(QColor(0, 0, 0, 120), 4))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawEllipse(pos, 9, 9)
        p.setPen(QPen(QColor("white"), 2.5))
        p.setBrush(QColor.fromHsvF(self.hue, self.sat, self.val))
        p.drawEllipse(pos, 9, 9)

    def _pick(self, pos, final):
        c = self.width() / 2
        dx, dy = (pos.x() - c) / c, (c - pos.y()) / c
        self.hue = (atan2(dy, dx) / (2 * pi)) % 1.0
        self.sat = min(hypot(dx, dy), 1.0)
        self.update()
        self.picked.emit(self.hue, self.sat, final)

    def mousePressEvent(self, e):
        self._pick(e.position(), False)

    def mouseMoveEvent(self, e):
        self._pick(e.position(), False)

    def mouseReleaseEvent(self, e):
        self._pick(e.position(), True)


class _ValueBar(QWidget):
    """Brightness of the chosen hue, black to full."""

    picked = Signal(float, bool)

    def __init__(self):
        super().__init__()
        self.hue, self.sat, self.val = 0.0, 1.0, 1.0
        self.setFixedHeight(18)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect()).adjusted(9, 4, -9, -4)
        g = QLinearGradient(r.topLeft(), r.topRight())
        g.setColorAt(0, QColor("black"))
        g.setColorAt(1, QColor.fromHsvF(self.hue, self.sat, 1))
        p.setPen(QPen(QColor(theme.BORDER), 1))
        p.setBrush(g)
        p.drawRoundedRect(r, 5, 5)
        x = r.left() + self.val * r.width()
        p.setPen(QPen(QColor("white"), 2))
        p.setBrush(QColor.fromHsvF(self.hue, self.sat, self.val))
        p.drawEllipse(QPointF(x, self.height() / 2), 7, 7)

    def _pick(self, pos, final):
        r = QRectF(self.rect()).adjusted(9, 4, -9, -4)
        self.val = min(max((pos.x() - r.left()) / max(r.width(), 1), 0), 1)
        self.update()
        self.picked.emit(self.val, final)

    def mousePressEvent(self, e):
        self._pick(e.position(), False)

    def mouseMoveEvent(self, e):
        self._pick(e.position(), False)

    def mouseReleaseEvent(self, e):
        self._pick(e.position(), True)


SWATCHES = ["#ff0000", "#ff6a00", "#ffd400", "#3ddc84", "#00ffd5", "#14b4ff",
            "#2f4bff", "#8000ff", "#ff2fd6", "#ffffff"]
MAX_SAVED = 10


class ColorPicker(QWidget):
    """Hue/saturation wheel, brightness bar, hex and RGB fields, presets and saved colors.

    `changed(QColor, final)` fires live while dragging (final=False) and once on release.
    """

    changed = Signal(QColor, bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(14)
        top = QHBoxLayout()
        top.setSpacing(16)
        self.wheel = _HueSatWheel(120)
        top.addWidget(self.wheel, 0, Qt.AlignmentFlag.AlignTop)
        values = QVBoxLayout()
        values.setSpacing(12)
        self.value = _ValueBar()
        values.addWidget(self.value)
        row = QHBoxLayout()
        row.setSpacing(10)
        self.preview = QLabel()
        self.preview.setFixedSize(28, 28)
        row.addWidget(self.preview)
        self.hex = QLineEdit()
        self.hex.setMaxLength(7)
        self.hex.setToolTip(self.tr("Hex color, e.g. #14b4ff"))
        self.hex.editingFinished.connect(self._hex_entered)
        row.addWidget(self.hex, 1)
        values.addLayout(row)
        rgb = QHBoxLayout()
        rgb.setSpacing(6)
        self.rgb = []
        for name in "RGB":
            spin = QSpinBox()
            spin.setRange(0, 255)
            spin.setPrefix(f"{name}  ")
            spin.setKeyboardTracking(False)
            spin.setMinimumWidth(56)
            spin.valueChanged.connect(self._rgb_entered)
            self.rgb.append(spin)
            rgb.addWidget(spin, 1)
        values.addLayout(rgb)
        values.addStretch()
        top.addLayout(values, 1)
        col.addLayout(top)

        swatches = QHBoxLayout()
        swatches.setSpacing(0)
        for i, color in enumerate(SWATCHES):
            if i:
                swatches.addStretch()
            swatches.addWidget(self._swatch(color))
        col.addLayout(swatches)
        mine = QHBoxLayout()
        mine.setSpacing(10)
        mine.addWidget(heading(self.tr("My colors")))
        self.saved_row = QHBoxLayout()
        self.saved_row.setSpacing(8)
        mine.addLayout(self.saved_row, 1)
        col.addLayout(mine)
        self.saved = [c for c in settings.load().get("colors", []) if QColor.isValidColorName(c)][:MAX_SAVED]
        self._show_saved()
        self.wheel.picked.connect(self._wheel_picked)
        self.value.picked.connect(self._value_picked)
        self.set_color(QColor(theme.ACCENT))

    def _swatch(self, color, removable=False):
        b = QPushButton()
        b.setFixedSize(24, 24)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setStyleSheet(f"QPushButton {{ background:{color}; border:2px solid {theme.BG}; border-radius:12px; padding:0; }}"
                        f"QPushButton:hover {{ border:2px solid {theme.TEXT}; }}")
        tip = color + ("  ·  " + self.tr("right-click to remove") if removable else "")
        b.setToolTip(tip)
        b.clicked.connect(lambda _=False: self.set_color(QColor(color), emit=True))
        if removable:
            b.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
            b.customContextMenuRequested.connect(lambda _: self._remove_saved(color))
        return b

    def _show_saved(self):
        while self.saved_row.count():
            item = self.saved_row.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for color in self.saved:
            self.saved_row.addWidget(self._swatch(color, removable=True))
        if len(self.saved) < MAX_SAVED:
            add = QPushButton("+")
            add.setFixedSize(24, 24)
            add.setCursor(Qt.CursorShape.PointingHandCursor)
            add.setToolTip(self.tr("Save the current color"))
            add.setStyleSheet(f"QPushButton {{ background: transparent; border:1px dashed {theme.FAINT}; "
                              f"border-radius:12px; padding:0; color:{theme.MUTED}; font-size:15px; }}"
                              f"QPushButton:hover {{ border-color:{theme.ACCENT}; color:{theme.TEXT}; }}")
            add.clicked.connect(self._save_color)
            self.saved_row.addWidget(add)
        self.saved_row.addStretch()

    def _save_color(self):
        color = self.color().name()
        if color not in self.saved:
            self.saved.append(color)
            settings.update(colors=self.saved)
            self._show_saved()

    def _remove_saved(self, color):
        self.saved.remove(color)
        settings.update(colors=self.saved)
        self._show_saved()

    def color(self):
        return QColor.fromHsvF(self.wheel.hue, self.wheel.sat, self.value.val)

    def set_color(self, color, emit=False):
        h, s, v, _ = color.getHsvF()
        hue = max(h, 0.0)  # -1 for greys
        for w in (self.wheel, self.value):
            w.hue, w.sat, w.val = hue, s, v
            w.update()
        self._show(color)
        if emit:
            self.changed.emit(color, True)

    def _wheel_picked(self, hue, sat, final):
        self.value.hue, self.value.sat = hue, sat
        self.value.update()
        self._emit(final)

    def _value_picked(self, val, final):
        self.wheel.val = val
        self.wheel.update()
        self._emit(final)

    def _emit(self, final):
        color = self.color()
        self._show(color)
        self.changed.emit(color, final)

    def _show(self, color):
        self.preview.setStyleSheet(f"background:{color.name()}; border:2px solid {theme.BG}; border-radius:14px;")
        if not self.hex.hasFocus():
            self.hex.setText(color.name())
        for spin, v in zip(self.rgb, (color.red(), color.green(), color.blue())):
            spin.blockSignals(True)
            spin.setValue(v)
            spin.blockSignals(False)

    def _hex_entered(self):
        color = QColor(self.hex.text().strip())
        if color.isValid() and color != self.color():
            self.set_color(color, emit=True)

    def _rgb_entered(self):
        self.set_color(QColor(*(s.value() for s in self.rgb)), emit=True)


class KeyCapture(ElideButton):
    """Click, then press a key combination. Emits (modifier bits, HID usage).

    Uses scan codes, so the result is the physical key whatever the layout.
    """

    captured = Signal(int, int)

    def __init__(self, parent=None):
        super().__init__(parent=parent)
        self.setObjectName("KeyCapture")
        self.setIcon(theme.icon("keyboard", color=theme.ACCENT, active=theme.ACCENT))
        self.setText(self.tr("Click, then press a key combination"))
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumHeight(44)
        self.toggled.connect(self._toggled)
        self._mods = 0
        self._held = set()

    def _toggled(self, on):
        self._mods, self._held = 0, set()
        self.setText(self.tr("Press keys now… (Esc to cancel)") if on else self.tr("Click, then press a key combination"))
        if on:
            self.setFocus()
            self.grabKeyboard()
        else:
            self.releaseKeyboard()

    def keyPressEvent(self, e):
        if not self.isChecked():
            return super().keyPressEvent(e)
        code = e.nativeScanCode() - 8
        if code == 1 and not self._mods:  # Esc alone cancels
            self.setChecked(False)
            return
        if code in keys.EVDEV_TO_MODIFIER:
            self._mods |= keys.EVDEV_TO_MODIFIER[code]
            self._held.add(code)
            return
        usage = keys.EVDEV_TO_HID.get(code)
        if usage:
            self.setChecked(False)
            self.captured.emit(self._mods, usage)

    def keyReleaseEvent(self, e):
        if not self.isChecked():
            return super().keyReleaseEvent(e)
        code = e.nativeScanCode() - 8
        self._held.discard(code)
        if code in keys.EVDEV_TO_MODIFIER and not self._held and self._mods:
            mods = self._mods  # modifier-only binding, e.g. a held Shift
            self.setChecked(False)
            self.captured.emit(mods, 0)


# ------------------------------------------------------------------------------ the redesign's parts

def page_heading(layout, title, lead=None):
    """A page's title (24 px) and the line that says what it's for, as one block."""
    block = QWidget()
    col = QVBoxLayout(block)
    col.setContentsMargins(0, 0, 0, 0)
    col.setSpacing(8)
    t = QLabel(title)
    t.setObjectName("Title")
    col.addWidget(t)
    if lead:
        label = QLabel(lead)
        label.setObjectName("Lead")
        label.setWordWrap(True)
        col.addWidget(label)
        block.lead = label
    layout.addWidget(block)
    return t


def section(text, right=None):
    """A section's small-capitals label, with an optional control at its right (a link)."""
    w = QWidget()
    row = QHBoxLayout(w)
    row.setContentsMargins(0, 0, 0, 0)
    row.addWidget(heading(text))
    row.addStretch()
    if right is not None:
        row.addWidget(right)
    return w


class SegmentBar(QFrame):
    """One boxed row of exclusive choices; the chosen one is lit (report rate, zones…).
    Same interface as ChoiceList: `changed(value)`, `value()`, `set_value(value)`."""

    changed = Signal(object)

    def __init__(self, choices, height=44, parent=None):
        super().__init__(parent)
        self.setObjectName("SegmentBar")
        self.setFixedHeight(height)
        row = QHBoxLayout(self)
        row.setContentsMargins(4, 4, 4, 4)
        row.setSpacing(4)
        self.group = QButtonGroup(self)
        self.values = []
        for i, (value, label) in enumerate(choices):
            b = ElideButton(label)
            b.setObjectName("SegmentCell")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFixedHeight(height - 8)
            b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            self.group.addButton(b, i)
            self.values.append(value)
            row.addWidget(b, 1)
        self.group.idClicked.connect(lambda i: self.changed.emit(self.values[i]))

    value = ChoiceList.value
    set_value = ChoiceList.set_value


class Tag(QLabel):
    """A small lit label in a row, with an icon before it: ⊘ SNIPER in red, ☆ DEFAULT in cyan."""

    def __init__(self, text, color, icon=None, text_color=None, parent=None):
        super().__init__(text.upper(), parent)
        self.color, self.text_color, self.icon_name = QColor(color), QColor(text_color or color), icon
        f = QFont(self.font())
        f.setPixelSize(10)
        f.setWeight(QFont.Weight.Bold)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.2)
        self.setFont(f)
        self.setFixedHeight(24)
        self.short = False

    def set_short(self, short):
        """Just the icon, with the words in the tooltip."""
        self.short = bool(short and self.icon_name)
        self.setToolTip(self.text().capitalize() if self.short else "")
        self.updateGeometry()
        self.update()

    def full_width(self):
        return self.fontMetrics().horizontalAdvance(self.text()) + 20 + (17 if self.icon_name else 0)

    def sizeHint(self):
        return QSize(32 if self.short else self.full_width(), 24)

    minimumSizeHint = sizeHint

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        bg = QColor(self.color)
        bg.setAlpha(36)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(QRectF(self.rect()), 12, 12)
        rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
        text_w = self.fontMetrics().horizontalAdvance(self.text())
        x = 10
        if self.icon_name:
            ix = self.width() - 10 - 12 if rtl else x
            p.drawPixmap(ix, 6, theme.icon(self.icon_name, color=self.text_color.name(),
                                           active=self.text_color.name(), size=12).pixmap(12, 12))
            x += 17
        if self.short:
            return
        tx = self.width() - x - text_w if rtl else x
        p.setPen(self.text_color)
        p.setFont(self.font())
        p.drawText(QRectF(tx, 0, text_w + 2, self.height()), Qt.AlignmentFlag.AlignVCenter, self.text())


class Hint(QFrame):
    """A note that something needs doing elsewhere, in amber."""

    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self.setObjectName("Hint")
        row = QHBoxLayout(self)
        row.setContentsMargins(12, 10, 12, 10)
        row.setSpacing(10)
        icon = QLabel("!")
        icon.setObjectName("HintIcon")
        icon.setFixedSize(16, 16)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(icon, 0, Qt.AlignmentFlag.AlignTop)
        self.label = QLabel(text)
        self.label.setObjectName("HintText")
        self.label.setWordWrap(True)
        row.addWidget(self.label, 1)

    def setText(self, text):
        self.label.setText(text)


class LinkButton(QPushButton):
    """A cyan text action, like "+ Add level"."""

    def __init__(self, text, parent=None):
        super().__init__(text, parent)
        self.setObjectName("Link")
        self.setCursor(Qt.CursorShape.PointingHandCursor)


class Switch(QAbstractButton):
    """An on/off switch, lit when on. Checkable like a check box."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(38, 22)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on, enabled = self.isChecked(), self.isEnabled()
        p.setOpacity(1 if enabled else 0.45)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.ACCENT if on else theme.BORDER))
        p.drawRoundedRect(QRectF(self.rect()), 11, 11)
        p.setBrush(QColor("#ffffff" if on else theme.MUTED))
        x = self.width() - 19 if on else 3
        if self.layoutDirection() == Qt.LayoutDirection.RightToLeft:
            x = self.width() - 16 - x
        p.drawEllipse(QRectF(x, 3, 16, 16))


class ActionRow(QAbstractButton):
    """One thing a button can do: its name, maybe its keys at the right, a check when chosen."""

    def __init__(self, text, hint="", parent=None):
        super().__init__(parent)
        self.setText(text)
        self.hint = hint
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(38)
        self._hover = False

    def sizeHint(self):
        return QSize(200, 38)

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
        on = self.isChecked()
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if on:
            c = QColor(theme.ACCENT)
            c.setAlphaF(0.10)
            p.setBrush(c)
            c.setAlphaF(0.35)
            p.setPen(QPen(c, 1))
            p.drawRoundedRect(r, 10, 10)
        elif self._hover:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.SURFACE))
            p.drawRoundedRect(r, 10, 10)
        f = theme.font(14, QFont.Weight.DemiBold if on else QFont.Weight.Normal)
        p.setFont(f)
        p.setPen(QColor(theme.TEXT))
        right = 40 if on else 12
        hint_w = 0
        if self.hint:
            hf = theme.font(12, QFont.Weight.Medium)
            hint_w = QFontMetrics(hf).horizontalAdvance(self.hint) + 12
        room = self.width() - 12 - right - hint_w
        text = QFontMetrics(f).elidedText(self.text(), Qt.TextElideMode.ElideRight, int(room))
        side = Qt.AlignmentFlag.AlignRight if rtl else Qt.AlignmentFlag.AlignLeft
        far = Qt.AlignmentFlag.AlignLeft if rtl else Qt.AlignmentFlag.AlignRight
        flags = Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignAbsolute
        p.drawText(QRectF(12, 0, self.width() - 24, self.height()), flags | side, text)
        if self.hint:
            p.setFont(theme.font(12, QFont.Weight.Medium))
            p.setPen(QColor(theme.FAINT))
            p.drawText(QRectF(12, 0, self.width() - 12 - right, self.height()), flags | far, self.hint)
        if on:
            p.setPen(QPen(QColor(theme.ACCENT), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            x = 14 if rtl else self.width() - 26
            mid = self.height() / 2
            p.drawPolyline([QPointF(x, mid), QPointF(x + 4, mid + 4), QPointF(x + 11, mid - 4)])


class ActionList(QWidget):
    """Exclusive rows of things a button can do. Same interface as ChoiceList; `hints` puts a
    short text (a key combination) at the right of each row."""

    changed = Signal(object)

    def __init__(self, choices, hints=None, parent=None):
        super().__init__(parent)
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        self.group = QButtonGroup(self)
        self.values = []
        for i, (value, label) in enumerate(choices):
            b = ActionRow(label, (hints or {}).get(i, ""))
            self.group.addButton(b, i)
            self.values.append(value)
            col.addWidget(b)
        self.group.idClicked.connect(lambda i: self.changed.emit(self.values[i]))

    value = ChoiceList.value
    set_value = ChoiceList.set_value

    def filter(self, text):
        """Show only the rows whose name or keys contain `text`; how many are left."""
        text = text.casefold().strip()
        shown = 0
        for b in self.group.buttons():
            match = not text or text in b.text().casefold() or text in getattr(b, "hint", "").casefold()
            b.setVisible(match)
            shown += match
        return shown


def key_chips(combo):
    """"Ctrl+Shift+T" as small key caps."""
    w = QWidget()
    row = QHBoxLayout(w)
    row.setContentsMargins(0, 0, 0, 0)
    row.setSpacing(4)
    for part in [k.strip() for k in combo.replace(" + ", "+").split("+") if k.strip()] or [combo]:
        k = QLabel(part)
        k.setObjectName("KeyCap")
        k.setFixedHeight(22)
        row.addWidget(k, 0, Qt.AlignmentFlag.AlignVCenter)
    row.addStretch()
    return w


class Tile(QAbstractButton):
    """A big choice with an icon: an effect ("column": icon over name) or a live effect
    ("row": icon tile, name and a second line)."""

    def __init__(self, text, icon, sub="", shape="column", parent=None):
        super().__init__(parent)
        self.setText(text)
        self.icon_name, self.sub, self.shape = icon, sub, shape
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(66 if shape == "column" else 74)
        self.setMinimumWidth(60)
        self.setToolTip(f"{text}\n{sub}" if sub else text)  # whole, where a long translation is cut
        self._hover = False

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def sizeHint(self):
        return QSize(90, self.height())

    def paintEvent(self, _):
        from .chrome import glow, paint_icon
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        on = self.isChecked()
        r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        if on:
            c = QColor(theme.ACCENT)
            c.setAlphaF(0.12)
            p.setBrush(c)
            p.setPen(QPen(QColor(theme.ACCENT), 1))
        else:
            p.setBrush(QColor(theme.SURFACE))
            p.setPen(QPen(QColor(theme.BORDER if self._hover else theme.LINE), 1))
        p.drawRoundedRect(r, 12, 12)
        rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
        if self.shape == "column":
            paint_icon(p, self.icon_name, QRectF((self.width() - 20) / 2, 14, 20, 20), theme.ACCENT if on else theme.MUTED)
            f = theme.font(12, QFont.Weight.DemiBold if on else QFont.Weight.Medium)
            p.setFont(f)
            p.setPen(QColor(theme.TEXT if on else theme.MUTED))
            text = QFontMetrics(f).elidedText(self.text(), Qt.TextElideMode.ElideRight, self.width() - 8)
            p.drawText(QRectF(4, 40, self.width() - 8, 16), Qt.AlignmentFlag.AlignCenter, text)
            return
        box = QRectF(self.width() - 12 - 36 if rtl else 12, (self.height() - 36) / 2, 36, 36)
        if on:
            glow(p, box.center(), 26, theme.ACCENT, 0.25)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.ACCENT if on else theme.RAISED))
        p.drawRoundedRect(box, 10, 10)
        paint_icon(p, self.icon_name, box.adjusted(9, 9, -9, -9), theme.INK if on else theme.MUTED)
        x0, room = 58, self.width() - 58 - 8
        side = (Qt.AlignmentFlag.AlignRight if rtl else Qt.AlignmentFlag.AlignLeft) | Qt.AlignmentFlag.AlignAbsolute
        tx = QRectF(10 if rtl else x0, 0, room, self.height())
        f = theme.font(13, QFont.Weight.DemiBold)
        p.setFont(f)
        p.setPen(QColor(theme.TEXT))
        p.drawText(QRectF(tx.x(), 17, room, 20), side | Qt.AlignmentFlag.AlignVCenter,
                   QFontMetrics(f).elidedText(self.text(), Qt.TextElideMode.ElideRight, int(room)))
        f2 = theme.font(11, QFont.Weight.DemiBold if on and self.property("live") else QFont.Weight.Normal)
        p.setFont(f2)
        p.setPen(QColor(theme.ACCENT if self.property("live") else theme.MUTED))
        p.drawText(QRectF(tx.x(), 38, room, 18), side | Qt.AlignmentFlag.AlignVCenter,
                   QFontMetrics(f2).elidedText(self.sub, Qt.TextElideMode.ElideRight, int(room)))


class TileList(QWidget):
    """Exclusive tiles in a grid; same interface as ChoiceList. items: (value, label, icon[, sub])."""

    changed = Signal(object)

    def __init__(self, items, columns, shape="column", parent=None):
        super().__init__(parent)
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(8)
        self.group = QButtonGroup(self)
        self.values = []
        for i, item in enumerate(items):
            value, label, icon = item[:3]
            t = Tile(label, icon, item[3] if len(item) > 3 else "", shape)
            self.group.addButton(t, i)
            self.values.append(value)
            grid.addWidget(t, i // columns, i % columns)
        for c in range(columns):
            grid.setColumnStretch(c, 1)
        self.group.idClicked.connect(lambda i: self.changed.emit(self.values[i]))

    value = ChoiceList.value
    set_value = ChoiceList.set_value


class InfoNote(Hint):
    """A note about something happening now, in the accent color."""

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setObjectName("InfoNote")


class Dropdown(QComboBox):
    """A dropdown with ChoiceList's interface (`changed(value)`, `value()`, `set_value()`) and
    choices that can be switched off one by one."""

    changed = Signal(object)

    def __init__(self, choices, parent=None):
        super().__init__(parent)
        self._choices, self.values = None, []
        self.set_choices(choices)
        self.activated.connect(lambda i: self.changed.emit(self.values[i]))

    def set_choices(self, choices):
        """Other choices; the chosen one stays if it's still among them."""
        choices = list(choices)
        if choices == self._choices:
            return  # it may be open right now
        chosen, self._choices = self.value(), choices
        self.clear()
        self.values = []
        for value, label in choices:
            self.addItem(label, value)
            self.values.append(value)
        self.set_value(chosen)

    def value(self):
        i = self.currentIndex()
        return self.values[i] if 0 <= i < len(self.values) else None

    def set_value(self, value):
        if value in self.values:
            self.setCurrentIndex(self.values.index(value))

    def set_choice_enabled(self, value, on):
        item = self.model().item(self.values.index(value))
        item.setEnabled(on)

    def set_choice_visible(self, value, on):
        self.view().setRowHidden(self.values.index(value), not on)

    def set_choice_text(self, value, text):
        self.setItemText(self.values.index(value), text)


class ElideLabel(QLabel):
    """A one-line label that ends in "…" when it's narrower than its text, which then shows whole
    in its tooltip (the top bar's status, where there's no room for a long one)."""

    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self._full = ""
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setText(text)

    def setText(self, text):
        self._full = text
        self.setToolTip("")
        self._elide()

    def text(self):
        return self._full

    def clear(self):
        self.setText("")

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self._full) + 4, super().sizeHint().height())

    def minimumSizeHint(self):
        return QSize(0, super().minimumSizeHint().height())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._elide()

    def _elide(self):
        shown = self.fontMetrics().elidedText(self._full, Qt.TextElideMode.ElideRight, max(self.width(), 0))
        QLabel.setText(self, shown)
        self.setToolTip(plain(self._full) if shown != self._full else "")
