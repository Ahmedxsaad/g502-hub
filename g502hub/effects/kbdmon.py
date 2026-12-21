"""Read-only keyboard modifier monitor for Lua IsModifierPressed() and LED lock queries.

Never grabs any input device; only observes EV_KEY events for modifier keys on
attached keyboards so Lua scripts can query modifier state under Wayland and X11
without ever tracking non-modifier keys. Started lazily on first query.

Adapted from pxmouse (MIT license, https://github.com/Gianlz/pxmouse).
"""

import os
import select
import threading
import time
from pathlib import Path

from ..lua_keys import ALL_MODIFIER_CODES, EVDEV_CODES

EV_KEY = 0x01
KEY_A = EVDEV_CODES["KEY_A"]
LOCK_LEDS = frozenset({"capslock", "numlock", "scrolllock"})


def lock_on(name: str) -> bool:
    """Return True if a keyboard lock LED ('capslock', 'numlock', 'scrolllock') is lit."""
    target = str(name).strip().lower()
    if target not in LOCK_LEDS:
        return False
    for p in Path("/sys/class/leds").glob(f"*::{target}"):
        try:
            if int((p / "brightness").read_text().strip()) > 0:
                return True
        except (OSError, ValueError):
            pass
    return False


class KeyboardMonitor:
    """Tracks currently pressed modifier evdev key codes across attached keyboards."""

    def __init__(self, ignore_prefixes=("G502 Hub", "pxmouse")):
        self.ignore_prefixes = tuple(ignore_prefixes)
        self._lock = threading.Lock()
        self._start_lock = threading.Lock()
        self._pressed = set()
        self._devs = {}   # fd -> InputDevice
        self._seen = set()
        self._halt = threading.Event()
        self._ready = threading.Event()
        self._thread = None
        self.available = False
        self.error = None

    @property
    def started(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self):
        with self._start_lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._halt.clear()
            self._ready.clear()
            self._thread = threading.Thread(target=self._run, name="lua-kbdmon", daemon=True)
            self._thread.start()
        self._ready.wait(0.5)

    def stop(self, wait: float = 1.0):
        with self._start_lock:
            self._halt.set()
            t = self._thread
            if t is not None and t.is_alive():
                t.join(wait)
            self._thread = None
            self._ready.clear()
            self._close_all()
            with self._lock:
                self._pressed.clear()

    def is_pressed(self, code: int) -> bool:
        code = int(code)
        if code not in ALL_MODIFIER_CODES:
            return False
        with self._lock:
            return code in self._pressed

    def _close_all(self):
        for dev in list(self._devs.values()):
            try:
                dev.close()
            except OSError:
                pass
        self._devs.clear()
        self._seen.clear()

    def _scan(self):
        try:
            from evdev import InputDevice, list_devices
        except ImportError as exc:
            self.available = False
            self.error = str(exc)
            return

        present = set(list_devices())
        for fd, dev in list(self._devs.items()):
            if dev.path not in present:
                self._devs.pop(fd, None)
                self._seen.discard(dev.path)
                try:
                    dev.close()
                except OSError:
                    pass

        perm_denied = False
        for path in present - self._seen:
            self._seen.add(path)
            try:
                dev = InputDevice(path)
            except PermissionError:
                perm_denied = True
                continue
            except OSError:
                continue
            try:
                caps = dev.capabilities().get(EV_KEY, [])
                if dev.name.startswith(self.ignore_prefixes) or KEY_A not in caps:
                    dev.close()
                    continue
                os.set_blocking(dev.fd, False)
                self._devs[dev.fd] = dev
                active = [c for c in dev.active_keys() if c in ALL_MODIFIER_CODES]
                if active:
                    with self._lock:
                        self._pressed.update(active)
            except OSError:
                try:
                    dev.close()
                except OSError:
                    pass

        self.available = bool(self._devs)
        if not self._devs and perm_denied:
            self.error = "no read access to /dev/input/event* (add user to the 'input' group for IsModifierPressed)"
        elif self._devs:
            self.error = None

    def _run(self):
        self._scan()
        self._ready.set()
        last_scan = time.monotonic()
        while not self._halt.is_set():
            now = time.monotonic()
            if now - last_scan > 2.0:
                self._scan()
                last_scan = now
            if not self._devs:
                self._halt.wait(0.5)
                continue
            try:
                ready, _, _ = select.select(list(self._devs), [], [], 0.25)
            except (OSError, ValueError):
                self._scan()
                continue
            for fd in ready:
                dev = self._devs.get(fd)
                if dev is None:
                    continue
                try:
                    for ev in dev.read():
                        if ev.type == EV_KEY and ev.value in (0, 1) and ev.code in ALL_MODIFIER_CODES:
                            with self._lock:
                                if ev.value:
                                    self._pressed.add(ev.code)
                                else:
                                    self._pressed.discard(ev.code)
                except BlockingIOError:
                    pass
                except OSError:
                    self._devs.pop(fd, None)
                    self._seen.discard(dev.path)
                    try:
                        dev.close()
                    except OSError:
                        pass
        self._close_all()
