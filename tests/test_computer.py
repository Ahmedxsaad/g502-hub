"""Profiles kept on the computer (#24): their files, host mode, and the app playing the buttons."""

import json
import os
import signal
import subprocess
import sys
import time
from collections import deque
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from g502hub import computer, device, hostmode, macros, onboard, settings, sharing
from g502hub.device import BUTTON_SPY, LED_CONTROL, MODE_HOST, MODE_ONBOARD, ONBOARD_PROFILES
from g502hub.hidpp import Event, HidppError
from g502hub.onboard import (SPECIAL_CODES, Consumer, Disabled, Key, LedEffect, Macro, MouseButton, Special,
                             Unassigned)
from test_device import MemoryG502

HERO = json.loads((Path(__file__).parent / "fixtures/onboard-c08b.json").read_text())
LEFT, RIGHT, MIDDLE, G4, G5 = 0, 1, 2, 3, 4
A, B, W = 0x04, 0x05, 0x1A


def special(name, arg=0):
    return Special(SPECIAL_CODES[name], arg=arg)


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    """Never the real settings, profiles or backups."""
    monkeypatch.setattr(settings, "PATH", tmp_path / "g502-hub" / "settings.json")
    monkeypatch.setattr("g502hub.backup.save", lambda *a, **k: tmp_path / "backup.json")
    return tmp_path / "g502-hub"


def a_profile(name="Mine", buttons=None, gshift=None):
    """Plain clicks, everything else as given ({button: binding}), the G-Shift layer not set."""
    p = onboard.Profile.decode(bytes.fromhex(HERO["sectors"]["0x0001"]))
    p.name = name
    p.dpi[:] = [800, 1600, 3200, 0, 0]
    p.default_dpi_index, p.shift_dpi_index = 1, 0
    p.buttons[:] = [MouseButton(1), MouseButton(2), MouseButton(4)] + [Disabled()] * 13
    p.gshift[:] = [Unassigned()] * 16
    for layer, changes in ((p.buttons, buttons), (p.gshift, gshift)):
        for i, b in (changes or {}).items():
            layer[i] = b
    return onboard.Profile.decode(p.encode())


# ------------------------------------------------------------ the files

def test_a_profile_survives_the_disk(home):
    store = computer.Store()
    item = store.add(a_profile("Elden Ring", {G4: Key(1, A)}), "046d:c08b")
    path = home / "profiles" / f"{item.id}.g502profile"
    assert computer.ID.fullmatch(item.id) and not item.id.isdigit() and path.exists()
    item.profile.name = "Elden Ring 2"
    store.save(item.id)
    again = computer.Store().for_mouse("046d:c08b")
    assert [i.id for i in again] == [item.id]
    assert again[0].profile.name == "Elden Ring 2" and again[0].profile.buttons[G4] == Key(1, A)
    assert again[0].profile.encode() == item.profile.encode()
    # It's an ordinary shared profile, so it can be sent to someone as it is
    assert sharing.load(path.read_text(), "046d:c08b")[0].name == "Elden Ring 2"
    removed = store.remove(item.id)
    assert not path.exists() and store.get(item.id) is None
    store.add(removed.profile, removed.device, removed.id)  # undo
    assert path.exists() and store.get(item.id).profile.name == "Elden Ring 2"
    assert not list(path.parent.glob("*.tmp"))


def test_each_mouse_has_its_own_sorted_by_name():
    store = computer.Store()
    for name in ("zelda", "Apex", "minecraft"):
        store.add(a_profile(name), "046d:c08b")
    other = store.add(a_profile("Other mouse"), "046d:c332")
    assert [i.profile.name for i in store.for_mouse("046d:c08b")] == ["Apex", "minecraft", "zelda"]
    assert store.for_mouse("046d:c332") == [other]
    assert store.for_mouse("046d:c08b", 256) == []  # another memory layout


@pytest.mark.parametrize("junk", [
    b"", b"{", b"[]", b"null", b"\xff\xfe\x00", b"[" * 60000, b"{}" + b" " * 70000,
    b'{"format": "g502-hub-profile", "version": "x", "device": "046d:c08b", "sector": "' + b"00" * 255 + b'"}',
    b'{"format": "g502-hub-profile", "version": 1, "device": "046d:c08b", "sector": "' + b"00" * 255 + b'"}',
    b'{"format": "g502-hub-profile", "version": 1, "device": ["046d:c08b"], "sector": "00"}'])
def test_damaged_files_are_skipped_and_left_alone(home, junk):
    good = computer.Store().add(a_profile(), "046d:c08b")
    bad = home / "profiles" / "cbadbad0.g502profile"
    bad.write_bytes(junk)
    (home / "profiles" / "notes.g502profile").write_text("not ours")
    assert list(computer.Store().items) == [good.id]
    assert bad.read_bytes() == junk


@pytest.mark.parametrize("key", ["../../evil", "c123456", "c12345678", "1", "", "C1234567", "c123456/", "c1234567\n"])
def test_only_real_ids_reach_the_disk(key):
    with pytest.raises(ValueError):
        computer._path(key)


def test_a_full_disk_keeps_the_old_file(home, monkeypatch):
    store = computer.Store()
    item = store.add(a_profile("Before"), "046d:c08b")

    def full(fd):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(computer.os, "fsync", full)
    item.profile.name = "After"
    with pytest.raises(OSError):
        store.save(item.id)
    assert computer.Store().get(item.id).profile.name == "Before"


def test_macros_in_the_mouse_dont_come_along():
    item = computer.Store().add(a_profile(buttons={G4: Macro(7, 0)}), "046d:c08b")
    assert item.profile.buttons[G4] == Disabled()


# ------------------------------------------------------------ what the mouse keeps doing itself

def test_plain_buttons_stay_with_the_mouse():
    p = a_profile(buttons={G4: MouseButton(8), G5: MouseButton(4), 5: Key(0, A), 6: Disabled(), 7: MouseButton(3)})
    # G4 sends "back", G5 is another middle click; a key, nothing and two buttons at once are the app's
    assert computer.button_mapping(p, 11) == (1, 2, 3, 4, 3, 0, 0, 0, 0, 0, 0)


def test_clicking_never_depends_on_the_app():
    p = a_profile(buttons={G5: special("gshift"), G4: MouseButton(8)},
                  gshift={LEFT: Key(0, A), RIGHT: MouseButton(4), MIDDLE: Key(0, B), G4: Unassigned()})
    assert computer.button_mapping(p, 6) == (1, 2, 0, 4, 0, 0)
    assert computer.button_mapping(p, 6, shifted=True) == (0, 3, 0, 4, 0, 0)
    plan = computer.make_plan("c1", p, 6)
    assert plan.gshift == 1 << G5 and (plan.wanted(0), plan.wanted(1 << G5)) == (plan.base, plan.shifted)


def test_the_gshift_layer_only_counts_with_a_gshift_button():
    p = a_profile(gshift={LEFT: Key(0, A), MIDDLE: Key(0, B)})
    assert computer.button_mapping(p, 3) == computer.button_mapping(p, 3, shifted=True) == (1, 2, 3)


def test_what_the_app_does_for_each_binding():
    def hold(event):
        return ("play", (event,), "hold")
    assert computer.action(MouseButton(0x20)) == hold(("button", 0x20, True))
    assert computer.action(Key(3, A)) == hold(("key", 3, A, True))
    assert computer.action(Key(2, 0)) == hold(("key", 2, 0, True))
    assert computer.action(Consumer(0xE9)) == hold(("consumer", 0xE9, True))
    assert computer.action(special("scroll-up")) == ("play", (("wheel", 1),), "scroll")
    assert computer.action(special("tilt-left")) == ("play", (("hwheel", -1),), "scroll")
    assert computer.action(special("dpi-shift")) == ("dpi", "shift")
    assert computer.action(special("profile-cycle")) == ("profile", None)
    assert computer.action(special("profile-select", 3)) == ("profile", 3)
    assert computer.action(Consumer(0x1234)) == computer.action(Key(0, 0xA5)) == ("unknown",)
    for nothing in (Disabled(), Unassigned(), Key(0, 0), MouseButton(0), special("gshift"), special("battery")):
        assert computer.action(nothing) is None


def test_a_button_not_set_for_gshift_does_its_usual_thing():
    p = a_profile(buttons={G4: Key(0, A), G5: special("gshift"), 5: Disabled()}, gshift={6: Key(0, B)})
    plan = computer.make_plan("c1", p, 11, lambda layer, button: ("macro", "m1") if (layer, button) == (0, 5) else None)
    assert plan.layers[1][G4] == plan.layers[0][G4] == ("play", (("key", 0, A, True),), "hold")
    assert plan.layers[0][5] == plan.layers[1][5] == ("macro", "m1")
    assert plan.layers[0][6] is None and plan.layers[1][6][0] == "play"


# ------------------------------------------------------------ host mode on a simulated mouse

