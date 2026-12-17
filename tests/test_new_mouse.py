"""tools/new_mouse.py: from what a mouse owner sends to what supporting the mouse takes."""

import importlib.util
import json
from pathlib import Path

from g502hub import device

TOOLS = Path(__file__).parent.parent / "tools"
spec = importlib.util.spec_from_file_location("new_mouse", TOOLS / "new_mouse.py")
new_mouse = importlib.util.module_from_spec(spec)
spec.loader.exec_module(new_mouse)
probe = new_mouse.probe

X = json.loads((Path(__file__).parent / "fixtures/onboard-c098-probe.json").read_text())


def x_report():
    """A --report of the G502 X behind its receiver, as the probe writes it."""
    sectors = {int(k, 16): v for k, v in X["sectors"].items()}
    result = {
        "name": "G502 X LIGHTSPEED", "firmware": [],
        "features": [{"index": i, "id": f"0x{fid:04X}", "version": 0, "name": name, "flags": []}
                     for i, (fid, name) in enumerate([(0x0000, "Root"), (0x0005, "DeviceName"),
                                                      (0x1004, "UnifiedBattery"), (0x2201, "AdjustableDpi"),
                                                      (0x8100, "OnboardProfiles"), (0x8110, "MouseButtonSpy"),
                                                      (0x8060, "AdjustableReportRate")])],
        "details": {"DPI": "sensor 0: 100 … step 50 … 25600; now 1600, default 1600",
                    "Battery": "93 % (status 5d 08 00 00, capabilities 0f 0f)"},
        "onboard": {"profile_format": 3, "sectors": 16, "sector_size": 255, "profiles": 5, "rom_profiles": 2,
                    "buttons": 11, "mechanical_layout": 0x0A, "various_info": 0x04,
                    "description": X["description"], "mode": "onboard", "active_sector": 1,
                    "directory": sectors[0], "active_profile": sectors[1]},
    }
    lines = ["G502 Hub probe report, 2026-12-09", "", "HID++ interfaces:",
             "  /dev/hidraw3   046d:c547  Logitech USB Receiver  (logitech-djreceiver)",
             "  /dev/hidraw7   046d:409f  Logitech G502 X LS  (logitech-hidpp-device)", "",
             "== /dev/hidraw3  046d:c547  Logitech USB Receiver",
             "Other indexes: 0xFF: error 0x01, 2-6: error 0x08 (unknown device)", "",
             "-- device 1 behind a receiver: HID++ 4.2", *probe.describe(result), "",
             "== /dev/hidraw7  046d:409f  Logitech G502 X LS", "",
             "-- device 1 behind a receiver: HID++ 4.2", "The same device as /dev/hidraw3 device 1 behind a receiver."]
    return "<details><summary>report</summary>\n\n```text\n" + "\n".join(lines) + "\n```\n\n</details>\n"


def test_a_report_becomes_a_fixture_and_a_triage():
    text = x_report()
    report = new_mouse.parse_report(text + "\n" + text)  # two reports pasted in one issue
    assert len(report["devices"]) == 1
    dev = report["devices"][0]
    fixture = new_mouse.fixture_from(dev, "test")
    assert fixture["sectors"] == X["sectors"] and fixture["active_sector"] == "0x0001"
    assert fixture["description"] == X["description"] and fixture["sector_size"] == 255
    out = "\n".join(new_mouse.triage(report))
    assert "NO   0x8070 RGB effects" in out and "yes  0x8100 Onboard profiles" in out
    assert "profile format 3 (known)" in out and "11 buttons (like the HERO)" in out
    assert "046d:409f  Logitech G502 X LS  (logitech-hidpp-device): the mouse's own node" in out
    assert '"046d:????"' in out  # no cable in this report
    assert "nodes=(0x409F,), receivers=(0xC547,))" in out


def test_a_profile_read_in_host_mode_goes_to_its_own_sector():
    """#17: in host mode the probe reads the profile the directory lists, not sector 0."""
    text = x_report().replace("  mode onboard, active profile in sector 0x0001", "  mode host, active profile in sector 0x0000")
    text = text.replace("  active profile:", "  profile in sector 0x0001:")
    dev = new_mouse.parse_report(text)["devices"][0]
    fixture = new_mouse.fixture_from(dev, "test")
    assert fixture["sectors"] == X["sectors"] and fixture["active_sector"] == "0x0000"


def test_a_cable_the_kernel_driver_holds_is_still_a_cable():
    """#22: hid-logitech-hidpp holds the G502 LIGHTSPEED's cable; it answered "on its cable"."""
    text = "\n".join([
        "G502 Hub probe report, 2026-12-13", "", "HID++ interfaces:",
        "  /dev/hidraw9   046d:c08d  Logitech G502 LIGHTSPEED Wireless Gaming Mouse  (logitech-hidpp-device)", "",
        "== /dev/hidraw9  046d:c08d  Logitech G502 LIGHTSPEED Wireless Gaming Mouse", "",
        "-- on its cable: HID++ 4.2", "Name: G502 LIGHTSPEED Wireless Gaming Mouse"])
    out = "\n".join(new_mouse.triage(new_mouse.parse_report(text)))
    assert "(logitech-hidpp-device): a cable" in out
    assert '"046d:c08d"' in out and "cable=(0xC08D,), nodes=()" in out


def test_the_button_test_gives_the_model_positions():
    # The X owner's answers in #6, as the probe prints them
    answers = list(zip(probe.BUTTON_GUIDE, [[0], [1], [2], [6], [7], [3], [5], [4], [9], [10]]))
    text = "\n".join(probe.button_lines("G502 X LIGHTSPEED", 11, answers + [("another button", [8])]))
    name, count, parsed = new_mouse.parse_buttons(text)
    assert (name, count) == ("G502 X LIGHTSPEED", 11) and parsed[-1] == ("another button", [8])
    positions, notes = new_mouse.positions_from_buttons(count, parsed)
    assert tuple(positions) == device.X_LIGHTSPEED.positions
    assert "guessed as HERO slot 8" in notes[0]


def test_the_hero_answering_the_button_test_maps_to_itself():
    hero_bits = [[probe.GUIDE_HERO_SLOTS[i]] for i in range(len(probe.BUTTON_GUIDE))]
    text = "\n".join(probe.button_lines("G502 HERO", 11, list(zip(probe.BUTTON_GUIDE, hero_bits)) +
                                        [("another button", [8])]))
    positions, _ = new_mouse.positions_from_buttons(11, new_mouse.parse_buttons(text)[2])
    assert tuple(positions) == device.HERO_POSITIONS
    assert len(probe.GUIDE_HERO_SLOTS) == len(probe.BUTTON_GUIDE)


def test_triage_recognises_extended_dpi_report_rate_and_format_10():
    text = (x_report()
            .replace("0x2201    0  AdjustableDpi", "0x2202    0  ExtendedAdjustableDpi")
            .replace("0x8060    0  AdjustableReportRate", "0x8061    0  ExtendedAdjustableReportRate")
            .replace("profile format 3,", "profile format 10,"))
    out = "\n".join(new_mouse.triage(new_mouse.parse_report(text)))
    assert "yes  0x2202 Adjustable DPI" in out
    assert "yes  0x8061 Report rate" in out
    assert "profile format 10 (known)" in out
