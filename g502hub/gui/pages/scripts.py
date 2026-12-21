"""SCRIPTS page: per-slot G HUB-compatible Lua 5.3 editor, live syntax check, log and API reference.

Inspired by pxmouse (MIT license, https://github.com/Gianlz/pxmouse), built with PySide6
for G502 Hub's dark G HUB-style layout and multi-language translation system.
"""

import re

from PySide6.QtCore import QCoreApplication, QRect, QSize, Qt, QTimer, QT_TRANSLATE_NOOP
from PySide6.QtGui import (QColor, QFont, QPainter, QSyntaxHighlighter, QTextCharFormat,
                           QTextCursor, QTextFormat)
from PySide6.QtWidgets import (QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel,
                               QMessageBox, QPlainTextEdit, QPushButton, QSplitter, QTextEdit,
                               QVBoxLayout, QWidget)

from ... import scripts
from ...effects import luaenv
from .. import theme
from ..widgets import Card, CheckBox, ElideButton, heading, muted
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
-- Tip: set G6 to Disabled on Assignments if you don't want its onboard action too.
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
-- Tip: set G4 to Disabled on Assignments so it doesn't also navigate back.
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
  Buttons keep their onboard action unless set to Disabled on Assignments.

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
  GetMousePosition()            -> x, y  (0..65535; Hyprland IPC supported)
  EnablePrimaryMouseButtonEvents(true|false)

Keyboard
  PressKey(k, ...) · ReleaseKey(k, ...) · PressAndReleaseKey(k, ...)
  IsModifierPressed("shift"|"ctrl"|"alt"|"gui"|"lshift"…)
  IsKeyLockOn("capslock"|"numlock"|"scrolllock")
  Key names: a-z 0-9 f1-f24 lctrl rctrl lshift rshift lalt ralt lgui rgui
             enter escape tab space backspace delete insert home end pageup
             pagedown up down left right capslock numpad0-9 … (or KEY_*)

Macros & M-keys
  PlayMacro("name")             runs a saved macro from Macros and waits
  AbortMacro()
  GetMKeyState() · SetMKeyState(1..3)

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
        "IsKeyLockOn", "PlayMacro", "AbortMacro", "GetMKeyState", "SetMKeyState",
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
        painter.fillRect(event.rect(), QColor(theme.PANEL))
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
        sel.format.setBackground(QColor("#181b20"))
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