class HostG502(MemoryG502):
    """A HERO that knows host mode, as measured on a real one (docs/protocol.md §7)."""
    BUTTONS = 11

    def __init__(self, path=None):
        super().__init__({"current_profile": 1, **HERO})
        self.path, self.guard = path, None
        self.mode, self.mapping = MODE_ONBOARD, list(range(1, self.BUTTONS + 1))
        self.spying, self.dpi, self.rate, self.leds, self.log = False, None, 1, {}, []
        self.sent = []    # HID buttons the mouse itself sent in host mode
        self.spy_fd = None
        self.fail = {}    # method name -> exception to raise
        self.gone = False
        self.unread = []  # button masks the mouse reported since the last mapping change
        self.dpi_lights = None  # the level the app has them show; None: the mouse's own business
        self.hidpp = SimpleNamespace(
            events=deque(), index=0xFF, feature_index=lambda f: {LED_CONTROL: 5, BUTTON_SPY: 9, ONBOARD_PROFILES: 12}.get(f), close=lambda: None)

    def _do(self, name, *args):
        if self.gone:
            raise OSError(19, "No such device")
        if name in self.fail:
            raise self.fail[name]
        self.log.append((name, *args))

    def firmware(self):
        return []

    def name(self):
        return "G502 HERO"

    def dpi_ranges(self, sensor=0):
        return [(100, 25600, 50)]

    def report_intervals(self):
        return [1, 2, 4, 8]

    def led_zones(self):
        effects = {0x00: 0, 0x01: 1, 0x03: 2, 0x0A: 3}
        return [device.LedZone(0, 1, effects), device.LedZone(1, 2, effects)]

    def get_mode(self):
        if self.gone:
            raise OSError(19, "No such device")
        return self.mode

    def set_mode(self, mode):
        self._do("mode", mode)
        self.mode = mode

    def get_current_profile(self):
        if self.gone:
            raise OSError(19, "No such device")
        return self.current if self.mode == MODE_ONBOARD else 0

    def set_current_profile(self, sector):
        if self.mode != MODE_ONBOARD:
            raise HidppError(0x02, 12, 3)
        super().set_current_profile(sector)

    def _write_once(self, sector, data, sealed):
        assert self.mode == MODE_ONBOARD, "the memory was written in host mode"
        super()._write_once(sector, data, sealed)

    def read_sector(self, sector):
        assert self.mode == MODE_ONBOARD, "the memory was read in host mode"
        return super().read_sector(sector)

    def spy_button_count(self):
        return self.BUTTONS

    def spy_start(self):
        self._do("spy_start")
        self.spying = True

    def spy_stop(self):
        self.spying = False

    def spy_mapping(self):
        return list(self.mapping)

    def _light_control(self, function, params):
        """0x1300 as the real one answers (2026-12-30): light 0 is the DPI's, light 1 the profile's."""
        if function == 0:
            return bytes([2])
        if function == 1:
            return bytes([[0, 2, 3, 0, 3, 7], [1, 3, 3, 0, 3, 0]][params[0]])
        if function == 3:
            self._do("lights", "app" if params[0] else "mouse")
            self.dpi_lights = 0 if params[0] else None
            return bytes(params)
        light, mode, level = params[0], params[1] << 8 | params[2], params[3] << 8 | params[4]
        if function != 5 or mode != 2 or not 1 <= level <= 5:
            raise HidppError(0x02, 5, function)
        assert light == 0 and self.dpi_lights is not None and len(params) == 16
        self._do("level", level)
        self.dpi_lights = level
        return bytes(params)

    def _call(self, feature, function, params=b"", **kw):
        if feature == LED_CONTROL:
            return self._light_control(function, params)
        assert (feature, function) == (BUTTON_SPY, 4)
        self.on_mapping("before")
        self._do("mapping", tuple(params[:self.BUTTONS]))
        self.hidpp.events.extend(Event(9, 0, mask.to_bytes(2, "big")) for mask in self.unread)
        self.unread.clear()
        self.mapping = list(params[:self.BUTTONS])
        self.on_mapping("after")

    def on_mapping(self, when):
        """For tests: just before the mouse takes a mapping, and before its answer arrives."""

    def set_dpi(self, dpi, sensor=0, dpi_y=None):
        self._do("dpi", dpi)
        self.dpi = dpi

    def set_report_interval(self, ms):
        self._do("rate", ms)
        self.rate = ms

    def set_led(self, zone, effect, persistence=0):
        assert persistence == 0
        self._do("led", zone)
        self.leds[zone] = effect


SETUP = hostmode.HostSetup((1, 2, 3) + (0,) * 8, dpi=1600, interval_ms=2, leds=((0, LedEffect.fixed((9, 9, 9))),))


def test_enter_sets_everything_up_and_leave_undoes_it():
    dev = HostG502()
    hostmode.enter(dev, SETUP)
    assert (dev.mode, tuple(dev.mapping), dev.dpi, dev.rate, dev.spying) == (MODE_HOST, SETUP.mapping, 1600, 2, True)
    assert dev.leds == {0: LedEffect.fixed((9, 9, 9))}
    dev.log.clear()
    hostmode.enter(dev, SETUP, before=SETUP)
    assert dev.log == []  # nothing changed: nothing sent
    hostmode.enter(dev, hostmode.HostSetup(SETUP.mapping, dpi=800, interval_ms=2, leds=SETUP.leds), before=SETUP)
    assert dev.log == [("dpi", 800)]
    hostmode.leave(dev)
    assert dev.mode == MODE_ONBOARD and dev.mapping == list(range(1, 12))
    dev.log.clear()
    hostmode.leave(dev)
    assert dev.log == []


def test_the_dpi_lights_show_the_level():
    dev = HostG502()
    setup = replace(SETUP, level=2)
    hostmode.enter(dev, setup)
    assert dev.dpi_lights == 2
    dev.log.clear()
    hostmode.enter(dev, setup, before=setup)
    assert dev.log == []
    hostmode.enter(dev, replace(setup, level=3), before=setup)
    assert dev.dpi_lights == 3 and "dpi" not in [e[0] for e in dev.log]
    hostmode.leave(dev)
    assert dev.dpi_lights is None and dev.mode == MODE_ONBOARD and not dev.dpi_lights_ours


def test_the_dpi_lights_go_back_when_another_program_ends_host_mode():
    dev = HostG502()
    hostmode.enter(dev, replace(SETUP, level=2))
    dev.mode = MODE_ONBOARD
    hostmode.leave(dev)
    assert dev.dpi_lights is None
    dev.log.clear()
    hostmode.leave(dev)
    assert dev.log == []


@pytest.mark.parametrize("failure", ["lights", "level"])
def test_dpi_lights_that_refuse_dont_matter(failure):
    dev = HostG502()
    dev.fail[failure] = HidppError(0x02, 5, 5)
    hostmode.enter(dev, replace(SETUP, level=2))
    assert dev.mode == MODE_HOST and dev.dpi == 1600 and dev.leds
    hostmode.leave(dev)
    assert dev.mode == MODE_ONBOARD and dev.mapping == list(range(1, 12))


@pytest.mark.parametrize("infos", [
    [],                       # none at all
    [[0, 3, 3, 0, 3, 0]],     # only the profile's
    [[0, 2, 3, 0, 1, 0]],     # a DPI light that can't be turned on
    None])                    # a mouse without this feature
def test_a_mouse_without_dpi_lights_is_asked_once(infos):
    dev, asked = HostG502(), []

    def answer(function, params):
        asked.append(function)
        assert function in (0, 1, 3) and (function != 3 or params[0] == 0), "nothing may be lit"
        return bytes([len(infos)] if function == 0 else infos[params[0]] if function == 1 else params)
    dev._light_control = answer
    if infos is None:
        dev.hidpp.feature_index = lambda f: {BUTTON_SPY: 9, ONBOARD_PROFILES: 12}.get(f)
    for level in (1, 2, 3):
        hostmode.enter(dev, replace(SETUP, level=level))
    assert asked.count(0) == (infos is not None)
    hostmode.leave(dev)
    assert dev.mode == MODE_ONBOARD


def test_after_another_program_everything_is_sent_again():
    dev = HostG502()
    hostmode.enter(dev, SETUP)
    dev.mode, dev.mapping = MODE_ONBOARD, list(range(1, 12))
    hostmode.enter(dev, SETUP, before=SETUP)
    assert dev.mode == MODE_HOST and tuple(dev.mapping) == SETUP.mapping


def test_a_mapping_left_behind_is_never_trusted():
    """The mouse ignores it on its own profiles, so it may be anything by the time host mode comes on."""
    dev = HostG502()
    dev.mapping = [0] * dev.BUTTONS
    setup = hostmode.HostSetup(mapping=(1, 2, 3, 0, 5))
    hostmode.enter(dev, setup, before=setup)
    assert dev.mode == MODE_HOST and dev.mapping == [1, 2, 3, 0, 5, 6, 7, 8, 9, 10, 11]


def test_a_new_mapping_waits_for_what_the_mouse_is_sending():
    has, wanted = (1, 2, 3, 0, 4, 0), (1, 2, 3, 0, 0, 5)
    for down, sent in ((0, True), (1 << LEFT, False), (1 << G4, True), (1 << G5, False), (1 << 5, False)):
        dev, told = HostG502(), []
        hostmode.enter(dev, replace(SETUP, mapping=has))
        dev.log.clear()
        hostmode.enter(dev, replace(SETUP, mapping=wanted, dpi=800), replace(SETUP, mapping=has), told.append, lambda: down)
        assert told == [wanted if sent else has], down
        assert [name for name, *_ in dev.log] == ["mapping", "dpi"][not sent:]  # nothing else waits


@pytest.mark.parametrize("failure", ["mapping", "dpi", "rate"])
def test_a_mouse_that_refuses_is_put_back(failure):
    dev = HostG502()
    dev.fail[failure] = HidppError(0x02, 9, 4)
    with pytest.raises(hostmode.HostModeRefused):
        hostmode.enter(dev, SETUP)
    assert dev.mode == MODE_ONBOARD


def test_a_mapping_that_didnt_stick_is_refused():
    dev = HostG502()
    dev._call = lambda *a, **k: None
    with pytest.raises(hostmode.HostModeRefused):
        hostmode.enter(dev, SETUP)
    assert dev.mode == MODE_ONBOARD


def test_a_missing_light_effect_doesnt_matter():
    dev = HostG502()
    dev.fail["led"] = ValueError("no such effect")
    hostmode.enter(dev, SETUP)
    assert dev.mode == MODE_HOST and dev.dpi == 1600


def test_buttons_a_profile_doesnt_know_keep_working():
    dev = HostG502()
    dev.set_button_mapping((1, 0))
    assert dev.mapping == [1, 0, 3, 4, 5, 6, 7, 8, 9, 10, 11]
    with pytest.raises(ValueError):
        dev.set_button_mapping((17,))
    with pytest.raises(ValueError):
        dev.set_button_mapping((0,) * 12)


# ------------------------------------------------------------ the crash guard (a plain file is the mouse)

MAPPING_BACK = bytes([0x11, 0xFF, 9]) + bytes([4 << 4 | hostmode.SW_ID]) + bytes(range(1, 12)) + bytes(5)
DPI_LIGHTS_BACK = bytes([0x10, 0xFF, 5, 3 << 4 | hostmode.SW_ID, 0, 0, 0])
MODE_BACK = bytes([0x10, 0xFF, 12, 1 << 4 | hostmode.SW_ID, MODE_ONBOARD, 0, 0])


def test_the_guards_reports():
    dev = HostG502()
    assert hostmode.restore_reports(dev) == [DPI_LIGHTS_BACK, MAPPING_BACK, MODE_BACK]
    find = dev.hidpp.feature_index
    dev.hidpp.feature_index = lambda f: 15 if f == device.RGB_EFFECTS else find(f)
    lights = bytes([0x10, 0xFF, 15, 5 << 4 | hostmode.SW_ID]) + device.RGB_SW_RELEASE
    assert hostmode.restore_reports(dev) == [lights, DPI_LIGHTS_BACK, MAPPING_BACK, MODE_BACK]
    dev.hidpp.feature_index = lambda f: None if f == LED_CONTROL else find(f)
    assert hostmode.restore_reports(dev) == [MAPPING_BACK, MODE_BACK]


def test_the_guard_leaves_quietly(tmp_path):
    node = tmp_path / "hidraw"
    node.touch()
    dev = HostG502(str(node))
    hostmode.enter(dev, SETUP)
    guard = dev.guard
    assert guard.alive
    hostmode.enter(dev, SETUP, before=SETUP)
    assert dev.guard is guard  # one is enough
    hostmode.leave(dev)
    assert not guard.alive and dev.guard is None
    assert node.read_bytes() == b""


def test_the_guard_puts_the_mouse_back_when_the_app_lost_it(tmp_path):
    node = tmp_path / "hidraw"
    node.touch()
    dev = HostG502(str(node))
    hostmode.enter(dev, SETUP)
    dev._lock_fd = None
    dev.close()  # the device thread drops it after an error
    assert dev.guard is None and node.read_bytes() == (DPI_LIGHTS_BACK + MAPPING_BACK + MODE_BACK) * 2


