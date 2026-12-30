"""The window's frame: the rail's buttons and marker, the top bar's chips and pills, their menus.

Painted rather than styled: these are the parts seen on every page, so they get exact sizes,
small capitals and the soft glow of a lit LED.
"""

import os
import re
from functools import cache
from pathlib import Path

from PySide6.QtCore import (QCoreApplication, QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, QSize,
                            Qt, Signal)
from PySide6.QtGui import (QColor, QFont, QFontMetrics, QGuiApplication, QIcon, QLinearGradient, QPainter, QPainterPath,
                           QPen, QPixmap, QPolygonF, QRadialGradient)
from PySide6.QtWidgets import QAbstractButton, QMenu, QWidget, QWidgetAction

from . import theme


def caps(size, weight=QFont.Weight.Bold, spacing=1.3):
    """Small capitals, as G HUB labels its parts."""
    f = theme.font(size, weight)
    f.setCapitalization(QFont.Capitalization.AllUppercase)
    f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    return f


def text_width(font, text):
    return QFontMetrics(font).horizontalAdvance(text)


def glow(painter, center, radius, color, strength=0.55):
    """A soft halo, as a lit LED throws on the plastic around it."""
    c = QColor(color)
    g = QRadialGradient(center, radius)
    c.setAlphaF(strength)
    g.setColorAt(0, c)
    c.setAlphaF(0)
    g.setColorAt(1, c)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(g)
    painter.drawEllipse(center, radius, radius)


def dot(painter, center, size, color, lit=True):
    if lit:
        glow(painter, center, size * 1.4, color, 0.5)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(color))
    painter.drawEllipse(center, size / 2, size / 2)


def pill(painter, rect, fill=theme.SURFACE, border=theme.BORDER):
    painter.setPen(QPen(QColor(border), 1))
    painter.setBrush(QColor(fill))
    r = QRectF(rect).adjusted(0.5, 0.5, -0.5, -0.5)
    painter.drawRoundedRect(r, r.height() / 2, r.height() / 2)


def paint_icon(painter, name, rect, color):
    painter.drawPixmap(rect.toRect(), theme.icon(name, color=color, active=color, size=round(rect.width()))
                       .pixmap(round(rect.width()), round(rect.height())))


def battery_color(percent, charging):
    """Green while there's plenty or it charges, amber from 40 %, red from 15 %."""
    if charging:
        return theme.OK
    return theme.DANGER if percent <= 15 else theme.AMBER if percent <= 40 else theme.OK


def battery_text(percent, charging):
    return (QCoreApplication.translate("Chrome", "Battery: {percent} %, charging") if charging else
            QCoreApplication.translate("Chrome", "Battery: {percent} %")).format(percent=percent)


def panel_is_dark():
    """Whether the desktop's panel is dark, and the tray in it. Plasma's can have a theme of its own (in
    Breeze Twilight the apps are light and the panel dark), and GNOME's top bar is always black."""
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "")
    if "GNOME" in desktop:
        return True
    if "KDE" in desktop:
        config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        for path in (config / "plasmarc", config / "kdedefaults" / "plasmarc"):
            try:
                theme_name = re.search(r"^\[Theme\]\n(?:(?!\[).*\n)*?name=(.+)$", path.read_text(errors="replace"), re.M)
            except OSError:
                continue
            if theme_name:
                name = theme_name[1].lower()
                if "dark" in name or "light" in name:
                    return "dark" in name
                break  # "default" follows the color scheme
    return QGuiApplication.styleHints().colorScheme() != Qt.ColorScheme.Light


