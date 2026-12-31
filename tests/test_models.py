"""The models besides the HERO: the Proteus Spectrum (#7: 256-byte sectors, 3 slots) and the G502 X
LIGHTSPEED (#6, #14: format 3, receivers, battery, no lights, its own button order)."""

import json
import os
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtWidgets import QApplication

from g502hub import device, onboard, sharing
from g502hub.device import DeviceNotFound, OnboardInfo

PROTEUS = json.loads((Path(__file__).parent / "fixtures/onboard-c332-probe.json").read_text())
SECTORS = {int(k, 16): bytes.fromhex(v) for k, v in PROTEUS["sectors"].items()}
HERO = json.loads((Path(__file__).parent / "fixtures/onboard-c08b.json").read_text())


CABLE, RECEIVER = "usb-0000:00:14.0-1/input1", "usb-0000:00:14.0-2/input2"


@pytest.mark.parametrize("nodes, found", [
    ([("/dev/hidraw4", 0xC332, CABLE)], ("/dev/hidraw4", 0xC332, 0xFF)),
    ([("/dev/hidraw4", 0xC332, CABLE), ("/dev/hidraw1", 0xC08B, CABLE)], ("/dev/hidraw1", 0xC08B, 0xFF)),
    # The G502 X on its cable, and through its receiver: the kernel's node for the mouse
    ([("/dev/hidraw3", 0xC098, CABLE)], ("/dev/hidraw3", 0xC098, 0xFF)),
    ([("/dev/hidraw2", 0xC547, RECEIVER), ("/dev/hidraw5", 0x409F, RECEIVER + ":2")], ("/dev/hidraw5", 0x409F, 2)),
    # The wired-only G502 X (#15) and the first G502, the Proteus Core (#16)
    ([("/dev/hidraw8", 0xC099, CABLE)], ("/dev/hidraw8", 0xC099, 0xFF)),
    ([("/dev/hidraw2", 0xC07D, CABLE)], ("/dev/hidraw2", 0xC07D, 0xFF)),
    # The G502 LIGHTSPEED on its cable, and its own node behind its receiver (#22)
    ([("/dev/hidraw9", 0xC08D, CABLE)], ("/dev/hidraw9", 0xC08D, 0xFF)),
    ([("/dev/hidraw4", 0xC53A, RECEIVER), ("/dev/hidraw5", 0x407F, RECEIVER + ":1")], ("/dev/hidraw5", 0x407F, 1)),
    # ... and behind the c539 receiver it comes with (#9, #31)
    ([("/dev/hidraw4", 0xC539, RECEIVER), ("/dev/hidraw5", 0x407F, RECEIVER + ":1")], ("/dev/hidraw5", 0x407F, 1)),
    # The G502 X PLUS on its cable, and its own node behind the receiver (#19)
    ([("/dev/hidraw9", 0xC095, CABLE)], ("/dev/hidraw9", 0xC095, 0xFF)),
    ([("/dev/hidraw2", 0xC547, RECEIVER), ("/dev/hidraw3", 0x4099, RECEIVER + ":1")], ("/dev/hidraw3", 0x4099, 1)),
    # Behind a POWERPLAY mousepad, next to the pad's own node (#14)
    ([("/dev/hidraw3", 0xC53A, RECEIVER), ("/dev/hidraw7", 0x409F, RECEIVER + ":1"),
      ("/dev/hidraw8", 0x405F, RECEIVER + ":7")], ("/dev/hidraw7", 0x409F, 1)),
])
def test_each_model_is_found(monkeypatch, nodes, found):
    monkeypatch.setattr(device, "hidpp_nodes", lambda vid: nodes)
    assert device.find_mouse() == found


@pytest.mark.parametrize("receiver", [0xC547, 0xC53A])
def test_a_receiver_without_a_node_for_the_mouse(monkeypatch, receiver):
    monkeypatch.setattr(device, "hidpp_nodes", lambda vid: [("/dev/hidraw2", receiver, RECEIVER)])
    monkeypatch.setattr(device, "paired_index", lambda path, names: 3 if "G502 X LIGHTSPEED" in names else None)
    assert device.find_mouse() == ("/dev/hidraw2", receiver, 3)
    assert device.RECEIVERS[receiver]["G502 X LIGHTSPEED"] is device.X_LIGHTSPEED


@pytest.mark.parametrize("receiver, name, model, device_id", [
    (0xC547, b"G502 X PLUS", "G502 X PLUS", "046d:c095"),  # the X LIGHTSPEED's receiver (#19)
    # A POWERPLAY's or LIGHTSPEED receiver, which the G502 LIGHTSPEED also pairs with: it calls
    # itself by a longer name than the app shows (#22)
    (0xC53A, b"G502 LIGHTSPEED Wireless Gaming Mouse", "G502 LIGHTSPEED", "046d:c08d"),
    (0xC539, b"G502 LIGHTSPEED Wireless Gaming Mouse", "G502 LIGHTSPEED", "046d:c08d"),  # #9, #31
])
def test_mice_that_share_a_receiver_are_told_apart_by_name(monkeypatch, receiver, name, model, device_id):
    class Paired(FakeHidpp):
        def request(self, idx, fn, params=b"", **kw):
            if (idx, fn) == (5, 0):  # DeviceName: getCount
                return bytes([len(name)]).ljust(16, b"\0")
            return name[params[0]:params[0] + 16].ljust(16, b"\0")
    monkeypatch.setattr(device, "Hidpp", Paired)
    monkeypatch.setattr(Paired, "feature_index", lambda self, fid: {0x0000: 0, 0x0005: 5}.get(fid))
    dev = device.G502("/dev/hidraw2", receiver, 3)
    assert (dev.model, dev.device_id) == (model, device_id)