@pytest.mark.parametrize("how", ["SIGKILL", "SIGTERM"])
def test_the_guard_survives_a_crash_of_the_app(tmp_path, how):
    """The app is killed, and the signal reaches the guard too when a whole session ends."""
    node = tmp_path / "hidraw"
    node.touch()
    app = subprocess.Popen([sys.executable, "-c", f"""
import sys, time
sys.path[:0] = {[str(Path(__file__).parent.parent)]!r}
from g502hub.hostmode import Guard
g = Guard({str(node)!r}, [b"abc", b"defg"])
print(g._process.pid, flush=True)
time.sleep(60)
"""], stdout=subprocess.PIPE, text=True)
    pid = int(app.stdout.readline())
    deadline = time.monotonic() + 5  # until it's past Python's start and ignores the signals
    while "hostguard" not in Path(f"/proc/{pid}/cmdline").read_text() and time.monotonic() < deadline:
        time.sleep(0.01)
    time.sleep(0.2)
    if how == "SIGTERM":
        os.kill(pid, signal.SIGTERM)
    app.kill()
    app.wait()
    while node.read_bytes() != b"abcdefg" * 2 and time.monotonic() < deadline:
        time.sleep(0.01)
    assert node.read_bytes() == b"abcdefg" * 2


def test_no_guard_is_not_the_end(tmp_path):
    dev = HostG502(str(tmp_path / "gone"))
    hostmode.enter(dev, SETUP)
    assert dev.mode == MODE_HOST and dev.guard is None


# ------------------------------------------------------------ the whole thing, on a simulated mouse

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication  # noqa: E402

from g502hub.effects import macroplayer, spy  # noqa: E402
from g502hub.gui import macro_engine, state as state_module  # noqa: E402

EV = macroplayer
KEY_A, KEY_B, KEY_W, CTRL = 30, 48, 17, 29


class Uinput:
    def __init__(self):
        self.log, self.closed = [], False

    def write(self, type_, code, value):
        assert not self.closed
        self.log.append((type_, code, value))

    def syn(self):
        pass

    def close(self):
        self.closed = True

    @property
    def keys(self):
        return [(code, value) for type_, code, value in self.log if type_ == EV.EV_KEY]

    @property
    def held(self):
        down = {}
        for code, value in self.keys:
            down[code] = value
        return {code for code, value in down.items() if value}


class Rig:
    """The app's state and macro engine on a simulated mouse, with real threads."""

    def __init__(self, app, monkeypatch, dev):
        self.app, self.dev, self.mask = app, dev, 0
        self.uinput, self.messages = Uinput(), []
        self.pipes = []
        monkeypatch.setattr(state_module, "G502", self._open)
        monkeypatch.setattr(macroplayer, "_UInputBackend", lambda: self.uinput)
        real = spy.ButtonSpy

        def pipe_spy(path, index, device_index, **kw):
            r, w = os.pipe()
            self.pipes.append((r, w))
            return real(path, index, device_index, fd=r, **kw)
        monkeypatch.setattr(spy, "ButtonSpy", pipe_spy)
        self.start()

    def _open(self):
        if self.dev.gone:
            raise device.DeviceNotFound("no mouse")
        return self.dev

    def start(self):
        self.state = state_module.MouseState()
        self.state.status.connect(lambda kind, text: self.messages.append((kind, text)))
        self.engine = macro_engine.MacroEngine(self.state, SimpleNamespace(typing=lambda c: None))
        self.state.load()
        self.settle()

    def settle(self, also=lambda: True, timeout=3.0):
        deadline = time.monotonic() + timeout
        while True:
            self.app.processEvents()
            if not self.state.bridge.pending and also():
                self.app.processEvents()
                if not self.state.bridge.pending:
                    return
            assert time.monotonic() < deadline, "it never settled"
            time.sleep(0.001)

    def add(self, *args, **kw):
        return self.state.add_computer_profile(a_profile(*args, **kw))

    def turn_on(self, key):
        self.state.activate(key)
        self.settle()

    def button(self, button, down):
        """The mouse's side of a button: it sends what it's mapped to, and tells the spy."""
        self.mask = self.mask | 1 << button if down else self.mask & ~(1 << button)
        if self.dev.mode == MODE_HOST and self.dev.mapping[button]:
            self.dev.sent.append((self.dev.mapping[button], down))
        if self.dev.spying:
            os.write(self.pipes[-1][1], bytes([0x10, 0xFF, 9, 0]) + self.mask.to_bytes(2, "big") + b"\0")
            self.settle(lambda: self.engine.spy is None or self.engine.spy.mask == self.mask)
            time.sleep(0.005)
            self.settle()

    def raw(self, mask):
        """Buttons change on the mouse, whatever the app is busy with."""
        old, self.mask = self.mask, mask
        for b in range(self.dev.BUTTONS):
            if (old ^ mask) >> b & 1 and self.dev.mode == MODE_HOST and self.dev.mapping[b]:
                self.dev.sent.append((self.dev.mapping[b], bool(mask >> b & 1)))
        self.dev.unread.append(mask)
        os.write(self.pipes[-1][1], bytes([0x10, 0xFF, 9, 0]) + mask.to_bytes(2, "big") + b"\0")

    def pump(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.001)

    def tap(self, button):
        self.button(button, True)
        self.button(button, False)

    def stop(self):
        self.engine.shutdown()
        self.state.shutdown()
        for pipe in self.pipes:
            for fd in pipe:
                os.close(fd)
        self.pipes = []


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def rig(app, monkeypatch):
    r = Rig(app, monkeypatch, HostG502())
    yield r
    r.stop()


def test_turning_one_on_and_going_back(rig):
    s, dev = rig.state, rig.dev
    before, writes = dict(dev.sectors), list(dev.writes)
    slot = s.active_slot
    key = rig.add("Elden Ring", {G4: Key(1, A)})
    rig.turn_on(key)
    assert (s.active_key, s.computer_id, s.active_slot, s.dpi_index) == (key, key, None, 1)
    assert dev.mode == MODE_HOST and dev.dpi == 1600 and dev.spying and s.profile().name == "Elden Ring"
    rig.button(G4, True)
    assert rig.uinput.keys == [(CTRL, 1), (KEY_A, 1)]
    rig.button(G4, False)
    assert rig.uinput.keys[2:] == [(KEY_A, 0), (CTRL, 0)]
    rig.tap(LEFT)
    assert dev.sent == [(1, True), (1, False)] and len(rig.uinput.keys) == 4  # the click is the mouse's own
    s.activate(slot)
    rig.settle()
    assert (s.active_key, s.computer_id, s.active_slot) == (slot, None, slot)
    assert dev.mode == MODE_ONBOARD and s.playing is None and dev.mapping == list(range(1, 12))
    assert not dev.spying and rig.engine.spy is None  # nothing else needs the buttons
    assert dev.sectors == before and dev.writes == writes  # the memory never changed


def test_the_shortest_tap_and_the_longest_hold_both_count(rig):
    rig.turn_on(rig.add(buttons={G4: Key(0, A), G5: MouseButton(3)}))
    w = rig.pipes[-1][1]

    def frame(mask):
        return bytes([0x10, 0xFF, 9, 0]) + mask.to_bytes(2, "big") + b"\0"
    os.write(w, (frame(1 << G4) + frame(0)) * 4)  # all in one read
    rig.settle(lambda: len(rig.uinput.keys) == 8)
    assert rig.uinput.keys == [(KEY_A, 1), (KEY_A, 0)] * 4
    rig.uinput.log.clear()
    rig.button(G5, True)
    time.sleep(0.05)
    assert rig.uinput.keys == [(0x110, 1), (0x111, 1)]  # held, not repeated
    rig.button(G5, False)
    assert rig.uinput.held == set()


def test_two_buttons_can_hold_the_same_key(rig):
    rig.turn_on(rig.add(buttons={G4: Key(1, A), G5: Key(1, B)}))
    rig.button(G4, True)
    rig.button(G5, True)
    rig.button(G4, False)
    assert rig.uinput.held == {CTRL, KEY_B}  # Ctrl stays for the other one
    rig.button(G5, False)
    assert rig.uinput.held == set()


def test_scrolling_repeats_while_held(rig, monkeypatch):
    monkeypatch.setattr(macroplayer, "SCROLL_FIRST_S", 0.05)
    monkeypatch.setattr(macroplayer, "SCROLL_AGAIN_S", 0.01)
    rig.turn_on(rig.add(buttons={G4: special("scroll-down")}))
    rig.tap(G4)
    rig.settle(lambda: not rig.engine.player.running())
    assert rig.uinput.log == [(EV.EV_REL, EV.REL_WHEEL, -1)]
    rig.button(G4, True)
    rig.settle(lambda: len(rig.uinput.log) >= 4)
    rig.button(G4, False)
    rig.settle(lambda: not rig.engine.player.running())
    count = len(rig.uinput.log)
    time.sleep(0.05)
    assert len(rig.uinput.log) == count


def test_dpi_buttons(rig):
    s, dev = rig.state, rig.dev
    rig.turn_on(rig.add(buttons={G4: special("dpi-up"), G5: special("dpi-shift"), 5: special("dpi-cycle"),
                                 6: special("dpi-down"), 7: special("dpi-default")}))
    changed = []
    s.activeChanged.connect(lambda: changed.append(s.dpi_index))
    rig.tap(G4)
    rig.tap(G4)  # already the highest
    assert (dev.dpi, s.dpi_index, changed) == (3200, 2, [2])
    rig.button(G5, True)
    assert (dev.dpi, s.sniping) == (800, True)
    rig.tap(G4)
    assert dev.dpi == 800  # the sniper level holds
    rig.button(G5, False)
    assert (dev.dpi, s.sniping) == (3200, False)
    rig.tap(5)
    assert dev.dpi == 800
    rig.tap(6)
    assert dev.dpi == 800
    rig.tap(7)
    assert dev.dpi == 1600


def test_the_dpi_lights_follow_every_change(rig):
    s, dev = rig.state, rig.dev
    slot = s.active_slot
    key = rig.add(buttons={G4: special("dpi-up"), G5: special("dpi-shift"), 5: special("dpi-cycle")})
    rig.turn_on(key)
    assert dev.dpi_lights == 2  # the default level
    rig.tap(G4)
    assert dev.dpi_lights == 3
    rig.button(G5, True)
    assert dev.dpi_lights == 1
    rig.button(G5, False)
    assert dev.dpi_lights == 3
    rig.tap(5)
    assert dev.dpi_lights == 1
    s.edit(lambda p: p.dpi.__setitem__(0, 0), dpi_index=1)  # the first level is taken away
    s.flush()
    rig.settle()
    assert (dev.dpi, dev.dpi_lights) == (1600, 1)  # counted among those there are
    s.edit(lambda p: setattr(p, "name", "Slot"), slot=slot)  # its own memory: it leaves host mode for that
    s.flush()
    rig.settle()
    assert dev.mode == MODE_HOST and dev.dpi_lights == 1
    rig.turn_on(slot)
    assert dev.mode == MODE_ONBOARD and dev.dpi_lights is None
    rig.turn_on(key)
    s.leave_computer()
    rig.settle()
    assert dev.mode == MODE_ONBOARD and dev.dpi_lights is None


