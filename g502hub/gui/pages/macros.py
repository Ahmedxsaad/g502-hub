"""MACROS page: make and edit macros. Assigning them to buttons happens on Assignments."""

import copy
import time

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QKeySequence, QPainter, QShortcut
from PySide6.QtWidgets import (QAbstractItemView, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QListWidgetItem, QPushButton, QScrollArea, QSpinBox, QToolButton, QVBoxLayout,
                               QWidget)

from ... import keys, macros
from ...buttons import HERO_BUTTONS
from ...macros import Macro, Step
from .. import labels, theme
from ..widgets import ChoiceList, Dropdown, KeyCapture, SegmentBar, Switcher, heading, key_chips, muted
from . import Page

STEP_ICONS = {"key": "keyboard", "key-down": "keyboard", "key-up": "keyboard", "text": "keyboard", "delay": "timer",
              "click": "assignments", "button-down": "assignments", "button-up": "assignments", "scroll": "assignments",
              "hscroll": "assignments", "move": "assignments", "media": "audio"}

MEDIA = ["play-pause", "next", "previous", "stop", "volume-up", "volume-down", "mute"]
# By the HERO's slot number for each spot (device.Model.positions)
BUTTON_NAMES = {slot: b.short for slot, b in enumerate(HERO_BUTTONS)}


class Recorder(QPushButton):
    """Toggle on, then type: every key press and release is kept with its timing."""

    def __init__(self, on_done):
        super().__init__()
        self.setText(self.tr("●  Record keys"))
        self.setCheckable(True)
        self.on_done = on_done
        self.events = []
        self._mods = 0
        self.toggled.connect(self._toggled)

    def _toggled(self, on):
        self.setText(self.tr("■  Stop recording (Esc)") if on else self.tr("●  Record keys"))
        if on:
            self.events, self._mods = [], 0
            self.setFocus()
            self.grabKeyboard()
        else:
            self.releaseKeyboard()
            if self.events:
                self.on_done(macros.from_recording(self.events))

    def _record(self, e, down):
        if e.isAutoRepeat():
            return
        code = e.nativeScanCode() - 8
        if down and code == 1 and not self._mods:  # Esc stops
            self.setChecked(False)
            return
        if code in keys.EVDEV_TO_MODIFIER:
            bit = keys.EVDEV_TO_MODIFIER[code]
            self._mods = self._mods | bit if down else self._mods & ~bit
            self.events.append((time.monotonic(), 0, bit, down))
            return
        usage = keys.EVDEV_TO_HID.get(code)
        if usage:
            self.events.append((time.monotonic(), usage, 0, down))

    def keyPressEvent(self, e):
        if self.isChecked():
            self._record(e, True)
        else:
            super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if self.isChecked():
            self._record(e, False)
        else:
            super().keyReleaseEvent(e)


class MacroCard(QFrame):
    """A macro in the list: its name, where it runs, what it does and which button it's on.
    Clicking it opens it in the editor."""

    def __init__(self, page, macro, selected=False):
        super().__init__()
        self.setObjectName("MacroCard")
        self.setProperty("selected", "true" if selected else "false")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.page, self.macro = page, macro
        col = QVBoxLayout(self)
        col.setContentsMargins(16, 14, 14, 14)
        col.setSpacing(6)
        top = QHBoxLayout()
        name = QLabel(macro.name)
        name.setObjectName("CardTitle")
        top.addWidget(name, 1)
        on_mouse = macro.target == "mouse"
        tag = QLabel((self.tr("On the mouse") if on_mouse else self.tr("Run by the app")).upper())
        tag.setObjectName("MouseTag" if on_mouse else "AppTag")
        top.addWidget(tag)
        col.addLayout(top)
        col.addWidget(muted(labels.macro_summary(macro, where=False)))  # the tag says where it runs
        uses = page.engine.uses(macro.id)
        where_parts = []
        for slot, layer, b in uses:
            positions = page.state.positions
            b_name = BUTTON_NAMES.get(positions[b] if b < len(positions) else b, b)
            if isinstance(slot, str):  # a profile on this computer: its own name
                name = page.state.name_of(slot)
                where_parts.append(self.tr("{button} with G-Shift · {name}").format(button=b_name, name=name)
                                   if layer else f"{b_name} · {name}")
            elif layer:
                where_parts.append(self.tr("{button} with G-Shift · slot {slot}").format(button=b_name, slot=slot))
            else:
                where_parts.append(self.tr("{button} · slot {slot}").format(button=b_name, slot=slot))
        on = QHBoxLayout()
        on.setSpacing(6)
        icon = QLabel()
        icon.setPixmap(theme.icon("assignments" if uses else "off", color=theme.FAINT, size=13).pixmap(13, 13))
        on.addWidget(icon)
        uses_text = self.tr("On {where}").format(where=", ".join(where_parts)) if uses else self.tr("Not on a button yet")
        text = muted(uses_text, "Faint")
        text.setTextFormat(Qt.TextFormat.PlainText)  # it names profiles
        text.setToolTip("" if uses else self.tr("Pick it for a button under Buttons."))
        on.addWidget(text, 1)
        col.addLayout(on)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.page.edit(self.macro)


