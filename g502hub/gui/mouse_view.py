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

from . import labels, theme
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
        self.epochs = {}  # zone -> time.monotonic() when the mouse started that zone's effect
        self.notes = {}  # zone -> what a live effect makes that light follow, under its name
        self._t0 = time.monotonic()
        self._timer = QTimer(self, interval=50)  # 20 fps: a color cycle or breathing looks the same
        self._timer.timeout.connect(self._update_lights)
        self._photo = self._photo_key = None
        self._backdrop = self._backdrop_key = None  # floor, shadow and photo at the current size
        self._fonts = {}
        self.ambient = None  # the light the mouse sits in: the floor under it is lit with it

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

    def set_ambient(self, color):
        if color != self.ambient:
            self.ambient = color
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

    def set_epochs(self, epochs):
        """{zone: time.monotonic()} when the mouse (re)started each zone's effect: animate from there."""
        self.epochs = dict(epochs)
        self.update()

    def set_notes(self, notes):
        """notes: {zone: text} said under a light's name while a live effect shows on it."""
        if notes != self.notes:
            self.notes = dict(notes)
            self.update()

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

    def _photo_pixmap(self):
        """The photo scaled to the view, drawn once per size: scaling it every frame of an LED
        animation was most of the app's idle CPU, and every change of the room light's color."""
        dpr = self.devicePixelRatioF()
        skin = self.skin
        key = (self.width(), self.height(), dpr, skin, skin.base.cacheKey() if skin.ready else skin.message)
        if key != self._photo_key:
            pix = QPixmap(max(1, round(self.width() * dpr)), max(1, round(self.height() * dpr)))
            pix.setDevicePixelRatio(dpr)
            pix.fill(Qt.GlobalColor.transparent)
            p = QPainter(pix)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.setTransform(self._transform())
            skin.paint_base(p)
            p.end()
            self._photo, self._photo_key = pix, key
        return self._photo

    def _backdrop_pixmap(self):
        """The floor in the light's color under the photo: a new color only redraws the floor."""
        photo = self._photo_pixmap()
        key = (self._photo_key, self.ambient)
        if key != self._backdrop_key:
            pix = QPixmap(photo.size())
            pix.setDevicePixelRatio(photo.devicePixelRatio())
            pix.fill(Qt.GlobalColor.transparent)
            p = QPainter(pix)
            if self.skin.ready:
                p.setRenderHint(QPainter.RenderHint.Antialiasing)
                p.setTransform(self._transform())
                self._paint_floor(p)
                p.resetTransform()
            p.drawPixmap(0, 0, photo)
            p.end()
            self._backdrop, self._backdrop_key = pix, key
        return self._backdrop

    def _paint_floor(self, p):
        """What the mouse stands on: a pool of its light, and its shadow right under it."""
        w, h = self.skin.photo.size
        if self.ambient:
            c = QColor(self.ambient)
            floor = QRadialGradient(QPointF(0, 0), 1)
            c.setAlphaF(0.22)
            floor.setColorAt(0, c)
            c.setAlphaF(0)
            floor.setColorAt(1, c)
            p.save()
            p.translate(w / 2, h - 30)
            p.scale(w * 0.78, 80)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(floor)
            p.drawEllipse(QPointF(0, 0), 1, 1)
            p.restore()
        shadow = QRadialGradient(QPointF(0, 0), 1)
        shadow.setColorAt(0, QColor(0, 0, 0, 200))
        shadow.setColorAt(1, QColor(0, 0, 0, 0))
        p.save()
        p.translate(w / 2, h - 22)
        p.scale(w * 0.45, 32)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(shadow)
        p.drawEllipse(QPointF(0, 0), 1, 1)
        p.restore()

    def paintEvent(self, event):
        p = QPainter(self)
        p.drawPixmap(0, 0, self._backdrop_pixmap())
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        transform = self._transform()
        p.setTransform(transform)
        now = time.monotonic()
        colors = {z: self.live[z] if z in self.live else effect_color(e, now - self.epochs.get(z, self._t0))
                  for z, e in self.leds.items()}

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
        r = s.badge_radius
        if el.anchor is not None:  # leader line from an off-body badge to its button
            p.setPen(QPen(QColor(theme.ACCENT if selected else "#5c6470"), 1.2 * s.pen_scale * 0.6))
            p.drawLine(el.badge_at, el.anchor)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.ACCENT if selected else "#c8ccd4"))
            p.drawEllipse(el.anchor, 2.2 * s.pen_scale * 0.7, 2.2 * s.pen_scale * 0.7)
        label = self.badges[el.key]
        font = self._font(s.badge_font[0] if len(label) > 1 else s.badge_font[1], QFont.Weight.Bold)
        action = ""
        if selected and el.key in self.tooltips and "\n" in self.tooltips[el.key]:
            action = self.tooltips[el.key].split("\n", 1)[1].upper()
        if selected and action:
            # a lit pill: the button's badge and what it does
            af = QFont(font)
            af.setPixelSize(round(s.badge_font[0] * 0.95))
            af.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.2 * s.pen_scale * 0.6)
            from PySide6.QtGui import QFontMetricsF
            lw, aw = QFontMetricsF(font).horizontalAdvance(label), QFontMetricsF(af).horizontalAdvance(action)
            aw = min(aw, 420)
            width = lw + aw + r * 1.9
            out = el.anchor is not None and el.anchor.x() > el.badge_at.x()  # badged out to the left
            right = el.badge_at.x() + r
            rect = QRectF(right - width, el.badge_at.y() - r, width, 2 * r) if out else \
                QRectF(el.badge_at.x() - r, el.badge_at.y() - r, width, 2 * r)
            halo = QRadialGradient(rect.center(), rect.width() * 0.75)
            c = QColor(theme.ACCENT)
            c.setAlphaF(0.35)
            halo.setColorAt(0, c)
            c.setAlphaF(0)
            halo.setColorAt(1, c)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(halo)
            p.drawRoundedRect(rect.adjusted(-r, -r, r, r), 2 * r, 2 * r)
            p.setBrush(QColor(theme.ACCENT))
            p.drawRoundedRect(rect, r, r)
            p.setPen(QColor(theme.INK))
            p.setFont(font)
            p.drawText(QRectF(rect.left() + r * 0.7, rect.top(), lw + 4, rect.height()), Qt.AlignmentFlag.AlignVCenter, label)
            p.setFont(af)
            p.drawText(QRectF(rect.left() + r * 0.7 + lw + r * 0.5, rect.top(), aw + 4, rect.height()),
                       Qt.AlignmentFlag.AlignVCenter, QFontMetricsF(af).elidedText(action, Qt.TextElideMode.ElideRight, aw))
            return
        p.setPen(QPen(QColor(theme.ACCENT if selected else "#3a4152"), 1.2 * s.pen_scale * 0.6))
        p.setBrush(QColor(theme.ACCENT) if selected else QColor("#2d3a47") if hovered else QColor(20, 23, 32, 235))
        p.drawEllipse(el.badge_at, r, r)
        p.setFont(font)
        p.setPen(QColor(theme.INK if selected else theme.TEXT))
        p.drawText(QRectF(el.badge_at.x() - r - 1, el.badge_at.y() - r - 1, 2 * r + 2, 2 * r + 2),
                   Qt.AlignmentFlag.AlignCenter, label)

    def _paint_callout(self, p, text, anchor, end, key):
        """A lit line from an LED zone out to `end`; the zone's name above its outer end, in the
        light's color, and what the light does under the name."""
        s = self.skin.pen_scale
        zone = int(key[-1]) if key[-1].isdigit() else None
        effect = self.leds.get(zone)
        lit = self.live.get(zone) or effect_color(effect, 0.5) if effect is not None else None
        color = QColor(lit) if lit is not None and QColor(lit).value() > 40 else QColor(theme.ACCENT)
        if key not in self.selected:
            color = color.darker(130)
        # a glow along the line, then the line
        halo = QColor(color)
        halo.setAlphaF(0.25)
        p.setPen(QPen(halo, 4 * s, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawLine(anchor, end)
        p.setPen(QPen(color, 0.6 * s))
        p.drawLine(anchor, end)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawEllipse(anchor, 1.6 * s, 1.6 * s)
        outward = Qt.AlignmentFlag.AlignRight if end.x() > anchor.x() else Qt.AlignmentFlag.AlignLeft
        flags = outward | Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignBottom
        width = max(abs(end.x() - anchor.x()), 160 * s)
        left = end.x() - width if end.x() > anchor.x() else end.x()
        f = QFont(theme.FONT_FAMILY)
        f.setPixelSize(round(9 * s))
        f.setWeight(QFont.Weight.Bold)
        f.setCapitalization(QFont.Capitalization.AllUppercase)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.4 * s)
        p.setFont(f)
        p.setPen(color.lighter(125))
        if zone in self.live and self.notes.get(zone):
            note = self.notes[zone]  # what the live effect follows, not the saved effect under it
        else:
            note = labels.effect_label(effect.effect) if effect is not None else None
        name_bottom = end.y() - (14 * s if note else 5 * s)
        p.drawText(QRectF(left, name_bottom - 16 * s, width, 16 * s), flags, text)
        if note:
            f2 = QFont(theme.FONT_FAMILY)
            f2.setPixelSize(round(8 * s))
            f2.setWeight(QFont.Weight.Medium)
            p.setFont(f2)
            p.setPen(QColor(theme.MUTED))
            p.drawText(QRectF(left, end.y() - 13 * s, width, 10 * s), flags, note)
