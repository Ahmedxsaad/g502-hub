"""SCRIPTS page: per-slot G HUB-compatible Lua 5.3 editor, live syntax check, log and API reference.

Inspired by pxmouse (MIT license, https://github.com/Gianlz/pxmouse).
"""

import re

from PySide6.QtCore import QCoreApplication, QRect, QSize, Qt, QTimer, QT_TRANSLATE_NOOP
from PySide6.QtGui import (QColor, QFont, QPainter, QSyntaxHighlighter, QTextCharFormat,
                           QTextCursor, QTextFormat)
from PySide6.QtWidgets import (QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QMessageBox, QPlainTextEdit,
                               QPushButton, QScrollArea, QSplitter, QTextEdit, QVBoxLayout, QWidget)

from ... import scripts
from ...effects import luaenv
from .. import theme
from ..chrome import Menu
from ..widgets import ElideButton, ElideLabel, Switch, heading, muted
from . import Page

# Example scripts: (translatable label, lua source)
EXAMPLES = [
    (
        QT_TRANSLATE_NOOP("ScriptsPage", "Log every event"),
        '''-- Logs mouse button presses (G1-G11) to the console below.
EnablePrimaryMouseButtonEvents(true)

function OnEvent(event, arg, family)
  OutputLogMessage("event=%s arg=%s family=%s\\n", event, tostring(arg), family)
end
''',
    ),
    (
        QT_TRANSLATE_NOOP("ScriptsPage", "Sniper DPI while G6 is held"),
        '''-- Hold G6 (arg = 6) for temporary 400 DPI; release to restore 1600 DPI.
-- Tip: set G6 to Disabled under Buttons if you don't want its onboard action too.
function OnEvent(event, arg)
  if event == "MOUSE_BUTTON_PRESSED" and arg == 6 then
    SetDPI(400)
  elseif event == "MOUSE_BUTTON_RELEASED" and arg == 6 then
    SetDPI(1600)
  end
end
''',
    ),
    (
        QT_TRANSLATE_NOOP("ScriptsPage", "Back = Copy, Shift + Back = Paste"),
        '''-- Press G4 (Back) to copy, or hold Shift + G4 to paste.
-- Tip: set G4 to Disabled under Buttons so it doesn't also navigate back.
function OnEvent(event, arg)
  if event == "MOUSE_BUTTON_PRESSED" and arg == 4 then
    if IsModifierPressed("shift") then
      PressAndReleaseKey("lctrl", "v")
    else
      PressAndReleaseKey("lctrl", "c")
    end
  end
end
''',
    ),
    (
        QT_TRANSLATE_NOOP("ScriptsPage", "G7 / G8 step DPI stages"),
        '''-- G7 (arg = 7) lowers DPI stage, G8 (arg = 8) raises DPI stage and logs current DPI.
function OnEvent(event, arg)
  if event == "MOUSE_BUTTON_PRESSED" and arg == 7 then
    PrevDPI()
    OutputLogMessage("DPI -> %d\\n", GetDPI())
  elseif event == "MOUSE_BUTTON_PRESSED" and arg == 8 then
    NextDPI()
    OutputLogMessage("DPI -> %d\\n", GetDPI())
  end
end
''',
    ),
    (
        QT_TRANSLATE_NOOP("ScriptsPage", "Observe buttons, modifiers & timing"),
        '''-- Safe observe-only script: logs button names, hold duration, modifiers and lock keys.
EnablePrimaryMouseButtonEvents(true)

local NAMES = {
  [1] = "G1(left)", [2] = "G2(right)", [3] = "G3(middle)",
  [4] = "G4(back)", [5] = "G5(forward)", [6] = "G6(sniper)",
  [7] = "G7", [8] = "G8", [9] = "G9", [10] = "tilt-right", [11] = "tilt-left",
}
local pressed_at = {}

local function held_mods()
  local m = {}
  for _, k in ipairs({ "ctrl", "shift", "alt", "gui" }) do
    if IsModifierPressed(k) then m[#m + 1] = k end
  end
  return #m > 0 and table.concat(m, "+") or "none"
end

function OnEvent(event, arg)
  if event == "PROFILE_ACTIVATED" then
    OutputLogMessage("activated at %s  dpi=%d  capslock=%s\\n",
      GetDate("%H:%M:%S"), GetDPI(), tostring(IsKeyLockOn("capslock")))
  elseif event == "MOUSE_BUTTON_PRESSED" then
    pressed_at[arg] = GetRunningTime()
    OutputLogMessage("%-11s down  mods=%s\\n", NAMES[arg] or tostring(arg), held_mods())
  elseif event == "MOUSE_BUTTON_RELEASED" then
    local dt = GetRunningTime() - (pressed_at[arg] or GetRunningTime())
    OutputLogMessage("%-11s up    held=%dms\\n", NAMES[arg] or tostring(arg), dt)
  end
end
''',
    ),
]