class StepRow(QWidget):
    """A step in the editor's list: its number, an icon, what it does (keys as caps) and how
    long it holds, with × to remove it."""

    removed = Signal()

    def __init__(self, n, step, combo):
        super().__init__()
        row = QHBoxLayout(self)
        row.setContentsMargins(10, 0, 8, 0)
        row.setSpacing(12)
        grip = QLabel("⋮⋮")
        grip.setObjectName("Faint")
        grip.setToolTip(self.tr("Drag to reorder"))
        row.addWidget(grip)
        index = QLabel(str(n))
        index.setObjectName("StepIndex")
        index.setFixedWidth(14)
        row.addWidget(index)
        icon = QLabel()
        icon.setPixmap(theme.icon(STEP_ICONS.get(step.kind, "macros"), size=16).pixmap(16, 16))
        row.addWidget(icon)
        if step.kind == "key":
            mods, usage = macros.parse_combo(step.args["combo"])
            row.addWidget(key_chips(combo(mods, usage)), 1)
        else:
            text = QLabel(labels.step_text(step, combo))
            text.setMinimumWidth(40)
            row.addWidget(text, 1)
        if step.kind in ("key", "click"):
            hold = QLabel(f"{step.hold_ms} ms" if step.hold_ms else self.tr("tap"))
            hold.setObjectName("Faint")
            row.addWidget(hold)
        x = QToolButton()
        x.setObjectName("More")
        x.setText("×")
        x.setFixedSize(24, 24)
        x.setToolTip(self.tr("Remove"))
        x.clicked.connect(self.removed)
        row.addWidget(x)

    def sizeHint(self):
        return QSize(300, 46)


class MemoryBar(QWidget):
    """How much of the mouse's macro memory this macro uses."""

    def __init__(self):
        super().__init__()
        self.size, self.capacity = 0, 1
        self.setFixedSize(220, 30)

    def show_size(self, size, capacity):
        self.size, self.capacity = size, max(1, capacity)
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        f = theme.font(10, QFont.Weight.Bold)
        f.setCapitalization(QFont.Capitalization.AllUppercase)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.4)
        p.setFont(f)
        p.setPen(QColor(theme.FAINT))
        p.drawText(QRectF(0, 0, 220, 16), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.tr("Mouse memory"))
        p.setFont(theme.font(12, QFont.Weight.DemiBold))
        p.setPen(QColor(theme.TEXT))
        p.drawText(QRectF(0, 0, 220, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                   self.tr("{size} of {capacity} bytes").format(size=self.size, capacity=self.capacity))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.BORDER))
        p.drawRoundedRect(QRectF(0, 22, 220, 6), 3, 3)
        share = min(1.0, self.size / self.capacity)
        p.setBrush(QColor(theme.ACCENT if share < 0.85 else theme.AMBER))
        p.drawRoundedRect(QRectF(0, 22, max(6.0, 220 * share), 6), 3, 3)


