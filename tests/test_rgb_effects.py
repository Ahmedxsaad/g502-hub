"""0x8071 RGB Effects on the G502 X PLUS (#19).

The replies below were read from a real mouse (feature index 9) and match Solaar's
RGBEffectsInfo / RGBEffectSetting wire layout. No hardware is needed to run these.
"""

import json
from pathlib import Path
from types import SimpleNamespace

from g502hub import device, onboard


INFO = bytes.fromhex("ff 00 01 00 33 00 04 05").ljust(16, b"\0")
ZONE0 = bytes.fromhex("00 00 00 01 04 01 00 00").ljust(16, b"\0")
EFFECTS = {
    (0, 0): bytes.fromhex("00 00 00 00 00 00 00 00"),  # Disabled
    (0, 1): bytes.fromhex("00 01 00 01 00 00 00 00"),  # Static
    (0, 2): bytes.fromhex("00 02 00 0a c0 01 1e 0b"),  # Breathe (0x0A)
    (0, 3): bytes.fromhex("00 03 00 03 c0 05 03 e0"),  # Cycle (0x03)
}


class RgbHidpp:
    """The X PLUS's HID++ channel: battery, 0x8071 at index 9, 0x8100 at index 11."""

    def __init__(self, path, index=device.CORDED):
        self.path, self.index = path, index
        self.features = {0x0000: 0, 0x1004: 4, 0x8071: 9, 0x8100: 11}
        self.calls = []

    def protocol_version(self, **kw):
        return 4, 2

    def feature_index(self, fid):
        return self.features.get(fid)

    def request(self, idx, fn, params=b"", **kw):
        self.calls.append((idx, fn, bytes(params)))
        if idx == 4:  # Unified Battery getStatus
            return bytes([62, 0x08, 1, 1]).ljust(16, b"\0")
        if idx == 9 and fn == 0:  # RGB Effects getInfo, cluster info or effect info
            sel = bytes(params)
            if sel == b"\xff\xff\x00":
                return INFO
            if sel[1] == 0xFF:
                return ZONE0
            return EFFECTS[sel[0], sel[1]]
        return bytes(16)

    def close(self):
        pass


def plus(monkeypatch):
    monkeypatch.setattr(device, "Hidpp", RgbHidpp)
    return device.G502("/dev/hidraw5", 0xC095)


def test_zones_and_effects_are_enumerated_from_0x8071(monkeypatch):
    dev = plus(monkeypatch)
    zones = dev.led_zones()
    assert len(zones) == 1
    zone = zones[0]
    assert (zone.index, zone.location, zone.name, zone.feature) == (0, 1, "primary", device.RGB_EFFECTS)
    assert zone.effects == {0x00: 0, 0x01: 1, 0x0A: 2, 0x03: 3}
    assert (9, 0, b"\xff\xff\x00") in dev.hidpp.calls
    assert (9, 0, bytes([0, 0xFF, 0])) in dev.hidpp.calls
    assert dev.battery() == (62, True)


def test_set_led_sends_the_8071_write_format(monkeypatch):
    dev = plus(monkeypatch)
    zone = dev.led_zones()[0]
    dev.set_led_software_control(True)  # the app claims once, before the first frame
    dev.hidpp.calls.clear()
    fixed = onboard.LedEffect.fixed((0x11, 0x22, 0x33))
    breathe = onboard.LedEffect.breathing((1, 2, 3), 2000, 50)
    cycle = onboard.LedEffect.cycle(4000, 50)

    for effect, expected in (
        (fixed, "00 01 11 22 33 00 00 00 00 00 00 00 01"),
        (breathe, "00 02 01 02 03 07 d0 00 32 00 00 00 01"),
        (cycle, "00 03 00 00 00 00 00 0f a0 32 00 00 01"),
        (onboard.LedEffect.off(), "00 00 00 00 00 00 00 00 00 00 00 00 01"),
    ):
        dev.hidpp.calls.clear()
        dev.set_led(0, effect)
        assert dev.hidpp.calls == [(9, 1, bytes.fromhex(expected))]


def test_set_led_claims_the_pipeline_on_the_first_write_only(monkeypatch):
    dev = plus(monkeypatch)
    dev.led_zones()  # enumerate once, as the app does when it loads the mouse
    dev.hidpp.calls.clear()
    dev.set_led(0, onboard.LedEffect.fixed((1, 2, 3)))
    assert dev.hidpp.calls[:1] == [(9, 5, b"\x01\x03\x04")]
    assert dev.hidpp.calls[-1][:2] == (9, 1)
    assert dev._rgb_claimed
    assert (11, 1, b"\x02") not in dev.hidpp.calls  # no host mode: profiles keep working

    dev.hidpp.calls.clear()
    dev.set_led(0, onboard.LedEffect.fixed((4, 5, 6)))  # a 30 fps frame must not re-claim
    assert dev.hidpp.calls == [(9, 1, bytes.fromhex("00 01 04 05 06 " + "00 " * 7 + "01"))]

    dev.set_led_software_control(False)
    assert not dev._rgb_claimed
    dev.hidpp.calls.clear()
    dev.set_led(0, onboard.LedEffect.fixed((7, 8, 9)))
    assert dev.hidpp.calls[0] == (9, 5, b"\x01\x03\x04")  # re-claim after a release


