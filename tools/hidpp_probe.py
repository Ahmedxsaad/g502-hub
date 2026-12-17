#!/usr/bin/env python3
"""Ask a Logitech HID++ 2.0 device what it supports. It only reads from the device, except that
--buttons turns on button reporting while it runs.

--report writes everything about every Logitech device it finds to one file, ready to paste in a
GitHub issue. --buttons shows the number the mouse gives each button as you press it.
"""

import argparse
import datetime
import glob
import json
import os
import platform
import re
import select
import signal
import sys
import time
from pathlib import Path

SHORT, LONG = 0x10, 0x11
SIZES = {SHORT: 7, LONG: 20}
FREE_SW_IDS = (0x6, 0x2, 0x3, 0x4, 0x5, 0x9, 0xA, 0xC, 0xE, 0xF)
CORDED = 0xFF
REPORT_FILE = "g502-hub-report.md"
BUTTONS_FILE = "g502-hub-buttons.md"

FEATURE_NAMES = {
    0x0000: "Root", 0x0001: "FeatureSet", 0x0002: "FeatureInfo",
    0x0003: "DeviceFwVersion", 0x0004: "DeviceUnitId", 0x0005: "DeviceName",
    0x0006: "DeviceGroups", 0x0007: "DeviceFriendlyName", 0x0008: "KeepAlive",
    0x0011: "PropertyAccess", 0x0020: "ConfigChange", 0x0021: "CryptoId",
    0x0030: "TargetSoftware", 0x00C0: "DfuControlLegacy",
    0x00C1: "DfuControlUnsigned", 0x00C2: "DfuControlSigned",
    0x00C3: "DfuControl", 0x00D0: "Dfu", 0x1000: "BatteryStatus",
    0x1001: "BatteryVoltage", 0x1004: "UnifiedBattery", 0x1300: "LedControl",
    0x1802: "DeviceReset", 0x1803: "Gpio", 0x1805: "OobState",
    0x1806: "ConfigurableDeviceProperties", 0x1811: "?0x1811",
    0x1814: "ChangeHost", 0x1815: "HostsInfo", 0x1890: "?RfTest",
    0x18A1: "?LedTest", 0x1B00: "ReprogControls", 0x1B04: "ReprogControlsV4",
    0x1BC0: "ReportHidUsage", 0x1C00: "PersistentRemappableAction",
    0x1D4B: "WirelessDeviceStatus", 0x1DF3: "?EquadDjDebug",
    0x1E00: "EnableHiddenFeatures", 0x1E22: "?SpiDirectAccess",
    0x1EB0: "?TdeAccess", 0x1F20: "AdcMeasurement", 0x2001: "LeftRightSwap",
    0x2100: "VerticalScrolling", 0x2110: "SmartShift", 0x2120: "HiResScrolling",
    0x2121: "HiResWheel", 0x2130: "LowResWheel", 0x2200: "MousePointer",
    0x2201: "AdjustableDpi", 0x2202: "ExtendedAdjustableDpi",
    0x2205: "PointerSpeed", 0x2230: "AngleSnapping", 0x2240: "SurfaceTuning",
    0x2250: "XyStats", 0x2251: "WheelStats", 0x2400: "HybridTracking",
    0x8010: "GKey", 0x8020: "MKeys", 0x8030: "MacroRecord",
    0x8040: "BrightnessControl", 0x8060: "AdjustableReportRate",
    0x8061: "ExtendedAdjustableReportRate", 0x8070: "ColorLedEffects",
    0x8071: "RgbEffects", 0x8080: "PerKeyLighting", 0x8081: "PerKeyLightingV2",
    0x8090: "ModeStatus", 0x8100: "OnboardProfiles", 0x8110: "MouseButtonSpy",
    0x8111: "LatencyMonitoring", 0x8120: "GamingAttachments",
}

# Bits of the feature "type" byte returned by FeatureSet.getFeatureID
TYPE_FLAGS = {0x80: "obsolete", 0x40: "hidden", 0x20: "engineering",
              0x10: "manuf-deactivatable", 0x08: "compliance-deactivatable"}

# What a receiver answers for an empty or unreachable slot (HID++ 1.0 error codes)
RECEIVER_ERRORS = {0x08: "unknown device", 0x09: "resource error"}

