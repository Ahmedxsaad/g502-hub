"""Macros: the user's list, which buttons play them, and playing the app ones.

A macro stored in the mouse is a binding the firmware plays by itself. A
macro run by the app leaves its button disabled in the mouse; Mouse Button
Spy reports the press and the app plays the macro through a virtual input
device, so it can do anything the keyboard and mouse can.

A toggled key or mouse button works the same way: its button is disabled in
the mouse, and the app holds the key down on one press and lets go on the next.

While a computer profile is on (computer.py), the app plays every button but the
plain clicks. Those presses are played straight from the Button Spy's thread
(`_play`), so they don't wait for the window.
"""

import time

from PySide6.QtCore import QObject, Qt, QTimer, Signal, Slot

from .. import hostmode, macros, onboard, settings
from ..device import DeviceNotFound
from ..onboard import SPECIAL_CODES, Special

SPY_FEATURE = 0x8110
RETRY_MS = 500       # after the Button Spy stops by itself (unplugged, mostly)
GIVE_UP_S = 5.0      # it stopped again this soon: watching the buttons doesn't work


def _key(slot, layer, button):
    """slot: a profile's key, so a computer profile's id too."""
    return f"{slot}:{layer}:{button}"


def _started_by(button):
    """Matches what a mouse button started in the player, whatever the profile and layer."""
    return lambda k: len(k) == 3 and k[2] == button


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
    _asked = Signal(tuple)  # from the Button Spy's thread: something for the window's to do

    def __init__(self, state, keylabels):
        super().__init__()
        self.state = state
        self.keylabels = keylabels
        saved = settings.load()
        self.macros = macros.load(saved.get("macros"))
        # "slot:layer:button" -> macro id; for a profile on the computer, its id instead of the slot
        self.app_buttons = {**saved.get("app_macros", {}), **saved.get("computer_macros", {})}
        self.toggles = {}  # "slot:layer:button" -> the Key or MouseButton it holds down
        for key, raw in {**saved.get("app_toggles", {}), **saved.get("computer_toggles", {})}.items():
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
        self._restarted = float("-inf")
        # Only for the Button Spy's thread, while a computer profile is on
        self._sniper = None  # the button holding the sniper DPI
        self._buttons_changed.connect(self._tick, Qt.ConnectionType.QueuedConnection)
        self._asked.connect(self._do, Qt.ConnectionType.QueuedConnection)
        state.connectedChanged.connect(lambda _: self.sync(restart=True))
        state.bridge.dropped.connect(self._reopened)
        state.activeChanged.connect(self.sync)
        state.ready_to_play = self.get_ready
        state.app_action = self.app_action
        state.held = lambda: self.spy_mask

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
        toggles = {k: b.encode().hex() for k, b in self.toggles.items()}
        # Apart from the slots' own: versions before computer profiles can't read those keys, and
        # someone may go back to one
        settings.update(macros=[m.to_dict() for m in self.macros],
                        **{f"{kind}_{name}": {k: v for k, v in keys.items() if k.startswith("c") == (kind == "computer")}
                           for name, keys in (("macros", self.app_buttons), ("toggles", toggles))
                           for kind in ("app", "computer")})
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
                slot, layer, button = key.split(":")
                slot = int(slot) if slot.isdigit() else slot
                if isinstance(slot, int) or self.state.computer_profile(slot) is not None:
                    out.append((slot, int(layer), int(button)))
        return out

    def uses(self, macro_id):
        """(profile key, layer, button) of every button that plays a macro: the slots' first."""
        return sorted(self.onboard_uses(macro_id) + self.app_uses(macro_id),
                      key=lambda use: (isinstance(use[0], str), use))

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
        if macro.target == "app" or isinstance(slot, str):  # the app plays all of a computer profile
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

    def specials(self, key):
        """The app macros and toggles of a profile: ({"layer:button": macro id}, {"layer:button": binding})."""
        return tuple({k.split(":", 1)[1]: v for k, v in kept.items() if k.split(":", 1)[0] == str(key)}
                     for kept in (self.app_buttons, self.toggles))

    def set_specials(self, key, specials=({}, {})):
        """Make these a profile's app macros and toggles, instead of what it had."""
        if self.specials(key) == tuple(specials):
            return
        for kept, new in zip((self.app_buttons, self.toggles), specials):
            for k in [k for k in kept if k.split(":", 1)[0] == str(key)]:
                del kept[k]
            kept.update({f"{key}:{place}": v for place, v in new.items()})
        self._persist()
        self.sync()

    def specials_for_computer(self, key):
        """specials(), for a copy of the profile on the computer: the macros stored in the mouse are the
        app's to play there. Also how many it can't (made by G HUB: G502 Hub doesn't know them)."""
        played, toggles = self.specials(key)
        lost, profile = 0, self.state.profile(key)
        for layer, bindings in enumerate((profile.buttons, profile.gshift)):
            for button, binding in enumerate(bindings):
                if isinstance(binding, onboard.Macro):
                    macro = self.macro_on(key, layer, button, binding)
                    if macro is not None:
                        played[f"{layer}:{button}"] = macro.id
                    else:
                        lost += 1
        return (played, toggles), lost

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
            if not isinstance(slot, str):
                self.assign(slot, layer, button, macro.id)

    # ------------------------------------------------------------ shared spy & Lua helpers

    @property
    def spy_mask(self):
        """Live 16-bit physical button mask from Mouse Button Spy (0 if not running)."""
        spy = self.spy  # the window's thread may end it meanwhile
        return spy.mask if spy is not None else 0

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
        want = bool(self.app_buttons or self.toggles or self._spy_listeners or
                    isinstance(self.state.heading_key, str)) and self.state.connected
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
            if isinstance(error, (OSError, DeviceNotFound)):  # the mouse went away: this starts again with it
                self._restarted = float("-inf")
                self.state.lost(error)
            if not self.state.connected:
                return
            if error or not result[1]:
                self._cant_watch(error or "Mouse Button Spy missing")
                return
            self.error = None
            self.spy = ButtonSpy(*result, on_change=self._buttons_changed.emit, first=self._play)
            self._sniper = None
            self.spy.start()
            self._mask = 0
            if self.spy.state == "error":
                self._cant_watch(self.spy.error)
        self.state.bridge.call(job, started)

    def _reopened(self, _error):
        """The next request opens the mouse again, maybe elsewhere (it was put on its cable): watch
        its buttons there."""
        if self.spy is not None:
            self.sync(restart=True)

    def _cant_watch(self, why):
        self.error = f"Can't watch the buttons: {why}"
        if isinstance(self.state.computer_id or self.state.heading_key, str):
            self.state.leave_computer(self.error)  # its buttons would do nothing at all
        else:
            self.state.status.emit("error", self.error)

    def _spy_failed(self):
        """The Button Spy stopped by itself. Unplugging the mouse does that too: see if it's still there."""
        spy = self.spy

        def retry():
            if self.spy is not spy or not self.state.connected:
                return
            if time.monotonic() - self._restarted < GIVE_UP_S:
                self._cant_watch(spy.error)
                return
            self._restarted = time.monotonic()
            self.sync(restart=True)
        if self.player is not None:
            self.player.stop_matching(lambda k: len(k) == 3)  # the buttons' releases won't be seen
        self.state.dpi_button("shift", False)
        QTimer.singleShot(RETRY_MS, self, retry)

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
        spy = self.spy
        if spy is None:
            return
        slot = self.state.active_slot
        if spy.state == "error":
            self._spy_failed()
        down = set()
        for old, new in spy.changes():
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
                    # but not what _play started since, if it's down again
                    again = spy.mask & bit
                    self.player.let_go(lambda k: _started_by(button)(k) and not (again and isinstance(k[0], str)))
                    down.discard(button)
                    continue
                down.add(button)
                # A toggled key is let go by the next press of its button, even after a
                # profile or G-Shift change, so nothing stays stuck down.
                if self.player.unlatch(_started_by(button)):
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
        # A computer profile may have come on while the window was busy: then _play saw these buttons
        # come up before they were pressed above
        for button in down:
            if not spy.mask >> button & 1:
                self.player.let_go(_started_by(button))

    # ------------------------------------------------------------ playing a computer profile

    def get_ready(self):
        """Before a computer profile is turned on: be able to press keys and to see the buttons, or say
        why that can't be."""
        self._ensure_player()
        if not self.player.prepare():
            return self.player.error
        self.keylabels.typing(" ")  # makes its table here rather than on the Button Spy's thread
        self.sync()
        return None

    def app_action(self, key, layer, button):
        """The app macro or toggle on a button, for computer.make_plan()."""
        held = self.toggles.get(_key(key, layer, button))
        if held is not None:
            return ("toggle", held)
        mid = self.app_buttons.get(_key(key, layer, button))
        return ("macro", mid) if mid else None

    def _play(self, old, new):
        """The Button Spy's thread: play what changed if a computer profile is on. True if it was."""
        playing = self.state.playing
        player = self.player
        if self._sniper is not None and not new >> self._sniper & 1:  # even if the profile is off just now
            self._sniper = None
            self._asked.emit(("dpi", "shift", False))
        if playing is None or player is None:
            return False
        plan, mapping = playing
        for button in range(16):
            bit = 1 << button
            if not (old ^ new) & bit or plan.gshift & bit:
                continue
            if not new & bit:
                player.let_go(_started_by(button))
            elif not player.unlatch(_started_by(button)):  # the second press of a toggled key ends it
                if button < len(mapping) and not mapping[button]:  # otherwise the mouse sends it
                    # A G-Shift button the mouse sends something else for until its new mapping isn't one yet
                    gshift = new & plan.gshift & ~hostmode.busy_buttons(mapping, mapping)
                    self._press(player, plan, 1 if gshift else 0, button)
        # Left and right click are the app's only while G-Shift is held and they have an action there. And
        # a switch of profiles while a button was held left the mouse its last mapping
        wanted = plan.wanted(new)
        if wanted != mapping and not new & hostmode.busy_buttons(mapping, wanted):
            self._asked.emit(("hand over", plan))
        return True

    def _press(self, player, plan, layer, button):
        action = plan.layers[layer][button]
        if action is None:
            return
        kind, key = action[0], (plan.key, layer, button)
        if kind == "play":
            player.press(key, *action[1:])
        elif kind == "toggle":
            player.press(key, toggle_events(action[1]), "latch")
        elif kind == "macro":
            macro = self.get(action[1])
            if macro is not None:
                try:
                    events = macros.play_events(macro, self.keylabels.typing)
                except macros.MacroError as e:
                    self._asked.emit(("error", f"“{macro.name}”: {e}"))
                else:
                    player.press(key, events, macro.mode)
        elif kind == "dpi":
            if action[1] == "shift":
                self._sniper = button
            self._asked.emit(("dpi", action[1], True))
        else:
            self._asked.emit(action)

    @Slot(tuple)
    def _do(self, asked):
        kind, state = asked[0], self.state
        if kind == "dpi":
            state.dpi_button(*asked[1:])
        elif kind == "hand over":
            state.hand_over(*asked[1:])
        elif kind == "error":
            state.status.emit("error", asked[1])
        elif kind == "unknown":
            state.status.emit("error", self.tr("G502 Hub can't press that key for a profile on this computer"))
        elif kind == "profile" and state.computer_id is not None:
            if asked[1] is None:
                state.leave_computer()
            else:
                state.activate(asked[1])
