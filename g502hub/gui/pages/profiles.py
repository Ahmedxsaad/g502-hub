"""PROFILES page: the onboard slots (up to 5), plus device info and backups."""

import time
from math import log2
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont, QPainter, QRadialGradient
from PySide6.QtWidgets import (QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QMenu, QMessageBox, QPushButton, QScrollArea, QToolButton, QVBoxLayout, QWidget)

from ... import backup, sharing
from .. import labels, theme
from ..chrome import glow
from ..widgets import LedSwatch, Switch, heading, muted, page_heading
from . import Page
from .sensitivity import dpi_label


def led_color(led):
    """The color an LED shows, for a dot or a glow: None when it cycles or is off."""
    if led is not None and led.effect in (0x01, 0x0A) and any(led.color):
        return "#" + bytes(led.color).hex()
    return None


class DpiBars(QWidget):
    """A profile's DPI levels as bars (log height), its default level lit in the profile's color."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(120)
        self.levels, self.default, self.color = [], None, theme.ACCENT

    def show_levels(self, levels, default, color):
        self.levels, self.default, self.color = levels, default, color or theme.ACCENT
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        n, gap = 5, 6
        w = (self.width() - gap * (n - 1)) / n
        base = 96
        for i in range(n):
            x = i * (w + gap)
            if self.layoutDirection() == Qt.LayoutDirection.RightToLeft:
                x = self.width() - x - w
            if i < len(self.levels):
                slot, dpi = self.levels[i]
                h = 16 + max(0.0, min(1.0, log2(max(dpi, 100) / 100) / 8)) * 80
                on = slot == self.default
                bar = QRectF(x, base - h, w, h)
                if on:
                    glow(p, bar.center(), max(w, h) * 0.8, self.color, 0.35)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(self.color if on else "#343a4a"))
                p.drawRoundedRect(bar, 4, 4)
                f = theme.font(11, QFont.Weight.Bold if on else QFont.Weight.Medium)
                p.setFont(f)
                p.setPen(QColor(theme.TEXT if on else theme.FAINT))
                p.drawText(QRectF(x - 6, base + 6, w + 12, 16), Qt.AlignmentFlag.AlignCenter,
                           dpi_label(dpi) if dpi < 1000 else f"{dpi / 1000:g}k")
            else:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(theme.LINE))
                p.drawRoundedRect(QRectF(x, base - 4, w, 4), 2, 2)


class SlotCard(QFrame):
    def __init__(self, page, slot):
        super().__init__()
        self.setObjectName("SlotCard")
        self.page, self.slot = page, slot
        self.color, self.active = theme.ACCENT, False
        self.setMinimumWidth(150)
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(18, 18, 18, 18)
        self.body.setSpacing(0)
        top = QHBoxLayout()
        top.addWidget(heading(self.tr("Slot {slot}").format(slot=slot)))
        top.addStretch()
        self.badge = QLabel(self.tr("ACTIVE"))
        self.badge.setObjectName("ActivePill")
        top.addWidget(self.badge)
        self.more = QToolButton()
        self.more.setObjectName("More")
        self.more.setText("···")
        self.more.setFixedSize(28, 24)
        self.more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        top.addWidget(self.more)
        self.body.addLayout(top)
        self.body.addSpacing(14)
        self.name = QLineEdit()
        self.name.setObjectName("ProfileName")
        # an unnamed profile shows its default name as plain text (not a gray placeholder): it is its name
        self.default_name = self.tr("Profile {slot}").format(slot=slot)
        self.name.setPlaceholderText(self.default_name)
        self.name.setMaxLength(24)
        self.name.editingFinished.connect(self._renamed)
        self.body.addWidget(self.name)
        self.summary = QLabel()
        self.summary.setObjectName("Muted")
        self.summary.setWordWrap(True)
        self.body.addWidget(self.summary)
        self.body.addSpacing(18)
        self.bars = DpiBars()
        self.body.addWidget(self.bars)
        self.body.addSpacing(14)
        self.lights = QWidget()  # hidden on a mouse without lights
        lights = QHBoxLayout(self.lights)
        lights.setContentsMargins(0, 0, 0, 0)
        lights.setSpacing(8)
        self.swatches = [LedSwatch(12), LedSwatch(12)]
        for swatch in self.swatches:
            lights.addWidget(swatch)
        self.light_name = QLabel()
        self.light_name.setObjectName("Muted")
        lights.addWidget(self.light_name)
        lights.addStretch()
        self.body.addWidget(self.lights)
        self.body.addStretch()
        self.body.addSpacing(14)
        cycle = QHBoxLayout()
        self.cycle_label = QLabel(self.tr("In G9 cycle"))
        cycle.addWidget(self.cycle_label, 1)
        self.cycle = Switch()
        self.cycle.setToolTip(self.tr("Included when G9 cycles profiles"))
        self.cycle.clicked.connect(lambda on: page.state.set_slot_enabled(slot, on))
        cycle.addWidget(self.cycle)
        self.body.addLayout(cycle)
        self.body.addSpacing(14)
        self.activate_btn = QPushButton(self.tr("Activate"))
        self.activate_btn.clicked.connect(lambda: page.state.activate(slot))
        self.body.addWidget(self.activate_btn)
        self.edit_btn = QPushButton(self.tr("Edit"))
        self.edit_btn.setToolTip(self.tr("Change its DPI, buttons and lighting"))
        self.edit_btn.clicked.connect(lambda: page.open_editor and page.open_editor())
        self.body.addWidget(self.edit_btn)
        menu = QMenu(self.more)
        menu.addAction(theme.icon("folder"), self.tr("Export to a file…"), self._export)
        menu.addAction(theme.icon("history"), self.tr("Import from a file…"), self._import)
        menu.addSeparator()
        copy = menu.addMenu(theme.icon("copy"), self.tr("Copy this profile to"))
        self.copy_actions = {other: copy.addAction(self.tr("Slot {other}").format(other=other),
                                                   lambda o=other: self._copy(o))
                             for other in range(1, 6) if other != slot}
        menu.addAction(theme.icon("undo", color=theme.DANGER), self.tr("Reset to factory profile"), self._reset)
        self.more.setMenu(menu)

    def paintEvent(self, e):
        super().paintEvent(e)
        # the profile's own light, glowing from the top of its card
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c = QColor(self.color)
        g = QRadialGradient(QPointF(self.width() / 2, -20), self.width() * 0.85)
        c.setAlphaF(0.30 if self.active else 0.13)
        g.setColorAt(0, c)
        c.setAlphaF(0)
        g.setColorAt(1, c)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(g)
        p.setClipRect(self.rect().adjusted(1, 1, -1, -1))
        p.drawRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 17, 17)

    def _renamed(self):
        text = self.name.text().strip() or None  # empty = the firmware's default name
        if text == self.default_name:
            text = None  # left as it was shown
        profile = self.page.state.profile(self.slot)
        if profile is not None and profile.label != text:
            self.page.state.edit(lambda p: setattr(p, "name", text), slot=self.slot, reload=False)

    def _export(self):
        profile = self.page.state.profile(self.slot)
        name = (profile.label or f"G502 profile {self.slot}").replace("/", "-")
        title = self.tr("Export profile")
        path, _ = QFileDialog.getSaveFileName(self, title, str(Path.home() / f"{name}{sharing.SUFFIX}"),
                                              f"G502 Hub profiles (*{sharing.SUFFIX})")
        if not path:
            return
        if not path.endswith(sharing.SUFFIX):
            path += sharing.SUFFIX
        try:
            Path(path).write_text(sharing.export(profile, self.page.state.device_id))
        except OSError as e:
            QMessageBox.warning(self, title, self.tr("Couldn't save the file: {error}").format(error=e))
            return
        self.page.state.status.emit("ok", self.tr("Exported slot {slot} to {path}").format(slot=self.slot, path=path))

    def _import(self):
        title = self.tr("Import profile")
        path, _ = QFileDialog.getOpenFileName(self, title, str(Path.home()),
                                              f"G502 Hub profiles (*{sharing.SUFFIX});;All files (*)")
        if not path:
            return
        try:
            s = self.page.state
            profile, notes = sharing.load(Path(path).read_text(), s.device_id, s.info.sector_size)
        except (OSError, UnicodeDecodeError, sharing.ShareError) as e:
            QMessageBox.warning(self, title, self.tr("Couldn't import {filename}: {error}").format(filename=Path(path).name, error=e))
            return
        name = profile.label or Path(path).stem
        text = self.tr("Replace slot {slot} with \"{name}\"? Your backup keeps the current one.").format(slot=self.slot, name=name)
        if notes:
            text += "\n\n" + "\n".join(f"• {n}" for n in notes)
        if QMessageBox.question(self, title, text) == QMessageBox.StandardButton.Yes:
            self.page.state.replace_slot(self.slot, profile)

    def _reset(self):
        msg = self.tr("Replace slot {slot} with its factory profile? Your backup keeps the current one.").format(slot=self.slot)
        if QMessageBox.question(self, self.tr("Reset slot"), msg) == QMessageBox.StandardButton.Yes:
            self.page.state.reset_slot(self.slot)

    def _copy(self, target):
        msg = self.tr("Overwrite slot {target} with slot {slot}?").format(target=target, slot=self.slot)
        if QMessageBox.question(self, self.tr("Copy profile"), msg) == QMessageBox.StandardButton.Yes:
            self.page.state.copy_slot(self.slot, target)

    def show_profile(self, profile, enabled, active, has_lights=True, empty=False, lights=2):
        self.active = active
        first = led_color(profile.leds[0]) if lights > 1 else None  # with one light, block 0 isn't yours
        self.color = (led_color(profile.leds[-1]) or first or theme.ACCENT) if has_lights else theme.ACCENT
        self.setProperty("active", "true" if active else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        self.badge.setVisible(active)
        self.more.setVisible(not active)
        self.activate_btn.setVisible(not active)
        self.edit_btn.setVisible(active)
        if not self.name.hasFocus():
            self.name.setText(profile.label or self.default_name)
        levels = profile.dpi_levels()
        if empty:
            self.summary.setText(self.tr("Empty. Activating it fills it with the factory profile."))
        elif len(levels) == 1:
            self.summary.setText(self.tr("{hz} Hz · 1 DPI level").format(hz=profile.report_rate_hz))
        else:
            self.summary.setText(self.tr("{hz} Hz · {count} DPI levels").format(hz=profile.report_rate_hz, count=len(levels)))
        self.bars.setVisible(not empty)
        self.bars.show_levels(levels, profile.default_dpi_index, self.color)
        self.lights.setVisible(has_lights and not empty)
        leds = profile.leds[-1:] if lights == 1 else profile.leds[:2]  # one light: block 1 is its own
        for i, swatch in enumerate(self.swatches):
            swatch.setVisible(i < len(leds))
            if i < len(leds):
                swatch.set_effect(leds[i])
        names = [labels.effect_label(led.effect) or self.tr("custom") for led in leds]
        self.light_name.setText(names[0] if names[0] == names[-1] else " · ".join(names))
        self.cycle.setChecked(enabled)
        self.cycle_label.setObjectName("" if enabled else "Muted")
        self.cycle_label.style().unpolish(self.cycle_label)
        self.cycle_label.style().polish(self.cycle_label)
        self.update()


class Cards(QWidget):
    """The slot cards side by side: five fit the narrowest window; three (the Proteus) keep a
    card's width and line up from the left."""

    def __init__(self, cards):
        super().__init__()
        self.cards = cards
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(16)
        for c in cards:
            c.setMaximumWidth(260)
            row.addWidget(c, 1)
        row.addStretch(0)

    def reflow(self):
        pass  # one row always fits