@cache
def _logo():
    """The logo's mouse and wheel, from the SVG that is also the app's icon and on the website (512 x 512).
    Read here, as QtSvg can be missing."""
    svg = Path(theme.ASSETS, "logo.svg").read_text()
    points = re.findall(r"[ML](-?[\d.]+) (-?[\d.]+)", re.search(r'<path d="([^"]+)"', svg)[1])
    mouse = QPainterPath()
    mouse.addPolygon(QPolygonF([QPointF(float(x), float(y)) for x, y in points]))
    mouse.closeSubpath()
    rects = re.findall(r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"', svg)
    wheel = QRectF(*map(float, rects[-1]))  # the tile's outline comes first
    return mouse, wheel


def paint_logo(p, rect, tile=True, ink="#ffffff"):
    """The mouse whose shape makes an H, with its wheel lit: on the dark tile, or by itself, filling the height."""
    mouse, wheel = _logo()
    p.save()
    if tile:
        p.translate(rect.topLeft())
        p.scale(rect.width() / 512, rect.height() / 512)
        shade = QLinearGradient(0, 0, 0, 512)
        shade.setColorAt(0, QColor("#1c222d"))
        shade.setColorAt(1, QColor("#0a0d12"))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(shade)
        p.drawRoundedRect(QRectF(0, 0, 512, 512), 116, 116)
        line = 512 / rect.width()  # one pixel, at any size
        p.setPen(QPen(QColor(255, 255, 255, 26), line))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(line / 2, line / 2, 512 - line, 512 - line), 116, 116)
    else:
        box = mouse.boundingRect()
        p.translate(rect.center())
        p.scale(rect.height() / box.height(), rect.height() / box.height())
        p.translate(-box.center())
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(ink))
    p.drawPath(mouse)
    p.setBrush(QColor(theme.ACCENT))
    p.drawRoundedRect(wheel, wheel.width() / 2, wheel.width() / 2)
    p.restore()


def _drawn(sizes, draw):
    icon = QIcon()
    for size in sizes:
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        p = QPainter(pixmap)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        draw(p, size)
        p.end()
        icon.addPixmap(pixmap)
    return icon


def app_icon():
    return _drawn((16, 24, 32, 48, 64, 128, 256), lambda p, size: paint_logo(p, QRectF(0, 0, size, size)))


def tray_icon():
    """The logo without its tile, dark or light to be seen on the panel."""
    ink, margin = theme.TEXT if panel_is_dark() else "#232629", 2 / 22
    return _drawn(PANEL_SIZES, lambda p, size: paint_logo(
        p, QRectF(0, round(size * margin), size, size - 2 * round(size * margin)), tile=False, ink=ink))


PANEL_SIZES = (16, 22, 24, 28, 32, 33, 44, 48, 64, 66)  # a panel's icons at the usual screen scales


def battery_icon(percent, charging):
    """The top bar's battery as a tray icon: a cell filled to the level, with a bolt in it while it charges."""
    percent, dark = min(100, max(0, percent)), panel_is_dark()
    icon = QIcon()
    for size in PANEL_SIZES:
        icon.addPixmap(_battery_pixmap(size, percent, charging, dark))
    return icon


