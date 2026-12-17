"""tools/hidpp_probe.py against a fake mouse that answers HID++ on a socket pair."""

import importlib.util
import os
import socket
import threading
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("hidpp_probe", Path(__file__).parent.parent / "tools" / "hidpp_probe.py")
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)

SPY = 6  # feature index of 0x8110 in FEATURES
FEATURES = [0x0000, 0x0001, 0x0003, 0x0005, 0x2201, 0x8060, 0x8110, 0x8100, 0x1004, 0x1E00]
HIDDEN = {0x1E00: 0x40}  # feature type flags
NAME = b"G502 X LS"
# Its onboard memory: the mode, the current profile, and sectors a test sets (others read as
# their own number, repeated)
ONBOARD = {"mode": 1, "current": 1, "sectors": {}}


def mouse(feature, function, params, calls, listed):
    """A G502 X LIGHTSPEED-like mouse: the reply payload to one request."""
    fid = FEATURES[feature]
    calls.append((fid, function))
    if fid == 0x0000:
        if function == 0:
            want = int.from_bytes(params[:2], "big")
            return bytes([FEATURES.index(want) if want in FEATURES else 0])
        return bytes([4, 2, params[2]])
    if fid == 0x0001:
        if function == 0:
            return bytes([len(FEATURES) - 1])
        f = listed[params[0]]
        return f.to_bytes(2, "big") + bytes([HIDDEN.get(f, 0), 0])
    if fid == 0x0003:
        return bytes([1]) if function == 0 else bytes([0]) + b"MPM" + bytes([0x30, 0x00, 0x00, 0x14])
    if fid == 0x0005:
        return bytes([len(NAME)]) if function == 0 else NAME[params[0]:params[0] + 16]
    if fid == 0x2201:
        return {0: bytes([1]), 1: bytes.fromhex("00 0064 e032 6400 0000"),
                2: bytes.fromhex("00 0320 0640")}[function]
    if fid == 0x8060:
        return bytes([0x0F]) if function == 0 else bytes([1])
    if fid == 0x8110:
        return {0: bytes([11]), 3: bytes(range(1, 12))}.get(function, b"")
    if fid == 0x1004:
        return bytes([0x0F, 0x02]) if function == 0 else bytes([85, 0x08, 0x00, 0x00])
    if fid == 0x8100:
        if function == 0:
            return bytes.fromhex("01 03 01 05 02 0b 10 00 ff 0a 04")
        if function == 2:
            return bytes([ONBOARD["mode"]])
        if function == 4:
            return ONBOARD["current"].to_bytes(2, "big")
        if function == 5:
            sector, offset = int.from_bytes(params[:2], "big"), int.from_bytes(params[2:4], "big")
            if sector in ONBOARD["sectors"]:
                return ONBOARD["sectors"][sector][offset:offset + 16]
            return bytes([params[1]] * 16)
        return bytes([1])
    raise AssertionError(f"unexpected request {fid:#06x} fn {function}")


class FakeNode(threading.Thread):
    """One hidraw node. devices maps a device index to "mouse", or to an error code it answers with.

    Indexes not in devices don't answer at all.
    """

    def __init__(self, devices, silent=(), slow=(), duplicate=False, listed=FEATURES):
        super().__init__(daemon=True)
        self.devices, self.calls = devices, []
        self.duplicate, self.listed = duplicate, listed
        self.silent, self.slow = set(silent), set(slow)  # feature ids that never answer / drop the first request
        self.ours, self.theirs = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
        self.start()

    def run(self):
        while msg := self.ours.recv(64):
            index, feature, func_sw = msg[1], msg[2], msg[3]
            answer = self.devices.get(index)
            fid = FEATURES[feature] if answer == "mouse" and feature < len(FEATURES) else None
            if fid in self.silent:
                continue
            if fid in self.slow:
                self.slow.discard(fid)
                continue
            if answer == "mouse":
                payload = mouse(feature, func_sw >> 4, msg[4:], self.calls, self.listed)
                reply = bytes([0x11, index, feature, func_sw]) + payload
            elif answer is not None:  # a receiver's HID++ 1.0 error
                reply = bytes([0x10, index, 0x8F, feature, func_sw, answer, 0])
            else:
                continue
            packet = reply.ljust(20 if reply[0] == 0x11 else 7, b"\0")
            self.ours.send(packet)
            if self.duplicate:
                self.ours.send(packet)

    def spy(self, index, mask):
        self.ours.send(bytes([0x11, index, SPY, 0x00]) + mask.to_bytes(2, "big") + bytes(14))

    def device(self, path="/dev/fake", index=0xFF):
        dev = probe.Device(path, index, fd=os.dup(self.theirs.fileno()))
        dev.timeout = 0.05
        return dev


