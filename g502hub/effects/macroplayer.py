"""Plays expanded macros (macros.expand) through a virtual input device.

The device is python-evdev's UInput on /dev/uinput, created on the first play.
Each playing macro has its own thread; stopping one releases whatever it holds.
"""

import threading
import time

from .. import keys

EV_SYN, EV_KEY, EV_REL = 0x00, 0x01, 0x02
REL_X, REL_Y, REL_HWHEEL, REL_WHEEL = 0x00, 0x01, 0x06, 0x08
# Mouse button bits (onboard.MOUSE_BUTTON_NAMES order) -> BTN_LEFT, RIGHT, MIDDLE, SIDE, EXTRA and
# on, as Linux numbers a mouse's buttons 1 to 16
BUTTON_EVDEV = {1 << n: 0x110 + n for n in range(16)}
# Keys the mouse can press that keys.py has no name for, as Linux's hid-input maps them: the second
# backslash, keypad = and , and the Japanese and Korean ones
OTHER_KEYS = {0x32: 43, 0x67: 117, 0x85: 121, 0x87: 89, 0x88: 93, 0x89: 124, 0x8A: 92, 0x8B: 94,
              0x90: 122, 0x91: 123, 0x92: 90, 0x93: 91, 0x94: 85}
# Consumer usages (keys.CONSUMER) -> evdev key codes, as Linux's hid-input maps them
CONSUMER_EVDEV = {
    0x00CD: 164, 0x00B5: 163, 0x00B6: 165, 0x00B7: 166,   # play-pause, next, previous, stop
    0x00E2: 113, 0x00E9: 115, 0x00EA: 114,                 # mute, volume up, volume down
    0x006F: 225, 0x0070: 224,                              # brightness up, down
    0x0192: 140, 0x0194: 144, 0x018A: 155,                 # calculator, file browser, mail
    0x0223: 172, 0x0224: 158, 0x0225: 159, 0x0227: 173, 0x0221: 217,  # browser home/back/forward/refresh/search
}
PACE_S = 0.004       # after each press or release, so apps see every one
LOOP_FLOOR_S = 0.01  # a repeating macro takes at least this long per round
SCROLL_FIRST_S = 0.3   # a button that scrolls: once at once, again after this long,
SCROLL_AGAIN_S = 0.05  # then this often until it's let go
# once, while-held, toggle and sequence are macro modes; latch holds its events down until the
# next press. A sequence's events are (on press, while held, on release). hold and scroll are plain
# buttons (computer profiles): hold keeps its events down until the button is let go.
MODES = ("once", "while-held", "toggle", "latch", "sequence", "hold", "scroll")


def key_code(usage):
    """The evdev code of a HID keyboard usage, or None."""
    return keys.HID_TO_EVDEV.get(usage) or OTHER_KEYS.get(usage)


def can_play(event):
    """Whether the virtual device has what this event presses."""
    if event[0] == "key":
        return not event[2] or key_code(event[2]) is not None
    return event[0] != "consumer" or event[1] in CONSUMER_EVDEV


def _press_codes(event):
    """The evdev codes a key, button or media key event presses, in order (modifiers first)."""
    if event[0] == "key":
        codes = [code for bit, code in keys.MODIFIER_EVDEV.items() if event[1] & bit]
        code = key_code(event[2]) if event[2] else None
    elif event[0] == "button":
        return [code for bit, code in BUTTON_EVDEV.items() if event[1] & bit]
    else:
        codes, code = [], CONSUMER_EVDEV.get(event[1])
    return codes + ([code] if code is not None else [])


def device_keys():
    """Every key code the virtual device can press."""
    return sorted(set(keys.HID_TO_EVDEV.values()) | set(OTHER_KEYS.values()) | set(keys.MODIFIER_EVDEV.values()) |
                  set(CONSUMER_EVDEV.values()) | set(BUTTON_EVDEV.values()))


class _UInputBackend:
    def __init__(self):
        from evdev import UInput
        self.ui = UInput({EV_KEY: device_keys(), EV_REL: [REL_X, REL_Y, REL_HWHEEL, REL_WHEEL]},
                         name="G502 Hub macros")

    def write(self, type_, code, value):
        self.ui.write(type_, code, value)

    def syn(self):
        self.ui.syn()

    def close(self):
        self.ui.close()


