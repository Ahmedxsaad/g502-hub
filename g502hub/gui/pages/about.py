"""ABOUT page: the app, its updates, this computer (for bug reports), and who made it."""

import os
import sys
import time

from PySide6.QtCore import QCoreApplication, QPointF, QRectF, QSize, Qt, QT_TRANSLATE_NOOP, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QLabel, QMessageBox, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from ... import about, settings
from .. import system, theme
from ..chrome import Mark, connection_text
from ..updates import Updates
from ..widgets import LinkButton, Switch, heading, muted
from . import Page

LINK_ICONS = {"Website": "globe", "Source code": "code", "Report a bug": "bug"}
# about.py stays free of Qt (the command line reads it too); its words are translated here.
ABOUT_TEXT = (
    QT_TRANSLATE_NOOP("AboutPage", "An unofficial G HUB alternative for Logitech G502 mice, on Linux"),
    QT_TRANSLATE_NOOP("AboutPage", "Website"),
    QT_TRANSLATE_NOOP("AboutPage", "Source code"),
    QT_TRANSLATE_NOOP("AboutPage", "Report a bug"),
    QT_TRANSLATE_NOOP("AboutPage", "Support the project"),
    QT_TRANSLATE_NOOP("AboutPage", "An unofficial, independent project. Not affiliated with, endorsed or "
                      "supported by Logitech. Logitech, Logitech G, G HUB, LIGHTSYNC, HERO and G502 are "
                      "trademarks of Logitech Europe S.A.; Counter-Strike 2, Dota 2 and Steam are trademarks "
                      "of Valve Corporation. The mouse photo is Logitech's, downloaded from logitechg.com on "
                      "first start."),
)


def desktop_name(env=os.environ):
    """"Plasma 6 · Wayland", "GNOME · X11": the desktop and its display server, as people call them."""
    desktop = (env.get("XDG_CURRENT_DESKTOP") or "?").split(":")[-1].removeprefix("X-")  # "ubuntu:GNOME"
    if desktop == "KDE":
        desktop = f"Plasma {env.get('KDE_SESSION_VERSION', '')}".strip()
    session = env.get("XDG_SESSION_TYPE") or "?"
    return f"{desktop} · " + {"wayland": "Wayland", "x11": "X11", "tty": "TTY"}.get(session, session)


def _t(text):
    return QCoreApplication.translate("AboutPage", text)


