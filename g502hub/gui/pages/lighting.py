"""LIGHTSYNC page: onboard lighting per zone, plus live effects streamed by the app."""

from PySide6.QtCore import QEvent, QRectF, QT_TRANSLATE_NOOP, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ... import lightfx
from ...device import is_rgb, led_block, saved_leds
from ...onboard import LedEffect
from .. import labels, theme
from ..live import EFFECTS as LIVE_EFFECTS
from ..widgets import (ColorPicker, InfoNote, LinkButton, SegmentBar, Segmented, SliderRow, Switch, Switcher, TileList,
                       heading, muted, page_heading)
from . import Page

LIVE_ICONS = {"screen": "monitor", "audio": "audio", "wave": "waves", "dpi": "gauge"}

SCREEN_AREAS = [
    ("screen", QT_TRANSLATE_NOOP("LightingPage", "Whole screen")),
    ("center", QT_TRANSLATE_NOOP("LightingPage", "Center (video)")),
    ("left", QT_TRANSLATE_NOOP("LightingPage", "Left edge")),
    ("right", QT_TRANSLATE_NOOP("LightingPage", "Right edge")),
    ("top", QT_TRANSLATE_NOOP("LightingPage", "Top edge")),
    ("bottom", QT_TRANSLATE_NOOP("LightingPage", "Bottom edge")),
]


def _column():
    w = QWidget()
    col = QVBoxLayout(w)
    col.setContentsMargins(0, 0, 0, 0)
    col.setSpacing(14)
    return w, col


class ScreenMap(QWidget):
    """On the stage while the screen sampler runs: what it sees (small), the areas the DPI lights and
    the logo follow, each outlined in the color it gives, and a link to pick another screen."""

    SCREEN = QRectF(1, 1, 238, 134)

    def __init__(self, page):
        super().__init__(page.view if isinstance(page.view, QWidget) else None)  # over the mouse picture
        self.page = page
        self.setFixedSize(240, 166)
        self._image = self._frame = None
        self.other = LinkButton(self.tr("Choose another…"), self)
        self.other.setIcon(theme.icon("monitor", color=theme.ACCENT, active=theme.ACCENT))
        self.other.setToolTip(self.tr("Pick the screen to sample"))
        self.other.clicked.connect(lambda: self.page.live.choose_another_screen())
        self.other.adjustSize()
        self.hide()
        self._timer = QTimer(self, interval=100, timeout=self._tick)  # runs only while it can show
        if isinstance(page.panel, QWidget):
            page.panel.installEventFilter(self)  # the page shown or left

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Type.Show, QEvent.Type.Hide):
            self.sync()
        return False

    def sync(self):
        """Start or stop following the screen: only while the sampler runs and the page shows."""
        if self.wanted():
            if not self._timer.isActive():
                self._timer.start()
            self._tick()
        else:
            self._timer.stop()
            self.hide()

    def wanted(self):
        p, live = self.page, self.page.live
        screen = getattr(live, "screen", None)
        return (p.panel.isVisible() and p.mode.index() == 1 and live.active == "screen"
                and screen is not None and screen.frame() is not None)

    def _tick(self):
        if not self.wanted():
            self.hide()
            return
        if self.parentWidget() is None:
            return  # no stage to sit on
        frame = self.page.live.screen.frame()
        h, w = frame.shape[:2]
        self._frame = frame
        self._image = QImage(frame.tobytes(), w, h, 3 * w, QImage.Format.Format_RGB888).copy()
        view = self.parentWidget()
        rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
        self.move(28 if rtl else view.width() - self.width() - 28, 24)
        self.other.move(0 if rtl else self.width() - self.other.width(), 140)
        self.show()
        self.raise_()
        self.update()

    def paintEvent(self, _):
        if self._image is None:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = self.SCREEN
        clip = QPainterPath()
        clip.addRoundedRect(r, 10, 10)
        p.save()
        p.setClipPath(clip)
        p.drawImage(r, self._image)
        p.restore()
        p.setPen(QPen(QColor(theme.BORDER), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r, 10, 10)
        options = self.page.live.options["screen"]
        inner = r.adjusted(5, 5, -5, -5)
        lights = self.page.state.zones
        for key in ("dpi_area", "logo_area")[:1 if len(lights) == 1 else 2]:
            x, y, aw, ah = lightfx.AREAS[options[key]]
            area = QRectF(inner.x() + x * inner.width(), inner.y() + y * inner.height(),
                          aw * inner.width(), ah * inner.height())
            rgb = lightfx.sample(self._frame, options[key], options.get("vivid", True))
            c = QColor.fromRgbF(*(min(1.0, v * 1.3 + 0.15) for v in rgb))
            p.setPen(QPen(c, 2))
            p.drawRoundedRect(area.adjusted(1, 1, -1, -1), 5, 5)
        f = QFont(self.font())
        f.setPixelSize(10)
        f.setWeight(QFont.Weight.Bold)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.3)
        p.setFont(f)
        p.setPen(QColor(theme.FAINT))
        rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
        align = (Qt.AlignmentFlag.AlignRight if rtl else Qt.AlignmentFlag.AlignLeft) | Qt.AlignmentFlag.AlignVCenter
        p.drawText(QRectF(2, 140, self.width() - 4, self.other.height()), align, self.tr("Your screen").upper())


