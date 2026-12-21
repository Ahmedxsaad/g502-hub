"""HID++ 2.0 transport over Linux hidraw.

Framing, error frames and reply matching follow docs/protocol.md §1.
"""

import glob
import os
import select
import sys
import time
from collections import deque

SHORT, LONG = 0x10, 0x11
SIZES = {SHORT: 7, LONG: 20}
CORDED = 0xFF  # device index of a corded device
# Software IDs tag our requests so replies can be told apart from other programs' ones.
# Skips the kernel (1), OpenRGB (7), libratbag (8), Solaar (B) and G HUB (D). Each request takes
# the next one and its retries keep it, so a late second reply to a retried request can't pass
# for the reply to the next one (#26). Each process starts at its own place in the list.
FREE_SW_IDS = (0x6, 0x2, 0x3, 0x4, 0x5, 0x9, 0xA, 0xC, 0xE, 0xF)
SW_START = os.getpid() % len(FREE_SW_IDS)
SW_ID = FREE_SW_IDS[SW_START]  # the first request's
# G502HUB_TRACE=1 prints every report to and from the mouse on stderr, for bug reports
TRACE = os.environ.get("G502HUB_TRACE") == "1"

ERRORS = {
    0x01: "unknown", 0x02: "invalid argument", 0x03: "out of range",
    0x04: "hardware error", 0x05: "not allowed", 0x06: "invalid feature index",
    0x07: "invalid function", 0x08: "busy", 0x09: "unsupported",
}
ERR_INVALID_ARGUMENT = 0x02
ERR_HARDWARE = 0x04
ERR_NOT_ALLOWED = 0x05
ERR_BUSY = 0x08
# A receiver answers for a mouse behind it with HID++ 1.0 errors (report 0x8F), numbered differently
RECEIVER_ERRORS = {
    0x01: "invalid sub-id", 0x02: "invalid address", 0x03: "invalid value", 0x04: "connect fail",
    0x05: "too many devices", 0x06: "already exists", 0x07: "busy", 0x08: "unknown device",
    0x09: "resource error", 0x0A: "request unavailable", 0x0B: "invalid parameter value",
    0x0C: "wrong PIN code",
}
# What it says when it can't reach the mouse: now on its cable, asleep or out of range (#21)
UNREACHABLE = {0x04, 0x08, 0x09}


class HidppError(Exception):
    def __init__(self, code, feature_index, function, receiver=False):
        self.code, self.receiver = code, receiver
        name = (RECEIVER_ERRORS if receiver else ERRORS).get(code, "?")
        super().__init__(f"HID++ error 0x{code:02X} ({name}{', from the receiver' if receiver else ''}) "
                         f"on feature index {feature_index} function {function}")

    def means(self, code):
        """The mouse's own HID++ 2.0 error `code` (not the receiver's 1.0 one with that number)."""
        return not self.receiver and self.code == code

    @property
    def unreachable(self):
        return self.receiver and self.code in UNREACHABLE


class Event:
    """An unsolicited report from the device (software id 0)."""

    def __init__(self, feature_index, event_id, params):
        self.feature_index = feature_index
        self.event_id = event_id
        self.params = params

    def __repr__(self):
        return f"Event(idx={self.feature_index}, id={self.event_id}, {self.params.hex(' ')})"


def _trace(arrow, data):
    print(f"{time.monotonic():.3f} {arrow} {bytes(data).hex(' ')}", file=sys.stderr, flush=True)


def hidpp_nodes(vid):
    """(hidraw path, product id, HID_PHYS) of every node of this vendor that carries HID++ reports.

    Behind a receiver, the kernel (hid-logitech-dj) gives each paired device a node of its own,
    with the device's product id and a HID_PHYS ending in ":<device index>".
    """
    found = []
    for node in sorted(glob.glob("/sys/class/hidraw/hidraw*"), key=lambda n: int(n.rsplit("hidraw", 1)[1])):
        try:
            with open(f"{node}/device/uevent") as f:
                fields = dict(line.split("=", 1) for line in f.read().splitlines() if "=" in line)
            with open(f"{node}/device/report_descriptor", "rb") as f:
                desc = f.read()
            _, vendor, product = fields["HID_ID"].split(":")
            vendor, product = int(vendor, 16), int(product, 16)
        except (OSError, KeyError, ValueError):
            continue
        # Vendor usage page 0xFF00 with report id 0x11 = HID++ long reports
        if vendor == vid and b"\x06\x00\xff" in desc and b"\x85\x11" in desc:
            found.append(("/dev/" + os.path.basename(node), product, fields.get("HID_PHYS", "")))
    return found