def test_gshift_hands_a_click_over_and_back(rig):
    dev = rig.dev
    rig.turn_on(rig.add(buttons={G5: special("gshift"), G4: Key(0, A)}, gshift={LEFT: Key(0, W), G4: Key(0, B)}))
    assert dev.mapping[LEFT] == 1
    rig.button(G5, True)
    assert dev.mapping[LEFT] == 0
    rig.tap(LEFT)
    rig.tap(G4)
    assert rig.uinput.keys == [(KEY_W, 1), (KEY_W, 0), (KEY_B, 1), (KEY_B, 0)] and dev.sent == []
    rig.button(LEFT, True)
    rig.button(G5, False)
    assert dev.mapping[LEFT] == 0  # not in the middle of a click
    assert rig.uinput.held == {KEY_W}
    rig.button(LEFT, False)
    assert dev.mapping[LEFT] == 1 and rig.uinput.held == set()
    rig.uinput.log.clear()
    rig.tap(LEFT)
    rig.tap(G4)
    assert dev.sent == [(1, True), (1, False)] and rig.uinput.keys == [(KEY_A, 1), (KEY_A, 0)]


def test_a_click_already_down_stays_the_mouses(rig):
    dev = rig.dev
    rig.turn_on(rig.add(buttons={G5: special("gshift")}, gshift={LEFT: Key(0, W)}))
    rig.button(LEFT, True)
    rig.button(G5, True)
    assert dev.mapping[LEFT] == 1
    rig.button(LEFT, False)
    assert dev.sent == [(1, True), (1, False)] and rig.uinput.keys == []
    assert dev.mapping[LEFT] == 0  # G-Shift is still held: the next one is the app's


def test_a_quick_gshift_tap_never_leaves_the_click_handed_over(rig):
    rig.turn_on(rig.add(buttons={G5: special("gshift")}, gshift={LEFT: Key(0, W)}))

    def frame(mask):
        return bytes([0x10, 0xFF, 9, 0]) + mask.to_bytes(2, "big") + b"\0"
    os.write(rig.pipes[-1][1], frame(1 << G5) + frame(0))
    time.sleep(0.05)
    rig.settle()
    assert rig.dev.mapping[LEFT] == 1 and rig.state.playing[1][LEFT] == 1


def test_macros_and_toggles(rig):
    engine = rig.engine
    engine.save(macros.Macro("Loot", [macros.Step("key", {"combo": "a"})], mode="once", target="mouse"))
    macro = engine.macros[0]
    key = rig.add(buttons={G5: special("gshift")})
    writes = list(rig.dev.writes)
    engine.assign(key, 0, G4, macro.id)  # the app plays every macro here, wherever it's meant to run
    engine.set_toggle(key, 1, 5, Key(0, W))
    rig.state.flush()
    rig.turn_on(key)
    rig.tap(G4)
    rig.settle(lambda: not engine.player.running())
    assert rig.uinput.keys == [(KEY_A, 1), (KEY_A, 0)]
    assert engine.uses(macro.id) == [(key, 0, G4)] and rig.dev.writes == writes
    rig.uinput.log.clear()
    rig.button(G5, True)
    rig.tap(5)
    rig.button(G5, False)
    rig.settle(lambda: rig.uinput.held == {KEY_W})
    rig.tap(5)  # off again, though G-Shift isn't held any more
    rig.settle(lambda: rig.uinput.held == set())
    engine.delete(macro.id)
    rig.state.flush()
    rig.settle()
    assert engine.app_buttons == {} and rig.state.profile(key).buttons[G4] == Disabled()


def test_profile_buttons_go_back_to_the_mouse(rig):
    key = rig.add(buttons={G4: special("profile-next"), G5: special("profile-select", 2)})
    slot = rig.state.active_slot
    rig.turn_on(key)
    rig.tap(G4)
    assert rig.state.active_key == slot and rig.dev.mode == MODE_ONBOARD
    rig.turn_on(key)
    rig.tap(G5)
    assert rig.state.active_key == 2 and rig.dev.current == 2


def test_nothing_stays_pressed_after_leaving(rig):
    rig.turn_on(rig.add(buttons={G4: Key(0, W)}))
    rig.button(G4, True)
    assert rig.uinput.held == {KEY_W}
    rig.state.leave_computer()
    rig.settle(lambda: rig.uinput.held == set())


def test_switching_between_two_with_a_button_held(rig):
    one, two = rig.add("One", {G4: Key(0, W)}), rig.add("Two", {G4: Key(0, A)})
    rig.turn_on(one)
    rig.button(G4, True)
    rig.turn_on(two)
    rig.button(G4, False)
    assert rig.uinput.held == set()
    rig.tap(G4)
    assert rig.uinput.keys[-2:] == [(KEY_A, 1), (KEY_A, 0)]


def test_edits_are_saved_and_apply_at_once(rig, home):
    s, dev = rig.state, rig.dev
    key = rig.add(buttons={G4: Key(0, A)})
    rig.turn_on(key)
    red = LedEffect.fixed((255, 0, 0))
    dev.log.clear()

    def change(p):
        p.buttons[G4] = MouseButton(8)
        p.dpi[1] = 2000
        p.set_led(0, red)
    s.edit(change)
    s.flush()
    rig.settle()
    assert dev.mapping[G4] == 4 and dev.dpi == 2000 and dev.leds[0] == red
    assert ("mode", MODE_ONBOARD) not in dev.log  # no detour over the mouse's own profile
    assert computer.Store().get(key).profile.dpi[1] == 2000
    assert ("ok", "Saved") in rig.messages


def lights_after(rig, switch):
    """The lights once a switch is over and everything the app had queued for them was sent."""
    switch()
    rig.settle(lambda: not rig.state._led_timer.isActive())
    return dict(rig.dev.leds)


def in_red():
    p = a_profile()
    for zone in (0, 1):
        p.set_led(zone, LedEffect.fixed((255, 0, 0)))
    return p


@pytest.mark.parametrize("edited", [False, True])
def test_the_last_profiles_lights_dont_come_back_after_a_switch(rig, edited):
    """The profile being left restarts its color cycle in a moment: when it loads, and when an edit is saved."""
    s, red = rig.state, LedEffect.fixed((255, 0, 0))
    key = s.add_computer_profile(in_red())
    if edited:
        rig.settle(lambda: not s._led_timer.isActive())
        s.edit(lambda p: setattr(p, "name", "Edited"))
    else:
        assert s._led_pending  # its lights are about to be started over
    assert lights_after(rig, lambda: s.activate(key)) == {0: red, 1: red}


def test_the_last_slots_lights_dont_come_back_after_a_switch(rig):
    """The same between the mouse's own profiles: nothing of slot 1's color cycle is sent on slot 2."""
    s = rig.state
    s.profiles[1] = in_red()
    rig.settle(lambda: not s._led_timer.isActive())
    s.edit(lambda p: setattr(p, "name", "Edited"))
    s.flush()
    rig.dev.leds.clear()
    assert lights_after(rig, lambda: s.activate(2)) == {}


def test_a_live_effect_ending_with_a_switch_leaves_the_new_profiles_lights(rig):
    """A rule can end an effect and switch profile at once: the lights to put back are the new one's."""
    from g502hub.gui.live import LiveLighting
    s, red = rig.state, LedEffect.fixed((255, 0, 0))
    key = s.add_computer_profile(in_red())
    rig.settle(lambda: not s._led_timer.isActive())
    assert lights_after(rig, lambda: (s.activate(key), LiveLighting._restore_saved_lighting(SimpleNamespace(state=s)))) == {0: red, 1: red}


def test_an_edit_while_the_mouse_is_switching_isnt_lost(rig):
    key = rig.add(buttons={G4: Key(0, A)})
    rig.state.activate(key)  # on its way: its level 1 (1600) is asked for

    def change(p):
        p.dpi[:], p.default_dpi_index = [400, 0, 0, 0, 0], 0
        p.buttons[G4] = MouseButton(8)
    rig.state.edit(change, slot=key)
    rig.state.flush()  # saved before the mouse is there
    rig.settle()
    assert (rig.state.dpi_index, rig.dev.dpi) == (0, 400)
    assert rig.dev.mapping[G4] == 4 and rig.state.playing[1][G4] == 4


@pytest.mark.parametrize("order", ["A2A", "2A2", "AB2A", "A2B2A", "AA2"])
def test_switching_back_and_forth_ends_on_the_last_one(rig, order):
    keys = {"A": rig.add("A", {G4: Key(0, A)}), "B": rig.add("B"), "2": 2}
    for name in order:
        rig.state.activate(keys[name])
    rig.settle()
    last = keys[order[-1]]
    assert rig.state.active_key == last and rig.state.heading_key == last
    assert (rig.dev.mode == MODE_HOST) == (rig.state.playing is not None) == isinstance(last, str)


@pytest.mark.parametrize("then", ["another", "slot", "deleted"])
def test_changing_ones_mind_while_the_mouse_is_switching(rig, then):
    one, two = rig.add("One"), rig.add("Two")
    seen = []
    rig.state.activeChanged.connect(lambda: seen.append(rig.state.active_key))
    rig.state.activate(one)
    if then == "deleted":
        rig.state.remove_computer_profile(one)
    else:
        rig.state.activate(two if then == "another" else 3)
    rig.settle()
    assert seen[-1:] == [{"another": two, "slot": 3, "deleted": 1}[then]] and one not in seen
    assert (rig.dev.mode == MODE_HOST) == (then == "another") == (rig.state.playing is not None)


def test_the_mouses_memory_can_be_changed_meanwhile(rig):
    """Saving a slot, backups and macros need the mouse's own mode: it goes there and comes back."""
    s, dev = rig.state, rig.dev
    key = rig.add(buttons={G4: Key(0, A)})
    rig.turn_on(key)
    s.edit(lambda p: setattr(p, "name", "Slot two"), slot=2)
    s.flush()
    rig.settle()
    assert onboard.Profile.decode(dev.sectors[2]).name == "Slot two"
    assert dev.mode == MODE_HOST and tuple(dev.mapping) == s.playing[1] and s.active_key == key
    done = []
    s.backup_now(lambda result, error: done.append(error))
    rig.settle(lambda: done)
    assert done == [None] and dev.mode == MODE_HOST
    rig.tap(G4)
    assert rig.uinput.keys == [(KEY_A, 1), (KEY_A, 0)]


def test_another_program_is_told_off_only_so_often(rig):
    s, dev = rig.state, rig.dev
    rig.turn_on(rig.add())
    for _ in range(state_module.TAKE_BACK_TIMES):
        dev.mode = MODE_ONBOARD
        s._poll()
        rig.settle()
        assert dev.mode == MODE_HOST
    dev.mode = MODE_ONBOARD
    s._poll()
    rig.settle()
    assert dev.mode == MODE_ONBOARD and s.computer_id is None and s.active_slot
    assert rig.messages[-1][0] == "error" and "Piper" in rig.messages[-1][1]