# The buttons --buttons asks for, in this order. A G502 may lack some of them.
BUTTON_GUIDE = [
    "left click",
    "right click",
    "wheel click (press the wheel down)",
    "wheel tilt left (push the wheel to the left)",
    "wheel tilt right",
    "back (the thumb button nearer your wrist)",
    "forward (the thumb button nearer the front)",
    "sniper / DPI shift (the thumb button at the very front)",
    "the button left of the left click, at the front",
    "the button behind that one",
]
# The G502 HERO's button slot for each of them (its G1…G9 and tilts): tools/new_mouse.py turns a
# --buttons answer into the Model.positions of g502hub/device.py with this. Keep the two lists aligned.
GUIDE_HERO_SLOTS = [0, 1, 2, 10, 9, 3, 4, 5, 7, 6]


class HidppError(Exception):
    def __init__(self, code, feature_index, function):
        super().__init__(f"error 0x{code:02X} on feature index {feature_index} function {function}")
        self.code = code


def hidpp_nodes(vid):
    """Every hidraw node of this vendor that carries HID++ reports: (path, product id, name).

    On recent kernels a mouse paired to a receiver also gets a node of its own (hid-logitech-dj),
    with the mouse's product id, and its replies can arrive there instead of on the receiver's.
    """
    found = []
    for node in sorted(glob.glob("/sys/class/hidraw/hidraw*"), key=lambda n: int(n.rsplit("hidraw", 1)[1])):
        try:
            with open(f"{node}/device/uevent") as f:
                fields = dict(line.split("=", 1) for line in f.read().splitlines() if "=" in line)
            with open(f"{node}/device/report_descriptor", "rb") as f:
                desc = f.read()
        except OSError:
            continue
        _, vendor, product = (fields.get("HID_ID") or "0:0:0").split(":")
        # Vendor usage page 0xFF00 with report id 0x11 = HID++ long reports
        if int(vendor, 16) == vid and b"\x06\x00\xff" in desc and b"\x85\x11" in desc:
            found.append(("/dev/" + os.path.basename(node), int(product, 16), fields.get("HID_NAME", "?")))
    return found


def find_hidpp_hidraw(vid, pid=None):
    """The hidraw node of the interface that carries HID++ reports: pid's, or without a pid the
    first one (a receiver's is fine: the device behind it is found by index)."""
    nodes = hidpp_nodes(vid)
    if pid is None:
        if len(nodes) > 1:
            print(f"{len(nodes)} HID++ devices; using {nodes[0][0]} ({nodes[0][2]}). Pick another with --hidraw (see --list).")
        return nodes[0][0] if nodes else None
    return next((path for path, product, _ in nodes if product == pid), None)


def node_driver(path):
    """The kernel driver behind a hidraw node (hid-generic, logitech-djreceiver, ...)."""
    link = f"/sys/class/hidraw/{os.path.basename(path)}/device/driver"
    return os.path.basename(os.readlink(link)) if os.path.islink(link) else "?"


class Device:
    _sw_index = os.getpid() % len(FREE_SW_IDS)

    def __init__(self, path, index=CORDED, fd=None):
        self.path = path
        self.fd = os.open(path, os.O_RDWR) if fd is None else fd
        self.index = index

    def close(self):
        os.close(self.fd)

    timeout = 1.0  # seconds for the first try

    def request(self, feature_index, function, params=b"", timeout=None, retries=1):
        """Send one request and return its reply's payload. Without a reply in time it's sent
        again (retries times, waiting twice as long each time)."""
        timeout = timeout or self.timeout
        params = bytes(params)
        report = SHORT if len(params) <= 3 else LONG
        func_sw = (function << 4) | FREE_SW_IDS[self._sw_index]
        self._sw_index = (self._sw_index + 1) % len(FREE_SW_IDS)
        msg = bytes([report, self.index, feature_index, func_sw]) + params
        for attempt in range(retries + 1):
            os.write(self.fd, msg.ljust(SIZES[report], b"\0"))
            deadline = time.monotonic() + timeout * 2 ** attempt
            while (left := deadline - time.monotonic()) > 0:
                ready, _, _ = select.select([self.fd], [], [], left)
                if not ready:
                    break
                data = os.read(self.fd, 64)
                if len(data) < 5 or data[0] not in SIZES or data[1] != self.index:
                    continue
                if data[2] in (0xFF, 0x8F) and data[3] == feature_index and data[4] == func_sw:
                    raise HidppError(data[5], feature_index, function)
                if data[2] == feature_index and data[3] == func_sw:
                    return data[4:]
        raise TimeoutError(f"no reply for feature index {feature_index} function {function}")

    def feature_index(self, feature_id):
        reply = self.request(0, 0, feature_id.to_bytes(2, "big"))
        return reply[0] or None  # 0 means "not supported" (except Root itself)


