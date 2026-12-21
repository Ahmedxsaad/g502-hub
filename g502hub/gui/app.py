"""Main window: top bar, navigation rail, mouse view and page panels."""

import os
import sys

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QAction, QFont, QIcon, QKeySequence, QShortcut
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (QApplication, QButtonGroup, QComboBox, QHBoxLayout, QLabel,
                               QMainWindow, QMenu, QPushButton, QStackedWidget, QSystemTrayIcon,
                               QToolButton, QVBoxLayout, QWidget)

from .. import settings
from ..keylabels import KeyLabels
from . import system, theme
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
from .state import MouseState
from .tour import Step, Tour
from .updates import Updates

STATUS_CLEAR_MS = {"ok": 5000, "info": 12000}  # errors and work in progress stay until replaced


class Placeholder(QWidget):
    """What the window shows until a mouse is connected."""

    def __init__(self):
        super().__init__()
        col = QVBoxLayout(self)
        col.setSpacing(6)
        col.addStretch()
        art = QLabel()
        art.setPixmap(theme.icon("assignments", color=theme.FAINT, size=56).pixmap(56, 56))
        art.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col.addWidget(art)
        col.addSpacing(10)
        self.title = QLabel(self.tr("Connect your G502"))
        self.title.setObjectName("Title")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col.addWidget(self.title)
        self.detail = QLabel(self.tr("Looking for the mouse…"))
        self.detail.setObjectName("Muted")
        self.detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.detail.setWordWrap(True)
        col.addWidget(self.detail)
        self.hint = QLabel(self.tr("Plug in its cable or its receiver. A wireless mouse may need a nudge to wake up."))
        self.hint.setObjectName("Faint")
        self.hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.hint.setWordWrap(True)
        col.addWidget(self.hint)
        col.addSpacing(12)
        self.fix = QPushButton(self.tr("Allow access (asks for your password)"))
        self.fix.setObjectName("Primary")
        self.fix.hide()
        col.addWidget(self.fix, 0, Qt.AlignmentFlag.AlignHCenter)
        col.addStretch()
        col.setContentsMargins(48, 0, 48, 0)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        # A new install has no settings file yet: that's when the tour shows by itself
        self._first_run = not settings.PATH.exists()
        self._tour = None
        self.setWindowTitle("G502 Hub")
        self.resize(1180, 760)
        self.setMinimumSize(980, 640)
        self.state = MouseState()
        self.live = LiveLighting(self.state)
        self.rules = RulesEngine(self.state, self.live)
        self.keylabels = KeyLabels()
        self.macros = MacroEngine(self.state, self.keylabels)
        self.lua = LuaEngine(self.state, self.macros)
        self.view = MouseView()
        self.updates = Updates(self)
        self._shown_slot = None
        self._resumed = False

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        col = QVBoxLayout(root)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        col.addWidget(self._top_bar())
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        col.addLayout(body, 1)

        args = (self.state, self.view, self.keylabels)
        self.pages = [LightingPage(*args, self.live), AssignmentsPage(*args, self.macros), SensitivityPage(*args),
                      ProfilesPage(*args), MacrosPage(*args, self.macros), ScriptsPage(*args, self.lua),
                      GamesPage(*args, self.rules), SettingsPage(*args, self.updates), AboutPage(*args)]
        bottom = {SettingsPage, AboutPage}  # pinned to the bottom of the rail, like G HUB's gear

        rail = QWidget()
        rail.setObjectName("Rail")
        rail.setFixedWidth(92)
        rail_col = QVBoxLayout(rail)
        rail_col.setContentsMargins(0, 16, 0, 16)
        rail_col.setSpacing(4)
        self.rail_group = QButtonGroup(self)
        bottom_buttons = []
        for i, page in enumerate(self.pages):
            b = QToolButton()
            b.setObjectName("RailButton")
            b.setText(page.title.replace("&", "&&"))  # a lone & would mark a shortcut key
            b.setIcon(theme.icon(page.icon))
            b.setIconSize(QSize(24, 24))
            b.setCheckable(True)
            b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            b.setFixedWidth(92)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            self.rail_group.addButton(b, i)
            if type(page) in bottom:
                bottom_buttons.append(b)
            else:
                rail_col.addWidget(b)
        rail_col.addStretch()
        for b in bottom_buttons:
            rail_col.addWidget(b)
        body.addWidget(rail)

        # G HUB layout: section rail, then the settings panel, then the device
        self.side = QStackedWidget()
        self.side.setObjectName("SidePanel")
        self.side.setFixedWidth(410)
        for page in self.pages:
            self.side.addWidget(page.panel)
        body.addWidget(self.side)

        self.placeholder = Placeholder()
        self.center = QStackedWidget()
        self.center.setObjectName("Stage")
        self.center.addWidget(self.placeholder)
        self.center.addWidget(self.view)
        for page in self.pages:
            if page.center is not None:
                self.center.addWidget(page.center)
        body.addWidget(self.center, 1)

        self.rail_group.idClicked.connect(self.show_page)
        self._shortcuts = []
        for n in range(1, len(self.pages) + 1):  # Ctrl+1… opens the nth page shown in the rail
            shortcut = QShortcut(QKeySequence(f"Ctrl+{n}"), self)
            shortcut.activated.connect(lambda n=n: self._rail_shortcut(n))
            self._shortcuts.append(shortcut)
        self._name_rail()
        self._status_timer = QTimer(self, singleShot=True, timeout=self._clear_status)
        self.view.clicked.connect(lambda key: self.page.on_view_click(key))
        self.state.loaded.connect(self._loaded)
        self.state.activeChanged.connect(self._active_changed)
        self.state.profileEdited.connect(self._profile_edited)
        self.state.status.connect(self._status)
        self.state.connectedChanged.connect(self._connected)
        self.state.batteryChanged.connect(self._show_battery)
        self.live.colors.connect(self.view.set_live)
        self.live.status.connect(self._status)
        self.live.runningChanged.connect(self._live_changed)
        self.tray = self._make_tray()
        self.rules.start()
        self.placeholder.fix.clicked.connect(self._fix_permissions)
        macros_page = next(i for i, p in enumerate(self.pages) if isinstance(p, MacrosPage))
        self.pages[1].open_macros = lambda: self.rail_group.button(macros_page).click()
        settings_page = next(p for p in self.pages if isinstance(p, SettingsPage))
        settings_page.restart_app = self.restart
        settings_page.show_tour = self.start_tour
        self.restarting = False
        self.updates.changed.connect(self._update_found)
        QTimer.singleShot(15_000, self.updates.check_if_due)  # once startup has settled
        self._update_timer = QTimer(self, interval=3_600_000, timeout=self.updates.check_if_due)
        self._update_timer.start()  # the app can run in the tray for days
        self.rail_group.button(0).setChecked(True)
        self.show_page(0)
        self._connected(False)
        self.state.start()
        self._warn_ratbagd()

    def _top_bar(self):
        bar = QWidget()
        bar.setObjectName("TopBar")
        bar.setFixedHeight(64)
        row = QHBoxLayout(bar)
        row.setContentsMargins(24, 0, 24, 0)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        self.model_label = QLabel("G502 HERO")
        self.model_label.setFont(theme.font(15, QFont.Weight.Bold))
        titles.addWidget(self.model_label)
        self.subtitle = QLabel(self.tr("ONBOARD MEMORY"))
        self.subtitle.setObjectName("Heading")
        titles.addWidget(self.subtitle)
        row.addLayout(titles, 1)
        self.profile_box = QComboBox()
        self.profile_box.setObjectName("ProfileBox")
        self.profile_box.setMinimumWidth(280)
        self.profile_box.setToolTip(self.tr("Active onboard profile"))
        self.profile_box.activated.connect(lambda i: self.state.activate(i + 1))
        row.addWidget(self.profile_box)
        right = QHBoxLayout()
        right.setSpacing(14)
        right.addStretch()
        self.status_label = QLabel()
        self.status_label.setObjectName("Status")
        right.addWidget(self.status_label)
        self.battery = QLabel()
        self.battery.setObjectName("Battery")
        self.battery.setFixedHeight(28)
        self.battery.hide()
        right.addWidget(self.battery, 0, Qt.AlignmentFlag.AlignVCenter)
        self.live_dpi = QLabel()
        self.live_dpi.setObjectName("LiveDpi")
        self.live_dpi.setToolTip(self.tr("Current DPI on the mouse"))
        self.live_dpi.setFixedHeight(28)
        self.live_dpi.hide()
        right.addWidget(self.live_dpi, 0, Qt.AlignmentFlag.AlignVCenter)
        self.help_btn = QToolButton()
        self.help_btn.setObjectName("HelpButton")
        self.help_btn.setText("?")
        self.help_btn.setFixedSize(28, 28)
        self.help_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.help_btn.setToolTip(self.tr("Show the tour"))
        self.help_btn.clicked.connect(self.start_tour)
        right.addWidget(self.help_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addLayout(right, 1)
        return bar

    @property
    def page(self):
        return self.pages[self.side.currentIndex()]

    def show_page(self, i):
        self.side.setCurrentIndex(i)
        self._sync_center()
        if self.state.connected or not self.page.needs_mouse:
            self.page.activate()

    def open_page(self, page_type):
        i = next(i for i, p in enumerate(self.pages) if isinstance(p, page_type))
        self.rail_group.button(i).setChecked(True)
        self.show_page(i)

    def _sync_center(self):
        """With no mouse, only Settings and About open; the other pages wait for it."""
        usable = self.state.connected or not self.page.needs_mouse
        self.side.setVisible(usable)
        if self.state.connected:
            self.center.setCurrentWidget(self.page.center or self.view)
        elif usable and self.page.center is not None:
            self.center.setCurrentWidget(self.page.center)  # About doesn't need the mouse
        else:
            self.center.setCurrentWidget(self.placeholder)

    def _rail_buttons(self):
        """The rail's buttons that are shown, top to bottom (Lighting is hidden on a mouse without lights)."""
        return [self.rail_group.button(i) for i in range(len(self.pages)) if not self.rail_group.button(i).isHidden()]

    def _rail_shortcut(self, n):
        buttons = self._rail_buttons()
        if n <= len(buttons) and buttons[n - 1].isEnabled():
            buttons[n - 1].click()

    def _name_rail(self):
        for n, b in enumerate(self._rail_buttons(), 1):
            page = self.pages[self.rail_group.id(b)]
            name = page.title.replace("&", "&&").capitalize()
            b.setToolTip(self.tr("{page}  (Ctrl+{n})").format(page=name, n=n))

    # ------------------------------------------------------------ state signals

    def _loaded(self):
        s = self.state
        self.view.set_layout(s.positions, bool(s.zones), s.photo, s.model)
        self._show_lighting(bool(s.zones))
        self.live.mouse_loaded()
        self._fill_profile_box()
        self._shown_slot = self.state.active_slot
        self._sync_center()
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
        if self.state.active_slot != self._shown_slot:
            self._shown_slot = self.state.active_slot
            self.page.reset()
        else:
            self.page.refresh()

    def _profile_edited(self, slot):
        if slot == self.state.active_slot or isinstance(self.page, (ProfilesPage, ScriptsPage)):
            self.page.refresh()
        self._fill_profile_box()

    def _connected(self, connected):
        self.model_label.setText(self.state.model if connected else "G502 Hub")
        if not connected:
            self.subtitle.setText(self.tr("NO MOUSE CONNECTED"))
            self.live_dpi.hide()
            if self._tour is not None:
                self._tour.cancel()
        self._show_battery()
        for i, page in enumerate(self.pages):
            self.rail_group.button(i).setEnabled(connected or not page.needs_mouse)
        self.profile_box.setVisible(connected)
        self.help_btn.setEnabled(connected)
        self.status_label.setVisible(connected)  # with no mouse, the middle of the window says why
        self._sync_center()

    def _show_lighting(self, has_lights):
        """A mouse without RGB (the G502 X) gets no lighting page or live lighting."""
        lighting = next(i for i, p in enumerate(self.pages) if isinstance(p, LightingPage))
        self.rail_group.button(lighting).setVisible(has_lights)
        self._name_rail()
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
            percent, charging = battery
            self.battery.setText(self.tr("{percent} % · charging").format(percent=percent) if charging
                                 else self.tr("{percent} %").format(percent=percent))
            self.battery.setProperty("low", "true" if percent <= 15 and not charging else "false")
            self.battery.style().unpolish(self.battery)
            self.battery.style().polish(self.battery)
            self.battery.setToolTip(self.tr("Battery"))

    def _status(self, kind, text):
        self.status_label.setText(text)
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
            self.placeholder.fix.setVisible(self.state.no_permission)

    def _clear_status(self):
        self.status_label.clear()

    def _fill_profile_box(self):
        s = self.state
        self.profile_box.blockSignals(True)
        self.profile_box.clear()
        for n, profile in enumerate(s.profiles, 1):
            # An unnamed profile is just "PROFILE 2", not "PROFILE 2:  PROFILE 2"
            self.profile_box.addItem(self.tr("PROFILE {n}:  {name}").format(n=n, name=profile.label.upper())
                                     if profile.label else self.tr("PROFILE {n}").format(n=n))
        if s.active_slot:
            self.profile_box.setCurrentIndex(s.active_slot - 1)
        self.profile_box.blockSignals(False)
        if s.active_slot:
            self.subtitle.setText(self.tr("ONBOARD MEMORY  ·  SLOT {slot}").format(slot=s.active_slot))
        profile = s.profile()
        levels = [slot for slot, _ in profile.dpi_levels()] if profile else []
        if profile and s.dpi_index in levels:
            live_text = self.tr("{dpi} DPI   ·   LEVEL {level}/{total}").format(
                dpi=profile.dpi[s.dpi_index], level=levels.index(s.dpi_index) + 1, total=len(levels))
            self.live_dpi.setText(live_text)
        self.live_dpi.setVisible(bool(profile and s.dpi_index in levels))

    def _warn_ratbagd(self):
        if system.process_running("ratbagd"):
            self._status("error", self.tr("ratbagd (Piper) is running and may overwrite your G-Shift layer. "
                                          "Close Piper / stop ratbagd."))

    def _show_osd(self):
        """Popup on DPI or profile changes, like G HUB's."""
        s = self.state
        now = (s.active_slot, s.dpi_index)
        before, self._osd_seen = getattr(self, "_osd_seen", None), now
        if before is None or before == now or not settings.load().get("osd", True):
            return
        profile = s.profile()
        if now[0] != before[0]:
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
                              lambda: self.side, page(LightingPage)))
        steps += [
            Step(self.tr("Buttons"),
                 self.tr("Click a button on the picture, then choose what it does on the left: a click, a key, "
                         "a media key, a DPI change or a macro. Try it now.\n\nThe G-Shift tab gives every button "
                         "a second action, used while you hold the button set to G-Shift."),
                 lambda: self.view, page(AssignmentsPage)),
            Step(self.tr("Sensitivity"),
                 self.tr("Up to 5 DPI levels: G8 and G7 step up and down through them, and the sniper level "
                         "applies while you hold G6. The top bar shows the level in use."),
                 lambda: self.side, page(SensitivityPage)),
            Step(self.tr("Onboard profiles"),
                 self.tr("Name each profile, leave it out of the G9 cycle, copy it to another slot, save it to "
                         "a file or reset it. Backups of the mouse's memory are on the left."),
                 lambda: self.center, page(ProfilesPage)),
            Step(self.tr("Macros"),
                 self.tr("Record keys, clicks, scrolling and waits, then put the macro on a button. Macros "
                         "saved on the mouse work anywhere; ones run by G502 Hub can also type text and repeat "
                         "while you hold the button."),
                 lambda: self.side, page(MacrosPage)),
            Step(self.tr("Games & apps"),
                 (self.tr("Rules change the lighting or switch profile while a game, an app or a video is in "
                          "front, and switch back when it's gone.") if has_lights else
                  self.tr("Rules switch profile while a game, an app or a video is in front, and switch back "
                          "when it's gone.")),
                 lambda: self.side, page(GamesPage)),
            Step(self.tr("Settings"),
                 self.tr("Start G502 Hub with your computer, keep it in the tray, change the language and get "
                         "updates. The ? button at the top shows this tour again."),
                 lambda: self.side, page(SettingsPage)),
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
        tray = QSystemTrayIcon(QIcon.fromTheme("input-mouse", theme.icon("assignments")), self)
        tray.setToolTip("G502 Hub")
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
        tray.show()
        return tray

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
            self.tray.setToolTip(self.tr("G502 Hub · {effect} on").format(effect=effect_name(self.live.effect)) if running else "G502 Hub")

    def quit(self):
        self.rules.stop()
        self.lua.shutdown()
        self.macros.shutdown()
        self.live.shutdown()  # the saved lighting comes back; a live effect resumes next start
        self.state.shutdown()
        QApplication.quit()

    def _update_found(self):
        """Say once per version that a newer one is out; Settings shows how to get it."""
        u = self.updates
        if not u.available or u.installed or settings.load().get("update_notified") == u.latest.version:
            return
        settings.update(update_notified=u.latest.version)
        text = self.tr("G502 Hub {version} is out. Update it from Settings.").format(version=u.latest.version)
        self._status("info", text)
        if self.tray is not None:
            self.tray.showMessage("G502 Hub", text, QSystemTrayIcon.MessageIcon.Information, 6000)

    def restart(self):
        """Quit, and have main() start a new copy (to show another language)."""
        self.restarting = True
        self.quit()

    def showEvent(self, e):
        super().showEvent(e)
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