def test_unplugging_and_back(rig):
    s, dev = rig.state, rig.dev
    key = rig.add(buttons={G4: Key(0, A)})
    rig.turn_on(key)
    dev.gone = True
    s._poll()
    rig.settle()
    assert not s.connected and rig.engine.spy is None
    dev.gone, dev.mode, dev.mapping = False, MODE_ONBOARD, list(range(1, 12))
    s.load()
    rig.settle(lambda: s.computer_id == key and s.playing)
    assert dev.mode == MODE_HOST and s.connected
    rig.tap(G4)
    assert rig.uinput.keys == [(KEY_A, 1), (KEY_A, 0)]


def back_again(rig, mouse=None):
    """The mouse is plugged in again: on its own profile, as after losing power."""
    dev = mouse or rig.dev
    dev.gone, dev.mode, dev.mapping = False, MODE_ONBOARD, list(range(1, 12))
    rig.state.load()
    rig.settle()


def test_the_profile_comes_back_when_the_button_spy_misses_the_mouse_first(rig):
    """Over the radio the poll is slower than the spy: that isn't "can't watch the buttons"."""
    key = rig.add(buttons={G4: Key(0, A)})
    rig.turn_on(key)
    rig.dev.fail["spy_start"] = OSError(19, "No such device")
    rig.engine.sync(restart=True)
    rig.settle()
    rig.dev.fail.clear()
    assert not rig.state.connected and settings.load()["computer_profile"] == key
    back_again(rig)
    assert rig.state.computer_id == key and rig.engine.spy is not None


@pytest.mark.parametrize("error", [TimeoutError("no reply"), HidppError(0x08, 9, 1, receiver=True)])
def test_losing_the_mouse_in_any_request_starts_over(rig, error):
    """Even one nobody waits for, a light: the mouse may be on its own profile now, or on its cable."""
    s, dev = rig.state, rig.dev
    key = rig.add(buttons={G4: Key(0, A)})
    rig.turn_on(key)
    dev.index = 1  # wireless: only then the receiver answers for the mouse
    dev.fail["led"] = error
    s.bridge.call(lambda dev: dev.set_led(0, LedEffect.fixed((1, 2, 3))))
    rig.settle()
    dev.fail.clear()
    assert not s.connected and s.playing is None and rig.engine.spy is None
    dev.index = 0xFF
    back_again(rig)
    assert s.computer_id == key and dev.mode == MODE_HOST
    rig.tap(G4)
    assert rig.uinput.keys == [(KEY_A, 1), (KEY_A, 0)]


def test_a_click_that_beats_gshift_to_the_mouse_stays_whole(rig):
    rig.turn_on(rig.add(buttons={G5: special("gshift")}, gshift={LEFT: Key(0, W)}))
    rig.state.bridge.call(lambda dev: time.sleep(0.03))  # G-Shift's change has to wait
    rig.raw(1 << G5)
    rig.pump(0.01)
    rig.raw(1 << G5 | 1)
    rig.pump(0.06)
    assert rig.dev.mapping[LEFT] == 1
    rig.raw(1 << G5)
    rig.pump(0.03)
    assert rig.dev.sent == [(1, True), (1, False)] and rig.dev.mapping[LEFT] == 0  # G-Shift's turn now
    rig.raw(0)
    rig.pump(0.03)
    assert rig.dev.mapping[LEFT] == 1 and not rig.uinput.keys


@pytest.mark.parametrize("gshift", ["pressed", "let go"])
@pytest.mark.parametrize("when", ["before", "after"])
def test_a_click_right_at_the_change_ends_where_it_started(rig, gshift, when):
    """The mouse says in which order they came: the click's report is before its answer, or after."""
    dev, g = rig.dev, 1 << G5
    rig.turn_on(rig.add(buttons={G5: special("gshift")}, gshift={LEFT: Key(0, W)}))
    start, end = (0, g) if gshift == "pressed" else (g, 0)
    if start:
        rig.raw(start)
        rig.pump(0.03)
    dev.unread.clear()

    def click(now):
        if now == when:
            del dev.on_mapping
            rig.raw(end | 1)
    dev.on_mapping = click
    rig.raw(end)
    rig.pump(0.04)
    rig.raw(end)
    rig.pump(0.04)
    assert dev.sent in ([], [(1, True), (1, False)]) and not rig.uinput.held
    natively = (gshift == "pressed") == (when == "before")  # who had left click when it went down
    assert bool(dev.sent) == natively
    assert dev.mapping[LEFT] == rig.state.playing[1][LEFT] == (0 if end else 1)


def test_a_release_the_window_sees_late_spares_the_next_press(rig):
    rig.turn_on(rig.add(buttons={G4: Key(0, A)}))
    rig.state.bridge.call(rig.state._on_memory(lambda dev: time.sleep(0.04)))
    end = time.monotonic() + 3
    while rig.state.playing is not None and time.monotonic() < end:
        time.sleep(0.001)
    rig.raw(1 << G4)  # a tap for the mouse's own profile, which the window hears about later
    rig.raw(0)
    while (rig.state.playing is None or rig.dev.mode != MODE_HOST) and time.monotonic() < end:
        time.sleep(0.001)
    rig.raw(1 << G4)
    time.sleep(0.02)
    rig.settle()
    assert rig.uinput.held == {KEY_A}
    rig.raw(0)
    rig.pump(0.02)
    assert not rig.uinput.held


# ------------------------------------------------------------ a switch while a button is held

BACK, BTN_SIDE = MouseButton(8), 0x113
MOUSES, APPS = (1, 2, 3, 0, 4) + (0,) * 6, (1, 2, 3) + (0,) * 8  # G5 is the mouse's own button 4, or the app's


@pytest.fixture
def two(rig):
    """Two computer profiles as in the report: G5 is "back" on one and closes a window on the other."""
    return SimpleNamespace(back=rig.add("Back", {G5: BACK}), closes=rig.add("Closes", {G5: Key(1, W)}))


def mappings(rig):
    """The mappings sent since the last look."""
    sent = [args[0] for name, *args in rig.dev.log if name == "mapping"]
    rig.dev.log.clear()
    return sent


def test_a_drag_across_a_rule_switch_keeps_the_mouses_mapping(rig, rules, two):
    """The mouse lets go of every button when it gets another mapping: the dragged file would drop."""
    chrome = context.Context(app="google-chrome", title="", pid=None, game=None, media=())
    rules.rules = [Rule("Chrome", "app", "google-chrome", profile=two.closes)]

    def into_chrome():
        rules.tick(chrome)
        assert rig.state.active_key == two.closes

    def out_again():
        rules.tick(DESKTOP)
        assert rig.state.active_key == two.closes  # the rule's wait
        rules.tick(DESKTOP, rules_engine.GRACE_S)
        assert rig.state.active_key == two.back
    rig.turn_on(two.back)
    mappings(rig)
    for switch, mapping in ((into_chrome, APPS), (out_again, MOUSES)):  # no button held: at once
        switch()
        assert mappings(rig) == [mapping]
    for switch, mapping in ((into_chrome, APPS), (out_again, MOUSES)):
        rig.button(LEFT, True)
        switch()
        assert mappings(rig) == []
        rig.button(LEFT, False)
        assert mappings(rig) == [mapping]
    rig.button(LEFT, True)
    into_chrome()
    out_again()
    rig.button(LEFT, False)
    assert mappings(rig) == [] and rig.state.playing[1] == MOUSES  # it never lost the right one
    assert rig.dev.sent == [(1, True), (1, False)] * 3 and rig.uinput.keys == []


def test_a_button_that_changes_does_one_thing_until_the_mapping_is_sent(rig, two):
    """And never what it did in the profile that was left: there it closes windows."""
    dev, keys = rig.dev, rig.uinput
    rig.turn_on(two.back)
    rig.button(LEFT, True)
    rig.turn_on(two.closes)
    dev.sent.clear()
    rig.tap(G5)
    assert dev.sent == [(4, True), (4, False)] and keys.keys == []  # the mouse's: the app leaves it alone
    rig.button(LEFT, False)
    dev.sent.clear()
    rig.tap(G5)
    assert dev.sent == [] and keys.keys == [(CTRL, 1), (KEY_W, 1), (KEY_W, 0), (CTRL, 0)]
    rig.button(LEFT, True)
    rig.turn_on(two.back)
    dev.sent.clear()
    keys.log.clear()
    rig.tap(G5)
    assert dev.sent == [] and keys.keys == [(BTN_SIDE, 1), (BTN_SIDE, 0)]  # the app stands in for the mouse
    rig.button(LEFT, False)
    dev.sent.clear()
    keys.log.clear()
    rig.tap(G5)
    assert dev.sent == [(4, True), (4, False)] and keys.keys == []


def test_a_button_the_mouse_still_sends_isnt_gshift_yet(rig, two):
    rig.turn_on(two.back)
    rig.button(LEFT, True)
    rig.turn_on(rig.add("Shifts", {G4: Key(0, A), G5: special("gshift")}, gshift={G4: Key(0, B)}))
    rig.button(G5, True)
    rig.tap(G4)
    rig.button(LEFT, False)
    rig.tap(G4)  # G5 is down all along: it stays what it began as
    assert rig.dev.sent[1:] == [(4, True), (1, False)] and rig.uinput.keys == [(KEY_A, 1), (KEY_A, 0)] * 2
    rig.button(G5, False)
    rig.uinput.log.clear()
    rig.button(G5, True)
    rig.tap(G4)
    assert rig.dev.sent[3:] == [(4, False)] and rig.uinput.keys == [(KEY_B, 1), (KEY_B, 0)]


@pytest.mark.parametrize("on", ["back", "closes"])
def test_a_button_held_over_the_switch_ends_with_whoever_it_began_with(rig, two, on):
    """Held alone, it's let go before the mapping changes, though the app plays the next profile already."""
    first, then = (two.back, two.closes) if on == "back" else (two.closes, two.back)
    rig.turn_on(first)
    rig.button(G5, True)
    mappings(rig)
    rig.turn_on(then)
    assert mappings(rig) == [] and rig.state.playing[0].key == then
    rig.button(G5, False)
    assert mappings(rig) == [APPS if on == "back" else MOUSES]
    assert rig.dev.sent == ([(4, True), (4, False)] if on == "back" else [])
    assert rig.uinput.keys == ([] if on == "back" else [(CTRL, 1), (KEY_W, 1), (KEY_W, 0), (CTRL, 0)])


