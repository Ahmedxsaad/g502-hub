"""The G502's HID++ features: onboard profiles, DPI, report rate, LEDs, button spy, battery.

Function numbers and payloads come from docs/protocol.md.
"""

import fcntl
import functools
import glob
import os
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass

from . import onboard
from .hidpp import CORDED, ERR_BUSY, ERR_HARDWARE, Hidpp, HidppError, hidpp_nodes, phys_index

VID = 0x046D
HERO_POSITIONS = tuple(range(11))


@dataclass(frozen=True)
class Model:
    """A supported mouse: everything about it the app needs, in one place.

    `name` is how the app shows it. `device_name` is what it answers to DeviceName (0x0005), which
    is how it's found behind a receiver, when that isn't `name`. `device_id` is what profile files record: one per model, however
    it's connected (its cable's id). `positions[slot]` is where button slot `slot` sits on the
    mouse, as the G502 HERO's slot number for that spot (its names and its place on the photo).
    `photo` picks its picture in gui/photo.py PHOTOS.

    USB product ids: `cable` for the mouse plugged in, `nodes` for the node the kernel gives it
    behind a receiver, `receivers` for the receivers it pairs with. The permission rule is made
    from these (g502hub/udev.py). Adding a mouse: docs/adding-a-mouse.md.
    """
    name: str
    device_id: str
    positions: tuple = HERO_POSITIONS
    photo: str = "hero"
    cable: tuple = ()
    nodes: tuple = ()
    receivers: tuple = ()
    device_name: str = None

    @property
    def answers_to(self):
        """Its DeviceName (0x0005)."""
        return self.device_name or self.name

    @property
    def slug(self):
        """For file names, e.g. "g502-x-lightspeed" (its README screenshot)."""
        return self.name.lower().replace(" ", "-")


HERO = Model("G502 HERO", "046d:c08b", cable=(0xC08B,))
# Keeps its profiles like the HERO (format 2), in 3 slots of 256-byte sectors (#7)
PROTEUS_SPECTRUM = Model("G502 Proteus Spectrum", "046d:c332", cable=(0xC332,))
# The G502 X family: the HERO's buttons in the same places, numbered differently. Forward and
# sniper swap, the wheel tilts come before G9 and the two left buttons last (#6).
X_POSITIONS = (0, 1, 2, 3, 5, 4, 10, 9, 8, 7, 6)
# Profile format 3 (or 10 on newer firmware such as MPM 30.01.B0019, which also replaces
# 0x2201/0x8060 with 0x2202/0x8061), no RGB, a battery.
# Pairs with its own LIGHTSPEED receiver and the one built into the POWERPLAY mousepad (#14).
X_LIGHTSPEED = Model("G502 X LIGHTSPEED", "046d:c098", positions=X_POSITIONS, photo="x",
                     cable=(0xC098,), nodes=(0x409F,), receivers=(0xC547, 0xC53A))
# The wired-only G502 X: profile format 4, laid out like 2 and 3. No RGB, no battery. Its
# button test matches the X LIGHTSPEED's (#15).
X_WIRED = Model("G502 X", "046d:c099", positions=X_POSITIONS, photo="x", cable=(0xC099,))
# The first G502 ("Tunable FPS Gaming Mouse G502"): the HERO's shape and button order, profile
# format 1 (same layout) in 3 slots of 256-byte sectors. Its lights use 0x1300 LED Control,
# which the app doesn't speak, so it has no Lighting page (#16).
PROTEUS_CORE = Model("G502 Proteus Core", "046d:c07d", cable=(0xC07D,))
# The G502 X PLUS: the X LIGHTSPEED with lights, on the same receivers. Profile format 5, laid
# out like the others. Its lights use 0x8071 RGB Effects, enumerated like 0x8070 but with each
# request carrying a zone/effect selector (#19).
X_PLUS = Model("G502 X PLUS", "046d:c095", positions=X_POSITIONS, photo="x",
               cable=(0xC095,), nodes=(0x4099,), receivers=(0xC547, 0xC53A))
# The G502 LIGHTSPEED, the wireless HERO: its shape, its buttons in its order, its two light
# zones. Profile format 3, like the X LIGHTSPEED. Its battery is 0x1001 Battery Voltage: the app
# shows the level Linux reads from it (#22). It comes with the c539 LIGHTSPEED receiver (#9, #31)
# and pairs with a POWERPLAY mousepad (c53a).
LIGHTSPEED = Model("G502 LIGHTSPEED", "046d:c08d", cable=(0xC08D,), nodes=(0x407F,), receivers=(0xC539, 0xC53A),
                   device_name="G502 LIGHTSPEED Wireless Gaming Mouse")

ALL_MODELS = (HERO, PROTEUS_SPECTRUM, PROTEUS_CORE, LIGHTSPEED, X_LIGHTSPEED, X_WIRED, X_PLUS)
# By the product id of the hidraw node: the mouse on its cable, or the node the kernel gives
# it behind its receiver. Cables come first: find_mouse() tries them in this order.
MODELS = {pid: m for m in ALL_MODELS for pid in m.cable} | {pid: m for m in ALL_MODELS for pid in m.nodes}
# Receivers, for kernels that give the mouse no node of its own: the mice paired to each, by name
POWERPLAY = 0xC53A  # the receiver built into the POWERPLAY mousepad
RECEIVERS = {}
for _m in ALL_MODELS:
    for _r in _m.receivers:
        RECEIVERS.setdefault(_r, {})[_m.answers_to] = _m

