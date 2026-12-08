"""GAMES & APPS page: rules that change lighting or profile for a game, app, window or video."""

import copy
from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QLabel, QLineEdit, QMenu,
                               QPushButton, QVBoxLayout, QWidget)

from ... import context, rules
from ...rules import LIGHTING, TRIGGERS, Rule
from .. import theme
from ..widgets import Card, ChoiceList, ColorPicker, SliderRow, Switcher, heading, muted
from . import Page


class RuleCard(Card):
    def __init__(self, page, rule, active, game_names):
        super().__init__()
        self.setProperty("active", "true" if active else "false")
        top = QHBoxLayout()
        name = QLabel(rule.name)
        name.setStyleSheet("font-weight: 600; font-size: 14px;")
        top.addWidget(name)
        if active:
            badge = QLabel(self.tr("ACTIVE"))
            badge.setStyleSheet(f"color: {theme.ACCENT}; font-size: 11px; font-weight: 600; letter-spacing: 1px;")
            top.addWidget(badge)
        top.addStretch()
        on = QCheckBox()
        on.setToolTip(self.tr("Turn this rule on or off"))
        on.setChecked(rule.enabled)
        on.toggled.connect(lambda v: page.engine.update(replace(rule, enabled=v)))
        top.addWidget(on)
        self.body.addLayout(top)
        self.body.addWidget(muted(rule.describe_trigger(game_names)))
        action = QHBoxLayout()
        if rule.lighting in ("color", "breathing"):
            dot = QLabel("●")
            dot.setStyleSheet(f"color: {rule.color}; font-size: 15px;")
            action.addWidget(dot)
        action.addWidget(muted(rule.describe_action(), "Faint"), 1)
        self.body.addLayout(action)
        buttons = QHBoxLayout()
        edit = QPushButton(self.tr("Edit"))
        edit.clicked.connect(lambda: page.edit(rule))
        buttons.addWidget(edit)
        for text, step, tip in (("↑", -1, self.tr("Check this rule earlier")),
                                ("↓", 1, self.tr("Check this rule later"))):
            b = QPushButton(text)
            b.setObjectName("Flat")
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, s=step: page.engine.move(rule.id, s))
            buttons.addWidget(b)
        buttons.addStretch()
        delete = QPushButton(self.tr("Delete"))
        delete.setObjectName("Flat")
        delete.clicked.connect(lambda: page.engine.remove(rule.id))
        buttons.addWidget(delete)
        self.body.addLayout(buttons)


