"""The Profiles page's second half: the profiles kept on the computer (g502hub/computer.py)."""

from pathlib import Path

from PySide6.QtCore import QCoreApplication, QPoint, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QRadialGradient
from PySide6.QtWidgets import (QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QToolButton, QVBoxLayout, QWidget)

from ... import sharing
from ...onboard import MouseButton
from .. import theme
from ..chrome import Menu
from ..widgets import ElideButton, muted, page_heading, plain

NAME_LENGTH = 24  # what a profile's memory has room for
CARD_WIDTH, GAP = 250, 16


def paint_light(widget, color, strong):
    """A profile's own light, glowing from the top of its card."""
    p = QPainter(widget)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    c = QColor(color)
    g = QRadialGradient(QPointF(widget.width() / 2, -20), widget.width() * 0.85)
    c.setAlphaF(0.30 if strong else 0.13)
    g.setColorAt(0, c)
    c.setAlphaF(0)
    g.setColorAt(1, c)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(g)
    p.setClipRect(widget.rect().adjusted(1, 1, -1, -1))
    p.drawRoundedRect(QRectF(widget.rect()).adjusted(1, 1, -1, -1), 17, 17)


def export_profile(parent, state, key):
    """Ask where, and save a profile (a slot's or a computer one) as a file to share."""
    profile, title = state.profile(key), QCoreApplication.translate("SlotCard", "Export profile")
    name = (profile.label or f"G502 profile {key}").replace("/", "-")
    path, _ = QFileDialog.getSaveFileName(parent, title, str(Path.home() / f"{name}{sharing.SUFFIX}"),
                                          f"G502 Hub profiles (*{sharing.SUFFIX})")
    if not path:
        return
    if not path.endswith(sharing.SUFFIX):
        path += sharing.SUFFIX
    try:
        Path(path).write_text(sharing.export(profile, state.device_id))
    except OSError as e:
        QMessageBox.warning(parent, title, plain(
            QCoreApplication.translate("SlotCard", "Couldn't save the file: {error}").format(error=e)))
        return
    state.status.emit("ok", QCoreApplication.translate("SlotCard", "Exported to {path}").format(path=path))


def import_profile(parent, state):
    """Ask for a shared profile's file and read it: (profile, its name, notes), or None."""
    title = QCoreApplication.translate("SlotCard", "Import profile")
    path, _ = QFileDialog.getOpenFileName(parent, title, str(Path.home()),
                                          f"G502 Hub profiles (*{sharing.SUFFIX});;All files (*)")
    if not path:
        return None
    try:
        profile, notes = sharing.load(Path(path).read_text(), state.device_id, state.info.sector_size)
    except (OSError, UnicodeDecodeError, sharing.ShareError) as e:
        QMessageBox.warning(parent, title, plain(
            QCoreApplication.translate("SlotCard", "Couldn't import {filename}: {error}").format(
                filename=Path(path).name, error=e)))
        return None
    if not any(isinstance(b, MouseButton) and b.mask & 1 for b in profile.buttons[:state.info.button_count]):
        msg = QCoreApplication.translate("SlotCard", "This profile has no left click: while it's on, you can only click "
                                                     "with the keyboard or touchpad. Import it anyway?")
        if QMessageBox.question(parent, title, msg) != QMessageBox.StandardButton.Yes:
            return None
    return profile, profile.label or Path(path).stem, notes