def _battery_pixmap(size, percent, charging, dark):
    """Drawn on a grid of 22, whose lines fall on whole pixels at 22, 44 and 66; 24 and 48 get a margin."""
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    scale = size // 22 if size % 24 == 0 else size / 22
    p.translate((size - 22 * scale) / 2, (size - 22 * scale) / 2)
    p.scale(scale, scale)
    ink, paper = (theme.TEXT, "#000000") if dark else ("#232629", "#ffffff")
    line = QColor(theme.DANGER if percent <= 15 and not charging else ink)
    rim = QColor(paper)  # can't be seen on the panel it's made for, and keeps the shape on any other
    rim.setAlphaF(0.35)
    level = QRectF(3, 7, max(2.0, 14 * percent / 100), 8)
    color = battery_color(percent, charging)
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(rim, 1))
    p.drawRoundedRect(QRectF(0.5, 4.5, 19, 13), 4, 4)
    if dark:
        glow(p, level.center(), 8, color, 0.35)
        p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(line, 1))
    p.drawRoundedRect(QRectF(1.5, 5.5, 17, 11), 3, 3)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(line)
    p.drawRoundedRect(QRectF(19.75, 9, 1.75, 4), 0.75, 0.75)
    p.setBrush(QColor(color))
    p.drawRoundedRect(level, 1.5, 1.5)
    if charging:
        bolt = QPolygonF([QPointF(*c) for c in ((12.2, 4.2), (6, 11.7), (9.4, 11.7), (7.8, 17.8), (14, 10.3), (10.6, 10.3))])
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Clear)  # a gap around it, whatever is behind
        p.setPen(QPen(Qt.GlobalColor.black, 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        p.drawPolygon(bolt)
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(ink))
        p.drawPolygon(bolt)
    p.end()
    return pixmap


class Flip:
    """Painting that mirrors in right-to-left languages (Arabic): rects, points and text sides."""

    def rtl(self):
        return self.layoutDirection() == Qt.LayoutDirection.RightToLeft

    def fr(self, x, y, w, h):
        return QRectF(self.width() - x - w, y, w, h) if self.rtl() else QRectF(x, y, w, h)

    def fp(self, x, y):
        return QPointF(self.width() - x, y) if self.rtl() else QPointF(x, y)

    def lead(self, v=Qt.AlignmentFlag.AlignVCenter):
        side = Qt.AlignmentFlag.AlignRight if self.rtl() else Qt.AlignmentFlag.AlignLeft
        return side | Qt.AlignmentFlag.AlignAbsolute | v

    def trail(self, v=Qt.AlignmentFlag.AlignVCenter):
        side = Qt.AlignmentFlag.AlignLeft if self.rtl() else Qt.AlignmentFlag.AlignRight
        return side | Qt.AlignmentFlag.AlignAbsolute | v


def _painter(widget):
    p = QPainter(widget)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
    return p


# ------------------------------------------------------------------------------ the rail

class Mark(QWidget):
    """The app's logo, on its tile."""

    def __init__(self, size=38, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)

    def paintEvent(self, _):
        paint_logo(_painter(self), QRectF(self.rect()))


class RailButton(QAbstractButton):
    """A page in the rail: its icon over its name in small capitals; the open one is lit."""

    def __init__(self, text, icon, parent=None):
        super().__init__(parent)
        self.setText(text)
        self.icon_name = icon
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(88, 62)
        self._hover = False
        self.compact = False
        self.badge = False  # a dot on the icon: something new on that page (an update, on About)

    def set_compact(self, compact):
        """A little shorter, where the window is too low for every page's button."""
        if compact != self.compact:
            self.compact = compact
            self.setFixedSize(88, 54 if compact else 62)

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()

    def paintEvent(self, _):
        p = _painter(self)
        up = 4 if self.compact else 0
        on, enabled = self.isChecked() and self.isEnabled(), self.isEnabled()
        if on:
            p.setPen(Qt.PenStyle.NoPen)
            c = QColor(theme.ACCENT)
            c.setAlphaF(0.10)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(self.rect()), 12, 12)
        color = theme.ACCENT if on else "#4a5161" if not enabled else theme.TEXT if self._hover else theme.MUTED
        paint_icon(p, self.icon_name, QRectF((self.width() - 22) / 2, 11 - up, 22, 22), color)
        if self.badge:
            dot(p, QPointF(self.width() / 2 + 11, 12 - up), 8, theme.ACCENT)
        f, text = self.label_font()
        p.setFont(f)
        p.setPen(QColor(theme.TEXT if on else "#5a6272" if not enabled else theme.TEXT if self._hover else theme.MUTED))
        p.drawText(QRectF(0, 38 - 1.25 * up, self.width(), 16), Qt.AlignmentFlag.AlignCenter, text)

    def label_font(self):
        """Tighter, then smaller, before a long name (or translation) is cut short."""
        text, room = self.text().replace("&&", "&"), self.width() - 4
        for size, spacing in ((10, 0.9), (10, 0.5), (10, 0.2), (9, 0.2), (8, 0)):
            f = caps(size, QFont.Weight.Bold, spacing)
            if text_width(f, text) <= room:
                return f, text
        return f, QFontMetrics(f).elidedText(text, Qt.TextElideMode.ElideRight, room)