def _api_reference_text() -> str:
    return QCoreApplication.translate(
        "ScriptsPage",
        """OnEvent(event, arg, family)   called for every event below
  PROFILE_ACTIVATED / PROFILE_DEACTIVATED   arg = 0
  MOUSE_BUTTON_PRESSED / MOUSE_BUTTON_RELEASED   arg = 1..11, family = "mouse"
  G502 button numbers (OnEvent):
    1 G1 Left · 2 G2 Right · 3 G3 Middle · 4 G4 Back · 5 G5 Forward
    6 G6 Sniper · 7 G7 · 8 G8 · 9 G9 · 10 Tilt right · 11 Tilt left
  Button 1 (Left click) only arrives after EnablePrimaryMouseButtonEvents(true).
  Buttons keep their onboard action unless set to Disabled under Buttons.

Logging & time
  OutputLogMessage(fmt, ...)    string.format-style, shown in the log below
  OutputDebugMessage(fmt, ...)  alias of OutputLogMessage
  ClearLog()
  Sleep(ms)                     blocks this script only (cancelled on stop)
  GetRunningTime()              ms since this script loaded
  GetDate([fmt])                strftime-style timestamp

Mouse
  PressMouseButton(n) · ReleaseMouseButton(n) · PressAndReleaseMouseButton(n)
    G HUB button numbers: 1 left · 2 middle · 3 right · 4 back · 5 forward
  IsMouseButtonPressed(n)
    1 left · 2 middle · 3 right · 4 back · 5 forward · 6..11 G6..G11
  MoveMouseWheel(clicks)        negative scrolls down
  MoveMouseRelative(dx, dy)
  MoveMouseTo(x, y)             0..65535 across the display layout
  MoveMouseToVirtual(x, y)      same as MoveMouseTo
  GetMousePosition()            -> x, y  (0..65535; Hyprland IPC supported)
  EnablePrimaryMouseButtonEvents(true|false)

Keyboard
  PressKey(k, ...) · ReleaseKey(k, ...) · PressAndReleaseKey(k, ...)
  PressHidKey(k, ...) · ReleaseHidKey(k, ...) · PressAndReleaseHidKey(k, ...)
    USB HID key numbers: 0x04 is a, 0xE1 is lshift
  IsModifierPressed("shift"|"ctrl"|"alt"|"gui"|"lshift"…)
  IsKeyLockOn("capslock"|"numlock"|"scrolllock")
  Key names: a-z 0-9 f1-f24 lctrl rctrl lshift rshift lalt ralt lgui rgui
             enter escape tab space backspace delete insert home end pageup
             pagedown up down left right capslock num0-9 … (or KEY_*)
  Key numbers are scancodes, as in G HUB: PressKey(30) presses a

Macros & M-keys
  PlayMacro("name")             runs a saved macro from Macros and waits
  PressMacro("name")            starts a macro like holding down its button
  ReleaseMacro("name")          lets go of it
  AbortMacro()
  GetMKeyState() · SetMKeyState(1..3)
  Callable, but without effect: SetMouseDPITable, SetBacklightColor,
    SetMouseSpeed, OutputLCDMessage and the like

G502 Hub extras (not in G HUB)
  SetDPI(n) · NextDPI() · PrevDPI() · GetDPI()
  SetProfile(slot_or_name)      slot 1..5 or profile name

Runtime & sandbox
  Lua scripts always run in G502 Hub on your PC (not in mouse onboard memory).
  Sandboxed Lua 5.3: no io, require, package, debug or os.execute; 64 MB memory
  limit; runaway loops stop cleanly on profile switch, Apply or Stop.""",
    )