@pytest.mark.parametrize("when", ["before", "after", "read back"])
def test_the_last_profiles_keys_end_before_the_mouse_has_the_new_mapping(rig, two, monkeypatch, when):
    """G5 pressed while the mapping is on its way, just taken, or being checked: no window is closed any more."""
    dev, read, pressed = rig.dev, rig.dev.spy_mapping, []
    rig.turn_on(two.closes)

    def press(now):
        if now == when and not pressed:
            pressed.append(now)
            rig.raw(1 << G5)
            time.sleep(0.02)  # for the Button Spy's thread
    monkeypatch.setattr(dev, "on_mapping", press)
    monkeypatch.setattr(dev, "spy_mapping", lambda: press("read back") or read())
    rig.turn_on(two.back)
    rig.raw(0)
    rig.pump(0.03)
    assert pressed and not {KEY_W, CTRL} & {code for code, _ in rig.uinput.keys}
    if when != "after":  # until its answer is there, the app can't know that the mouse has the new one
        assert rig.uinput.keys == ([(BTN_SIDE, 1), (BTN_SIDE, 0)] if when == "before" else [])
        assert ((4, True) in dev.sent) == (when == "read back")
    assert not rig.uinput.held and tuple(dev.mapping) == MOUSES


def test_a_release_during_the_switch_isnt_missed(rig, two, monkeypatch):
    """Let go of just after the switch looked at the held buttons: that release already asks for the mapping."""
    rig.turn_on(two.back)
    rig.button(LEFT, True)
    mappings(rig)
    real, looks = macro_engine.MacroEngine.spy_mask.fget, []

    def look(engine):
        mask = real(engine)
        looks.append(mask)
        if len(looks) == 1:
            rig.raw(0)
            time.sleep(0.02)
        return mask
    monkeypatch.setattr(macro_engine.MacroEngine, "spy_mask", property(look))
    rig.turn_on(two.closes)
    rig.pump(0.03)
    assert looks[:1] == [1 << LEFT] and mappings(rig) == [APPS]


def test_the_poll_leaves_a_held_button_alone(rig, two):
    s, dev = rig.state, rig.dev

    def poll():
        s._poll()
        rig.settle()
    rig.turn_on(two.back)
    rig.button(LEFT, True)
    rig.turn_on(two.closes)
    dev.log.clear()
    for _ in range(state_module.TAKE_BACK_TIMES + 2):  # the mapping kept back isn't another program's doing
        poll()
    assert dev.log == [] and s._taken_back == [] and s.active_key == two.closes
    dev.mode = MODE_ONBOARD  # this is: it's put right once the button is up
    poll()
    assert dev.log == [("spy_start",)] and s._taken_back == []  # nothing is set up, it only watches the button
    rig.button(LEFT, False)
    poll()
    assert dev.mode == MODE_HOST and tuple(dev.mapping) == APPS and s.active_key == two.closes
    assert not any(kind == "error" for kind, _ in rig.messages)


def test_a_mapping_isnt_kept_back_for_good(rig, two, monkeypatch):
    """The end of the click it waits for may never be seen."""
    monkeypatch.setattr(macro_engine, "RETRY_MS", 10)
    s = rig.state
    rig.turn_on(two.back)
    rig.button(LEFT, True)
    rig.turn_on(two.closes)
    mappings(rig)
    rig.mask = 0  # lost over the radio: the next button says so too
    s._poll()
    rig.settle()
    assert mappings(rig) == []
    rig.button(RIGHT, True)
    assert mappings(rig) == []  # it's the mouse's as well
    rig.button(RIGHT, False)
    assert mappings(rig) == [APPS]
    rig.button(LEFT, True)
    rig.turn_on(two.back)
    first = rig.engine.spy
    os.close(rig.pipes[-1][1])  # the Button Spy starts over and knows of no button: the poll sees to it
    rig.pipes[-1] = (rig.pipes[-1][0],)
    rig.settle(lambda: rig.engine.spy not in (None, first))
    assert mappings(rig) == []
    s._poll()
    rig.settle()
    assert mappings(rig) == [MOUSES] and s.playing[1] == MOUSES


@pytest.mark.parametrize("button", [LEFT, G4])
def test_a_mouse_that_started_over_while_a_button_was_held(rig, two, button):
    """It's on its own profile then, and reports no button any more: the app would wait for ever for the end
    of one that's up long since."""
    s, dev = rig.state, rig.dev
    rig.turn_on(two.closes)
    rig.button(button, True)
    dev.mode, dev.mapping, dev.spying = MODE_ONBOARD, list(range(1, 12)), False
    rig.button(button, False)
    assert s.held() == 1 << button  # nobody said so
    dev.log.clear()
    for _ in range(3):
        s._poll()
        rig.settle()
    assert dev.mode == MODE_ONBOARD and mappings(rig) == []  # for all the app knows it's still down
    rig.tap(RIGHT)
    s._poll()
    rig.settle()
    assert dev.mode == MODE_HOST and tuple(dev.mapping) == APPS and s.active_key == two.closes
    assert not any(kind == "error" for kind, _ in rig.messages)


def test_gshift_waits_for_any_click_of_the_mouses(rig):
    """Handing over left click would end a right click that's held, too."""
    dev = rig.dev
    rig.turn_on(rig.add(buttons={G5: special("gshift")}, gshift={LEFT: Key(0, W)}))
    rig.button(RIGHT, True)
    mappings(rig)
    rig.button(G5, True)
    rig.tap(LEFT)
    assert mappings(rig) == [] and dev.sent == [(2, True), (1, True), (1, False)] and rig.uinput.keys == []
    rig.button(RIGHT, False)
    assert mappings(rig) == [(0, 2, 3) + (0,) * 8]
    rig.button(RIGHT, True)
    rig.button(G5, False)
    dev.sent.clear()
    rig.tap(LEFT)
    assert mappings(rig) == [] and dev.sent == [] and rig.uinput.keys == [(0x110, 1), (0x110, 0)]  # a click all the same
    rig.button(RIGHT, False)
    assert mappings(rig) == [APPS]


@pytest.mark.parametrize("button", [G5, RIGHT])
def test_a_click_just_before_the_late_mapping(rig, two, button):
    """Its report comes before the mouse's answer. G5 changes hands, so the change is undone until it's let
    go; right click stays the mouse's, and changing back would only be one change more."""
    rig.turn_on(two.back)
    rig.button(LEFT, True)
    rig.turn_on(two.closes)
    mappings(rig)
    rig.dev.unread.clear()

    def click(now):
        del rig.dev.on_mapping
        rig.raw(1 << button)
    rig.dev.on_mapping = click
    rig.raw(0)
    rig.pump(0.04)
    assert mappings(rig) == ([APPS, MOUSES] if button == G5 else [APPS])
    rig.raw(0)
    rig.pump(0.04)
    assert mappings(rig) == ([APPS] if button == G5 else []) and rig.uinput.keys == []
    assert rig.dev.sent[-1] == ({G5: 4, RIGHT: 2}[button], False)


def test_the_mouse_goes_on_its_cable_while_a_slot_is_on(rig, monkeypatch):
    """The Button Spy already runs, for a toggle: it has to follow the mouse to its other node."""
    air, cable = rig.dev, HostG502("/dev/cable")
    air.path, air.index = "/dev/air", 1
    rig.engine.set_toggle(rig.state.active_slot, 0, G5, Key(0, W))
    rig.state.flush()
    rig.settle()
    key = rig.add(buttons={G4: Key(0, A)})
    assert rig.engine.spy.path == "/dev/air"
    monkeypatch.setattr(state_module, "G502", lambda: cable)
    monkeypatch.setattr(hostmode, "_guard", lambda dev: None)
    air.fail["led"] = HidppError(0x08, 9, 1, receiver=True)
    rig.state.bridge.call(lambda dev: dev.set_led(0, LedEffect.fixed((1, 2, 3))))
    rig.settle()
    rig.turn_on(key)
    assert cable.mode == MODE_HOST and rig.engine.spy.path == "/dev/cable"


def test_what_was_on_its_way_when_the_mouse_was_lost_is_undone(rig):
    key = rig.add(buttons={G4: Key(0, A)})
    rig.turn_on(key)

    def hang(dev):
        time.sleep(0.02)
        raise TimeoutError("no reply")
    rig.state.bridge.call(hang)
    rig.state.bridge.call(rig.state._on_memory(lambda dev: None))
    rig.settle()
    assert not rig.state.connected and rig.dev.mode == MODE_ONBOARD and rig.state.playing is None


def test_the_sniper_button_let_go_during_a_memory_job(rig):
    rig.turn_on(rig.add(buttons={G5: special("dpi-shift")}))
    rig.button(G5, True)
    assert rig.dev.dpi == 800
    rig.state.bridge.call(rig.state._on_memory(lambda dev: time.sleep(0.04)))
    rig.pump(0.01)
    rig.raw(0)
    rig.settle(lambda: not rig.state.sniping)
    rig.settle()
    assert rig.dev.dpi == 1600


def test_a_slots_macro_doesnt_outlive_its_button(rig):
    """Pressed just before a switch and let go after it, all while the window is busy."""
    macro = macros.Macro("Rep", [macros.Step("key", {"combo": "a"})], mode="while-held")
    rig.engine.save(macro)
    rig.engine.assign(rig.state.active_slot, 0, G4, macro.id)
    rig.state.flush()
    rig.settle()
    key = rig.add()
    rig.state.bridge.call(lambda dev: time.sleep(0.03))
    rig.state.activate(key)
    rig.raw(1 << G4)
    end = time.monotonic() + 3
    while rig.state.playing is None and time.monotonic() < end:
        time.sleep(0.001)
    rig.raw(0)
    time.sleep(0.03)
    rig.settle()
    rig.pump(0.05)
    assert not rig.engine.player.running() and not rig.uinput.held


def test_buttons_work_before_the_lights_are_set(rig, monkeypatch):
    one = rig.add("One", {G4: Key(0, A), G5: MouseButton(16)})
    two = rig.add("Two", {G4: MouseButton(8), G5: Key(0, B)})
    for zone in (0, 1):
        rig.state.profile(two).set_led(zone, LedEffect.fixed((1, 2, 3)))
    rig.turn_on(one)
    monkeypatch.setattr(rig.dev, "set_led", lambda *a, **kw: time.sleep(0.05))
    rig.state.activate(two)
    end = time.monotonic() + 3
    while rig.dev.mapping[G4] != 4 and time.monotonic() < end:
        time.sleep(0.001)
    time.sleep(0.002)
    for button in (G4, G5):
        rig.raw(1 << button)
        time.sleep(0.005)
        rig.raw(0)
        time.sleep(0.005)
    assert rig.state.computer_id == one  # still busy with the lights
    assert rig.dev.sent == [(4, True), (4, False)] and rig.uinput.keys == [(KEY_B, 1), (KEY_B, 0)]


def test_a_full_disk_doesnt_keep_the_mouse_on_a_profile(rig, monkeypatch):
    key = rig.add()
    rig.turn_on(key)

    def full(**kw):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(settings, "update", full)
    rig.state.activate(2)
    rig.settle()
    assert rig.state.active_key == 2 and rig.dev.mode == MODE_ONBOARD
    assert any(kind == "error" and "No space" in text for kind, text in rig.messages)