class LightingPage(Page):
    icon = "lighting"
    mouse_mode = "light"

    @property
    def title(self):
        return self.tr("LIGHTING")

    def __init__(self, state, view, keylabels, live):
        super().__init__(state, view, keylabels)
        self.live = live
        self.zone = 0
        page_heading(self.layout, self.tr("Lighting"))
        self.mode = Segmented([self.tr("On the mouse"), self.tr("Live effects")])
        self.mode.changed.connect(self._mode_changed)
        self.screen_map = ScreenMap(self)  # on the stage while the screen sampler runs
        self.layout.addWidget(self.mode)
        self.stack = Switcher()
        self.stack.addWidget(self._onboard_panel())
        self.stack.addWidget(self._live_panel())
        self.layout.addWidget(self.stack)
        self.layout.addStretch()
        live.runningChanged.connect(lambda _: self._show_live_state())
        if hasattr(live, "overrideChanged"):
            live.overrideChanged.connect(self._show_live_state)
        live.status.connect(self._live_status)

    # ------------------------------------------------------------ onboard

    def _onboard_panel(self):
        w, col = _column()
        col.setSpacing(22)
        note = muted(self.tr("Saved on the mouse, so it works without this app and on any computer."), "Faint")
        col.addWidget(note)
        col.addSpacing(-8)
        self.both = True  # one effect on both zones
        self.zone_bar = SegmentBar([("both", self.tr("Both zones")), (0, self.tr("DPI lights")), (1, self.tr("Logo"))],
                                   height=40)
        self.zone_bar.changed.connect(self._zone_picked)
        col.addWidget(self.zone_bar)
        self.live_banner = InfoNote()
        col.addWidget(self.live_banner)

        effect = QWidget()
        ecol = QVBoxLayout(effect)
        ecol.setContentsMargins(0, 0, 0, 0)
        ecol.setSpacing(10)
        ecol.addWidget(heading(self.tr("Effect")))
        effects = [
            (0x01, self.tr("Fixed"), "dot"),
            (0x0A, self.tr("Breathing"), "pulse"),
            (0x03, self.tr("Color cycle"), "rainbow"),
            (0x00, self.tr("Off"), "off"),
        ]
        self.effects = TileList(effects, columns=4)
        self.effects.changed.connect(lambda _: self._apply(final=True))
        ecol.addWidget(self.effects)
        col.addWidget(effect)

        self.color_block = QWidget()
        ccol = QVBoxLayout(self.color_block)
        ccol.setContentsMargins(0, 0, 0, 0)
        ccol.setSpacing(12)
        self.color_heading = heading(self.tr("Color"))
        ccol.addWidget(self.color_heading)
        self.picker = ColorPicker()
        self.picker.changed.connect(lambda _, final: self._apply(final))
        ccol.addWidget(self.picker)
        col.addWidget(self.color_block)

        self.rate = SliderRow(self.tr("Speed"), 1000, 20000, lambda v: self.tr("{seconds} s").format(seconds=f"{v / 1000:g}"),
                              step=100)
        self.rate.moved.connect(lambda _: self._apply(final=False))
        self.rate.committed.connect(lambda _: self._apply(final=True))
        col.addWidget(self.rate)
        self.brightness = SliderRow(self.tr("Brightness"), 1, 100, "{} %")
        self.brightness.moved.connect(lambda _: self._apply(final=False))
        self.brightness.committed.connect(lambda _: self._apply(final=True))
        col.addWidget(self.brightness)
        return w

    def _zone_picked(self, value):
        if value == "both":
            self.both = True
            self._apply(final=True)  # copy the shown effect to the other zone
        else:
            self.both, self.zone = False, value
            self.refresh()

    def _targets(self):
        return list(range(len(self.state.zones))) if self.both else [self.zone]

    def on_view_click(self, key):
        self.mode.set_index(0)
        self.stack.setCurrentIndex(0)
        self.zone = 1 if key == "zone1" and len(self.state.zones) > 1 else 0
        if not self.both:
            self.zone_bar.set_value(self.zone)
        self.refresh()

    def _effect(self):
        effect = self.effects.values[self.effects.group.checkedId()] if self.effects.group.checkedButton() else 0x01
        c = self.picker.color()
        rgb = (c.red(), c.green(), c.blue())
        if effect == 0x01:
            return LedEffect.fixed(rgb)
        if effect == 0x0A:
            return LedEffect.breathing(rgb, self.rate.slider.value(), self.brightness.slider.value())
        if effect == 0x03:
            return LedEffect.cycle(self.rate.slider.value(), self.brightness.slider.value())
        return LedEffect.off()

    def _apply(self, final):
        profile = self.state.profile()
        if profile is None:
            return
        if self.live.running:
            self.live.stop()  # editing the saved lighting: show it, not the live effect
        effect = self._effect()
        self._show_controls(effect.effect)
        zones = self._targets()
        self.view.set_leds({z: effect for z in zones})
        for z in zones:
            self.state.preview_led(z, effect)
        if final:
            lights = self.state.zones

            def change(p):
                for z in zones:
                    p.set_led(led_block(z, lights), effect, rgb=is_rgb(lights))
            # The preview already shows it; no profile reload needed, except on the X PLUS (no preview)
            self.state.edit(change, reload=is_rgb(lights))

    def _show_controls(self, effect):
        has_color = effect in (0x01, 0x0A)
        self.color_block.setVisible(has_color)
        self.rate.setVisible(effect in (0x0A, 0x03))
        self.brightness.setVisible(effect in (0x0A, 0x03))

    # ------------------------------------------------------------ live

    def _live_panel(self):
        w, col = _column()
        col.setSpacing(18)
        col.addWidget(muted(self.tr("Made by G502 Hub while it runs. It keeps running in the tray when you "
                                    "close the window. Turn it off and the mouse goes back to its saved lighting."),
                            "Faint"))
        subs = {"screen": self.tr("Follows your screen"), "audio": self.tr("Pulses to your sound"),
                "wave": self.tr("A flowing rainbow"), "dpi": self.tr("A color per DPI level")}
        self.live_subs = subs
        names = {"screen": self.tr("Screen sampler"), "audio": self.tr("Audio visualizer"),
                 "wave": self.tr("Color wave"), "dpi": self.tr("DPI colors")}
        self.live_names = names
        live_effects = [(key, names[key], LIVE_ICONS[key], subs[key]) for key in ("screen", "audio", "wave", "dpi")]
        self.live_effects = TileList(live_effects, columns=2, shape="row")
        self.live_effects.changed.connect(self._live_selected)
        col.addWidget(self.live_effects)
        head = QHBoxLayout()
        self.live_name = heading("")
        head.addWidget(self.live_name)
        head.addStretch()
        self.live_toggle = QPushButton()
        self.live_toggle.setObjectName("Primary")
        self.live_toggle.clicked.connect(self._live_toggled)
        head.addWidget(self.live_toggle)
        col.addLayout(head)
        self.live_state = muted("", "Faint")
        self.live_state.hide()
        col.addWidget(self.live_state)
        self.live_options = Switcher()
        for key, _ in LIVE_EFFECTS:
            self.live_options.addWidget(getattr(self, f"_{key}_options")())
        col.addWidget(self.live_options)
        return w

    def _slider(self, col, effect, key, label, lo, hi, fmt, factor=100, step=1):
        """A slider bound to a live option stored as value / factor."""
        row = SliderRow(label, lo, hi, fmt, step=step)
        row.set_value(round(self.live.options[effect][key] * factor))
        row.moved.connect(lambda v: self.live.set_option(effect, key, v / factor, save=False))
        row.committed.connect(lambda v: self.live.set_option(effect, key, v / factor))
        col.addWidget(row)
        return row

    def _choices(self, col, effect, key, title, choices, columns=2):
        """A live option: a segmented control for a few choices, a dropdown for more."""
        box = QWidget()
        bcol = QVBoxLayout(box)
        bcol.setContentsMargins(0, 0, 0, 0)
        bcol.setSpacing(8)
        box.title = heading(title)
        bcol.addWidget(box.title)
        if len(choices) <= 3:
            lst = SegmentBar(choices, height=40)
            lst.set_value(self.live.options[effect][key])
            lst.changed.connect(lambda v: self.live.set_option(effect, key, v))
        else:
            lst = QComboBox()
            for value, label in choices:
                lst.addItem(label, value)
            lst.setCurrentIndex(max(0, [v for v, _ in choices].index(self.live.options[effect][key])
                                    if self.live.options[effect][key] in [v for v, _ in choices] else 0))
            lst.activated.connect(lambda i, lst=lst: self.live.set_option(effect, key, lst.itemData(i)))
        bcol.addWidget(lst)
        col.addWidget(box)
        return lst

    def _screen_options(self):
        w, col = _column()
        col.addWidget(muted(self.tr("Follows what's on your screen: the film or video you're watching, "
                                    "or the game you're playing."), "Faint"))
        areas = [(k, self.tr(v)) for k, v in SCREEN_AREAS]
        both = QHBoxLayout()
        both.setSpacing(8)
        for key, title in (("dpi_area", self.tr("DPI lights follow")), ("logo_area", self.tr("Logo follows"))):
            half = QVBoxLayout()
            setattr(self, key, self._choices(half, "screen", key, title, areas).parentWidget())
            both.addLayout(half, 1)
        col.addLayout(both)
        self._choices(col, "screen", "vivid", self.tr("Style"), [(True, self.tr("Vivid")), (False, self.tr("Average"))])
        self._slider(col, "screen", "saturation", self.tr("Saturation"), 50, 200, "{} %")
        self._slider(col, "screen", "brightness", self.tr("Brightness"), 10, 150, "{} %")
        self._slider(col, "screen", "smoothing", self.tr("Smoothing"), 0, 100, "{} %")
        return w

    def _audio_options(self):
        w, col = _column()
        col.addWidget(muted(self.tr("Reacts to the sound your computer is playing."), "Faint"))
        styles = [
            ("pulse", self.tr("Pulse")),
            ("spectrum", self.tr("Spectrum")),
            ("rainbow", self.tr("Rainbow beats")),
        ]
        self._choices(col, "audio", "style", self.tr("Style"), styles)
        self._slider(col, "audio", "sensitivity", self.tr("Sensitivity"), 50, 300, "{} %")
        self._slider(col, "audio", "brightness", self.tr("Brightness"), 10, 100, "{} %")
        col.addWidget(heading(self.tr("Pulse color")))
        picker = ColorPicker()
        picker.set_color(QColor(self.live.options["audio"]["color"]))
        picker.changed.connect(lambda c, final: self.live.set_option("audio", "color", c.name(), save=final))
        col.addWidget(picker)
        return w

    def _wave_options(self):
        w, col = _column()
        col.addWidget(muted(self.tr("A rainbow that flows from the DPI lights to the logo."), "Faint"))
        self._slider(col, "wave", "period", self.tr("Cycle time"), 10, 200, lambda v: f"{v / 10:.1f} s", factor=10)
        self._slider(col, "wave", "saturation", self.tr("Saturation"), 0, 100, "{} %")
        self._slider(col, "wave", "brightness", self.tr("Brightness"), 10, 100, "{} %")
        row = QHBoxLayout()
        label = QLabel(self.tr("Flow from the logo to the DPI lights"))
        label.setWordWrap(True)
        row.addWidget(label, 1)
        reverse = Switch()
        reverse.setChecked(self.live.options["wave"]["reverse"])
        reverse.toggled.connect(lambda on: self.live.set_option("wave", "reverse", on))
        row.addWidget(reverse)
        col.addLayout(row)
        return w

    def _dpi_options(self):
        w, col = _column()
        col.addWidget(muted(self.tr("Both zones light up in the color of the DPI level you're on, so you "
                                    "can see it at a glance."), "Faint"))
        col.addWidget(heading(self.tr("Color for DPI level")))
        self.dpi_level_tabs = SegmentBar([(n, str(n + 1)) for n in range(5)], height=36)
        self.dpi_level_tabs.set_value(0)
        self.dpi_level_tabs.index = lambda: self.dpi_level_tabs.value() or 0
        col.addWidget(self.dpi_level_tabs)
        self.dpi_picker = ColorPicker()
        col.addWidget(self.dpi_picker)

        def show_level(i):
            self.dpi_picker.set_color(QColor(self.live.options["dpi"]["colors"][i]))

        def picked(color, final):
            colors = list(self.live.options["dpi"]["colors"])
            colors[self.dpi_level_tabs.index()] = color.name()
            self.live.set_option("dpi", "colors", colors, save=final)

        self.dpi_level_tabs.changed.connect(show_level)
        self.dpi_picker.changed.connect(picked)
        show_level(0)
        return w

    def _live_selected(self, effect):
        self.live_options.setCurrentIndex([k for k, _ in LIVE_EFFECTS].index(effect))
        self.live.select(effect)
        self._show_live_state()

    def _live_toggled(self):
        if self.live.running:
            self.live.stop()
        else:
            self.live.start(self.live.selected)
        self._show_live_state()

    def _live_status(self, kind, text):
        self.live_state.setText(text)
        self.live_state.setVisible(bool(text))

    def _show_live_state(self):
        running = self.live.running
        for value, tile in zip(self.live_effects.values, self.live_effects.group.buttons()):
            on = running and value == self.live.effect
            tile.setProperty("live", on)
            tile.sub = self.tr("On now") if on else self.live_subs[value]
            tile.update()
        self.live_name.setText(self.live_names[self.live.selected].upper())
        self.live_toggle.setText(self.tr("Turn off") if running else self.tr("Turn on"))
        ink = theme.TEXT if running else theme.INK  # on the quiet button, then on the lit one
        self.live_toggle.setIcon(theme.icon("power", color=ink, active=ink))
        self.live_toggle.setObjectName("" if running else "Primary")
        self.live_toggle.style().unpolish(self.live_toggle)
        self.live_toggle.style().polish(self.live_toggle)
        self.live_effects.set_value(self.live.selected)
        self.live_options.setCurrentIndex([k for k, _ in LIVE_EFFECTS].index(self.live.selected))
        name = dict(LIVE_EFFECTS)[self.live.effect] if running else None
        banner = self.tr("{name} (a live effect) is showing on the mouse right now. Changing anything here turns it off.")
        rule = (self.live.override or {}).get("name") if isinstance(self.live.override, dict) else None
        if rule:  # a rule's lighting wins over the saved one while it lasts
            text = self.tr("The rule “{name}” is showing its lighting right now. What you set here is saved, "
                           "and shows once the rule ends.").format(name=rule)
        else:
            text = banner.format(name=name) if running else ""
        self.live_banner.setText(text)
        self.live_banner.setVisible(bool(text))
        if hasattr(self, "screen_map"):
            self.screen_map.sync()

    def _mode_changed(self, i):
        self.stack.setCurrentIndex(i)
        self.screen_map.sync()

    # ------------------------------------------------------------ refresh

    def reset(self):
        profile = self.state.profile()
        one = len(self.state.zones) == 1  # the X PLUS: nothing to choose between
        self.zone_bar.setVisible(not one)
        self.logo_area.setVisible(not one)
        self.dpi_area.title.setText((self.tr("The lights follow") if one else self.tr("DPI lights follow")).upper())
        if one:
            self.both, self.zone = False, 0
        elif profile is not None:
            self.both = profile.leds[0] == profile.leds[1]
            self.zone_bar.set_value("both" if self.both else self.zone)
        if self.live.running:
            self.mode.set_index(1)
            self.stack.setCurrentIndex(1)
        self.refresh()

    def refresh(self):
        self._show_live_state()
        profile = self.state.profile()
        if profile is None:
            return
        self.view.set_leds(saved_leds(profile, self.state.zones))
        self.view.set_selected([f"zone{z}" for z in self._targets()])
        led = profile.leds[led_block(self.zone, self.state.zones)]
        known = led.effect in labels.EFFECT_LABELS
        self.effects.set_value(led.effect if known else None)
        if led.effect in (0x01, 0x0A):
            self.picker.set_color(QColor(*led.color))
        if led.effect in (0x0A, 0x03):
            self.rate.set_value(led.period_ms)
            self.brightness.set_value(led.brightness)
        else:
            self.rate.set_value(8000)
            self.brightness.set_value(100)
        self._show_controls(led.effect)