def ping(dev, index):
    """(major, minor) HID++ version of whatever answers at index, or a short reason it didn't."""
    dev.index = index
    try:
        proto = dev.request(0, 1, [0, 0, 0x5A], retries=0)  # empty receiver slots don't answer
    except HidppError as e:
        name = RECEIVER_ERRORS.get(e.code)
        return f"error 0x{e.code:02X}" + (f" ({name})" if name else "")
    except TimeoutError:
        return "no answer"
    return proto[0], proto[1]


def find_device(dev, indexes, answers):
    """Point dev at the first index that answers as HID++ 2.0 and return its protocol version.

    A device on its own cable is 0xFF. Behind a receiver, 0xFF is the receiver itself (HID++ 1.0)
    and the paired devices are 1 to 6. What each index answered goes into answers.
    """
    for index in indexes:
        answer = ping(dev, index)
        if isinstance(answer, tuple) and answer[0] >= 2:
            return answer
        answers.append((index, answer if isinstance(answer, str) else f"HID++ {answer[0]}.{answer[1]}"))
    return None


def scan(dev):
    """Every HID++ 2.0 device reachable through this node: ([(index, version)], [(index, answer)]).

    A cable answers at 0xFF. A receiver answers there too, as HID++ 1.0 or with an error, and has
    up to 6 devices behind it. A mouse's own node behind a receiver gets no answer at 0xFF (the
    kernel sends it to the mouse) and holds that one mouse.
    """
    found, others = [], []
    corded = ping(dev, CORDED)
    if isinstance(corded, tuple) and corded[0] >= 2:
        return [(CORDED, corded)], []
    others.append((CORDED, corded if isinstance(corded, str) else f"HID++ {corded[0]}.{corded[1]}"))
    receiver = corded != "no answer"
    for index in range(1, 7):
        answer = ping(dev, index)
        if isinstance(answer, tuple) and answer[0] >= 2:
            found.append((index, answer))
            if not receiver:
                break
        else:
            others.append((index, answer if isinstance(answer, str) else f"HID++ {answer[0]}.{answer[1]}"))
    return found, others


def read_name(dev, idx):
    length = dev.request(idx, 0)[0]
    name = b""
    while len(name) < length:
        name += dev.request(idx, 1, [len(name)])
    return name[:length].decode(errors="replace")


def read_firmware(dev, idx):
    entities = []
    for e in range(dev.request(idx, 0)[0]):
        r = dev.request(idx, 1, [e])
        kind = {0: "main", 1: "bootloader", 2: "hardware", 3: "?", 4: "sensor"}.get(r[0], f"type{r[0]}")
        prefix = r[1:4].decode(errors="replace").strip("\0")
        entities.append({"type": kind, "name": prefix, "version": f"{r[4]:02X}.{r[5]:02X}",
                         "build": f"{int.from_bytes(r[6:8], 'big'):04X}"})
    return entities


def read_sector(dev, idx, sector, size):
    data = bytearray(size)
    for off in range(0, size, 16):
        start = min(off, size - 16)  # the firmware refuses offsets past size - 16
        data[start:start + 16] = dev.request(idx, 5, sector.to_bytes(2, "big") + start.to_bytes(2, "big"))[:16]
    return bytes(data)


def read_onboard(dev, idx, dump):
    """0x8100 Onboard Profiles: how the memory is laid out, the mode and the active profile.

    Only its read functions are used: 0 getDescription, 2 getMode, 4 getCurrentProfile and,
    with dump, 5 memoryRead for the profile directory and the active profile. In host mode
    there is no active profile (it answers sector 0), so the first one the directory lists is
    read instead, or the first factory one if the directory is erased (#17).
    """
    r = dev.request(idx, 0)
    mode = dev.request(idx, 2)[0]
    info = {"description": r[:16].hex(" "), "memory_model": r[0], "profile_format": r[1],
            "macro_format": r[2], "profiles": r[3], "rom_profiles": r[4], "buttons": r[5],
            "sectors": r[6], "sector_size": int.from_bytes(r[7:9], "big"),
            "mechanical_layout": r[9], "various_info": r[10],
            "mode": {1: "onboard", 2: "host"}.get(mode, mode),
            "active_sector": int.from_bytes(dev.request(idx, 4)[:2], "big")}
    if dump and info["sector_size"] >= 16:
        directory = read_sector(dev, idx, 0x0000, info["sector_size"])
        info["directory"] = directory.hex()
        sector = info["active_sector"] or first_profile(directory)
        if sector != info["active_sector"]:
            info["profile_sector"] = sector
        info["active_profile"] = read_sector(dev, idx, sector, info["sector_size"]).hex()
    return info