# ------------------------------------------------------------ Lua editor


class LuaHighlighter(QSyntaxHighlighter):
    """Lightweight Lua 5.3 + G HUB API syntax highlighter for the dark theme."""

    _KEYWORDS = (
        "and", "break", "do", "else", "elseif", "end", "false", "for", "function",
        "goto", "if", "in", "local", "nil", "not", "or", "repeat", "return",
        "then", "true", "until", "while",
    )
    _API = (
        "OnEvent", "OutputLogMessage", "OutputDebugMessage", "ClearLog",
        "Sleep", "GetRunningTime", "GetDate",
        "PressMouseButton", "ReleaseMouseButton", "PressAndReleaseMouseButton",
        "IsMouseButtonPressed", "MoveMouseWheel", "MoveMouseRelative",
        "MoveMouseTo", "GetMousePosition", "EnablePrimaryMouseButtonEvents",
        "PressKey", "ReleaseKey", "PressAndReleaseKey", "IsModifierPressed",
        "PressHidKey", "ReleaseHidKey", "PressAndReleaseHidKey", "MoveMouseToVirtual",
        "IsKeyLockOn", "PlayMacro", "PressMacro", "ReleaseMacro", "AbortMacro", "GetMKeyState", "SetMKeyState",
        "SetDPI", "NextDPI", "PrevDPI", "GetDPI", "SetProfile",
    )

    def __init__(self, doc):
        super().__init__(doc)
        self._rules = []

        def fmt(color, bold=False, italic=False):
            f = QTextCharFormat()
            f.setForeground(QColor(color))
            if bold:
                f.setFontWeight(QFont.Weight.Bold)
            if italic:
                f.setFontItalic(True)
            return f

        kw_fmt = fmt("#c792ea", bold=True)
        api_fmt = fmt(theme.ACCENT)
        num_fmt = fmt("#f78c6c")
        str_fmt = fmt("#c3e88d")
        self._comment_fmt = fmt(theme.FAINT, italic=True)

        kw_pat = re.compile(r"\b(?:" + "|".join(self._KEYWORDS) + r")\b")
        api_pat = re.compile(r"\b(?:" + "|".join(self._API) + r")\b")
        num_pat = re.compile(r"\b(?:0[xX][0-9a-fA-F]+|\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\b")
        str_pat = re.compile(r'"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'')
        line_comment_pat = re.compile(r"--[^\n]*")

        self._rules = [
            (kw_pat, kw_fmt),
            (api_pat, api_fmt),
            (num_pat, num_fmt),
            (str_pat, str_fmt),
            (line_comment_pat, self._comment_fmt),
        ]

    def highlightBlock(self, text):
        # Multi-line block comment state (1 = inside --[[ ... ]])
        in_block = self.previousBlockState() == 1
        start = 0
        if in_block:
            end = text.find("]]")
            if end == -1:
                self.setFormat(0, len(text), self._comment_fmt)
                self.setCurrentBlockState(1)
                return
            self.setFormat(0, end + 2, self._comment_fmt)
            start = end + 2

        self.setCurrentBlockState(0)
        sub = text[start:]
        for pattern, fmt in self._rules:
            for m in pattern.finditer(sub):
                self.setFormat(start + m.start(), m.end() - m.start(), fmt)

        block_start = text.find("--[[", start)
        if block_start != -1:
            block_end = text.find("]]", block_start + 4)
            if block_end == -1:
                self.setFormat(block_start, len(text) - block_start, self._comment_fmt)
                self.setCurrentBlockState(1)
            else:
                self.setFormat(block_start, block_end + 2 - block_start, self._comment_fmt)


class _LineNumberArea(QWidget):
    def __init__(self, editor):
        super().__init__(editor)
        self._editor = editor

    def sizeHint(self):
        return QSize(self._editor.gutter_width(), 0)

    def paintEvent(self, event):
        self._editor.paint_gutter(event)


class LuaCodeEditor(QPlainTextEdit):
    """Monospace Lua editor with line numbers, current-line highlight, and 2-space indent."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("CodeEditor")
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self._gutter = _LineNumberArea(self)
        self._highlighter = LuaHighlighter(self.document())

        self.blockCountChanged.connect(self._update_gutter_width)
        self.updateRequest.connect(self._update_gutter)
        self.cursorPositionChanged.connect(self._highlight_current_line)
        self._update_gutter_width(0)
        self._highlight_current_line()

    def gutter_width(self):
        digits = max(2, len(str(max(1, self.blockCount()))))
        return 14 + self.fontMetrics().horizontalAdvance("9") * digits

    def _update_gutter_width(self, _):
        self.setViewportMargins(self.gutter_width(), 0, 0, 0)

    def _update_gutter(self, rect, dy):
        if dy:
            self._gutter.scroll(0, dy)
        else:
            self._gutter.update(0, rect.y(), self._gutter.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self._update_gutter_width(0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        cr = self.contentsRect()
        self._gutter.setGeometry(QRect(cr.left(), cr.top(), self.gutter_width(), cr.height()))

    def paint_gutter(self, event):
        painter = QPainter(self._gutter)
        painter.fillRect(event.rect(), QColor(theme.BG))
        block = self.firstVisibleBlock()
        block_num = block.blockNumber()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + round(self.blockBoundingRect(block).height())
        cur_num = self.textCursor().blockNumber()
        height = self.fontMetrics().height()
        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                painter.setPen(QColor(theme.TEXT if block_num == cur_num else theme.FAINT))
                painter.drawText(
                    0, top, self._gutter.width() - 8, height,
                    Qt.AlignmentFlag.AlignRight, str(block_num + 1),
                )
            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
            block_num += 1

    def _highlight_current_line(self):
        sel = QTextEdit.ExtraSelection()
        sel.format.setBackground(QColor(theme.SURFACE))
        sel.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
        sel.cursor = self.textCursor()
        sel.cursor.clearSelection()
        self.setExtraSelections([sel])
        self._gutter.update()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Tab and not event.modifiers():
            self.insertPlainText("  ")
            return
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.modifiers():
            line = self.textCursor().block().text()
            indent = re.match(r"^[ \t]*", line).group(0)
            super().keyPressEvent(event)
            if indent:
                self.insertPlainText(indent)
            return
        super().keyPressEvent(event)


# ------------------------------------------------------------ Scripts page


class SlotCard(QFrame):
    """A profile in the list: its name, and whether it has a script and that script runs."""

    def __init__(self, page, slot):
        super().__init__()
        self.setObjectName("MacroCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.page, self.slot = page, slot
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 12, 14, 12)
        row.setSpacing(10)
        texts = QVBoxLayout()
        texts.setSpacing(3)
        self.name = ElideLabel()
        self.name.setObjectName("CardTitle")
        texts.addWidget(self.name)
        self.sub = ElideLabel()
        self.sub.setObjectName("Faint")
        texts.addWidget(self.sub)
        row.addLayout(texts, 1)
        self.tag = QLabel()
        self.tag.setObjectName("MouseTag")
        row.addWidget(self.tag, 0, Qt.AlignmentFlag.AlignVCenter)

    def show_slot(self, name, sub, tag, selected):
        self.name.setText(name)
        self.sub.setText(sub)
        self.tag.setText(tag.upper())
        self.tag.setVisible(bool(tag))
        self.setProperty("selected", "true" if selected else "false")
        self.style().unpolish(self)
        self.style().polish(self)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.page.open_slot(self.slot)


class ScriptsPage(Page):
    icon = "scripts"
    full = True

    @property
    def title(self):
        return self.tr("SCRIPTS")

    def __init__(self, state, view, keylabels, engine):
        super().__init__(state, view, keylabels)
        self.engine = engine
        self._slot = state.active_slot or 1
        self._building = False
        self._syntax_error = None
        self._drafts = {}  # slot -> unapplied editor text
        self._reference = None
        self.center = QWidget()
        row = QHBoxLayout(self.center)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        left = QScrollArea()
        left.setWidgetResizable(True)
        left.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        left.setFixedWidth(372)
        left.setWidget(self._list_page())
        row.addWidget(left)
        right = QVBoxLayout()
        right.setContentsMargins(0, 12, 24, 24)
        right.addWidget(self._editor_card())
        row.addLayout(right, 1)
        # Typing only checks the syntax; saving and running happen on Apply
        self._syntax_timer = QTimer(self.center, singleShot=True, interval=250)
        self._syntax_timer.timeout.connect(self._on_syntax_timer)
        self.editor.textChanged.connect(self._on_text_changed)
        self.editor.cursorPositionChanged.connect(self._on_cursor_moved)
        engine.statusChanged.connect(self._update_status)
        engine.logAppended.connect(self._append_log)
        engine.logCleared.connect(self.log_view.clear)
        for line in engine.log_tail():
            self.log_view.appendPlainText(line)
        self.refresh()

    # ------------------------------------------------------------ the two sides

    def _list_page(self):
        w = QWidget()
        col = QVBoxLayout(w)
        col.setContentsMargins(32, 16, 24, 24)
        col.setSpacing(16)
        title = QLabel(self.tr("Lua scripts"))
        title.setObjectName("Title")
        title.setWordWrap(True)
        col.addWidget(title)
        lead = QLabel(self.tr("G HUB-style scripts, one per profile. G502 Hub runs the active profile's script "
                              "while it's open or in the tray; nothing is saved on the mouse."))
        lead.setObjectName("Muted")
        lead.setWordWrap(True)
        col.addWidget(lead)
        self.cards_col = QVBoxLayout()
        self.cards_col.setSpacing(8)
        self.cards = []
        col.addLayout(self.cards_col)
        col.addWidget(muted(self.tr("Tip: buttons keep their normal onboard action while a script observes them. "
                                    "To make a button trigger Lua only, set it to Disabled under Buttons."), "Faint"))
        col.addStretch()
        return w

    def _editor_card(self):
        card = QFrame()
        card.setObjectName("EditorCard")
        col = QVBoxLayout(card)
        col.setContentsMargins(24, 20, 24, 20)
        col.setSpacing(12)
        top = QHBoxLayout()
        top.setSpacing(10)
        self.editor_header = ElideLabel()
        self.editor_header.setObjectName("CardTitle")
        top.addWidget(self.editor_header, 1)
        self.enable_label = QLabel(self.tr("Run with this profile"))
        self.enable_label.setObjectName("Muted")
        top.addWidget(self.enable_label)
        self.enable_chk = Switch()
        self.enable_chk.setAccessibleName(self.enable_label.text())
        self.enable_chk.toggled.connect(self._on_enable_toggled)
        top.addWidget(self.enable_chk)
        col.addLayout(top)

        tools = QHBoxLayout()
        tools.setSpacing(8)
        self.example_btn = ElideButton(self.tr("Insert example…"))
        self.example_btn.setIcon(theme.icon("scripts"))
        self.example_btn.clicked.connect(self._show_examples)
        self.import_btn = ElideButton(self.tr("Import from .lua / .xml…"))
        self.import_btn.setIcon(theme.icon("file-up"))
        self.import_btn.clicked.connect(self._import_script)
        self.ref_btn = ElideButton(self.tr("API reference…"))
        self.ref_btn.setIcon(theme.icon("about"))
        self.ref_btn.clicked.connect(self._show_reference)
        for b in (self.example_btn, self.import_btn, self.ref_btn):
            tools.addWidget(b)
        tools.addStretch()
        self.cursor_label = QLabel()
        self.cursor_label.setObjectName("Faint")
        tools.addWidget(self.cursor_label)
        col.addLayout(tools)

        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setChildrenCollapsible(False)
        self.editor = LuaCodeEditor()
        self.editor.setMinimumHeight(140)
        self.editor.setPlaceholderText(self.tr("-- Define OnEvent(event, arg, family) here, or insert an example."))
        splitter.addWidget(self.editor)
        log_box = QWidget()
        lcol = QVBoxLayout(log_box)
        lcol.setContentsMargins(0, 8, 0, 0)
        lcol.setSpacing(6)
        bar = QHBoxLayout()
        bar.addWidget(heading(self.tr("Script log")), 1)
        clear = QPushButton(self.tr("Clear"))
        clear.setObjectName("Quiet")
        clear.clicked.connect(self.engine.clear_log)
        bar.addWidget(clear)
        lcol.addLayout(bar)
        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("LogView")
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(400)
        self.log_view.setMinimumHeight(56)
        lcol.addWidget(self.log_view, 1)
        splitter.addWidget(log_box)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([440, 150])
        col.addWidget(splitter, 1)

        self.kbd_hint = muted("", "Faint")
        self.kbd_hint.hide()
        col.addWidget(self.kbd_hint)
        foot = QHBoxLayout()
        foot.setSpacing(8)
        self.syntax_icon = QLabel()
        self.syntax_icon.setFixedSize(16, 16)
        foot.addWidget(self.syntax_icon)
        self.runtime_status = ElideLabel()
        self.runtime_status.setObjectName("Status")
        self.runtime_status.setTextFormat(Qt.TextFormat.PlainText)
        foot.addWidget(self.runtime_status, 1)
        self.panic_btn = QPushButton(self.tr("Stop"))
        self.panic_btn.setObjectName("Quiet")
        self.panic_btn.setToolTip(self.tr("Stop the running script and release any virtual keys it held"))
        self.panic_btn.clicked.connect(self.engine.panic)
        foot.addWidget(self.panic_btn)
        self.discard_btn = QPushButton(self.tr("Discard"))
        self.discard_btn.setObjectName("Quiet")
        self.discard_btn.clicked.connect(self._discard)
        foot.addWidget(self.discard_btn)
        self.reload_btn = QPushButton(self.tr("Apply"))
        self.reload_btn.setObjectName("Primary")
        self.reload_btn.setToolTip(self.tr("Save this script and start it again"))
        self.reload_btn.clicked.connect(self._apply_and_reload)
        foot.addWidget(self.reload_btn)
        col.addLayout(foot)
        return card

    # ------------------------------------------------------------ page hooks

    def reset(self):
        """Another profile came up: show its script, unless this one has changes waiting."""
        if self.state.active_slot and not self._has_unapplied():
            self._slot = self.state.active_slot
        self.refresh()

    def refresh(self):
        count = len(self.state.profiles or ()) or len(scripts.SLOTS)  # the Proteus mice have 3
        while len(self.cards) > count:
            self.cards.pop().deleteLater()
        while len(self.cards) < count:
            card = SlotCard(self, len(self.cards) + 1)
            self.cards.append(card)
            self.cards_col.addWidget(card)
        self._load_slot(min(self._slot, count))

    # ------------------------------------------------------------ slots

    def _slot_name(self, slot):
        profile = self.state.profile(slot) if slot <= len(self.state.profiles or ()) else None
        name = getattr(profile, "label", None) or getattr(profile, "name", None)
        return name or self.tr("Profile {n}").format(n=slot)

    def _show_cards(self):
        for card in self.cards:
            sc = self.engine.get(card.slot)
            has = bool(sc.source.strip())
            sub = (self.tr("Unapplied changes") if self._has_unapplied(card.slot) else self.tr("No script") if not has else
                   self.tr("{count} lines").format(count=len(sc.source.splitlines())))
            if card.slot == self.state.active_slot:
                sub += " · " + self.tr("active")
            running = self.engine.running and card.slot == self.engine.running_slot
            tag = self.tr("Running") if running else self.tr("On") if has and sc.enabled else ""
            card.show_slot(self._slot_name(card.slot), sub, tag, card.slot == self._slot)

    def open_slot(self, slot):
        self._load_slot(slot)

    def _load_slot(self, slot):
        self._slot = int(slot)
        sc = self.engine.get(self._slot)
        shown = self._drafts.get(self._slot, sc.source)
        self._building = True
        self.enable_chk.setChecked(sc.enabled)
        if self.editor.toPlainText() != shown:
            self.editor.setPlainText(shown)
        self._building = False
        self.editor_header.setText(self._slot_name(self._slot))
        self._on_cursor_moved()
        self._check_syntax(shown)
        self._update_status()

    # ------------------------------------------------------------ editing

    def _has_unapplied(self, slot=None):
        slot = slot or self._slot
        return slot in self._drafts and self._drafts[slot] != self.engine.get(slot).source

    def _on_enable_toggled(self, on):
        if self._building:
            return
        # Never run unapplied text by switching it on; Apply saves and runs drafts
        self.engine.set_script(self._slot, enabled=on, apply_now=not on or not self._has_unapplied())
        self._update_status()

    def _on_text_changed(self):
        if self._building:
            return
        src = self.editor.toPlainText()
        if src == self.engine.get(self._slot).source:
            self._drafts.pop(self._slot, None)
        else:
            self._drafts[self._slot] = src
        self._syntax_timer.start()

    def _on_syntax_timer(self):
        self._check_syntax()
        self._update_status()

    def _apply_and_reload(self):
        self._syntax_timer.stop()
        src = self.editor.toPlainText()
        self._drafts.pop(self._slot, None)
        self._check_syntax(src)
        # A first script is there to run: Apply turns it on
        first = bool(src.strip()) and not self.engine.get(self._slot).source.strip()
        self.engine.set_script(self._slot, enabled=self.enable_chk.isChecked() or first, source=src, apply_now=False)
        if self._slot == self.state.active_slot:
            self.engine.reload_active()
        self._load_slot(self._slot)

    def _discard(self):
        self._syntax_timer.stop()
        self._drafts.pop(self._slot, None)
        self._load_slot(self._slot)

    def _put(self, src):
        """Put text in the editor as if it were typed: it waits for Apply."""
        self.editor.setPlainText(src)
        self._syntax_timer.stop()
        self._on_syntax_timer()

    def _show_examples(self):
        menu = Menu(self.example_btn)
        for label, src in EXAMPLES:
            menu.row(self.tr(label), lambda s=src: self._insert_example(s), icon="scripts")
        menu.adjustSize()
        menu.popup(self.example_btn.mapToGlobal(self.example_btn.rect().bottomLeft()))
        self._menu = menu

    def _insert_example(self, text):
        cur = self.editor.toPlainText()
        self._put(text if not cur.strip() else cur.rstrip() + "\n\n" + text)

    def _on_cursor_moved(self):
        cur = self.editor.textCursor()
        self.cursor_label.setText(
            self.tr("Ln {line}, Col {col}").format(line=cur.blockNumber() + 1, col=cur.columnNumber() + 1))

    def _import_script(self):
        path, _ = QFileDialog.getOpenFileName(self.center, self.tr("Import Lua script"), "",
                                              self.tr("Lua & Logitech XML (*.lua *.xml);;All files (*)"))
        if not path:
            return
        try:
            code = scripts.import_file(path)
        except (OSError, scripts.ScriptImportError) as exc:
            self.state.status.emit("error", self.tr("Couldn't import script: {error}").format(error=exc))
            return
        if self.editor.toPlainText().strip():
            ans = QMessageBox.question(self.center, self.tr("Replace current script?"),
                                       self.tr("Replace the script in this slot with the imported one?"))
            if ans != QMessageBox.StandardButton.Yes:
                return
        self._put(code)
        self.state.status.emit("ok", self.tr("Imported Lua script from {name}").format(name=path.rsplit("/", 1)[-1]))

    # ------------------------------------------------------------ syntax & status

    def _check_syntax(self, src=None):
        src = self.editor.toPlainText() if src is None else src
        self._syntax_error = luaenv.check_syntax(src) if src.strip() and self.engine.available else None

    def _update_status(self):
        sc = self.engine.get(self._slot)
        active, unapplied = self._slot == self.state.active_slot, self._has_unapplied()
        src = self.editor.toPlainText()
        if not self.engine.available:
            kind, text = "error", self.tr("lupa (Lua 5.3 runtime) is not installed. Install python-lupa or pip install lupa.")
        elif self._syntax_error:
            kind, text = "error", self._syntax_error
        elif unapplied:
            kind, text = "info", self.tr("Not applied yet")
        elif active and self.engine.loading:
            kind, text = "info", self.tr("Loading script…")
        elif active and self.engine.error:
            kind, text = "error", self.engine.error
        elif not src.strip():
            kind, text = "", self.tr("No script yet. Insert an example, or define OnEvent(event, arg).")
        elif not sc.enabled:
            kind, text = "", self.tr("Turned off")
        elif active and self.engine.running:
            kind, text = "ok", self.tr("Running")
        elif active:
            kind, text = "", self.tr("Stopped. Apply starts it again.")
        else:
            kind, text = "ok", self.tr("Runs when this profile is active")
        self.runtime_status.setText(text)
        self.runtime_status.setProperty("kind", kind)
        self.runtime_status.style().unpolish(self.runtime_status)
        self.runtime_status.style().polish(self.runtime_status)
        icon = {"ok": ("check", theme.OK), "error": ("alert", theme.DANGER), "info": ("dot", theme.ACCENT)}.get(kind)
        self.syntax_icon.setVisible(icon is not None)
        if icon:
            self.syntax_icon.setPixmap(theme.icon(icon[0], color=icon[1], active=icon[1], size=16).pixmap(16, 16))
        self.discard_btn.setVisible(unapplied)
        self.panic_btn.setVisible(self.engine.running)
        needs_keyboard = bool(self.engine.keyboard_error and self.engine.running)
        self.kbd_hint.setText(self.tr("Note: IsModifierPressed() needs read access to /dev/input/event* (input group).")
                              if needs_keyboard else "")
        self.kbd_hint.setVisible(needs_keyboard)
        self._show_cards()

    # ------------------------------------------------------------ log & reference

    def _append_log(self, line):
        self.log_view.appendPlainText(line)
        self.log_view.moveCursor(QTextCursor.MoveOperation.End)

    def _show_reference(self):
        """In its own window, to keep beside the editor."""
        if self._reference is None:
            dlg = self._reference = QDialog(self.center.window())
            dlg.setWindowTitle(self.tr("Lua API reference"))
            dlg.resize(720, 600)
            col = QVBoxLayout(dlg)
            col.setContentsMargins(18, 18, 18, 18)
            view = QPlainTextEdit()
            view.setObjectName("LogView")
            view.setReadOnly(True)
            view.setPlainText(_api_reference_text())
            col.addWidget(view)
        self._reference.show()
        self._reference.raise_()
