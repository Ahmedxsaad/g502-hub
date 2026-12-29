"""ASSIGNMENTS page: what each button does, on the primary and G-Shift layers."""

from PySide6.QtCore import QT_TRANSLATE_NOOP, Qt
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from ... import computer, keys
from ...buttons import HERO_BUTTONS
from ...onboard import SPECIAL_CODES, Consumer, Disabled, Key, MouseButton, Special, Unassigned
from .. import labels, theme
from ..macro_engine import toggleable
from ..widgets import (ActionList, Card, ChoiceList, KeyCapture, LinkButton, SegmentBar, Segmented, Switch,
                       heading, key_chips, muted, page_heading)
from . import Page

LEFT_CLICK = MouseButton(0x0001)

MEDIA = ["play-pause", "next-track", "prev-track", "stop", "mute", "volume-up", "volume-down",
         "browser-back", "browser-forward", "browser-refresh", "browser-home", "browser-search",
         "file-browser", "calculator", "mail", "brightness-up", "brightness-down"]

# Keys the mouse can send but hardly any keyboard has, so they can't be pressed into KeyCapture (#25)
EXTRA_KEYS = [f"f{n}" for n in range(13, 25)]

# (label, modifiers, character typed on the user's layout, or a key name)
SHORTCUTS = [
    (QT_TRANSLATE_NOOP("AssignmentsPage", "Copy"), 0x01, "c"),
    (QT_TRANSLATE_NOOP("AssignmentsPage", "Paste"), 0x01, "v"),
    (QT_TRANSLATE_NOOP("AssignmentsPage", "Cut"), 0x01, "x"),
    (QT_TRANSLATE_NOOP("AssignmentsPage", "Undo"), 0x01, "z"),
    (QT_TRANSLATE_NOOP("AssignmentsPage", "Redo"), 0x03, "z"),
    (QT_TRANSLATE_NOOP("AssignmentsPage", "Select all"), 0x01, "a"),
    (QT_TRANSLATE_NOOP("AssignmentsPage", "Save"), 0x01, "s"),
    (QT_TRANSLATE_NOOP("AssignmentsPage", "Find"), 0x01, "f"),
    (QT_TRANSLATE_NOOP("AssignmentsPage", "New tab"), 0x01, "t"),
    (QT_TRANSLATE_NOOP("AssignmentsPage", "Close tab"), 0x01, "w"),
    (QT_TRANSLATE_NOOP("AssignmentsPage", "Reopen tab"), 0x03, "t"),
    (QT_TRANSLATE_NOOP("AssignmentsPage", "Next tab"), 0x01, "@tab"),
    (QT_TRANSLATE_NOOP("AssignmentsPage", "Previous tab"), 0x03, "@tab"),
    (QT_TRANSLATE_NOOP("AssignmentsPage", "Switch window"), 0x04, "@tab"),
    (QT_TRANSLATE_NOOP("AssignmentsPage", "Show desktop"), 0x08, "d"),
    (QT_TRANSLATE_NOOP("AssignmentsPage", "Lock screen"), 0x08, "l"),
    (QT_TRANSLATE_NOOP("AssignmentsPage", "Screenshot"), 0x00, "@printscreen"),
    (QT_TRANSLATE_NOOP("AssignmentsPage", "Escape"), 0x00, "@esc"),
    (QT_TRANSLATE_NOOP("AssignmentsPage", "Enter"), 0x00, "@enter"),
    (QT_TRANSLATE_NOOP("AssignmentsPage", "Delete"), 0x00, "@delete"),
    (QT_TRANSLATE_NOOP("AssignmentsPage", "Scroll Lock"), 0x00, "@scrolllock"),
]


def same_action(a, b):
    """Compare bindings by what they do, ignoring the stored filler bytes."""
    return type(a) is type(b) and a.encode()[:2] == b.encode()[:2] and (
        not isinstance(a, (MouseButton, Key, Consumer)) or a.encode() == b.encode())