def test_no_supported_mouse(monkeypatch):
    monkeypatch.setattr(device, "hidpp_nodes", lambda vid: [("/dev/hidraw2", 0xC547, RECEIVER)])
    monkeypatch.setattr(device, "paired_index", lambda path, names: None)
    with pytest.raises(DeviceNotFound):
        device.find_mouse()


def test_proteus_profiles_read_and_write_like_the_hero():
    entries = onboard.Directory.decode(SECTORS[0x0000]).entries
    assert [(e.sector, e.enabled) for e in entries] == [(1, True), (2, True), (3, True)]
    profile = onboard.Profile.decode(SECTORS[0x0001])
    assert profile.dpi[:4] == [1000, 2000, 3000, 4000] and profile.name == "Perfil 1"
    assert profile.encode() == SECTORS[0x0001]  # unchanged, byte for byte
    profile.dpi[0] = 800
    data = profile.encode()
    assert len(data) == 256 and onboard.crc_ok(data)
    assert data[:-2] != SECTORS[0x0001][:-2] and onboard.Profile.decode(data).dpi[0] == 800


def test_profile_files_stay_with_their_model():
    proteus = onboard.Profile.decode(SECTORS[0x0001])
    text = sharing.export(proteus, "046d:c332")
    loaded, _ = sharing.load(text, "046d:c332", 256)
    assert loaded.encode() == proteus.encode()
    with pytest.raises(sharing.ShareError, match="another mouse"):
        sharing.load(text)  # into a HERO
    hero = onboard.Profile.decode(bytes.fromhex(HERO["sectors"]["0x0001"]))
    with pytest.raises(sharing.ShareError):
        sharing.load(sharing.export(hero), "046d:c332", 256)


def three_slot_state():
    directory = onboard.Directory.decode(SECTORS[0x0000])
    profile = onboard.Profile.decode(SECTORS[0x0001])
    return MagicMock(connected=True, firmware=[], name="G502 Proteus Spectrum", directory=directory,
                     profiles=[profile] * 3, active_slot=1, device_id="046d:c332",
                     info=OnboardInfo(1, 2, 1, 3, 3, 11, 16, 256, 0x0A, 0x01),
                     profile=lambda slot: profile)


def test_pages_only_offer_the_slots_the_mouse_has():
    from g502hub.gui.pages.games import GamesPage
    from g502hub.gui.pages.profiles import ProfilesPage
    QApplication.instance() or QApplication([])
    state = three_slot_state()
    page = ProfilesPage(state, MagicMock(), MagicMock())
    page.refresh()
    assert [card.isHidden() for card in page.cards] == [False, False, False, True, True]
    assert {o: a.isVisible() for o, a in page.cards[0].copy_actions.items()} == {2: True, 3: True, 4: False, 5: False}
    games = GamesPage(state, MagicMock(), MagicMock(), MagicMock(seen_media=[], seen_apps=[], rules=[]))
    games.slot_names()
    shown = [v for i, v in enumerate(games.slot.values) if not games.slot.view().isRowHidden(i)]
    assert shown == [None, 1, 2, 3]


def test_a_rule_for_a_missing_slot_does_nothing():
    from g502hub.gui.state import MouseState
    state = MagicMock(directory=onboard.Directory.decode(SECTORS[0x0000]))
    MouseState.activate(state, 5)
    assert not state.flush.called


# ------------------------------------------------------------ G502 X LIGHTSPEED (#6)

X = json.loads((Path(__file__).parent / "fixtures/onboard-c098-probe.json").read_text())
X_SECTORS = {int(k, 16): bytes.fromhex(v) for k, v in X["sectors"].items()}
X_FMT10 = json.loads((Path(__file__).parent / "fixtures/onboard-c098-fmt10.json").read_text())
X_FMT10_SECTORS = {int(k, 16): bytes.fromhex(v) for k, v in X_FMT10["sectors"].items()}


class FakeHidpp:
    """Answers through a receiver like the G502 X: no RGB, a Unified Battery."""

    def __init__(self, path, index=0xFF, asleep=False):
        self.path, self.index, self.asleep, self.closed = path, index, asleep, False
        self.features = {0x0000: 0, 0x1004: 4, 0x8100: 9}

    def protocol_version(self, **kw):
        if self.asleep:
            raise TimeoutError("no reply")
        return 4, 2

    def feature_index(self, fid):
        return self.features.get(fid)

    def request(self, idx, fn, params=b"", **kw):
        assert (idx, fn) == (4, 1)  # getStatus
        return bytes([62, 0x08, 1, 1]).ljust(16, b"\0")

    def close(self):
        self.closed = True


