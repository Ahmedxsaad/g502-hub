"""G502 device logic against a fake mouse (no hardware)."""

import json
import socket
from collections import deque
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest

from g502hub import cli, hidpp, onboard
from g502hub.device import G502, MODE_HOST, MODE_ONBOARD, ONBOARD_PROFILES, ROM, OnboardInfo
from g502hub.hidpp import ERR_HARDWARE, HidppError
from g502hub.onboard import Directory, DirEntry

# A new G502 HERO that G HUB never set up: erased user area, running its ROM profiles (#12)
BLANK = json.loads((Path(__file__).parent / "fixtures/onboard-c08b-blank.json").read_text())


class FakeG502(G502):
    """Answers like the G502 HERO: disabled slots can't be selected."""

    def __init__(self, enabled):
        self.directory = Directory([DirEntry(n, on) for n, on in enumerate(enabled, 1)])
        self.current, self.dpi_index, self.calls = 2, 1, []

    def exclusive(self, timeout=10.0):
        return nullcontext()

    def read_directory(self):
        return self.directory

    def get_current_profile(self):
        return self.current

    def get_current_dpi_index(self):
        return self.dpi_index

    def set_current_profile(self, sector):
        if not self.directory.entries[sector - 1].enabled:
            raise HidppError(0x02, 12, 3)
        self.calls.append(("profile", sector))
        self.current = sector

    def set_mode(self, mode):
        self.calls.append(("mode", mode))

    def set_current_dpi_index(self, index):
        self.calls.append(("dpi", index))

    def read_profile(self, sector):
        return type("P", (), {"dpi_levels": lambda self: [(0, 800), (1, 1600)]})()


def test_reload_hops_through_an_enabled_slot():
    dev = FakeG502([False, True, False, True, True])
    dev.reload_current_profile()
    assert dev.calls == [("profile", 4), ("profile", 2), ("dpi", 1)]


@pytest.mark.parametrize("enabled", [[False, True, False, False, False], [True]])
def test_reload_with_no_other_enabled_slot_leaves_host_mode(enabled):
    dev = FakeG502(enabled)
    dev.current = 1 if len(enabled) == 1 else 2
    dev.reload_current_profile(dpi_index=0)
    assert dev.calls == [("mode", MODE_HOST), ("mode", MODE_ONBOARD), ("dpi", 0)]


class MemoryG502(G502):
    """Onboard memory from a backup. Writes go through the real write_sector checks."""

    def __init__(self, backup):
        size = backup["sector_size"]
        self.sectors = {int(k, 16): bytes.fromhex(v) for k, v in backup["sectors"].items()}
        for n in range(16):
            self.sectors.setdefault(n, b"\xff" * size)
        self.current, self.dpi_index, self.writes = backup["current_profile"], 0, []
        self.product_id, self.index = 0xC08B, 0xFF
        self._onboard_info = OnboardInfo(1, 2, 1, 5, 5, 11, 16, size, 0x0A, 0x01)
        self._dpi_ranges, self._dpi_caps = {}, {}
        self.hidpp = SimpleNamespace(index=0xFF, feature_index=lambda f: None, close=lambda: None)

    def battery(self):
        return None

    def exclusive(self, timeout=10.0):
        return nullcontext()

    def read_sector(self, sector):
        return self.sectors[sector]

    def _write_once(self, sector, data, sealed):
        self.writes.append(sector)
        self.sectors[sector] = bytes(data)

    def get_mode(self):
        return MODE_ONBOARD

    def get_current_profile(self):
        return self.current

    def set_current_profile(self, sector):
        if sector not in [e.sector for e in self.read_directory().entries if e.enabled]:
            raise HidppError(0x02, 12, 3)
        self.current = sector

    def get_current_dpi_index(self):
        return self.dpi_index

    def set_current_dpi_index(self, index):
        self.dpi_index = index