class RailMarker(Flip, QWidget):
    """The lit bar on the rail's outer edge, beside the open page. It slides from page to page."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedSize(14, 40)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._anim = QPropertyAnimation(self, b"pos", self)
        self._anim.setDuration(220)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)

    def follow(self, button, animate=True):
        if button is None or not button.isVisible():
            self.hide()
            return
        x = self.parentWidget().width() - self.width() if self.rtl() else 0
        y = button.mapTo(self.parentWidget(), button.rect().center()).y() - self.height() // 2
        was_shown = self.isVisible()
        self.show()
        self.raise_()
        self._anim.stop()
        if animate and was_shown:
            self._anim.setStartValue(self.pos())
            self._anim.setEndValue(QPoint(x, y))
            self._anim.start()
        else:
            self.move(x, y)

    def paintEvent(self, _):
        p = _painter(self)
        glow(p, self.fp(1.5, self.height() / 2), 12, theme.ACCENT, 0.45)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.ACCENT))
        p.drawRoundedRect(self.fr(0, 7, 3, self.height() - 14), 1.5, 1.5)


# ------------------------------------------------------------------------------ the top bar

CONNECTIONS = {"cable": "cable", "receiver": "receiver", "powerplay": "powerplay", "wireless": "receiver"}


def connection_text(kind):
    return {"cable": QCoreApplication.translate("Chrome", "Cable"),
            "receiver": QCoreApplication.translate("Chrome", "LIGHTSPEED receiver"),
            "powerplay": QCoreApplication.translate("Chrome", "POWERPLAY"),
            "wireless": QCoreApplication.translate("Chrome", "Wireless")}.get(kind, "")


class _Hover:
    _hover = False

    def enterEvent(self, e):
        self._hover = True
        self.update()

    def leaveEvent(self, e):
        self._hover = False
        self.update()


class DeviceChip(_Hover, Flip, QAbstractButton):
    """The mouse, how it's connected and whether it's there. Opens the device menu."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.model, self.detail, self.kind, self.state = "G502 Hub", "", "cable", "none"
        self.setFixedHeight(48)

    def show_mouse(self, model, detail, kind, state):
        """state: "ok", "asleep" or "none" (no mouse)."""
        self.model, self.detail, self.kind, self.state = model, detail, kind, state
        self.updateGeometry()
        self.update()

    def _fonts(self):
        return theme.font(15, QFont.Weight.Bold), caps(11, QFont.Weight.Bold, 1.2)

    def sizeHint(self):
        name, sub = self._fonts()
        w = 10 + 32 + 12 + max(text_width(name, self.model) + 16, text_width(sub, self.detail)) + 12 + 16 + 12
        return QSize(min(w, 420), 48)

    def paintEvent(self, _):
        p = _painter(self)
        if self._hover and self.isEnabled():
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.SURFACE))
            p.drawRoundedRect(QRectF(self.rect()), 12, 12)
        on = self.state != "none"
        tile = self.fr(10, 8, 32, 32)
        c = QColor(theme.ACCENT if on else theme.FAINT)
        c.setAlphaF(0.12)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(tile, 9, 9)
        icon = CONNECTIONS.get(self.kind, "cable") if on else "unplugged"
        paint_icon(p, icon, tile.adjusted(8, 8, -8, -8), theme.ACCENT if self.state == "ok" else theme.MUTED)
        name_font, sub_font = self._fonts()
        room = self.width() - 54 - (30 if on and self.isEnabled() else 8)
        p.setFont(name_font)
        p.setPen(QColor(theme.TEXT))
        name = QFontMetrics(name_font).elidedText(self.model, Qt.TextElideMode.ElideRight, int(room - 16))
        p.drawText(self.fr(54, 6, room, 20), self.lead(), name)
        if self.state == "ok":
            dot(p, self.fp(54 + text_width(name_font, name) + 10, 16.5), 7, theme.OK)
        p.setFont(sub_font)
        p.setPen(QColor(theme.MUTED))
        sub = QFontMetrics(sub_font).elidedText(self.detail, Qt.TextElideMode.ElideRight, int(room))
        p.drawText(self.fr(54, 26, room, 16), self.lead(), sub)
        if on and self.isEnabled():
            paint_icon(p, "chevron", self.fr(self.width() - 26, 16, 16, 16), theme.MUTED)