def test_x_through_its_receiver(monkeypatch):
    monkeypatch.setattr(device, "Hidpp", FakeHidpp)
    dev = device.G502("/dev/hidraw5", 0x409F, 2)
    assert (dev.model, dev.device_id, dev.wireless) == ("G502 X LIGHTSPEED", "046d:c098", True)
    assert dev.hidpp.index == 2
    assert dev.led_zones() == [] and dev.battery() == (62, True)
    assert device.G502("/dev/hidraw3", 0xC098).device_id == "046d:c098"  # same profiles on its cable
    assert device.G502("/dev/hidraw2", 0xC547, 1).model == "G502 X LIGHTSPEED"  # through the receiver's node


def test_x_asleep(monkeypatch):
    made = []
    monkeypatch.setattr(device, "Hidpp", lambda path, index: made.append(FakeHidpp(path, index, asleep=True)) or made[-1])
    with pytest.raises(device.DeviceAsleep, match="G502 X LIGHTSPEED is asleep"):
        device.G502("/dev/hidraw5", 0x409F, 1)
    assert made[0].closed


class NodeHidpp(FakeHidpp):
    """Holds a real file open for its node. Request number `fails_at` ends with `error`."""
    error, fails_at = None, 0

    def __init__(self, path, index=0xFF):
        super().__init__(path, index)
        self.features[0x0005] = 5
        self.fd, self.asked = os.open(path, os.O_RDWR), 0

    def _answer(self, reply):
        self.asked += 1
        if self.error is not None and self.asked == self.fails_at:
            raise self.error
        return reply

    def protocol_version(self, **kw):
        return self._answer((4, 2))

    def request(self, idx, fn, params=b"", **kw):
        name = b"G502 X PLUS"
        return self._answer(bytes([len(name)]).ljust(16, b"\0") if fn == 0 else name[params[0]:].ljust(16, b"\0"))

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None


GONE = OSError(19, "No such device")


@pytest.mark.parametrize("node, error, fails_at, raises", [
    ((0xC098,), None, 0, None),  # on its cable
    ((0x409F, 1), None, 0, None),  # and through a receiver
    ((0xC547, 1), None, 0, None),  # which several models pair with, so its name is read
    ((0x409F, 1), TimeoutError("no reply"), 1, device.DeviceAsleep),
    ((0x409F, 1), GONE, 1, OSError),  # still listed, and opens, but the mouse behind it is gone
    ((0xC547, 1), GONE, 2, OSError),
])
def test_reconnecting_leaves_no_file_open(monkeypatch, tmp_path, node, error, fails_at, raises):
    """The window makes a new G502 each time the mouse comes back: whatever one leaves open adds up
    until the app can't open anything any more."""
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(device, "Hidpp", NodeHidpp)
    monkeypatch.setattr(NodeHidpp, "error", error)
    monkeypatch.setattr(NodeHidpp, "fails_at", fails_at)
    path = tmp_path / "hidraw5"
    path.touch()

    def still_open():
        """The names of the files in tmp_path this process has open: the node's and the lock's."""
        links = []
        for fd in os.listdir("/proc/self/fd"):
            try:
                links.append(os.readlink(f"/proc/self/fd/{fd}"))
            except OSError:
                pass  # the one that listed them
        return [os.path.basename(link) for link in links if link.startswith(f"{tmp_path}/")]
    for _ in range(50):
        if raises:
            with pytest.raises(raises) as e:
                device.G502(str(path), *node)
            assert (e.type is device.DeviceAsleep) == (raises is device.DeviceAsleep)
            continue
        dev = device.G502(str(path), *node)
        with dev.exclusive(), dev.exclusive():
            assert sorted(still_open())[:2] == ["g502-hub.lock", "hidraw5"]
        dev.close()
    assert still_open() == []


def test_closing_the_mouse_in_the_middle_of_a_sequence(monkeypatch, tmp_path):
    """The lock goes with the mouse, so another program can have it, and the sequence still ends well."""
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(device, "Hidpp", FakeHidpp)
    dev, other = device.G502("/dev/hidraw3", 0xC098), device.G502("/dev/hidraw3", 0xC098)
    with dev.exclusive():
        with pytest.raises(IOError, match="another program is busy"):
            with other.exclusive(timeout=0):
                pass
        dev.close()
        with other.exclusive(timeout=0):
            pass
    dev.close()  # twice does no harm
    with other.exclusive(timeout=0):
        pass
    other.close()


def test_x_memory_reads_and_writes_like_the_hero():
    directory = onboard.Directory.decode(X_SECTORS[0x0000])
    assert [(e.sector, e.enabled) for e in directory.entries] == [(1, True), (2, True), (3, False), (4, False), (5, False)]
    assert directory.encode(255) == X_SECTORS[0x0000]
    profile = onboard.Profile.decode(X_SECTORS[0x0001])
    assert profile.encode() == X_SECTORS[0x0001]
    # G HUB's placeholder name shows as no name; the bytes stay unless the name is edited
    assert profile.name == "PROFILE_NAME_DEFAULT" and profile.label is None
    # Its scroll wheel bindings sit after the 11 buttons and are kept
    assert [(b.function, b.arg) for b in profile.buttons[11:13]] == [(0x10, 0), (0x11, 0)]


