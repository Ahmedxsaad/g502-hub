"""SETTINGS page: language, startup, updates, on-screen popups, mouse picture, device access, game integrations."""

import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel, QMessageBox, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from ... import about, settings
from .. import photo, system, theme
from ..i18n import AVAILABLE_LANGUAGES, detect_system_language, effective_language, get_current_language
from ..updates import Updates
from ..widgets import LinkButton, Switch, heading, muted
from . import Page


def section(title, icon, color=None):
    """A titled card in a column of settings; returns (card, its column)."""
    card = QFrame()
    card.setObjectName("AboutCard")
    col = QVBoxLayout(card)
    col.setContentsMargins(20, 16, 20, 14)
    col.setSpacing(4)
    head = QHBoxLayout()
    head.setSpacing(8)
    i = QLabel()
    i.setPixmap(theme.icon(icon, color=color or theme.ACCENT, active=color or theme.ACCENT, size=15).pixmap(15, 15))
    head.addWidget(i)
    head.addWidget(heading(title), 1)
    col.addLayout(head)
    col.addSpacing(6)
    card.icon = i
    return card, col


def line():
    sep = QFrame()
    sep.setFixedHeight(1)
    sep.setStyleSheet(f"background: {theme.LINE};")
    return sep


def setting(title, detail=None, control=None):
    """A setting: what it is, maybe a line about it, and its control at the right."""
    w = QWidget()
    row = QHBoxLayout(w)
    row.setContentsMargins(0, 9, 0, 9)
    row.setSpacing(16)
    texts = QVBoxLayout()
    texts.setSpacing(3)
    t = QLabel(title)
    t.setObjectName("SettingTitle")
    t.setWordWrap(True)
    texts.addWidget(t)
    w.detail = None
    if detail is not None:
        w.detail = muted(detail)
        texts.addWidget(w.detail)
    row.addLayout(texts, 1)
    if control is not None:
        row.addWidget(control, 0, Qt.AlignmentFlag.AlignVCenter)
    w.title = t
    return w