class ProfilePill(_Hover, Flip, QAbstractButton):
    """The profile in use, in the middle of the top bar. Opens the profile menu."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(300, 44)
        self.color = theme.ACCENT

    def show_profile(self, text, color):
        self.setText(text)
        self.color = color or theme.ACCENT
        self.update()

    def paintEvent(self, _):
        p = _painter(self)
        pill(p, self.rect(), theme.SURFACE, theme.ACCENT if self._hover else theme.BORDER)
        dot(p, self.fp(22, self.height() / 2), 8, self.color)
        f = caps(13, QFont.Weight.Bold, 1.5)
        p.setFont(f)
        p.setPen(QColor(theme.TEXT))
        text = QFontMetrics(f).elidedText(self.text(), Qt.TextElideMode.ElideRight, self.width() - 36 - 40)
        p.drawText(self.fr(36, 0, self.width() - 76, self.height()), self.lead(), text)
        paint_icon(p, "chevron", self.fr(self.width() - 34, 13, 18, 18), theme.MUTED)


class Readout(Flip, QWidget):
    """What the mouse is doing: its DPI, large, and the DPI level as lit dots."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.dpi, self.level, self.total = 0, 0, 0
        self.setFixedHeight(40)

    def show_dpi(self, dpi, level, total):
        self.dpi, self.level, self.total = dpi, level, total
        self.setToolTip(QCoreApplication.translate("Chrome", "Current DPI on the mouse: level {level} of {total}")
                        .format(level=level, total=total))
        self.updateGeometry()
        self.update()

    def _parts(self):
        value, unit = theme.font(15, QFont.Weight.Bold), caps(11, QFont.Weight.Bold, 1.2)
        return value, unit, text_width(value, str(self.dpi)), text_width(unit, "DPI")

    def sizeHint(self):
        _, _, vw, uw = self._parts()
        return QSize(16 + vw + 5 + uw + 12 + 1 + 12 + self.total * 12 + 12, 40)

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, _):
        p = _painter(self)
        pill(p, self.rect())
        value, unit, vw, uw = self._parts()
        x = 16
        p.setFont(value)
        p.setPen(QColor(theme.TEXT))
        p.drawText(self.fr(x, 0, vw + 2, 40), self.lead(), str(self.dpi))
        x += vw + 5
        p.setFont(unit)
        p.setPen(QColor(theme.MUTED))
        p.drawText(self.fr(x, 1, uw + 4, 40), self.lead(), "DPI")
        x += uw + 12
        p.setPen(QPen(QColor(theme.BORDER), 1))
        p.drawLine(self.fp(x, 12), self.fp(x, 28))
        x += 13
        for n in range(1, self.total + 1):
            c = self.fp(x + 4, 20)
            if n == self.level:
                dot(p, c, 9, theme.ACCENT)
            else:
                dot(p, c, 7, "#5b6273" if n < self.level else "#353b4a", lit=False)
            x += 12


class BatteryPill(Flip, QWidget):
    """The battery: a cell that fills to the level, the percentage large, a bolt while it charges."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.percent, self.charging = 100, False
        self.setFixedHeight(40)

    def show_battery(self, percent, charging):
        self.percent, self.charging = percent, charging
        self.setToolTip(battery_text(percent, charging))
        self.updateGeometry()
        self.update()

    @property
    def low(self):
        return self.percent <= 15 and not self.charging

    def _text(self):
        return QCoreApplication.translate("Chrome", "{percent}%").format(percent=self.percent)

    def sizeHint(self):
        return QSize(13 + 30 + 9 + text_width(theme.font(15, QFont.Weight.Bold), self._text())
                     + (24 if self.charging else 0) + 14, 40)

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, _):
        p = _painter(self)
        pill(p, self.rect(), theme.SURFACE, "#6a2a33" if self.low else theme.BORDER)
        if self.low:
            fill = QColor(theme.DANGER)
            fill.setAlphaF(0.10)
            p.setBrush(fill)
            r = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
            p.drawRoundedRect(r, r.height() / 2, r.height() / 2)
        color = battery_color(self.percent, self.charging)
        outline = QColor(theme.DANGER if self.low else theme.TEXT)
        # the cell reads left to right whatever the language, like the battery icon it is
        body = self.fr(13, 12, 30, 16)
        p.setPen(QPen(outline, 1.5))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(QRectF(body.x(), 12, 27, 16).adjusted(0.75, 0.75, -0.75, -0.75), 4, 4)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(outline)
        p.drawRoundedRect(QRectF(body.x() + 27.5, 17, 2.5, 6), 1, 1)
        level = QRectF(body.x() + 3, 15, max(3.0, 21 * self.percent / 100), 10)
        glow(p, level.center(), 10, color, 0.35)
        p.setBrush(QColor(color))
        p.drawRoundedRect(level, 2, 2)
        f = theme.font(15, QFont.Weight.Bold)
        p.setFont(f)
        p.setPen(QColor("#ff8a8e" if self.low else theme.TEXT))
        tw = text_width(f, self._text())
        p.drawText(self.fr(52, 0, tw + 2, 40), self.lead(), self._text())
        if self.charging:
            paint_icon(p, "powerplay", self.fr(52 + tw + 6, 12, 16, 16), theme.OK)


class UpdatePill(_Hover, Flip, QAbstractButton):
    """In the top bar while a newer G502 Hub is out: says so, and opens About."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(40)

    def sizeHint(self):
        return QSize(14 + 16 + 7 + text_width(caps(11, QFont.Weight.Bold, 1.3), self.text()) + 16, 40)

    def minimumSizeHint(self):
        return self.sizeHint()

    def paintEvent(self, _):
        p = _painter(self)
        fill = QColor(theme.ACCENT)
        fill.setAlphaF(0.20 if self._hover else 0.14)
        pill(p, self.rect(), fill.name(QColor.NameFormat.HexArgb), theme.ACCENT)
        paint_icon(p, "history", self.fr(14, 12, 16, 16), theme.ACCENT)
        p.setFont(caps(11, QFont.Weight.Bold, 1.3))
        p.setPen(QColor(theme.TEXT))
        p.drawText(self.fr(37, 0, self.width() - 50, 40), self.lead(), self.text())