def test_x_format_10_rom_memory_reads_and_writes_like_the_hero():
    """Newer G502 X LIGHTSPEED firmware (MPM 30.01.B0019) uses profile format 10 with the same layout."""
    info = bytes.fromhex(X_FMT10["description"])
    assert (info[1], info[3], info[4], info[5], int.from_bytes(info[7:9], "big")) == (10, 5, 2, 11, 255)
    assert onboard.Directory.decode(X_FMT10_SECTORS[0x0000]) is None
    rom_dir = onboard.Directory.decode(X_FMT10_SECTORS[0x0100])
    assert [(e.sector, e.enabled) for e in rom_dir.entries] == [(0x0101, True), (0x0102, True)]
    assert rom_dir.encode(255)[:-2] == X_FMT10_SECTORS[0x0100][:-2]
    p1 = onboard.Profile.decode(X_FMT10_SECTORS[0x0101])
    p2 = onboard.Profile.decode(X_FMT10_SECTORS[0x0102])
    assert p1.encode()[:-2] == X_FMT10_SECTORS[0x0101][:-2]
    assert p2.encode()[:-2] == X_FMT10_SECTORS[0x0102][:-2]
    assert p1.report_rate_hz == 1000 and p2.report_rate_hz == 500
    assert p1.dpi == [800, 1200, 1600, 2400, 3200] and p1.default_dpi_index == 2
    pos = device.X_LIGHTSPEED.positions
    assert p1.buttons[pos.index(4)] == onboard.MouseButton(mask=0x10)  # forward
    assert p1.buttons[pos.index(5)] == onboard.Special(0x07, arg=0, reserved=0)  # sniper / dpi-shift
    assert p2.buttons[pos.index(5)] == onboard.Special(0x0B, arg=0, reserved=0)  # gshift
    assert p2.gshift[pos.index(2)].describe() == "key ctrl+t"
    assert [(b.function, b.arg) for b in p2.buttons[11:13]] == [(0x10, 0), (0x11, 0)]


class ExtendedHidpp(FakeHidpp):
    """Fake G502 X LIGHTSPEED on MPM 30.01.B0019: 0x2202 ExtendedAdjustableDpi + 0x8061 ExtendedAdjustableReportRate."""

    DPI_PAGES = [
        bytes.fromhex("00 00 00 00 64 e0 01 00 c8 e0 02 01 f4 e0 05 03"),
        bytes.fromhex("00 00 01 e8 e0 0a 07 d0 e0 14 13 88 e0 32 27 10"),
        bytes.fromhex("00 00 02 e0 64 4e 20 e0 7d 7d 00 e0 c8 ab e0 00"),
        bytes.fromhex("00 00 03 00 00 00 00 00 00 00 00 00 00 00 00 00"),
    ]

    def __init__(self, path, index=0xFF, *, dpi_caps=0x0D, dpi_params=None, rate_mask=0x000F, rate_idx=3):
        super().__init__(path, index)
        self.features = {0x0000: 0, 0x1004: 6, 0x2202: 7, 0x8100: 10, 0x8061: 12}
        self.dpi_caps = dpi_caps
        self.dpi_params = dpi_params or bytes.fromhex("00 06 40 06 40 06 40 ff ff 00")
        self.rate_mask = rate_mask
        self.rate_idx = rate_idx
        self.calls = []

    def request(self, idx, fn, params=b"", **kw):
        params = bytes(params)
        self.calls.append((idx, fn, params))
        if idx == 7:  # 0x2202 ExtendedAdjustableDpi
            if fn == 0:
                return bytes([1]).ljust(16, b"\0")
            if fn == 1:
                return bytes([params[0], 5, self.dpi_caps]).ljust(16, b"\0")
            if fn == 2:
                return self.DPI_PAGES[params[2]]
            if fn == 5:
                return self.dpi_params.ljust(16, b"\0")
            if fn == 6:
                return bytes(16)
        if idx == 12:  # 0x8061 ExtendedAdjustableReportRate
            if fn == 0:
                return self.rate_mask.to_bytes(2, "big").ljust(16, b"\0")
            if fn == 1:
                return self.rate_mask.to_bytes(2, "big").ljust(16, b"\0")
            if fn == 2:
                return bytes([self.rate_idx]).ljust(16, b"\0")
            if fn == 3:
                self.rate_idx = params[0]
                return bytes(16)
        return super().request(idx, fn, params, **kw)