class SettingsPage(Page):
    needs_mouse = False
    icon = "settings"
    mouse_mode = "plain"

    @property
    def title(self):
        return self.tr("SETTINGS")

    full = True  # two columns of cards across the window

    def __init__(self, state, view, keylabels, updates=None):
        super().__init__(state, view, keylabels)
        self.updates = updates or Updates(self.panel)
        self.show_tour = None  # set by the window (the ? menu has the tour)
        self.open_about = None  # set by the window: updates live in About
        self.center = QScrollArea()
        self.center.setWidgetResizable(True)
        inner = QWidget()
        page = QVBoxLayout(inner)
        page.setContentsMargins(32, 16, 32, 24)
        page.setSpacing(18)
        title = QLabel(self.tr("Settings"))
        title.setObjectName("Title")
        page.addWidget(title)
        columns = QHBoxLayout()
        columns.setSpacing(16)
        left, right = QVBoxLayout(), QVBoxLayout()
        left.setSpacing(16)
        right.setSpacing(16)
        columns.addLayout(left, 1)
        columns.addLayout(right, 1)
        page.addLayout(columns)
        page.addStretch()
        self.center.setWidget(inner)

        general, col = section(self.tr("General"), "settings")
        self.lang_box = QComboBox()
        for code, label in AVAILABLE_LANGUAGES.items():
            if code == "auto":  # say which language that is, so it doesn't look like a language of its own
                label = self.tr("System default ({language})").format(
                    language=AVAILABLE_LANGUAGES.get(detect_system_language(), "English"))
            self.lang_box.addItem(label, code)
        self.lang_box.setMinimumWidth(200)
        self.restart_app = None  # set by the window: quit and start again
        self.start_lang = get_current_language()  # the one this run is showing
        idx = self.lang_box.findData(self.start_lang)
        if idx >= 0:
            self.lang_box.setCurrentIndex(idx)
        self.lang_box.currentIndexChanged.connect(self._lang_changed)
        col.addWidget(setting(self.tr("Language"), None, self.lang_box))
        self.lang_hint = muted(self.tr("Restart required. Please quit G502 Hub from the tray menu and open it again to apply."), "Faint")
        self.lang_hint.hide()  # until a different language is picked
        col.addWidget(self.lang_hint)
        col.addWidget(line())
        self.autostart = Switch()
        self.autostart.setChecked(system.autostart_enabled())
        self.autostart.toggled.connect(system.set_autostart)
        col.addWidget(setting(self.tr("Start G502 Hub when I log in"),
                              self.tr("In the tray, ready for your rules and live effects."), self.autostart))
        col.addWidget(line())
        self.close_to_tray = Switch()
        self.close_to_tray.setChecked(settings.load().get("close_to_tray", True))
        self.close_to_tray.toggled.connect(lambda on: settings.update(close_to_tray=on))
        tray = setting(self.tr("Keep running in the tray when I close the window"), None, self.close_to_tray)
        tray.setToolTip(self.tr("Game rules, Lua scripts, macros run by the app, live lighting and the DPI popup only "
                                "work while G502 Hub runs. Settings saved on the mouse work either way."))
        col.addWidget(tray)
        col.addWidget(line())
        self.battery_row = QWidget()  # for a mouse that has a battery
        bcol = QVBoxLayout(self.battery_row)
        bcol.setContentsMargins(0, 0, 0, 0)
        bcol.setSpacing(col.spacing())
        self.tray_battery = Switch()
        self.tray_battery.setChecked(settings.load().get("tray_battery", False))
        self.tray_battery.toggled.connect(self._tray_battery_toggled)
        bcol.addWidget(setting(self.tr("Show the mouse's battery in the tray"),
                               self.tr("The tray icon becomes a battery. Point at it to see the percentage."), self.tray_battery))
        bcol.addWidget(line())
        col.addWidget(self.battery_row)
        self.osd = Switch()
        self.osd.setChecked(settings.load().get("osd", True))
        self.osd.toggled.connect(lambda on: settings.update(osd=on))
        col.addWidget(setting(self.tr("Show DPI and profile changes on screen"),
                              self.tr("Uses the KDE Plasma on-screen display."), self.osd))
        col.addWidget(line())
        to_about = LinkButton(self.tr("Updates in About") + "  ›")
        to_about.clicked.connect(lambda: self.open_about and self.open_about())
        self.update_row = setting(self.tr("Updates"), "", to_about)
        col.addWidget(self.update_row)
        left.addWidget(general)

        picture, col = section(self.tr("Mouse picture"), "image")
        self.picture_btn = QPushButton()
        self.picture_btn.setObjectName("Quiet")
        self.picture_btn.setIcon(theme.icon("download"))
        self.picture_btn.clicked.connect(self._toggle_photo)
        self.picture_row = setting(self.tr("Logitech's photo of your mouse"), "", self.picture_btn)
        self.picture = self.picture_row.detail
        col.addWidget(self.picture_row)
        self.view.photoChanged.connect(self.refresh)
        left.addWidget(picture)
        left.addStretch()

        self.access_card, col = section(self.tr("Device access"), "shield", theme.OK)
        self.access = QLabel()
        self.access.setObjectName("SettingTitle")
        self.access.setWordWrap(True)
        col.addWidget(self.access)
        row = QHBoxLayout()
        self.fix_btn = QPushButton(self.tr("Allow access (asks for your password)"))
        self.fix_btn.setObjectName("Primary")
        self.fix_btn.clicked.connect(self._fix_access)
        row.addWidget(self.fix_btn)
        row.addStretch()
        col.addLayout(row)
        self._fix = system.PermissionFix()
        self._fix.finished.connect(self._fixed)
        right.addWidget(self.access_card)

        # Lighting integrations: hidden for a mouse without lights
        self.light_settings = QWidget()
        lcol = QVBoxLayout(self.light_settings)
        lcol.setContentsMargins(0, 0, 0, 0)
        lcol.setSpacing(16)
        games, col = section(self.tr("Game integrations"), "games")
        col.addWidget(muted(self.tr("Used by rules with “Game-driven” lighting (Games & apps)."), "Faint"))
        self.gsi_status = QLabel()
        self.gsi_status.setObjectName("SettingTitle")
        self.gsi_status.setWordWrap(True)
        col.addWidget(self.gsi_status)
        row = QHBoxLayout()
        self.gsi_btn = QPushButton()
        self.gsi_btn.clicked.connect(self._toggle_gsi)
        row.addWidget(self.gsi_btn)
        row.addStretch()
        col.addLayout(row)
        self.gsi_note = muted(self.tr("Restart the game after setting this up. Dota 2 also needs "
                                      "-gamestateintegration in its Steam launch options."), "Faint")
        col.addWidget(self.gsi_note)
        lcol.addWidget(games)
        bridge, col = section(self.tr("LIGHTSYNC bridge for Proton games"), "powerplay")
        col.addWidget(muted(self.tr("Windows games with Logitech lighting (like Uncharted, The Last of "
                                    "Us or GTA V) can drive the mouse through Proton, like with G HUB on "
                                    "Windows. Turn it on per game; it adds a small LogitechLed.dll to that "
                                    "game's Proton prefix, nothing in the game itself."), "Faint"))
        self.bridge = QWidget()
        self.bridge_col = QVBoxLayout(self.bridge)
        self.bridge_col.setContentsMargins(0, 6, 0, 0)
        self.bridge_col.setSpacing(2)
        col.addWidget(self.bridge)
        lcol.addWidget(bridge)
        right.addWidget(self.light_settings)
        right.addStretch()
        self.updates.changed.connect(self._show_update_line)
        self._show_update_line()

    def _show_update_line(self):
        u = self.updates
        text = (self.tr("G502 Hub {version} is out (you have {current}).").format(version=u.latest.version, current=about.VERSION)
                if u.available else
                self.tr("G502 Hub {version} is the latest version.").format(version=about.VERSION) if u.latest else
                self.tr("You have G502 Hub {version}.").format(version=about.VERSION))
        self.update_row.detail.setText(text)

    def _lang_changed(self, idx):
        code = self.lang_box.itemData(idx)
        if code != get_current_language():
            settings.update(language=code)
        # "System Default" can be the language already on screen
        changed = effective_language(code) != effective_language(self.start_lang)
        self.lang_hint.setVisible(changed)
        if changed and self.restart_app and QMessageBox.question(
                self.panel, self.tr("Restart G502 Hub?"),
                self.tr("The new language shows after a restart. Restart now?")) == QMessageBox.StandardButton.Yes:
            self.restart_app()

    def _tray_battery_toggled(self, on):
        settings.update(tray_battery=on)
        self.state.batteryChanged.emit()  # the window's tray icon follows it

    def refresh(self):
        self.battery_row.setVisible(self.state.battery is not None)
        ready = self.view.skin.ready
        photo_desc = self.tr("Logitech's product photo of the {model}. It's their image, so G502 Hub doesn't include "
                             "it: it was downloaded from logitechg.com the first time the app saw this mouse, and is "
                             "kept in {path}.")
        home = os.path.expanduser("~")
        path = str(photo.DATA_DIR)
        path = "~" + path[len(home):] if path.startswith(home + os.sep) else path
        self.picture.setText(self.tr("Downloaded once from logitechg.com and kept in {path}.").format(path=path)
                             if ready else self.view.skin.message)
        self.picture_row.setToolTip(photo_desc.format(model=self.view.model, path=photo.DATA_DIR) if ready else "")
        self.picture_btn.setText(self.tr("Downloading…") if self.view.fetcher.busy else self.tr("Download again"))
        self.picture_btn.setEnabled(not self.view.fetcher.busy)
        rule = system.udev_rule_status()
        if rule == "old" and os.access("/dev/uinput", os.W_OK):
            rule = "current"  # the old rule covers the mouse, and Steam's rule already opens uinput
        self.access.setText({
            "current": self.tr("Your user can configure the mouse without root."),
            "old": self.tr("The permission rule is from an older version. Update it so macros run by the app "
                           "can always type."),
            "missing": self.tr("The permission rule isn't installed, so the app can't open the mouse."),
        }[rule])
        self.fix_btn.setText(self.tr("Update the rule (asks for your password)") if rule == "old" else
                             self.tr("Allow access (asks for your password)"))
        self.fix_btn.setVisible(rule != "current")
        tint = theme.OK if rule == "current" else theme.AMBER
        self.access_card.icon.setPixmap(theme.icon("shield", color=tint, active=tint, size=15).pixmap(15, 15))
        self.light_settings.setVisible(bool(self.state.zones) or not self.state.connected)
        self._show_games()
        self._show_bridge()

    # ------------------------------------------------------------ game integrations

    def _show_games(self):
        from ...effects import gsi
        games = gsi.installed_games()
        done = gsi.configs_installed()
        names = {"cs2": "Counter-Strike 2", "dota2": "Dota 2"}
        if not games:
            self.gsi_status.setText(self.tr("CS2 and Dota 2 live lighting: neither game is installed."))
            self.gsi_btn.hide()
            self.gsi_note.hide()
            return
        parts = []
        for g in games:
            status = self.tr("✓ set up") if done.get(g) else self.tr("not set up")
            parts.append(f"{names[g]} {status}")
        state = ", ".join(parts)
        self.gsi_status.setText(self.tr("CS2 and Dota 2 live lighting: {state}.").format(state=state))
        any_done = any(done.get(g) for g in games)
        self.gsi_btn.setText(self.tr("Remove CS2 / Dota 2 setup") if any_done else self.tr("Set up CS2 / Dota 2 lighting"))
        self.gsi_btn.show()
        self.gsi_note.setVisible("dota2" in games or not any_done)

    def _toggle_gsi(self):
        from ...effects import gsi
        try:
            if any(gsi.configs_installed().values()):
                gsi.uninstall_configs()
            else:
                gsi.install_configs()
        except OSError as e:
            self.gsi_status.setText(self.tr("Couldn't change the game config: {error}").format(error=e))
            return
        self._show_games()

    def _show_bridge(self):
        while self.bridge_col.count():
            item = self.bridge_col.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        try:
            from ... import lightsync_bridge as bridge
            prefixes = bridge.steam_prefixes()
        except Exception as e:  # not built yet, or an unreadable Steam folder
            self.bridge_col.addWidget(muted(self.tr("Not available: {error}").format(error=e), "Faint"))
            return
        if not prefixes:
            self.bridge_col.addWidget(muted(self.tr("No Proton games found yet. Run a Windows game through "
                                                    "Steam once, then come back here."), "Faint"))
            return
        built = all((bridge.BIN_DIR / arch / bridge.DLL).exists() for arch in ("x64", "x86"))
        if not built:
            self.bridge_col.addWidget(muted(self.tr("The bridge DLL isn't built in this copy yet: install lld "
                                                    "(sudo pacman -S lld) and run bridge/logitechled/build.sh."),
                                            "Faint"))
        for _appid, name, pfx in prefixes:
            row = QHBoxLayout()
            row.setContentsMargins(0, 6, 0, 6)
            row.addWidget(QLabel(name), 1)
            on = bridge.is_installed(pfx)
            if on:
                tag = QLabel(self.tr("On").upper())
                tag.setObjectName("NewChip")
                row.addWidget(tag)
            b = QPushButton(self.tr("Turn off") if on else self.tr("Turn on"))
            b.setObjectName("Quiet" if on else "")
            b.clicked.connect(lambda _=False, p=pfx, n=name: self._toggle_bridge(p, n))
            b.setEnabled(built or on)
            row.addWidget(b)
            holder = QWidget()
            holder.setLayout(row)
            self.bridge_col.addWidget(holder)

    def _toggle_bridge(self, pfx, name):
        from ... import lightsync_bridge as bridge
        try:
            if bridge.is_installed(pfx):
                bridge.uninstall(pfx)
            else:
                bridge.install(pfx)
        except Exception as e:  # game running (prefix busy), missing DLLs, disk errors
            self.bridge_col.addWidget(muted(f"{name}: {e}", "Faint"))
            return
        self._show_bridge()

    def _toggle_photo(self):
        self.view.fetch_photo()
        self.refresh()

    def _fix_access(self):
        self.fix_btn.setEnabled(False)
        self._fix.start()

    def _fixed(self, ok, message):
        self.fix_btn.setEnabled(True)
        self.access.setText(message)
        if ok:
            self.fix_btn.hide()
            self.state.load()
