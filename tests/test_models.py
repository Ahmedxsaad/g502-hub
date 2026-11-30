"""The G502 Proteus Spectrum next to the HERO: finding it, its 256-byte profiles, 3 slots (#7)."""

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from PySide6.QtWidgets import QApplication

from g502hub import device, onboard, sharing
from g502hub.device import DeviceNotFound, OnboardInfo

PROTEUS = json.loads((Path(__file__).parent / "fixtures/onboard-c332-probe.json").read_text())
SECTORS = {int(k, 16): bytes.fromhex(v) for k, v in PROTEUS["sectors"].items()}
HERO = json.loads((Path(__file__).parent / "fixtures/onboard-c08b.json").read_text())


@pytest.mark.parametrize("plugged, found", [
    ({0xC332: "/dev/hidraw4"}, ("/dev/hidraw4", 0xC332)),
    ({0xC08B: "/dev/hidraw1", 0xC332: "/dev/hidraw4"}, ("/dev/hidraw1", 0xC08B)),
])
def test_either_model_is_found(monkeypatch, plugged, found):
    monkeypatch.setattr(device, "find_hidraw", lambda vid, pid: plugged.get(pid))
    assert device.find_mouse() == found


def test_no_supported_mouse(monkeypatch):
    monkeypatch.setattr(device, "find_hidraw", lambda vid, pid: None)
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
    shown = [games.slot.values[n] for n, b in enumerate(games.slot.group.buttons()) if not b.isHidden()]
    assert shown == [None, 1, 2, 3]


def test_a_rule_for_a_missing_slot_does_nothing():
    from g502hub.gui.state import MouseState
    state = MagicMock(directory=onboard.Directory.decode(SECTORS[0x0000]))
    MouseState.activate(state, 5)
    assert not state.flush.called