ROOT, FEATURE_SET, FW_VERSION, DEVICE_NAME = 0x0000, 0x0001, 0x0003, 0x0005
ADJUSTABLE_DPI, EXTENDED_ADJUSTABLE_DPI = 0x2201, 0x2202
REPORT_RATE, EXTENDED_ADJUSTABLE_REPORT_RATE = 0x8060, 0x8061
COLOR_LED_EFFECTS, ONBOARD_PROFILES, BUTTON_SPY = 0x8070, 0x8100, 0x8110
RGB_EFFECTS = 0x8071
LED_CONTROL = 0x1300  # the lights that show the DPI level and the profile
# HID++ function numbers are nibbles here; Solaar's 0x10 (set effect) and 0x50 (manageSwControl)
# are the same calls written as a 16-bit request id. 0x8071 manageSwControl: subfn 1, mode 3 =
# software, flags 0x04 = keep the firmware's NvConfig (idle/sleep settings) while we own the LEDs.
# These are the exact bytes Solaar sends; release hands the LEDs back to the firmware.
RGB_SW_ACTIVE, RGB_SW_RELEASE = b"\x01\x03\x04", b"\x01\x00\x00"
BATTERY_VOLTAGE, UNIFIED_BATTERY = 0x1001, 0x1004

# 0x8061 ExtendedAdjustableReportRate bit/index -> Hz (indices 0..3 correspond to 8, 4, 2, 1 ms)
EXTENDED_REPORT_RATES_HZ = (125, 250, 500, 1000, 2000, 4000, 8000)
EXTENDED_RATE_TO_MS = {0: 8, 1: 4, 2: 2, 3: 1}
MS_TO_EXTENDED_RATE = {8: 0, 4: 1, 2: 2, 1: 3, 0.5: 4, 0.25: 5, 0.125: 6}

MODE_ONBOARD, MODE_HOST = 1, 2
ROM = 0x0100  # memory type 1 = read-only factory profiles
SYS_CLASS = "/sys/class"  # tests point this at a made-up tree


class DeviceNotFound(Exception):
    pass


class DeviceAsleep(DeviceNotFound):
    """A wireless mouse's receiver is there, but the mouse doesn't answer."""

    def __init__(self, model):
        super().__init__(f"The {model} is asleep or out of range. Move it to wake it up.")
        self.model = model


class NoPermission(DeviceNotFound):
    """The mouse is there but this user may not open it (the udev rule is missing)."""


class WriteRejected(IOError):
    """The sector the mouse received didn't match its CRC, so it arrived damaged."""


def _exclusive(method):
    """Run a multi-request device method under G502.exclusive()."""
    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with self.exclusive():
            return method(self, *args, **kwargs)
    return wrapper


def parse_dpi_ranges(payload):
    """[(lo, hi, step), ...] from a 0x2201 / 0x2202 DPI list: BE16 values where
    0xE000|step marks a range between its neighbours, terminated by 0."""
    values = [int.from_bytes(payload[i:i + 2], "big") for i in range(0, len(payload) - 1, 2)]
    values = values[:values.index(0)] if 0 in values else values
    ranges = []
    i, covered = 0, False
    while i < len(values):
        v = values[i]
        if v >> 13 == 0b111:
            i += 1
            covered = False
            continue
        if i + 2 < len(values) and values[i + 1] >> 13 == 0b111 and values[i + 2] >> 13 != 0b111:
            step = (values[i + 1] & 0x1FFF) or 1
            ranges.append((v, values[i + 2], step))
            i += 2
            covered = True
        else:
            if not covered:
                ranges.append((v, v, 1))
            i += 1
            covered = False
    return ranges


def dpi_range_summary(ranges):
    """(min, max, step) summary of piecewise DPI ranges (step is the finest range step)."""
    steps = [step for lo, hi, step in ranges if lo < hi]
    return min(lo for lo, _, _ in ranges), max(hi for _, hi, _ in ranges), (min(steps) if steps else 1)


def parse_dpi_list(payload):
    """(min, max, step) from a 0x2201 / 0x2202 DPI list: BE16 values where 0xE000|step
    marks a range between its neighbours, terminated by 0."""
    return dpi_range_summary(parse_dpi_ranges(payload))


def valid_dpi(dpi, ranges):
    """True if `dpi` is an exact supported value in any (lo, hi, step) segment."""
    return any(lo <= dpi <= hi and ((dpi - lo) % step == 0 or dpi == hi) for lo, hi, step in ranges)


def snap_dpi(dpi, ranges):
    """Nearest valid DPI value across all (lo, hi, step) segments."""
    best = None
    for lo, hi, step in ranges:
        if dpi <= lo:
            candidates = (lo,)
        elif dpi >= hi:
            candidates = (hi,)
        else:
            k = round((dpi - lo) / step)
            cand = lo + k * step
            candidates = (lo + (k - 1) * step, hi) if cand > hi else (cand,)
        for cand in candidates:
            key = (abs(cand - dpi), cand)
            if best is None or key < best[0]:
                best = (key, int(cand))
    return best[1] if best is not None else int(round(dpi))


