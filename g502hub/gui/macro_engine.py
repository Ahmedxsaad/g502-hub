"""Macros: the user's list, which buttons play them, and playing the app ones.

A macro stored in the mouse is a binding the firmware plays by itself. A
macro run by the app leaves its button disabled in the mouse; Mouse Button
Spy reports the press and the app plays the macro through a virtual input
device, so it can do anything the keyboard and mouse can.

A toggled key or mouse button works the same way: its button is disabled in
the mouse, and the app holds the key down on one press and lets go on the next.
"""

from PySide6.QtCore import QObject, Qt, Signal, Slot

from .. import macros, onboard, settings
from ..onboard import SPECIAL_CODES, Special

SPY_FEATURE = 0x8110


def _key(slot, layer, button):
    return f"{slot}:{layer}:{button}"


def toggleable(binding):
    """Keys and mouse buttons can be held down by a toggle; other actions can't."""
    return (isinstance(binding, onboard.Key) and bool(binding.modifiers or binding.usage)) or \
        (isinstance(binding, onboard.MouseButton) and bool(binding.mask & 0x1F))


def toggle_events(binding):
    """The press a toggle holds down (the player lets go of it when the toggle ends)."""
    if isinstance(binding, onboard.Key):
        return [("key", binding.modifiers, binding.usage, True)]
    return [("button", binding.mask & 0x1F, True)]