class AssignmentsPage(Page):
    icon = "assignments"
    mouse_mode = "assign"

    @property
    def title(self):
        return self.tr("BUTTONS")

    def __init__(self, state, view, keylabels, engine):
        super().__init__(state, view, keylabels)
        self.engine = engine
        self.open_macros = None  # set by the window: show the Macros page
        self.slot = 5  # G6
        self.layer = 0
        page_heading(self.layout, self.tr("Buttons"), self.tr("Pick a button on the mouse, then choose what it does."))
        self.layer_tabs = Segmented([self.tr("Primary"), self.tr("G-Shift")])
        self.layer_tabs.changed.connect(self._layer_changed)
        self.layout.addWidget(self.layer_tabs)
        self.gshift_hint = muted("", "Faint")
        self.layout.addWidget(self.gshift_hint)

        # the button picked on the mouse, and what it does
        current = Card()
        current.body.setContentsMargins(14, 14, 14, 14)
        current.body.setSpacing(12)
        top = QHBoxLayout()
        top.setSpacing(14)
        self.keycap = QLabel()
        self.keycap.setObjectName("Keycap")
        self.keycap.setFixedSize(48, 48)
        self.keycap.setAlignment(Qt.AlignmentFlag.AlignCenter)
        top.addWidget(self.keycap)
        texts = QVBoxLayout()
        texts.setSpacing(4)
        self.current = QLabel()
        self.current.setObjectName("CardTitle")
        self.current.setWordWrap(True)  # a long action never widens the panel
        self.current.setMinimumWidth(60)
        texts.addWidget(self.current)
        self.detail = QStackedWidget()  # the keys of a shortcut, or the button's name
        self.button_name = QLabel()
        self.button_name.setObjectName("Muted")
        self.button_name.setMinimumWidth(40)
        self.detail.addWidget(self.button_name)
        self.detail_keys = QWidget()
        QHBoxLayout(self.detail_keys).setContentsMargins(0, 0, 0, 0)
        self.detail.addWidget(self.detail_keys)
        self.detail.setFixedHeight(22)
        self.detail.setMinimumWidth(40)
        texts.addWidget(self.detail)
        top.addLayout(texts, 1)
        self.default_btn = QPushButton(self.tr("Reset"))
        self.default_btn.setObjectName("Quiet")
        self.default_btn.setIcon(theme.icon("undo"))
        self.default_btn.setToolTip(self.tr("Restore default"))
        self.default_btn.clicked.connect(self._restore_default)
        top.addWidget(self.default_btn)
        self.disable_btn = QPushButton(self.tr("Disable"))
        self.disable_btn.setObjectName("Quiet")
        self.disable_btn.setIcon(theme.icon("off"))
        self.disable_btn.clicked.connect(lambda: self._assign(self._off_binding(), toggle=False))
        top.addWidget(self.disable_btn)
        current.body.addLayout(top)
        # 376 px for the keycap, the action and both buttons: where a language's labels don't fit
        # beside a short title, the buttons show their icons and say what they do on hover
        room = 376 - 28 - 48 - 14 - 110 - 2 * top.spacing()
        if self.default_btn.sizeHint().width() + self.disable_btn.sizeHint().width() > room:
            for b, tip in ((self.default_btn, self.tr("Restore default")), (self.disable_btn, self.tr("Disable"))):
                b.setText("")
                b.setToolTip(tip)
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet(f"background: {theme.LINE};")
        current.body.addWidget(line)
        toggle_row = QHBoxLayout()
        self.toggle_label = QLabel(self.tr("Toggle: press once to hold it down, again to let go"))
        self.toggle_label.setObjectName("Muted")
        self.toggle_label.setWordWrap(True)
        toggle_row.addWidget(self.toggle_label, 1)
        self.toggle = Switch()
        self.toggle.toggled.connect(self._toggle_changed)
        toggle_row.addWidget(self.toggle)
        current.body.addLayout(toggle_row)
        self.toggle_hint = muted("", "Faint")
        self.toggle_hint.setWordWrap(True)
        current.body.addWidget(self.toggle_hint)
        self.layout.addWidget(current)

        # everything a button can do: search it, or browse four kinds
        find = QWidget()
        fcol = QVBoxLayout(find)
        fcol.setContentsMargins(0, 0, 0, 0)
        fcol.setSpacing(12)
        self.search = QLineEdit()
        self.search.setObjectName("Search")
        self.search.setPlaceholderText(self.tr("Search every action"))
        self.search.setClearButtonEnabled(True)
        self.search.addAction(theme.icon("search", color=theme.FAINT), QLineEdit.ActionPosition.LeadingPosition)
        self.search.textChanged.connect(self._search)
        fcol.addWidget(self.search)
        self.categories = SegmentBar([(0, self.tr("Commands")), (1, self.tr("Keys")), (2, self.tr("Media")),
                                      (3, self.tr("Macros"))], height=36)
        self.categories.set_value(0)
        fcol.addWidget(self.categories)
        self.stack = QStackedWidget()
        self.categories.changed.connect(self.stack.setCurrentIndex)
        fcol.addWidget(self.stack)
        self.no_match = muted(self.tr("Nothing matches that."), "Faint")
        self.no_match.hide()
        fcol.addWidget(self.no_match)
        self.layout.addWidget(find)

        command_groups = [
            (self.tr("Mouse"), [
                (MouseButton(0x0001), self.tr("Left click")),
                (MouseButton(0x0002), self.tr("Right click")),
                (MouseButton(0x0004), self.tr("Middle click")),
                (MouseButton(0x0008), self.tr("Back")),
                (MouseButton(0x0010), self.tr("Forward")),
            ]),
            (self.tr("Scroll"), [
                (Special(SPECIAL_CODES["tilt-left"]), self.tr("Scroll left")),
                (Special(SPECIAL_CODES["tilt-right"]), self.tr("Scroll right")),
                (Special(SPECIAL_CODES["scroll-up"]), self.tr("Scroll up")),
                (Special(SPECIAL_CODES["scroll-down"]), self.tr("Scroll down")),
            ]),
            (self.tr("Sensitivity"), [
                (Special(SPECIAL_CODES["dpi-up"]), self.tr("DPI up")),
                (Special(SPECIAL_CODES["dpi-down"]), self.tr("DPI down")),
                (Special(SPECIAL_CODES["dpi-cycle"]), self.tr("DPI cycle")),
                (Special(SPECIAL_CODES["dpi-default"]), self.tr("DPI default")),
                (Special(SPECIAL_CODES["dpi-shift"]), self.tr("DPI shift (sniper)")),
            ]),
            (self.tr("Profiles"), [
                (Special(SPECIAL_CODES["profile-next"]), self.tr("Next profile")),
                (Special(SPECIAL_CODES["profile-prev"]), self.tr("Previous profile")),
                (Special(SPECIAL_CODES["profile-cycle"]), self.tr("Cycle profiles")),
            ]),
            (self.tr("Layers"), [
                (Special(SPECIAL_CODES["gshift"]), self.tr("G-Shift (hold)")),
            ]),
        ]

        self.choice_lists = []
        self.groups = []  # (caption, list) to hide a caption when a search leaves its list empty
        commands = QWidget()
        col = QVBoxLayout(commands)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(4)
        for name, choices in command_groups:
            caption = self._caption(name)
            col.addWidget(caption)
            lst = ActionList(choices)
            lst.changed.connect(self._assign)
            self.choice_lists.append(lst)
            self.groups.append((caption, lst, 0))
            col.addWidget(lst)
        col.addStretch()
        self.stack.addWidget(commands)

        keys_page = QWidget()
        col = QVBoxLayout(keys_page)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(8)
        self.capture = KeyCapture()
        self.capture.captured.connect(lambda mods, usage: self._assign(Key(mods, usage)))
        col.addWidget(self.capture)
        caption = self._caption(self.tr("Common shortcuts"))
        col.addWidget(caption)
        shortcuts, hints = [], {}
        self.shortcut_names = {}
        for i, (label, mods, char) in enumerate(SHORTCUTS):
            usage = keys.KEYS[char[1:]] if char.startswith("@") else self.keylabels.usage_for(char)
            binding = Key(mods, usage)
            shortcuts.append((binding, self.tr(label)))
            hints[i] = self.keylabels.combo(mods, usage)
            self.shortcut_names[binding.encode()] = self.tr(label)
        lst = ActionList(shortcuts, hints)
        lst.changed.connect(self._assign)
        self.choice_lists.append(lst)
        self.groups.append((caption, lst, 1))
        col.addWidget(lst)
        self.extra_caption = self._caption(self.tr("Keys most keyboards don't have"))
        col.addWidget(self.extra_caption)
        lst = ChoiceList([(Key(0, keys.KEYS[k]), self.keylabels.key(keys.KEYS[k])) for k in EXTRA_KEYS], columns=6,
                         kind="KeyChip")
        lst.changed.connect(self._assign)
        self.choice_lists.append(lst)
        self.extra_keys = lst
        col.addWidget(lst)
        self.extra_note = muted(self.tr("Linux gives some of these another job: F20 mutes the microphone, F21 to F23 "
                                        "control the touchpad. To use them as plain keys, turn on “Use F13-F24 as "
                                        "usual function keys” in your desktop's keyboard options."), "Faint")
        col.addWidget(self.extra_note)
        col.addStretch()
        self.stack.addWidget(keys_page)

        media = QWidget()
        col = QVBoxLayout(media)
        col.setContentsMargins(0, 0, 0, 0)
        lst = ActionList([(Consumer(keys.CONSUMER[m]), labels.CONSUMER_LABELS[m]) for m in MEDIA])
        lst.changed.connect(self._assign)
        self.choice_lists.append(lst)
        self.groups.append((None, lst, 2))
        col.addWidget(lst)
        col.addStretch()
        self.stack.addWidget(media)

        macro_page = QWidget()
        col = QVBoxLayout(macro_page)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(10)
        self.macro_hint = muted("", "Faint")
        col.addWidget(self.macro_hint)
        self.macro_holder = QVBoxLayout()
        col.addLayout(self.macro_holder)
        self.macro_list = None
        make = LinkButton(self.tr("Make a macro…"))
        make.clicked.connect(lambda: self.open_macros and self.open_macros())
        col.addWidget(make)
        col.addStretch()
        self.stack.addWidget(macro_page)
        engine.changed.connect(self.refresh)
        self.layout.addStretch()

    def _caption(self, text):
        label = heading(text)
        label.setContentsMargins(12, 10, 0, 4)
        return label

    def _search(self, text):
        """Filter every list; show the first kind that still has something."""
        first, total = None, 0
        for caption, lst, page in self.groups:
            shown = lst.filter(text)
            total += shown
            if caption is not None:
                caption.setVisible(shown > 0)
            if shown and first is None:
                first = page
        searching = bool(text.strip())
        for w in (self.extra_caption, self.extra_keys, self.extra_note):
            w.setVisible(not searching)
        if searching and first is not None and self.stack.currentIndex() != first:
            self.stack.setCurrentIndex(first)
            self.categories.set_value(first)
        self.no_match.setVisible(searching and total == 0)

    def _bindings(self, profile):
        return profile.gshift if self.layer else profile.buttons

    def _off_binding(self):
        return Unassigned() if self.layer else Disabled()

    def _layer_changed(self, layer):
        self.layer = layer
        self.refresh()

    def on_view_click(self, key):
        self.slot = key
        self.refresh()

    def _assign(self, binding, toggle=None):
        """Put `binding` on the selected button; a key or mouse button toggles while the box is ticked."""
        profile = self.state.profile()
        if profile is None:
            return
        if toggle is None:
            toggle = self.toggle.isChecked()
        if self.layer == 0 and self.slot == 0 and not same_action(binding, LEFT_CLICK):
            others = [b for i, b in enumerate(profile.buttons) if i != 0 and same_action(b, LEFT_CLICK)]
            if not others:
                title = self.tr("Remove left click?")
                msg = self.tr("No other button is set to Left click. Without one you can only click "
                              "with the keyboard or touchpad until you change it back.\n\nContinue?")
                answer = QMessageBox.question(self.panel, title, msg)
                if answer != QMessageBox.StandardButton.Yes:
                    self.refresh()
                    return
        slot, layer = self.slot, self.layer
        if toggle and self._can_toggle() and toggleable(binding):
            self.engine.set_toggle(self.state.active_key, layer, slot, binding)
        else:
            self.engine.unassign_app(self.state.active_key, layer, slot)
            self.state.edit(lambda p: (p.gshift if layer else p.buttons).__setitem__(slot, binding))
        self.state.free_macro_pages()  # if this button played a macro stored in the mouse

    def _can_toggle(self):
        """Left click on G1 stays with the mouse, so clicking always works."""
        return self.layer or self.slot != 0

    def _toggle_changed(self, on):
        profile = self.state.profile()
        if profile is None:
            return
        slot = self.state.active_key
        held = self.engine.toggle_on(slot, self.layer, self.slot)
        if on and held is None:
            self._assign(self._bindings(profile)[self.slot], toggle=True)
        elif not on and held is not None:
            self._assign(held, toggle=False)
        self.refresh()

    def _describe(self, button, binding):
        """What a button does, as shown on this page."""
        slot = self.state.active_key
        held = self.engine.toggle_on(slot, self.layer, button)
        if held is not None:
            return self.tr("{action} (toggle), run by the app").format(action=labels.binding(held, self.keylabels))
        macro = self.engine.macro_on(slot, self.layer, button, binding)
        if macro:
            on_mouse = macro.target == "mouse" and not isinstance(slot, str)
            where = self.tr("saved on the mouse") if on_mouse else self.tr("run by the app")
            return f"Macro “{macro.name}”, {where}"
        return labels.binding(binding, self.keylabels)

    def _assign_macro(self, macro_id):
        def done(error):
            if error:
                err_text = self.tr("Couldn't put the macro on {button}: {error}").format(button=labels.button_name(self.slot, self.state.positions), error=error)
                self.state.status.emit("error", err_text)
            self.refresh()
        self.engine.assign(self.state.active_key, self.layer, self.slot, macro_id, done)

    def _show_macros(self, current):
        if self.macro_list is not None:
            self.macro_list.deleteLater()
        where = {"mouse": self.tr("saved on the mouse"), "app": self.tr("run by the app")}
        if isinstance(self.state.active_key, str):  # the app plays all of a computer profile
            where["mouse"] = where["app"]
        choices = [(m.id, m.name) for m in self.engine.macros]
        self.macro_list = ActionList(choices, {i: where.get(m.target, m.target) for i, m in enumerate(self.engine.macros)})
        self.macro_list.changed.connect(self._assign_macro)
        self.macro_list.set_value(current.id if current else None)
        self.macro_holder.addWidget(self.macro_list)
        self.macro_hint.setText(self.tr("Pick a macro for this button.") if choices else
                                self.tr("You don't have any macros yet."))

    def _restore_default(self):
        if self.layer:
            self._assign(Unassigned(), toggle=False)
            return
        slot = self.state.active_key
        slot = 1 if isinstance(slot, str) else slot
        factory = self.state.factory[(slot - 1) % len(self.state.factory)]
        self._assign(factory.buttons[self.slot], toggle=False)

    def refresh(self):
        profile = self.state.profile()
        if profile is None:
            return
        bindings = self._bindings(profile)
        self.view.tooltips = {i: f"{labels.button_name(i, self.state.positions)}\n{self._describe(i, bindings[i])}"
                              for i in range(len(self.state.positions))}
        self.view.set_selected([self.slot])
        current = bindings[self.slot]
        held = self.engine.toggle_on(self.state.active_key, self.layer, self.slot)
        macro = None if held else self.engine.macro_on(self.state.active_key, self.layer, self.slot, current)
        self.button_name.setText(labels.button_name(self.slot, self.state.positions))
        prefix = self.tr("G-Shift layer: ") if self.layer else ""
        self.current.setText(prefix + self._describe(self.slot, current))
        self._show_macros(macro)
        position = self.state.positions[self.slot] if self.slot < len(self.state.positions) else self.slot
        self.keycap.setText(HERO_BUTTONS[position].badge if position < len(HERO_BUTTONS) else str(self.slot + 1))
        name = self.shortcut_names.get(current.encode()) if isinstance(current, Key) and held is None else None
        if name:
            self.current.setText(prefix + name)
            layout = self.detail_keys.layout()
            while layout.count():
                item = layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()
            layout.addWidget(key_chips(labels.binding(current, self.keylabels)))
            self.detail.setCurrentWidget(self.detail_keys)
        else:
            self.detail.setCurrentWidget(self.button_name)
        self.toggle.blockSignals(True)
        self.toggle.setChecked(held is not None)
        self.toggle.blockSignals(False)
        self.toggle.setEnabled(held is not None or (self._can_toggle() and toggleable(current)))
        if not self._can_toggle():
            self.toggle.setToolTip(self.tr("G1 can't toggle, so you can always click."))
        elif held is None and not toggleable(current):
            self.toggle.setToolTip(self.tr("Set this button to a key or a mouse button first."))
        else:
            self.toggle.setToolTip("")
        hint = ""
        if held is not None:
            hint = self.tr("G502 Hub does the toggling, so this button does nothing while the app isn't running.")
        elif isinstance(self.state.active_key, str) and computer.action(current) == ("profile", None):
            hint = self.tr("This profile is on your computer: here the button goes back to the mouse's own profile.")
        self.toggle_hint.setText(hint)
        self.toggle_hint.setVisible(bool(hint))
        if held is not None:
            current = held
        for lst in self.choice_lists:
            match = next((v for v in lst.values if same_action(v, current)), None)
            lst.set_value(match)
        has_shift = any(isinstance(b, Special) and b.function == SPECIAL_CODES["gshift"] for b in profile.buttons)
        if self.layer and not has_shift:
            self.gshift_hint.setText(self.tr("No button is set to G-Shift on the primary layer yet. "
                                             "Set one (G6 works well) to use this layer."))
        elif self.layer:
            self.gshift_hint.setText(self.tr("While the G-Shift button is held, buttons do this instead."))
        else:
            self.gshift_hint.setText("")
        self.gshift_hint.setVisible(bool(self.gshift_hint.text()))
