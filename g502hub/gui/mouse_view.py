"""An interactive top view of the mouse.

Buttons are hit-testable regions keyed by onboard slot (0-10); the HERO's two
LED zones are "zone0" (DPI lights) and "zone1" (logo) and show live effects.
The mouse is Logitech's product photo (see photo.py), downloaded on first start.
"""

import time
from math import cos, hypot, pi

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap, QRadialGradient, QTransform
from PySide6.QtWidgets import QToolTip, QWidget

from . import theme
from ..buttons import HERO_BUTTONS
from .photo import HERO_PHOTO, PHOTOS, PhotoFetcher, PhotoSkin, load_image

BADGES = {slot: b.badge for slot, b in enumerate(HERO_BUTTONS)}  # by the HERO's slot


def effect_color(effect, t):
    """The color an LedEffect shows at time t (seconds), or None when off."""
    if effect is None or effect.effect == 0x00:
        return None
    scale = effect.brightness / 100
    if effect.effect == 0x01:
        return QColor(*effect.color)
    if effect.effect == 0x0A:
        phase = (1 - cos(2 * pi * t * 1000 / max(effect.period_ms, 100))) / 2
        r, g, b = effect.color
        return QColor(int(r * phase * scale), int(g * phase * scale), int(b * phase * scale))
    if effect.effect == 0x03:
        hue = (t * 1000 / max(effect.period_ms, 100)) % 1.0
        return QColor.fromHsvF(hue, 1, scale)
    return None