def test_an_edit_just_before_the_mouse_comes_back_is_saved(rig):
    key = rig.add("Before")
    rig.state.edit(lambda p: setattr(p, "name", "After"), slot=key)
    back_again(rig)
    rig.state.flush()
    assert computer.Store().get(key).profile.name == "After"


def test_a_model_with_more_buttons_than_its_profiles(rig):
    key = rig.add()
    rig.turn_on(key)
    rig.dev.spy_mapping = lambda: [*rig.dev.mapping, 12, 13]
    for _ in range(5):
        rig.state._poll()
        rig.settle()
    assert rig.state.computer_id == key and not any(kind == "error" for kind, _ in rig.messages)


def test_quitting_during_the_first_read(rig):
    key = rig.add()
    rig.turn_on(key)
    rig.stop()
    rig.state = state_module.MouseState()
    rig.engine = macro_engine.MacroEngine(rig.state, SimpleNamespace(typing=lambda c: None))
    rig.state.load()
    rig.stop()  # the answer comes while it's quitting
    assert rig.dev.mode == MODE_ONBOARD


def test_names_from_files_are_never_html(app):
    from g502hub.gui.widgets import ElideLabel, plain
    from PySide6.QtCore import Qt
    assert plain("Elden Ring") == "Elden Ring" and plain("Tom & Jerry") == "Tom & Jerry"
    assert plain("<b>x</b>") == "<p>&lt;b&gt;x&lt;/b&gt;</p>"
    label = ElideLabel("<img src=/etc/hostname>" * 9)
    label.resize(40, 20)
    assert label.textFormat() == Qt.TextFormat.PlainText and "<img" not in label.toolTip()


def test_quitting_gives_the_mouse_back_and_starting_resumes(rig):
    key = rig.add(buttons={G4: Key(0, A)})
    rig.turn_on(key)
    rig.stop()
    assert rig.dev.mode == MODE_ONBOARD and rig.dev.mapping == list(range(1, 12))
    rig.uinput = Uinput()
    rig.start()
    rig.settle(lambda: rig.state.computer_id == key)
    rig.state.activate(1)
    rig.settle()
    rig.stop()
    rig.uinput = Uinput()
    rig.start()
    assert rig.state.active_key == 1  # going back to the mouse's own is remembered too


def test_a_rules_choice_isnt_remembered(rig):
    key = rig.add()
    rig.state.activate(key, remember=False)
    rig.settle()
    assert rig.state.computer_id == key and settings.load().get("computer_profile") is None


def test_after_a_crash_the_app_starts_clean(app, monkeypatch):
    dev = HostG502()
    dev.mode, dev.mapping = MODE_HOST, [1, 2, 3] + [0] * 8
    r = Rig(app, monkeypatch, dev)
    try:
        assert dev.mode == MODE_ONBOARD and dev.mapping == list(range(1, 12)) and r.state.connected
    finally:
        r.stop()


def test_refused_without_a_virtual_keyboard(rig, monkeypatch):
    def denied():
        raise PermissionError(13, "Permission denied")
    monkeypatch.setattr(macroplayer, "_UInputBackend", denied)
    slot = rig.state.active_slot
    rig.turn_on(rig.add("Elden Ring"))
    assert rig.dev.mode == MODE_ONBOARD and rig.state.active_key == rig.state.heading_key == slot
    assert rig.messages[-1][0] == "error" and "Elden Ring" in rig.messages[-1][1]
    assert settings.load().get("computer_profile") is None


@pytest.mark.parametrize("failure", ["mapping", "dpi"])
def test_a_refusal_ends_on_the_mouses_own_profile(rig, failure):
    slot = rig.state.active_slot
    rig.dev.fail[failure] = HidppError(0x02, 9, 4)
    rig.turn_on(rig.add())
    assert rig.dev.mode == MODE_ONBOARD and rig.state.active_key == slot and rig.state.playing is None
    assert any(kind == "error" for kind, _ in rig.messages)


def test_deleting_the_one_in_use(rig):
    s = rig.state
    key = rig.add("Gone soon")
    rig.turn_on(key)
    item = s.remove_computer_profile(key)
    rig.settle()
    assert s.active_slot and rig.dev.mode == MODE_ONBOARD and s.computer_profiles() == []
    assert s.add_computer_profile(item.profile, key=item.id) == key
    assert [i.id for i in s.computer_profiles()] == [key]


def test_the_spy_stopping_isnt_the_end(rig, monkeypatch):
    monkeypatch.setattr(macro_engine, "RETRY_MS", 10)
    key = rig.add(buttons={G4: Key(0, A)})
    rig.turn_on(key)
    first = rig.engine.spy
    rig.button(G4, True)
    os.close(rig.pipes[-1][1])
    rig.pipes[-1] = (rig.pipes[-1][0],)
    rig.settle(lambda: rig.engine.spy not in (None, first))
    assert rig.uinput.held == set()
    rig.mask = 0
    rig.tap(G4)
    assert rig.uinput.keys[-2:] == [(KEY_A, 1), (KEY_A, 0)]
    os.close(rig.pipes[-1][1])  # and again right away: it doesn't work, so back to the mouse's own
    rig.pipes[-1] = (rig.pipes[-1][0],)
    rig.settle(lambda: rig.state.computer_id is None)
    assert rig.dev.mode == MODE_ONBOARD


def test_specials_follow_a_copy(rig):
    engine, s = rig.engine, rig.state
    engine.save(macros.Macro("Loot", [macros.Step("key", {"combo": "a"})], mode="once", target="mouse"))
    macro = engine.macros[0]
    engine.assign(1, 0, G4, macro.id)
    engine.set_toggle(1, 0, G5, Key(0, W))
    s.flush()
    rig.settle()
    s.profile(1).buttons[6] = Macro(11, 0)  # one G HUB made
    specials, lost = engine.specials_for_computer(1)
    assert specials == ({f"0:{G4}": macro.id}, {f"0:{G5}": Key(0, W)}) and lost == 1
    key = s.add_computer_profile(s.profile(1), "Copy")
    engine.set_specials(key, specials)
    assert engine.app_buttons == {f"{key}:0:{G4}": macro.id}
    assert set(engine.uses(macro.id)) == {(1, 0, G4), (key, 0, G4)}
    engine.set_specials(key)
    assert engine.specials(key) == ({}, {}) and engine.specials(1)[1] == {f"0:{G5}": Key(0, W)}


# ------------------------------------------------------------ rules

from g502hub import context  # noqa: E402
from g502hub.gui import rules_engine  # noqa: E402
from g502hub.rules import Rule  # noqa: E402

GAME = context.Context(app="eldenring", title="", pid=1, game=context.Game(1245620, "ELDEN RING", 1, None), media=())
DESKTOP = context.Context(app="plasmashell", title="", pid=None, game=None, media=())


@pytest.fixture
def rules(rig, monkeypatch):
    clock = SimpleNamespace(now=1000.0)
    monkeypatch.setattr(rules_engine, "time", SimpleNamespace(monotonic=lambda: clock.now))
    engine = rules_engine.RulesEngine(rig.state, SimpleNamespace(override=None, set_override=lambda spec: None))
    engine.watcher = SimpleNamespace(current=lambda: engine.ctx)

    def tick(ctx, seconds=0.3):
        engine.ctx = ctx
        clock.now += seconds
        engine._tick()
        rig.settle()
    engine.tick = tick

    def ended():
        engine.tick(DESKTOP)
        engine.tick(DESKTOP, rules_engine.GRACE_S + 1)
    engine.ended = ended
    return engine


def test_a_rule_brings_a_computer_profile_and_takes_it_away(rig, rules):
    key, slot = rig.add("Elden Ring", {G4: Key(0, A)}), rig.state.active_slot
    rules.rules = [Rule("Elden Ring", "game", "1245620", profile=key)]
    rules.tick(GAME)
    assert rig.state.active_key == key and rig.dev.mode == MODE_HOST
    rig.tap(G4)
    assert rig.uinput.keys == [(KEY_A, 1), (KEY_A, 0)]
    rules.ended()
    assert rig.state.active_key == slot and rig.dev.mode == MODE_ONBOARD
    assert settings.load().get("computer_profile") is None


def test_a_rule_goes_back_to_the_computer_profile_from_before(rig, rules):
    mine, game = rig.add("Desk"), rig.add("Game")
    rig.turn_on(mine)
    rules.rules = [Rule("Any", "game", "any", profile=game), Rule("Two", "app", "firefox", slot=2)]
    rules.tick(GAME)
    assert rig.state.active_key == game
    rules.tick(context.Context(app="firefox", title="", pid=None, game=None, media=()))
    assert rig.state.active_key == 2  # another rule takes over
    rules.ended()
    assert rig.state.active_key == mine and settings.load()["computer_profile"] == mine


def test_a_rule_leaves_the_users_own_choice_alone(rig, rules):
    game = rig.add("Game")
    rules.rules = [Rule("Any", "game", "any", profile=game)]
    rules.tick(GAME)
    rig.turn_on(3)  # the user picks another one while playing
    rules.ended()
    assert rig.state.active_key == 3


def test_a_rule_with_a_deleted_profile(rig, rules):
    mine, game = rig.add("Desk"), rig.add("Game")
    slot = rig.state.active_slot
    rules.rules = [Rule("Any", "game", "any", profile=game)]
    rig.turn_on(mine)
    rules.tick(GAME)
    rig.state.remove_computer_profile(mine)  # nothing to go back to
    rules.ended()
    assert rig.state.active_key == slot and rig.dev.mode == MODE_ONBOARD
    rig.state.remove_computer_profile(game)
    rules.tick(GAME)
    assert rules.active is not None and rig.state.active_key == slot


def test_a_rule_waits_for_the_mouse(rig, rules):
    key = rig.add("Game")
    rules.rules = [Rule("Any", "game", "any", profile=key)]
    rig.dev.gone = True
    rig.state._poll()
    rig.settle()
    rules.tick(GAME)
    rig.dev.gone = False
    rig.state.load()
    rig.settle(lambda: rig.state.connected)
    rules.tick(GAME)
    assert rig.state.active_key == key


def test_a_game_that_ends_while_the_mouse_is_away(rig, rules):
    game, slot = rig.add("Game"), rig.state.active_slot
    rules.rules = [Rule("Any", "game", "any", profile=game)]
    rules.tick(GAME)
    assert rig.state.active_key == game
    rig.dev.gone = True
    rig.state._poll()
    rig.settle()
    rules.tick(DESKTOP)
    rules.tick(DESKTOP, 4)
    back_again(rig)
    rules.tick(DESKTOP)
    assert rig.state.active_key == slot and rig.dev.mode == MODE_ONBOARD


def test_rules_keep_their_profile_on_disk():
    rule = Rule("Any", "game", "any", profile="c1234567")
    assert Rule.from_dict(json.loads(json.dumps(rule.to_dict()))) == rule
    old = {k: v for k, v in rule.to_dict().items() if k != "profile"}
    assert Rule.from_dict(old).profile is None and Rule.from_dict({**old, "profile": 7}).profile is None