class _Run(threading.Thread):
    def __init__(self, player, key, events, mode):
        super().__init__(daemon=True, name=f"macro {key!r}")
        self.player, self.key, self.events, self.mode = player, key, events, mode
        self.cancel = threading.Event()
        self.released = threading.Event()  # a sequence's button went up
        self.wake = threading.Event()      # set with either, to cut a wait short
        self.held = {}  # evdev key code -> presses not yet released by this macro

    def stop(self):
        self.cancel.set()
        self.wake.set()

    def let_go(self):
        self.released.set()
        self.wake.set()

    def run(self):
        try:
            {"sequence": self._sequence, "scroll": self._scroll}.get(self.mode, self._repeat)()
        except Exception as e:  # a closed device, an odd event
            self.player.error = str(e)
        finally:
            self._release_all()
            self.player._finished(self)

    def _repeat(self):
        while not self.cancel.is_set():
            started = time.monotonic()
            self._play_all(self.events, self.cancel)
            if self.mode == "once":
                break
            if self.mode == "latch":  # keep holding until the next press
                self.cancel.wait()
                break
            rest = LOOP_FLOOR_S - (time.monotonic() - started)
            if rest > 0:
                self.cancel.wait(rest)

    def _scroll(self):
        """Once however short the press, then again and again until the button is let go."""
        self._play_all(self.events, self.cancel)
        wait = SCROLL_FIRST_S
        while not self.wake.wait(wait):
            self._play_all(self.events, self.cancel)
            wait = SCROLL_AGAIN_S

    def _sequence(self):
        """The on-press events once, the while-held ones until the button is let go, then the
        on-release ones. A press part always plays to its end, like G HUB's."""
        press, hold, release = self.events
        self._play_all(press, self.cancel)
        while hold and not self.wake.is_set():
            started = time.monotonic()
            for n, ev in enumerate(hold):
                if self.wake.is_set():  # let go: undo what this round pressed, then stop
                    for rest in hold[n:]:
                        if rest[0] in ("key", "button", "consumer") and not rest[-1] and not self.cancel.is_set():
                            self._play(rest)
                    break
                self._play(ev, self.wake)
            rest = LOOP_FLOOR_S - (time.monotonic() - started)
            if rest > 0:
                self.wake.wait(rest)
        self._play_all(release, self.cancel)

    def _play_all(self, events, waiter):
        for ev in events:
            if self.cancel.is_set():
                break
            self._play(ev, waiter)

    def _key(self, code, down):
        count = self.held.get(code, 0)
        if down:
            self.held[code] = count + 1
            if count == 0:
                self.player._down([code])
        elif count:
            self.held[code] = count - 1
            if count == 1:
                del self.held[code]
                self.player._up([code])

    def _play(self, ev, waiter=None):
        kind = ev[0]
        if kind == "delay":
            (waiter or self.cancel).wait(ev[1] / 1000)
            return
        if kind in ("key", "button", "consumer"):
            codes, down = _press_codes(ev), ev[-1]
            for code in codes if down else reversed(codes):
                self._key(code, down)
        elif kind == "wheel":
            self.player._write([(EV_REL, REL_WHEEL, ev[1])])
        elif kind == "hwheel":
            self.player._write([(EV_REL, REL_HWHEEL, ev[1])])
        elif kind == "move":
            self.player._write([(EV_REL, REL_X, ev[1]), (EV_REL, REL_Y, ev[2])])
            return
        time.sleep(PACE_S)

    def _release_all(self):
        held, self.held = self.held, {}
        if held:
            try:
                self.player._up(reversed(list(held)))
            except Exception as e:
                self.player.error = str(e)


class _Hold:
    """Keys or mouse buttons held down for as long as their mouse button is. Pressed right in the
    caller's thread, with none of its own: nothing is late, and the shortest tap still counts."""

    mode = "hold"

    def __init__(self, player, key, events):
        self.player, self.key = player, key
        self.codes = [code for ev in events for code in _press_codes(ev)]
        self.on = True

    def is_alive(self):
        return self.on

    def stop(self):
        with self.player._lock:
            if not self.on:
                return
            self.on = False
            if self.player._runs.get(self.key) is self:
                del self.player._runs[self.key]
            try:
                self.player._up(reversed(self.codes))
            except Exception as e:
                self.player.error = str(e)

    def join(self, timeout=None):
        pass