class MouseView(QWidget):
    clicked = Signal(object)
    photoChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMouseTracking(True)
        self.setMinimumSize(300, 400)
        self.model = "G502 HERO"
        self.skin = PhotoSkin(load_image())
        self.elements = self.skin.elements
        self.fetcher = PhotoFetcher(self)
        self.fetcher.done.connect(self._fetched)  # set_layout fetches the photo once the mouse is known
        self.mode = "plain"  # "assign", "light" or "plain"
        self.selected = set()
        self.hovered = None
        self.tooltips = {}
        self.badges = dict(BADGES)
        self.leds = {0: None, 1: None}
        self.live = {}  # zone -> QColor streamed by a live effect, overriding self.leds
        self._t0 = time.monotonic()
        self._timer = QTimer(self, interval=33)
        self._timer.timeout.connect(self._update_lights)
        self._backdrop = self._backdrop_key = None  # halo + photo at the current size
        self._fonts = {}

    # ------------------------------------------------------------ API

    def set_mode(self, mode):
        self.mode = mode
        self.hovered = None
        self.update()

    def set_layout(self, positions, leds, photo="hero", model="G502 HERO"):
        """The mouse's picture, which spot each button slot has (device.Model.positions), and
        whether it has lights."""
        self.model = model
        photo = PHOTOS.get(photo, HERO_PHOTO)
        if photo is not self.skin.photo:
            self.skin = PhotoSkin(load_image(photo), photo)
            self.photoChanged.emit()
        if not self.skin.ready and not self.fetcher.busy:
            self.fetch_photo()
        self.skin.set_layout(positions, leds)
        self.elements = self.skin.elements
        self.badges = {slot: BADGES[pos] for slot, pos in enumerate(positions) if pos in BADGES}
        self.update()

    def set_selected(self, keys):
        self.selected = set(keys)
        self.update()

    def set_leds(self, effects):
        """effects: {zone: LedEffect}"""
        self.leds.update(effects)
        self._sync_animation()
        self.update()

    def _sync_animation(self):
        animated = self.isVisible() and any(
            z not in self.live and e is not None and e.effect in (0x03, 0x0A)
            for z, e in self.leds.items())
        if animated and not self._timer.isActive():
            self._timer.start()
        elif not animated:
            self._timer.stop()

    def fetch_photo(self):
        """Download Logitech's photo (first start, or to replace a damaged copy)."""
        self.skin.message = self.tr("Getting the picture of your {model} from logitechg.com…").format(
            model=self.model)
        self.update()
        self.fetcher.start(self.skin.photo)

    def _fetched(self, error):
        image = None if error else load_image(self.skin.photo)
        if image is None:
            err_msg = error or self.tr("damaged file")
            self.skin.message = (self.tr("Couldn't download the picture of the mouse ({error}). ").format(error=err_msg) +
                                 self.tr("Click here to try again."))
        else:
            self.skin.set_image(image)
        self.update()
        self.photoChanged.emit()

    def set_live(self, colors):
        """colors: {zone: QColor} from a live effect; {} to show the saved effects again."""
        self.live = dict(colors)
        self._sync_animation()
        self._update_lights()

    def _update_lights(self):
        """Repaint just the lit zones: an animation or a live effect changes nothing else."""
        transform = self._transform()
        for bounds in self.skin.light_bounds():
            self.update(transform.mapRect(bounds).toAlignedRect().adjusted(-2, -2, 2, 2))

    # ------------------------------------------------------------ geometry

    def _transform(self):
        canvas = self.skin.canvas
        scale = min(self.width() / canvas.width(), self.height() / canvas.height()) * 0.96
        dx = (self.width() - canvas.width() * scale) / 2 - canvas.left() * scale
        dy = (self.height() - canvas.height() * scale) / 2 - canvas.top() * scale
        return QTransform().translate(dx, dy).scale(scale, scale)

    def _hit(self, pos):
        inverse, _ = self._transform().inverted()
        p = inverse.map(QPointF(pos))
        for el in self.elements:
            if not self._interactive(el):
                continue
            on_badge = self.mode == "assign" and \
                hypot(p.x() - el.badge_at.x(), p.y() - el.badge_at.y()) <= self.skin.badge_radius
            if on_badge or el.path.contains(p):
                return el.key
        return None

    def _interactive(self, el):
        return (self.mode == "assign" and el.kind == "button") or \
               (self.mode == "light" and el.kind == "led")

    # ------------------------------------------------------------ events

    def showEvent(self, event):
        super().showEvent(event)
        self._sync_animation()

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def mouseMoveEvent(self, e):
        key = self._hit(e.position())
        if key != self.hovered:
            self.hovered = key
            self.setCursor(Qt.CursorShape.PointingHandCursor if key is not None else Qt.CursorShape.ArrowCursor)
            self.update()
        if key is not None and key in self.tooltips:
            QToolTip.showText(e.globalPosition().toPoint(), self.tooltips[key], self)
        else:
            QToolTip.hideText()

    def leaveEvent(self, _):
        self.hovered = None
        self.update()

    def mousePressEvent(self, e):
        if not self.skin.ready and not self.fetcher.busy:
            self.fetch_photo()
        key = self._hit(e.position())
        if key is not None:
            self.clicked.emit(key)

    # ------------------------------------------------------------ painting

    def _backdrop_pixmap(self):
        """The halo and the photo, drawn once per size: scaling the photo every frame of an
        LED animation was most of the app's idle CPU."""
        dpr = self.devicePixelRatioF()
        skin = self.skin
        key = (self.width(), self.height(), dpr, skin, skin.base.cacheKey() if skin.ready else skin.message)
        if key != self._backdrop_key:
            pix = QPixmap(max(1, round(self.width() * dpr)), max(1, round(self.height() * dpr)))
            pix.setDevicePixelRatio(dpr)
            pix.fill(Qt.GlobalColor.transparent)
            p = QPainter(pix)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.setTransform(self._transform())
            center, radius = skin.halo
            halo = QRadialGradient(center, radius)
            halo.setColorAt(0, QColor(24, 46, 64, 130))
            halo.setColorAt(0.6, QColor(14, 22, 30, 60))
            halo.setColorAt(1, QColor(0, 0, 0, 0))
            p.fillRect(skin.canvas, halo)
            skin.paint_base(p)
            p.end()
            self._backdrop, self._backdrop_key = pix, key
        return self._backdrop

    def paintEvent(self, event):
        p = QPainter(self)
        p.drawPixmap(0, 0, self._backdrop_pixmap())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        transform = self._transform()
        p.setTransform(transform)
        t = time.monotonic() - self._t0
        colors = {z: self.live[z] if z in self.live else effect_color(e, t) for z, e in self.leds.items()}

        self.skin.paint_overlays(p, colors, self)

        dirty = event.region()
        if self.mode == "assign":
            r = self.skin.badge_radius + 2
            for el in self.elements:
                if el.kind != "button":
                    continue
                area = QRectF(el.badge_at.x() - r, el.badge_at.y() - r, 2 * r, 2 * r)
                if el.anchor is not None:
                    area = area.united(QRectF(el.anchor, el.anchor).adjusted(-r, -r, r, r))
                if dirty.intersects(transform.mapRect(area).toAlignedRect()):  # skip text outside the repaint
                    self._paint_badge(p, el)
        if self.mode == "light":
            for text, anchor, end, key in self.skin.callouts:
                self._paint_callout(p, text, anchor, end, key)

    def _font(self, size, weight):
        f = self._fonts.get((size, weight))
        if f is None:
            f = self._fonts[size, weight] = QFont(theme.FONT_FAMILY)
            f.setPixelSize(size)
            f.setWeight(weight)
        return f

    def _state_colors(self, el):
        if el.key in self.selected and self._interactive(el):
            return QColor("#163246"), QPen(QColor(theme.ACCENT), 2)
        if el.key == self.hovered:
            return QColor("#26323f"), QPen(QColor("#4a6378"), 1.4)
        return None, None

    def _paint_badge(self, p, el):
        selected = el.key in self.selected
        hovered = el.key == self.hovered
        s = self.skin
        if el.anchor is not None:  # leader line from an off-body badge to its button
            p.setPen(QPen(QColor(theme.ACCENT if selected else "#5c6470"), 1.2 * s.pen_scale * 0.6))
            p.drawLine(el.badge_at, el.anchor)
            p.setBrush(QColor(theme.ACCENT if selected else "#8b9099"))
            p.drawEllipse(el.anchor, 2.2 * s.pen_scale * 0.7, 2.2 * s.pen_scale * 0.7)
        p.setPen(QPen(QColor(theme.ACCENT if selected else "#6b7380"), 1.2 * s.pen_scale * 0.6))
        p.setBrush(QColor(theme.ACCENT) if selected else QColor("#2d3a47") if hovered else QColor(20, 23, 27, 225))
        p.drawEllipse(el.badge_at, s.badge_radius, s.badge_radius)
        p.setFont(self._font(s.badge_font[0] if len(self.badges[el.key]) > 1 else s.badge_font[1], QFont.Weight.Bold))
        p.setPen(QColor("#001018" if selected else theme.TEXT))
        r = s.badge_radius + 1
        p.drawText(QRectF(el.badge_at.x() - r, el.badge_at.y() - r, 2 * r, 2 * r),
                   Qt.AlignmentFlag.AlignCenter, self.badges[el.key])

    def _paint_callout(self, p, text, anchor, end, key):
        """A leader line from an LED zone out to `end`, labelled above its outer end."""
        s = self.skin.pen_scale
        color = QColor(theme.ACCENT if key in self.selected else theme.MUTED)
        p.setPen(QPen(color, 1 * s * 0.7))
        p.drawLine(anchor, end)
        p.setBrush(color)
        p.drawEllipse(anchor, 2 * s, 2 * s)
        f = QFont(theme.FONT_FAMILY)
        f.setPixelSize(round(10 * s))
        f.setWeight(QFont.Weight.DemiBold)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.2 * s)
        p.setFont(f)
        rect = QRectF(min(anchor.x(), end.x()), end.y() - 18 * s, abs(end.x() - anchor.x()), 14 * s)
        outward = Qt.AlignmentFlag.AlignRight if end.x() > anchor.x() else Qt.AlignmentFlag.AlignLeft
        p.drawText(rect, outward | Qt.AlignmentFlag.AlignVCenter, text)