def test_extended_dpi_0x2202_ranges_get_and_set(monkeypatch):
    fake = ExtendedHidpp("/dev/hidraw3")
    monkeypatch.setattr(device, "Hidpp", lambda path, index=0xFF: fake)
    dev = device.G502("/dev/hidraw3", 0xC098)
    expected = [
        (100, 200, 1), (200, 500, 2), (500, 1000, 5), (1000, 2000, 10),
        (2000, 5000, 20), (5000, 10000, 50), (10000, 20000, 100),
        (20000, 32000, 125), (32000, 44000, 200),
    ]
    assert dev.dpi_ranges() == expected
    assert dev.dpi_range() == (100, 44000, 1)
    # Cached: page reads ran only once across dpi_ranges() and dpi_range()
    assert [c for c in fake.calls if c[:2] == (7, 2)] == [(7, 2, bytes([0, 0, p])) for p in range(4)]

    assert dev.get_dpi() == 1600
    # Fallback to defX when dpiX is 0
    fake.dpi_params = bytes.fromhex("00 00 00 0c 80 00 00 ff ff 00")
    assert dev.get_dpi() == 3200

    # Separate Y supported (bit 0), LOD not supported (bit 1 clear): sends dpi for both X and Y, lod 0
    fake.calls.clear()
    dev.set_dpi(2400)
    assert (7, 6, bytes([0]) + (2400).to_bytes(2, "big") + (2400).to_bytes(2, "big") + b"\x00") in fake.calls
    assert not any(c[:2] == (7, 5) for c in fake.calls)  # no LOD read needed
    dev.set_dpi(1600, dpi_y=2000)
    assert (7, 6, bytes([0]) + (1600).to_bytes(2, "big") + (2000).to_bytes(2, "big") + b"\x00") in fake.calls

    # When LOD is supported (bit 1) and separate Y is not (bit 0 clear): preserves current LOD and sends 0 for Y
    lod_fake = ExtendedHidpp("/dev/hidraw3", dpi_caps=0x02,
                             dpi_params=bytes.fromhex("00 06 40 06 40 00 00 00 00 02"))
    monkeypatch.setattr(device, "Hidpp", lambda path, index=0xFF: lod_fake)
    dev_lod = device.G502("/dev/hidraw3", 0xC098)
    dev_lod.set_dpi(3200)
    assert (7, 5, b"\x00") in lod_fake.calls
    assert (7, 6, bytes([0]) + (3200).to_bytes(2, "big") + b"\x00\x00\x02") in lod_fake.calls


def test_extended_report_rate_0x8061(monkeypatch):
    fake = ExtendedHidpp("/dev/hidraw3", rate_mask=0x000F, rate_idx=3)
    monkeypatch.setattr(device, "Hidpp", lambda path, index=0xFF: fake)
    dev = device.G502("/dev/hidraw3", 0xC098)
    assert dev.report_intervals() == [1, 2, 4, 8]
    assert dev.report_rates_hz() == [1000, 500, 250, 125]
    for idx, (ms, hz) in enumerate([(8, 125), (4, 250), (2, 500), (1, 1000)]):
        fake.rate_idx = idx
        assert dev.get_report_interval() == ms
        assert dev.get_report_rate_hz() == hz
        dev.set_report_interval(ms)
        assert fake.calls[-1] == (12, 3, bytes([idx]))
    with pytest.raises(ValueError, match="unsupported report interval"):
        dev.set_report_interval(3)
    # Sub-ms and unknown rates do not crash
    fake.rate_mask = 0x007F
    assert dev.report_intervals() == [1, 2, 4, 8]
    assert dev.report_rates_hz() == [8000, 4000, 2000, 1000, 500, 250, 125]
    fake.rate_idx = 4
    assert dev.get_report_interval() == 0.5 and dev.get_report_rate_hz() == 2000
    fake.rate_idx = 9
    assert dev.get_report_interval() is None and dev.get_report_rate_hz() is None


X_WIRED = json.loads((Path(__file__).parent / "fixtures/onboard-c099-probe.json").read_text())
X_WIRED_SECTORS = {int(k, 16): bytes.fromhex(v) for k, v in X_WIRED["sectors"].items()}


def test_wired_x_memory_reads_and_writes_like_the_hero():
    """#15: profile format 4 has the same layout as 2 and 3."""
    info = bytes.fromhex(X_WIRED["description"])
    assert (info[1], info[3], info[4], info[10]) == (4, 5, 2, 0x01)  # format 4, 5 + 2 ROM profiles, corded
    directory = onboard.Directory.decode(X_WIRED_SECTORS[0x0000])
    assert [(e.sector, e.enabled) for e in directory.entries] == [(1, True), (2, True), (3, False), (4, False), (5, False)]
    assert directory.encode(255) == X_WIRED_SECTORS[0x0000]
    profile = onboard.Profile.decode(X_WIRED_SECTORS[0x0001])
    assert profile.encode() == X_WIRED_SECTORS[0x0001]
    assert profile.dpi == [800, 1200, 1600, 2400, 3200]
    # The owner's button test matches the X LIGHTSPEED's; his defaults agree (the rest are his own)
    pos = device.X_WIRED.positions
    assert pos == device.X_LIGHTSPEED.positions
    assert profile.buttons[pos.index(4)] == onboard.MouseButton(mask=0x10)  # forward
    assert [profile.buttons[pos.index(n)].function for n in (10, 9)] == [0x01, 0x02]  # tilt left, right


def test_wired_x(monkeypatch):
    class Wired(FakeHidpp):
        def __init__(self, path, index=0xFF):
            super().__init__(path, index)
            self.features = {0x0000: 0, 0x8100: 20}
    monkeypatch.setattr(device, "Hidpp", Wired)
    dev = device.G502("/dev/hidraw8", 0xC099)
    assert (dev.model, dev.device_id, dev.wireless) == ("G502 X", "046d:c099", False)
    assert dev.led_zones() == [] and dev.battery() is None and dev.info.photo == "x"


X_PLUS = json.loads((Path(__file__).parent / "fixtures/onboard-c095-probe.json").read_text())
X_PLUS_SECTORS = {int(k, 16): bytes.fromhex(v) for k, v in X_PLUS["sectors"].items()}


