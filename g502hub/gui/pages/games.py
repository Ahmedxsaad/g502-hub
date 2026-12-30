"""GAMES & APPS page: rules that change lighting or profile for a game, app, window or video."""

import copy
from dataclasses import replace

from PySide6.QtCore import QPoint, QRectF, Qt, QUrl
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu,
                               QPushButton, QToolButton, QVBoxLayout, QWidget)

from ... import context, rules
from ...rules import LIGHTING, TRIGGERS, Rule
from .. import labels, theme
from ..chrome import Menu
from ..widgets import ColorPicker, Dropdown, SliderRow, Switch, Switcher, heading, muted
from . import Page


class Cover(QWidget):
    """The picture of what's in front: the playing track's or video's art, the game's cover from the
    Steam library, or the app's icon; the colored tile only when there's none."""

    SIZE = 44
    CACHE = 24  # pictures kept, so going back to a song doesn't fetch it again

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedSize(self.SIZE, self.SIZE)
        self.image = None  # a QImage that fills the tile
        self.icon = None  # or a QIcon drawn on a dark tile
        self.source = None
        self._cache = {}
        self._net = None
        self._pending = None

    def show_art(self, source, fallback_icon=None):
        """source: a file:// or https:// URL, or a path. Until (or unless) it loads, the icon."""
        if source == self.source and (self.image is not None or self._pending == source):
            return
        self.source, self.image, self.icon = source, None, fallback_icon
        if source:
            if source in self._cache:
                self.image = self._cache[source]
            elif source.startswith(("https://", "http://")):
                self._fetch(source)
            else:
                path = QUrl(source).toLocalFile() if source.startswith("file://") else source
                self._keep(source, QImage(path))
        self.update()

    def show_icon(self, icon):
        self.source, self.image, self.icon = None, None, icon
        self.update()

    def _keep(self, source, image):
        if image.isNull():
            return
        image = image.scaled(self.SIZE * 3, self.SIZE * 3, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                             Qt.TransformationMode.SmoothTransformation)
        self._cache[source] = image
        while len(self._cache) > self.CACHE:
            self._cache.pop(next(iter(self._cache)))
        if source == self.source:
            self.image = image
            self.update()

    def _fetch(self, url):
        """The player's own picture host (Spotify's, say); once per track, only while this shows."""
        from PySide6.QtNetwork import QNetworkAccessManager, QNetworkRequest
        if self._net is None:
            self._net = QNetworkAccessManager(self)
        request = QNetworkRequest(QUrl(url))
        request.setTransferTimeout(8000)
        self._pending = url
        reply = self._net.get(request)

        def done():
            if self._pending == url:
                self._pending = None
            if reply.error() == reply.NetworkError.NoError:
                data = reply.read(8 * 1024 * 1024)
                self._keep(url, QImage.fromData(data))
            reply.deleteLater()
        reply.finished.connect(done)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(self.rect())
        clip = QPainterPath()
        clip.addRoundedRect(r, 9, 9)
        p.setClipPath(clip)
        if self.image is not None:
            img = self.image  # cropped to fill the square, from the middle
            side = min(img.width(), img.height())
            src = QRectF((img.width() - side) / 2, (img.height() - side) / 2, side, side)
            p.drawImage(r, img, src)
        elif self.icon is not None and not self.icon.isNull():
            p.fillRect(r, QColor(theme.RAISED))
            p.drawPixmap(8, 8, self.icon.pixmap(self.SIZE - 16, self.SIZE - 16))
        else:  # nothing to show: a quiet tile with a screen
            p.fillRect(r, QColor(theme.RAISED))
            p.drawPixmap(11, 11, theme.icon("monitor-play", color=theme.FAINT, active=theme.FAINT,
                                            size=self.SIZE - 22).pixmap(self.SIZE - 22, self.SIZE - 22))
        p.setClipping(False)
        p.setPen(QPen(QColor(255, 255, 255, 22), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(r.adjusted(0.5, 0.5, -0.5, -0.5), 9, 9)


def app_icon(name):
    """The icon theme's picture for an app ("firefox", "org.kde.dolphin", "Spotify"), or None."""
    for candidate in (name, name.lower(), name.lower().rsplit(".", 1)[-1]):
        if candidate and QIcon.hasThemeIcon(candidate):
            return QIcon.fromTheme(candidate)
    return None


class RuleCard(QFrame):
    """A rule: its name, what it watches for, what it does, a switch; ⋯ for the rest.
    Clicking it opens it in the editor; the one in effect is tinted with its color."""

    def __init__(self, page, rule, active, game_names):
        super().__init__()
        self.setObjectName("RuleCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.page, self.rule = page, rule
        color = QColor(rule.color if rule.lighting in ("color", "breathing") else theme.ACCENT)
        if active:
            self.setStyleSheet(f"#RuleCard {{ background: rgba({color.red()}, {color.green()}, {color.blue()}, 22);"
                               f" border: 1px solid rgba({color.red()}, {color.green()}, {color.blue()}, 170); }}")
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 12, 10, 12)
        row.setSpacing(12)
        texts = QVBoxLayout()
        texts.setSpacing(4)
        title = QHBoxLayout()
        title.setSpacing(8)
        name = QLabel(rule.name)
        name.setObjectName("CardTitle" if rule.enabled else "Muted")
        name.setStyleSheet("font-size: 14px; font-weight: 600;")
        title.addWidget(name)
        if active:
            badge = QLabel(self.tr("ACTIVE"))
            badge.setStyleSheet(f"color: {color.lighter(130).name()}; font-size: 10px; font-weight: 700; letter-spacing: 1.3px;")
            title.addWidget(badge)
        title.addStretch()
        texts.addLayout(title)
        trigger = muted(labels.rule_trigger(rule, game_names))
        texts.addWidget(trigger)
        action = QHBoxLayout()
        action.setSpacing(6)
        if rule.lighting in ("color", "breathing"):
            dot = QLabel()
            dot.setFixedSize(8, 8)
            dot.setStyleSheet(f"background: {rule.color}; border-radius: 4px;")
            action.addWidget(dot, 0, Qt.AlignmentFlag.AlignVCenter)
        action.addWidget(muted(labels.rule_action(rule, page.profile_name), "Faint"), 1)
        texts.addLayout(action)
        row.addLayout(texts, 1)
        on = Switch()
        on.setToolTip(self.tr("Turn this rule on or off"))
        on.setChecked(rule.enabled)
        on.toggled.connect(lambda v: page.engine.update(replace(rule, enabled=v)))
        row.addWidget(on)
        more = QToolButton()
        more.setObjectName("More")
        more.setText("···")
        more.setFixedSize(28, 28)
        more.setCursor(Qt.CursorShape.PointingHandCursor)
        more.clicked.connect(lambda: self._menu(more))
        row.addWidget(more)

    def _menu(self, anchor):
        page, rule = self.page, self.rule
        menu = Menu(self)
        menu.row(self.tr("Edit"), lambda: page.edit(rule), icon="macros")
        menu.row(self.tr("Check this rule earlier"), lambda: page.engine.move(rule.id, -1), icon="chevron-up")
        menu.row(self.tr("Check this rule later"), lambda: page.engine.move(rule.id, 1), icon="chevron-down")
        menu.addSeparator()
        menu.row(self.tr("Delete"), lambda: page.delete(rule), icon="trash", danger=True)
        menu.adjustSize()
        menu.popup(anchor.mapToGlobal(QPoint(anchor.width() - menu.sizeHint().width(), anchor.height() + 4)))
        self._open_menu = menu

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.page.edit(self.rule)


class GamesPage(Page):
    icon = "games"

    @property
    def title(self):
        return self.tr("GAMES & APPS")

    def __init__(self, state, view, keylabels, engine):
        super().__init__(state, view, keylabels)
        self.engine = engine
        self.toast = None  # set by the window: a note with Undo
        self.editing = None
        self.pages = Switcher()
        self.pages.addWidget(self._list_page())
        self.pages.addWidget(self._editor_page())
        self.layout.addWidget(self.pages)
        self.layout.addStretch()
        self._show_intro()
        engine.changed.connect(self._engine_changed)
        state.computerChanged.connect(self.refresh)

    # ------------------------------------------------------------ list

    def _list_page(self):
        w = QWidget()
        col = QVBoxLayout(w)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(20)
        head = QHBoxLayout()
        title = QLabel(self.tr("Games & apps"))
        title.setObjectName("Title")
        title.setWordWrap(True)  # a long title wraps rather than widen the column
        head.addWidget(title, 1)
        self.add_btn = QPushButton(self.tr("+  New rule"))
        self.add_btn.setObjectName("Primary")
        self.add_menu = QMenu(self.add_btn)
        self.add_menu.aboutToShow.connect(self._fill_add_menu)
        self.add_btn.setMenu(self.add_menu)
        head.addWidget(self.add_btn, 0, Qt.AlignmentFlag.AlignTop)
        col.addLayout(head)
        self.intro = QLabel()
        self.intro.setObjectName("Lead")
        self.intro.setWordWrap(True)
        col.addWidget(self.intro)
        col.addSpacing(-6)
        now = QFrame()
        now.setObjectName("NowCard")
        ncol = QVBoxLayout(now)
        ncol.setContentsMargins(16, 14, 16, 14)
        ncol.setSpacing(10)
        nhead = QHBoxLayout()
        nhead.setSpacing(8)
        live = QLabel()
        live.setFixedSize(7, 7)
        live.setStyleSheet(f"background: {theme.OK}; border-radius: 3px;")
        nhead.addWidget(live)
        nhead.addWidget(heading(self.tr("Right now")))
        nhead.addStretch()
        ncol.addLayout(nhead)
        playing = QHBoxLayout()
        playing.setSpacing(12)
        self.cover = Cover()
        playing.addWidget(self.cover, 0, Qt.AlignmentFlag.AlignTop)
        ptexts = QVBoxLayout()
        ptexts.setSpacing(2)
        self.now_title = QLabel()
        self.now_title.setObjectName("CardTitle")
        self.now_title.setStyleSheet("font-size: 14px;")
        self.now_title.setTextFormat(Qt.TextFormat.PlainText)
        self.now_title.setMinimumWidth(60)
        ptexts.addWidget(self.now_title)
        self.now = muted("")
        self.now.setTextFormat(Qt.TextFormat.PlainText)
        ptexts.addWidget(self.now)
        playing.addLayout(ptexts, 1)
        ncol.addLayout(playing)
        col.addWidget(now)
        rules_box = QVBoxLayout()
        rules_box.setSpacing(8)
        rules_box.addWidget(heading(self.tr("Rules")))
        self.rule_list = QVBoxLayout()
        self.rule_list.setSpacing(8)
        rules_box.addLayout(self.rule_list)
        col.addLayout(rules_box)
        return w

    def _game_names(self):
        names = {str(appid): name for appid, name in context.installed_games()}
        ctx = self.engine.context
        if ctx and ctx.game:
            names[str(ctx.game.appid)] = ctx.game.name
        return names

    def _fill_add_menu(self):
        m = self.add_menu
        m.clear()
        ctx = self.engine.context
        now = []
        if ctx and ctx.game:
            now.append((self.tr("While {game} is running").format(game=ctx.game.name),
                        Rule(ctx.game.name, "game", str(ctx.game.appid), lighting="art")))
        for title in self.engine.seen_media[:5]:
            short = title if len(title) <= 40 else title[:39] + "…"
            now.append((self.tr("While “{short}” plays").format(short=short),
                        Rule(short, "media", title, lighting="color")))
        for app in self.engine.seen_apps[:5]:
            now.append((self.tr("While {app} is in front").format(app=app),
                        Rule(app, "app", app, lighting="color")))
        if now:
            sub = m.addMenu(self.tr("For something you did recently"))
            for text, rule in now:
                sub.addAction(text, lambda r=rule: self.edit(r, new=True))
        m.addSection(self.tr("Ready-made"))
        for template in rules.TEMPLATES:
            m.addAction(f"{labels.template_name(template)}  ·  {labels.rule_action(template)}",
                        lambda t=template: self.edit(replace(t, id=rules.new_id(), name=labels.template_name(t)),
                                                     new=True))
        m.addSeparator()
        m.addAction(self.tr("Blank rule"), lambda: self.edit(Rule(self.tr("New rule"), "media", ""), new=True))

    def _show_rules(self):
        while self.rule_list.count():
            item = self.rule_list.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        names = self._game_names()
        active = self.engine.active.id if self.engine.active else None
        for rule in self.engine.rules:
            self.rule_list.addWidget(RuleCard(self, rule, rule.id == active, names))
        if not self.engine.rules:
            self.rule_list.addWidget(muted(self.tr("No rules yet. Try YouTube from the ready-made ones."), "Faint"))

    def _show_now(self):
        e = self.engine
        if e.error or e.watcher is None:
            self.now_title.setText(e.error or self.tr("Not watching yet."))
            self.now.setText("")
            self.cover.hide()
            return
        ctx = e.context
        lines = []
        title = ""
        if ctx is None:
            title = self.tr("Looking…")
        else:
            playing = [m for m in ctx.media if m.status == "Playing"][:2]
            if playing:
                m = playing[0]
                title = m.title or self.tr("(untitled)")
                lines.append(self.tr("Playing in {player}").format(player=m.identity or m.player))
                self.cover.show_art(m.art or (ctx.game.art if ctx.game else None),
                                    app_icon(m.identity) or app_icon(m.player.rsplit(".", 1)[-1]))
            elif ctx.game:
                title = ctx.game.name
                lines.append(self.tr("Game: {name}").format(name=ctx.game.name))
                self.cover.show_art(ctx.game.art, app_icon("steam"))
            elif ctx.app:
                win = ctx.title if len(ctx.title) <= 60 else ctx.title[:59] + "…"
                title = win or ctx.app
                lines.append(self.tr("In front: {app}{sub}").format(app=ctx.app, sub=""))
                self.cover.show_icon(app_icon(ctx.app))
            if playing and ctx.game:
                lines.append(self.tr("Game: {name}").format(name=ctx.game.name))
            for m in playing[1:]:
                lines.append(self.tr("Playing: {title} · {player}").format(title=m.title or self.tr("(untitled)"),
                                                                           player=m.identity or m.player))
        if e.active and lines:
            lines[0] = f"{lines[0]} · {e.active.name}"  # "Playing in Firefox · YouTube", as designed
        else:
            lines.append(self.tr("Rule: {name}").format(name=e.active.name) if e.active else self.tr("No rule matches"))
        for source, problem in dict(e.watcher.errors).items():
            why = self._why_not({"kwin": "app", "dbus": "media"}.get(source))
            lines.append(why or f"({source}: {problem})")
        self.now_title.setText(title if len(title) <= 70 else title[:69] + "…")
        self.cover.setVisible(ctx is not None and bool(ctx.media or ctx.game or ctx.app))
        self.now.setText("\n".join(lines))

    def _why_not(self, trigger):
        """Why rules of this kind can't work here, if we know."""
        watcher = self.engine.watcher
        if watcher is None:
            return None
        if watcher.no_dbus_fast and trigger in ("app", "title", "media"):
            return self.tr("Rules for apps, window titles and media need dbus-fast, which isn't installed. Install the "
                           "package python-dbus-fast (python3-dbus-fast on Fedora, Debian and Ubuntu), then quit "
                           "G502 Hub from the tray menu and open it again.").replace("-", "\u2011")  # names in one piece
        if watcher.only_on_plasma and trigger in ("app", "title"):
            return self.tr("Rules for apps and window titles only work on KDE Plasma for now. On this desktop, "
                           "G502 Hub can't see which window is in front.")
        return None

    def _engine_changed(self):
        self._show_now()
        if self.pages.currentIndex() == 0:
            self._show_rules()

    # ------------------------------------------------------------ editor

    def _editor_page(self):
        w = QWidget()
        col = QVBoxLayout(w)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(14)
        self.editor_title = QLabel(self.tr("Rule"))
        self.editor_title.setObjectName("Title")
        col.addWidget(self.editor_title)
        col.addSpacing(4)
        col.addWidget(heading(self.tr("Name")))
        self.name = QLineEdit()
        self.name.setMaxLength(40)
        col.addWidget(self.name)

        col.addWidget(heading(self.tr("When")))
        triggers = [(k, self.tr(v)) for k, v in TRIGGERS.items()]
        self.trigger = Dropdown(triggers)
        self.trigger.changed.connect(lambda _: self._show_value_inputs())
        col.addWidget(self.trigger)
        self.game_box = QComboBox()
        col.addWidget(self.game_box)
        self.value = QLineEdit()
        col.addWidget(self.value)
        self.recent = QComboBox()
        self.recent.activated.connect(lambda i: self.value.setText(self.recent.itemData(i) or self.value.text()))
        col.addWidget(self.recent)
        self.value_hint = muted("", "Faint")
        col.addWidget(self.value_hint)

        self.lighting_box = QWidget()  # hidden for a mouse without lights
        lcol = QVBoxLayout(self.lighting_box)
        lcol.setContentsMargins(0, 0, 0, 0)
        lcol.setSpacing(col.spacing())
        lcol.addWidget(heading(self.tr("Lighting")))
        lighting = [(None, self.tr("Don't change"))] + [(k, self.tr(v)) for k, v in LIGHTING.items()]
        self.lighting = Dropdown(lighting)
        self.lighting.changed.connect(lambda _: self._show_lighting_inputs())
        lcol.addWidget(self.lighting)
        self.color = ColorPicker()
        lcol.addWidget(self.color)
        self.period = SliderRow(self.tr("Breathing speed"), 1000, 12000, "{:,} ms", step=100)
        lcol.addWidget(self.period)
        self.lighting_hint = muted("", "Faint")
        lcol.addWidget(self.lighting_hint)
        col.addWidget(self.lighting_box)

        col.addWidget(heading(self.tr("Profile")))
        col.addWidget(muted(self.tr("Switch to another profile (its DPI levels, buttons and report rate) "
                                    "while the rule matches."), "Faint"))
        self.slot = Dropdown([])  # a slot, or the id of a profile on the computer
        # a long profile name mustn't widen the panel
        self.slot.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.slot.setMinimumContentsLength(10)
        self.slot_names()
        col.addWidget(self.slot)

        col.addSpacing(6)
        row = QHBoxLayout()
        self.delete_btn = QPushButton(self.tr("Delete"))
        self.delete_btn.setObjectName("Quiet")
        self.delete_btn.setIcon(theme.icon("trash"))
        self.delete_btn.clicked.connect(self._delete)
        row.addWidget(self.delete_btn)
        row.addStretch()
        cancel = QPushButton(self.tr("Cancel"))
        cancel.setObjectName("Quiet")
        cancel.clicked.connect(self._close_editor)
        row.addWidget(cancel)
        save = QPushButton(self.tr("Save rule"))
        save.setObjectName("Primary")
        save.clicked.connect(self._save)
        row.addWidget(save)
        col.addLayout(row)
        return w

    def edit(self, rule, new=False):
        self.editing, self.editing_new = copy.deepcopy(rule), new
        r = self.editing
        self.editor_title.setText(self.tr("New rule") if new else self.tr("Edit rule"))
        self.name.setText(r.name)
        self.trigger.set_value(r.trigger)
        self.game_box.clear()
        self.game_box.addItem(self.tr("Any game"), rules.ANY_GAME)
        for appid, name in context.installed_games():
            self.game_box.addItem(name, str(appid))
        if r.trigger == "game" and self.game_box.findData(r.value) < 0:
            self.game_box.addItem(self._game_names().get(r.value, f"Steam app {r.value}"), r.value)
        self.game_box.setCurrentIndex(max(self.game_box.findData(r.value), 0))
        self.value.setText("" if r.trigger == "game" else r.value)
        self.lighting.set_value(r.lighting if self._has_lights() else None)
        self.lighting_box.setVisible(self._has_lights())
        self.color.set_color(QColor(r.color))
        self.period.set_value(r.period_ms)
        self.slot_names(missing=r.profile)
        self.slot.set_value(r.profile or r.slot)
        self.delete_btn.setVisible(not new)
        self._show_value_inputs()
        self._show_lighting_inputs()
        self.pages.setCurrentIndex(1)
        self.panel.verticalScrollBar().setValue(0)

    def _show_value_inputs(self):
        trigger = self.trigger.value()
        self.game_box.setVisible(trigger == "game")
        self.value.setVisible(trigger != "game")
        self.recent.clear()
        if trigger == "app":
            self.value.setPlaceholderText(self.tr("Window class, e.g. firefox, mpv, org.kde.dolphin"))
            seen = self.engine.seen_apps
            self.value_hint.setText(self.tr("Matches the app exactly."))
        elif trigger == "title":
            self.value.setPlaceholderText(self.tr("Text in the window title, e.g. YouTube"))
            seen = []
            self.value_hint.setText(self.tr("Matches any window title containing this text, upper or lower case."))
        elif trigger == "media":
            self.value.setPlaceholderText(self.tr("Text in the title, artist or page, e.g. youtube or One Piece"))
            seen = self.engine.seen_media
            self.value_hint.setText(self.tr("Matches while something is playing (browsers, mpv, VLC, Spotify, "
                                            "anime apps…) and its title, artist or web address contains this text."))
        else:
            seen = []
            self.value_hint.setText(self.tr("Steam and Proton games are found automatically, "
                                            "including non-Steam games added to Steam."))
        why = self._why_not(trigger)
        if why:
            self.value_hint.setText(why)
        if seen:
            self.recent.addItem(self.tr("Recently seen…"), None)
            for v in seen:
                self.recent.addItem(v if len(v) <= 50 else v[:49] + "…", v)
        self.recent.setVisible(bool(seen))

    def _show_lighting_inputs(self):
        kind = self.lighting.value()
        self.color.setVisible(kind in ("color", "breathing"))
        self.period.setVisible(kind == "breathing")
        hints = {
            "art": self.tr("Takes two colors from the picture of what's playing: the album in Spotify, the "
                           "video's thumbnail, or the game's cover in your Steam library. They change with "
                           "each song."),
            "game": self.tr("Lets the game drive the lights: live events in CS2 and Dota 2, and Proton games "
                            "with Logitech lighting once the LIGHTSYNC bridge is on (Settings). Other games "
                            "get their cover art colors."),
            "screen": self.tr("Uses your Screen sampler settings from Lightsync."),
            "audio": self.tr("Uses your Audio visualizer settings from Lightsync."),
            "wave": self.tr("Uses your Color wave settings from Lightsync."),
            "dpi": self.tr("Uses your DPI colors from Lightsync."),
        }
        self.lighting_hint.setText(hints.get(kind, ""))
        self.lighting_hint.setVisible(kind in hints)

    def _save(self):
        r = self.editing
        r.name = self.name.text().strip() or self.tr("Rule")
        r.trigger = self.trigger.value() or "media"
        r.value = self.game_box.currentData() if r.trigger == "game" else self.value.text().strip()
        r.lighting = self.lighting.value() if self._has_lights() else None
        r.color = self.color.color().name()
        r.period_ms = self.period.slider.value()
        target = self.slot.value()
        r.slot, r.profile = (None, target) if isinstance(target, str) else (target, None)
        if not r.value:
            self.value_hint.setText(self.tr("Type what to look for first."))
            return
        if not r.lighting and not target and not self._has_lights():
            self.value_hint.setText(self.tr("Pick a profile for this rule to switch to."))
            return
        if self.editing_new:
            self.engine.add(r)
        else:
            self.engine.update(r)
        self._close_editor()

    def _delete(self):
        if self.editing is not None and not self.editing_new:
            rule = next((r for r in self.engine.rules if r.id == self.editing.id), self.editing)
            self.delete(rule)
        self._close_editor()

    def delete(self, rule):
        """Delete a rule; Undo puts it back where it was."""
        index = next((i for i, r in enumerate(self.engine.rules) if r.id == rule.id), len(self.engine.rules))
        self.engine.remove(rule.id)
        if self.toast:
            self.toast(self.tr("Rule “{name}” deleted").format(name=rule.name), lambda: self.engine.insert(rule, index))

    def _close_editor(self):
        self.editing = None
        self.pages.setCurrentIndex(0)
        self._show_rules()

    # ------------------------------------------------------------ page

    def _has_lights(self):
        return bool(self.state.zones) or not self.state.connected

    def refresh(self):
        self._show_intro()
        self.slot_names()
        self._show_now()
        if self.pages.currentIndex() == 0:
            self._show_rules()

    def _show_intro(self):
        self.intro.setText(self.tr("The mouse follows what you do: a game, an app, a video. The first rule that "
                                   "matches wins; when none does, your profile comes back."))

    def profile_name(self, key):
        """What a profile on the computer is called, or None if it's gone."""
        return self.state.name_of(key) if self.state.computer_profile(key) is not None else None

    def slot_names(self, missing=None):
        """Every profile a rule can switch to. missing: one its rule has, listed even if it was deleted."""
        s = self.state
        choices = [(None, self.tr("Don't change"))]
        for n in range(1, (len(s.profiles) or 5) + 1):  # the HERO's 5 until a mouse is read
            profile = s.profile(n) if n <= len(s.profiles) else None
            choices.append((n, self.tr("Slot {value}").format(value=n) +
                            (f" · {profile.label}" if profile and profile.label else "")))
        choices += [(item.id, self.tr("{name} · on this computer").format(name=s.name_of(item.id)))
                    for item in s.computer_profiles()]
        missing = missing or (self.editing.profile if self.editing else None)
        if missing and missing not in [key for key, _ in choices]:
            choices.append((missing, self.tr("A profile that isn't there any more")))
        self.slot.set_choices(choices)