class HelpButton(_Hover, QAbstractButton):
    """The ? in the top bar. Opens the help menu."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(40, 40)

    def paintEvent(self, _):
        p = _painter(self)
        pill(p, self.rect(), theme.SURFACE, theme.ACCENT if self._hover else theme.BORDER)
        paint_icon(p, "help", QRectF(11, 11, 18, 18), theme.TEXT)


# ------------------------------------------------------------------------------ menus

class _Row(_Hover, Flip, QWidget):
    """A menu row with a dot or an icon, a title, a second line and a check or a hint."""

    clicked = Signal()

    def __init__(self, title, sub="", color=None, icon=None, checked=False, hint="", danger=False):
        super().__init__()
        self.title, self.sub, self.color, self.icon = title, sub, color, icon
        self.checked, self.hint, self.danger = checked, hint, danger
        self.setMouseTracking(True)
        self.setFixedHeight(50 if sub else 38)
        self.setMinimumWidth(240)

    def sizeHint(self):
        w = 44 + max(text_width(theme.font(14, QFont.Weight.DemiBold), self.title), text_width(theme.font(12), self.sub))
        return QSize(max(260, w + 70), self.height())

    def mouseReleaseEvent(self, e):
        if self.isEnabled() and e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()

    def paintEvent(self, _):
        p = _painter(self)
        if self._hover and self.isEnabled():
            c = QColor(theme.ACCENT)
            c.setAlphaF(0.10)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(c)
            p.drawRoundedRect(QRectF(self.rect()), 9, 9)
        mid = self.height() / 2
        enabled = self.isEnabled()
        if self.color:
            dot(p, self.fp(18, mid), 9, self.color, lit=enabled)
        elif self.icon:
            paint_icon(p, self.icon, self.fr(10, mid - 8, 16, 16),
                       theme.DANGER if self.danger else theme.ACCENT if self._hover else theme.MUTED)
        x, room = 36, self.width() - 36 - 40
        p.setFont(theme.font(14, QFont.Weight.DemiBold if self.checked else QFont.Weight.Medium))
        p.setPen(QColor(theme.DANGER if self.danger else theme.TEXT if enabled else theme.FAINT))
        if self.sub:
            p.drawText(self.fr(x, 7, room, 20), self.lead(), self.title)
            p.setFont(theme.font(12))
            p.setPen(QColor(theme.MUTED))
            p.drawText(self.fr(x, 26, room, 16), self.lead(), self.sub)
        else:
            p.drawText(self.fr(x, 0, room, self.height()), self.lead(), self.title)
        if self.checked:
            p.setPen(QPen(QColor(theme.ACCENT), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            r = self.width() - 26
            p.drawPolyline([self.fp(r, mid), self.fp(r + 4, mid + 4), self.fp(r + 11, mid - 4)])
        elif self.hint:
            p.setFont(theme.font(12, QFont.Weight.Medium))
            p.setPen(QColor(theme.FAINT))
            p.drawText(self.fr(12, 0, self.width() - 24, self.height()), self.trail(), self.hint)


class _Caption(Flip, QWidget):
    def __init__(self, text):
        super().__init__()
        self.text = text
        self.setFixedHeight(28)
        self.setMinimumWidth(200)

    def paintEvent(self, _):
        p = _painter(self)
        p.setFont(caps(10, QFont.Weight.Bold, 1.5))
        p.setPen(QColor(theme.FAINT))
        p.drawText(self.fr(10, 0, self.width() - 20, self.height()), self.lead(), self.text)


class Menu(QMenu):
    """A rounded popup with rich rows: dots, second lines, checks."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowFlags(self.windowFlags() | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)

    def caption(self, text):
        a = QWidgetAction(self)
        a.setDefaultWidget(_Caption(text))
        self.addAction(a)

    def row(self, title, callback=None, **kw):
        a = QWidgetAction(self)
        r = _Row(title, **kw)
        if callback is None:
            r.setEnabled(False)
        else:
            r.clicked.connect(lambda: (self.close(), callback()))
        a.setDefaultWidget(r)
        self.addAction(a)
        return r

    def widget(self, w):
        a = QWidgetAction(self)
        a.setDefaultWidget(w)
        self.addAction(a)
        return w