class GamesPage(Page):
    icon = "games"

    @property
    def title(self):
        return self.tr("GAMES & APPS")

    def __init__(self, state, view, keylabels, engine):
        super().__init__(state, view, keylabels)
        self.engine = engine
        self.editing = None
        self.pages = Switcher()
        self.pages.addWidget(self._list_page())
        self.pages.addWidget(self._editor_page())
        self.layout.addWidget(self.pages)
        self.layout.addStretch()
        self._show_intro()
        engine.changed.connect(self._engine_changed)

    # ------------------------------------------------------------ list

    def _list_page(self):
        w = QWidget()
        col = QVBoxLayout(w)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(14)
        title = QLabel(self.tr("Games & apps"))
        title.setObjectName("Title")
        col.addWidget(title)
        self.intro = muted("", "Faint")
        col.addWidget(self.intro)
        now = Card()
        now.body.addWidget(heading(self.tr("Right now")))
        self.now = muted("")
        self.now.setTextFormat(Qt.TextFormat.PlainText)
        now.body.addWidget(self.now)
        col.addWidget(now)
        col.addWidget(heading(self.tr("Rules")))
        self.rule_list = QVBoxLayout()
        self.rule_list.setSpacing(10)
        col.addLayout(self.rule_list)
        self.add_btn = QPushButton(self.tr("+  Add rule"))
        self.add_btn.setObjectName("Primary")
        self.add_menu = QMenu(self.add_btn)
        self.add_menu.aboutToShow.connect(self._fill_add_menu)
        self.add_btn.setMenu(self.add_menu)
        col.addWidget(self.add_btn)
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
            m.addAction(f"{template.name}  ·  {template.describe_action()}",
                        lambda t=template: self.edit(replace(t, id=rules.new_id()), new=True))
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
            self.now.setText(e.error or self.tr("Not watching yet."))
            return
        ctx = e.context
        lines = []
        if ctx is None:
            lines.append(self.tr("Looking…"))
        else:
            if ctx.game:
                lines.append(self.tr("Game: {name}").format(name=ctx.game.name))
            if ctx.app:
                title = ctx.title if len(ctx.title) <= 60 else ctx.title[:59] + "…"
                sub_title = f" — {title}" if title else ""
                lines.append(self.tr("In front: {app}{sub}").format(app=ctx.app, sub=sub_title))
            for m in [m for m in ctx.media if m.status == "Playing"][:2]:
                m_title = m.title or self.tr("(untitled)")
                player = m.identity or m.player
                lines.append(self.tr("Playing: {title} · {player}").format(title=m_title, player=player))
        lines.append(self.tr("Rule: {name}").format(name=e.active.name) if e.active else self.tr("No rule matches"))
        for source, problem in (e.watcher.errors or {}).items():
            lines.append(f"({source}: {problem})")
        self.now.setText("\n".join(lines))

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
        col.addWidget(heading(self.tr("Name")))
        self.name = QLineEdit()
        self.name.setMaxLength(40)
        col.addWidget(self.name)

        col.addWidget(heading(self.tr("When")))
        triggers = [(k, self.tr(v)) for k, v in TRIGGERS.items()]
        self.trigger = ChoiceList(triggers, columns=2)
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
        self.lighting = ChoiceList(lighting, columns=2)
        self.lighting.changed.connect(lambda _: self._show_lighting_inputs())
        lcol.addWidget(self.lighting)
        self.color = ColorPicker()
        lcol.addWidget(self.color)
        self.period = SliderRow(self.tr("Breathing speed"), 1000, 12000, "{:,} ms", step=100)
        lcol.addWidget(self.period)
        self.lighting_hint = muted("", "Faint")
        lcol.addWidget(self.lighting_hint)
        col.addWidget(self.lighting_box)

        col.addWidget(heading(self.tr("Profile slot")))
        col.addWidget(muted(self.tr("Switch to an onboard profile (its DPI levels, buttons and report rate) "
                                    "while the rule matches."), "Faint"))
        slot_choices = [(None, self.tr("Don't change"))] + [(n, self.tr("Slot {n}").format(n=n)) for n in range(1, 6)]
        self.slot = ChoiceList(slot_choices, columns=3)
        col.addWidget(self.slot)

        row = QHBoxLayout()
        save = QPushButton(self.tr("Save rule"))
        save.setObjectName("Primary")
        save.clicked.connect(self._save)
        row.addWidget(save)
        cancel = QPushButton(self.tr("Cancel"))
        cancel.clicked.connect(self._close_editor)
        row.addWidget(cancel)
        row.addStretch()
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
        self.slot.set_value(r.slot)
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
            "art": self.tr("Takes two colors from the game's cover art in your Steam library."),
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
        r.slot = self.slot.value()
        if not r.value:
            self.value_hint.setText(self.tr("Type what to look for first."))
            return
        if not r.lighting and not r.slot and not self._has_lights():
            self.value_hint.setText(self.tr("Pick a profile slot for this rule to switch to."))
            return
        if self.editing_new:
            self.engine.add(r)
        else:
            self.engine.update(r)
        self._close_editor()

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
        self.intro.setText(
            self.tr("Make the mouse react to what you're doing: a game, an app, a YouTube video or an anime. "
                    "The first rule that matches wins; when none does, your normal lighting and profile come back.")
            if self._has_lights() else
            self.tr("Switch the mouse's profile for what you're doing: a game, an app, a YouTube video or an "
                    "anime. The first rule that matches wins; when none does, your normal profile comes back."))

    def slot_names(self):
        count = len(self.state.profiles) or 5  # the HERO's 5 until a mouse is read
        for n, button in enumerate(self.slot.group.buttons()):
            value = self.slot.values[n]
            if value:
                button.setVisible(value <= count)
                profile = self.state.profile(value) if value <= len(self.state.profiles) else None
                name_suffix = f" · {profile.label}" if profile and profile.label else ""
                button.setText(self.tr("Slot {value}").format(value=value) + name_suffix)
