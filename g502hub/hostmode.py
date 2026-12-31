"""Host mode: the computer controls the mouse, for a profile kept on the computer (computer.py).

In host mode (0x8100 mode 2) the mouse's own profiles don't apply. Its DPI, report rate and lights are
set live, and 0x8110's button mapping says which buttons it still sends by itself. All of it is in the
mouse's RAM: leaving host mode, or unplugging the mouse, brings its own profile back.
"""

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .device import BUTTON_SPY, LED_CONTROL, MODE_HOST, MODE_ONBOARD, ONBOARD_PROFILES, RGB_EFFECTS, RGB_SW_RELEASE
from .hidpp import LONG, SHORT, SIZES, SW_ID, HidppError


class HostModeRefused(Exception):
    """The mouse is there, but didn't take host mode or its button mapping. It's back on its own profile."""


@dataclass(frozen=True)
class HostSetup:
    """How the mouse is set while a computer profile is on."""
    mapping: tuple             # computer.button_mapping()
    dpi: int | None = None
    level: int | None = None   # which of the profile's DPI levels that is, from 1
    interval_ms: float | None = None
    leds: tuple = ()           # ((zone, LedEffect), ...); empty while something live has the lights


def native_mapping(count):
    """Every button sends its own HID button, as after the mouse is plugged in."""
    return tuple(range(1, count + 1))


def busy_buttons(has, wanted):
    """The buttons (a mask) that mustn't be down when the mouse's mapping changes from `has` to `wanted`:
    the ones it sends itself, before or after.

    A mouse that gets another mapping lets go of whatever it's sending, also of a button that's the same in
    both (seen on a G502 X PLUS): a file being dragged drops. And a button that changes hands while it's
    down would be begun by one, the mouse or the app, and ended by the other."""
    return sum(1 << i for i, (now, then) in enumerate(zip(has, wanted)) if now or then)


def enter(dev, setup, before=None, mapped=lambda mapping: None, held=lambda: 0):
    """Take the mouse over and set it up. `before`: the setup it already has, to send only what changed.
    held(): the buttons down right now. While one of the busy_buttons() is, a mouse that's in host mode
    already keeps the mapping it has.
    mapped(mapping) is called as soon as the mouse has its button mapping, and says which: from then on the
    app has to play the buttons it left out, without waiting for the DPI and the lights.

    If it doesn't take the button mapping, its own profile is put back and HostModeRefused raised: a
    mouse whose buttons do both their own thing and the app's is worse than none."""
    with dev.exclusive():
        try:
            _guard(dev)
            if dev.get_mode() != MODE_HOST:
                before = None
                dev.set_mode(MODE_HOST)
                dev.spy_start()
            mapping = before.mapping if before else None
            new = mapping != setup.mapping and not (mapping and held() & busy_buttons(mapping, setup.mapping))
            if new:
                mapping = setup.mapping
                dev.set_button_mapping(mapping)
            mapped(mapping)
            if new and tuple(dev.spy_mapping()[:len(mapping)]) != tuple(mapping):
                raise HostModeRefused("the mouse didn't take the new button settings")
            if setup.interval_ms is not None and (before is None or before.interval_ms != setup.interval_ms):
                dev.set_report_interval(setup.interval_ms)
            if setup.dpi is not None and (before is None or before.dpi != setup.dpi):
                dev.set_dpi(setup.dpi)
            if setup.level is not None and (before is None or before.level != setup.level):
                show_level(dev, setup.level)
        except (HidppError, HostModeRefused) as e:
            if isinstance(e, HidppError) and e.receiver:
                raise  # it fell asleep or went out of range, which ends host mode too
            leave(dev)
            raise HostModeRefused(str(e)) from e
        old = dict(before.leds) if before else {}
        for zone, effect in setup.leds:
            if old.get(zone) != effect:
                try:
                    dev.set_led(zone, effect, persistence=0)
                except (HidppError, ValueError):
                    pass  # an effect this mouse doesn't have: the buttons and DPI matter more


def show_level(dev, level):
    """Show a DPI level on the mouse's DPI lights, if it has any: in host mode it leaves them to us."""
    try:
        dev.show_dpi_level(level)
    except HidppError as e:
        if e.receiver:
            raise
        # else it can't: the DPI itself matters more


def leave(dev):
    """Give the mouse back to its own profiles. Does nothing if it already has them."""
    with dev.exclusive():
        if dev.get_mode() == MODE_HOST:
            for undo in (dev.release_dpi_lights, lambda: dev.set_button_mapping(())):
                try:
                    undo()
                except HidppError:
                    pass  # the mapping only counts in host mode, which ends now
            dev.set_mode(MODE_ONBOARD)
        elif dev.dpi_lights_ours:  # something else ended host mode, which doesn't give these back
            try:
                dev.release_dpi_lights()
            except HidppError:
                pass
    if dev.guard is not None:
        dev.guard.dismiss()
        dev.guard = None


# ---------------------------------------------------------------- if the app dies

def _guard(dev):
    if dev.guard is not None and not dev.guard.alive:
        dev.guard = None
    if dev.guard is None and getattr(dev, "path", None):
        try:
            dev.guard = Guard(dev.path, restore_reports(dev))
        except OSError:
            pass  # it's only a safety net


def restore_reports(dev):
    """The HID++ reports that put the mouse back on its own profiles, whatever state it's in."""
    def report(feature, function, params):
        index = dev.hidpp.feature_index(feature)
        kind = SHORT if len(params) <= 3 else LONG
        return (bytes([kind, dev.hidpp.index, index, function << 4 | SW_ID]) + bytes(params)).ljust(SIZES[kind], b"\0")
    out = [report(BUTTON_SPY, 4, bytes(native_mapping(dev.spy_button_count())).ljust(16, b"\0")),
           report(ONBOARD_PROFILES, 1, [MODE_ONBOARD])]
    if dev.hidpp.feature_index(LED_CONTROL):
        out.insert(0, report(LED_CONTROL, 3, [0]))
    if dev.hidpp.feature_index(RGB_EFFECTS):
        out.insert(0, report(RGB_EFFECTS, 5, RGB_SW_RELEASE))
    return out


class Guard:
    """A small process that puts the mouse back if this one dies (hostguard.py)."""

    def __init__(self, path, reports):
        fd = os.open(path, os.O_WRONLY | os.O_NONBLOCK)
        try:
            self._process = subprocess.Popen(
                [sys.executable, "-I", "-S", str(Path(__file__).with_name("hostguard.py")), str(fd),
                 *(r.hex() for r in reports)],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                pass_fds=(fd,), start_new_session=True, cwd="/")
        finally:
            os.close(fd)

    @property
    def alive(self):
        return self._process.poll() is None

    def give_up(self):
        """The mouse stopped answering: have it put back, in case it's still there. Waits for that,
        so it can't come between the next connection's requests."""
        try:
            self._process.stdin.close()
        except OSError:
            pass
        self._gone()

    def dismiss(self):
        """All is well: let it go without touching the mouse."""
        try:
            self._process.stdin.write(b".")
            self._process.stdin.close()
        except OSError:
            pass
        self._gone()

    def _gone(self):
        try:
            self._process.wait(1.0)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()
