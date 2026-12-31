"""Main window: top bar, navigation rail, mouse view and page panels."""

import os
import sys
import time

from PySide6.QtCore import QCoreApplication, QPoint, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QColor, QDesktopServices, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (QApplication, QButtonGroup, QFrame, QHBoxLayout, QLabel,
                               QMainWindow, QMenu, QPushButton, QSizePolicy, QStackedWidget, QSystemTrayIcon,
                               QVBoxLayout, QWidget)

from .. import about, settings
from ..device import saved_leds
from ..keylabels import KeyLabels
from . import system, theme
from .chrome import (Backdrop, BatteryPill, DeviceCard, DeviceChip, HelpButton, Mark, Menu, ProfilePill, RailButton,
                     RailMarker, Readout, Toast, UpdatePill, app_icon, battery_icon, battery_text, connection_text,
                     panel_is_dark, tray_icon)
from ..rules import ANY_GAME, Rule
from .i18n import setup_translation
from .live import LiveLighting, effect_name
from .lua_engine import LuaEngine
from .macro_engine import MacroEngine
from .mouse_view import MouseView
from .pages.about import AboutPage
from .pages.assignments import AssignmentsPage
from .pages.games import GamesPage
from .pages.lighting import LightingPage
from .pages.macros import MacrosPage
from .pages.profiles import ProfilesPage
from .pages.scripts import ScriptsPage
from .pages.sensitivity import SensitivityPage
from .pages.settings import SettingsPage
from .rules_engine import RulesEngine
from .widgets import ElideLabel, plain
from .state import MouseState
from .tour import Step, Tour
from .updates import Updates

STATUS_CLEAR_MS = {"ok": 5000, "info": 12000}
LED_RESYNC_S = 15 * 60  # the picture's color cycle and the mouse's drift apart this slowly  # errors and work in progress stay until replaced

# The rail, top to bottom. What's saved in the profile comes first, Lighting third, so a mouse
# without lights loses it without moving the others; then what the app does while it runs; then
# the app itself, pinned to the bottom.
RAIL = (ProfilesPage, SensitivityPage, AssignmentsPage, LightingPage, MacrosPage, ScriptsPage, GamesPage, SettingsPage,
        AboutPage)
FIRST_PAGE = SensitivityPage  # what the window opens on: a page with the mouse in it
RAIL_DIVIDER_AFTER = LightingPage
RAIL_BOTTOM = (SettingsPage, AboutPage)
MENU_PROFILES = 8  # computer profiles listed in the top bar's menu; the rest are on the Profiles page
RAIL_COMPACT_BELOW = 720  # a window this low gets shorter rail buttons
PANEL_WIDTH = 440  # the settings column


class Searching(QWidget):
    """The mouse, dark, inside a searching pulse; a moon on it while a wireless one sleeps."""

    def __init__(self, view=None):
        super().__init__()
        self.view = view
        self.asleep = False
        self.setFixedSize(320, 320)

    def paintEvent(self, _):
        from PySide6.QtCore import QPointF, QRectF
        from PySide6.QtGui import QColor, QPainter, QPen
        from .chrome import dot, glow
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        c = QPointF(160, 160)
        tint = theme.FAINT if self.asleep else theme.ACCENT
        for r, alpha in ((159, 0.10), (123, 0.18), (87, 0.30)):
            col = QColor(tint)
            col.setAlphaF(alpha)
            p.setPen(QPen(col, 1))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(c, r, r)
        if not self.asleep:
            pen = QPen(QColor(theme.ACCENT), 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            p.drawArc(QRectF(c.x() - 123, c.y() - 123, 246, 246), 90 * 16, -70 * 16)
        skin = self.view.skin if self.view is not None else None
        if skin is not None and skin.ready:
            w, h = skin.photo.size
            scale = 234 / h
            p.save()
            p.setOpacity(0.45 if self.asleep else 0.55)
            p.translate(c.x() - w * scale / 2, c.y() - h * scale / 2)
            p.scale(scale, scale)
            p.drawImage(0, 0, skin.base)
            p.restore()
        else:
            p.drawPixmap(136, 136, theme.icon("assignments", color=theme.FAINT, size=48).pixmap(48, 48))
        if self.asleep:
            moon = QPointF(232, 70)
            glow(p, moon, 40, theme.MUTED, 0.25)
            p.setPen(QPen(QColor(theme.BORDER), 1))
            p.setBrush(QColor("#151821"))
            p.drawEllipse(moon, 28, 28)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(theme.TEXT))
            p.drawEllipse(moon, 11, 11)
            p.setBrush(QColor("#151821"))
            p.drawEllipse(QPointF(moon.x() + 6, moon.y() - 5), 10, 10)


