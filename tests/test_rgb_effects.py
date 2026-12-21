"""0x8071 RGB Effects on the G502 X PLUS (#19).

The replies below were read from a real mouse (feature index 9) and match Solaar's
RGBEffectsInfo / RGBEffectSetting wire layout. No hardware is needed to run these.
"""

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


def test_profile_led_slot_maps_the_8071_zone_to_slot_1():
    """Slot 0 is the DPI-color indicator on the X PLUS; only slot 1 is user lighting."""
    plus_zones = [device.LedZone(0, 1, {}, feature=device.RGB_EFFECTS)]
    assert device.profile_led_slot(0, plus_zones) == 1
    # Other mice store zone z in slot z.
    hero_zones = [device.LedZone(z, z + 1, {}, feature=device.COLOR_LED_EFFECTS)
                  for z in range(2)]
    assert [device.profile_led_slot(z, hero_zones) for z in range(2)] == [0, 1]


def test_format5_profile_leds_use_literal_brightness_and_clear_custom_animation():
    raw = bytearray(b"\xff" * 255)
    breathe = onboard.LedEffect.for_8071(
        onboard.LedEffect.breathing((1, 2, 3), 2000, 50))
    cycle = onboard.LedEffect.for_8071(onboard.LedEffect.cycle(4000, 100))
    raw[208:219] = breathe.encode()
    raw[219:230] = cycle.encode()
    raw[230:241] = raw[208:219]
    raw[241:252] = raw[219:230]
    raw[252] = 0x03  # a stored custom animation overrides the LED blocks on the X PLUS
    profile = onboard.Profile.decode(raw, layout_8071=True)
    assert profile.leds[0].brightness == 50
    assert profile.leds[1].brightness == 100
    data = profile.encode()
    assert data[215] == 50  # breathing intensity: literal 1-100 on format 5
    assert data[227] == 100  # 100% is 0x64, not the 0x00 of 0x8070 profiles
    assert data[252] == 0x00  # so the chosen effect isn't overridden
    assert data[208:219] == raw[208:219] and data[230:241] == raw[230:241]  # DPI slot untouched
    assert data[241:252] == data[219:230]  # led/alt of the user slot match


def test_read_profile_decodes_format5_leds_with_the_8071_layout(monkeypatch):
    dev = plus(monkeypatch)
    data = bytearray(b"\xff" * 255)
    data[219:230] = bytes.fromhex("0a 14 b4 ff 1f 40 00 00 00 00 00")  # old broken write: intensity 0
    dev.onboard_info = lambda: device.OnboardInfo(5, 5, 2, 255, 5, 2, 0, 1, 0, 4)
    dev.read_sector = lambda sector: bytes(data)
    profile = dev.read_profile(1)
    assert getattr(profile, "_layout8071", False) and profile.leds[0]._layout8071
    assert profile.leds[0].brightness == 100  # repaired on the next write
    assert profile.encode()[226] == 100  # byte 7 of slot 1 is 0x64 after the repair