def phys_index(phys):
    """The device index a node behind a receiver talks to (its HID_PHYS ends in ":<n>"), or CORDED."""
    tail = phys.rsplit("/", 1)[-1]
    if ":" in tail:
        try:
            index = int(tail.rsplit(":", 1)[1])
        except ValueError:
            return CORDED
        if 1 <= index <= 6:
            return index
    return CORDED


class Hidpp:
    _sw_index = SW_START

    def __init__(self, path, index=CORDED):
        self.path = path
        self.index = index
        self.fd = os.open(path, os.O_RDWR | os.O_NONBLOCK)
        self.events = deque(maxlen=256)
        self._features = {0x0000: 0}

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def fileno(self):
        return self.fd

    def _read_report(self, timeout):
        ready, _, _ = select.select([self.fd], [], [], max(timeout, 0))
        if not ready:
            return None
        try:
            data = os.read(self.fd, 64)
        except BlockingIOError:
            return None
        if TRACE:
            _trace("<", data)
        return data

    def _queue_if_event(self, data):
        # Events carry software id 0 in the low nibble of byte 3
        if data[2] not in (0xFF, 0x8F) and data[3] & 0x0F == 0:
            self.events.append(Event(data[2], data[3] >> 4, bytes(data[4:])))

    def request(self, feature_index, function, params=b"", timeout=1.0, retries=2):
        """Send a request and return the 16 parameter bytes of the reply."""
        params = bytes(params)
        report = SHORT if len(params) <= 3 else LONG
        func_sw = (function << 4) | FREE_SW_IDS[self._sw_index]
        self._sw_index = (self._sw_index + 1) % len(FREE_SW_IDS)
        msg = bytes([report, self.index, feature_index, func_sw]) + params
        msg = msg.ljust(SIZES[report], b"\0")

        for attempt in range(retries + 1):
            os.write(self.fd, msg)
            if TRACE:
                _trace(">", msg)
            deadline = time.monotonic() + timeout
            try:
                while (data := self._read_report(deadline - time.monotonic())) is not None:
                    if len(data) < 5 or data[0] not in SIZES or data[1] != self.index:
                        continue
                    if data[2] in (0xFF, 0x8F) and data[3] == feature_index and data[4] == func_sw:
                        raise HidppError(data[5], feature_index, function, receiver=data[2] == 0x8F)
                    if data[2] == feature_index and data[3] == func_sw:
                        return bytes(data[4:]).ljust(16, b"\0")
                    self._queue_if_event(data)
            except HidppError as e:
                if not e.means(ERR_BUSY) or attempt == retries:
                    raise
            time.sleep(0.01)
        raise TimeoutError(f"no reply for feature index {feature_index} function {function}")

    def read_events(self, timeout=0.0):
        """Return queued events, waiting up to `timeout` seconds for the first one."""
        deadline = time.monotonic() + timeout
        while not self.events:
            data = self._read_report(deadline - time.monotonic())
            if data is None:
                break
            if len(data) >= 5 and data[0] in SIZES and data[1] == self.index:
                self._queue_if_event(data)
        out = list(self.events)
        self.events.clear()
        return out

    def feature_index(self, feature_id):
        """Resolve a feature id to its index on this device, or None."""
        if feature_id not in self._features:
            reply = self.request(0, 0, feature_id.to_bytes(2, "big"))
            self._features[feature_id] = reply[0] or None
        return self._features[feature_id]

    def protocol_version(self, **kw):
        reply = self.request(0, 1, [0, 0, 0x5A], **kw)
        return reply[0], reply[1]