class Hero(QFrame):
    """The app's name and what it is, with the mouse leaning out of the card on quiet rings."""

    def __init__(self, view):
        super().__init__()
        self.setObjectName("Hero")
        self.view = view
        # 272 px as designed; it gives up to 48 px when a long language needs the room below
        self.setMinimumHeight(224)
        self.setMaximumHeight(272)

    def sizeHint(self):
        return QSize(super().sizeHint().width(), 272)

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()).adjusted(1, 1, -1, -1), 21, 21)
        p.setClipPath(clip)
        rtl = self.layoutDirection() == Qt.LayoutDirection.RightToLeft
        cx = 200 if rtl else self.width() - 200
        for r, alpha in ((260, 0.07), (200, 0.11), (140, 0.18)):
            c = QColor(theme.ACCENT)
            c.setAlphaF(alpha)
            p.setPen(QPen(c, 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(cx, 150), r, r)
        skin = self.view.skin
        if self.width() < 760 or not skin.ready:
            return  # no room beside the text, or no photo of this mouse yet
        w, h = skin.photo.size
        scale = 450 / h
        p.save()
        p.translate(cx + 10, 155)
        p.rotate(18 if rtl else -18)
        p.scale(scale, scale)
        p.translate(-w / 2, -h / 2)
        p.drawImage(0, 0, skin.base)
        for zone in skin.masks or {}:
            skin._paint_light(p, zone, QColor(theme.ACCENT))
        p.restore()


class AboutPage(Page):
    needs_mouse = False
    icon = "about"
    full = True  # the app's page: the whole width

    @property
    def title(self):
        return self.tr("ABOUT")

    def __init__(self, state, view, keylabels, updates=None):
        super().__init__(state, view, keylabels)
        self.updates = updates or Updates(self.panel)
        self.restart_app = None  # set by the window: quit and start again
        self.center = QScrollArea()
        self.center.setWidgetResizable(True)
        inner = QWidget()
        col = QVBoxLayout(inner)
        col.setContentsMargins(32, 16, 32, 12)
        col.setSpacing(16)
        col.addWidget(self._hero())
        cards = QHBoxLayout()
        cards.setSpacing(16)
        cards.addWidget(self._updates_card(), 1)
        cards.addWidget(self._computer_card(), 1)
        cards.addWidget(self._credits_card(), 1)
        col.addLayout(cards, 1)  # the cards take the height the legal line leaves
        legal = muted(self.tr("Free software under the GNU GPL v3 or later.") + " " + _t(about.DISCLAIMER), "Faint")
        legal.setStyleSheet("font-size: 11px;")
        col.addWidget(legal)
        self.center.setWidget(inner)
        self.updates.changed.connect(self._show_updates)
        self.updates.updated.connect(self._updated)
        view.photoChanged.connect(self.hero.update)
        self._show_updates()

    # ------------------------------------------------------------ the app

    def _hero(self):
        self.hero = Hero(self.view)
        col = QVBoxLayout(self.hero)
        col.setContentsMargins(40, 30, 40, 26)
        col.setSpacing(18)
        top = QHBoxLayout()
        top.setSpacing(20)
        top.addWidget(Mark(76))
        names = QVBoxLayout()
        names.setSpacing(10)
        name = QLabel(about.APP_NAME.upper())
        name.setObjectName("HeroTitle")
        names.addWidget(name)
        chips = QHBoxLayout()
        chips.setSpacing(8)
        version = QLabel(self.tr("Version {version}").format(version=about.VERSION).upper())
        version.setObjectName("Chip")
        chips.addWidget(version)
        self.status_chip = QLabel()
        chips.addWidget(self.status_chip)
        chips.addStretch()
        names.addLayout(chips)
        top.addLayout(names)
        top.addStretch()
        col.addLayout(top)
        tagline = QLabel(_t(about.TAGLINE) + ". " + self.tr("Your DPI, buttons, lighting and profiles are saved "
                                                             "on the mouse, so they work everywhere."))
        tagline.setObjectName("Lead")
        tagline.setWordWrap(True)
        tagline.setMaximumWidth(560)
        col.addWidget(tagline)
        links = QHBoxLayout()
        links.setSpacing(10)
        for i, (label, url) in enumerate(about.links()):
            b = QPushButton(_t(label))
            b.setObjectName("Primary" if i == 0 else "")
            if label in LINK_ICONS:
                b.setIcon(theme.icon(LINK_ICONS[label], color=theme.INK if i == 0 else theme.TEXT,
                                     active=theme.INK if i == 0 else theme.TEXT))
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(url)
            b.clicked.connect(lambda _=False, u=url: QDesktopServices.openUrl(QUrl(u)))
            links.addWidget(b)
        links.addStretch()
        col.addLayout(links)
        col.addStretch()
        return self.hero

    def _card(self, title, icon):
        card = QFrame()
        card.setObjectName("AboutCard")
        card.setMinimumHeight(296)
        col = QVBoxLayout(card)
        col.setContentsMargins(20, 18, 20, 18)
        col.setSpacing(14)
        head = QHBoxLayout()
        head.setSpacing(8)
        i = QLabel()
        i.setPixmap(theme.icon(icon, color=theme.ACCENT, active=theme.ACCENT, size=15).pixmap(15, 15))
        head.addWidget(i)
        head.addWidget(heading(title), 1)
        col.addLayout(head)
        return card, col, head

    @staticmethod
    def _line():
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background: {theme.LINE};")
        return line

    # ------------------------------------------------------------ updates

    def _updates_card(self):
        card, col, _ = self._card(self.tr("Updates"), "history")
        row = QHBoxLayout()
        row.setSpacing(12)
        self.update_icon = QLabel()
        self.update_icon.setFixedSize(38, 38)
        self.update_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        row.addWidget(self.update_icon, 0, Qt.AlignmentFlag.AlignTop)
        texts = QVBoxLayout()
        texts.setSpacing(3)
        self.update_title = QLabel()
        self.update_title.setObjectName("CardTitle")
        self.update_title.setWordWrap(True)
        texts.addWidget(self.update_title)
        self.update_status = muted("")
        texts.addWidget(self.update_status)
        row.addLayout(texts, 1)
        col.addLayout(row)
        col.addWidget(self._line())
        self.notes_head = QHBoxLayout()
        self.notes_heading = heading("")
        self.notes_head.addWidget(self.notes_heading)
        self.notes_head.addStretch()
        self.notes_btn = LinkButton(self.tr("Release notes"))
        self.notes_btn.setIcon(theme.icon("globe", color=theme.ACCENT, active=theme.ACCENT))
        self.notes_btn.clicked.connect(lambda: self.updates.latest and QDesktopServices.openUrl(QUrl(self.updates.latest.url)))
        self.notes_head.addWidget(self.notes_btn)
        col.addLayout(self.notes_head)
        self.notes = QVBoxLayout()
        self.notes.setSpacing(6)
        col.addLayout(self.notes)
        col.addStretch()
        col.addWidget(self._line())
        auto = QHBoxLayout()
        auto_label = QLabel(self.tr("Check for updates once a day"))
        auto_label.setWordWrap(True)
        auto.addWidget(auto_label, 1)
        self.update_check = Switch()
        self.update_check.setToolTip(self.tr("Asks GitHub for the latest release. Nothing else is sent."))
        self.update_check.setChecked(settings.load().get("update_check", True))
        self.update_check.toggled.connect(self._toggle_update_check)
        auto.addWidget(self.update_check)
        col.addLayout(auto)
        self.update_btn = QPushButton()  # check, update or restart, whichever comes next
        self.update_btn.clicked.connect(self._update_clicked)
        col.addWidget(self.update_btn)
        return card

    def _show_updates(self):
        u = self.updates
        latest = u.latest.version if u.latest else None
        title, icon, tint = self.tr("Updates"), "history", theme.MUTED
        if u.checking:
            text = self.tr("Checking for updates…")
            title = self.tr("Checking…")
        elif u.updating:
            text = self.tr("Updating…")
            title = text
        elif u.installed:
            text = self.tr("G502 Hub {version} is installed. Restart G502 Hub to use it.").format(version=latest)
            title, icon, tint = self.tr("Ready to restart"), "play", theme.OK
        elif u.update_error:
            text = self.tr("Couldn't update: {error}").format(error=u.update_error)
            title, icon, tint = self.tr("The update didn't go through"), "off", theme.DANGER
        elif u.available:
            text = self.tr("G502 Hub {version} is out (you have {current}).").format(version=latest, current=about.VERSION)
            if u.kind == "package":
                text += " " + self.tr("Update it with your package manager or AUR helper, e.g. yay -Syu.")
            elif u.kind == "deb":
                text += " " + self.tr("Get the new .deb under What's new and install it like the last one.")
            elif u.kind == "source":
                text += " " + self.tr("Run git pull in {path} to update.").format(path=u.root)
            title, icon, tint = self.tr("{version} is out").format(version=latest), "history", theme.ACCENT
        elif u.error:
            text = self.tr("Couldn't check for updates: {error}").format(error=u.error)
            title, icon, tint = self.tr("Couldn't check"), "off", theme.AMBER
        elif u.latest:
            text = self.tr("G502 Hub {version} is the latest version.").format(version=about.VERSION)
            title, icon, tint = self.tr("You're up to date"), "shield", theme.OK
        else:
            text = self.tr("You have G502 Hub {version}.").format(version=about.VERSION)
        checked = settings.load().get("update_checked_at")
        if checked and not (u.checking or u.updating or u.available or u.installed):
            when = time.localtime(checked)
            if time.strftime("%Y%m%d", when) == time.strftime("%Y%m%d"):
                text += " " + self.tr("Checked today at {time}.").format(time=time.strftime("%H:%M", when))
        self.update_title.setText(title)
        self.update_status.setText(text)
        c = QColor(tint)
        self.update_icon.setStyleSheet(f"background: rgba({c.red()}, {c.green()}, {c.blue()}, 40); border-radius: 19px;")
        self.update_icon.setPixmap(theme.icon(icon, color=tint, active=tint, size=18).pixmap(18, 18))
        if u.installed:
            self.update_btn.setText(self.tr("Restart now"))
        elif u.available and u.kind == "script":
            self.update_btn.setText(self.tr("Update now"))
        else:
            self.update_btn.setText(self.tr("Check now"))
        self.update_btn.setObjectName("Primary" if u.installed or (u.available and u.kind == "script") else "")
        self.update_btn.style().unpolish(self.update_btn)
        self.update_btn.style().polish(self.update_btn)
        self.update_btn.setEnabled(not (u.checking or u.updating))
        self.notes_btn.setVisible(u.available)
        # what's new: in the release that's out, or in this one once a check said it's the latest
        notes = u.latest.notes if u.latest and getattr(u.latest, "notes", None) else ()
        while self.notes.count():
            item = self.notes.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        self.notes_heading.setText(self.tr("New in {version}").format(version=latest).upper() if notes else "")
        for line in notes:
            row = QLabel(f"•  {line}")
            row.setWordWrap(True)
            self.notes.addWidget(row)
        chip = (self.tr("{version} is out").format(version=latest), "NewChip") if u.available else \
            (self.tr("Up to date"), "OkChip") if u.latest and not u.error else ("", "")
        self.status_chip.setText(chip[0].upper())
        self.status_chip.setObjectName(chip[1])
        self.status_chip.setVisible(bool(chip[0]))
        self.status_chip.style().unpolish(self.status_chip)
        self.status_chip.style().polish(self.status_chip)

    def _update_clicked(self):
        u = self.updates
        if u.installed:
            if self.restart_app:
                self.restart_app()
        elif u.available and u.kind == "script":
            u.install()
        else:
            u.check()

    def _toggle_update_check(self, on):
        settings.update(update_check=on)
        if on:
            self.updates.check_if_due()

    def _updated(self, error):
        if error is None and self.restart_app and QMessageBox.question(
                self.panel, self.tr("Restart G502 Hub?"),
                self.tr("G502 Hub {version} is installed. Restart now to use it?").format(
                    version=self.updates.latest.version)) == QMessageBox.StandardButton.Yes:
            self.restart_app()

    # ------------------------------------------------------------ this computer

    def _computer_card(self):
        card, col, head = self._card(self.tr("This computer"), "monitor")
        self.info = QGridLayout()
        self.info.setHorizontalSpacing(12)
        self.info.setVerticalSpacing(10)
        col.addLayout(self.info)
        col.addStretch()
        self.copied = muted("", "Faint")
        col.addWidget(self.copied)
        copy = QPushButton(self.tr("Copy for a bug report"))
        copy.setIcon(theme.icon("copy", color=theme.TEXT, active=theme.TEXT))
        copy.clicked.connect(self._copy)
        col.addWidget(copy)
        return card

    def _facts(self):
        """(name, value) to show: the app, the system, the mouse."""
        from PySide6 import __version__ as pyside_version
        from PySide6.QtCore import qVersion
        s = self.state
        facts = [("G502 Hub", about.VERSION), ("Python", sys.version.split()[0]),
                 ("Qt · PySide6", f"{qVersion()} · {pyside_version}")]
        try:
            facts.append((self.tr("Kernel"), os.uname().release))
        except AttributeError:
            pass
        facts.append((self.tr("Desktop"), desktop_name()))
        if s.connected:
            facts.append((self.tr("Mouse"), f"{s.name} · {connection_text(s.connection)}"))
            facts.append((self.tr("Firmware"), ", ".join(f for _, f in s.firmware)))
        else:
            facts.append((self.tr("Mouse"), self.tr("Mouse not connected")))
        return facts

    def _lines(self):
        s = self.state
        lines = system.session_info()
        if s.connected:
            lines.append(f"{s.name}, firmware {', '.join(f for _, f in s.firmware)}")
            lines.append(f"Profile format {s.info.profile_format}, {s.info.sector_count} × {s.info.sector_size} B")
        else:
            lines.append(self.tr("Mouse not connected"))
        return lines

    def refresh(self):
        while self.info.count():
            item = self.info.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for row, (name, value) in enumerate(self._facts()):
            k = QLabel(name)
            k.setObjectName("Muted")
            v = QLabel(value)
            v.setObjectName("FactValue")
            v.setWordWrap(True)
            v.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            v.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            self.info.addWidget(k, row, 0)
            self.info.addWidget(v, row, 1)
        self.info.setColumnStretch(1, 1)
        self.hero.update()

    def _copy(self):
        QGuiApplication.clipboard().setText("\n".join(self._lines()))
        self.copied.setText(self.tr("Copied. Paste it into your bug report."))

    # ------------------------------------------------------------ who made it

    def _credits_card(self):
        card, col, _ = self._card(self.tr("Credits"), "star")
        made = QVBoxLayout()
        made.setSpacing(4)
        made.addWidget(muted(self.tr("Made by"), "Faint"))
        name = QLabel(about.AUTHOR)
        name.setObjectName("AuthorName")
        made.addWidget(name)
        col.addLayout(made)
        for label, url in about.author_links():
            link = LinkButton(label)
            link.setObjectName("PlainLink")
            kind = "code" if label.startswith("github.com") else "linkedin" if label == "LinkedIn" else "globe"
            link.setIcon(theme.icon(kind, color=theme.MUTED, active=theme.TEXT))
            link.setToolTip(url)
            link.clicked.connect(lambda _=False, u=url: QDesktopServices.openUrl(QUrl(u)))
            col.addWidget(link)
        col.addWidget(self._line())
        col.addWidget(heading(self.tr("Built on the work of")))
        chips = QGridLayout()
        chips.setSpacing(6)
        for i, (name, url) in enumerate(about.CREDITS):
            b = QPushButton(name)
            b.setObjectName("CreditChip")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setToolTip(url)
            b.clicked.connect(lambda _=False, u=url: QDesktopServices.openUrl(QUrl(u)))
            chips.addWidget(b, i // 2, i % 2)
        col.addLayout(chips)
        col.addStretch()
        return card