class MacroEngine(QObject):
    changed = Signal()
    _buttons_changed = Signal()

    def __init__(self, state, keylabels):
        super().__init__()
        self.state = state
        self.keylabels = keylabels
        saved = settings.load()
        self.macros = macros.load(saved.get("macros"))
        self.app_buttons = dict(saved.get("app_macros", {}))  # "slot:layer:button" -> macro id
        self.toggles = {}  # "slot:layer:button" -> the Key or MouseButton it holds down
        for key, raw in dict(saved.get("app_toggles", {})).items():
            try:
                binding = onboard.Binding.decode(bytes.fromhex(raw))
            except (TypeError, ValueError, IndexError):
                continue
            if toggleable(binding):
                self.toggles[key] = binding
        self.spy = self.player = None
        self.error = None
        self._mask = 0
        self._starting = False
        self._spy_listeners = []
        self._buttons_changed.connect(self._tick, Qt.ConnectionType.QueuedConnection)
        state.connectedChanged.connect(lambda _: self.sync(restart=True))

    # ------------------------------------------------------------ the list

    def get(self, macro_id):
        return next((m for m in self.macros if m.id == macro_id), None)

    def save(self, macro):
        """Add or update a macro; one stored in the mouse is rewritten where it lives."""
        self.macros = [macro if m.id == macro.id else m for m in self.macros]
        if not any(m.id == macro.id for m in self.macros):
            self.macros.append(macro)
        self._persist()
        if macro.target == "mouse" and self.onboard_uses(macro.id):
            self.write_to_mouse(macro)
        if macro.target == "app" and self.onboard_uses(macro.id):
            self._move_to_app(macro)
        if macro.target == "mouse" and self.app_uses(macro.id):
            self._move_to_mouse(macro)

    def delete(self, macro_id):
        for slot, layer, button in self.onboard_uses(macro_id):
            self._set_binding(slot, layer, button, onboard.Disabled())
        self.app_buttons = {k: v for k, v in self.app_buttons.items() if v != macro_id}
        self.macros = [m for m in self.macros if m.id != macro_id]
        self._persist()
        self.state.free_macro_pages()
        self.sync()

    def _persist(self):
        settings.update(macros=[m.to_dict() for m in self.macros], app_macros=self.app_buttons,
                        app_toggles={k: b.encode().hex() for k, b in self.toggles.items()})
        self.changed.emit()

    # ------------------------------------------------------------ where they're used

    def onboard_sector(self, macro_id):
        sector = settings.load().get("macro_pages", {}).get(macro_id)
        return int(sector) if sector is not None else None

    def onboard_uses(self, macro_id):
        sector = self.onboard_sector(macro_id)
        return self.state.macro_references(sector) if sector is not None else []

    def app_uses(self, macro_id):
        out = []
        for key, mid in self.app_buttons.items():
            if mid == macro_id:
                slot, layer, button = (int(x) for x in key.split(":"))
                out.append((slot, layer, button))
        return out

    def uses(self, macro_id):
        return sorted(self.onboard_uses(macro_id) + self.app_uses(macro_id))

    def macro_on(self, slot, layer, button, binding):
        """The macro a button plays, if any (stored in the mouse or run by the app)."""
        mid = self.app_buttons.get(_key(slot, layer, button))
        if mid:
            return self.get(mid)
        if isinstance(binding, onboard.Macro):
            owned = settings.load().get("macro_pages", {})
            mid = next((m for m, n in owned.items() if int(n) == binding.page), None)
            return self.get(mid) if mid else None
        return None

    # ------------------------------------------------------------ assigning

    def _set_binding(self, slot, layer, button, binding):
        self.state.edit(lambda p: (p.gshift if layer else p.buttons).__setitem__(button, binding), slot=slot)

    def assign(self, slot, layer, button, macro_id, done=None):
        """Make a button play a macro. done(error) when it's in place."""
        macro = self.get(macro_id)
        self.unassign_app(slot, layer, button)
        if macro.target == "app":
            self.app_buttons[_key(slot, layer, button)] = macro_id
            self._persist()
            self._set_binding(slot, layer, button, onboard.Disabled())
            self.sync()
            if done:
                done(None)
            return
        try:
            data = macros.to_onboard(macro, self.keylabels.typing)
        except macros.MacroError as e:
            if done:
                done(e)
            return

        def stored(sector, error):
            if not error:
                self._set_binding(slot, layer, button, onboard.Macro(page=sector, offset=0))
                self.state.free_macro_pages(keep={macro_id})
            if done:
                done(error)
        self.state.store_macro(macro_id, data, stored)

    def unassign_app(self, slot, layer, button):
        """Forget an app macro or toggle on a button (it's getting another assignment)."""
        key = _key(slot, layer, button)
        had_macro = self.app_buttons.pop(key, None)
        had_toggle = self.toggles.pop(key, None)
        if had_macro or had_toggle:
            if had_toggle and self.player is not None:
                self.player.unlatch(lambda k: k == (slot, layer, button))
            self._persist()
            self.sync()

    def toggle_on(self, slot, layer, button):
        """The key or mouse button a button toggles, if it's set to toggle."""
        return self.toggles.get(_key(slot, layer, button))

    def set_toggle(self, slot, layer, button, binding):
        """Make a button hold `binding` (a Key or MouseButton) down until it's pressed again."""
        if not toggleable(binding):
            raise ValueError(f"can't toggle {binding.describe()}")
        self.unassign_app(slot, layer, button)
        self.toggles[_key(slot, layer, button)] = binding
        self._persist()
        self._set_binding(slot, layer, button, onboard.Disabled())
        self.sync()

    def write_to_mouse(self, macro, done=None):
        try:
            data = macros.to_onboard(macro, self.keylabels.typing)
        except macros.MacroError as e:
            self.state.status.emit("error", f"Couldn't save “{macro.name}” on the mouse: {e}")
            return
        self.state.store_macro(macro.id, data, lambda _, e: done and done(e))

    def _move_to_app(self, macro):
        for slot, layer, button in self.onboard_uses(macro.id):
            self.assign(slot, layer, button, macro.id)
        self.state.free_macro_pages()

    def _move_to_mouse(self, macro):
        for slot, layer, button in self.app_uses(macro.id):
            self.assign(slot, layer, button, macro.id)

    # ------------------------------------------------------------ shared spy & Lua helpers

    @property
    def spy_mask(self):
        """Live 16-bit physical button mask from Mouse Button Spy (0 if not running)."""
        return self.spy.mask if self.spy is not None else 0

    def _ensure_player(self):
        from ..effects.macroplayer import MacroPlayer
        if self.player is None:
            self.player = MacroPlayer()

    def add_spy_listener(self, callback):
        """Register `callback(old_mask, new_mask)` and ensure Mouse Button Spy runs."""
        self._ensure_player()
        if callback not in self._spy_listeners:
            self._spy_listeners.append(callback)
        self.sync()

    def remove_spy_listener(self, callback):
        """Unregister a spy listener and stop Mouse Button Spy if nothing else needs it."""
        if callback in self._spy_listeners:
            self._spy_listeners.remove(callback)
        self.sync()

    def find_macro(self, name_or_id):
        """Find a macro by id or exact name (case-sensitive, then case-insensitive)."""
        for m in self.macros:
            if m.id == name_or_id or m.name == name_or_id:
                return m
        low = str(name_or_id).lower()
        for m in self.macros:
            if m.name.lower() == low:
                return m
        return None

    def play_macro_sync(self, name_or_id, abort_event):
        """Run a saved macro once (called from a Lua worker thread) and wait until it finishes."""
        import threading
        macro = self.find_macro(name_or_id)
        player = self.player
        if macro is None or player is None:
            return False
        events = macros.expand(macro, self.keylabels.typing)
        key = ("lua", threading.get_ident())
        player.press(key, events, "once")
        while key in player.running():
            if abort_event.wait(0.02):
                player.stop(key)
                break
        return True

    def press_macro(self, name_or_id):
        """Start a saved macro the way holding its button does; release_macro is letting go."""
        macro = self.find_macro(name_or_id)
        if macro is None or self.player is None:
            return False
        self.player.press(("lua", macro.id), macros.play_events(macro, self.keylabels.typing), macro.mode)
        if self.player.state == "error":
            raise macros.MacroError(self.player.error)
        return True

    def release_macro(self, name_or_id):
        macro = self.find_macro(name_or_id)
        if macro is not None and self.player is not None:
            self.player.release(("lua", macro.id))

    def abort_lua_macros(self):
        """Stop macros started by Lua scripts."""
        if self.player is None:
            return
        for key in list(self.player.running()):
            if isinstance(key, tuple) and key and key[0] == "lua":
                self.player.stop(key, wait=0.2)

    # ------------------------------------------------------------ playing app macros

    def sync(self, restart=False):
        """Run the button spy and the player while any button or Lua script needs them."""
        want = bool(self.app_buttons or self.toggles or self._spy_listeners) and self.state.connected
        if restart or not want:
            self._stop()
        if want and self.spy is None and not self._starting:
            self._start()

    def _start(self):
        from ..effects.spy import ButtonSpy
        self._starting = True
        self._ensure_player()

        def job(dev):
            dev.spy_start()
            # Behind a receiver, the spy's events carry the mouse's device index
            return dev.path, dev.hidpp.feature_index(SPY_FEATURE), dev.hidpp.index

        def started(result, error):
            self._starting = False
            if error or not result[1]:
                self.error = f"Can't watch the buttons: {error or 'Mouse Button Spy missing'}"
                self.state.status.emit("error", self.error)
                return
            self.error = None
            self.spy = ButtonSpy(*result, on_change=self._buttons_changed.emit)
            self.spy.start()
            self._mask = 0
        self.state.bridge.call(job, started)

    def _stop(self):
        if self.spy is not None:
            self.spy.stop()
            self.spy = None
            if self.state.connected:
                self.state.bridge.call(lambda dev: dev.spy_stop())
        if self.player is not None:
            self.player.stop_all()

    def shutdown(self):
        self._stop()
        if self.player is not None:
            self.player.close()
            self.player = None

    def _gshift_held(self, mask):
        profile = self.state.profile()
        if profile is None:
            return False
        return any(mask & (1 << i) for i, b in enumerate(profile.buttons[:16])
                   if isinstance(b, Special) and b.function == SPECIAL_CODES["gshift"])

    @Slot()
    def _tick(self):
        if self.spy is None:
            return
        slot = self.state.active_slot
        for old, new in self.spy.changes():
            for listener in list(self._spy_listeners):
                try:
                    listener(old, new)
                except Exception:  # noqa: BLE001
                    pass
            layer = 1 if self._gshift_held(new | old) else 0
            for button in range(16):
                bit = 1 << button
                if (old ^ new) & bit == 0:
                    continue
                key = (slot, layer, button)
                if not new & bit:  # released: stop whatever this button started, on either layer
                    self.player.release(key)
                    self.player.release((slot, 1 - layer, button))
                    continue
                # A toggled key is let go by the next press of its button, even after a
                # profile or G-Shift change, so nothing stays stuck down.
                if self.player.unlatch(lambda k: k[2] == button):
                    continue
                held = self.toggles.get(_key(*key))
                if held is not None:
                    self.player.press(key, toggle_events(held), "latch")
                    continue
                mid = self.app_buttons.get(_key(*key))
                macro = self.get(mid) if mid else None
                if macro is not None:
                    try:
                        events = macros.play_events(macro, self.keylabels.typing)
                    except macros.MacroError as e:
                        self.state.status.emit("error", f"“{macro.name}”: {e}")
                        continue
                    self.player.press(key, events, macro.mode)
