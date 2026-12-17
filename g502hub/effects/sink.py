"""Output sink abstraction for Lua scripts (uinput in production, RecordingSink in tests).

Adapted from pxmouse (MIT license, https://github.com/Gianlz/pxmouse).
"""

import os
import subprocess
import threading
import time
from pathlib import Path

SPAWN_MIN_INTERVAL = 0.1  # prevent a runaway script from fork-bombing the session


class Sink:
    def key(self, code: int, down: bool): raise NotImplementedError
    def button(self, code: int, down: bool): raise NotImplementedError
    def rel(self, dx: int, dy: int): raise NotImplementedError
    def wheel(self, clicks: int): raise NotImplementedError
    def abs_to(self, x: int, y: int): raise NotImplementedError  # 0..65535 across the layout
    def spawn(self, cmd: str): raise NotImplementedError


class RecordingSink(Sink):
    """Thread-safe recorder with timestamps (seconds since creation), used in tests."""

    def __init__(self):
        self.t0 = time.monotonic()
        self.log = []
        self._lock = threading.Lock()

    def _add(self, *rec):
        with self._lock:
            self.log.append((round(time.monotonic() - self.t0, 4),) + rec)

    def key(self, code, down): self._add("key", code, down)
    def button(self, code, down): self._add("btn", code, down)
    def rel(self, dx, dy): self._add("rel", dx, dy)
    def wheel(self, clicks): self._add("wheel", clicks)
    def abs_to(self, x, y): self._add("abs", x, y)
    def spawn(self, cmd): self._add("spawn", cmd)

    def ops(self):
        with self._lock:
            return [r[1:] for r in self.log]

    def down_set(self):
        """Keys/buttons currently held according to the log (for stuck-key assertions)."""
        held = set()
        for r in self.ops():
            if r[0] in ("key", "btn"):
                (held.add if r[2] else held.discard)((r[0], r[1]))
        return held


class TrackedSink(Sink):
    """Wraps a sink and ref-counts held keys/buttons so release_all() leaves nothing stuck."""

    def __init__(self, inner: Sink):
        self.inner = inner
        self._held = {}  # ("key"|"btn", code) -> count
        self._lock = threading.Lock()

    def _track(self, kind, code, down):
        k = (kind, code)
        with self._lock:
            n = self._held.get(k, 0)
            if down:
                self._held[k] = n + 1
                return n == 0
            if n <= 1:
                self._held.pop(k, None)
                return n == 1
            self._held[k] = n - 1
            return False

    def key(self, code, down):
        if self._track("key", code, down):
            self.inner.key(code, down)

    def button(self, code, down):
        if self._track("btn", code, down):
            self.inner.button(code, down)

    def rel(self, dx, dy): self.inner.rel(dx, dy)
    def wheel(self, clicks): self.inner.wheel(clicks)
    def abs_to(self, x, y): self.inner.abs_to(x, y)
    def spawn(self, cmd): self.inner.spawn(cmd)

    def held(self):
        with self._lock:
            return sorted(self._held)

    def release_all(self):
        with self._lock:
            held, self._held = sorted(self._held), {}
        for kind, code in reversed(held):
            (self.inner.key if kind == "key" else self.inner.button)(code, False)


class UInputSink(Sink):
    """Synthetic keyboard + mouse (+ lazy absolute pointer) on /dev/uinput.

    Devices are created lazily on first emission so idle apps never touch /dev/uinput.
    """

    NAME = "G502 Hub Lua virtual input"
    ABS_NAME = "G502 Hub Lua virtual absolute"

    def __init__(self):
        self._ui = None
        self._abs = None
        self._lock = threading.Lock()
        self._last_spawn = 0.0

    def _ensure_ui(self):
        if self._ui is None:
            from evdev import UInput, ecodes as e
            key_codes = list(range(1, 249)) + [
                e.BTN_LEFT, e.BTN_RIGHT, e.BTN_MIDDLE, e.BTN_SIDE, e.BTN_EXTRA,
                e.BTN_FORWARD, e.BTN_BACK, e.BTN_TASK,
            ]
            caps = {
                e.EV_KEY: key_codes,
                e.EV_REL: [e.REL_X, e.REL_Y, e.REL_WHEEL, e.REL_HWHEEL,
                           e.REL_WHEEL_HI_RES, e.REL_HWHEEL_HI_RES],
            }
            self._ui = UInput(caps, name=self.NAME, vendor=0x0001, product=0x0001, version=1)
        return self._ui

    def _emit(self, *events):
        with self._lock:
            ui = self._ensure_ui()
            for t, c, v in events:
                ui.write(t, c, v)
            ui.syn()

    def key(self, code, down):
        from evdev import ecodes as e
        self._emit((e.EV_KEY, int(code), 1 if down else 0))

    def button(self, code, down):
        from evdev import ecodes as e
        self._emit((e.EV_KEY, int(code), 1 if down else 0))

    def rel(self, dx, dy):
        from evdev import ecodes as e
        evs = []
        if dx:
            evs.append((e.EV_REL, e.REL_X, int(dx)))
        if dy:
            evs.append((e.EV_REL, e.REL_Y, int(dy)))
        if evs:
            self._emit(*evs)

    def wheel(self, clicks):
        from evdev import ecodes as e
        if clicks:
            c = int(clicks)
            self._emit((e.EV_REL, e.REL_WHEEL, c), (e.EV_REL, e.REL_WHEEL_HI_RES, 120 * c))

    def abs_to(self, x, y):
        from evdev import AbsInfo, UInput, ecodes as e
        with self._lock:
            if self._abs is None:
                ai = AbsInfo(value=0, min=0, max=65535, fuzz=0, flat=0, resolution=0)
                self._abs = UInput(
                    {e.EV_KEY: [e.BTN_LEFT], e.EV_ABS: [(e.ABS_X, ai), (e.ABS_Y, ai)]},
                    name=self.ABS_NAME, vendor=0x0001, product=0x0002,
                    input_props=[e.INPUT_PROP_POINTER],
                )
            self._abs.write(e.EV_ABS, e.ABS_X, max(0, min(65535, int(x))))
            self._abs.write(e.EV_ABS, e.ABS_Y, max(0, min(65535, int(y))))
            self._abs.syn()

    def spawn(self, cmd):
        now = time.monotonic()
        if now - self._last_spawn < SPAWN_MIN_INTERVAL:
            return
        self._last_spawn = now
        env = dict(os.environ)
        rt = Path(env.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}"))
        env.setdefault("XDG_RUNTIME_DIR", str(rt))
        proc = subprocess.Popen(
            ["sh", "-c", cmd], env=env,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        threading.Thread(target=proc.wait, name="lua-reap", daemon=True).start()

    def close(self):
        with self._lock:
            for u in (self._ui, self._abs):
                if u is not None:
                    try:
                        u.close()
                    except OSError:
                        pass
            self._ui = None
            self._abs = None