def test_factory_profiles_are_copied_to_the_user_area():
    dev = MemoryG502(BLANK)
    assert dev.user_directory() is None
    dev.init_user_profiles()
    assert dev.writes == [1, 2, 3, 4, 5, 0]  # the directory last
    entries = dev.user_directory().entries
    assert [(e.sector, e.enabled, e.flag) for e in entries] == [(n, True, 0) for n in range(1, 6)]
    for n in range(1, 6):
        assert onboard.crc_ok(dev.sectors[n])  # ROM sectors carry no CRC; the copies do
        assert dev.sectors[n][:-2] == dev.sectors[ROM + n][:-2]
    assert dev.current == 1  # it was on ROM profile 0x0101
    assert onboard.Profile.decode(dev.sectors[1]).dpi[:4] == [1200, 2400, 3200, 6400]


def test_a_failed_copy_leaves_the_factory_profiles_in_use():
    dev = MemoryG502(BLANK)
    real = dev._write_once

    def unplugged_at_sector_3(sector, data, sealed):
        if sector == 3:
            raise OSError("the device went away")
        real(sector, data, sealed)
    dev._write_once = unplugged_at_sector_3
    with pytest.raises(OSError):
        dev.init_user_profiles()
    assert dev.user_directory() is None and dev.current == ROM + 1


# The wired G502 X of #15: a save failed with a damaged sector, and the mouse then refused to
# switch to that profile
WIRED_X = json.loads((Path(__file__).parent / "fixtures/onboard-c099-probe.json").read_text())


class FlashG502(G502):
    """0x8100 memory reads and writes, request by request. The next `damaged` writes lose a byte."""

    def __init__(self, damaged=0):
        self.sectors = {int(k, 16): bytes.fromhex(v) for k, v in WIRED_X["sectors"].items()}
        self.damaged, self.writes = damaged, 0
        self._onboard_info = OnboardInfo(1, 4, 1, 5, 2, 11, 16, 255, 0x0A, 0x01)

    def exclusive(self, timeout=10.0):
        return nullcontext()

    def _call(self, feature_id, function, params=b"", **kw):
        assert feature_id == ONBOARD_PROFILES
        params = bytes(params)
        if function == 5:  # memoryRead
            sector, offset = int.from_bytes(params[:2], "big"), int.from_bytes(params[2:4], "big")
            return self.sectors[sector][offset:offset + 16]
        if function == 6:  # memoryAddrWrite
            self.target, self.length, self.buffer = int.from_bytes(params[:2], "big"), int.from_bytes(params[4:6], "big"), b""
        elif function == 7:  # memoryWrite
            self.buffer += params[:16]
        elif function == 8:  # memoryWriteEnd: the firmware checks the CRC of what arrived
            self.writes += 1
            data = self.buffer[:self.length]
            if self.damaged:
                self.damaged -= 1
                data = data[:40] + data[41:] + b"\xff"
            self.sectors[self.target] = data
            if not onboard.crc_ok(data):
                raise HidppError(ERR_HARDWARE, 20, 8)
        return bytes(16)


def edited_profile(dev):
    profile = onboard.Profile.decode(dev.sectors[1])
    profile.dpi[0] = 400
    return profile.encode()


def test_a_sector_that_arrives_damaged_is_sent_again():
    dev = FlashG502(damaged=1)
    new = edited_profile(dev)
    dev.write_sector(1, new)
    assert dev.sectors[1] == new and dev.writes == 2


def test_a_save_that_keeps_failing_puts_the_old_profile_back():
    dev = FlashG502(damaged=3)
    old, new = dev.sectors[1], edited_profile(dev)
    with pytest.raises(IOError, match="arrived damaged at the mouse. Nothing changed"):
        dev.write_sector(1, new)
    assert dev.sectors[1] == old  # still a profile the mouse will switch to


def test_if_the_old_profile_cant_go_back_either_it_says_to_restore_a_backup():
    dev = FlashG502(damaged=6)
    with pytest.raises(IOError, match="restore a backup"):
        dev.write_sector(1, edited_profile(dev))