class ProfilesPage(Page):
    icon = "profiles"
    full = True  # the slots take the window's width: no settings column

    @property
    def title(self):
        return self.tr("PROFILES")

    def __init__(self, *args):
        super().__init__(*args)
        self.open_editor = None  # set by the window: open the page that edits the active profile
        self.center = QScrollArea()
        self.center.setWidgetResizable(True)
        inner = QWidget()
        col = QVBoxLayout(inner)
        col.setContentsMargins(32, 16, 32, 24)
        col.setSpacing(28)
        page_heading(col, self.tr("Profiles"), self.tr("These profiles live on the mouse and work on any computer. "
                                                       "G9 switches between the included ones."))
        self.cards = [SlotCard(self, n) for n in range(1, 6)]  # the HERO's 5; others have fewer
        self.slots = Cards(self.cards)
        col.addWidget(self.slots)

        strip = QFrame()
        strip.setObjectName("Strip")
        row = QHBoxLayout(strip)
        row.setContentsMargins(16, 14, 14, 14)
        row.setSpacing(14)
        icon = QLabel()
        icon.setObjectName("OkTile")
        icon.setFixedSize(38, 38)
        icon.setPixmap(theme.icon("shield", color=theme.OK, active=theme.OK, size=18).pixmap(18, 18))
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(icon)
        texts = QVBoxLayout()
        texts.setSpacing(2)
        self.last_backup = QLabel()
        self.last_backup.setObjectName("StripTitle")
        texts.addWidget(self.last_backup)
        self.backup_result = muted(self.tr("A full backup is taken automatically before the first change "
                                           "each session."))
        self.backup_note = self.backup_result.text()
        texts.addWidget(self.backup_result)
        row.addLayout(texts, 1)
        folder = QPushButton(self.tr("Open backups folder"))
        folder.setObjectName("Quiet")
        folder.setIcon(theme.icon("folder"))
        folder.clicked.connect(self._open_folder)
        row.addWidget(folder)
        restore = QPushButton(self.tr("Restore a backup…"))
        restore.clicked.connect(self._restore)
        row.addWidget(restore)
        backup_now = QPushButton(self.tr("Back up now"))
        backup_now.clicked.connect(self._backup)
        row.addWidget(backup_now)
        col.addWidget(strip)
        self.device = QLabel()
        self.device.setObjectName("DeviceLine")
        self.device.setWordWrap(True)
        col.addWidget(self.device)
        col.addStretch()
        self.center.setWidget(inner)

    def _show_last_backup(self):
        newest = max(backup.BACKUP_DIR.glob("*.json"), key=lambda f: f.stat().st_mtime, default=None) \
            if backup.BACKUP_DIR.is_dir() else None
        if newest is None:
            self.last_backup.setText(self.tr("No backup yet"))
            return
        when = time.localtime(newest.stat().st_mtime)
        clock = time.strftime("%H:%M", when)
        if time.strftime("%Y%m%d", when) == time.strftime("%Y%m%d"):
            self.last_backup.setText(self.tr("Backed up today at {time}").format(time=clock))
        else:
            self.last_backup.setText(self.tr("Last backup: {date}").format(date=time.strftime("%Y-%m-%d", when)))

    def refresh(self):
        s = self.state
        if not s.connected:
            return
        fw = ", ".join(f for _, f in s.firmware)
        dev_text = self.tr("{name}\nFirmware {fw}\nProfile format {format}, {sectors} × {size} B onboard memory")
        self.device.setText(dev_text.format(name=s.name, fw=fw, format=s.info.profile_format,
                                            sectors=s.info.sector_count, size=s.info.sector_size)
                            .replace("\n", "  ·  ").upper())
        count = len(s.directory.entries)
        for card in self.cards:
            card.setVisible(card.slot <= count)
            for other, action in card.copy_actions.items():
                action.setVisible(other <= count)
        for card, entry, profile in zip(self.cards, s.directory.entries, s.profiles):
            card.show_profile(profile, entry.enabled, card.slot == s.active_slot, bool(s.zones),
                              card.slot in s.empty, lights=len(s.zones))
        self.slots.reflow()
        self._show_last_backup()

    def _backup(self):
        self.backup_result.setText(self.tr("Backing up…"))

        def done(path, e):
            self.backup_result.setText(self.tr("Failed: {error}").format(error=e) if e
                                       else self.tr("Saved {path}").format(path=path))
            self._show_last_backup()
        self.state.backup_now(done)

    def _restore(self):
        backup.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        title = self.tr("Restore backup")
        path, _ = QFileDialog.getOpenFileName(self.panel, title, str(backup.BACKUP_DIR), "Backups (*.json)")
        if not path:
            return
        confirm_msg = self.tr("Write this backup to the mouse? A backup of the current state is taken first.")
        if QMessageBox.question(self.panel, title, confirm_msg) != QMessageBox.StandardButton.Yes:
            return
        self.backup_result.setText(self.tr("Restoring…"))
        def on_done(written, e):
            if e:
                self.backup_result.setText(self.tr("Failed: {error}").format(error=e))
            elif written:
                self.backup_result.setText(self.tr("Restored {count} sector(s)").format(count=len(written)))
            else:
                self.backup_result.setText(self.tr("The mouse already matches that backup"))
        self.state.restore(path, on_done)

    def _open_folder(self):
        backup.BACKUP_DIR.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(backup.BACKUP_DIR)))