def test_x_plus_memory_reads_and_writes_like_the_hero():
    """#19: profile format 5 has the same layout too. G HUB never set this one up: it runs its
    factory profile, which the app copies into the user area first (#12)."""
    info = bytes.fromhex(X_PLUS["description"])
    assert (info[1], info[3], info[4], info[10]) == (5, 5, 2, 0x04)  # format 5, 5 + 2 ROM profiles
    assert onboard.Directory.decode(X_PLUS_SECTORS[0x0000]) is None
    factory = X_PLUS_SECTORS[device.ROM + 1]
    profile = onboard.Profile.decode(factory)
    assert profile.encode()[:-2] == factory[:-2]  # ROM sectors carry no CRC; the copy gets one
    assert profile.dpi == [800, 1200, 1600, 2400, 3200]
    # Its factory bindings are the HERO's, through the X's slot order
    hero = json.loads((Path(__file__).parent / "fixtures/onboard-c08b-blank.json").read_text())
    hero = onboard.Profile.decode(bytes.fromhex(hero["sectors"]["0x0101"]))
    for slot, spot in enumerate(device.X_PLUS.positions):
        mine, theirs = profile.buttons[slot], hero.buttons[spot]
        assert type(mine) is type(theirs) and getattr(mine, "mask", None) == getattr(theirs, "mask", None)
        assert getattr(mine, "function", None) == getattr(theirs, "function", None)


def test_a_second_x_plus_set_up_by_g_hub_reads_and_writes_byte_for_byte():
    """#21: its user profile and directory, from its cable."""
    plus = json.loads((Path(__file__).parent / "fixtures/onboard-c095-probe-21.json").read_text())
    sectors = {int(k, 16): bytes.fromhex(v) for k, v in plus["sectors"].items()}
    directory = onboard.Directory.decode(sectors[0x0000])
    assert [(e.sector, e.enabled) for e in directory.entries][:2] == [(1, True), (2, True)]
    assert directory.encode(255) == sectors[0x0000]
    assert onboard.Profile.decode(sectors[0x0001]).encode() == sectors[0x0001]


def test_x_plus(monkeypatch):
    class Plus(FakeHidpp):
        def __init__(self, path, index=0xFF):
            super().__init__(path, index)
            self.features = {0x0000: 0, 0x1004: 4, 0x8071: 9, 0x8100: 11}

        def request(self, idx, fn, params=b"", **kw):
            if idx == 9:  # 0x8071 getInfo / cluster info / effect info
                reply = ("ff 00 01 00 33 00 04 05" if params == b"\xff\xff\x00" else
                         "00 00 00 01 04 01 00 00" if params[1] == 0xFF else
                         "00 00 00 00 00 00 00 00")
                return bytes.fromhex(reply).ljust(16, b"\0")
            return super().request(idx, fn, params, **kw)

    monkeypatch.setattr(device, "Hidpp", Plus)
    dev = device.G502("/dev/hidraw9", 0xC095)
    assert (dev.model, dev.device_id, dev.wireless) == ("G502 X PLUS", "046d:c095", False)
    # Its lights are 0x8071 RGB Effects: one Primary zone, four effects (#19)
    assert [(z.index, z.location, z.feature) for z in dev.led_zones()] == [(0, 1, device.RGB_EFFECTS)]
    assert dev.battery() == (62, True) and dev.info.photo == "x"


LS = json.loads((Path(__file__).parent / "fixtures/onboard-c08d-probe.json").read_text())
LS_SECTORS = {int(k, 16): bytes.fromhex(v) for k, v in LS["sectors"].items()}


def test_lightspeed_memory_reads_and_writes_like_the_hero():
    """#22: the G502 LIGHTSPEED keeps profile format 3, like the X LIGHTSPEED, with the HERO's
    buttons in the HERO's slots (its button test maps each to itself)."""
    info = bytes.fromhex(LS["description"])
    assert (info[1], info[3], info[4], info[10]) == (3, 5, 1, 0x04)  # format 3, 5 + 1 ROM profile
    directory = onboard.Directory.decode(LS_SECTORS[0x0000])
    assert directory.encode(255) == LS_SECTORS[0x0000]
    profile = onboard.Profile.decode(LS_SECTORS[0x0001])
    assert profile.encode() == LS_SECTORS[0x0001]
    assert profile.dpi == [400, 800, 1600, 3200, 6400]
    assert device.LIGHTSPEED.positions == device.HERO_POSITIONS
    assert profile.buttons[4] == onboard.MouseButton(mask=0x10)  # forward
    assert [profile.buttons[n].function for n in (5, 6, 7, 9, 10)] == [0x07, 0x04, 0x03, 0x02, 0x01]
    assert len(profile.leds) == 2  # DPI lights and logo, like the HERO


class Lightspeed(FakeHidpp):
    """The G502 LIGHTSPEED: 0x1001 Battery Voltage, not 0x1004, and its long name."""
    NAME = b"G502 LIGHTSPEED Wireless Gaming Mouse"

    def __init__(self, path, index=0xFF):
        super().__init__(path, index)
        self.features = {0x0000: 0, 0x0005: 5, 0x1001: 6, 0x8100: 9}

    def request(self, idx, fn, params=b"", **kw):
        assert idx == 5, "the app asks the mouse for nothing but its name; the kernel reads the battery"
        if fn == 0:
            return bytes([len(self.NAME)]).ljust(16, b"\0")
        return self.NAME[params[0]:params[0] + 16].ljust(16, b"\0")