def test_trace_shows_what_goes_to_and_comes_from_the_mouse(monkeypatch, capsys):
    ours, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    link = hidpp.Hidpp.__new__(hidpp.Hidpp)
    link.path, link.index, link.fd, link.events, link._features = "fake", 0xFF, ours.fileno(), deque(), {0: 0}
    monkeypatch.setattr(hidpp, "TRACE", True)
    reply = bytes([0x11, 0xFF, 0x00, 0x10 | hidpp.SW_ID, 4, 2]).ljust(20, b"\0")
    theirs.send(reply)
    assert link.protocol_version() == (4, 2)
    lines = capsys.readouterr().err.splitlines()
    assert [line.split(" ", 2)[1:] for line in lines] == [
        [">", f"10 ff 00 {0x10 | hidpp.SW_ID:02x} 00 00 5a"],
        ["<", reply.hex(" ")],
    ]
    ours.close(), theirs.close()


def fake_link(index=0xFF):
    ours, theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    link = hidpp.Hidpp.__new__(hidpp.Hidpp)
    link.path, link.index, link.fd, link.events, link._features = "fake", index, ours.fileno(), deque(), {0: 0}
    link._sockets = ours, theirs  # kept open as long as the link
    return link, theirs


def test_a_receiver_that_lost_the_mouse_is_not_a_busy_mouse():
    """#21: an X PLUS plugged into its cable while the app talked to it through its receiver.
    The receiver answers with HID++ 1.0 error 0x08, unknown device; the mouse's own 0x08 is busy."""
    link, theirs = fake_link(index=1)
    theirs.send(bytes([0x10, 1, 0x8F, 11, 0x20 | hidpp.SW_ID, 0x08, 0]))
    with pytest.raises(HidppError, match="unknown device, from the receiver") as e:
        link.request(11, 2, retries=3)
    assert e.value.unreachable and not e.value.means(hidpp.ERR_BUSY)
    theirs.setblocking(False)
    theirs.recv(64)
    with pytest.raises(BlockingIOError):
        theirs.recv(64)  # asked once: a busy mouse is asked again, a lost one isn't


def test_a_busy_mouse_is_asked_again():
    link, theirs = fake_link()
    theirs.send(bytes([0x11, 0xFF, 0xFF, 11, 0x20 | hidpp.SW_ID, hidpp.ERR_BUSY]).ljust(20, b"\0"))
    theirs.send(bytes([0x11, 0xFF, 11, 0x20 | hidpp.SW_ID, 1]).ljust(20, b"\0"))
    assert link.request(11, 2)[0] == 1


def test_the_app_finds_the_mouse_again_once_its_receiver_lost_it(monkeypatch):
    """Through the receiver, then on its cable: the app reopens it instead of asking the receiver
    forever, and says the mouse went away rather than showing an error (#21)."""
    from g502hub.gui import state as state_mod
    opened = []

    class Mouse:
        def __init__(self):
            self.wireless = not opened  # the receiver first, then the cable
            self.closed = False
            opened.append(self)

        def close(self):
            self.closed = True

    def get_mode(dev):
        if dev.wireless:
            raise HidppError(0x08, 11, 2, receiver=True)
        return 1

    monkeypatch.setattr(state_mod, "G502", Mouse)
    worker, results = state_mod._Worker(), []
    worker.finished.connect(lambda callback, result, error: results.append((result, error)))
    worker.run(get_mode, None)
    assert isinstance(results[-1][1], ConnectionError) and opened[0].closed and worker.dev is None
    worker.run(get_mode, None)
    assert results[-1] == (1, None) and not opened[1].wireless



def test_a_mouse_that_refuses_a_request_stays_open(monkeypatch):
    """Through a receiver, the mouse's own "not allowed" means it's there: reopening it after
    every refused request made a DPI drag reconnect over and over (#29)."""
    from g502hub.gui import state as state_mod
    opened = []

    class Mouse:
        wireless = True

        def __init__(self):
            self.closed = False
            opened.append(self)

        def close(self):
            self.closed = True

    def set_dpi(dev):
        raise HidppError(0x05, 9, 6)

    monkeypatch.setattr(state_mod, "G502", Mouse)
    worker, results = state_mod._Worker(), []
    worker.finished.connect(lambda callback, result, error: results.append((result, error)))
    worker.run(set_dpi, None)
    worker.run(set_dpi, None)
    assert len(opened) == 1 and not opened[0].closed and worker.dev is opened[0]
    assert isinstance(results[-1][1], HidppError) and results[-1][1].means(0x05)