def first_profile(directory):
    """The first enabled profile sector a profile directory lists (4 bytes an entry, up to FF FF),
    else its first one, else the first factory profile (0x0101)."""
    entries = []
    for off in range(0, len(directory) - 3, 4):
        sector = int.from_bytes(directory[off:off + 2], "big")
        if sector == 0xFFFF:
            break
        entries.append((sector, directory[off + 2]))
    enabled = [sector for sector, on in entries if on == 1]
    return (enabled or [sector for sector, _ in entries] or [0x0101])[0]


EXTENDED_REPORT_RATES_HZ = (125, 250, 500, 1000, 2000, 4000, 8000)


def _dpi_entries(data):
    """BE16 DPI stream as text. 0xE000|step between two values means every step in between."""
    parts = []
    for i in range(0, len(data) - 1, 2):
        v = int.from_bytes(data[i:i + 2], "big")
        if v == 0:
            break
        parts.append(f"… step {v & 0x1FFF} …" if v >> 13 == 0b111 else str(v))
    return " ".join(parts)


def dpi_list(payload):
    """A 0x2201 DPI list as text. 0xE000|step between two values means every step in between."""
    return _dpi_entries(payload[1:])


class FeatureMismatch(Exception):
    pass


def checked_index(dev, ids, fid):
    index = dev.feature_index(fid)
    if index != ids[fid]:
        raise FeatureMismatch(f"feature 0x{fid:04X} listed at {ids[fid]}, Root returned {index}")
    return index


def read_details(dev, ids):
    """DPI, report rate, lighting zones, spy buttons and battery, as text, from get functions only."""
    def extended_dpi(i):
        sensors = []
        for s in range(dev.request(i, 0)[0]):  # getSensorCount
            caps = dev.request(i, 1, [s])  # getSensorCapabilities
            raw = bytearray()
            for page in range(32):
                try:
                    r = dev.request(i, 2, [s, 0, page])  # getSensorDpiRanges (X)
                except HidppError as e:
                    if page > 0 and e.code in (0x02, 0x03):
                        break
                    raise
                raw += r[3:16]  # 3-byte header + 13 payload bytes; entries can split across pages
                if any(raw[o] == 0 and raw[o + 1] == 0 for o in range(0, len(raw) - 1, 2)):
                    break
            now = dev.request(i, 5, [s])  # getSensorDpiParameters: sensor, dpiX, defX, dpiY, defY, lod
            dpi_x, def_x = int.from_bytes(now[1:3], "big"), int.from_bytes(now[3:5], "big")
            dpi_y, def_y = int.from_bytes(now[5:7], "big"), int.from_bytes(now[7:9], "big")
            extra = []
            if caps[2] & 0x01:
                extra.append(f"Y {dpi_y}" + (f" (default {def_y})" if def_y not in (0, 0xFFFF) else ""))
            if caps[2] & 0x02:
                extra.append(f"LOD {now[9]}")
            tail = (", " + ", ".join(extra)) if extra else ""
            sensors.append(f"sensor {s}: {_dpi_entries(raw)}; now {dpi_x}, default {def_x}{tail} "
                           f"(caps {caps[1:4].hex(' ')})")
        return "; ".join(sensors)

    def dpi(i):
        sensors = []
        for s in range(dev.request(i, 0)[0]):  # getSensorCount
            now = dev.request(i, 2, [s])  # getSensorDpi: current, default
            sensors.append(f"sensor {s}: {dpi_list(dev.request(i, 1, [s]))}; now "
                           f"{int.from_bytes(now[1:3], 'big')}, default {int.from_bytes(now[3:5], 'big')}")
        return "; ".join(sensors)

    def extended_report_rate(i):
        mask = int.from_bytes(dev.request(i, 1)[:2], "big")  # getActualReportRateList
        rates = ", ".join(str(hz) for bit, hz in enumerate(EXTENDED_REPORT_RATES_HZ) if mask & (1 << bit))
        idx = dev.request(i, 2)[0]  # getReportRate
        cur = f"{EXTENDED_REPORT_RATES_HZ[idx]} Hz" if idx < len(EXTENDED_REPORT_RATES_HZ) else f"index {idx}"
        return f"{rates} Hz; now {cur} (mask 0x{mask:04X})"

    def report_rate(i):
        mask = dev.request(i, 0)[0]  # getReportRateList, bit n = n+1 ms
        rates = ", ".join(str(n + 1) for n in range(8) if mask & (1 << n))
        return f"{rates} ms; now {dev.request(i, 1)[0]} ms"

    def lighting(i):
        zones = []
        for z in range(dev.request(i, 0)[0]):  # getInfo: zone count
            zi = dev.request(i, 1, [z])  # getZoneInfo: location, effect count
            effects = [int.from_bytes(dev.request(i, 2, [z, e])[2:4], "big") for e in range(zi[3])]
            zones.append(f"zone {z} at location {int.from_bytes(zi[1:3], 'big')}: effects "
                         + " ".join(f"{e:02X}" for e in effects))
        return "; ".join(zones) or "no zones"

    def spy(i):
        count = dev.request(i, 0)[0]  # getNbButtons
        return f"{count} buttons, mapping {dev.request(i, 3)[:count].hex(' ')}"  # getMapping

    def unified_battery(i):
        caps = dev.request(i, 0)  # getCapabilities
        st = dev.request(i, 1)  # getStatus: charge %, level, charging status, external power
        return f"{st[0]} % (status {st[:4].hex(' ')}, capabilities {caps[:2].hex(' ')})"

    def battery_status(i):
        st = dev.request(i, 0)  # getBatteryLevelStatus: level %, next level, status
        return f"{st[0]} % (status {st[:3].hex(' ')})"

    readers = [(0x2202, "DPI", extended_dpi), (0x2201, "DPI", dpi),
               (0x8061, "Report rate", extended_report_rate), (0x8060, "Report rate", report_rate),
               (0x8070, "Lighting", lighting), (0x8110, "Button spy", spy),
               (0x1004, "Battery", unified_battery), (0x1000, "Battery", battery_status)]
    out = {}
    for fid, label, reader in readers:
        if fid in ids and label not in out:
            try:
                out[label] = reader(checked_index(dev, ids, fid))
            except (HidppError, TimeoutError, FeatureMismatch, IndexError) as e:
                out[label] = f"couldn't read it ({e})"
    return out