def test_scan_finds_a_cable_mouse_at_0xff():
    node = FakeNode({0xFF: "mouse"})
    assert probe.scan(node.device()) == ([(0xFF, (4, 2))], [])


def test_scan_goes_through_every_receiver_slot():
    node = FakeNode({0xFF: 0x01, 1: "mouse", 3: "mouse", 2: 0x08, 4: 0x08, 5: 0x09, 6: 0x08})
    found, others = probe.scan(node.device())
    assert found == [(1, (4, 2)), (3, (4, 2))]
    assert others == [(0xFF, "error 0x01"), (2, "error 0x08 (unknown device)"),
                      (4, "error 0x08 (unknown device)"), (5, "error 0x09 (resource error)"),
                      (6, "error 0x08 (unknown device)")]


@pytest.mark.parametrize("client", ["app", "probe"])
def test_duplicate_replies_do_not_shift_feature_indexes(client, monkeypatch):
    from g502hub import hidpp

    node = FakeNode({0xFF: "mouse"}, duplicate=True)
    if client == "app":
        with monkeypatch.context() as patch:
            patch.setattr(hidpp.os, "open", lambda path, flags: os.dup(node.theirs.fileno()))
            dev = hidpp.Hidpp("fake")
    else:
        dev = node.device()
    try:
        for index, fid in enumerate(FEATURES[1:], 1):
            assert dev.request(1, 1, [index])[:2] == fid.to_bytes(2, "big")
    finally:
        dev.close()


def test_a_wrong_onboard_index_never_sends_profile_requests_to_button_spy():
    listed = FEATURES.copy()
    onboard = FEATURES.index(0x8100)
    listed[SPY], listed[onboard] = listed[onboard], listed[SPY]
    node = FakeNode({0xFF: "mouse"}, listed=listed)
    result = probe.probe(node.device(), dump=True)
    assert all(fid not in (0x8110, 0x8100) for fid, fn in node.calls)
    assert "0x8100" in result["onboard_error"]
    assert "0x8110" in result["details"]["Button spy"]
    assert result["name"] == "G502 X LS"


def test_probe_reads_details_without_writing():
    node = FakeNode({1: "mouse"})
    result = probe.probe(node.device(index=1), dump=True)
    assert result["name"] == "G502 X LS"
    assert result["details"] == {
        "DPI": "sensor 0: 100 … step 50 … 25600; now 800, default 1600",
        "Report rate": "1, 2, 3, 4 ms; now 1 ms",
        "Button spy": "11 buttons, mapping 01 02 03 04 05 06 07 08 09 0a 0b",
        "Battery": "85 % (status 55 08 00 00, capabilities 0f 02)",
    }
    o = result["onboard"]
    assert (o["profile_format"], o["sector_size"], o["active_sector"]) == (3, 255, 1)
    assert len(bytes.fromhex(o["active_profile"])) == 255
    # Only get functions: no spy start/stop, no onboard writes, and the hidden feature is untouched
    assert (0x8110, 1) not in node.calls and (0x8110, 2) not in node.calls
    assert {fn for fid, fn in node.calls if fid == 0x8100} <= {0, 2, 4, 5}
    assert all(fid != 0x1E00 for fid, _ in node.calls)
    text = "\n".join(probe.describe(result))
    assert "Firmware: main       MPM 30.00 build 0014" in text
    assert "  9  0x1E00    0  EnableHiddenFeatures [hidden]" in text