class ComputerCard(QFrame):
    """One profile kept on the computer: its name, what it's like, and what uses it."""

    def __init__(self, section, key):
        super().__init__()
        self.setObjectName("SlotCard")
        self.section, self.key = section, key
        self.color, self.active = theme.ACCENT, False
        self.setMinimumWidth(CARD_WIDTH - 30)
        body = QVBoxLayout(self)
        body.setContentsMargins(18, 14, 18, 16)
        body.setSpacing(4)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.name = QLineEdit()
        self.name.setObjectName("ProfileName")
        self.name.setMaxLength(NAME_LENGTH)
        self.name.editingFinished.connect(self._renamed)
        top.addWidget(self.name, 1)
        self.badge = QLabel(self.tr("ACTIVE"))
        self.badge.setObjectName("ActivePill")
        top.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignVCenter)
        self.more = QToolButton()
        self.more.setObjectName("More")
        self.more.setText("···")
        self.more.setFixedSize(28, 24)
        self.more.setCursor(Qt.CursorShape.PointingHandCursor)
        self.more.clicked.connect(self._menu)
        top.addWidget(self.more)
        body.addLayout(top)
        self.summary = muted("")
        body.addWidget(self.summary)
        self.used = muted("", "Faint")
        self.used.setTextFormat(Qt.TextFormat.PlainText)  # it names rules
        body.addWidget(self.used)
        body.addStretch()
        body.addSpacing(10)
        self.activate_btn = ElideButton(self.tr("Activate"))
        self.activate_btn.clicked.connect(lambda: section.state.activate(key))
        body.addWidget(self.activate_btn)
        self.edit_btn = ElideButton(self.tr("Edit"))
        self.edit_btn.setToolTip(self.tr("Change its DPI, buttons and lighting"))
        self.edit_btn.clicked.connect(lambda: section.open_editor and section.open_editor())
        body.addWidget(self.edit_btn)

    def paintEvent(self, e):
        super().paintEvent(e)
        paint_light(self, self.color, self.active)

    def _renamed(self):
        text, state = self.name.text().strip(), self.section.state
        profile = state.profile(self.key)
        if profile is not None and text and text != state.name_of(self.key):
            state.edit(lambda p: setattr(p, "name", text), slot=self.key, reload=False)
        elif profile is not None:
            self.name.setText(state.name_of(self.key))  # it needs one: rules and menus go by it

    def show_profile(self, profile, name, color, active, rules):
        self.color, self.active = color, active
        self.setProperty("active", "true" if active else "false")
        self.style().unpolish(self)
        self.style().polish(self)
        self.badge.setVisible(active)
        self.activate_btn.setVisible(not active)
        self.edit_btn.setVisible(active)
        if not self.name.hasFocus():
            self.name.setText(name)
            self.name.setCursorPosition(0)  # a long name shows its start, and the rest in its tooltip
            self.name.setToolTip(plain(name))
        levels = len(profile.dpi_levels())
        self.summary.setText(self.tr("{hz} Hz · 1 DPI level").format(hz=profile.report_rate_hz) if levels == 1 else
                             self.tr("{hz} Hz · {count} DPI levels").format(hz=profile.report_rate_hz, count=levels))
        self.used.setText(self.tr("Comes on with: {rules}").format(rules=", ".join(rules)) if rules else
                          self.tr("Comes on when you activate it"))
        self.update()

    def _menu(self):
        section, key = self.section, self.key
        menu = Menu(self)
        if section.new_rule is not None:
            menu.row(self.tr("Use it for a game or app…"), lambda: section.new_rule(key), icon="games")
        menu.row(self.tr("Duplicate"), lambda: section.copy(key), icon="copy")
        menu.row(self.tr("Export to a file…"), lambda: export_profile(self, section.state, key), icon="folder")
        menu.row(self.tr("Delete"), lambda: section.delete(key), icon="trash", danger=True)
        menu.addSeparator()
        menu.caption(self.tr("Copy it to the mouse"))
        for slot in range(1, len(section.state.profiles) + 1):
            menu.row(f"{slot} · {section.state.name_of(slot)}", lambda slot=slot: self._to_slot(slot),
                     color=section.color_of(section.state.profile(slot)))
        menu.adjustSize()
        menu.popup(self.more.mapToGlobal(QPoint(self.more.width() - menu.sizeHint().width(), self.more.height() + 4)))
        self._open_menu = menu

    def _to_slot(self, slot):
        state = self.section.state
        msg = self.tr("Overwrite slot {slot} of the mouse with “{name}”? Your backup keeps the current one.").format(
            slot=slot, name=state.name_of(self.key))
        if QMessageBox.question(self, self.tr("Copy profile"), plain(msg)) == QMessageBox.StandardButton.Yes:
            self.section.to_slot(self.key, slot)