def step_dpi(dpi, steps, ranges):
    """Move `steps` valid steps up (> 0) or down (< 0) across piecewise DPI ranges."""
    ordered = sorted(ranges)
    cur = int(dpi)
    if not ordered or steps == 0:
        return cur
    if steps > 0:
        for _ in range(steps):
            nxt = cur
            for lo, hi, step in ordered:
                if hi <= cur:
                    continue
                if cur < lo:
                    nxt = lo
                else:
                    nxt = min(hi, lo + ((cur - lo) // step + 1) * step)
                break
            if nxt == cur:
                break
            cur = nxt
    else:
        for _ in range(-steps):
            prv = cur
            for lo, hi, step in reversed(ordered):
                if lo >= cur:
                    continue
                if cur > hi:
                    prv = hi
                else:
                    prv = lo + ((cur - lo - 1) // step) * step
                break
            if prv == cur:
                break
            cur = prv
    return cur


@dataclass
class OnboardInfo:
    memory_model: int
    profile_format: int
    macro_format: int
    profile_count: int
    rom_profile_count: int
    button_count: int
    sector_count: int
    sector_size: int
    mechanical_layout: int
    various_info: int

    @property
    def has_gshift(self):
        return self.mechanical_layout & 0x03 == 2

    @property
    def has_dpi_shift(self):
        return (self.mechanical_layout & 0x0C) >> 2 == 2


@dataclass
class LedZone:
    index: int
    location: int
    effects: dict  # effect id -> effect index in this zone
    feature: int = COLOR_LED_EFFECTS  # 0x8070 or 0x8071: each has its own set-function

    @property
    def name(self):
        return {1: "primary", 2: "logo"}.get(self.location, f"location-{self.location}")


def is_rgb(zones):
    """Lights driven through 0x8071 (the X PLUS): they need a claim to write to, and their profile
    lighting shows by reloading the profile."""
    return any(getattr(z, "feature", None) == RGB_EFFECTS for z in zones)


def led_block(zone, zones):
    """Which of a profile's two LED blocks stores a lighting zone's effect: its own, except on the
    X PLUS. Its one zone is block 1; block 0 is the DPI indicator, which stays the firmware's."""
    return 1 if len(zones) == 1 and is_rgb(zones) else zone


def saved_leds(profile, zones):
    """{zone: LedEffect} a profile stores for the mouse's zones."""
    return {z: profile.leds[led_block(z, zones)] for z in range(min(len(zones), len(profile.leds)))}


def _rgb8071_params(effect):
    """0x8071 effect parameters (Solaar's LEDEffects layout), not 0x8070 profile bytes.

    Cycle's period lives at bytes 5-6 and intensity at 7; Breathe uses colour at 0-2,
    period at 3-4 and intensity at 6. Writing 0x8070's offsets makes the mouse read a
    tiny period (a blur of colours). Ramp/form stay 0: 0x8071 rejects those markers.
    """
    p = bytearray(10)
    period = (min(0xFFFF, max(0, int(effect.period_ms))).to_bytes(2, "big")
              if effect.effect in (0x03, 0x0A) else b"")
    brightness = min(100, max(0, effect.brightness))
    if effect.effect == 0x01:  # Static
        p[0:3] = bytes(effect.color)
    elif effect.effect == 0x0A:  # Breathe
        p[0:3] = bytes(effect.color)
        p[3:5] = period
        p[6] = brightness
    elif effect.effect == 0x03:  # Cycle
        p[5:7] = period
        p[7] = brightness
    return bytes(p)


def find_mouse():
    """(hidraw path, product id, device index) of the first supported mouse plugged in."""
    nodes = hidpp_nodes(VID)
    for product_id in MODELS:
        for path, product, phys in nodes:
            if product == product_id:
                return path, product_id, phys_index(phys)
    for path, product, phys in nodes:
        if product in RECEIVERS and phys_index(phys) == CORDED:
            index = paired_index(path, RECEIVERS[product])
            if index:
                return path, product, index
    raise DeviceNotFound("No supported G502 found (is it plugged in?)")


def kernel_battery(path, nodes=()):
    """(percent, charging) of the battery hid-logitech-hidpp reads for the mouse on this hidraw
    node, or None. Its power supply hangs off the node's HID device; opened through a receiver,
    off the receiver's child whose product id is one of `nodes`."""
    hid = os.path.realpath(f"{SYS_CLASS}/hidraw/{os.path.basename(path)}/device")
    supplies = sorted(glob.glob(f"{hid}/power_supply/*"))
    for node in nodes:
        supplies += sorted(glob.glob(f"{hid}/*:{VID:04X}:{node:04X}.*/power_supply/*"))
    for supply in supplies:
        try:
            with open(f"{supply}/capacity") as f:
                percent = int(f.read())
            with open(f"{supply}/status") as f:
                status = f.read().strip()
        except (OSError, ValueError):
            continue
        return percent, status == "Charging"
    return None


def paired_index(path, names):
    """The device index of the first mouse behind this receiver whose name is in `names`."""
    try:
        hidpp = Hidpp(path)
    except OSError:
        return None
    try:
        for index in range(1, 7):
            hidpp.index, hidpp._features = index, {0x0000: 0}
            try:
                if hidpp.protocol_version(timeout=0.3, retries=0)[0] < 2:
                    continue
                if _read_name(lambda fn, params=b"": hidpp.request(hidpp.feature_index(DEVICE_NAME), fn, params)) in names:
                    return index
            except (HidppError, TimeoutError, TypeError):
                continue
    finally:
        hidpp.close()
    return None


def _read_name(call):
    length = call(0)[0]
    name = b""
    while len(name) < length:
        name += call(1, [len(name)])
    return name[:length].decode(errors="replace")


class G502:
    _paired_name = None  # through a receiver several models pair with: what the mouse calls itself

    _rgb_claimed = False  # 0x8071: whether we hold the lights (it refuses writes otherwise)
    _button_count = None  # 0x8110's, read once
    _dpi_light = None  # 0x1300: which light shows the DPI level, read once; -1: none does
    dpi_lights_ours = False  # whether the mouse leaves them to us now
    guard = None  # while a computer profile is on: puts the mouse back if the app dies (hostmode.py)
    _lock_fd, _lock_depth = None, 0  # exclusive()'s file, open from its first use until close()

    def __init__(self, path=None, product_id=0xC08B, index=CORDED):
        if path is None:
            path, product_id, index = find_mouse()
        self.product_id, self.index = product_id, index
        try:
            self.hidpp = Hidpp(path, index)
        except PermissionError:
            raise NoPermission(f"no permission on {path}: install udev/70-g502-hub.rules") from None
        self.path = path
        self._onboard_info = None
        self._zones = None
        self._dpi_ranges = {}
        self._dpi_caps = {}
        if self.wireless:
            try:
                self._look_behind_receiver()
            except BaseException:  # whoever asked gets no G502 to close, so the node would stay open
                self.hidpp.close()
                raise

    def _look_behind_receiver(self):
        try:
            self.hidpp.protocol_version(timeout=0.5, retries=0)
        except (HidppError, TimeoutError):
            raise DeviceAsleep(self.model) from None
        if len(RECEIVERS.get(self.product_id, ())) > 1:
            try:
                self._paired_name = self.name()
            except (HidppError, TimeoutError):
                pass

    @property
    def info(self):
        """The Model: through a receiver, the mouse paired to it."""
        if self.product_id in MODELS:
            return MODELS[self.product_id]
        paired = RECEIVERS.get(self.product_id, {"": HERO})
        return paired.get(self._paired_name) or next(iter(paired.values()))

    @property
    def model(self):
        return self.info.name

    @property
    def device_id(self):
        """vendor:product, as profile files record it."""
        return self.info.device_id

    @property
    def wireless(self):
        return self.index != CORDED

    @property
    def connection(self):
        """How it's connected, for the window to say: "cable", "receiver" (its LIGHTSPEED one),
        "powerplay" (the receiver in the mousepad) or "wireless" (the kernel's node for a mouse behind
        a receiver, which doesn't say which)."""
        if not self.wireless:
            return "cable"
        if self.product_id == POWERPLAY:
            return "powerplay"
        return "receiver" if self.product_id in RECEIVERS else "wireless"

    def close(self):
        if self.guard is not None:
            self.guard.give_up()
            self.guard = None
        self.hidpp.close()
        if self._lock_fd is not None:
            os.close(self._lock_fd)  # which lets go of the lock too
            self._lock_fd = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _has_feature(self, feature_id):
        return self.hidpp.feature_index(feature_id) is not None

    def _call(self, feature_id, function, params=b"", **kw):
        idx = self.hidpp.feature_index(feature_id)
        if idx is None:
            raise HidppError(0x09, feature_id, function)
        return self.hidpp.request(idx, function, params, **kw)

    # ------------------------------------------------------------ identity

    def features(self):
        """[(index, feature id, type flags, version)] for every feature."""
        count = self._call(FEATURE_SET, 0)[0]
        out = [(0, ROOT, 0, 0)]
        for i in range(1, count + 1):
            r = self._call(FEATURE_SET, 1, [i])
            out.append((i, int.from_bytes(r[0:2], "big"), r[2], r[3]))
        return out

    def name(self):
        return _read_name(lambda fn, params=b"": self._call(DEVICE_NAME, fn, params))

    def firmware(self):
        entities = []
        for e in range(self._call(FW_VERSION, 0)[0]):
            r = self._call(FW_VERSION, 1, [e])
            prefix = r[1:4].decode(errors="replace").strip("\0 ")
            entities.append((r[0] & 0x0F, f"{prefix} {r[4]:02X}.{r[5]:02X}.B{int.from_bytes(r[6:8], 'big'):04X}"))
        return entities

    # ------------------------------------------------------------ onboard profiles

    def onboard_info(self):
        if self._onboard_info is None:
            r = self._call(ONBOARD_PROFILES, 0)
            self._onboard_info = OnboardInfo(
                r[0], r[1], r[2], r[3], r[4], r[5], r[6],
                int.from_bytes(r[7:9], "big"), r[9], r[10])
        return self._onboard_info

    def get_mode(self):
        return self._call(ONBOARD_PROFILES, 2)[0]

    def set_mode(self, mode):
        if mode not in (MODE_ONBOARD, MODE_HOST):
            raise ValueError("mode must be 1 (onboard) or 2 (host)")
        if mode == MODE_ONBOARD and self._rgb_claimed:
            self.set_led_software_control(False)  # hand the LEDs back before profile writes
        self._call(ONBOARD_PROFILES, 1, [mode])

    def get_current_profile(self):
        """The active profile's sector, e.g. 0x0002 for user profile 2."""
        r = self._call(ONBOARD_PROFILES, 4)
        return r[0] << 8 | r[1]

    def set_current_profile(self, sector):
        # Hand 0x8071 LEDs back first, so the profile's own lighting shows
        if self._rgb_claimed:
            self.set_led_software_control(False)
        self._call(ONBOARD_PROFILES, 3, sector.to_bytes(2, "big"))

    @contextmanager
    def exclusive(self, timeout=10.0):
        """Keep other programs off the mouse during a multi-request sequence.

        Memory reads and writes are several requests long; another program
        talking to the mouse in between can break them.
        """
        if self._lock_depth == 0:
            if self._lock_fd is None:
                runtime = os.environ.get("XDG_RUNTIME_DIR") or os.path.join(
                    tempfile.gettempdir(), f"g502-hub-lock-{os.getuid()}")
                os.makedirs(runtime, mode=0o700, exist_ok=True)
                self._lock_fd = os.open(os.path.join(runtime, "g502-hub.lock"), os.O_RDWR | os.O_CREAT, 0o600)
            deadline = time.monotonic() + timeout
            while True:
                try:
                    fcntl.flock(self._lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() > deadline:
                        raise IOError("another program is busy with the mouse; try again") from None
                    time.sleep(0.02)
        self._lock_depth += 1
        try:
            yield
        finally:
            self._lock_depth -= 1
            if self._lock_depth == 0 and self._lock_fd is not None:  # None: the mouse was closed meanwhile
                fcntl.flock(self._lock_fd, fcntl.LOCK_UN)

    @_exclusive
    def reload_current_profile(self, dpi_index=None):
        """Make the firmware re-read the active profile after it was rewritten.

        Selecting the profile that is already active does nothing, so hop to
        another enabled slot and straight back (disabled slots and factory
        profiles can't be selected). With no other enabled slot, as G HUB often
        leaves the mouse, leave host mode instead: that reloads it too.
        Afterwards go to DPI level `dpi_index`, or back to the one the user was on.
        """
        if self._rgb_claimed:
            self.set_led_software_control(False)
        current = self.get_current_profile()
        if dpi_index is None:
            dpi_index = self.get_current_dpi_index()
        others = [e.sector for e in self.read_directory().entries if e.sector != current and e.enabled]
        if others:
            self.set_current_profile(others[0])
            self.set_current_profile(current)
        else:
            self.set_mode(MODE_HOST)
            self.set_mode(MODE_ONBOARD)
        # Loading resets to the default DPI level; keep the one the user was on
        if dpi_index < len(self.read_profile(current).dpi_levels()):
            self.set_current_dpi_index(dpi_index)

    def get_current_dpi_index(self):
        return self._call(ONBOARD_PROFILES, 11)[0]

    def set_current_dpi_index(self, index):
        if not 0 <= index <= 4:
            raise ValueError("DPI index must be 0-4")
        self._call(ONBOARD_PROFILES, 12, [index])

    @_exclusive
    def read_sector(self, sector):
        size = self.onboard_info().sector_size
        data = bytearray(size)
        for off in range(0, size, 16):
            start = min(off, size - 16)  # the firmware rejects offsets past size-16
            r = self._call(ONBOARD_PROFILES, 5, sector.to_bytes(2, "big") + start.to_bytes(2, "big"))
            data[start:start + 16] = r[:16]
        return bytes(data)

    @_exclusive
    def write_sector(self, sector, data, allow_bad_crc=False):
        """Write a full sector and verify it by reading it back.

        Refuses ROM and out-of-range sectors. A sector with a bad CRC (such as
        an erased one) is only written with allow_bad_crc: the firmware stores
        it, answers HARDWARE_ERROR and then ignores the sector.

        If the write still fails after its retries, the sector's old contents
        are written back, so a failed save doesn't leave a profile the mouse
        refuses to load (#15).
        """
        info = self.onboard_info()
        if sector >= ROM or sector >= info.sector_count:
            raise ValueError(f"sector 0x{sector:04X} is not writable")
        if len(data) != info.sector_size:
            raise ValueError(f"sector data must be {info.sector_size} bytes")
        sealed = onboard.crc_ok(data)
        if not sealed and not allow_bad_crc:
            raise ValueError("refusing to write a sector with a bad CRC")
        old = self.read_sector(sector)
        try:
            self._write_verified(sector, data)
        except (OSError, HidppError) as e:
            try:
                self._write_verified(sector, old)
            except (OSError, HidppError):
                raise IOError(f"{e}. Putting the old contents back failed too: restore a backup from "
                              "~/.local/share/g502-hub/backups (g502hub restore FILE)") from e
            raise IOError(f"{e}. Nothing changed: the old contents are back") from e

    def _write_verified(self, sector, data):
        # A whole-sector write is safe to repeat, so a busy or silent mouse, or one that got
        # the sector damaged, gets two more tries
        sealed = onboard.crc_ok(data)
        for attempt in range(3):
            try:
                self._write_once(sector, data, sealed)
                break
            except (TimeoutError, HidppError, WriteRejected) as e:
                if attempt == 2 or (isinstance(e, HidppError) and not e.means(ERR_BUSY)):
                    raise
                time.sleep(0.05)
        if self.read_sector(sector) != bytes(data):
            raise IOError(f"read-back of sector 0x{sector:04X} does not match what was written")

    def _write_once(self, sector, data, sealed):
        self._call(ONBOARD_PROFILES, 6, sector.to_bytes(2, "big") + b"\0\0" +
                   len(data).to_bytes(2, "big"), retries=0)
        for off in range(0, len(data), 16):
            self._call(ONBOARD_PROFILES, 7, data[off:off + 16].ljust(16, b"\xff"), retries=0)
        try:
            self._call(ONBOARD_PROFILES, 8, retries=0)
        except HidppError as e:
            if not e.means(ERR_HARDWARE):
                raise
            if sealed:
                raise WriteRejected(f"sector 0x{sector:04X} arrived damaged at the mouse") from e

    def user_directory(self):
        """The user profile directory, or None while the mouse still runs its factory profiles."""
        return onboard.Directory.decode(self.read_sector(0x0000))

    def read_directory(self):
        """The user profile directory, or the ROM one if the user one was never written."""
        return self.user_directory() or onboard.Directory.decode(self.read_sector(ROM))

    @_exclusive
    def init_user_profiles(self):
        """Copy the factory profiles into the user area, as G HUB does on first use.

        A mouse G HUB never set up has an erased user area and runs its ROM
        profiles, which can't be written (#12). Each one is copied to user
        sector 1, 2… (ROM sectors carry no CRC, so the copy gets one), the
        directory is written last, so a failure leaves the mouse on its factory
        profiles, and then the mouse moves to the copy of the profile it was on.
        """
        info = self.onboard_info()
        rom = onboard.Directory.decode(self.read_sector(ROM)).entries[:info.profile_count]
        for n, entry in enumerate(rom, 1):
            self.write_sector(n, onboard.seal(self.read_sector(entry.sector)))
        entries = [onboard.DirEntry(n, entry.enabled) for n, entry in enumerate(rom, 1)]
        self.write_sector(0x0000, onboard.Directory(entries).encode(info.sector_size))
        current = self.get_current_profile()
        for n, entry in enumerate(rom, 1):
            if entry.sector == current:
                self.set_current_profile(n)

    def read_profile(self, sector):
        return onboard.Profile.decode(self.read_sector(sector))

    def write_profile(self, sector, profile):
        self.write_sector(sector, profile.encode())

    # ------------------------------------------------------------ DPI and report rate

    def _extended_dpi_caps(self, sensor=0):
        """Capability byte of 0x2202 getSensorCapabilities (b0 separate Y, b1 LOD)."""
        if sensor not in self._dpi_caps:
            self._dpi_caps[sensor] = self._call(EXTENDED_ADJUSTABLE_DPI, 1, [sensor])[2]
        return self._dpi_caps[sensor]

    @_exclusive
    def _read_extended_dpi_ranges(self, sensor=0, direction=0):
        """Read all 13-byte pages of 0x2202 getSensorDpiRanges until the BE16 0x0000 terminator."""
        raw = bytearray()
        for page in range(32):
            try:
                r = self._call(EXTENDED_ADJUSTABLE_DPI, 2, [sensor, direction, page])
            except HidppError as e:
                if page > 0 and e.code in (0x02, 0x03):
                    break
                raise
            raw += r[3:16]
            if any(raw[i] == 0 and raw[i + 1] == 0 for i in range(0, len(raw) - 1, 2)):
                break
        return parse_dpi_ranges(raw)

    def dpi_ranges(self, sensor=0):
        """[(lo, hi, step), ...] from 0x2202 or 0x2201, read once per connection."""
        if sensor not in self._dpi_ranges:
            if self._has_feature(EXTENDED_ADJUSTABLE_DPI):
                self._dpi_ranges[sensor] = self._read_extended_dpi_ranges(sensor)
            else:
                self._dpi_ranges[sensor] = parse_dpi_ranges(self._call(ADJUSTABLE_DPI, 1, [sensor])[1:])
        return list(self._dpi_ranges[sensor])

    def dpi_range(self, sensor=0):
        """(min, max, step) summary from the sensor's DPI list."""
        return dpi_range_summary(self.dpi_ranges(sensor))

    def get_dpi(self, sensor=0):
        if self._has_feature(EXTENDED_ADJUSTABLE_DPI):
            r = self._call(EXTENDED_ADJUSTABLE_DPI, 5, [sensor])
            return int.from_bytes(r[1:3], "big") or int.from_bytes(r[3:5], "big")
        r = self._call(ADJUSTABLE_DPI, 2, [sensor])
        return int.from_bytes(r[1:3], "big") or int.from_bytes(r[3:5], "big")

    def set_dpi(self, dpi, sensor=0, dpi_y=None):
        """Temporary in onboard mode: the next profile or DPI change overrides it."""
        if self._has_feature(EXTENDED_ADJUSTABLE_DPI):
            caps = self._extended_dpi_caps(sensor)
            y = (dpi if dpi_y is None else dpi_y) if (caps & 0x01) else 0
            if caps & 0x02:
                with self.exclusive():
                    lod = self._call(EXTENDED_ADJUSTABLE_DPI, 5, [sensor])[9]
                    self._call(EXTENDED_ADJUSTABLE_DPI, 6,
                               bytes([sensor]) + dpi.to_bytes(2, "big") + y.to_bytes(2, "big") + bytes([lod]))
            else:
                self._call(EXTENDED_ADJUSTABLE_DPI, 6,
                           bytes([sensor]) + dpi.to_bytes(2, "big") + y.to_bytes(2, "big") + b"\x00")
            return
        self._call(ADJUSTABLE_DPI, 3, bytes([sensor]) + dpi.to_bytes(2, "big"))

    def report_intervals(self):
        """Supported report intervals in ms."""
        if self._has_feature(EXTENDED_ADJUSTABLE_REPORT_RATE):
            mask = int.from_bytes(self._call(EXTENDED_ADJUSTABLE_REPORT_RATE, 1)[:2], "big")
            return sorted(ms for bit, ms in EXTENDED_RATE_TO_MS.items() if mask & (1 << bit))
        mask = self._call(REPORT_RATE, 0)[0]
        return [n + 1 for n in range(8) if mask & (1 << n)]

    def report_rates_hz(self):
        """Supported report rates in Hz, highest first."""
        if self._has_feature(EXTENDED_ADJUSTABLE_REPORT_RATE):
            mask = int.from_bytes(self._call(EXTENDED_ADJUSTABLE_REPORT_RATE, 1)[:2], "big")
            return sorted((hz for bit, hz in enumerate(EXTENDED_REPORT_RATES_HZ) if mask & (1 << bit)), reverse=True)
        return [1000 // ms for ms in self.report_intervals() if ms]

    def get_report_interval(self):
        if self._has_feature(EXTENDED_ADJUSTABLE_REPORT_RATE):
            idx = self._call(EXTENDED_ADJUSTABLE_REPORT_RATE, 2)[0]
            if idx in EXTENDED_RATE_TO_MS:
                return EXTENDED_RATE_TO_MS[idx]
            if idx < len(EXTENDED_REPORT_RATES_HZ):
                return 1000 / EXTENDED_REPORT_RATES_HZ[idx]
            return None
        return self._call(REPORT_RATE, 1)[0]

    def get_report_rate_hz(self):
        """Current report rate in Hz, or None if unknown."""
        if self._has_feature(EXTENDED_ADJUSTABLE_REPORT_RATE):
            idx = self._call(EXTENDED_ADJUSTABLE_REPORT_RATE, 2)[0]
            return EXTENDED_REPORT_RATES_HZ[idx] if idx < len(EXTENDED_REPORT_RATES_HZ) else None
        ms = self.get_report_interval()
        return 1000 // ms if ms else None

    def set_report_interval(self, ms):
        if self._has_feature(EXTENDED_ADJUSTABLE_REPORT_RATE):
            idx = MS_TO_EXTENDED_RATE.get(ms)
            if idx is None:
                raise ValueError(f"unsupported report interval {ms} ms")
            self._call(EXTENDED_ADJUSTABLE_REPORT_RATE, 3, [idx])
            return
        self._call(REPORT_RATE, 2, [ms])

    # ------------------------------------------------------------ LEDs

    def _led_feature(self):
        """The RGB feature this mouse speaks: 0x8070, 0x8071, or None."""
        for fid in (COLOR_LED_EFFECTS, RGB_EFFECTS):
            if self.hidpp.feature_index(fid) is not None:
                return fid
        return None

    def led_zones(self):
        """The lighting zones; none on a mouse without RGB (no 0x8070/0x8071)."""
        if self._zones is None:
            self._zones = []
            fid = self._led_feature()
            if fid == COLOR_LED_EFFECTS:
                for z in range(self._call(COLOR_LED_EFFECTS, 0)[0]):
                    zi = self._call(COLOR_LED_EFFECTS, 1, [z])
                    effects = {}
                    for e in range(zi[3]):
                        ei = self._call(COLOR_LED_EFFECTS, 2, [z, e])
                        effects[int.from_bytes(ei[2:4], "big")] = e
                    self._zones.append(LedZone(z, int.from_bytes(zi[1:3], "big"), effects))
            elif fid == RGB_EFFECTS:
                # 0x8071 getInfo (fn 0) takes [clusterIdx, effectIdx, typeOfInfo]; FF FF 00 asks
                # for the device summary. Cluster and effect info use the same function with
                # [zone, FF, 00] and [zone, effectIdx, 00] (the layout Solaar's RGBEffectsInfo uses).
                info = self._call(RGB_EFFECTS, 0, b"\xff\xff\x00")
                count = info[2]  # !BBBHH: byte 2 is the zone count
                for z in range(count):
                    zi = self._call(RGB_EFFECTS, 0, bytes([z, 0xFF, 0x00]))
                    location = int.from_bytes(zi[2:4], "big")  # !HB at offset 1: location, effect count
                    effects = {}
                    for e in range(zi[4]):
                        ei = self._call(RGB_EFFECTS, 0, bytes([z, e, 0]))
                        effects[int.from_bytes(ei[2:4], "big")] = e  # !BBHHH: effect id at bytes 2-3
                    self._zones.append(LedZone(z, location, effects, feature=RGB_EFFECTS))
        return self._zones

    def set_led(self, zone, effect, persistence=0):
        """Show an LedEffect on a zone right now. persistence 0 = RAM only."""
        z = self.led_zones()[zone]
        if effect.effect not in z.effects:
            raise ValueError(f"zone {zone} has no effect 0x{effect.effect:02X}")
        if z.feature == RGB_EFFECTS:
            # 0x8071 refuses writes while the firmware owns the LEDs (HID++ 0x05). Claim once,
            # for the whole live session; repeated 30 fps writes must not re-claim each frame.
            if not self._rgb_claimed:
                self.set_led_software_control(True)
            # 0x8071 setRgbClusterEffect (fn 1, Solaar's request id 0x10):
            # [zone, effectIdx, p0..p9, 0x01], the exact 13-byte write Solaar sends (the trailing
            # 0x01 is not the 0x8070 persistence byte). Its parameter offsets differ from the
            # profile's 0x8070 layout — see _rgb8071_params. `persistence` has no 0x8071 equivalent.
            params = _rgb8071_params(effect)
            self._call(RGB_EFFECTS, 1, bytes([z.index, z.effects[effect.effect]]) + params + b"\x01")
            return
        params = effect.encode()[1:]
        if effect.effect == 0x01:
            params = params[:3] + b"\x02" + params[4:]  # no ramp, as G HUB does for live colors
        self._call(COLOR_LED_EFFECTS, 3, bytes([zone, z.effects[effect.effect]]) + params + bytes([persistence]))

    def dpi_light(self):
        """Which light of 0x1300 shows the DPI level (on the HERO, three lamps), or None."""
        if self._dpi_light is None:
            light = -1
            if self._has_feature(LED_CONTROL):
                for i in range(self._call(LED_CONTROL, 0)[0]):
                    info = self._call(LED_CONTROL, 1, [i])
                    if info[1] == 2 and info[4] & 0x02:  # a DPI light that can be turned on
                        light = i
                        break
            self._dpi_light = light
        return None if self._dpi_light < 0 else self._dpi_light

    @_exclusive
    def show_dpi_level(self, level):
        """Light the DPI lights for a level (1-5). The mouse only does that itself on its own profiles.
        In RAM; until release_dpi_lights(), it leaves them to us."""
        light = self.dpi_light()
        if light is not None and 1 <= level <= 5:
            self._call(LED_CONTROL, 3, [1])
            self.dpi_lights_ours = True
            self._call(LED_CONTROL, 5, bytes([light, 0, 2, 0, level]).ljust(16, b"\0"))

    def release_dpi_lights(self):
        if self._has_feature(LED_CONTROL):
            self._call(LED_CONTROL, 3, [0])
        self.dpi_lights_ours = False

    def set_led_software_control(self, on):
        fid = self._led_feature()
        if fid == RGB_EFFECTS:
            if on == self._rgb_claimed:
                return
            # Only claim the RGB pipeline. Solaar also sets 0x8100 to host mode, but that
            # disables every profile on this mouse; the 0x8071 claim alone is enough and
            # leaves DPI, buttons and profile switching untouched (verified on c095).
            self._call(RGB_EFFECTS, 5, RGB_SW_ACTIVE if on else RGB_SW_RELEASE)
            self._rgb_claimed = bool(on)
            return
        if fid == COLOR_LED_EFFECTS:
            self._call(COLOR_LED_EFFECTS, 8, [1, 1] if on else [0, 0])

    # ------------------------------------------------------------ battery

    def battery(self):
        """(percent, charging), or None for a mouse without a battery (or whose level Linux hasn't read).

        From 0x1004 Unified Battery. 0x1001 Battery Voltage only gives a voltage, and the kernel
        driver already turns that into a percentage, so for those mice the app shows the kernel's."""
        if self.hidpp.feature_index(UNIFIED_BATTERY) is not None:
            r = self._call(UNIFIED_BATTERY, 1)  # getStatus: charge %, level, charging status, external power
            return r[0], r[2] in (1, 2)  # 1 charging, 2 charging slowly; 3 full, 0 discharging
        if self.hidpp.feature_index(BATTERY_VOLTAGE) is not None:
            return kernel_battery(self.path, self.info.nodes if self.product_id in RECEIVERS else ())
        return None

    # ------------------------------------------------------------ button spy

    def spy_button_count(self):
        if self._button_count is None:
            self._button_count = self._call(BUTTON_SPY, 0)[0]
        return self._button_count

    @property
    def has_button_spy(self):
        return bool(self.hidpp.feature_index(BUTTON_SPY))

    def spy_start(self):
        self._call(BUTTON_SPY, 1)

    def spy_stop(self):
        self._call(BUTTON_SPY, 2)

    def spy_mapping(self):
        """What the mouse sends for each button in host mode: a HID button (1-16), or 0 for nothing."""
        return list(self._call(BUTTON_SPY, 3)[:self.spy_button_count()])

    def set_button_mapping(self, mapping):
        """Change spy_mapping(); buttons left out send their own HID button. Kept in RAM, and only
        used in host mode; the spy reports every button either way (verified on c08b).

        Returns the buttons held (a mask) when it changed, or None if no button did anything since
        the last request: reports that come before the mouse's answer are from before the change."""
        mapping, count = list(mapping), self.spy_button_count()
        if len(mapping) > count or not all(0 <= n <= 16 for n in mapping):
            raise ValueError(f"bad button mapping {mapping}")
        mapping += range(len(mapping) + 1, count + 1)
        events, spy = self.hidpp.events, self.hidpp.feature_index(BUTTON_SPY)
        events.clear()
        self._call(BUTTON_SPY, 4, bytes(mapping).ljust(16, b"\0"))
        masks = [int.from_bytes(e.params[:2], "big") for e in events if (e.feature_index, e.event_id) == (spy, 0)]
        return masks[-1] if masks else None

    def spy_events(self, timeout):
        """Yield (mask) for each button-state report within `timeout` seconds."""
        idx = self.hidpp.feature_index(BUTTON_SPY)
        for ev in self.hidpp.read_events(timeout):
            if ev.feature_index == idx and ev.event_id == 0:
                yield int.from_bytes(ev.params[0:2], "big")