def live_dpi_mouse(monkeypatch, tmp_path, refuse):
    from PySide6.QtWidgets import QApplication
    from g502hub import settings
    from g502hub.gui import state as state_mod
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(settings, "PATH", tmp_path / "settings.json")
    sent = []
    dump = json.loads((Path(__file__).parent / "fixtures/onboard-c08b.json").read_text()) | {"current_profile": 1}

    class Mouse(MemoryG502):
        def __init__(self):
            super().__init__(dump)

        name = lambda self: "G502 HERO Gaming Mouse"
        firmware = lambda self: []
        led_zones = lambda self: []
        dpi_ranges = lambda self, sensor=0: [(100, 25600, 50)]
        report_intervals = lambda self: [1, 2, 4, 8]

        def set_dpi(self, dpi, sensor=0, dpi_y=None):
            sent.append(dpi)
            if refuse:
                raise HidppError(0x05, 9, 6)  # the G502 X LIGHTSPEED's 0x2202 in onboard mode

    monkeypatch.setattr(state_mod, "G502", Mouse)
    mouse = state_mod.MouseState()
    statuses = []
    mouse.status.connect(lambda kind, text: statuses.append(text))
    mouse.load()
    mouse.bridge.wait_idle()
    QApplication.processEvents()
    if not mouse.connected:
        mouse.shutdown()
        raise AssertionError(statuses)
    return mouse, sent


def settle(mouse, ms=300):
    import time
    from PySide6.QtCore import QCoreApplication
    deadline = time.monotonic() + ms / 1000
    while time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(0.005)
    mouse.bridge.wait_idle()
    QCoreApplication.processEvents()


def test_a_dpi_drag_sends_a_few_values_and_ends_on_the_last(monkeypatch, tmp_path):
    mouse, sent = live_dpi_mouse(monkeypatch, tmp_path, refuse=False)
    try:
        for dpi in range(800, 2050, 50):  # one drag: 25 moves at once
            mouse.preview_dpi(dpi)
        settle(mouse)
        assert 1 <= len(sent) <= 3 and sent[-1] == 2000
        mouse.preview_dpi(2400)  # still live afterwards
        settle(mouse)
        assert sent[-1] == 2400
    finally:
        mouse.shutdown()


def test_live_dpi_stops_once_the_mouse_refuses_it(monkeypatch, tmp_path):
    """#29: the mouse says "not allowed" in onboard mode; the DPI then applies when it's saved."""
    mouse, sent = live_dpi_mouse(monkeypatch, tmp_path, refuse=True)
    try:
        for dpi in range(800, 2050, 50):
            mouse.preview_dpi(dpi)
        settle(mouse)
        assert len(sent) == 1
        mouse.preview_dpi(2400)
        settle(mouse)
        assert len(sent) == 1 and mouse.connected
        mouse.load()  # asked again on the next connection
        mouse.bridge.wait_idle()
        settle(mouse, 50)
        mouse.preview_dpi(2400)
        settle(mouse)
        assert len(sent) == 2
    finally:
        mouse.shutdown()

def test_cli_bind_works_on_a_mouse_g_hub_never_set_up(monkeypatch, capsys):
    monkeypatch.setattr(cli.backup, "dump", lambda dev: {})
    monkeypatch.setattr(cli.backup, "save", lambda data, path=None: "/backups/x.json")
    dev = MemoryG502(BLANK)
    cli.cmd_bind(dev, SimpleNamespace(slot=1, button="g6", action="left", gshift=False))
    assert dev.writes[:6] == [1, 2, 3, 4, 5, 0] and 1 in dev.writes[6:]
    assert dev.read_profile(1).buttons[cli.button_slot("g6")] == onboard.Binding.parse("left")
    assert "copied the factory profiles" in capsys.readouterr().out