class MacroPlayer:
    """Plays expanded macros through a virtual input device (python-evdev UInput on /dev/uinput)."""

    def __init__(self, backend=None):
        self._backend = backend
        self.state = "ready" if backend is not None else "idle"
        self.error = None
        self._runs = {}
        self._pressed = {}  # evdev code -> how many runs hold it: two buttons can hold the same key
        self._lock = threading.Lock()
        self._write_lock = threading.Lock()

    def prepare(self):
        """Create the virtual device now rather than on the first press, which would come too soon
        for the desktop to have noticed it. False if it can't be: `error` says why."""
        with self._lock:
            return self._device() is not None

    def _device(self):
        if self._backend is None:
            try:
                self._backend = _UInputBackend()
                self.state = "ready"
            except Exception as e:  # no evdev, or /dev/uinput not writable
                self.state = "error"
                self.error = (f"/dev/uinput isn't writable ({e})" if isinstance(e, OSError)
                              else f"can't create the virtual input device ({e})")
                return None
        return self._backend

    def _write(self, events):
        with self._write_lock:
            for type_, code, value in events:
                self._backend.write(type_, code, value)
            self._backend.syn()

    def _down(self, codes):
        with self._write_lock:
            new = []
            for code in codes:
                self._pressed[code] = self._pressed.get(code, 0) + 1
                if self._pressed[code] == 1:
                    new.append(code)
            self._send(new, 1)

    def _up(self, codes):
        with self._write_lock:
            gone = []
            for code in codes:
                left = self._pressed.get(code, 0) - 1
                if left > 0:
                    self._pressed[code] = left
                elif self._pressed.pop(code, None) is not None:
                    gone.append(code)
            self._send(gone, 0)

    def _send(self, codes, value):
        for code in codes:
            self._backend.write(EV_KEY, code, value)
        if codes:
            self._backend.syn()

    def _finished(self, run):
        with self._lock:
            if self._runs.get(run.key) is run:
                del self._runs[run.key]

    def press(self, key, events, mode):
        """The button `key` went down."""
        try:
            with self._lock:
                run = self._runs.get(key)
                if run is not None and run.is_alive():
                    if run.mode in ("toggle", "latch"):
                        run.stop()  # a second press stops it
                    return          # once, sequence: ignore presses while it plays
                if self._device() is None:
                    return
                if mode == "hold":
                    run = self._runs[key] = _Hold(self, key, events)
                    self._down(run.codes)
                    return
                run = _Run(self, key, list(events), mode if mode in MODES else "once")
                self._runs[key] = run
                run.start()
        except Exception as e:
            self.error = str(e)

    def unlatch(self, match):
        """Let go of every latched run whose key matches; True if there was one."""
        with self._lock:
            runs = [r for k, r in self._runs.items() if r.mode == "latch" and r.is_alive() and match(k)]
        for run in runs:
            run.stop()
        return bool(runs)

    def release(self, key):
        """The button `key` went up."""
        self.let_go(lambda k: k == key)

    def let_go(self, match):
        """The buttons whose keys match went up."""
        try:
            with self._lock:
                runs = [r for k, r in self._runs.items() if match(k)]
            for run in runs:
                if run.mode in ("while-held", "hold"):
                    run.stop()
                elif run.mode in ("sequence", "scroll"):
                    run.let_go()
        except Exception as e:
            self.error = str(e)

    def stop_matching(self, match):
        """Cancel every run whose key matches, latched ones too, without waiting for them."""
        with self._lock:
            runs = [r for k, r in self._runs.items() if match(k)]
        for run in runs:
            run.stop()

    def stop(self, key, wait=0.5):
        """Cancel a single running macro by its key."""
        try:
            with self._lock:
                run = self._runs.get(key)
            if run is not None:
                run.stop()
                if wait > 0:
                    run.join(wait)
        except Exception as e:
            self.error = str(e)

    def stop_all(self, wait=1.0):
        try:
            with self._lock:
                runs = list(self._runs.values())
            for run in runs:
                run.stop()
            deadline = time.monotonic() + wait
            for run in runs:
                run.join(max(0.0, deadline - time.monotonic()))
        except Exception as e:
            self.error = str(e)

    def close(self):
        self.stop_all()
        if self._backend is not None:
            try:
                self._backend.close()
            except Exception:
                pass
            self._backend = None
            self.state = "idle"

    def running(self):
        with self._lock:
            return {k for k, r in self._runs.items() if r.is_alive()}