class MacrosPage(Page):
    icon = "macros"

    @property
    def title(self):
        return self.tr("MACROS")

    full = True  # the list and the editor side by side, no settings column

    def __init__(self, state, view, keylabels, engine):
        super().__init__(state, view, keylabels)
        self.engine = engine
        self.toast = None  # set by the window: a note with Undo
        self.close_toast = lambda undo: None  # and this too: takes that note away
        self._undo_steps = None  # what Undo does in the note about removed steps
        self.editing, self.editing_new = None, False
        self._showing_sequence = False
        self.center = QWidget()
        row = QHBoxLayout(self.center)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        left = QScrollArea()
        left.setWidgetResizable(True)
        left.setFixedWidth(412)
        left.setWidget(self._list_page())
        row.addWidget(left)
        self.right = QScrollArea()
        self.right.setWidgetResizable(True)
        self.pages = Switcher()
        self.pages.addWidget(self._empty_page())
        self.pages.addWidget(self._editor_page())
        holder = QWidget()
        hcol = QVBoxLayout(holder)
        hcol.setContentsMargins(0, 12, 24, 24)
        hcol.addWidget(self.pages)
        self.right.setWidget(holder)
        row.addWidget(self.right, 1)
        engine.changed.connect(self._show_list)

    # ------------------------------------------------------------ list

    def _list_page(self):
        w = QWidget()
        col = QVBoxLayout(w)
        col.setContentsMargins(32, 16, 24, 24)
        col.setSpacing(16)
        head = QHBoxLayout()
        title = QLabel(self.tr("Macros"))
        title.setObjectName("Title")
        title.setWordWrap(True)  # a long title wraps rather than widen the column
        head.addWidget(title, 1)
        new = QPushButton(self.tr("+  New macro"))
        new.setObjectName("Primary")
        new.clicked.connect(lambda: self.edit(Macro(self.tr("New macro"), []), new=True))
        head.addWidget(new, 0, Qt.AlignmentFlag.AlignTop)
        col.addLayout(head)
        lead = QLabel(self.tr("Saved on the mouse, a macro plays on any computer: keys, media keys, clicks, "
                              "scrolling and waits. Run by G502 Hub, it can also type text, repeat while you "
                              "hold the button and play steps when you let go, but needs the app running."))
        lead.setObjectName("Muted")
        lead.setWordWrap(True)
        col.addWidget(lead)
        self.list_col = QVBoxLayout()
        self.list_col.setSpacing(10)
        col.addLayout(self.list_col)
        col.addStretch()
        return w

    def _empty_page(self):
        w = QFrame()
        w.setObjectName("EditorCard")
        col = QVBoxLayout(w)
        col.setContentsMargins(24, 24, 24, 24)
        col.addStretch()
        icon = QLabel()
        icon.setPixmap(theme.icon("macros", color=theme.FAINT, size=40).pixmap(40, 40))
        icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col.addWidget(icon)
        hint = QLabel(self.tr("Pick a macro to edit it, or make a new one."))
        hint.setObjectName("Muted")
        hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hint.setWordWrap(True)
        col.addWidget(hint)
        col.addStretch()
        return w

    def _show_list(self):
        while self.list_col.count():
            item = self.list_col.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        open_id = self.editing.id if self.editing is not None and not self.editing_new else None
        for macro in self.engine.macros:
            self.list_col.addWidget(MacroCard(self, macro, selected=macro.id == open_id))
        if not self.engine.macros:
            self.list_col.addWidget(muted(self.tr("No macros yet."), "Faint"))

    # ------------------------------------------------------------ editor

    def _editor_page(self):
        w = QFrame()
        w.setObjectName("EditorCard")
        col = QVBoxLayout(w)
        col.setContentsMargins(24, 24, 24, 24)
        col.setSpacing(18)
        self.editor_title = QLabel(self.tr("Macro"))  # said by the list's selection; kept for the tour
        self.editor_title.hide()
        top = QHBoxLayout()
        self.name = QLineEdit()
        self.name.setObjectName("MacroName")
        self.name.setMaxLength(40)
        self.name.setPlaceholderText(self.tr("Name"))
        self.name.setMinimumWidth(160)
        self.name.setMaximumWidth(360)
        top.addWidget(self.name, 1)
        top.addStretch()
        self.memory = MemoryBar()
        top.addWidget(self.memory)
        col.addLayout(top)
        modes_row = QHBoxLayout()
        modes_row.setSpacing(16)
        runs = QVBoxLayout()
        runs.setSpacing(8)
        runs.addWidget(heading(self.tr("Runs")))
        targets = [("mouse", self.tr("Saved on the mouse")), ("app", self.tr("Run by G502 Hub"))]
        self.target = SegmentBar(targets, height=40)
        self.target.changed.connect(lambda _: self._update())
        runs.addWidget(self.target)
        modes_row.addLayout(runs, 1)
        plays = QVBoxLayout()
        plays.setSpacing(8)
        plays.addWidget(heading(self.tr("Plays")))
        modes = [
            ("once", self.tr("Once per press")),
            ("while-held", self.tr("Repeats while held")),
            ("toggle", self.tr("Press to start, again to stop")),
            ("sequence", self.tr("On press, while held and on release")),
        ]
        self.mode = Dropdown(modes)
        self.mode.setFixedHeight(40)
        self.mode.changed.connect(lambda _: self._update())
        plays.addWidget(self.mode)
        modes_row.addLayout(plays, 1)
        col.addLayout(modes_row)
        self.capacity = muted("", "Faint")
        col.addWidget(self.capacity)

        steps_head = QHBoxLayout()
        self.steps_heading = heading(self.tr("Steps"))
        steps_head.addWidget(self.steps_heading)
        steps_head.addStretch()
        drag = QLabel(self.tr("Drag to reorder"))
        drag.setObjectName("Faint")
        steps_head.addWidget(drag)
        col.addLayout(steps_head)
        self.part_tabs = SegmentBar([(0, self.tr("On press")), (1, self.tr("While held")), (2, self.tr("On release"))],
                                    height=36)
        self.part_tabs.set_value(0)
        self.part_tabs.index = lambda: self.part_tabs.value() or 0
        self.part_tabs.set_index = self.part_tabs.set_value
        self.part_tabs.changed.connect(lambda _: self._show_steps())
        col.addWidget(self.part_tabs)
        self.part_hint = muted("", "Faint")
        col.addWidget(self.part_hint)
        self.steps = QListWidget()
        self.steps.setObjectName("Steps")
        self.steps.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.steps.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.steps.setSpacing(2)
        self.steps.setMinimumHeight(150)
        self.steps.itemSelectionChanged.connect(self._selection_changed)
        # Several steps dragged together are moved one by one: only then is the new order known
        self._drop_timer = QTimer(self.steps, singleShot=True, interval=0, timeout=self._dragged)
        self.steps.model().rowsMoved.connect(lambda *_: self._drop_timer.start())
        delete = QShortcut(QKeySequence(Qt.Key.Key_Delete), self.steps, self._remove)
        delete.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        col.addWidget(self.steps)
        row = QHBoxLayout()
        for text, tip, fn in (("↑", self.tr("Move up"), lambda: self._move(-1)), ("↓", self.tr("Move down"), lambda: self._move(1))):
            b = QPushButton(text)
            b.setObjectName("Quiet")
            b.setToolTip(tip)
            b.clicked.connect(fn)
            row.addWidget(b)
        self.remove_btn = QPushButton(self.tr("Remove"))
        self.remove_btn.setObjectName("Quiet")
        self.remove_btn.setIcon(theme.icon("trash"))
        self.remove_btn.setToolTip(self.tr("Removes the selected steps, like the Delete key. Click with Shift or Ctrl "
                                           "to select several, or press Ctrl+A for all of them."))
        self.remove_btn.clicked.connect(lambda: self._remove())
        row.addWidget(self.remove_btn)
        row.addStretch()
        self.hold_label = QLabel(self.tr("Hold for"))
        self.hold_label.setObjectName("Muted")
        row.addWidget(self.hold_label)
        self.hold = QSpinBox()
        self.hold.setRange(0, 60000)
        self.hold.setSingleStep(10)
        self.hold.setSuffix(" ms")
        self.hold.setSpecialValueText(self.tr("a tap"))
        self.hold.valueChanged.connect(self._hold_changed)
        row.addWidget(self.hold)
        col.addLayout(row)
        self.hold_hint = muted("", "Faint")  # see _selection_changed
        col.addWidget(self.hold_hint)

        col.addWidget(heading(self.tr("Add a step")))
        self.add_tabs = SegmentBar([(0, self.tr("Key")), (1, self.tr("Text")), (2, self.tr("Wait")), (3, self.tr("Mouse")),
                                    (4, self.tr("Media"))], height=38)
        self.add_tabs.set_value(0)
        col.addWidget(self.add_tabs)
        adders = Switcher()
        self.add_tabs.changed.connect(adders.setCurrentIndex)
        col.addWidget(adders)

        key_page, kcol = self._column()
        krow = QHBoxLayout()
        krow.setSpacing(10)
        capture = KeyCapture()
        capture.captured.connect(lambda mods, usage: self._add(Step("key", {"combo": keys.combo_name(mods, usage)})))
        krow.addWidget(capture, 1)
        self.recorder = Recorder(self._recorded)
        self.recorder.setObjectName("Record")
        self.recorder.setMinimumHeight(44)
        krow.addWidget(self.recorder)
        kcol.addLayout(krow)
        kcol.addWidget(muted(self.tr("Recording keeps the waits between your key presses."), "Faint"))
        adders.addWidget(key_page)

        text_page, tcol = self._column()
        trow = QHBoxLayout()
        self.text = QLineEdit()
        self.text.setPlaceholderText(self.tr("Text to type, e.g. gg wp"))
        trow.addWidget(self.text, 1)
        add_text = QPushButton(self.tr("Add text"))
        add_text.clicked.connect(lambda: self.text.text() and self._add(Step("text", {"text": self.text.text()})))
        trow.addWidget(add_text)
        tcol.addLayout(trow)
        adders.addWidget(text_page)

        wait_page, wcol = self._column()
        wrow = QHBoxLayout()
        self.wait = QSpinBox()
        self.wait.setRange(1, 60000)
        self.wait.setValue(100)
        self.wait.setSuffix(" ms")
        wrow.addWidget(self.wait, 1)
        add_wait = QPushButton(self.tr("Add wait"))
        add_wait.clicked.connect(lambda: self._add(Step("delay", {"ms": self.wait.value()})))
        wrow.addWidget(add_wait)
        wcol.addLayout(wrow)
        adders.addWidget(wait_page)

        mouse_page, mcol = self._column()
        mouse_buttons = [
            ("left", self.tr("Left click")),
            ("right", self.tr("Right click")),
            ("middle", self.tr("Middle click")),
            ("back", self.tr("Back")),
            ("forward", self.tr("Forward")),
        ]
        clicks = ChoiceList(mouse_buttons, columns=3)
        clicks.changed.connect(lambda b: (self._add(Step("click", {"button": b})), clicks.set_value(None)))
        mcol.addWidget(clicks)
        scroll = QHBoxLayout()
        for text, amount in ((self.tr("Scroll up"), 1), (self.tr("Scroll down"), -1)):
            b = QPushButton(text)
            b.clicked.connect(lambda _=False, a=amount: self._add(Step("scroll", {"amount": a})))
            scroll.addWidget(b)
        mcol.addLayout(scroll)
        adders.addWidget(mouse_page)

        media_page, ecol = self._column()
        media = ChoiceList([(m, labels.CONSUMER_LABELS.get(m, m)) for m in MEDIA if m in keys.CONSUMER], columns=3)
        media.changed.connect(lambda m: (self._add(Step("media", {"key": m})), media.set_value(None)))
        ecol.addWidget(media)
        adders.addWidget(media_page)

        col.addSpacing(8)
        foot = QHBoxLayout()
        self.delete_btn = QPushButton(self.tr("Delete macro"))
        self.delete_btn.setObjectName("Quiet")
        self.delete_btn.setIcon(theme.icon("trash"))
        self.delete_btn.clicked.connect(self._delete)
        foot.addWidget(self.delete_btn)
        foot.addStretch()
        cancel = QPushButton(self.tr("Cancel"))
        cancel.setObjectName("Quiet")
        cancel.clicked.connect(self._close)
        foot.addWidget(cancel)
        save = QPushButton(self.tr("Save macro"))
        save.setObjectName("Primary")
        save.clicked.connect(self._save)
        foot.addWidget(save)
        col.addLayout(foot)
        self.error = muted("", "Faint")
        col.addWidget(self.error)
        col.addStretch()
        return w

    @staticmethod
    def _column():
        w = QWidget()
        col = QVBoxLayout(w)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(8)
        return w, col

    def _steps_settled(self):
        """The macro was saved, left or another one opened: its removed steps can't come back."""
        if self._undo_steps is not None:
            self.close_toast(self._undo_steps)
            self._undo_steps = None

    def edit(self, macro, new=False):
        self._steps_settled()
        self.editing, self.editing_new = copy.deepcopy(macro), new
        self.editor_title.setText(self.tr("New macro") if new else self.tr("Edit macro"))
        self.name.setText(macro.name)
        self.target.set_value(macro.target)
        self.mode.set_value(macro.mode)
        self.part_tabs.set_index(0)
        self.error.setText("")
        self.delete_btn.setVisible(not new)
        self._show_steps()
        self._update()
        self.pages.setCurrentIndex(1)
        self.right.verticalScrollBar().setValue(0)
        self._show_list()

    def _part(self):
        """The steps being edited: a sequence's selected part, or all of them."""
        if self.mode.value() != "sequence":
            return self.editing.steps
        return [self.editing.steps, self.editing.hold_steps, self.editing.release_steps][self.part_tabs.index()]

    def _show_steps(self, select=()):
        """List the steps, with these ones (row numbers) selected."""
        self.steps.blockSignals(True)  # with nothing selected for a moment, the hold box would lose the focus
        self.steps.clear()
        for n, step in enumerate(self._part(), 1):
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, n - 1)
            item.setSizeHint(QSize(300, 46))
            item.setToolTip(labels.step_text(step, self.keylabels.combo))
            self.steps.addItem(item)
            row = StepRow(n, step, self.keylabels.combo)
            row.removed.connect(lambda i=n - 1: self._remove([i]))
            self.steps.setItemWidget(item, row)
        self.steps.setFixedHeight(max(150, min(46 * 7, 48 * len(self._part()) + 8)))
        self.steps_heading.setText(self.tr("Steps · {count}").format(count=len(self._part())).upper())
        select = [i for i in select if 0 <= i < self.steps.count()]
        if select:
            self.steps.setCurrentRow(select[-1])
            for i in select:
                self.steps.item(i).setSelected(True)
        self.steps.blockSignals(False)
        self._selection_changed()
        self._update()

    def _selected(self):
        """The rows selected, top to bottom."""
        if self.editing is None:
            return []
        return sorted(i.row() for i in self.steps.selectedIndexes() if i.row() < len(self._part()))

    def _held_steps(self):
        """The selected steps that have a hold time: key presses and clicks."""
        return [step for step in (self._part()[i] for i in self._selected()) if step.kind in ("key", "click")]

    def _selection_changed(self):
        self.remove_btn.setEnabled(bool(self._selected()))
        holds = self._held_steps()
        self.hold.blockSignals(True)
        self.hold.setValue(holds[0].hold_ms if holds else 0)
        self.hold.blockSignals(False)
        self.hold.setEnabled(bool(holds))
        self.hold_label.setEnabled(bool(holds))
        self.hold_hint.setText(self.tr("To hold it with no time limit, use Toggle on the Buttons page instead.") if holds
                               else self.tr("Select a key or click step to set how long it's held down."))

    def _hold_changed(self, ms):
        steps = self._held_steps()
        for step in steps:
            if ms:
                step.args["hold_ms"] = ms
            else:
                step.args.pop("hold_ms", None)
        if steps:
            self._show_steps(select=self._selected())

    def _add(self, step):
        """Add a step after the selected ones, or at the end."""
        rows = self._selected()
        at = rows[-1] + 1 if rows else len(self._part())
        self._part().insert(at, step)
        self._show_steps(select=[at])

    def _recorded(self, steps):
        for step in steps:
            self._add(step)

    def _dragged(self, *_):
        """Steps were dragged elsewhere: put them in the list's new order."""
        if self.editing is None or self.steps.count() != len(self._part()):
            return  # closed, or another macro's steps are shown by now
        order = [self.steps.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.steps.count())]
        part = self._part()
        moved = [part[i] for i in order]
        part[:] = moved
        self._show_steps(select=self._selected())

    def _delete(self):
        if self.editing is not None and not self.editing_new:
            macro = next((m for m in self.engine.macros if m.id == self.editing.id), self.editing)
            uses = list(self.engine.uses(macro.id))
            self.engine.delete(macro.id)
            if self.toast:
                self.toast(self.tr("Macro “{name}” deleted").format(name=macro.name),
                           lambda: self._undelete(macro, uses))
        self._close()

    def _undelete(self, macro, uses):
        """Bring a deleted macro back, on the buttons it was on."""
        self.engine.save(macro)
        for slot, layer, button in uses:
            self.engine.assign(slot, layer, button, macro.id)

    def _move(self, d):
        """Move the selected steps up (-1) or down (1), unless the first or last of them is at the end already."""
        rows, s = self._selected(), self._part()
        if not rows or not 0 <= (rows[0] if d < 0 else rows[-1]) + d < len(s):
            return
        for i in rows if d < 0 else reversed(rows):
            s[i], s[i + d] = s[i + d], s[i]
        self._show_steps(select=[i + d for i in rows])

    def _remove(self, rows=None):
        """Remove these steps, or the selected ones. Several at once can be brought back."""
        rows = self._selected() if rows is None else rows
        if self.editing is None or not rows:
            return
        macro, part = self.editing, self._part()
        gone = [(i, part[i]) for i in rows]
        for i in reversed(rows):
            del part[i]
        self._show_steps(select=[min(rows[0], len(part) - 1)])
        if len(rows) > 1 and self.toast:
            self._undo_steps = lambda: self._put_back(macro, part, gone)
            self.toast(self.tr("Steps removed: {count}").format(count=len(rows)), self._undo_steps)

    def _put_back(self, macro, part, gone):
        if self.editing is not macro:
            return  # it was saved without them, or left as it was
        for i, step in gone:
            part.insert(min(i, len(part)), step)
        if self._part() is part:
            self._show_steps(select=[i for i, _ in gone])
        else:
            self._update()

    def _update(self):
        """Keep the choices consistent and show how much mouse memory the macro needs."""
        if self.editing is None:
            return
        on_mouse = self.target.value() == "mouse"
        for value in self.mode.values:
            self.mode.set_choice_enabled(value, not on_mouse or value == "once")
        if on_mouse and self.mode.value() != "once":
            self.mode.set_value("once")
        sequence = self.mode.value() == "sequence"
        self.part_tabs.setVisible(sequence)
        self.part_hint.setVisible(sequence)
        if sequence != self._showing_sequence:  # the list shows other steps now
            self._showing_sequence = sequence
            self.part_tabs.set_index(0)
            self._show_steps()
            return
        self.part_hint.setText([
            self.tr("Plays once when you press the button."),
            self.tr("Repeats until you let go of the button."),
            self.tr("Plays when you let go of the button."),
        ][self.part_tabs.index()])
        if not on_mouse:
            self.memory.hide()
            self.capacity.setText(self.tr("Runs from the app, so there's no size limit. Its button does nothing "
                                          "while G502 Hub isn't running."))
            self.capacity.show()
            return
        trial = Macro(self.name.text() or self.tr("Macro"), self.editing.steps, mode="once", target="mouse")
        try:
            size = macros.onboard_size(trial, self.keylabels.typing)
            self.memory.show_size(size, macros.ONBOARD_CAPACITY)
            self.memory.show()
            self.capacity.setText(self.tr("Uses {size} of {capacity} bytes of mouse memory.").format(
                size=size, capacity=macros.ONBOARD_CAPACITY))
            self.capacity.hide()  # the bar says it
        except macros.MacroError as e:
            self.memory.hide()
            self.capacity.setText(self.tr("Can't be saved on the mouse: {error}. Choose “Run by G502 Hub” instead.").format(error=e))
            self.capacity.show()

    def _save(self):
        m = self.editing
        m.name = self.name.text().strip() or self.tr("Macro")
        m.target = self.target.value() or "app"
        m.mode = self.mode.value() or "once"
        if not any(m.parts()):
            self.error.setText(self.tr("Add at least one step."))
            return
        if m.target == "mouse":
            try:
                macros.to_onboard(m, self.keylabels.typing)
            except macros.MacroError as e:
                self.error.setText(self.tr("Can't be saved on the mouse: {error}").format(error=e))
                return
        self.engine.save(m)
        self._close()

    def _close(self):
        if self.recorder.isChecked():
            self.recorder.setChecked(False)
        self._steps_settled()
        self.editing = None
        self.editing_new = False
        self.pages.setCurrentIndex(0)
        self._show_list()

    def refresh(self):
        self._show_list()
