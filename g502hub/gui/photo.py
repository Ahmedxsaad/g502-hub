"""Logitech's product photos of the mice, with button and LED positions on them.

The photos are Logitech's, so they aren't part of G502 Hub: each installation
downloads the one for its mouse once from logitechg.com and keeps it in
~/.local/share/g502-hub. Coordinates below are in the prepared photo's pixels.
"""

import os
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import numpy as np
from PySide6.QtCore import QT_TRANSLATE_NOOP, QCoreApplication, QObject, QPointF, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPen, QRadialGradient

from . import theme
from .shapes import Element, ellipse, polygon, rounded

DATA_DIR = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "g502-hub"
SOURCE = "https://resource.logitechg.com/f_png,q_auto/content/dam/gaming/en/"


@dataclass(frozen=True, eq=False)
class Photo:
    """One mouse's photo and what's where on it. Everything a new mouse's picture needs.

    `crop` is the mouse inside Logitech's 2500x2160 picture, scaled to `size`; the rest is in the
    prepared photo's pixels. `spots()` returns the hotspots keyed by the HERO's button slots (and
    "zone0"/"zone1" for lights). `leds` maps a lighting zone to (bounding box of its LEDs, glow
    centre, glow radius); a photo without them shows no lights. `callouts` label the zones.
    """
    file: str
    url: str
    crop: tuple
    size: tuple
    spots: Callable = None
    leds: dict = field(default_factory=dict)
    callouts: tuple = ()

    @property
    def path(self):
        return DATA_DIR / self.file


HERO_PHOTO = Photo(
    "g502-hero.png", SOURCE + "non-braid/hyjal-g502-hero/2025/g502-hero-mouse-top-angle-gallery-1.png",
    (730, 130, 1030, 1850), (618, 1110),  # with a short stub of cable
    spots=lambda: _hero_elements(),
    leds={0: (QRect(112, 529, 41, 116), QPointF(132, 586), 70),
          1: (QRect(202, 704, 98, 100), QPointF(251, 754), 120)},
    callouts=((QT_TRANSLATE_NOOP("PhotoSkin", "DPI LIGHTS"), QPointF(110, 586), QPointF(-170, 586), "zone0"),
              (QT_TRANSLATE_NOOP("PhotoSkin", "LOGO"), QPointF(308, 754), QPointF(780, 754), "zone1")))
X_PHOTO = Photo(
    "g502-x-lightspeed.png",
    SOURCE + "products/g502x-lightspeed/gallery/g502-x-lightspeed-mouse-top-angle-black-gallery-1.png",
    (725, 140, 1055, 1850), (633, 1110),
    spots=lambda: _x_elements())  # no lights
G203_PHOTO = Photo(
    "g203-lightsync.png",
    SOURCE + "products/refreshed-g203/2025-update/g203-mouse-top-angle-black-gallery-1.png",
    (760, 130, 980, 1760), (588, 1056),  # with a short stub of cable
    spots=lambda: _g203_elements())  # its lights use 0x8071, which the app doesn't speak
PHOTOS = {"hero": HERO_PHOTO, "x": X_PHOTO, "g203": G203_PHOTO}  # by device.Model.photo