def probe(dev, dump=False):
    """Everything the device that dev points at says about itself through its read functions."""
    features = [{"index": 0, "id": "0x0000", "name": "Root", "version": 0, "flags": []}]
    result = {"hidraw": dev.path, "device_index": dev.index, "features": features}
    try:
        fs = dev.feature_index(0x0001)
        count = dev.request(fs, 0)[0]
        for i in range(1, count + 1):
            r = dev.request(fs, 1, [i])
            fid = int.from_bytes(r[0:2], "big")
            flags = [name for bit, name in TYPE_FLAGS.items() if r[2] & bit]
            features.append({"index": i, "id": f"0x{fid:04X}",
                             "name": FEATURE_NAMES.get(fid, "unknown"),
                             "version": r[3], "flags": flags})
    except (HidppError, TimeoutError) as e:
        result["errors"] = [f"feature list: {e} (the features above were read before it)"]
    ids = {int(f["id"], 16): f["index"] for f in features}

    def attempt(key, read):
        """One read that fails is noted, and the others still run."""
        try:
            result[key] = read()
        except (HidppError, TimeoutError, FeatureMismatch) as e:
            result.setdefault("errors", []).append(f"{key}: {e}")

    if 0x0005 in ids:
        attempt("name", lambda: read_name(dev, checked_index(dev, ids, 0x0005)))
    if 0x0003 in ids:
        attempt("firmware", lambda: read_firmware(dev, checked_index(dev, ids, 0x0003)))
    attempt("details", lambda: read_details(dev, ids))
    if 0x8100 in ids:
        try:
            result["onboard"] = read_onboard(dev, checked_index(dev, ids, 0x8100), dump)
        except (HidppError, TimeoutError, FeatureMismatch) as e:
            result["onboard_error"] = str(e)
    return result


def describe(result):
    """The probe result as lines of text."""
    lines = [f"Name: {result.get('name', '?')}"]
    for fw in result.get("firmware", []):
        lines.append(f"Firmware: {fw['type']:<10} {fw['name']} {fw['version']} build {fw['build']}")
    lines += ["", f"{'idx':>3}  {'id':<6}  {'ver':>3}  name"]
    for f in result["features"]:
        flags = f" [{', '.join(f['flags'])}]" if f["flags"] else ""
        lines.append(f"{f['index']:>3}  {f['id']:<6}  {f['version']:>3}  {f['name']}{flags}")
    if result.get("details"):
        lines.append("")
        lines += [f"{label}: {text}" for label, text in result["details"].items()]
    for error in result.get("errors", []):
        lines.append(f"Couldn't read the {error}")
    if "onboard_error" in result:
        lines += ["", f"Onboard memory: couldn't read it ({result['onboard_error']})"]
    elif "onboard" in result:
        o = result["onboard"]
        lines += ["", f"Onboard memory: profile format {o['profile_format']}, {o['sectors']} sectors of "
                  f"{o['sector_size']} B, {o['profiles']} profiles (+{o['rom_profiles']} in ROM), "
                  f"{o['buttons']} buttons, layout 0x{o['mechanical_layout']:02X}, info 0x{o['various_info']:02X}",
                  f"  description: {o['description']}",
                  f"  mode {o['mode']}, active profile in sector 0x{o['active_sector']:04X}"]
        for name in ("directory", "active_profile"):
            if name in o:
                data = bytes.fromhex(o[name])
                if name == "active_profile" and "profile_sector" in o:
                    lines.append(f"  profile in sector 0x{o['profile_sector']:04X}:")
                else:
                    lines.append(f"  {name.replace('_', ' ')}:")
                lines += [f"    {off:04x}  {data[off:off + 16].hex(' ')}" for off in range(0, len(data), 16)]
    return lines


