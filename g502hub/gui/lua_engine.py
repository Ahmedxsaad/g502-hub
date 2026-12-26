"""Manages per-slot Lua scripts and runs the active onboard slot's script in G502 Hub.

Unlike onboard macros, Logitech mice have no Lua runtime in firmware: Lua scripts
always run in G502 Hub (including while minimized to the tray). Mouse buttons are
observed via Mouse Button Spy (0x8110) shared with MacroEngine, keyboard modifiers
via a lazy read-only KeyboardMonitor, and synthetic input is emitted via /dev/uinput.
"""

import json
import os
import socket
import threading
import time
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QObject, Qt, Signal, Slot

from .. import lua_keys, scripts, settings
from ..device import snap_dpi
from ..effects.kbdmon import KeyboardMonitor, lock_on as led_lock_on
from ..effects.luaenv import LuaScript, ScriptHost, lua_available
from ..effects.sink import TrackedSink, UInputSink

MAX_LOGS = 500


def _hypr_cursor_pos():
    """Return (x, y) scaled to 0..65535 via Hyprland IPC if Hyprland is running, else None."""
    sig = os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")
    rt = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
    base = rt / "hypr"
    inst = None
    if sig and (base / sig / ".socket.sock").exists():
        inst = base / sig
    elif base.is_dir():
        cands = list(base.glob("*/.socket.sock"))
        if cands:
            inst = max((p.parent for p in cands), key=lambda p: p.stat().st_mtime)
    if inst is None:
        return None

    def req(cmd):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(0.5)
        try:
            s.connect(str(inst / ".socket.sock"))
            s.sendall(cmd.encode())
            chunks = []
            while True:
                b = s.recv(65536)
                if not b:
                    break
                chunks.append(b)
            return b"".join(chunks).decode(errors="replace")
        finally:
            s.close()

    try:
        x, y = (float(v) for v in req("cursorpos").replace(",", " ").split()[:2])
        mons = json.loads(req("j/monitors"))
        w = max(m["x"] + m["width"] / m.get("scale", 1) for m in mons)
        h = max(m["y"] + m["height"] / m.get("scale", 1) for m in mons)
        return int(max(0, min(65535, x / w * 65535))), int(max(0, min(65535, y / h * 65535)))
    except (OSError, ValueError, KeyError, ZeroDivisionError):
        return None