def power_supply(sys, hidraw, hid, capacity, status):
    """A made-up sysfs: /sys/class/hidraw/<hidraw>/device -> the HID device `hid`, with a
    battery that hid-logitech-hidpp registered under the last of `hid` (the device or a child)."""
    devices = sys / "devices"
    node = devices / hid[0]
    (sys / "class/hidraw" / hidraw).mkdir(parents=True, exist_ok=True)
    (sys / "class/hidraw" / hidraw / "device").symlink_to(node)
    supply = devices.joinpath(*hid) / "power_supply/hidpp_battery_0"
    supply.mkdir(parents=True)
    (supply / "capacity").write_text(f"{capacity}\n")
    (supply / "status").write_text(f"{status}\n")
    return supply


def test_lightspeed(monkeypatch, tmp_path):
    monkeypatch.setattr(device, "Hidpp", Lightspeed)
    monkeypatch.setattr(device, "SYS_CLASS", str(tmp_path / "class"))
    dev = device.G502("/dev/hidraw9", 0xC08D)
    assert (dev.model, dev.device_id, dev.wireless, dev.info.photo) == ("G502 LIGHTSPEED", "046d:c08d", False, "hero")
    assert device.LIGHTSPEED.answers_to == "G502 LIGHTSPEED Wireless Gaming Mouse"
    assert dev.battery() is None  # Linux hasn't read it (no hid-logitech-hidpp, or not yet)
    supply = power_supply(tmp_path, "hidraw9", ["0003:046D:C08D.0009"], 100, "Full")
    assert dev.battery() == (100, False)
    (supply / "status").write_text("Charging\n")
    assert dev.battery() == (100, True)


def test_lightspeed_battery_on_its_receivers_node(monkeypatch, tmp_path):
    """#22: the level Linux read for this mouse (86 %, from 4.039 V), behind its receiver."""
    monkeypatch.setattr(device, "Hidpp", Lightspeed)
    monkeypatch.setattr(device, "SYS_CLASS", str(tmp_path / "class"))
    power_supply(tmp_path, "hidraw5", ["0003:046D:407F.0005"], 86, "Discharging")
    assert device.G502("/dev/hidraw5", 0x407F, 1).battery() == (86, False)


def test_lightspeed_battery_through_the_receiver(monkeypatch, tmp_path):
    """Opened through the receiver's own node, the battery is the mouse's, not another device's."""
    monkeypatch.setattr(device, "Hidpp", Lightspeed)
    monkeypatch.setattr(device, "SYS_CLASS", str(tmp_path / "class"))
    receiver = "0003:046D:C53A.0003"
    power_supply(tmp_path, "hidraw4", [receiver, "0003:046D:4099.0004"], 40, "Discharging")  # an X PLUS
    dev = device.G502("/dev/hidraw4", 0xC53A, 2)
    assert dev.model == "G502 LIGHTSPEED" and dev.battery() is None
    supply = tmp_path / "devices" / receiver / "0003:046D:407F.0005/power_supply/hidpp_battery_1"
    supply.mkdir(parents=True)
    (supply / "capacity").write_text("86\n")
    (supply / "status").write_text("Discharging\n")
    assert dev.battery() == (86, False)


def test_a_battery_linux_reads_without_a_percentage_is_left_out(monkeypatch, tmp_path):
    monkeypatch.setattr(device, "Hidpp", Lightspeed)
    monkeypatch.setattr(device, "SYS_CLASS", str(tmp_path / "class"))
    supply = power_supply(tmp_path, "hidraw9", ["0003:046D:C08D.0009"], 0, "Unknown")
    (supply / "capacity").unlink()  # only capacity_level, as for some older mice
    assert device.G502("/dev/hidraw9", 0xC08D).battery() is None


CORE = json.loads((Path(__file__).parent / "fixtures/onboard-c07d-probe.json").read_text())
CORE_SECTORS = {int(k, 16): bytes.fromhex(v) for k, v in CORE["sectors"].items()}


def test_proteus_core_memory_reads_and_writes_like_the_hero():
    """#16: profile format 1 has the same layout as 2, in 3 slots of 256-byte sectors."""
    info = bytes.fromhex(CORE["description"])
    assert (info[1], info[3], info[4], int.from_bytes(info[7:9], "big")) == (1, 3, 3, 256)
    directory = onboard.Directory.decode(CORE_SECTORS[0x0000])
    assert [(e.sector, e.enabled) for e in directory.entries] == [(1, True), (2, True), (3, True)]
    assert directory.encode(256) == CORE_SECTORS[0x0000]
    profile = onboard.Profile.decode(CORE_SECTORS[0x0001])
    assert profile.encode() == CORE_SECTORS[0x0001]
    assert profile.dpi_levels() == [(0, 3200)]  # the other four levels are off (0)
    # The HERO's button order: its tilts sit in the HERO's slots 9 (right) and 10 (left)
    assert device.PROTEUS_CORE.positions == device.HERO_POSITIONS
    assert [profile.buttons[n].function for n in (9, 10)] == [0x02, 0x01]
    assert "0x8070" not in CORE["features"] and "0x1300" in CORE["features"]  # older LED Control: no Lighting page