def download(photo=HERO_PHOTO):
    """Fetch Logitech's photo, crop it to the mouse and save it to photo.path. Raises on failure."""
    import urllib.request
    req = urllib.request.Request(photo.url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = r.read()
    image = QImage.fromData(data)
    if image.isNull() or (image.width(), image.height()) != (2500, 2160):
        raise ValueError(f"unexpected image ({image.width()}x{image.height()}); Logitech may have changed it")
    image = image.convertToFormat(QImage.Format.Format_ARGB32).copy(QRect(*photo.crop))
    image = image.scaled(*photo.size, Qt.AspectRatioMode.IgnoreAspectRatio,
                         Qt.TransformationMode.SmoothTransformation)
    photo.path.parent.mkdir(parents=True, exist_ok=True)
    tmp = photo.path.with_suffix(".part.png")
    if not image.save(str(tmp)):
        raise OSError(f"couldn't write {photo.path}")
    tmp.replace(photo.path)
    return photo.path


def load_image(photo=HERO_PHOTO):
    """The downloaded photo, or None if it isn't there (or is damaged)."""
    image = QImage(str(photo.path))
    if image.isNull() or (image.width(), image.height()) != photo.size:
        return None
    return image


class PhotoFetcher(QObject):
    """Downloads the photo on a background thread; `done(error)` fires on the UI thread."""

    done = Signal(object)  # None on success, else the exception

    def __init__(self, parent=None):
        super().__init__(parent)
        self.busy = False

    def start(self, photo=HERO_PHOTO):
        if self.busy:
            return
        self.busy = True

        def run():
            try:
                download(photo)
                error = None
            except Exception as e:  # network, an unexpected image, disk
                error = e
            self.busy = False
            self.done.emit(error)
        threading.Thread(target=run, daemon=True).start()

def elements(positions=tuple(range(11)), leds=True, photo=HERO_PHOTO):
    """Hotspots on the photo; side buttons hidden from above get a badge out to the left.

    Buttons are keyed by slot: positions[slot] is the HERO slot whose spot it has. Without
    LEDs there are no light zones.
    """
    slot_at = {pos: slot for slot, pos in enumerate(positions)}
    out = []
    for el in photo.spots():
        if el.kind == "led":
            if leds:
                out.append(el)
        elif el.key in slot_at:
            el.key = slot_at[el.key]
            out.append(el)
    return out


def _hero_elements():
    return [
        # Smaller elements first: hit-testing takes the first match
        Element(10, ellipse(276, 322, 17), (276, 322)),
        Element(9, ellipse(432, 322, 17), (432, 322)),
        Element(2, rounded(318, 236, 68, 166, 22), (352, 318)),
        Element(8, rounded(336, 520, 54, 58, 8), (363, 548)),
        Element(7, polygon([(108, 258), (162, 246), (165, 330), (102, 338)]), (136, 294)),
        Element(6, polygon([(100, 342), (165, 334), (163, 402), (94, 396)]), (132, 368)),
        # Thumb side, seen edge-on from above: sniper tip, then forward (G5) and back (G4)
        Element(5, polygon([(82, 398), (95, 392), (101, 437), (86, 444)]), (-70, 400), anchor=(91, 418)),
        Element(4, polygon([(79, 446), (96, 436), (109, 600), (99, 613), (85, 603)]), (-70, 520), anchor=(93, 525)),
        Element(3, polygon([(100, 628), (114, 620), (140, 700), (151, 772), (141, 778), (124, 712)]),
                (-70, 690), anchor=(124, 695)),
        Element("zone0", rounded(110, 527, 45, 120, 12), (132, 586), "led"),
        Element("zone1", ellipse(251, 754, 56), (251, 754), "led"),
        Element(0, polygon([(168, 163), (298, 88), (300, 505), (232, 540), (166, 520), (160, 400)]), (232, 300)),
        Element(1, polygon([(402, 88), (522, 150), (562, 250), (575, 400), (565, 515), (470, 560),
                          (402, 505)]), (482, 300)),
    ]


def _x_elements():
    """The G502 X: G8 in front of G7 on the left edge, G9 under the wheel-mode button, tilt
    arrows beside the wheel, and the thumb buttons badged out to the left. No lights."""
    return [
        Element(10, ellipse(288, 296, 17), (288, 296)),
        Element(9, ellipse(437, 296, 17), (437, 296)),  # the ▷ printed beside the wheel, level with ◁
        Element(2, rounded(322, 207, 78, 170, 22), (361, 292)),
        Element(8, rounded(340, 495, 46, 57, 8), (363, 523)),
        Element(7, polygon([(140, 105), (176, 100), (158, 272), (112, 276)]), (146, 196)),
        Element(6, polygon([(102, 300), (152, 288), (140, 400), (122, 515), (80, 458), (84, 380)]), (116, 400)),
        # Thumb side, seen edge-on from above: sniper at the front of the thumb rest, then
        # forward (G5) and back (G4) above it
        Element(5, polygon([(16, 498), (40, 482), (56, 540), (26, 560)]), (-70, 450), anchor=(36, 515)),
        Element(4, polygon([(58, 478), (78, 470), (104, 598), (90, 606)]), (-70, 570), anchor=(82, 540)),
        Element(3, polygon([(94, 606), (108, 600), (154, 790), (140, 798)]), (-70, 700), anchor=(124, 700)),
        Element(0, polygon([(178, 98), (300, 58), (316, 60), (316, 558), (128, 602), (122, 515), (140, 400),
                            (156, 288), (176, 100)]), (240, 330)),
        Element(1, polygon([(416, 45), (470, 60), (540, 120), (578, 220), (598, 360), (596, 470), (588, 515),
                            (424, 566), (416, 500)]), (500, 330)),
    ]


def _g203_elements():
    """The G203 LIGHTSYNC: six buttons. Its DPI button sits behind the wheel (slot 11, G6), and
    the thumb buttons, forward in front of back, are badged out to the left."""
    return [
        Element(11, rounded(276, 400, 46, 76, 18), (299, 438)),
        Element(2, rounded(266, 200, 70, 150, 20), (301, 275)),
        Element(4, polygon([(31, 410), (44, 404), (47, 528), (34, 532)]), (-70, 465), anchor=(40, 468)),
        Element(3, polygon([(29, 558), (44, 552), (47, 688), (32, 692)]), (-70, 620), anchor=(38, 622)),
        Element(0, polygon([(258, 100), (160, 135), (98, 178), (75, 260), (58, 380), (48, 500), (46, 545),
                            (258, 458)]), (160, 320)),
        Element(1, polygon([(340, 100), (440, 135), (505, 180), (525, 260), (540, 380), (548, 500), (550, 545),
                            (340, 458)]), (440, 320)),
    ]


class PhotoSkin:
    canvas = QRectF(-190, -10, 990, 1130)
    halo = (QPointF(300, 560), 620)
    badge_radius = 17
    badge_font = (13, 19)  # label pixel size for 2-char and 1-char badges
    pen_scale = 2.4

    @property
    def callouts(self):
        if not self.leds:
            return []
        return [(QCoreApplication.translate("PhotoSkin", text), anchor, end, key)
                for text, anchor, end, key in self.photo.callouts]

    def __init__(self, image=None, photo=HERO_PHOTO):
        self.photo = photo
        self.leds = bool(photo.leds)
        self.elements = elements(leds=self.leds, photo=photo)
        self.base = self.masks = None
        self._lit = {}
        self.message = ""  # shown where the mouse goes until the photo is there
        if image is not None:
            self.set_image(image)

    def set_layout(self, positions, leds):
        self.leds = leds and bool(self.photo.leds)  # a photo shows lights only where they're mapped
        self.elements = elements(positions, self.leds, self.photo)

    @property
    def ready(self):
        return self.base is not None

    def set_image(self, image):
        self.base, self.masks = self._prepare(image.convertToFormat(QImage.Format.Format_ARGB32))
        self._lit = {}

    def _prepare(self, image):
        """Split the photo into an 'LEDs off' base and a light mask per zone.

        Only the LED areas are worked on (a few % of the photo): elsewhere the base is the photo.
        """
        w, h = image.width(), image.height()
        px = np.frombuffer(image.constBits(), np.uint8).reshape(h, image.bytesPerLine() // 4, 4)[:, :w]
        base = px.copy()
        masks = {}
        for zone, (rect, _, _) in self.photo.leds.items():
            sl = (slice(rect.top(), rect.bottom() + 1), slice(rect.left(), rect.right() + 1))
            bgr = px[sl][..., :3].astype(np.float32) / 255
            mx, mn = bgr.max(-1), bgr.min(-1)
            sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0)
            blue = bgr[..., 0] - np.maximum(bgr[..., 1], bgr[..., 2]) * 0.55
            s = np.clip((sat - 0.18) / 0.35, 0, 1) * np.clip((mx - 0.08) / 0.3, 0, 1) * (blue > 0.05)
            # LEDs off: dark smoked plastic, keeping a little of the photo's shading
            off = (mx * 0.28 + 0.05)[..., None] * np.array([1.0, 0.98, 0.94], np.float32)
            mixed = bgr * (1 - s[..., None]) + off * s[..., None]
            base[sl][..., :3] = (mixed * 255).astype(np.uint8)
            shade = 0.55 + 0.45 * mx / max(float(mx.max()), 1e-6)
            alpha = (np.clip(s * shade, 0, 1) * 255).astype(np.uint8)
            mask = QImage(alpha.shape[1], alpha.shape[0], QImage.Format.Format_ARGB32_Premultiplied)
            mask.fill(Qt.GlobalColor.transparent)
            buf = np.frombuffer(mask.bits(), np.uint8).reshape(mask.height(), mask.bytesPerLine() // 4, 4)
            buf[:, :alpha.shape[1], 3] = alpha
            masks[zone] = mask
        out = QImage(base.tobytes(), w, h, w * 4, QImage.Format.Format_ARGB32).copy()
        return out, masks

    def paint(self, p, colors, view):
        self.paint_base(p)
        self.paint_overlays(p, colors, view)

    def paint_base(self, p):
        """What never changes while the app runs: the photo (or why it isn't there yet).
        MouseView keeps this in a pixmap at its own size."""
        if not self.ready:
            f = QFont(theme.FONT_FAMILY)
            f.setPixelSize(30)
            p.setFont(f)
            p.setPen(QColor(theme.MUTED))
            w, h = self.photo.size  # under where the mouse goes, clear of the button badges around it
            p.drawText(QRectF(-w * 0.25, h * 0.84, w * 1.5, h * 0.16),
                       Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.message)
            return
        p.drawImage(0, 0, self.base)

    def light_bounds(self):
        """The area each lit zone can paint (its mask and glow), for redrawing only that."""
        bounds = []
        for zone in self.masks or {}:
            rect, center, radius = self.photo.leds[zone]
            bounds.append(QRectF(rect).united(QRectF(center.x() - radius, center.y() - radius, 2 * radius, 2 * radius)))
        return bounds

    def paint_overlays(self, p, colors, view):
        """Lit LEDs and the hovered/selected outlines, over paint_base()."""
        if not self.ready:
            return
        for zone, color in colors.items():
            if color is not None and color.value() > 6 and zone in self.masks:
                self._paint_light(p, zone, color)
        for el in self.elements:
            _, pen = view._state_colors(el)
            if pen is None or el.kind == "led":
                continue
            c = QColor(theme.ACCENT)
            c.setAlpha(70 if el.key in view.selected else 40)
            p.setBrush(c)
            p.setPen(QPen(pen.color(), pen.widthF() * self.pen_scale * 0.6))
            p.drawPath(el.path)
        for el in self.elements:
            if el.kind == "led":
                _, pen = view._state_colors(el)
                if pen is not None:
                    p.setPen(QPen(pen.color(), pen.widthF() * self.pen_scale * 0.6))
                    p.setBrush(Qt.BrushStyle.NoBrush)
                    p.drawPath(el.path)

    def _paint_light(self, p, zone, color):
        rect, center, radius = self.photo.leds[zone]
        glow = QRadialGradient(center, radius)
        c = QColor(color)
        c.setAlpha(90)
        glow.setColorAt(0, c)
        c.setAlpha(28)
        glow.setColorAt(0.45, c)
        c.setAlpha(0)
        glow.setColorAt(1, c)
        p.save()
        p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(center, radius, radius)
        p.restore()
        lit = self._lit.get(zone)
        if lit is None:  # reused every frame of an animation
            lit = self._lit[zone] = QImage(self.masks[zone].size(), QImage.Format.Format_ARGB32_Premultiplied)
        lit.fill(color)
        q = QPainter(lit)
        q.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
        q.drawImage(0, 0, self.masks[zone])
        q.end()
        p.drawImage(rect.topLeft(), lit)