class DeviceCard(Flip, QWidget):
    """The top of the device menu: the mouse, its battery, firmware and memory."""

    def __init__(self, model, connection, battery, facts):
        super().__init__()
        self.model, self.connection, self.battery, self.facts = model, connection, battery, facts
        self.setFixedSize(328, 70 + (36 if battery else 0) + 24 * len(facts))

    def paintEvent(self, _):
        p = _painter(self)
        w = self.width()
        tile = self.fr(12, 12, 36, 36)
        c = QColor(theme.ACCENT)
        c.setAlphaF(0.12)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(tile, 10, 10)
        kind, text = self.connection
        paint_icon(p, CONNECTIONS.get(kind, "cable"), tile.adjusted(9, 9, -9, -9), theme.ACCENT)
        p.setFont(theme.font(15, QFont.Weight.Bold))
        p.setPen(QColor(theme.TEXT))
        p.drawText(self.fr(60, 12, w - 72, 20), self.lead(), self.model)
        p.setFont(theme.font(12))
        p.setPen(QColor(theme.MUTED))
        p.drawText(self.fr(60, 31, w - 72, 18), self.lead(), text)
        y = 62
        if self.battery:
            percent, charging = self.battery
            p.setFont(theme.font(12, QFont.Weight.Medium))
            p.drawText(self.fr(12, y, w - 24, 18), self.lead(), QCoreApplication.translate("Chrome", "Battery"))
            p.setPen(QColor(theme.TEXT))
            p.setFont(theme.font(12, QFont.Weight.DemiBold))
            state = (QCoreApplication.translate("Chrome", "{percent} %, charging") if charging
                     else QCoreApplication.translate("Chrome", "{percent} %")).format(percent=percent)
            p.drawText(self.fr(12, y, w - 24, 18), self.trail(), state)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.BORDER))
            p.drawRoundedRect(QRectF(12, y + 24, w - 24, 6), 3, 3)
            p.setBrush(QColor(battery_color(percent, charging)))
            p.drawRoundedRect(self.fr(12, y + 24, (w - 24) * percent / 100, 6), 3, 3)
            y += 36
        for label, value in self.facts:
            p.setFont(theme.font(12, QFont.Weight.Medium))
            p.setPen(QColor(theme.MUTED))
            p.drawText(self.fr(12, y, w - 24, 20), self.lead(), label)
            p.setFont(theme.font(12, QFont.Weight.DemiBold))
            p.setPen(QColor(theme.TEXT))
            p.drawText(self.fr(12, y, w - 24, 20), self.trail(), value)
            y += 24


# ------------------------------------------------------------------------------ the room light

def _pool(painter, center, radius, color, alpha):
    """A pool of light on the window: strongest in the middle, gone at its edge."""
    c = QColor(color)
    g = QRadialGradient(center, radius)
    c.setAlphaF(alpha)
    g.setColorAt(0, c)
    c.setAlphaF(alpha * 0.35)
    g.setColorAt(0.5, c)
    c.setAlphaF(0)
    g.setColorAt(1, c)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(g)
    painter.drawEllipse(center, radius, radius)