class LuaEngine(QObject, ScriptHost):
    """Per-slot Lua script controller running on the Qt thread with a per-script worker."""

    changed = Signal()
    statusChanged = Signal()
    logAppended = Signal(str)
    logCleared = Signal()

    _dpi_req = Signal(str, object)
    _profile_req = Signal(object)
    _load_done = Signal(int, int, object, object)

    def __init__(self, state, macro_engine, sink=None, enable_kbdmon=True):
        QObject.__init__(self)
        self.state = state
        self.macros = macro_engine
        self._own_sink = sink is None
        self._raw_sink = sink if sink is not None else UInputSink()
        self.sink = TrackedSink(self._raw_sink)
        self.scripts = scripts.load(settings.load().get("lua_scripts"))
        self._script = None
        self._running_slot = None
        self._running_sig = None
        self._failed = {}  # slot -> (signature, error_message) for failed loads
        self._gen = 0
        self.error = None
        self._primary_events = False
        self._spy_registered = False
        self._cached_dpi = 0
        self._logs = []
        self._log_lock = threading.Lock()
        self._enable_kbdmon = enable_kbdmon
        self._kbdmon = KeyboardMonitor() if enable_kbdmon else None

        self._dpi_req.connect(self._handle_dpi, Qt.ConnectionType.QueuedConnection)
        self._profile_req.connect(self._handle_profile, Qt.ConnectionType.QueuedConnection)
        self._load_done.connect(self._on_load_done, Qt.ConnectionType.QueuedConnection)

        state.loaded.connect(self._on_state_update)
        state.activeChanged.connect(self._on_state_update)
        state.connectedChanged.connect(self._on_connected)

    # ------------------------------------------------------------ public state

    @property
    def available(self) -> bool:
        return lua_available()

    @property
    def loading(self) -> bool:
        return self._script is not None and self._script.loading and not self._script.stopped

    @property
    def running(self) -> bool:
        return self._script is not None and not self._script.stopped

    @property
    def running_slot(self):
        return self._running_slot if self.running else None

    @property
    def keyboard_error(self):
        return self._kbdmon.error if self._kbdmon is not None else None

    @property
    def keyboard_started(self) -> bool:
        return self._kbdmon is not None and self._kbdmon.started

    def get(self, slot: int) -> scripts.ProfileScript:
        return self.scripts.setdefault(int(slot), scripts.ProfileScript())

    def set_script(self, slot: int, *, enabled=None, source=None, apply_now: bool = True):
        """Update a slot's script settings, persist to disk, and sync if active."""
        slot = int(slot)
        sc = self.get(slot)
        changed = False
        if enabled is not None and sc.enabled != bool(enabled):
            sc.enabled = bool(enabled)
            changed = True
        if source is not None and sc.source != str(source):
            sc.source = str(source)
            changed = True
        if not changed:
            return
        self._failed.pop(slot, None)
        self._persist()
        if apply_now and slot == self.state.active_slot:
            self.sync()

    def _persist(self):
        settings.update(lua_scripts=scripts.dump(self.scripts))
        self.changed.emit()

    def log_tail(self, n: int = 200) -> list[str]:
        with self._log_lock:
            return list(self._logs[-n:])

    def reload_active(self):
        """Force-restart the active slot's script (e.g. when Apply is clicked)."""
        self.sync(force=True)

    def stop_script(self):
        """Stop the currently running script and release any keys/buttons it held."""
        self._stop_active(fire_deactivated=True, wait=False)
        self.statusChanged.emit()

    def panic(self):
        """Emergency stop: halt script, abort Lua macros, release every synthetic key/button."""
        self._stop_active(fire_deactivated=False, wait=False)
        self.macros.abort_lua_macros()
        self.sink.release_all()
        self.log(self.tr("Panic: script stopped and all virtual keys released."))
        self.statusChanged.emit()

    # ------------------------------------------------------------ lifecycle

    def _refresh_cached_dpi(self):
        profile = self.state.profile() if self.state.connected else None
        idx = self.state.dpi_index
        if profile is not None and idx is not None and 0 <= idx < len(profile.dpi) and profile.dpi[idx]:
            self._cached_dpi = int(profile.dpi[idx])

    def _on_state_update(self):
        self._refresh_cached_dpi()
        self.sync()

    def _on_connected(self, connected: bool):
        if connected:
            self._refresh_cached_dpi()
            self.sync()
        else:
            self._stop_active(fire_deactivated=True, wait=False)
            self.statusChanged.emit()

    def sync(self, force: bool = False):
        """Ensure the running Lua script matches the currently active onboard profile slot.

        Never blocks the GUI thread: script compilation and top-level execution run on
        the script's worker thread and report completion via _load_done.
        """
        if not self.state.connected or not self.state.active_slot:
            self._stop_active(fire_deactivated=True, wait=False)
            self.statusChanged.emit()
            return

        slot = self.state.active_slot
        sc = self.get(slot)
        sig = sc.signature()

        if force:
            self._failed.pop(slot, None)
        elif slot in self._failed:
            failed_sig, failed_err = self._failed[slot]
            if failed_sig == sig:
                if self._script is not None:
                    self._stop_active(fire_deactivated=True, wait=False)
                if self.error != failed_err:
                    self.error = failed_err
                    self.statusChanged.emit()
                return
            self._failed.pop(slot, None)

        if not force and self._running_slot == slot and self._running_sig == sig:
            if self.running or (not sig[0] and self.error is None):
                return

        self._stop_active(fire_deactivated=True, wait=False)
        self.error = None

        if not sig[0]:
            self.statusChanged.emit()
            return

        if not self.available:
            self.error = self.tr("lupa (Lua 5.3 runtime) is not installed.")
            self._failed[slot] = (sig, self.error)
            self.log(f"script error: {self.error}")
            self.statusChanged.emit()
            return

        self._gen += 1
        gen = self._gen
        self._primary_events = False
        self._ensure_monitors(True)
        script = LuaScript(
            sc.source,
            self,
            name=f"slot-{slot}",
            wait=False,
            on_loaded=lambda err, g=gen, s=slot, sg=sig: self._load_done.emit(g, s, sg, err),
        )
        self._script = script
        self._running_slot = slot
        self._running_sig = sig
        script.fire("PROFILE_ACTIVATED", 0, "mouse")
        self.statusChanged.emit()

    @Slot(int, int, object, object)
    def _on_load_done(self, gen: int, slot: int, sig, err):
        if gen != self._gen:
            return
        if err is None:
            self._failed.pop(slot, None)
            profile = self.state.profile(slot)
            pname = (profile and profile.name) or QCoreApplication.translate("ScriptsPage", "Profile {n}").format(n=slot)
            self.log(self.tr("Script loaded for {name} (slot {slot}).").format(name=pname, slot=slot))
        else:
            self._script = None
            self.error = str(err)
            self._failed[slot] = (sig, self.error)
            self._primary_events = False
            self._ensure_monitors(False)
            self.log(f"script error: {err}")
        self.statusChanged.emit()

    def _ensure_monitors(self, active: bool):
        if active:
            if not self._spy_registered:
                self._spy_registered = True
                self.macros.add_spy_listener(self._on_spy_change)
        else:
            if self._spy_registered:
                self._spy_registered = False
                self.macros.remove_spy_listener(self._on_spy_change)
            if self._kbdmon is not None and self._kbdmon.started:
                threading.Thread(target=self._kbdmon.stop, name="lua-kbdmon-stop", daemon=True).start()

    def _ensure_kbdmon(self):
        """Start the read-only keyboard modifier monitor lazily on first modifier/lock query."""
        if self._kbdmon is not None and not self._kbdmon.started:
            prev_err = self._kbdmon.error
            self._kbdmon.start()
            if self._kbdmon.error != prev_err:
                self.statusChanged.emit()

    def _stop_active(self, fire_deactivated: bool = True, wait: bool = False):
        self._gen += 1
        sc = self._script
        self._script = None
        self._running_slot = None
        self._running_sig = None
        self._primary_events = False
        self._ensure_monitors(False)
        if sc is None:
            if wait:
                self.sink.release_all()
            return

        def retire():
            if fire_deactivated and not sc.loading and not sc.stopped:
                sc.fire("PROFILE_DEACTIVATED", 0, "mouse")
                deadline = time.monotonic() + 0.4
                while not sc.idle() and time.monotonic() < deadline:
                    time.sleep(0.01)
            sc.stop(wait=2.0)

        if wait:
            retire()
            self.sink.release_all()
        else:
            if not fire_deactivated or sc.loading:
                sc.abort.set()
            threading.Thread(target=retire, name="lua-stop", daemon=True).start()

    def shutdown(self):
        self._stop_active(fire_deactivated=True, wait=True)
        if self._kbdmon is not None and self._kbdmon.started:
            self._kbdmon.stop()
        if self._own_sink and hasattr(self._raw_sink, "close"):
            self._raw_sink.close()

    # ------------------------------------------------------------ spy events

    def _on_spy_change(self, old_mask: int, new_mask: int):
        sc = self._script
        if sc is None or sc.stopped:
            return
        diff = old_mask ^ new_mask
        for bit in range(11):
            mask_bit = 1 << bit
            if not (diff & mask_bit):
                continue
            arg = lua_keys.SPY_BIT_TO_EVENT_ARG[bit]
            if arg == 1 and not self._primary_events:
                continue
            event = "MOUSE_BUTTON_PRESSED" if (new_mask & mask_bit) else "MOUSE_BUTTON_RELEASED"
            sc.fire(event, arg, "mouse")

    # ------------------------------------------------------------ ScriptHost API

    def log(self, msg: str):
        line = f"{time.strftime('%H:%M:%S')} {msg}"
        with self._log_lock:
            self._logs.append(line)
            if len(self._logs) > MAX_LOGS:
                del self._logs[:-MAX_LOGS]
        self.logAppended.emit(line)

    def clear_log(self):
        with self._log_lock:
            self._logs.clear()
        self.logCleared.emit()

    def mouse_pressed(self, button_num: int) -> bool:
        bit = lua_keys.spy_bit_for_query(button_num)
        return bool(self.macros.spy_mask & (1 << bit))

    def key_pressed(self, code: int) -> bool:
        if self._kbdmon is None:
            return False
        self._ensure_kbdmon()
        return self._kbdmon.is_pressed(code)

    def lock_on(self, name: str) -> bool:
        return led_lock_on(name)

    def cursor_pos(self):
        pos = _hypr_cursor_pos()
        if pos is not None:
            return pos
        return (32767, 32767)

    def play_macro(self, name: str, abort: threading.Event):
        try:
            ok = self.macros.play_macro_sync(name, abort)
        except Exception as ex:  # noqa: BLE001
            self.log(f"PlayMacro({name!r}): {ex}")
            return
        if not ok:
            self.log(f"PlayMacro: no macro named {name!r}")

    def press_macro(self, name: str):
        try:
            ok = self.macros.press_macro(name)
        except Exception as ex:  # noqa: BLE001
            self.log(f"PressMacro({name!r}): {ex}")
            return
        if not ok:
            self.log(f"PressMacro: no macro named {name!r}")

    def release_macro(self, name: str):
        self.macros.release_macro(name)

    def abort_macros(self):
        self.macros.abort_lua_macros()

    def set_primary_events(self, enabled: bool):
        self._primary_events = bool(enabled)

    def dpi_op(self, op: str, value=None):
        self._dpi_req.emit(str(op), value)

    def get_dpi(self) -> int:
        return int(self._cached_dpi)

    def set_profile(self, slot_or_name):
        self._profile_req.emit(slot_or_name)

    # ------------------------------------------------------------ Qt-thread device ops

    @Slot(str, object)
    def _handle_dpi(self, op: str, value):
        if not self.state.connected:
            return
        if op == "set" and value is not None:
            target = snap_dpi(value, self.state.dpi_ranges)
            self._cached_dpi = target
            self.state.preview_dpi(target)
            return
        if op in ("next", "prev"):
            profile = self.state.profile()
            if profile is None:
                return
            levels = [slot for slot, _ in profile.dpi_levels()]
            if not levels:
                return
            cur = self.state.dpi_index
            pos = levels.index(cur) if cur in levels else 0
            new_pos = min(len(levels) - 1, pos + 1) if op == "next" else max(0, pos - 1)
            new_idx = levels[new_pos]
            if new_idx != cur:
                self._cached_dpi = int(profile.dpi[new_idx])
                self.state.dpi_index = new_idx
                self.state.bridge.call(lambda dev, idx=new_idx: dev.set_current_dpi_index(idx))
                self.state.activeChanged.emit()

    @Slot(object)
    def _handle_profile(self, target):
        if not self.state.connected or not self.state.profiles:
            return
        slot = None
        if isinstance(target, int):
            if 1 <= target <= len(self.state.profiles):
                slot = target
        else:
            text = str(target).strip()
            if text.isdigit():
                n = int(text)
                if 1 <= n <= len(self.state.profiles):
                    slot = n
            else:
                low = text.lower()
                for n, prof in enumerate(self.state.profiles, 1):
                    if prof.name and prof.name.lower() == low:
                        slot = n
                        break
        if slot is not None and slot != self.state.active_slot:
            self.state.activate(slot)