def test_set_led_rejects_an_effect_the_zone_does_not_have(monkeypatch):
    dev = plus(monkeypatch)
    try:
        dev.set_led(0, onboard.LedEffect(0x0B))
    except ValueError as e:
        assert "0x0B" in str(e)
    else:
        raise AssertionError("unsupported effect was accepted")


def test_software_control_claims_and_releases_the_rgb_pipeline(monkeypatch):
    dev = plus(monkeypatch)
    dev.hidpp.calls.clear()
    dev.set_led_software_control(True)
    assert dev.hidpp.calls == [(9, 5, b"\x01\x03\x04")]  # manageSwControl only
    dev.hidpp.calls.clear()
    dev.set_led_software_control(False)
    assert dev.hidpp.calls == [(9, 5, b"\x01\x00\x00")]
    assert all(call[0] != 11 for call in dev.hidpp.calls)  # profiles stay enabled


def test_releasing_an_unclaimed_rgb_pipeline_is_a_noop(monkeypatch):
    dev = plus(monkeypatch)
    dev.hidpp.calls.clear()
    dev.set_led_software_control(False)
    assert dev.hidpp.calls == []
    assert not dev._rgb_claimed


def test_rgb_claim_leaves_onboard_functions_usable(monkeypatch):
    dev = plus(monkeypatch)
    dev.set_led_software_control(True)
    dev.hidpp.calls.clear()
    dev.get_current_profile()
    dev.get_current_dpi_index()
    dev.get_current_profile()
    assert [(idx, fn) for idx, fn, _ in dev.hidpp.calls] == [(11, 4), (11, 11), (11, 4)]


def test_profile_switch_hands_the_rgb_pipeline_back(monkeypatch):
    """A live claim puts 0x8100 in host mode; switching profiles from there fails."""
    dev = plus(monkeypatch)
    dev.set_led_software_control(True)
    dev.hidpp.calls.clear()
    dev.set_current_profile(0x0002)
    assert dev.hidpp.calls == [
        (9, 5, b"\x01\x00\x00"),  # release first
        (11, 3, b"\x00\x02"),  # then select the profile
    ]
    assert not dev._rgb_claimed


PLUS = [device.LedZone(0, 1, {}, feature=device.RGB_EFFECTS)]
HERO = [device.LedZone(z, z + 1, {}) for z in range(2)]


def x_plus_profile():
    """The factory profile from an X PLUS owner's report (#19): a stored animation, full brightness as 100."""
    dump = json.loads((Path(__file__).parent / "fixtures/onboard-c095-probe.json").read_text())
    return onboard.Profile.decode(bytes.fromhex(dump["sectors"]["0x0101"]))


def test_the_one_light_is_block_1():
    """Block 0 is the DPI-color indicator on the X PLUS; only block 1 is user lighting."""
    assert device.led_block(0, PLUS) == 1 and [device.led_block(z, HERO) for z in (0, 1)] == [0, 1]
    p = SimpleNamespace(leds=["dpi", "yours"])
    assert device.saved_leds(p, PLUS) == {0: "yours"} and device.saved_leds(p, HERO) == {0: "dpi", 1: "yours"}


def test_a_save_that_isnt_about_lighting_leaves_its_bytes_alone():
    p = x_plus_profile()
    before = p.raw
    p.dpi[0] = 1234
    data = p.encode()
    assert data[208:253] == before[208:253] and data[252] == 0x03  # the animation, too


def test_setting_the_light_writes_block_1_and_clears_the_animation():
    p = x_plus_profile()
    before = p.raw
    p.set_led(1, onboard.LedEffect.cycle(4000, 100), rgb=True)
    data = p.encode()
    assert data[219] == 0x03 and data[227] == 100  # full brightness as its factory profiles store it
    assert data[241:252] == data[219:230] and data[252] == 0
    assert data[208:219] == before[208:219] and data[230:241] == before[230:241]
    p.animation = 0x03  # the same effect again, but an animation plays over it
    p.set_led(1, onboard.LedEffect.cycle(4000, 100), rgb=True)
    assert p.animation == 0


def test_picking_the_same_effect_keeps_the_bytes_we_dont_decode():
    p = x_plus_profile()
    odd = bytes.fromhex("0a 14 b4 ff 1f 40 05 32 07 09 00")  # a waveform and two unknown bytes
    p.leds[0] = p.alt_leds[0] = onboard.LedEffect.decode(odd)
    p.set_led(0, onboard.LedEffect.breathing((0x14, 0xB4, 0xFF), 8000, 50))
    assert p.encode()[208:219] == odd
    p.set_led(0, onboard.LedEffect.cycle(8000, 100))
    assert p.encode()[216] == 0 and p.animation == 0x03  # the HERO's way: 0 is full, nothing else touched