class Backdrop(QWidget):
    """The window behind everything: graphite, with the mouse's light spilling over it.

    "mouse": pools of the light's color around the stage, like the room a lit mouse sits in;
    "page": a soft wash for pages without the mouse. Drawn once per size and color.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Root")
        self.stage = None  # the widget the mouse is shown in
        self.scene, self.color, self.strength = "mouse", theme.ACCENT, 1.0
        self._cache = self._key = None

    def set_scene(self, scene, color=None, strength=1.0):
        color = color or theme.ACCENT
        if (scene, color, strength) != (self.scene, self.color, self.strength):
            only_the_light = scene == self.scene == "mouse"
            self.scene, self.color, self.strength = scene, color, strength
            # the mouse's light stays around the mouse: a new color repaints that part, not the pages
            self.update(self._stage_rect().toAlignedRect() if only_the_light else self.rect())

    def _stage_rect(self):
        if self.stage is None or not self.stage.isVisible():
            return QRectF(self.rect())
        return QRectF(self.stage.mapTo(self, QPoint(0, 0)), QSize(self.stage.width(), self.stage.height()))

    def _pixmap(self):
        s = self._stage_rect()
        dpr = self.devicePixelRatioF()
        key = (self.size(), dpr, self.scene, self.color, self.strength, s.toRect().getRect())
        if key != self._key:
            from PySide6.QtGui import QPixmap
            pix = QPixmap(max(1, round(self.width() * dpr)), max(1, round(self.height() * dpr)))
            pix.setDevicePixelRatio(dpr)
            pix.fill(QColor(theme.BG))
            p = QPainter(pix)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            g = self.strength
            if self.scene == "mouse":  # only the mouse's own light, around it
                p.save()
                p.setClipRect(s)
                _pool(p, QPointF(s.center().x(), s.top() + s.height() * 0.6), s.height() * 0.55, self.color, 0.26 * g)
                p.restore()
            else:  # a faint light from the top
                _pool(p, QPointF(self.width() * 0.55, -40), 460, theme.ACCENT, 0.12)
            # a thin lit edge along the top of the window
            from PySide6.QtGui import QLinearGradient
            edge = QLinearGradient(0, 0, self.width(), 0)
            c = QColor(theme.ACCENT)
            for at, alpha in ((0, 0.0), (0.5, 0.7), (1, 0.0)):
                c.setAlphaF(alpha)
                edge.setColorAt(at, c)
            p.fillRect(QRectF(0, 0, self.width(), 1), edge)
            p.end()
            self._cache, self._key = pix, key
        return self._cache

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.update()

    def paintEvent(self, e):
        QPainter(self).drawPixmap(0, 0, self._pixmap())


class Toast(QWidget):
    """A short note at the bottom of the window, with Undo when there's something to undo."""

    def __init__(self, parent):
        super().__init__(parent)
        from PySide6.QtCore import QTimer
        from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton
        self.setObjectName("Toast")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 0, 8, 0)
        row.setSpacing(12)
        self.icon = QLabel()
        self.icon.setPixmap(theme.icon("trash", color=theme.MUTED, size=16).pixmap(16, 16))
        row.addWidget(self.icon)
        self.label = QLabel()
        self.label.setTextFormat(Qt.TextFormat.PlainText)  # it names things people made and shared
        row.addWidget(self.label)
        self.undo = QPushButton(QCoreApplication.translate("Chrome", "Undo"))
        self.undo.setObjectName("UndoButton")
        self.undo.setCursor(Qt.CursorShape.PointingHandCursor)
        self.undo.clicked.connect(self._undo)
        row.addWidget(self.undo)
        self.setFixedHeight(44)
        self._action = None
        self._timer = QTimer(self, singleShot=True, interval=6000, timeout=self.hide)
        self.hide()

    def show_message(self, text, undo=None):
        self.label.setText(text)
        self._action = undo
        self.undo.setVisible(undo is not None)
        self.adjustSize()
        self.place()
        self.show()
        self.raise_()
        self._timer.start()

    def dismiss(self, undo):
        """Hide the message this undo came with, unless another one is shown by now."""
        if self._action is undo:
            self._action = None
            self.hide()

    def place(self):
        parent = self.parentWidget()
        self.adjustSize()
        self.move((parent.width() - self.width()) // 2, parent.height() - self.height() - 28)

    def _undo(self):
        action, self._action = self._action, None
        self.hide()
        if action is not None:
            action()
