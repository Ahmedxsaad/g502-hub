"""The guided tour: dims the window, spotlights one part at a time and says what it does.

Shown once, the first time a mouse is connected; the ? button in the top bar and Settings
replay it. The spotlighted part stays clickable, so you can try it while the tour explains it.
"""

from dataclasses import dataclass
from typing import Callable, Optional

from PySide6.QtCore import QEasingCurve, QEvent, QPoint, QPointF, QRect, QRectF, QSize, Qt, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QRegion
from PySide6.QtWidgets import (QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
                               QWidget)

from . import theme

CARD_WIDTH = 360
MARGIN = 16    # between the spotlight and the card, and from the window's edges
PADDING = 6    # around the spotlighted widget
RADIUS = 10


@dataclass
class Step:
    title: str
    body: str
    target: Optional[Callable[[], Optional[QWidget]]] = None  # None: a card in the middle, nothing lit
    before: Optional[Callable[[], None]] = None               # e.g. open the page the step talks about
    side: str = "auto"                                        # where the card goes: auto, below, left, right


class Dots(QWidget):
    """How far along the tour is: one dot per step."""

    def __init__(self):
        super().__init__()
        self.count, self.current = 0, 0
        self.setFixedHeight(8)

    def set(self, count, current):
        self.count, self.current = count, current
        self.setFixedWidth(max(0, count * 14 - 6))
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft  # progress runs the way you read
        for i in range(self.count):
            x = (self.count - 1 - i if rtl else i) * 14
            p.setBrush(QColor(theme.ACCENT if i == self.current else theme.BORDER))
            if i == self.current:
                p.drawRoundedRect(QRectF(x - 2, 0, 12, 8), 4, 4)
            else:
                p.drawEllipse(QRectF(x, 0, 8, 8))