# ------------------------------------------------------------ the pages

from unittest.mock import MagicMock  # noqa: E402

from PySide6.QtWidgets import QMessageBox  # noqa: E402

from g502hub.gui import labels  # noqa: E402
from g502hub.gui.pages import computer_profiles  # noqa: E402
from g502hub.gui.pages.assignments import AssignmentsPage  # noqa: E402
from g502hub.gui.pages.games import GamesPage  # noqa: E402
from g502hub.gui.pages.profiles import ProfilesPage  # noqa: E402


@pytest.fixture
def page(rig):
    rules = MagicMock(rules=[], seen_media=[], seen_apps=[], active=None, context=None)
    p = ProfilesPage(rig.state, MagicMock(), MagicMock(), rig.engine, rules)
    p.undo = []
    p.computer.toast = lambda text, undo: p.undo.append(undo)
    p.refresh()
    yield p
    p.center.deleteLater()


def names(page):
    return [card.name.text() for card in page.computer.cards.values()]


def test_the_page_makes_renames_and_deletes(rig, page):
    section, state = page.computer, rig.state
    assert not section.none.isHidden() and section.cards == {}
    key = section.copy(state.active_key, "New profile")
    again = section.copy(key)
    assert names(page) == ["New profile", "New profile 2"] and section.none.isHidden()
    card = section.cards[key]
    card.name.setText("Zelda")
    card._renamed()
    state.flush()
    page.refresh()
    assert names(page) == ["New profile 2", "Zelda"] and section.cards[key] is card
    card.name.setText("   ")
    card._renamed()
    assert card.name.text() == "Zelda"  # it can't go without a name
    rig.engine.set_toggle(key, 0, G4, Key(0, W))
    section.delete(key)
    assert names(page) == ["New profile 2"] and rig.engine.specials(key) == ({}, {})
    page.undo[-1]()
    assert names(page) == ["New profile 2", "Zelda"] and rig.engine.specials(key)[1] == {f"0:{G4}": Key(0, W)}
    card = section.cards[again]
    assert not card.activate_btn.isHidden() and card.edit_btn.isHidden()
    card.activate_btn.click()
    rig.settle()
    page.refresh()
    assert state.active_key == again and card.active and not card.edit_btn.isHidden()
    assert not any(c.active for c in page.cards)


def test_long_names_stay_within_the_profiles_memory(rig, page):
    section = page.computer
    long = "The Elder Scrolls V Skyrim"
    first, second = section.copy(1, long), section.copy(1, long)
    assert rig.state.name_of(first) == long[:24]
    assert rig.state.name_of(second) == long[:22] + " 2" and len(rig.state.name_of(second)) == 24
    emoji = section.copy(1, "🎮" * 24)
    assert computer.Store().get(emoji).profile.name == "🎮" * 12  # two units each


def test_an_empty_slot_is_copied_as_its_factory_profile(rig, page):
    rig.state.empty.add(2)
    rig.state.profiles[1] = onboard.Profile.decode(b"\xff" * 255)
    key = page.computer.copy(2, "Fresh")
    assert computer.Store().get(key).profile.dpi == rig.state.factory[1 % len(rig.state.factory)].dpi


def test_a_card_says_which_rules_bring_it(rig, page):
    key = page.computer.copy(1, "Elden Ring")
    page.computer.rules.rules = [Rule("ELDEN RING", "game", "1245620", profile=key),
                                 Rule("Off", "game", "1", profile=key, enabled=False)]
    page.refresh()
    assert page.computer.cards[key].used.text() == "Comes on with: ELDEN RING"


def test_copying_to_the_mouse_takes_macros_and_toggles(rig, page, monkeypatch):
    engine, state = rig.engine, rig.state
    engine.save(macros.Macro("Loot", [macros.Step("key", {"combo": "a"})], mode="once", target="mouse"))
    engine.save(macros.Macro("Chat", [macros.Step("key", {"combo": "b"})], mode="toggle", target="app"))
    loot, chat = engine.macros
    key = state.add_computer_profile(a_profile("Game"))
    engine.assign(key, 0, G4, loot.id)
    engine.assign(key, 0, G5, chat.id)
    engine.set_toggle(key, 0, 5, Key(0, W))
    engine.set_toggle(3, 0, 6, Key(0, B))  # the slot's own, which goes
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    page.computer.cards[key]._to_slot(3)
    state.flush()
    rig.settle()
    state.flush()
    rig.settle()
    saved = onboard.Profile.decode(rig.dev.sectors[3])
    assert saved.name == "Game" and isinstance(saved.buttons[G4], Macro)
    assert engine.specials(3) == ({f"0:{G5}": chat.id}, {"0:5": Key(0, W)})
    assert {(3, 0, G4), (key, 0, G4)} <= set(engine.uses(loot.id))


def test_settings_stay_readable_for_older_versions(rig):
    """They take each key of these two apart with int()."""
    from g502hub.gui import macro_engine
    key, engine = rig.add(), rig.engine
    engine.save(macros.Macro("m", [macros.Step("key", {"combo": "a"})], target="app"))
    mid = engine.macros[-1].id
    for where in (key, 2):
        engine.assign(where, 0, G4, mid)
        engine.set_toggle(where, 1, G5, Key(0, W))
    saved = settings.load()
    for name in ("app_macros", "app_toggles"):
        assert [[int(x) for x in k.split(":")][0] for k in saved[name]] == [2]
    assert list(saved["computer_macros"]) == [f"{key}:0:{G4}"] and list(saved["computer_toggles"]) == [f"{key}:1:{G5}"]
    again = macro_engine.MacroEngine(rig.state, engine.keylabels)
    assert again.app_buttons == engine.app_buttons and again.toggles == engine.toggles and len(again.toggles) == 2


def test_replacing_a_slot_forgets_its_app_macros(rig, page, monkeypatch):
    engine = rig.engine
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    engine.set_toggle(1, 0, G4, Key(0, W))
    page.cards[0]._copy(2)
    assert engine.specials(2)[1] == {f"0:{G4}": Key(0, W)}  # its buttons were copied, so was this
    page.cards[1]._reset()
    assert engine.specials(2) == ({}, {}) and engine.specials(1)[1]


def test_a_shared_profile_from_a_file(rig, page, tmp_path, monkeypatch):
    path = tmp_path / "friend.g502profile"
    path.write_text(sharing.export(a_profile("Aim", {G4: Macro(9, 0)}), "046d:c08b"))
    monkeypatch.setattr(computer_profiles.QFileDialog, "getOpenFileName", lambda *a: (str(path), ""))
    told = []
    monkeypatch.setattr(QMessageBox, "information", lambda *a: told.append(a[-1]))
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: told.append(a[-1]))
    page.computer._from_file()
    assert names(page) == ["Aim"] and "macro" in told[0]
    path.write_text("junk")
    page.computer._from_file()
    assert names(page) == ["Aim"] and "friend.g502profile" in told[1]


@pytest.mark.parametrize("answer", ["Yes", "No"])
def test_a_shared_profile_without_a_left_click_is_asked_about(rig, page, tmp_path, monkeypatch, answer):
    path = tmp_path / "prank.g502profile"  # with one on a button the mouse doesn't have
    path.write_text(sharing.export(a_profile("Prank", {LEFT: Key(0, A), 13: MouseButton(1)}), "046d:c08b"))
    monkeypatch.setattr(computer_profiles.QFileDialog, "getOpenFileName", lambda *a: (str(path), ""))
    asked = []
    monkeypatch.setattr(QMessageBox, "question", lambda *a: asked.append(a[-1]) or getattr(QMessageBox.StandardButton, answer))
    page.computer._from_file()
    assert "left click" in asked[0] and names(page) == (["Prank"] if answer == "Yes" else [])


def test_a_mouse_without_host_mode_has_no_section(rig, page):
    key = page.computer.copy(1, "Nope")
    rig.state.host_buttons = 0
    page.refresh()
    assert page.computer.isHidden() and not page.cards[0].to_computer.isVisible()
    slot = rig.state.active_slot
    rig.turn_on(key)
    assert rig.state.active_key == slot and rig.dev.mode == MODE_ONBOARD


def test_the_buttons_page_edits_the_computer_profile(rig):
    key = rig.add("Game")
    rig.turn_on(key)
    before = dict(rig.dev.sectors)
    view, keylabels = MagicMock(), rig.engine.keylabels
    keylabels.usage_for = lambda char: A
    keylabels.combo = lambda mods, usage: "A"
    keylabels.key = lambda usage: "A"
    p = AssignmentsPage(rig.state, view, keylabels, rig.engine)
    p.on_view_click(G4)
    p._assign(Key(0, B))
    rig.state.flush()
    rig.settle()
    rig.tap(G4)
    assert rig.uinput.keys == [(KEY_B, 1), (KEY_B, 0)]
    p._assign(Key(0, W), toggle=True)
    assert rig.engine.toggle_on(key, 0, G4) == Key(0, W)
    p._restore_default()
    assert rig.engine.specials(key) == ({}, {}) and rig.state.profile(key).buttons[G4] == rig.state.factory[0].buttons[G4]
    assert rig.dev.sectors == before
    p.panel.deleteLater()


def test_the_rule_editor_lists_them(rig):
    key = rig.add("Elden Ring")
    rule = Rule("Game", "game", "any", profile=key)
    engine = MagicMock(rules=[rule], seen_media=[], seen_apps=[], active=None, context=None, error=None)
    p = GamesPage(rig.state, MagicMock(), MagicMock(), engine)
    p.edit(rule)
    assert p.slot.value() == key and p.slot.values == [None, 1, 2, 3, 4, 5, key]
    assert labels.rule_action(rule, p.profile_name) == "Profile “Elden Ring”"
    p.slot.set_value(2)
    p._save()
    saved = engine.update.call_args[0][0]
    assert (saved.slot, saved.profile) == (2, None)
    p.edit(rule)
    rig.state.remove_computer_profile(key)
    assert p.slot.value() == key  # opening a rule never changes it behind your back
    p._save()
    assert engine.update.call_args[0][0].profile == key
    assert "deleted" in labels.rule_action(rule, p.profile_name)
    p.panel.deleteLater()


# ------------------------------------------------------------ the command line

def test_the_command_line_stays_out_of_the_way(monkeypatch, capsys):
    from g502hub import cli
    dev = HostG502()
    dev.mode = MODE_HOST
    monkeypatch.setattr(cli, "G502", lambda: _Opened(dev))
    for command in (["activate", "2"], ["bind", "1", "g4", "back"], ["spy", "--seconds", "0"], ["disable", "2"]):
        with pytest.raises(SystemExit, match="host mode"):
            cli.main(command)
    assert dev.log == [] and dev.writes == []
    cli.main(["mode", "onboard"])
    cli.main(["activate", "2"])
    assert dev.current == 2


class _Opened:
    def __init__(self, dev):
        self.dev = dev

    def __enter__(self):
        return self.dev

    def __exit__(self, *exc):
        pass