# ------------------------------------------------------------ --report

def system_lines():
    try:
        with open("/etc/os-release") as f:
            distro = dict(line.split("=", 1) for line in f.read().splitlines() if "=" in line)
        distro = distro.get("PRETTY_NAME", "?").strip('"')
    except OSError:
        distro = "?"
    root = Path(__file__).resolve().parent.parent
    try:
        version = re.search(r'__version__ = "([^"]+)"', (root / "g502hub" / "__init__.py").read_text())[1]
    except (OSError, TypeError):
        version = "?"
    return [f"System: {distro}, kernel {platform.release()}, Python {platform.python_version()}",
            f"G502 Hub: {version}, probe from commit {checkout_commit(root)}"]


def checkout_commit(root):
    """The commit this checkout is on, read from .git without running git (it refuses under sudo)."""
    try:
        head = (root / ".git" / "HEAD").read_text().strip()
        if not head.startswith("ref: "):
            return head[:7]
        ref = head[5:]
        if (root / ".git" / ref).exists():
            return (root / ".git" / ref).read_text().strip()[:7]
        for line in (root / ".git" / "packed-refs").read_text().splitlines():
            if line.endswith(" " + ref):
                return line[:7]
    except OSError:
        pass
    return "?"


def usb_devices(vid):
    """(product id, name) of this vendor's USB devices, like lsusb."""
    found = []
    for dev in sorted(glob.glob("/sys/bus/usb/devices/*")):
        try:
            if int(Path(dev, "idVendor").read_text(), 16) != vid:
                continue
            pid = int(Path(dev, "idProduct").read_text(), 16)
            name = Path(dev, "product").read_text().strip() if Path(dev, "product").exists() else "?"
        except (OSError, ValueError):
            continue
        found.append((pid, name))
    return found


def group_answers(answers):
    """[(index, answer)] as "0xFF: x, 2-6: y", joining neighbours that answered the same."""
    groups = []
    for index, answer in answers:
        if groups and groups[-1][2] == answer and groups[-1][1] + 1 == index:
            groups[-1][1] = index
        else:
            groups.append([index, index, answer])
    name = lambda i: "0xFF" if i == CORDED else str(i)
    return ", ".join(f"{name(a)}{'' if a == b else '-' + name(b)}: {answer}" for a, b, answer in groups)


def report(vid, nodes, open_device=Device):
    """Everything about every HID++ node in nodes, as (lines, results)."""
    lines = [f"G502 Hub probe report, {datetime.date.today()}", *system_lines(), "",
             "Logitech USB devices:"]
    lines += [f"  {vid:04x}:{pid:04x}  {name}" for pid, name in usb_devices(vid)] or ["  none"]
    for rule in ("/etc/udev/rules.d/70-g502-hub.rules", "/usr/lib/udev/rules.d/70-g502-hub.rules"):
        if os.path.exists(rule):
            lines.append(f"Permission rule: {rule}")
            break
    else:
        lines.append("Permission rule: not installed")
    lines += ["", "HID++ interfaces:"]
    lines += [f"  {path:<14} {vid:04x}:{product:04x}  {name}  ({node_driver(path)})"
              for path, product, name in nodes] or ["  none"]

    results, seen = [], {}
    for path, product, name in nodes:
        lines += ["", f"== {path}  {vid:04x}:{product:04x}  {name}"]
        try:
            dev = open_device(path)
        except OSError as e:
            lines.append(f"Can't open it: {e}")
            continue
        try:
            found, others = scan(dev)
            if others:
                lines.append("Other indexes: " + group_answers(others))
            if not found:
                lines.append("No HID++ 2.0 device answered (if it's wireless, move the mouse to wake it).")
            for index, proto in found:
                dev.index = index
                where = "on its cable" if index == CORDED else f"device {index} behind a receiver"
                lines += ["", f"-- {where}: HID++ {proto[0]}.{proto[1]}"]
                try:
                    result = probe(dev, dump=True)
                except (HidppError, TimeoutError) as e:
                    lines.append(f"Couldn't read it: {e}")
                    continue
                key = (result.get("name"), json.dumps(result.get("firmware")),
                       tuple(f["id"] for f in result["features"]))
                if key in seen:
                    lines.append(f"The same device as {seen[key]}.")
                    continue
                seen[key] = f"{path} {where}"
                result["protocol"] = f"{proto[0]}.{proto[1]}"
                results.append(result)
                lines += describe(result)
        finally:
            dev.close()
    return lines, results


