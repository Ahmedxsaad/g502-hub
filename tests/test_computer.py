"""Profiles kept on the computer (#24): their files, host mode, and the app playing the buttons."""

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from g502hub import computer, device, hostmode, macros, onboard, settings, sharing
from g502hub.device import BUTTON_SPY, MODE_HOST, MODE_ONBOARD, ONBOARD_PROFILES
from g502hub.hidpp import HidppError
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
    assert plan.handed_over == 0b11 and plan.gshift == 1 << G5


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
        self.hidpp = SimpleNamespace(
            index=0xFF, feature_index=lambda f: {BUTTON_SPY: 9, ONBOARD_PROFILES: 12}.get(f), close=lambda: None)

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
        self.spying = True

    def spy_stop(self):
        self.spying = False

    def spy_mapping(self):
        return list(self.mapping)

    def _call(self, feature, function, params=b"", **kw):
        assert (feature, function) == (BUTTON_SPY, 4)
        self._do("mapping", tuple(params[:self.BUTTONS]))
        self.mapping = list(params[:self.BUTTONS])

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


def test_after_another_program_everything_is_sent_again():
    dev = HostG502()
    hostmode.enter(dev, SETUP)
    dev.mode, dev.mapping = MODE_ONBOARD, list(range(1, 12))
    hostmode.enter(dev, SETUP, before=SETUP)
    assert dev.mode == MODE_HOST and tuple(dev.mapping) == SETUP.mapping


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
MODE_BACK = bytes([0x10, 0xFF, 12, 1 << 4 | hostmode.SW_ID, MODE_ONBOARD, 0, 0])


def test_the_guards_reports():
    dev = HostG502()
    assert hostmode.restore_reports(dev) == [MAPPING_BACK, MODE_BACK]
    find = dev.hidpp.feature_index
    dev.hidpp.feature_index = lambda f: 15 if f == device.RGB_EFFECTS else find(f)
    lights = bytes([0x10, 0xFF, 15, 5 << 4 | hostmode.SW_ID]) + device.RGB_SW_RELEASE
    assert hostmode.restore_reports(dev) == [lights, MAPPING_BACK, MODE_BACK]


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
    assert dev.guard is None and node.read_bytes() == (MAPPING_BACK + MODE_BACK) * 2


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