@pytest.mark.parametrize("directory, sector", [
    ("0001 01ff ffff", 0x0001),             # the G203's (#17): one profile, enabled
    ("0001 0000 0002 0100 ffff", 0x0002),   # the first enabled one
    ("0003 0000 ffff", 0x0003),             # none enabled: the first one
    ("ffff", 0x0101),                       # erased: the first factory profile
])
def test_in_host_mode_the_report_dumps_a_profile_the_directory_lists(monkeypatch, directory, sector):
    """In host mode the current profile is sector 0, the directory (#17)."""
    monkeypatch.setitem(ONBOARD, "mode", 2)
    monkeypatch.setitem(ONBOARD, "current", 0)
    monkeypatch.setitem(ONBOARD, "sectors", {0: bytes.fromhex(directory).ljust(255, b"\xff")})
    node = FakeNode({0xFF: "mouse"})
    result = probe.probe(node.device(), dump=True)
    o = result["onboard"]
    assert (o["mode"], o["active_sector"], o["profile_sector"]) == ("host", 0, sector)
    assert bytes.fromhex(o["active_profile"]) == bytes([sector & 0xFF]) * 255
    text = probe.describe(result)
    assert f"  profile in sector 0x{sector:04X}:" in text and "  active profile:" not in text
    assert {fn for fid, fn in node.calls if fid == 0x8100} <= {0, 2, 4, 5}


def test_a_slow_reply_gets_a_second_chance():
    node = FakeNode({0xFF: "mouse"}, slow={0x0005})
    assert probe.probe(node.device())["name"] == "G502 X LS"


def test_one_read_that_fails_doesnt_hide_the_rest():
    """#15: a wired G502 X stopped answering one read, and the report showed nothing else."""
    node = FakeNode({0xFF: "mouse"}, silent={0x0005})
    result = probe.probe(node.device(), dump=True)
    assert "name" not in result and result["errors"] == ["name: no reply for feature index 3 function 0"]
    assert result["firmware"] and result["details"]["DPI"] and result["onboard"]["profile_format"] == 3
    text = "\n".join(probe.describe(result))
    assert "Couldn't read the name: no reply for feature index 3 function 0" in text
    assert "  7  0x8100" in text


def test_a_feature_list_that_stops_keeps_what_was_read():
    node = FakeNode({0xFF: "mouse"}, silent={0x0001})
    result = probe.probe(node.device())
    assert [f["id"] for f in result["features"]] == ["0x0000"]
    assert result["errors"][0].startswith("feature list: no reply for feature index 1 function 0")


def test_buttons_finds_any_mouse_without_a_pid(monkeypatch, capsys):
    """--buttons used to look only for a HERO (c08b) unless given --pid."""
    nodes = [("/dev/hidraw8", 0xC099, "Logitech G502 X")]
    monkeypatch.setattr(probe, "hidpp_nodes", lambda vid: nodes)
    assert probe.find_hidpp_hidraw(0x046D) == "/dev/hidraw8"
    assert probe.find_hidpp_hidraw(0x046D, 0xC08B) is None
    nodes.append(("/dev/hidraw9", 0xC547, "USB Receiver"))
    assert probe.find_hidpp_hidraw(0x046D) == "/dev/hidraw8"
    assert "2 HID++ devices; using /dev/hidraw8" in capsys.readouterr().out
    monkeypatch.setattr(probe, "hidpp_nodes", lambda vid: [])
    assert probe.find_hidpp_hidraw(0x046D) is None