def save_for_issue(filename, title, lines):
    """Write lines as a collapsed block to paste in a GitHub issue, owned by the user behind sudo."""
    with open(filename, "w") as f:
        f.write(f"<details><summary>{title}</summary>\n\n```text\n" + "\n".join(lines) + "\n```\n\n</details>\n")
    uid, gid = os.environ.get("SUDO_UID"), os.environ.get("SUDO_GID")
    if os.geteuid() == 0 and uid and gid:
        os.chown(filename, int(uid), int(gid))
    return os.path.abspath(filename)


# ------------------------------------------------------------ --buttons

def app_running():
    """True if G502 Hub's window or tray app is running: it starts and stops the same spy."""
    for cmdline in glob.glob("/proc/[0-9]*/cmdline"):
        try:
            with open(cmdline, "rb") as f:
                args = f.read()
        except OSError:
            continue
        argv = args.split(b"\0")
        if b"g502hub.gui" in argv or any(os.path.basename(a) == b"g502hub-gui" for a in argv[:2]):
            return True
    return False


def spy_masks(data, device_index, spy_index):
    """Button masks in a chunk read from hidraw: event 0 of the spy feature, from our device."""
    masks = []
    while data:
        size = SIZES.get(data[0])
        if size is None or len(data) < size:
            break
        frame, data = data[:size], data[size:]
        if frame[1] == device_index and frame[2] == spy_index and frame[3] == 0x00:
            masks.append(int.from_bytes(frame[4:6], "big"))
    return masks


def button_test(dev, spy_index, keys=None, say=print, guide=BUTTON_GUIDE):
    """Ask for each button in guide, then for any others: ([(button, [bits] or None)], count).

    keys is the fd that Enter comes from (stdin by default). The spy (0x8110) reports which
    buttons are held as a bitmask. It's started here and stopped on the way out, however that
    happens (Ctrl+C ends the test early). The mouse keeps working as usual meanwhile.
    """
    keys = sys.stdin.fileno() if keys is None else keys
    count = dev.request(spy_index, 0)[0]
    say(f"The mouse reports {count} buttons. Press each one when asked; press Enter to skip one.")
    say("Clicks still go where the pointer is, so keep it over an empty part of this terminal.")
    say("Buttons keep their usual job: a DPI button changes the DPI, a profile button switches profiles.")
    say("")
    answers, held, pending = [], 0, list(guide) + [None]  # None: any button not asked for yet
    dev.request(spy_index, 1)  # startMouseButtonSpy
    try:
        while pending:
            button = pending[0]
            say(f"Press: {button}" if button else
                "Now press any other button the mouse has, one at a time. Press Enter when you're done.")
            while True:
                ready, _, _ = select.select([dev.fd, keys], [], [])
                if keys in ready:
                    os.read(keys, 1024)
                    if button:
                        answers.append((button, None))
                        say("  skipped")
                    pending.pop(0)
                    break
                pressed = []
                for mask in spy_masks(os.read(dev.fd, 64), dev.index, spy_index):
                    pressed += [b for b in range(16) if mask & ~held & (1 << b)]
                    held = mask
                if pressed:
                    answers.append((button or "another button", pressed))
                    say(f"  button {', '.join(map(str, pressed))}")
                    if button:
                        pending.pop(0)
                        break
    except KeyboardInterrupt:
        say("\nStopped.")
    finally:
        try:
            dev.request(spy_index, 2)  # stopMouseButtonSpy
        except (HidppError, TimeoutError) as e:
            say(f"Couldn't stop the button spy ({e}). It does no harm, and it stops when the mouse is "
                "unplugged or turned off.")
    return answers, count