class CardGrid(QWidget):
    """Cards in as many columns as fit, each as wide as the others."""

    def __init__(self):
        super().__init__()
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(GAP)
        self.cards, self.columns = [], 0

    def show_cards(self, cards):
        self.cards, self.columns = cards, 0
        self._place()

    def _place(self):
        columns = max(1, (self.width() + GAP) // (CARD_WIDTH + GAP))
        if columns == self.columns:
            return
        for column in range(max(self.columns, self.grid.columnCount())):
            self.grid.setColumnStretch(column, 0)
        self.columns = columns
        while self.grid.count():
            self.grid.removeWidget(self.grid.itemAt(0).widget())  # takeAt() would leave its item to nobody
        for i, card in enumerate(self.cards):
            self.grid.addWidget(card, i // columns, i % columns)
        for column in range(columns):  # an unfilled row keeps the card width of a full one
            self.grid.setColumnStretch(column, 1)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place()

    def minimumSizeHint(self):
        size = super().minimumSizeHint()
        size.setWidth(CARD_WIDTH)  # so that the grid can go down to one column
        return size


class ComputerProfiles(QWidget):
    """The section itself: a heading, New profile, and a card for each."""

    def __init__(self, state, macros=None, rules=None):
        super().__init__()
        self.state, self.macros, self.rules = state, macros, rules
        self.open_editor = self.new_rule = self.toast = None  # set by the window, through the page
        self.cards = {}  # id -> ComputerCard
        self._name_next = None  # a profile just made: its name is ready to type over
        col = QVBoxLayout(self)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(18)
        head = QHBoxLayout()
        head.setSpacing(24)
        texts = QVBoxLayout()
        page_heading(texts, self.tr("On this computer"), self.tr(
            "As many as you like, for your games and apps. They work while G502 Hub runs; when you quit, the "
            "mouse goes back to its own."))
        head.addLayout(texts, 1)
        self.new_btn = QPushButton(self.tr("+  New profile"))
        self.new_btn.setObjectName("Primary")
        self.new_btn.clicked.connect(self._new_menu)
        head.addWidget(self.new_btn, 0, Qt.AlignmentFlag.AlignTop)
        col.addLayout(head)
        self.none = muted(self.tr("None yet. Start from the profile you're using, then give it its own DPI, "
                                  "buttons and lighting."), "Faint")
        col.addWidget(self.none)
        self.grid = CardGrid()
        col.addWidget(self.grid)

    def color_of(self, profile):
        from .profiles import led_color
        lit = led_color(profile.leds[-1]) if self.state.zones and profile.leds else None
        return lit or theme.ACCENT

    def refresh(self):
        state = self.state
        self.setVisible(bool(state.host_buttons))
        items = {item.id: item.profile for item in state.computer_profiles()}
        if list(items) != list(self.cards):
            for key in [key for key in self.cards if key not in items]:
                self.cards.pop(key).deleteLater()
            self.cards = {key: self.cards.get(key) or ComputerCard(self, key) for key in items}
            self.grid.show_cards(list(self.cards.values()))
        self.none.setVisible(not items)
        self.grid.setVisible(bool(items))
        for key, profile in items.items():
            uses = [r.name for r in (self.rules.rules if self.rules else ()) if r.profile == key and r.enabled]
            self.cards[key].show_profile(profile, state.name_of(key), self.color_of(profile),
                                         key == state.active_key, uses)
        card, self._name_next = self.cards.get(self._name_next), None
        if card is not None:
            card.name.setFocus()
            card.name.selectAll()

    # ------------------------------------------------------------ making and removing

    def _new_menu(self):
        state = self.state
        menu = Menu(self)
        if state.active_key:
            menu.row(self.tr("From the profile you're using"), lambda: self.copy(state.active_key, self.tr("New profile")),
                     sub=state.name_of(state.active_key), color=self.color_of(state.profile()))
        if state.factory:
            menu.row(self.tr("From the factory profile"), self._from_factory, icon="undo")
        menu.row(self.tr("From a file…"), self._from_file, icon="folder")
        menu.adjustSize()
        button = self.new_btn
        menu.popup(button.mapToGlobal(QPoint(button.width() - menu.sizeHint().width(), button.height() + 6)))
        self._open_menu = menu

    def unique(self, name):
        """The name, or "name 2" and so on if a profile here has it."""
        taken = {self.state.name_of(item.id).casefold() for item in self.state.computer_profiles()}
        name, n, out = name.strip(), 1, name.strip()[:NAME_LENGTH]
        while out.casefold() in taken:
            n += 1
            out = f"{name[:NAME_LENGTH - len(str(n)) - 1].rstrip()} {n}"
        return out

    def _add(self, profile, name, specials=({}, {}), key=None):
        added = self.state.add_computer_profile(profile, self.unique(name), key)
        if added is None:
            return None
        if self.macros is not None:
            self.macros.set_specials(added, specials)
        self._name_next = added
        self.refresh()
        return added

    def copy(self, source, name=None):
        """A new computer profile like another one: a slot, or one from here."""
        state, profile = self.state, self.state.profile(source)
        specials, lost = self.macros.specials_for_computer(source) if self.macros is not None else (({}, {}), 0)
        if source in state.empty and state.factory:  # nothing in it yet: activating it would give it its factory profile
            profile, specials, lost = state.factory[(source - 1) % len(state.factory)], ({}, {}), 0
        added = self._add(profile, name or state.name_of(source), specials)
        if added and lost:
            state.status.emit("info", self.tr("Macros made by another program can't be copied ({count}). "
                                              "Make them again under Macros.").format(count=lost))
        return added

    def _from_factory(self):
        self._add(self.state.factory[0], self.tr("New profile"))

    def _from_file(self):
        found = import_profile(self, self.state)
        if found is None:
            return
        profile, name, notes = found
        if self._add(profile, name) and notes:
            QMessageBox.information(self, self.tr("Import profile"), plain("\n".join(f"• {n}" for n in notes)))

    def to_slot(self, key, slot):
        """Write a computer profile into one of the mouse's slots, with its macros and toggles."""
        self.state.replace_slot(slot, self.state.profile(key))
        if self.macros is None:
            return
        played, toggles = self.macros.specials(key)
        on_mouse = {place: mid for place, mid in played.items()
                    if self.macros.get(mid) is not None and self.macros.get(mid).target == "mouse"}
        self.macros.set_specials(slot, ({p: mid for p, mid in played.items() if p not in on_mouse}, toggles))

        def stored(error):
            if error:
                self.state.status.emit("error", self.tr("Couldn't put a macro on the mouse: {error}").format(error=error))
        for place, mid in on_mouse.items():
            layer, button = place.split(":")
            self.macros.assign(slot, int(layer), int(button), mid, stored)

    def delete(self, key):
        """Delete a profile; Undo brings it back, with its macros and the rules that use it."""
        name = self.state.name_of(key)
        specials = self.macros.specials(key) if self.macros is not None else ({}, {})
        item = self.state.remove_computer_profile(key)
        if item is None:
            return
        if self.macros is not None:
            self.macros.set_specials(key)
        if self.toast:
            self.toast(self.tr("Profile “{name}” deleted").format(name=name), lambda: self._undelete(item, specials))

    def _undelete(self, item, specials):
        if self.state.add_computer_profile(item.profile, key=item.id) and self.macros is not None:
            self.macros.set_specials(item.id, specials)