class Tour(QWidget):
    """An overlay over the whole window. finished(True) at the end, finished(False) when skipped."""

    finished = Signal(bool)

    def __init__(self, window, steps):
        super().__init__(window)
        self.window_ = window
        self.steps = steps
        self.index = 0
        self.hole = QRectF()  # the lit area, in this widget's coordinates
        self.setObjectName("Tour")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._anim = QVariantAnimation(self, duration=240, easingCurve=QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._set_hole)

        self.card = QFrame(self)
        self.card.setObjectName("TourCard")
        self.card.setFixedWidth(CARD_WIDTH)
        shadow = QGraphicsDropShadowEffect(self.card, blurRadius=40, offset=QPointF(0, 10), color=QColor(0, 0, 0, 160))
        self.card.setGraphicsEffect(shadow)
        col = QVBoxLayout(self.card)
        col.setContentsMargins(22, 18, 22, 18)
        col.setSpacing(8)
        top = QHBoxLayout()
        self.counter = QLabel()
        self.counter.setObjectName("Heading")
        top.addWidget(self.counter)
        top.addStretch()
        self.dots = Dots()
        top.addWidget(self.dots, 0, Qt.AlignmentFlag.AlignVCenter)
        col.addLayout(top)
        self.title = QLabel()
        self.title.setObjectName("TourTitle")
        self.title.setWordWrap(True)
        col.addWidget(self.title)
        self.body = QLabel()
        self.body.setObjectName("TourBody")
        self.body.setWordWrap(True)
        col.addWidget(self.body)
        col.addSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.skip_btn = self._button(self.tr("Skip tour"), "Flat", self.skip)
        row.addWidget(self.skip_btn)
        row.addStretch()
        self.back_btn = self._button(self.tr("Back"), "", self.back)
        row.addWidget(self.back_btn)
        self.next_btn = self._button("", "Primary", self.next)
        row.addWidget(self.next_btn)
        col.addLayout(row)
        window.installEventFilter(self)

    def _button(self, text, name, slot):
        b = QPushButton(text)
        if name:
            b.setObjectName(name)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # keys go to the tour: Enter, arrows, Esc
        b.clicked.connect(slot)
        return b

    # ------------------------------------------------------------ steps

    def start(self, index=0):
        self.setGeometry(self.window_.rect())
        self.show()
        self.raise_()
        self.setFocus()
        self.hole = QRectF()
        self._go(index, animate=False)

    def next(self):
        if self.index + 1 < len(self.steps):
            self._go(self.index + 1)
        else:
            self._end(True)

    def back(self):
        if self.index > 0:
            self._go(self.index - 1)

    def skip(self):
        self._end(False)

    def cancel(self):
        """Close without counting it as seen (the mouse went away): it comes back next time."""
        self.finished.disconnect()
        self._end(False)

    def _end(self, completed):
        self._anim.stop()
        self.window_.removeEventFilter(self)
        self.hide()
        self.deleteLater()
        self.finished.emit(completed)

    def _go(self, index, animate=True):
        self.index = index
        step = self.steps[index]
        if step.before is not None:
            step.before()
        last, first = index == len(self.steps) - 1, index == 0
        self.counter.setText((self.tr("Quick tour") if first and step.target is None
                              else self.tr("Step {n} of {total}").format(n=index, total=len(self.steps) - 1)).upper())
        self.title.setText(step.title)
        self.body.setText(step.body)
        self.dots.set(len(self.steps), index)
        self.back_btn.setVisible(not first)
        self.skip_btn.setVisible(not last)
        self.next_btn.setText(self.tr("Done") if last else self.tr("Show me around") if first else self.tr("Next"))
        layout = self.card.layout()
        layout.activate()
        self.card.setFixedHeight(layout.totalHeightForWidth(CARD_WIDTH) if layout.hasHeightForWidth()
                                 else layout.totalSizeHint().height())
        self._place(animate)

    # ------------------------------------------------------------ geometry

    def _target_rect(self):
        step = self.steps[self.index]
        widget = step.target() if step.target is not None else None
        if widget is None or not widget.isVisible():
            return QRectF()
        top_left = widget.mapTo(self.window_, QPoint(0, 0))
        rect = QRectF(QRect(top_left, widget.size())).adjusted(-PADDING, -PADDING, PADDING, PADDING)
        return rect.intersected(QRectF(self.rect()).adjusted(2, 2, -2, -2))

    def _place(self, animate=True):
        target = self._target_rect()
        if animate and not self.hole.isEmpty() and not target.isEmpty():
            self._anim.stop()
            self._anim.setStartValue(self.hole)
            self._anim.setEndValue(target)
            self._anim.start()
        else:
            self._anim.stop()
            self._set_hole(target)
        self.card.move(self._card_position(target))
        self._update_mask()  # the card may sit inside the lit area: keep it shown

    def _card_position(self, target):
        size = self.card.size()
        area = QRectF(self.rect()).adjusted(MARGIN, MARGIN, -MARGIN, -MARGIN)
        if target.isEmpty():
            return QPoint(int(area.center().x() - size.width() / 2), int(area.center().y() - size.height() / 2))
        w, h = size.width(), size.height()

        def clamp_y(y):
            return min(max(y, area.top()), area.bottom() - h)

        def clamp_x(x):
            return min(max(x, area.left()), area.right() - w)
        spots = {
            "right": QPointF(target.right() + MARGIN, clamp_y(target.top())),
            "left": QPointF(target.left() - MARGIN - w, clamp_y(target.top())),
            "below": QPointF(clamp_x(target.center().x() - w / 2), target.bottom() + MARGIN),
            "above": QPointF(clamp_x(target.center().x() - w / 2), target.top() - MARGIN - h),
        }
        step = self.steps[self.index]
        order = ([step.side] if step.side in spots else []) + ["right", "left", "below", "above"]
        for side in order:
            spot = spots[side]
            if area.contains(QRectF(spot, QSize(w, h).toSizeF())):
                return spot.toPoint()
        # Nowhere beside it: inside the lit area, near its bottom
        return QPoint(int(clamp_x(target.center().x() - w / 2)), int(clamp_y(target.bottom() - h - MARGIN)))

    def _set_hole(self, rect):
        self.hole = QRectF(rect)
        self._update_mask()
        self.update()

    def _update_mask(self):
        if self.hole.isEmpty():
            self.clearMask()
            return
        # The lit area lets clicks through to the app, so you can try what the step shows; the card
        # stays part of the tour even when it sits inside the lit area (a page as wide as the window)
        lit = QPainterPath()
        lit.addRoundedRect(self.hole, RADIUS, RADIUS)
        self.setMask(QRegion(self.rect()) - QRegion(lit.toFillPolygon().toPolygon()) + QRegion(self.card.geometry()))

    # ------------------------------------------------------------ events

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        shade = QPainterPath()
        shade.addRect(QRectF(self.rect()))
        if not self.hole.isEmpty():
            lit = QPainterPath()
            lit.addRoundedRect(self.hole, RADIUS, RADIUS)
            shade = shade.subtracted(lit)
        p.fillPath(shade, QColor(4, 5, 7, 200))
        if not self.hole.isEmpty():
            p.setPen(QPen(QColor(theme.ACCENT), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(self.hole.adjusted(-1.5, -1.5, 1.5, 1.5), RADIUS + 1.5, RADIUS + 1.5)

    def mousePressEvent(self, e):
        e.accept()  # the dimmed part of the window doesn't react while the tour is open

    def keyPressEvent(self, e):
        key = e.key()
        forward, backward = Qt.Key.Key_Right, Qt.Key.Key_Left
        if self.layoutDirection() == Qt.LayoutDirection.RightToLeft:
            forward, backward = backward, forward
        if key == Qt.Key.Key_Escape and self.skip_btn.isVisible():
            self.skip()
        elif key in (forward, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_Space):
            self.next()
        elif key in (backward, Qt.Key.Key_Backspace):
            self.back()
        else:
            super().keyPressEvent(e)

    def eventFilter(self, obj, e):
        if obj is self.window_ and e.type() == QEvent.Type.Resize:
            self.setGeometry(self.window_.rect())
            self._place(animate=False)
        return False