class ScriptsPage(Page):
    icon = "scripts"

    @property
    def title(self):
        return self.tr("SCRIPTS")

    def __init__(self, state, view, keylabels, engine):
        super().__init__(state, view, keylabels)
        self.engine = engine
        self._slot = 1
        self._building = False
        self._syntax_error = None
        self._drafts = {}  # slot -> unapplied editor text

        # Typing only refreshes the live syntax indicator; saving & reloading happen on Apply.
        self._syntax_timer = QTimer(self.panel, singleShot=True, interval=250)
        self._syntax_timer.timeout.connect(self._on_syntax_timer)

        # ---- Left side panel ---------------------------------------------------
        title = QLabel(self.tr("Lua scripts"))
        title.setObjectName("Title")
        self.layout.addWidget(title)
        self.layout.addWidget(muted(
            self.tr("G HUB-style Lua 5.3 scripts, one per onboard profile slot. Scripts always run "
                    "in G502 Hub (not saved on the mouse) and switch automatically with your active "
                    "profile while the app is running."),
            "Faint",
        ))

        self.layout.addWidget(heading(self.tr("Profile slot")))
        self.slot_box = QComboBox()
        self.slot_box.currentIndexChanged.connect(self._on_slot_picked)
        self.layout.addWidget(self.slot_box)

        self.enable_chk = CheckBox(self.tr("Enable Lua script for this profile"))
        self.enable_chk.toggled.connect(self._on_enable_toggled)
        self.layout.addWidget(self.enable_chk)

        btn_row = QHBoxLayout()
        self.reload_btn = ElideButton(self.tr("Apply & reload"))
        self.reload_btn.setObjectName("Primary")
        self.reload_btn.clicked.connect(self._apply_and_reload)
        btn_row.addWidget(self.reload_btn)
        self.panic_btn = ElideButton(self.tr("Stop & release"))
        self.panic_btn.setToolTip(self.tr("Stop the running script and release any virtual keys it held"))
        self.panic_btn.clicked.connect(self.engine.panic)
        btn_row.addWidget(self.panic_btn)
        btn_row.addStretch()
        self.layout.addLayout(btn_row)

        self.layout.addWidget(heading(self.tr("Status")))
        status_card = Card()
        self.runtime_status = muted("")
        self.runtime_status.setTextFormat(Qt.TextFormat.PlainText)
        status_card.body.addWidget(self.runtime_status)
        self.kbd_hint = muted("", "Faint")
        self.kbd_hint.setTextFormat(Qt.TextFormat.PlainText)
        self.kbd_hint.hide()
        status_card.body.addWidget(self.kbd_hint)
        self.layout.addWidget(status_card)

        self.layout.addWidget(heading(self.tr("Tools")))
        self.example_box = QComboBox()
        self.example_box.addItem(self.tr("Insert example…"), None)
        for label, src in EXAMPLES:
            self.example_box.addItem(self.tr(label), src)
        self.example_box.currentIndexChanged.connect(self._on_example_picked)
        self.layout.addWidget(self.example_box)

        self.import_btn = ElideButton(self.tr("Import from .lua / .xml…"))
        self.import_btn.clicked.connect(self._import_script)
        self.layout.addWidget(self.import_btn)

        self.ref_btn = ElideButton(self.tr("API reference…"))
        self.ref_btn.clicked.connect(self._show_reference)
        self.layout.addWidget(self.ref_btn)

        self.layout.addWidget(muted(
            self.tr("Tip: buttons keep their normal onboard action while a script observes them. "
                    "To make a button trigger Lua only, set it to Disabled under Assignments."),
            "Faint",
        ))
        self.layout.addStretch()

        # ---- Center stage: editor + live log ----------------------------------
        self.center = QWidget()
        c_col = QVBoxLayout(self.center)
        c_col.setContentsMargins(20, 18, 20, 18)
        c_col.setSpacing(10)

        top_bar = QHBoxLayout()
        self.editor_header = QLabel()
        self.editor_header.setObjectName("Title")
        top_bar.addWidget(self.editor_header)
        top_bar.addStretch()
        self.syntax_label = QLabel()
        self.syntax_label.setObjectName("Status")
        top_bar.addWidget(self.syntax_label)
        top_bar.addSpacing(12)
        self.cursor_label = muted(self.tr("Ln {line}, Col {col}").format(line=1, col=1), "Faint")
        top_bar.addWidget(self.cursor_label)
        c_col.addLayout(top_bar)

        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.setChildrenCollapsible(False)

        self.editor = LuaCodeEditor()
        self.editor.setPlaceholderText(self.tr(
            "-- Define OnEvent(event, arg, family) here, or pick an example on the left."
        ))
        self.editor.textChanged.connect(self._on_text_changed)
        self.editor.cursorPositionChanged.connect(self._on_cursor_moved)
        splitter.addWidget(self.editor)

        log_box = QWidget()
        l_col = QVBoxLayout(log_box)
        l_col.setContentsMargins(0, 6, 0, 0)
        l_col.setSpacing(6)
        log_bar = QHBoxLayout()
        log_bar.addWidget(heading(self.tr("Script log")))
        log_bar.addStretch()
        clear_btn = QPushButton(self.tr("Clear"))
        clear_btn.setObjectName("Flat")
        clear_btn.clicked.connect(self.engine.clear_log)
        log_bar.addWidget(clear_btn)
        l_col.addLayout(log_bar)

        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("LogView")
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(400)
        l_col.addWidget(self.log_view, 1)
        splitter.addWidget(log_box)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([460, 160])

        c_col.addWidget(splitter, 1)

        # ---- Engine signals ----------------------------------------------------
        self.engine.statusChanged.connect(self._update_status)
        self.engine.logAppended.connect(self._append_log)
        self.engine.logCleared.connect(self.log_view.clear)

        for line in self.engine.log_tail():
            self.log_view.appendPlainText(line)
        self._fill_slots()
        self._load_slot(self._slot)

    # ------------------------------------------------------------ page hooks

    def reset(self):
        if self.state.active_slot:
            self._slot = self.state.active_slot
        self.refresh()

    def refresh(self):
        self._fill_slots()
        self._load_slot(self._slot)

    # ------------------------------------------------------------ slot selection

    def _slot_title(self, slot: int) -> str:
        profile = self.state.profile(slot) if (self.state.profiles and slot <= len(self.state.profiles)) else None
        name = profile.name if (profile and profile.name) else self.tr("Profile {n}").format(n=slot)
        active = "  ·  " + self.tr("active") if slot == self.state.active_slot else ""
        return self.tr("Slot {slot}: {name}{active}").format(slot=slot, name=name, active=active)

    def _fill_slots(self):
        self._building = True
        self.slot_box.clear()
        for slot in scripts.SLOTS:
            self.slot_box.addItem(self._slot_title(slot), slot)
        idx = self.slot_box.findData(self._slot)
        self.slot_box.setCurrentIndex(max(idx, 0))
        self._building = False

    def _load_slot(self, slot: int):
        self._slot = int(slot)
        sc = self.engine.get(self._slot)
        shown = self._drafts.get(self._slot, sc.source)
        self._building = True
        self.enable_chk.setChecked(sc.enabled)
        if self.editor.toPlainText() != shown:
            self.editor.setPlainText(shown)
        self.editor_header.setText(self._slot_title(self._slot))
        self._building = False
        self._check_syntax(shown)
        self._update_status()

    def _on_slot_picked(self, index: int):
        if self._building or index < 0:
            return
        slot = self.slot_box.itemData(index)
        if slot is not None:
            self._load_slot(int(slot))

    # ------------------------------------------------------------ editing

    def _has_unapplied(self) -> bool:
        return self._slot in self._drafts and self._drafts[self._slot] != self.engine.get(self._slot).source

    def _on_enable_toggled(self, on: bool):
        if self._building:
            return
        # Never execute unapplied draft text while toggling; Apply saves & reloads drafts.
        apply_now = (not on) or (not self._has_unapplied())
        self.engine.set_script(self._slot, enabled=on, apply_now=apply_now)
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
        self.engine.set_script(self._slot, enabled=self.enable_chk.isChecked(), source=src, apply_now=False)
        if self._slot == self.state.active_slot:
            self.engine.reload_active()
        self._update_status()

    def _on_example_picked(self, index: int):
        if self._building or index <= 0:
            return
        text = self.example_box.itemData(index)
        if text:
            cur = self.editor.toPlainText()
            new_src = text if not cur.strip() else cur.rstrip() + "\n\n" + text
            self.editor.setPlainText(new_src)
            self._syntax_timer.stop()
            self._check_syntax(new_src)
            self._update_status()
        self._building = True
        self.example_box.setCurrentIndex(0)
        self._building = False

    def _on_cursor_moved(self):
        cur = self.editor.textCursor()
        self.cursor_label.setText(
            self.tr("Ln {line}, Col {col}").format(line=cur.blockNumber() + 1, col=cur.columnNumber() + 1)
        )

    def _import_script(self):
        path, _ = QFileDialog.getOpenFileName(
            self.panel,
            self.tr("Import Lua script"),
            "",
            self.tr("Lua & Logitech XML (*.lua *.xml);;All files (*)"),
        )
        if not path:
            return
        try:
            code = scripts.import_file(path)
        except (OSError, scripts.ScriptImportError) as exc:
            self.state.status.emit("error", self.tr("Couldn't import script: {error}").format(error=exc))
            return
        if self.editor.toPlainText().strip():
            ans = QMessageBox.question(
                self.panel,
                self.tr("Replace current script?"),
                self.tr("Replace the script in this slot with the imported one?"),
            )
            if ans != QMessageBox.StandardButton.Yes:
                return
        self.editor.setPlainText(code)
        self._syntax_timer.stop()
        self._check_syntax(code)
        self._update_status()
        self.state.status.emit("ok", self.tr("Imported Lua script from {name}").format(name=path.rsplit("/", 1)[-1]))

    # ------------------------------------------------------------ syntax & status

    def _check_syntax(self, src=None):
        if src is None:
            src = self.editor.toPlainText()
        if not src.strip() or not self.engine.available:
            self._syntax_error = None
        else:
            self._syntax_error = luaenv.check_syntax(src)

    def _set_syntax_badge(self, kind: str, text: str):
        self.syntax_label.setText(text)
        self.syntax_label.setProperty("kind", kind)
        self.syntax_label.style().unpolish(self.syntax_label)
        self.syntax_label.style().polish(self.syntax_label)

    def _update_status(self):
        sc = self.engine.get(self._slot)
        src = self.editor.toPlainText()
        is_active = self._slot == self.state.active_slot
        unapplied = self._has_unapplied()
        loading = bool(getattr(self.engine, "loading", False))

        if not self.engine.available:
            msg = self.tr("lupa (Lua 5.3 runtime) is not installed. Install python-lupa or pip install lupa.")
            self._set_syntax_badge("error", self.tr("Lua runtime missing"))
            self.runtime_status.setText(msg)
        elif self._syntax_error:
            self._set_syntax_badge("error", self.tr("Syntax error"))
            self.runtime_status.setText(f"✗ {self._syntax_error}")
        elif unapplied:
            self._set_syntax_badge("info", self.tr("Unapplied changes"))
            self.runtime_status.setText(self.tr("✓ Syntax OK. Click Apply & reload to save and run."))
        elif is_active and loading:
            self._set_syntax_badge("info", self.tr("Loading…"))
            self.runtime_status.setText(self.tr("Loading script…"))
        elif is_active and self.engine.error:
            self._set_syntax_badge("error", self.tr("Load error"))
            self.runtime_status.setText(self.tr("✗ Script failed to load: {error}").format(error=self.engine.error))
        elif not src.strip():
            self._set_syntax_badge("info", self.tr("Empty"))
            self.runtime_status.setText(self.tr("No script yet. Pick an example or define OnEvent(event, arg)."))
        elif not sc.enabled:
            self._set_syntax_badge("info", self.tr("Syntax OK (disabled)"))
            self.runtime_status.setText(self.tr("✓ Syntax OK. Disabled — tick the checkbox above to enable it."))
        elif is_active and self.engine.running:
            self._set_syntax_badge("ok", self.tr("Running"))
            self.runtime_status.setText(self.tr("✓ Running for this active profile slot."))
        else:
            self._set_syntax_badge("ok", self.tr("Syntax OK"))
            self.runtime_status.setText(self.tr("✓ Syntax OK. Will run automatically when this profile slot is active."))

        kbd_err = self.engine.keyboard_error
        if kbd_err and self.engine.running:
            self.kbd_hint.setText(self.tr("Note: IsModifierPressed() needs read access to /dev/input/event* (input group)."))
            self.kbd_hint.show()
        else:
            self.kbd_hint.hide()

        self.editor_header.setText(self._slot_title(self._slot))

    # ------------------------------------------------------------ log & reference

    def _append_log(self, line: str):
        self.log_view.appendPlainText(line)
        self.log_view.moveCursor(QTextCursor.MoveOperation.End)

    def _show_reference(self):
        dlg = QDialog(self.center)
        dlg.setWindowTitle(self.tr("Lua API reference"))
        dlg.resize(680, 540)
        col = QVBoxLayout(dlg)
        col.setContentsMargins(18, 16, 18, 16)
        col.setSpacing(12)
        view = QPlainTextEdit()
        view.setObjectName("LogView")
        view.setReadOnly(True)
        view.setPlainText(_api_reference_text())
        col.addWidget(view, 1)
        row = QHBoxLayout()
        row.addStretch()
        close_btn = QPushButton(self.tr("Close"))
        close_btn.setObjectName("Primary")
        close_btn.clicked.connect(dlg.accept)
        row.addWidget(close_btn)
        col.addLayout(row)
        dlg.exec()