def button_lines(name, count, answers):
    width = max([len(b) for b, _ in answers] + [10])
    lines = [f"Button test: {name}, {count} buttons"]
    for button, bits in answers:
        lines.append(f"  {button:<{width}}  " + (f"button {', '.join(map(str, bits))}" if bits else "skipped"))
    used = {b for _, bits in answers for b in bits or []}
    missing = [str(b) for b in range(count) if b not in used]
    lines.append(f"  never pressed: {', '.join(missing) or 'none'}")
    return lines


# ------------------------------------------------------------ main

def open_or_exit(path):
    try:
        return Device(path)
    except PermissionError:
        sys.exit(f"Permission denied on {path}: run it with sudo, or install udev/70-g502-hub.rules first.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vid", type=lambda s: int(s, 16), default=0x046D)
    ap.add_argument("--pid", type=lambda s: int(s, 16), help="product id, e.g. c08b (default: the first HID++ device)")
    ap.add_argument("--hidraw", help="hidraw node (default: autodetect)")
    ap.add_argument("--index", type=lambda s: int(s, 0),
                    help="HID++ device index: 0xFF on a cable, 1-6 behind a receiver (default: try them)")
    ap.add_argument("--onboard", action="store_true",
                    help="also dump the profile directory and the active profile (reads only)")
    ap.add_argument("--json", help="also write the result to this JSON file")
    ap.add_argument("--list", action="store_true", help="list the HID++ devices of this vendor and stop")
    ap.add_argument("--report", action="store_true",
                    help=f"probe every HID++ device of this vendor and save it all to {REPORT_FILE}")
    ap.add_argument("--buttons", action="store_true",
                    help=f"show the number of each button as you press it, and save them to {BUTTONS_FILE}")
    args = ap.parse_args()

    if args.list:
        for path, product, name in hidpp_nodes(args.vid):
            print(f"{path:<14} {args.vid:04x}:{product:04x}  {name}  ({node_driver(path)})")
        return

    if args.report:
        nodes = hidpp_nodes(args.vid)
        if args.hidraw:
            nodes = [n for n in nodes if n[0] == args.hidraw] or [(args.hidraw, 0, "?")]
        lines, results = report(args.vid, nodes)
        print("\n".join(lines))
        saved = save_for_issue(REPORT_FILE, "hidpp_probe.py --report", lines)
        print(f"\nSaved to {saved}: paste what's in it into the GitHub issue.")
        if args.json:
            with open(args.json, "w") as out:
                json.dump(results, out, indent=2)
        return

    if args.buttons and app_running():
        sys.exit("G502 Hub is running. Quit it first (tray icon > Quit): it uses the same button feature.")

    path = args.hidraw or find_hidpp_hidraw(args.vid, args.pid)
    if not path:
        sys.exit("No HID++ interface found" + (" for that device." if args.pid else ". Is the mouse plugged in?"))
    dev = open_or_exit(path)

    answers = []
    proto = find_device(dev, [args.index] if args.index is not None else [CORDED, 1, 2, 3, 4, 5, 6], answers)
    if proto is None:
        print(f"{path}: no HID++ 2.0 device answered.")
        for index, answer in answers:
            print(f"  index 0x{index:02X}: {answer}")
        sys.exit("Behind a receiver, move the mouse so it's awake. The mouse may also have a device of its own:\n"
                 "see --list, then try --hidraw with it.")
    behind = "" if dev.index == CORDED else f", device {dev.index} behind a receiver"
    print(f"{path}: HID++ {proto[0]}.{proto[1]}{behind}")

    if args.buttons:
        spy_index = dev.feature_index(0x8110)
        if not spy_index:
            sys.exit("This mouse has no Mouse Button Spy (0x8110), so it can't report its buttons.")
        try:
            name = read_name(dev, dev.feature_index(0x0005))
        except (HidppError, TimeoutError, TypeError):
            name = "?"
        if not sys.stdin.isatty():
            sys.exit("Run --buttons in a terminal: it waits for Enter to skip a button.")
        for sig in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(sig, signal.default_int_handler)  # so the spy gets stopped
        answers, count = button_test(dev, spy_index)
        lines = button_lines(name, count, answers)
        print("\n" + "\n".join(lines))
        saved = save_for_issue(BUTTONS_FILE, "hidpp_probe.py --buttons", lines)
        print(f"\nSaved to {saved}: paste what's in it into the GitHub issue.")
        return

    result = probe(dev, args.onboard)
    result["protocol"] = f"{proto[0]}.{proto[1]}"
    print("\n".join(describe(result)))
    if args.json:
        with open(args.json, "w") as out:
            json.dump(result, out, indent=2)


if __name__ == "__main__":
    main()