def test_the_app_copies_them_when_it_connects(monkeypatch, tmp_path):
    from PySide6.QtWidgets import QApplication
    from g502hub import settings
    from g502hub.gui import state as state_mod
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(settings, "PATH", tmp_path / "settings.json")
    saved = []
    monkeypatch.setattr(state_mod.backup, "dump", lambda dev: dict(dev.sectors))
    monkeypatch.setattr(state_mod.backup, "save", lambda data, path=None: saved.append(data))

    class Mouse(MemoryG502):
        def __init__(self):
            super().__init__(BLANK)

        name = lambda self: "G502 HERO Gaming Mouse"
        firmware = lambda self: []
        led_zones = lambda self: []
        dpi_ranges = lambda self, sensor=0: [(100, 25600, 50)]
        report_intervals = lambda self: [1, 2, 4, 8]
    monkeypatch.setattr(state_mod, "G502", Mouse)
    mouse = state_mod.MouseState()
    statuses = []
    mouse.status.connect(lambda kind, text: statuses.append(text))
    mouse.load()
    mouse.bridge.wait_idle()
    QApplication.processEvents()
    try:
        assert mouse.connected and [e.sector for e in mouse.directory.entries] == [1, 2, 3, 4, 5]
        assert mouse.active_slot == 1 and mouse._backed_up
        assert len(saved) == 1 and saved[0][0] == b"\xff" * 255  # the backup holds the erased area
        assert "Copied the factory profiles" in statuses[-1]
    finally:
        mouse.shutdown()


def test_exclusive_lock_fallback_avoids_qt_socket_collision(monkeypatch, tmp_path):
    """Without XDG_RUNTIME_DIR, the lock dir must not collide with QLocalServer's /tmp/g502-hub-{uid} socket."""
    import os
    from g502hub import device
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    monkeypatch.setattr(device.tempfile, "gettempdir", lambda: str(tmp_path))
    qt_socket = tmp_path / f"g502-hub-{os.getuid()}"
    qt_socket.write_text("socket")  # simulates the running GUI's QLocalServer file
    dev = G502.__new__(G502)
    dev._lock_fd, dev._lock_depth = None, 0
    try:
        with dev.exclusive():
            assert (tmp_path / f"g502-hub-lock-{os.getuid()}" / "g502-hub.lock").exists()
    finally:
        if dev._lock_fd is not None:
            os.close(dev._lock_fd)