class Placeholder(QWidget):
    """What the window shows until a mouse is connected, or while a wireless one sleeps."""

    def __init__(self, view=None):
        super().__init__()
        col = QVBoxLayout(self)
        col.setSpacing(0)
        col.addStretch()
        self.art = Searching(view)
        col.addWidget(self.art, 0, Qt.AlignmentFlag.AlignHCenter)
        col.addSpacing(20)
        self.title = QLabel(self.tr("Connect your mouse"))
        self.title.setObjectName("EmptyTitle")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col.addWidget(self.title)
        col.addSpacing(10)
        self.hint = QLabel(self.tr("Plug in its cable or its receiver. A wireless mouse may need a nudge to wake up."))
        self.hint.setObjectName("Lead")
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint.setWordWrap(True)
        col.addWidget(self.hint)
        col.addSpacing(8)
        self.detail = QLabel(self.tr("Looking for the mouse…"))
        self.detail.setObjectName("Faint")
        self.detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.detail.setWordWrap(True)
        col.addWidget(self.detail)
        col.addSpacing(18)
        from .. import device
        self.models = QWidget()  # the mice it knows: the G502s, then the Proteus ones on a second row
        rows = QVBoxLayout(self.models)
        rows.setContentsMargins(0, 0, 0, 0)
        rows.setSpacing(6)
        for proteus in (False, True):
            chips = QHBoxLayout()
            chips.setSpacing(6)
            chips.addStretch()
            for m in device.ALL_MODELS:
                if ("Proteus" in m.name) == proteus:
                    chip = QLabel(m.name.removeprefix("G502 ") if proteus else m.name)
                    chip.setObjectName("ModelChip")
                    chips.addWidget(chip)
            chips.addStretch()
            rows.addLayout(chips)
        col.addWidget(self.models)
        self.last_seen = QLabel()
        self.last_seen.setObjectName("ModelChip")
        self.last_seen.hide()
        col.addWidget(self.last_seen, 0, Qt.AlignmentFlag.AlignHCenter)
        col.addSpacing(28)
        self.help = QFrame()
        self.help.setObjectName("HelpCard")
        self.help.setFixedWidth(580)  # a known width, so its wrapped lines get their height
        row = QHBoxLayout(self.help)
        row.setContentsMargins(18, 16, 16, 16)
        row.setSpacing(16)
        icon = QLabel()
        icon.setObjectName("WarnTile")
        icon.setFixedSize(40, 40)
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        icon.setPixmap(theme.icon("plug-zap", color=theme.AMBER, active=theme.AMBER, size=18).pixmap(18, 18))
        row.addWidget(icon)
        texts = QVBoxLayout()
        texts.setSpacing(3)
        q = QLabel(self.tr("Plugged in but not showing up?"))
        q.setObjectName("CardTitle")
        q.setStyleSheet("font-size: 14px;")
        texts.addWidget(q)
        self.why = why = QLabel(self.tr("Linux needs a device rule before G502 Hub can open the mouse."))
        why.setObjectName("Muted")
        why.setWordWrap(True)
        texts.addWidget(why)
        row.addLayout(texts, 1)
        self.fix = QPushButton(self.tr("Allow access"))
        self.fix.setObjectName("Primary")
        self.fix.setToolTip(self.tr("Installs the device rule. It asks for your password."))
        self.fix.setIcon(theme.icon("shield", color=theme.INK, active=theme.INK))
        row.addWidget(self.fix)
        self.help.hide()
        holder = QHBoxLayout()  # centered by stretches, so the card gets the height its wrapped lines need
        holder.addStretch()
        holder.addWidget(self.help)
        holder.addStretch()
        col.addLayout(holder)
        # the fix button shows and hides with the card
        self.fix.setVisible = lambda on, _set=self.help.setVisible: _set(on)
        col.addStretch()
        col.setContentsMargins(48, 0, 48, 40)

    def show_asleep(self, model, battery=None, since=None):
        """A wireless mouse that went to sleep: say so, and what it had left."""
        asleep = model is not None
        self.art.asleep = asleep
        self.art.update()
        self.models.setVisible(not asleep)
        self.detail.setVisible(not asleep)
        if asleep:
            self.help.hide()  # it's there, just sleeping
        if asleep:
            self.title.setText(self.tr("Your {model} is asleep").format(model=model))
            self.hint.setText(self.tr("Move it or click a button to wake it up. Everything you set is saved on the mouse."))
            if battery is not None:
                minutes = max(0, round((time.time() - since) / 60)) if since else 0
                self.last_seen.setText(self.tr("{percent} % when it went to sleep, {minutes} min ago").format(
                    percent=battery[0], minutes=minutes))
            self.last_seen.setVisible(battery is not None)
        else:
            self.title.setText(self.tr("Connect your mouse"))
            self.hint.setText(self.tr("Plug in its cable or its receiver. A wireless mouse may need a nudge to wake up."))
            self.last_seen.hide()


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        # A new install has no settings file yet: that's when the tour shows by itself
        self._first_run = not settings.PATH.exists()
        self._tour = None
        self.setWindowTitle("G502 Hub")
        self.resize(1280, 800)
        self.setMinimumSize(980, 640)
        self.state = MouseState()
        self.live = LiveLighting(self.state)
        self.rules = RulesEngine(self.state, self.live)
        self.keylabels = KeyLabels()
        self.macros = MacroEngine(self.state, self.keylabels)
        self.lua = LuaEngine(self.state, self.macros)
        self.view = MouseView()
        self.updates = Updates(self)
        self._shown_profile = None  # its key (MouseState.active_key)
        self._resumed = False

        # the rail runs the whole height, the mark at its top; the top bar and the pages sit beside it
        root = self.backdrop = Backdrop()
        self.setCentralWidget(root)
        frame = QHBoxLayout(root)
        frame.setContentsMargins(0, 0, 0, 0)
        frame.setSpacing(0)
        col = QVBoxLayout()
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(self._top_bar())
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        col.addLayout(body, 1)

        self._page_extra = {ProfilesPage: (self.macros, self.rules), AssignmentsPage: (self.macros,), LightingPage: (self.live,), MacrosPage: (self.macros,),
                            GamesPage: (self.rules,), ScriptsPage: (self.lua,), SettingsPage: (self.updates,), AboutPage: (self.updates,)}
        # Pages are built the first time they open: most of the window's memory, and the app often
        # runs for days in the tray without opening them
        self.pages = [None] * len(RAIL)
        bottom = set(RAIL_BOTTOM)  # pinned to the bottom of the rail, like G HUB's gear
        divider_after = RAIL_DIVIDER_AFTER

        rail = self.rail = QWidget()
        rail.setObjectName("Rail")
        rail.setFixedWidth(96)
        rail_col = QVBoxLayout(rail)
        rail_col.setContentsMargins(4, 16, 4, 14)  # the mark centered on the top bar's height
        rail_col.setSpacing(4)
        rail_col.addWidget(Mark(), 0, Qt.AlignmentFlag.AlignHCenter)
        rail_col.addSpacing(16)
        self.rail_group = QButtonGroup(self)
        bottom_buttons = []
        for i, kind in enumerate(RAIL):
            b = RailButton(kind.rail_title().replace("&", "&&"), kind.icon)  # a lone & would mark a shortcut key
            self.rail_group.addButton(b, i)
            if kind in bottom:
                bottom_buttons.append(b)
            else:
                rail_col.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)
            if kind is divider_after:
                line = QFrame()
                line.setFixedSize(32, 1)
                line.setStyleSheet(f"background: {theme.BORDER};")
                rail_col.addSpacing(4)
                rail_col.addWidget(line, 0, Qt.AlignmentFlag.AlignHCenter)
                rail_col.addSpacing(4)
        rail_col.addStretch()
        for b in bottom_buttons:
            rail_col.addWidget(b, 0, Qt.AlignmentFlag.AlignHCenter)
        self.rail_marker = RailMarker(rail)
        frame.addWidget(rail)
        frame.addLayout(col, 1)

        # G HUB layout: section rail, then the settings panel, then the device
        self.side = QStackedWidget()
        self.side.setObjectName("SidePanel")
        self.side.setFixedWidth(PANEL_WIDTH)
        for _ in RAIL:
            self.side.addWidget(QWidget())  # until the page is built
        body.addWidget(self.side)

        self.placeholder = Placeholder(self.view)
        self.center = QStackedWidget()
        self.center.setObjectName("Stage")
        self.center.addWidget(self.placeholder)
        self.center.addWidget(self.view)
        body.addWidget(self.center, 1)
        self.backdrop.stage = self.center
        self.toast = Toast(self.backdrop)

        self.rail_group.idClicked.connect(self.show_page)
        self._shortcuts = []
        for n in range(1, len(self.pages) + 1):  # Ctrl+1… opens the nth page shown in the rail
            shortcut = QShortcut(QKeySequence(f"Ctrl+{n}"), self)
            shortcut.activated.connect(lambda n=n: self._rail_shortcut(n))
            self._shortcuts.append(shortcut)
        self._name_rail()
        self._status_timer = QTimer(self, singleShot=True, timeout=self._clear_status)
        self.view.clicked.connect(lambda key: self.page is not None and self.page.on_view_click(key))
        self.state.loaded.connect(self._loaded)
        self.state.activeChanged.connect(self._active_changed)
        self.state.profileEdited.connect(self._profile_edited)
        self.state.status.connect(self._status)
        self.state.connectedChanged.connect(self._connected)
        self.state.ledsSynced.connect(lambda: self.view.set_epochs(self.state.led_epoch))
        self.state.batteryChanged.connect(self._show_battery)
        self.live.colors.connect(self.view.set_live)
        self.live.colors.connect(self._live_notes)
        self._live_color_at = 0.0
        self._live_color = None  # the logo's color while a live effect or a rule drives the lights
        self._light_timer = QTimer(self, singleShot=True, interval=300, timeout=self._sync_light)
        self.live.colors.connect(self._live_light)
        self.live.status.connect(self._status)
        self.live.runningChanged.connect(self._live_changed)
        self.tray = self._make_tray()
        self.rules.start()
        self.placeholder.fix.clicked.connect(self._fix_permissions)
        self.restarting = False
        self.updates.changed.connect(self._update_found)
        self.updates.changed.connect(self._show_update_signs)
        QTimer.singleShot(15_000, self.updates.check_if_due)  # once startup has settled
        self._update_timer = QTimer(self, interval=3_600_000, timeout=self.updates.check_if_due)
        self._update_timer.start()  # the app can run in the tray for days
        self.rail_group.button(RAIL.index(FIRST_PAGE)).setChecked(True)
        self.side.setCurrentIndex(RAIL.index(FIRST_PAGE))  # built when the window first shows
        self._connected(False)
        self.state.start()
        self._warn_ratbagd()

    def _top_bar(self):
        """The mouse on the left, the profile in the middle (as in G HUB), what it's doing on the right."""
        bar = QWidget()
        bar.setObjectName("TopBar")
        bar.setFixedHeight(72)
        row = QHBoxLayout(bar)
        row.setContentsMargins(32, 0, 20, 0)  # the chip lines up with the page's title below it
        left = QHBoxLayout()
        self.device_chip = DeviceChip()
        self.device_chip.setToolTip(self.tr("The mouse, and how it's connected"))
        self.device_chip.clicked.connect(self._device_menu)
        left.addWidget(self.device_chip)
        left.addStretch()
        row.addLayout(left, 1)
        self.profile_box = ProfilePill()
        self.profile_box.setToolTip(self.tr("The profile in use"))
        self.profile_box.clicked.connect(self._profile_menu)
        row.addWidget(self.profile_box)
        right = QHBoxLayout()
        right.setSpacing(10)
        right.addStretch(1)
        self.status_icon = QLabel()  # ✓ saved, ! a problem, just before the words
        self.status_icon.setFixedSize(16, 16)
        self.status_icon.hide()
        status = QHBoxLayout()
        status.setSpacing(6)
        status.addWidget(self.status_icon)
        self.status_label = ElideLabel()  # as wide as its text, shorter (with "…") when there's no room
        self.status_label.setObjectName("Status")
        self.status_label.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        status.addWidget(self.status_label)
        right.addLayout(status)
        right.addSpacing(6)
        self.live_dpi = Readout()
        self.live_dpi.hide()
        right.addWidget(self.live_dpi)
        self.battery = BatteryPill()
        self.battery.hide()
        right.addWidget(self.battery)
        self.update_pill = UpdatePill()
        self.update_pill.setToolTip(self.tr("See what's new and how to update"))
        self.update_pill.clicked.connect(lambda: self.open_page(AboutPage))
        self.update_pill.hide()
        right.addWidget(self.update_pill)
        self.help_btn = HelpButton()
        self.help_btn.setToolTip(self.tr("Help"))
        self.help_btn.clicked.connect(self._help_menu)
        right.addWidget(self.help_btn)
        row.addLayout(right, 1)
        return bar

    def _popup(self, menu, widget, align_right=False):
        """Open a menu just under a top-bar control."""
        menu.adjustSize()
        x = widget.width() - menu.sizeHint().width() if align_right else 0
        menu.popup(widget.mapToGlobal(QPoint(x, widget.height() + 6)))
        self._menu = menu  # kept until the next one

    def _profile_menu(self):
        s = self.state
        menu = Menu(self)
        menu.caption(self.tr("On the mouse"))
        entries = s.directory.entries if s.directory else []
        for n, (profile, entry) in enumerate(zip(s.profiles, entries), 1):
            name = profile.label or self.tr("Profile {n}").format(n=n)
            cycle = self.tr("In the G9 cycle") if entry.enabled else self.tr("Not in the G9 cycle")
            sub = self.tr("{cycle} · {hz} Hz").format(cycle=cycle, hz=profile.report_rate_hz)
            menu.row(f"{n} · {name}", lambda n=n: s.activate(n), sub=sub, color=self._profile_color(profile),
                     checked=n == s.active_slot)
        mine = s.computer_profiles() if s.host_buttons else []
        if mine:
            menu.caption(self.tr("On this computer"))
            shown = mine[:MENU_PROFILES]
            if s.computer_id and s.computer_id not in [item.id for item in shown]:
                shown[-1:] = [s.computer.get(s.computer_id)]  # the one in use always shows
            for item in shown:
                menu.row(s.name_of(item.id), lambda key=item.id: s.activate(key),
                         color=self._profile_color(item.profile), checked=item.id == s.computer_id)
            if len(mine) > len(shown):
                menu.row(self.tr("{count} more…").format(count=len(mine) - len(shown)), lambda: self.open_page(ProfilesPage))
        menu.addSeparator()
        menu.row(self.tr("Manage profiles"), lambda: self.open_page(ProfilesPage), icon="profiles")
        self._popup(menu, self.profile_box)

    def _profile_color(self, profile):
        """The color a profile shows on the mouse's logo: the one its dot wears in menus and pills."""
        if not self.state.zones or not profile.leds:
            return theme.ACCENT
        led = profile.leds[-1]
        if led.effect in (0x01, 0x0A) and any(led.color):
            return "#" + bytes(led.color).hex()
        return theme.ACCENT

    def _device_menu(self):
        s = self.state
        if not s.connected:
            return
        menu = Menu(self)
        fw = ", ".join(f for _, f in s.firmware)
        facts = [(self.tr("Firmware"), fw),
                 (self.tr("Onboard memory"), self.tr("Format {format} · {count} profiles").format(
                     format=s.info.profile_format, count=len(s.profiles)))]
        menu.widget(DeviceCard(s.model, (s.connection, self._connection_line()), s.battery, facts))
        menu.addSeparator()
        menu.row(self.tr("Back up the mouse now"), self._backup_now, icon="shield")
        menu.row(self.tr("Restore a backup…"), lambda: (self.open_page(ProfilesPage),
                                                        self.page_of(ProfilesPage)._restore()), icon="history")
        menu.row(self.tr("Open the backups folder"), lambda: self.page_of(ProfilesPage)._open_folder(), icon="folder")
        menu.addSeparator()
        menu.row(self.tr("Copy details for a bug report"),
                 lambda: (self.page_of(AboutPage)._copy(),
                          self._status("ok", self.tr("Copied. Paste it into your bug report."))), icon="copy")
        self._popup(menu, self.device_chip)

    def _backup_now(self):
        self._status("busy", self.tr("Backing up…"))
        self.state.backup_now(lambda path, e: self._status("error", self.tr("Backup failed: {error}").format(error=e))
                              if e else self._status("ok", self.tr("Saved a backup of the mouse")))

    def _help_menu(self):
        menu = Menu(self)
        tour = menu.row(self.tr("Take the tour"), self.start_tour, icon="play")
        tour.setEnabled(self.state.connected)
        if about.repo_url():
            menu.row(self.tr("Report a bug"), lambda: QDesktopServices.openUrl(QUrl(about.repo_url() + "/issues")),
                     icon="bug")
        menu.row(self.tr("Website and guides"), lambda: QDesktopServices.openUrl(QUrl(about.SITE)), icon="globe")
        menu.addSeparator()
        menu.row(self.tr("About G502 Hub"), lambda: self.open_page(AboutPage), icon="about")
        self._popup(menu, self.help_btn, align_right=True)

    def _connection_line(self):
        s = self.state
        return self.tr("{connection} · onboard memory").format(connection=connection_text(s.connection))

    @property
    def page(self):
        """The page shown, or None before it's been built."""
        return self.pages[self.side.currentIndex()]

    def page_at(self, i):
        """The page at rail position i, built (and wired to the window) the first time it's asked for."""
        page = self.pages[i]
        if page is None:
            kind = RAIL[i]
            page = self.pages[i] = kind(self.state, self.view, self.keylabels, *self._page_extra.get(kind, ()))
            current = self.side.currentIndex()
            stub = self.side.widget(i)
            self.side.insertWidget(i, page.panel)
            self.side.removeWidget(stub)
            stub.deleteLater()
            self.side.setCurrentIndex(current)
            if page.center is not None:
                self.center.addWidget(page.center)
            self._wire(page, i)
        return page

    def page_of(self, kind):
        return self.page_at(RAIL.index(kind))

    def _wire(self, page, i):
        """What a page asks of the window."""
        if isinstance(page, ProfilesPage):
            page.open_editor = page.computer.open_editor = lambda: self.open_page(SensitivityPage)
            page.computer.toast = self.toast.show_message
            page.computer.new_rule = self._new_rule_for
        if isinstance(page, (MacrosPage, GamesPage)):
            page.toast = self.toast.show_message
        if isinstance(page, MacrosPage):
            page.close_toast = self.toast.dismiss
        if isinstance(page, SensitivityPage):  # a dot on its rail button while changes wait for Apply
            page.on_pending = lambda on, b=self.rail_group.button(i): (setattr(b, "badge", on), b.update())
        if isinstance(page, AssignmentsPage):
            page.open_macros = lambda: self.open_page(MacrosPage)
        if isinstance(page, SettingsPage):
            page.restart_app = self.restart
            page.show_tour = self.start_tour
            page.open_about = lambda: self.open_page(AboutPage)
        if isinstance(page, AboutPage):
            page.restart_app = self.restart

    def _new_rule_for(self, key):
        """A new rule that switches to a computer profile, ready to say when."""
        self.open_page(GamesPage)
        self.page.edit(Rule(self.state.name_of(key), "game", ANY_GAME, profile=key), new=True)

    def show_page(self, i):
        self.page_at(i)
        self.side.setCurrentIndex(i)
        self.rail_marker.follow(self.rail_group.button(i))
        self._sync_center()
        if self.state.connected or not self.page.needs_mouse:
            self.page.activate()

    def open_page(self, page_type):
        i = RAIL.index(page_type)
        self.rail_group.button(i).setChecked(True)
        self.show_page(i)

    def _sync_center(self):
        """With no mouse, only Settings and About open; the other pages wait for it."""
        kind, page = RAIL[self.side.currentIndex()], self.page
        center = page.center if page is not None else None
        usable = self.state.connected or not kind.needs_mouse
        self.side.setVisible(usable and not kind.full)
        if self.state.connected:
            self.center.setCurrentWidget(center or self.view)
        elif usable and center is not None:
            self.center.setCurrentWidget(center)  # About doesn't need the mouse
        else:
            self.center.setCurrentWidget(self.placeholder)
        self._sync_light()

    def _live_light(self, colors):
        """A live effect or a rule streams the lights' colors: the room takes the logo's, a few
        times a second at most (the backdrop is redrawn for each)."""
        logo = colors.get(1) or colors.get(0)
        color = logo.name() if logo is not None and logo.value() > 30 else None
        if color == self._live_color:
            return
        if color is not None and self._live_color is not None:
            # every change redraws the room: follow the live colors loosely, at most every 2 s
            a, b = QColor(color), QColor(self._live_color)
            near = abs(a.red() - b.red()) + abs(a.green() - b.green()) + abs(a.blue() - b.blue()) < 60
            if near or time.monotonic() - self._live_color_at < 2.0:
                return
        self._live_color, self._live_color_at = color, time.monotonic()
        if not self._light_timer.isActive():
            self._light_timer.start()

    def _live_notes(self, colors):
        """Under each light's name on the picture, what the live effect makes it follow."""
        from .live import EFFECT_NAMES, effect_name
        from .pages.lighting import SCREEN_AREAS
        kind = self.live.active
        notes = {}
        if colors and kind == "screen":
            areas = dict(SCREEN_AREAS)
            o = self.live.options["screen"]
            notes = {zone: QCoreApplication.translate("LightingPage", areas[o[key]])
                     for zone, key in ((0, "dpi_area"), (1, "logo_area")) if o.get(key) in areas}
        elif colors and kind:
            from ..rules import LIGHTING
            name = (effect_name(kind) if kind in EFFECT_NAMES else
                    QCoreApplication.translate("GamesPage", LIGHTING[kind]) if kind in LIGHTING else "")
            notes = {zone: name for zone in colors}
        self.view.set_notes(notes)

    def _sync_light(self):
        """The room light: the color the mouse's logo shows, around the mouse; a wash elsewhere."""
        s = self.state
        profile = s.profile() if s.connected else None
        color = self._profile_color(profile) if profile is not None else theme.ACCENT
        if self._live_color and s.zones:
            color = self._live_color
        on_mouse = self.center.currentWidget() is self.view
        self.backdrop.set_scene("mouse" if on_mouse else "page", color, 1.0 if s.zones else 0.75)
        self.view.set_ambient(color if s.zones else None)
        if profile is not None and s.zones and not isinstance(self.page, LightingPage):
            self.view.set_leds(saved_leds(profile, s.zones))  # lit as it is, on every page

    def _rail_buttons(self):
        """The rail's buttons that are shown, top to bottom (Lighting is hidden on a mouse without lights)."""
        return [self.rail_group.button(i) for i in range(len(self.pages)) if not self.rail_group.button(i).isHidden()]

    def _rail_shortcut(self, n):
        buttons = self._rail_buttons()
        if n <= len(buttons) and buttons[n - 1].isEnabled():
            buttons[n - 1].click()

    def _name_rail(self):
        for n, b in enumerate(self._rail_buttons(), 1):
            name = RAIL[self.rail_group.id(b)].rail_title().replace("&", "&&").capitalize()
            b.setToolTip(self.tr("{page}  (Ctrl+{n})").format(page=name, n=n))

    # ------------------------------------------------------------ state signals

    def _loaded(self):
        s = self.state
        self.view.set_layout(s.positions, bool(s.zones), s.photo, s.model)
        self._show_lighting(bool(s.zones))
        self.live.mouse_loaded()
        self._fill_profile_box()
        self._shown_profile = self.state.active_key
        self._sync_center()
        if self.page is not None:
            self.page.activate()
        if not self._resumed:
            self._resumed = True
            self.live.resume()
            self.macros.sync()
            self.lua.sync()
        if self._first_run and self._tour is None and not settings.load().get("tour_done"):
            if self.isVisible():
                QTimer.singleShot(400, self.start_tour)  # once the window has its size and the page its data
            else:
                self._tour_pending = True  # started in the tray: wait until the window is opened

    def _active_changed(self):
        self._show_osd()
        self._fill_profile_box()
        self._sync_light()
        if self.state.active_key != self._shown_profile:
            self._shown_profile = self.state.active_key
            if self.page is not None:
                self.page.reset()
        elif self.page is not None:
            self.page.refresh()

    def _profile_edited(self, slot):
        if self.page is not None and (slot == self.state.active_key or isinstance(self.page, (ProfilesPage, ScriptsPage))):
            self.page.refresh()
        self._fill_profile_box()
        self._sync_light()

    def _connected(self, connected):
        s = self.state
        if connected:
            self.device_chip.show_mouse(s.model, self._connection_line(), s.connection, "ok")
        else:
            self.live_dpi.hide()
        if not connected and self._tour is not None:
            self._tour.cancel()
        self.device_chip.setEnabled(connected)
        self._show_battery()
        self._show_away()
        for i, kind in enumerate(RAIL):
            self.rail_group.button(i).setEnabled(connected or not kind.needs_mouse)
        checked = self.rail_group.checkedButton()
        self.rail_marker.follow(checked if checked is not None and checked.isEnabled() else None, animate=False)
        self.profile_box.setVisible(connected)
        self.status_label.setVisible(connected)  # with no mouse, the middle of the window says why
        self.status_icon.setVisible(connected and not self.status_icon.isHidden())
        self._sync_center()

    def _show_away(self):
        """No mouse, or a wireless one asleep: the top bar and the middle of the window say which."""
        s = self.state
        if s.connected:
            return
        self._show_tray(reread=False)
        if s.asleep:
            kind = s.connection if s.connection != "cable" else "wireless"  # asleep: on a receiver
            self.device_chip.show_mouse(s.asleep, self.tr("{connection} · asleep").format(
                connection=connection_text(kind)), kind, "asleep")
            from .. import device
            model = next((m for m in device.ALL_MODELS if m.name == s.asleep), None)
            if model is not None and self.view.model != model.name:
                self.view.set_layout(model.positions, False, model.photo, model.name)  # its own picture
            if s.battery is not None:
                self.battery.show_battery(*s.battery)  # as it was when it went to sleep
                self.battery.show()
        else:
            self.device_chip.show_mouse(self.tr("No mouse"), self.tr("Looking for your mouse…"), "cable", "none")
        self.placeholder.show_asleep(s.asleep, s.battery, s.asleep_since)

    def _show_lighting(self, has_lights):
        """A mouse without RGB (the G502 X) gets no lighting page or live lighting."""
        lighting = RAIL.index(LightingPage)
        self.rail_group.button(lighting).setVisible(has_lights)
        self._name_rail()
        QTimer.singleShot(0, lambda: self.rail_marker.follow(self.rail_group.checkedButton(), animate=False))
        if self.tray is not None:
            self.tray_live.setVisible(has_lights)
        if not has_lights:
            if self.live.running:
                self.live.stop(remember=False)
            if self.side.currentIndex() == lighting:
                self.open_page(AssignmentsPage)

    def _show_battery(self):
        battery = self.state.battery if self.state.connected else None
        self.battery.setVisible(battery is not None)
        if battery is not None:
            self.battery.show_battery(*battery)
        self._show_tray()

    def _status(self, kind, text):
        self.status_label.setText(text)
        icon = {"ok": ("check", theme.OK), "error": ("alert", theme.DANGER)}.get(kind)
        if icon and text:
            self.status_icon.setPixmap(theme.icon(icon[0], color=icon[1], active=icon[1], size=16).pixmap(16, 16))
        self.status_icon.setVisible(bool(icon and text) and self.state.connected)  # with no mouse, the middle says it
        self.status_icon.setToolTip(plain(text))  # what it means when a narrow window leaves no room for the words
        self.status_label.setProperty("kind", kind)
        self.status_label.style().unpolish(self.status_label)
        self.status_label.style().polish(self.status_label)
        # "Saved", "Ready" and the like fade out; errors stay until something replaces them
        if kind in STATUS_CLEAR_MS:
            self._status_timer.start(STATUS_CLEAR_MS[kind])
        else:
            self._status_timer.stop()
        if not self.state.connected:
            self.placeholder.detail.setText(text)
            # the way out when Linux won't open the mouse, or can't yet (no device rule)
            self.placeholder.fix.setVisible(self.state.no_permission or system.udev_rule_status() == "missing")
            self._show_away()

    def _clear_status(self):
        self.status_label.clear()
        self.status_icon.hide()

    def _fill_profile_box(self):
        s = self.state
        profile = s.profile()
        if s.active_slot and profile is not None:
            # An unnamed profile is just "PROFILE 2", not "PROFILE 2:  PROFILE 2"
            text = (self.tr("PROFILE {n}:  {name}").format(n=s.active_slot, name=profile.label.upper())
                    if profile.label else self.tr("PROFILE {n}").format(n=s.active_slot))
            self.profile_box.show_profile(text, self._profile_color(profile))
        elif s.computer_id and profile is not None:
            self.profile_box.show_profile(s.name_of(s.computer_id).upper(), self._profile_color(profile))
        levels = [slot for slot, _ in profile.dpi_levels()] if profile else []
        if profile and s.dpi_index in levels:
            self.live_dpi.show_dpi(profile.dpi[s.dpi_index], levels.index(s.dpi_index) + 1, len(levels))
        self.live_dpi.setVisible(bool(profile and s.dpi_index in levels))

    def _warn_ratbagd(self):
        if system.process_running("ratbagd"):
            self._status("error", self.tr("ratbagd (Piper) is running and may overwrite your G-Shift layer. "
                                          "Close Piper / stop ratbagd."))

    def _show_osd(self):
        """Popup on DPI or profile changes, like G HUB's."""
        s = self.state
        now = (s.active_key, s.dpi_index)
        before, self._osd_seen = getattr(self, "_osd_seen", None), now
        if before is None or before == now or not settings.load().get("osd", True):
            return
        profile = s.profile()
        if now[0] != before[0] and s.computer_id:
            system.show_osd(s.name_of(s.computer_id))
        elif now[0] != before[0]:
            name = profile.label if profile and profile.label else self.tr("Profile {slot}").format(slot=now[0])
            system.show_osd(self.tr("{name}  ·  slot {slot}").format(name=name, slot=now[0]))
        elif profile and now[1] is not None and now[1] < 5 and profile.dpi[now[1]]:
            system.show_osd(f"{profile.dpi[now[1]]} DPI")

    # ------------------------------------------------------------ tour

    def start_tour(self):
        """Walk through the window, page by page. Needs the mouse: the pages show its settings."""
        if self._tour is not None or not self.state.connected:
            return
        self._first_run = False
        self._page_before_tour = type(self.page)
        tour = self._tour = Tour(self, self._tour_steps())
        tour.finished.connect(self._tour_finished)
        tour.destroyed.connect(lambda *_: setattr(self, "_tour", None) if self._tour is tour else None)
        tour.start()

    def _tour_finished(self, completed):
        settings.update(tour_done=True)
        self._tour = None
        self.open_page(self._page_before_tour)

    def _tour_steps(self):
        s = self.state
        has_lights = bool(s.zones)

        def page(page_type):
            return lambda: self.open_page(page_type)

        def settings_area():
            return self.center if self.page.full else self.side  # a full-width page has no side column
        steps = [
            Step(self.tr("Welcome to G502 Hub"),
                 self.tr("Set up your {model} on Linux: lighting, buttons, DPI, profiles and macros.\n\n"
                         "What you change is saved on the mouse itself, so it keeps working on any computer, "
                         "even without this app. This short tour shows where everything is.")
                 .format(model=s.model) if has_lights else
                 self.tr("Set up your {model} on Linux: buttons, DPI, profiles and macros.\n\n"
                         "What you change is saved on the mouse itself, so it keeps working on any computer, "
                         "even without this app. This short tour shows where everything is.").format(model=s.model)),
            Step(self.tr("Profiles"),
                 self.tr("Your mouse holds {n} profiles. This is the one in use: pick another here, or press "
                         "G9 on the mouse. Every page edits the profile shown here.").format(n=len(s.profiles)),
                 lambda: self.profile_box, side="below"),
        ]
        if has_lights:
            steps.append(Step(self.tr("Lighting"),
                              self.tr("Colors and effects for the DPI lights and the logo, saved on the mouse. "
                                      "Live effects follow your screen, your music or your game while the app runs."),
                              settings_area, page(LightingPage)))
        steps += [
            Step(self.tr("Buttons"),
                 self.tr("Click a button on the picture, then choose what it does on the left: a click, a key, "
                         "a media key, a DPI change or a macro. Try it now.\n\nThe G-Shift tab gives every button "
                         "a second action, used while you hold the button set to G-Shift."),
                 lambda: self.view, page(AssignmentsPage)),
            Step(self.tr("Sensitivity"),
                 self.tr("Up to 5 DPI levels: G8 and G7 step up and down through them, and the sniper level "
                         "applies while you hold G6. The top bar shows the level in use."),
                 settings_area, page(SensitivityPage)),
            Step(self.tr("Onboard profiles"),
                 self.tr("Name each profile, leave it out of the G9 cycle, copy it to another slot, save it to "
                         "a file or reset it. Backups of the mouse's memory are under the cards."),
                 lambda: self.center, page(ProfilesPage)),
            Step(self.tr("Macros"),
                 self.tr("Record keys, clicks, scrolling and waits, then put the macro on a button. Macros "
                         "saved on the mouse work anywhere; ones run by G502 Hub can also type text and repeat "
                         "while you hold the button."),
                 settings_area, page(MacrosPage)),
            Step(self.tr("Games & apps"),
                 (self.tr("Rules change the lighting or switch profile while a game, an app or a video is in "
                          "front, and switch back when it's gone.") if has_lights else
                  self.tr("Rules switch profile while a game, an app or a video is in front, and switch back "
                          "when it's gone.")),
                 settings_area, page(GamesPage)),
            Step(self.tr("Settings"),
                 self.tr("Start G502 Hub with your computer, keep it in the tray and change the language. "
                         "Updates are in About, and the ? button at the top shows this tour again."),
                 settings_area, page(SettingsPage)),
        ]
        return steps

    def _fix_permissions(self):
        self.placeholder.fix.setEnabled(False)
        self._permission_fix = system.PermissionFix(self)
        self._permission_fix.finished.connect(self._permissions_fixed)
        self._permission_fix.start()

    def _permissions_fixed(self, ok, message):
        self.placeholder.fix.setEnabled(True)
        self.placeholder.detail.setText(message)
        if ok:
            self.placeholder.fix.hide()
            self.state.load()

    # ------------------------------------------------------------ tray

    def _make_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return None
        tray = QSystemTrayIcon(self)
        menu = QMenu(self)
        menu.addAction(self.tr("Open G502 Hub"), self._show_window)
        menu.addSeparator()
        self.tray_live = QAction(self.tr("Live lighting"), self, checkable=True)
        self.tray_live.toggled.connect(self._tray_live_toggled)
        menu.addAction(self.tray_live)
        menu.addSeparator()
        menu.addAction(self.tr("Quit"), self.quit)
        tray.setContextMenu(menu)
        tray.activated.connect(lambda reason: self._show_window()
                               if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        self._show_tray(tray)
        QGuiApplication.styleHints().colorSchemeChanged.connect(lambda _: self._show_tray())  # light or dark
        tray.show()
        return tray

    def _show_tray(self, tray=None, reread=True):
        """What the tray icon says: the live effect that's on and the battery of a mouse that has one. If
        the user wants (#38), the icon itself is the battery.

        The tray is only told of something new: it fetches the icon in all its sizes again each time, and
        while the mouse is away this is called every second (reread=False: without reading that setting from
        the file, as its switch in Settings calls this too)."""
        tray = tray or self.tray
        if tray is None:
            return
        battery = self.state.battery if self.state.connected or self.state.asleep else None
        live = self.live.running
        tip = self.tr("G502 Hub · {effect} on").format(effect=effect_name(self.live.effect)) if live else "G502 Hub"
        if battery is not None:
            tip = f"{tip} · {battery_text(*battery)}"
        if reread:
            self._tray_battery = bool(settings.load().get("tray_battery"))
        as_battery = battery is not None and self._tray_battery
        says = tray, tip, battery, as_battery, panel_is_dark()
        if says == getattr(self, "_tray_says", None):
            return
        self._tray_says = says
        tray.setToolTip(tip)
        tray.setIcon(battery_icon(*battery) if as_battery else tray_icon())

    def _add_tray(self):
        """A tray turned up after G502 Hub started: put the icon in it."""
        self.tray = self._make_tray()
        if self.tray is not None:
            self.tray_live.setVisible(bool(self.state.zones))
            self._live_changed(self.live.running)

    def _show_window(self):
        self.show()
        self.raise_()
        self.activateWindow()

    def _tray_live_toggled(self, on):
        if on and not self.live.running:
            self.live.start()
        elif not on and self.live.running:
            self.live.stop()

    def _live_changed(self, running):
        if self.tray is not None:
            self.tray_live.blockSignals(True)
            self.tray_live.setChecked(running)
            self.tray_live.blockSignals(False)
            self.tray_live.setText(self.tr("Live lighting: {effect}").format(effect=effect_name(self.live.selected)))
            self._show_tray()

    def quit(self):
        self.rules.stop()
        self.lua.shutdown()
        self.macros.shutdown()
        self.live.shutdown()  # the saved lighting comes back; a live effect resumes next start
        self.state.shutdown()
        QApplication.quit()

    def _show_update_signs(self):
        """While a newer version is out: a pill in the top bar and a dot on About in the rail."""
        u = self.updates
        out = bool(u.available) and not u.installed
        if out:
            self.update_pill.setText(self.tr("{version} is out").format(version=u.latest.version).upper())
            self.update_pill.updateGeometry()
        self.update_pill.setVisible(out)
        about_button = self.rail_group.button(RAIL.index(AboutPage))
        about_button.badge = out
        about_button.update()

    def _update_found(self):
        """Say once per version that a newer one is out; Settings shows how to get it."""
        u = self.updates
        if not u.available or u.installed or settings.load().get("update_notified") == u.latest.version:
            return
        settings.update(update_notified=u.latest.version)
        text = self.tr("G502 Hub {version} is out. See About to update it.").format(version=u.latest.version)
        self._status("info", text)
        if self.tray is not None:
            self.tray.showMessage("G502 Hub", text, QSystemTrayIcon.MessageIcon.Information, 6000)

    def restart(self):
        """Quit, and have main() start a new copy (to show another language)."""
        self.restarting = True
        self.quit()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        low = self.height() < RAIL_COMPACT_BELOW
        if low != self.rail_group.button(0).compact:
            for b in self.rail_group.buttons():
                b.set_compact(low)
            QTimer.singleShot(0, lambda: self.rail_marker.follow(self.rail_group.checkedButton(), animate=False))
        if self.toast.isVisible():
            self.toast.place()

    def showEvent(self, e):
        super().showEvent(e)
        if self.page is None:  # the first time the window opens: build the page it shows
            self.show_page(self.side.currentIndex())
        self.state.sync_leds(older_than=LED_RESYNC_S)  # back from the tray: catch up with any drift
        if getattr(self, "_tour_pending", False):
            self._tour_pending = False
            QTimer.singleShot(400, self.start_tour)

    def closeEvent(self, e):
        prefs = settings.load()
        if self.tray is not None and prefs.get("close_to_tray", True):
            # Keep rules, app macros, live lighting and the DPI popup going from the tray
            e.ignore()
            self.hide()
            if not prefs.get("tray_hint_shown"):
                settings.update(tray_hint_shown=True)
                self.tray.showMessage("G502 Hub", self.tr("G502 Hub keeps running in the tray. Quit it from the "
                                                          "tray menu."), QSystemTrayIcon.MessageIcon.Information, 4000)
            return
        self.quit()
        super().closeEvent(e)


INSTANCE = f"g502-hub-{os.getuid()}"
# Started with --tray at login, G502 Hub can come up before the panel that holds the tray (#32)
TRAY_WAIT_MS = 20_000


def _wait_for_tray(window, timeout_ms=TRAY_WAIT_MS, every_ms=500):
    """Add the tray icon once a tray appears, or open the window if none does in time."""
    timer = QTimer(window, interval=every_ms)
    waited = 0

    def check():
        nonlocal waited
        waited += every_ms
        if QSystemTrayIcon.isSystemTrayAvailable():
            timer.stop()
            window._add_tray()
        elif waited >= timeout_ms:
            timer.stop()
            if not window.isVisible():  # not already opened from the app menu meanwhile
                window._show_window()

    timer.timeout.connect(check)
    timer.start()
    return timer


def _hand_over(message):
    """If G502 Hub is already running, pass it the message and return True."""
    sock = QLocalSocket()
    sock.connectToServer(INSTANCE)
    if not sock.waitForConnected(500):
        return False
    sock.write(message)
    sock.waitForBytesWritten(500)
    sock.disconnectFromServer()
    return True


def _listen(window):
    """Bring the window up when G502 Hub is started again (one copy talks to the mouse)."""
    QLocalServer.removeServer(INSTANCE)  # left behind by a crash
    server = QLocalServer(window)

    def connected():
        sock = server.nextPendingConnection()

        def read():
            if bytes(sock.readAll()).strip() == b"show":
                window._show_window()
        sock.readyRead.connect(read)
    server.newConnection.connect(connected)
    server.listen(INSTANCE)
    return server


def main():
    app = QApplication(sys.argv)
    tray_only = "--tray" in sys.argv[1:]
    if _hand_over(b"tray" if tray_only else b"show"):
        sys.exit(0)
    setup_translation(app)
    app.setApplicationName("G502 Hub")
    app.setDesktopFileName("g502-hub")
    app.setWindowIcon(app_icon())
    app.setQuitOnLastWindowClosed(False)  # the tray keeps live effects running
    app.setStyle("Fusion")
    app.setPalette(theme.palette())
    app.setStyleSheet(theme.STYLESHEET)
    window = MainWindow()
    window._instance_server = _listen(window)
    if not tray_only:
        window.show()
    elif window.tray is None:
        window._tray_wait = _wait_for_tray(window)
    code = app.exec()
    if window.restarting:
        # Everything is shut down and the mouse released; replace this process with a new copy
        cmd = system.launch_command()
        os.execvp(cmd[0], cmd)
    sys.exit(code)
