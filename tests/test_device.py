"""G502 device logic against a fake mouse (no hardware)."""

import json
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest

from g502hub import cli, onboard
from g502hub.device import G502, MODE_HOST, MODE_ONBOARD, ROM, OnboardInfo
from g502hub.hidpp import HidppError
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
        dpi_range = lambda self: (100, 25600, 50)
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