def test_report_lists_each_device_once(tmp_path):
    receiver = FakeNode({0xFF: 0x01, 1: "mouse", **{i: 0x08 for i in range(2, 7)}})
    cable = FakeNode({0xFF: "mouse"})
    nodes = {"/dev/r": receiver, "/dev/c": cable}
    lines, results = probe.report(0x046D, [("/dev/r", 0xC547, "Receiver"), ("/dev/c", 0x409F, "Mouse")],
                                  open_device=lambda path: nodes[path].device(path))
    text = "\n".join(lines)
    assert "Other indexes: 0xFF: error 0x01, 2-6: error 0x08 (unknown device)" in text
    assert "-- device 1 behind a receiver: HID++ 4.2" in text
    assert "-- on its cable: HID++ 4.2\nThe same device as /dev/r device 1 behind a receiver." in text
    assert text.count("Name: G502 X LS") == 1 and len(results) == 1
    saved = probe.save_for_issue(tmp_path / "r.md", "report", lines)
    body = Path(saved).read_text()
    assert body.startswith("<details><summary>report</summary>\n\n```text\nG502 Hub probe report")
    assert body.endswith("```\n\n</details>\n")


def run_buttons(node, script, guide=("left click", "right click", "wheel click")):
    """button_test with Enter and presses fed in as each line is printed: script maps a line to
    a list of masks and "enter"s, or to an exception to raise."""
    keys_r, keys_w = os.pipe()
    said = []

    def say(line):
        said.append(line)
        action = script.get(line, [])
        if isinstance(action, BaseException):
            raise action
        for step in action:
            if step == "enter":
                os.write(keys_w, b"\n")
            else:
                node.spy(1, step)

    try:
        answers, count = probe.button_test(node.device(index=1), SPY, keys=keys_r, say=say, guide=list(guide))
    finally:
        os.close(keys_r), os.close(keys_w)
    return answers, count, said


def test_buttons_records_each_press_and_skips():
    node = FakeNode({1: "mouse"})
    answers, count, said = run_buttons(node, {
        "Press: left click": [0x0001, 0x0000],
        "Press: right click": ["enter"],
        "Press: wheel click": [0x0004, 0x0404],  # a second button pressed while the first is held
        "Now press any other button the mouse has, one at a time. Press Enter when you're done.": [0x0000, 0x0020],
        "  button 5": [0x0000, "enter"],
    })
    assert count == 11
    assert answers == [("left click", [0]), ("right click", None), ("wheel click", [2]),
                       ("another button", [10]), ("another button", [5])]
    assert [fn for fid, fn in node.calls if fid == 0x8110] == [0, 1, 2]  # count, start, stop
    lines = probe.button_lines("G502 X LS", count, answers)
    assert lines[0] == "Button test: G502 X LS, 11 buttons"
    assert "  right click     skipped" in lines
    assert lines[-1] == "  never pressed: 1, 3, 4, 6, 7, 8, 9"


def test_buttons_stops_the_spy_on_ctrl_c():
    node = FakeNode({1: "mouse"})
    answers, _, said = run_buttons(node, {"Press: left click": [0x0001],
                                          "Press: right click": KeyboardInterrupt()})
    assert answers == [("left click", [0])]
    assert "\nStopped." in said
    assert [fn for fid, fn in node.calls if fid == 0x8110] == [0, 1, 2]


def test_dpi_list_with_plain_values():
    assert probe.dpi_list(bytes.fromhex("00 0190 0320 0640 0000")) == "400 800 1600"


@pytest.mark.parametrize("args,running", [
    ([b"/usr/bin/python3", b"-m", b"g502hub.gui", b"--tray"], True),
    ([b"/usr/bin/python3", b"/usr/bin/g502hub-gui"], True),
    ([b"/bin/bash", b"-c", b"pgrep -af g502hub.gui"], False),
])
def test_app_running(monkeypatch, tmp_path, args, running):
    (tmp_path / "123").mkdir()
    (tmp_path / "123" / "cmdline").write_bytes(b"\0".join(args) + b"\0")
    monkeypatch.setattr(probe.glob, "glob", lambda pattern: [str(tmp_path / "123" / "cmdline")])
    assert probe.app_running() is running