def test_format_10_factory_profiles_copy_and_cli_piecewise_dpi(monkeypatch, capsys):
    fmt10 = json.loads((Path(__file__).parent / "fixtures/onboard-c098-fmt10.json").read_text())
    monkeypatch.setattr(cli.backup, "dump", lambda dev: {})
    monkeypatch.setattr(cli.backup, "save", lambda data, path=None: "/backups/fmt10.json")
    ranges = [
        (100, 200, 1), (200, 500, 2), (500, 1000, 5), (1000, 2000, 10),
        (2000, 5000, 20), (5000, 10000, 50), (10000, 20000, 100),
        (20000, 32000, 125), (32000, 44000, 200),
    ]

    class Format10Mouse(MemoryG502):
        def __init__(self):
            super().__init__(fmt10)
            self.product_id = 0xC098
            self.path = "/dev/hidraw3"
            self._onboard_info = OnboardInfo(1, 10, 1, 5, 2, 11, 16, 255, 0x0A, 0x04)

        name = lambda self: "G502 X LIGHTSPEED"
        firmware = lambda self: [(1, "BL1 48.01.B0019"), (0, "MPM 30.01.B0019")]
        led_zones = lambda self: []
        dpi_ranges = lambda self, sensor=0: list(ranges)
        get_dpi = lambda self, sensor=0: 1600
        report_intervals = lambda self: [1, 2, 4, 8]
        get_report_interval = lambda self: 1
        features = lambda self: [(7, 0x2202, 0, 0), (12, 0x8061, 0, 0), (6, 0x1004, 0, 5)]

    dev = Format10Mouse()
    cli.cmd_info(dev, SimpleNamespace(features=True))
    out = capsys.readouterr().out
    assert "profile format 10" in out
    assert "100-200 step 1" in out and "32000-44000 step 200" in out
    assert "ExtendedAdjustableDpi" in out and "ExtendedAdjustableReportRate" in out and "UnifiedBattery" in out

    # Valid piecewise DPI values across segments (including 150 and 44000) copy ROM profiles and save cleanly
    cli.cmd_set(dev, SimpleNamespace(slot=1, rate=500, dpi="150,800,1600,25625,44000",
                                     default=None, shift=None, name=None, default_name=False, angle_snapping=None))
    assert dev.writes[:3] == [1, 2, 0]  # 2 ROM profiles copied, directory last
    assert dev.read_profile(1).dpi == [150, 800, 1600, 25625, 44000]
    assert dev.read_profile(1).report_interval_ms == 2

    # Invalid piecewise DPI values are rejected with nearest valid hint
    with pytest.raises(ValueError, match="nearest valid: 25625"):
        cli.cmd_set(dev, SimpleNamespace(slot=1, rate=None, dpi="25600",
                                         default=None, shift=None, name=None, default_name=False, angle_snapping=None))
    with pytest.raises(ValueError, match="nearest valid: 200"):
        cli.cmd_set(dev, SimpleNamespace(slot=1, rate=None, dpi="201",
                                         default=None, shift=None, name=None, default_name=False, angle_snapping=None))

    # Single-range 0x2201 error message keeps the explicit lo-hi step format
    hero = MemoryG502(BLANK)
    hero.dpi_ranges = lambda sensor=0: [(100, 25600, 50)]
    with pytest.raises(ValueError, match="DPI 825 must be 100-25600 in steps of 50"):
        cli.cmd_set(hero, SimpleNamespace(slot=1, rate=None, dpi="825",
                                          default=None, shift=None, name=None, default_name=False, angle_snapping=None))


def test_app_loads_piecewise_dpi_ranges(monkeypatch, tmp_path):
    from PySide6.QtWidgets import QApplication
    from g502hub import settings
    from g502hub.gui import state as state_mod
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(settings, "PATH", tmp_path / "settings.json")
    monkeypatch.setattr(state_mod.backup, "dump", lambda dev: dict(dev.sectors))
    monkeypatch.setattr(state_mod.backup, "save", lambda data, path=None: None)
    fmt10 = json.loads((Path(__file__).parent / "fixtures/onboard-c098-fmt10.json").read_text())
    ranges = [(100, 200, 1), (200, 500, 2), (32000, 44000, 200)]

    class Mouse(MemoryG502):
        def __init__(self):
            super().__init__(fmt10)
            self.product_id = 0xC098
            self._onboard_info = OnboardInfo(1, 10, 1, 5, 2, 11, 16, 255, 0x0A, 0x04)

        name = lambda self: "G502 X LIGHTSPEED"
        firmware = lambda self: []
        led_zones = lambda self: []
        dpi_ranges = lambda self, sensor=0: list(ranges)
        report_intervals = lambda self: [1, 2, 4, 8]

    monkeypatch.setattr(state_mod, "G502", Mouse)
    mouse = state_mod.MouseState()
    mouse.load()
    mouse.bridge.wait_idle()
    QApplication.processEvents()
    try:
        assert mouse.connected and mouse.dpi_ranges == ranges and mouse.dpi_range == (100, 44000, 1)
        assert [e.sector for e in mouse.directory.entries] == [1, 2]
    finally:
        mouse.shutdown()


def test_cli_show_handles_mouse_without_led_zones(capsys):
    fmt10 = json.loads((Path(__file__).parent / "fixtures/onboard-c098-fmt10.json").read_text())
    dev = MemoryG502(fmt10)
    dev.product_id = 0xC098
    dev.led_zones = lambda: []
    cli.cmd_show(dev, SimpleNamespace(slot=1, raw=False))
    out = capsys.readouterr().out
    assert "G6 sniper" in out and "lighting " not in out
    assert cli.zone_label(dev, 0) == "zone 0"
