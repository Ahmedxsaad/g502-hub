"""Output sink abstraction for Lua scripts (uinput in production, RecordingSink in tests).

Adapted from pxmouse (MIT license, https://github.com/Gianlz/pxmouse).
"""

import threading
import time

from ..lua_keys import EVDEV_CODES

EV_KEY, EV_REL, EV_ABS = 0x01, 0x02, 0x03
REL_X, REL_Y, REL_HWHEEL, REL_WHEEL = 0x00, 0x01, 0x06, 0x08
REL_WHEEL_HI_RES, REL_HWHEEL_HI_RES = 0x0B, 0x0C
ABS_X, ABS_Y = 0x00, 0x01
INPUT_PROP_POINTER = 0x00


class Sink:
    def key(self, code: int, down: bool): raise NotImplementedError
    def button(self, code: int, down: bool): raise NotImplementedError
    def rel(self, dx: int, dy: int): raise NotImplementedError
    def wheel(self, clicks: int): raise NotImplementedError
    def abs_to(self, x: int, y: int): raise NotImplementedError  # 0..65535 across the layout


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

    def _emit_tracked(self, kind, fn, code, down):
        k = (kind, code)
        with self._lock:
            n = self._held.get(k, 0)
            if down:
                if n == 0:
                    fn(code, True)
                self._held[k] = n + 1
            elif n > 1:
                self._held[k] = n - 1
            elif n == 1:
                self._held.pop(k, None)
                fn(code, False)

    def key(self, code, down):
        self._emit_tracked("key", self.inner.key, code, down)

    def button(self, code, down):
        self._emit_tracked("btn", self.inner.button, code, down)

    def rel(self, dx, dy): self.inner.rel(dx, dy)
    def wheel(self, clicks): self.inner.wheel(clicks)
    def abs_to(self, x, y): self.inner.abs_to(x, y)

    def held(self):
        with self._lock:
            return sorted(self._held)

    def release_all(self):
        with self._lock:
            held, self._held = sorted(self._held), {}
        for kind, code in reversed(held):
            try:
                (self.inner.key if kind == "key" else self.inner.button)(code, False)
            except Exception:  # noqa: BLE001
                pass


class UInputSink(Sink):
    """Synthetic keyboard + mouse (+ lazy absolute pointer) on /dev/uinput.

    Devices are created lazily on first emission so idle apps never touch /dev/uinput
    and python-evdev stays optional until synthetic input is emitted.
    """

    NAME = "G502 Hub Lua virtual input"
    ABS_NAME = "G502 Hub Lua virtual absolute"

    def __init__(self):
        self._ui = None
        self._abs = None
        self._lock = threading.Lock()

    def _ensure_ui(self):
        if self._ui is None:
            try:
                from evdev import UInput
            except ImportError as exc:
                raise RuntimeError("python-evdev is not installed") from exc
            key_codes = list(range(1, 249)) + [
                EVDEV_CODES["BTN_LEFT"], EVDEV_CODES["BTN_RIGHT"], EVDEV_CODES["BTN_MIDDLE"],
                EVDEV_CODES["BTN_SIDE"], EVDEV_CODES["BTN_EXTRA"], EVDEV_CODES["BTN_FORWARD"],
                EVDEV_CODES["BTN_BACK"], EVDEV_CODES["BTN_TASK"],
            ]
            caps = {
                EV_KEY: key_codes,
                EV_REL: [REL_X, REL_Y, REL_WHEEL, REL_HWHEEL,
                         REL_WHEEL_HI_RES, REL_HWHEEL_HI_RES],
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
        self._emit((EV_KEY, int(code), 1 if down else 0))

    def button(self, code, down):
        self._emit((EV_KEY, int(code), 1 if down else 0))

    def rel(self, dx, dy):
        evs = []
        if dx:
            evs.append((EV_REL, REL_X, int(dx)))
        if dy:
            evs.append((EV_REL, REL_Y, int(dy)))
        if evs:
            self._emit(*evs)

    def wheel(self, clicks):
        if clicks:
            c = int(clicks)
            self._emit((EV_REL, REL_WHEEL, c), (EV_REL, REL_WHEEL_HI_RES, 120 * c))

    def abs_to(self, x, y):
        try:
            from evdev import AbsInfo, UInput
        except ImportError as exc:
            raise RuntimeError("python-evdev is not installed") from exc
        with self._lock:
            if self._abs is None:
                ai = AbsInfo(value=0, min=0, max=65535, fuzz=0, flat=0, resolution=0)
                self._abs = UInput(
                    {EV_KEY: [EVDEV_CODES["BTN_LEFT"]], EV_ABS: [(ABS_X, ai), (ABS_Y, ai)]},
                    name=self.ABS_NAME, vendor=0x0001, product=0x0002,
                    input_props=[INPUT_PROP_POINTER],
                )
            self._abs.write(EV_ABS, ABS_X, max(0, min(65535, int(x))))
            self._abs.write(EV_ABS, ABS_Y, max(0, min(65535, int(y))))
            self._abs.syn()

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