def test_group_answers():
    assert probe.group_answers([(0xFF, "no answer"), (2, "x"), (3, "x"), (4, "y"), (6, "y")]) == \
        "0xFF: no answer, 2-3: x, 4: y, 6: y"


def test_probe_has_no_g502hub_imports():
    source = (Path(__file__).parent.parent / "tools" / "hidpp_probe.py").read_text()
    assert "import g502hub" not in source and "from g502hub" not in source


def test_probe_reads_extended_dpi_and_report_rate_without_writing(monkeypatch):
    """G502 X LIGHTSPEED MPM 30.01.B0019: 0x2202 (split across 13-byte pages), 0x8061, format 10."""
    ext_features = [0x0000, 0x0001, 0x0003, 0x0005, 0x2202, 0x8061, 0x8110, 0x8100, 0x1004, 0x1E00]
    dpi_pages = [
        bytes.fromhex("00 00 00 00 64 e0 01 00 c8 e0 02 01 f4 e0 05 03"),
        bytes.fromhex("00 00 01 e8 e0 0a 07 d0 e0 14 13 88 e0 32 27 10"),
        bytes.fromhex("00 00 02 e0 64 4e 20 e0 7d 7d 00 e0 c8 ab e0 00"),
        bytes.fromhex("00 00 03 00 00 00 00 00 00 00 00 00 00 00 00 00"),
    ]
    orig_mouse = mouse

    def ext_mouse(feature, function, params, calls, listed):
        fid = ext_features[feature]
        if fid == 0x2202:
            calls.append((fid, function))
            if function == 0:
                return bytes([1])
            if function == 1:
                return bytes.fromhex("00 05 0d 00")
            if function == 2:
                return dpi_pages[params[2]]
            if function == 5:
                return bytes.fromhex("00 06 40 06 40 06 40 ff ff 00")
            raise AssertionError(f"unexpected write/call on 0x2202 fn {function}")
        if fid == 0x8061:
            calls.append((fid, function))
            if function == 1:
                return bytes.fromhex("00 0f")
            if function == 2:
                return bytes([3])
            raise AssertionError(f"unexpected write/call on 0x8061 fn {function}")
        if fid == 0x8100 and function == 0:
            calls.append((fid, function))
            return bytes.fromhex("01 0a 01 05 02 0b 10 00 ff 0a 04")
        return orig_mouse(feature, function, params, calls, listed)

    import sys
    mod = sys.modules[__name__]
    monkeypatch.setattr(mod, "FEATURES", ext_features)
    monkeypatch.setattr(mod, "mouse", ext_mouse)
    node = FakeNode({1: "mouse"}, listed=ext_features)
    result = probe.probe(node.device(index=1), dump=True)
    assert result["details"]["DPI"] == (
        "sensor 0: 100 … step 1 … 200 … step 2 … 500 … step 5 … 1000 … step 10 … "
        "2000 … step 20 … 5000 … step 50 … 10000 … step 100 … 20000 … step 125 … "
        "32000 … step 200 … 44000; now 1600, default 1600, Y 1600 (caps 05 0d 00)"
    )
    assert result["details"]["Report rate"] == "125, 250, 500, 1000 Hz; now 1000 Hz (mask 0x000F)"
    assert result["onboard"]["profile_format"] == 10
    assert {fn for fid, fn in node.calls if fid == 0x2202} == {0, 1, 2, 5}
    assert {fn for fid, fn in node.calls if fid == 0x8061} == {1, 2}
    assert all(fid != 0x1E00 for fid, _ in node.calls)
    text = "\n".join(probe.describe(result))
    assert "DPI: sensor 0: 100 … step 1 …" in text and "… step 200 … 44000" in text
    assert "Report rate: 125, 250, 500, 1000 Hz; now 1000 Hz (mask 0x000F)" in text