def test_x_buttons_are_named_by_where_they_are():
    from g502hub.gui import labels, photo
    QApplication.instance() or QApplication([])
    pos = device.X_LIGHTSPEED.positions
    # From the X owner's button test in #6: slot -> button
    named = {4: "G6 · Sniper", 5: "G5 · Forward", 6: "Wheel tilt left", 7: "Wheel tilt right",
             8: "G9 · Behind wheel", 9: "G8 · Front left", 10: "G7 · Behind G8"}
    assert {slot: labels.button_name(slot, pos) for slot in named} == named
    assert labels.button_name(4) == "G5 · Forward"  # the HERO's slot 4
    spots = {el.key: el for el in photo.elements(pos, leds=False, photo=photo.X_PHOTO)}
    assert sorted(k for k in spots) == list(range(11)) and not any(el.kind == "led" for el in spots.values())
    assert spots[9].badge_at.y() < spots[10].badge_at.y()  # G8 is in front of G7
    hero = {el.key for el in photo.elements()}
    assert {"zone0", "zone1"} <= hero


def test_an_empty_slot_gets_the_factory_profile_before_use(monkeypatch, tmp_path):
    from g502hub import settings
    from g502hub.gui.state import MouseState
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(settings, "PATH", tmp_path / "settings.json")
    state = MouseState()
    try:
        used = onboard.Profile.decode(X_SECTORS[0x0001])
        erased = onboard.Profile.decode(b"\xff" * 255)
        state.directory = onboard.Directory.decode(X_SECTORS[0x0000])
        state.profiles = [used, used, erased, erased, erased]
        state.factory = [used, used]
        state.empty = {n for n, p in enumerate(state.profiles, 1) if not onboard.crc_ok(p.raw)}
        state.connected, state.active_slot = True, 1
        state.info = OnboardInfo(1, 3, 1, 5, 2, 11, 16, 255, 0x0A, 0x04)
        jobs = []
        state.bridge.call = lambda job, done=None: jobs.append(job)
        assert state.empty == {3, 4, 5}
        state.activate(3)
        assert state.empty == {4, 5} and state.directory.entries[2].enabled
        assert onboard.crc_ok(state.profiles[2].encode()) and state.profiles[2].dpi == used.dpi
        state.edit(lambda p: setattr(p, "name", "Mine"), slot=4)  # renaming an empty slot fills it first
        assert state.empty == {5} and state.profiles[3].dpi == used.dpi and state.profiles[3].name == "Mine"
    finally:
        state.shutdown()


def test_every_button_table_follows_the_hero_slots():
    from g502hub import buttons, cli
    from g502hub.gui import labels, mouse_view
    from g502hub.gui.pages import macros as macros_page
    n = len(buttons.HERO_BUTTONS)
    assert n == len(device.HERO_POSITIONS) == len(labels.BUTTON_NAMES) == len(cli.BUTTONS)
    assert sorted(mouse_view.BADGES) == sorted(macros_page.BUTTON_NAMES) == list(range(n))
    # The translated names and the shared table agree on which G number sits in each slot
    for b, name in zip(buttons.HERO_BUTTONS, labels.BUTTON_NAMES):
        assert name.startswith(b.badge + " ") or b.key.startswith("tilt")
    for model in set(device.MODELS.values()):
        assert sorted(model.positions) == list(range(n)), model.name


@pytest.mark.parametrize("model", device.ALL_MODELS, ids=lambda m: m.name)
def test_every_model_has_what_the_app_needs(model):
    """What a new Model must come with (docs/adding-a-mouse.md); each failure says what's missing."""
    from g502hub import udev
    from g502hub.gui import photo
    vid, pid = model.device_id.split(":")
    assert vid == "046d" and len(pid) == 4, "device_id is '046d:<its cable's product id>'"
    assert model.cable or model.nodes, "give it the USB ids it shows up with (cable= and/or nodes=)"
    assert sorted(model.positions) == list(range(11)), "positions maps each of its 11 slots to a HERO slot"
    assert model.photo in photo.PHOTOS, "add its Photo to gui/photo.py PHOTOS"
    spots = {el.key for el in photo.PHOTOS[model.photo].spots() if el.kind == "button"}
    assert spots == set(range(11)), "its photo needs a spot for every HERO slot its buttons map to"
    fixtures = list((Path(__file__).parent / "fixtures").glob(f"onboard-{pid}*.json"))
    assert fixtures, f"add tests/fixtures/onboard-{pid}-probe.json (tools/new_mouse.py --fixture)"
    root = Path(__file__).parent.parent
    rule = (root / "udev/70-g502-hub.rules").read_text()
    assert rule == udev.rule(), "regenerate the rule: python3 -m g502hub.udev > udev/70-g502-hub.rules"
    shot = f"docs/screenshots/models/{model.slug}.webp"
    assert (root / shot).exists(), "make its picture: QT_QPA_PLATFORM=offscreen tools/screenshots.py --models"
    assert shot in (root / "README.md").read_text(), "add it to the README's Supported mice table"
    site = (root / "website/index.html").read_text()
    assert f">{model.name}</th>" in site, "add it to the website's mice section"
    assert len({m.name for m in device.ALL_MODELS}) == len(device.ALL_MODELS)
