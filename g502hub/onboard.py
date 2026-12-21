"""Onboard memory formats of the G502 mice (0x8100 profile formats 1 to 5 and 10, the same layout).

Layouts follow docs/protocol.md §3. Every decoder keeps the bytes it read and
every encoder writes its fields on top of them, so bytes we don't understand
survive a read-modify-write untouched.
"""

from dataclasses import dataclass, field

from . import keys

BUTTON_SLOTS = 16
LED_BLOCK = 11
NAME_UNITS = 24  # UTF-16 code units


def crc16(data, crc=0xFFFF):
    """CRC-16/CCITT-FALSE, as used by Logitech onboard memory."""
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else crc << 1
        crc &= 0xFFFF
    return crc


def crc_ok(sector):
    return crc16(sector[:-2]) == int.from_bytes(sector[-2:], "big")


def seal(sector):
    """Return the sector with a fresh big-endian CRC in its last two bytes."""
    sector = bytearray(sector)
    sector[-2:] = crc16(sector[:-2]).to_bytes(2, "big")
    return bytes(sector)


# ---------------------------------------------------------------- bindings

SPECIAL = {
    0x00: "noop", 0x01: "tilt-left", 0x02: "tilt-right", 0x03: "dpi-up",
    0x04: "dpi-down", 0x05: "dpi-cycle", 0x06: "dpi-default", 0x07: "dpi-shift",
    0x08: "profile-next", 0x09: "profile-prev", 0x0A: "profile-cycle",
    0x0B: "gshift", 0x0C: "battery", 0x0D: "profile-select", 0x0E: "mode-switch",
    0x0F: "host", 0x10: "scroll-down", 0x11: "scroll-up",
}
SPECIAL_CODES = {name: code for code, name in SPECIAL.items()}

MOUSE_BUTTON_NAMES = ["left", "right", "middle", "back", "forward"] + \
    [f"button{n}" for n in range(6, 17)]


@dataclass(frozen=True)
class Binding:
    raw: bytes = field(default=b"", compare=False, repr=False, kw_only=True)

    @staticmethod
    def decode(raw):
        raw = bytes(raw)
        b0, b1 = raw[0], raw[1]
        if raw == b"\xff\xff\xff\xff":
            return Unassigned(raw=raw)
        if b0 == 0x80:
            if b1 == 0x00:
                return Disabled(tail=raw[2:], raw=raw)
            if b1 == 0x01:
                return MouseButton(int.from_bytes(raw[2:], "big"), raw=raw)
            if b1 == 0x02:
                return Key(raw[2], raw[3], raw=raw)
            if b1 == 0x03:
                return Consumer(int.from_bytes(raw[2:], "big"), raw=raw)
        elif b0 == 0x90:
            return Special(b1, arg=raw[3], reserved=raw[2], raw=raw)
        elif b0 < 0x80:
            return Macro(raw[1], int.from_bytes(raw[2:], "big"), head=b0, raw=raw)
        return UnknownBinding(raw=raw)

    @staticmethod
    def parse(text):
        """Parse CLI syntax: left, key:ctrl+c, media:volume-up, dpi-up, profile-select:3 ..."""
        text = text.strip().lower()
        kind, _, arg = text.partition(":")
        if kind == "key":
            return Key(*keys.parse_combo(arg))
        if kind == "media":
            return Consumer(keys.parse_consumer(arg))
        if kind == "profile-select":
            return Special(SPECIAL_CODES["profile-select"], arg=int(arg))
        if text in MOUSE_BUTTON_NAMES:
            return MouseButton(1 << MOUSE_BUTTON_NAMES.index(text))
        if text == "disabled":
            return Disabled()
        if text == "unassigned":
            return Unassigned()
        if text in SPECIAL_CODES:
            return Special(SPECIAL_CODES[text])
        raise ValueError(f"unknown action '{text}'")


@dataclass(frozen=True)
class MouseButton(Binding):
    mask: int

    def encode(self):
        return b"\x80\x01" + self.mask.to_bytes(2, "big")

    def describe(self):
        names = [MOUSE_BUTTON_NAMES[i] for i in range(16) if self.mask & (1 << i)]
        return "+".join(names) or "no button"


@dataclass(frozen=True)
class Key(Binding):
    modifiers: int
    usage: int

    def encode(self):
        return bytes([0x80, 0x02, self.modifiers, self.usage])

    def describe(self):
        return "key " + keys.combo_name(self.modifiers, self.usage)


@dataclass(frozen=True)
class Consumer(Binding):
    usage: int

    def encode(self):
        return b"\x80\x03" + self.usage.to_bytes(2, "big")

    def describe(self):
        return "media " + keys.consumer_name(self.usage)


@dataclass(frozen=True)
class Special(Binding):
    function: int
    arg: int = 0xFF
    reserved: int = 0xFF

    def encode(self):
        return bytes([0x90, self.function, self.reserved, self.arg])

    def describe(self):
        name = SPECIAL.get(self.function, f"special-0x{self.function:02X}")
        return f"{name}:{self.arg}" if self.function == 0x0D else name


@dataclass(frozen=True)
class Macro(Binding):
    page: int
    offset: int
    head: int = 0x00  # memory type (0 = flash); Solaar reads the high nibble as behaviour

    def encode(self):
        return bytes([self.head, self.page]) + self.offset.to_bytes(2, "big")

    def describe(self):
        return f"macro @ sector {self.page} offset {self.offset}"


@dataclass(frozen=True)
class Disabled(Binding):
    tail: bytes = b"\xff\xff"

    def encode(self):
        return b"\x80\x00" + self.tail

    def describe(self):
        return "disabled"


@dataclass(frozen=True)
class Unassigned(Binding):
    def encode(self):
        return b"\xff\xff\xff\xff"

    def describe(self):
        return "unassigned"


@dataclass(frozen=True)
class UnknownBinding(Binding):
    def encode(self):
        return self.raw

    def describe(self):
        return "raw " + self.raw.hex(" ")


# ---------------------------------------------------------------- lighting

LED_EFFECTS = {0x00: "off", 0x01: "fixed", 0x03: "cycle", 0x0A: "breathing"}


@dataclass(frozen=True)
class LedEffect:
    """One 11-byte LED block.

    0x8070 profile layout (formats 1-4): intensity 0 means 100%.
    0x8071 profile layout (format 5 / X PLUS): 1-100 brightness (factory uses 100).
    Objects decoded/built for 0x8071 carry ``_layout8071`` so encode() writes the
    right bytes.
    """

    effect: int
    color: tuple = (0, 0, 0)
    period_ms: int = 0
    intensity: int = 0
    raw: bytes = field(default=b"", compare=False, repr=False)

    @classmethod
    def decode(cls, raw, layout_8071=False):
        raw = bytes(raw)
        effect = raw[0]
        if effect == 0x01:
            led = cls(effect, tuple(raw[1:4]), raw=raw)
        elif effect == 0x0A:
            led = cls(effect, tuple(raw[1:4]), int.from_bytes(raw[4:6], "big"), raw[7], raw=raw)
        elif effect == 0x03:
            led = cls(effect, period_ms=int.from_bytes(raw[6:8], "big"), intensity=raw[8], raw=raw)
        else:
            led = cls(effect, raw=raw)
        if layout_8071:
            object.__setattr__(led, "_layout8071", True)
        return led

    @classmethod
    def for_8071(cls, effect):
        """Copy a logical effect into the 0x8071 profile layout (format 5 / X PLUS)."""
        led = cls(effect.effect, tuple(effect.color), effect.period_ms,
                  min(100, max(0, int(effect.brightness))), raw=b"")
        object.__setattr__(led, "_layout8071", True)
        object.__setattr__(led, "raw", led.encode())
        return led

    @classmethod
    def off(cls):
        return cls(0x00)

    @classmethod
    def fixed(cls, color):
        return cls(0x01, tuple(color))

    @classmethod
    def breathing(cls, color, period_ms=8000, brightness=100):
        return cls(0x0A, tuple(color), period_ms, _intensity(brightness))

    @classmethod
    def cycle(cls, period_ms=8000, brightness=100):
        return cls(0x03, period_ms=period_ms, intensity=_intensity(brightness))

    def encode(self):
        # Keep unknown bytes only while the effect type is unchanged
        same = len(self.raw) == LED_BLOCK and self.raw[0] == self.effect
        out = bytearray(self.raw if same else bytes(LED_BLOCK))
        out[0] = self.effect
        if self.effect == 0x01:
            out[1:4] = bytes(self.color)
        elif self.effect == 0x0A:
            out[1:4] = bytes(self.color)
            out[4:6] = self.period_ms.to_bytes(2, "big")
            out[7] = self._encoded_intensity()
        elif self.effect == 0x03:
            out[6:8] = self.period_ms.to_bytes(2, "big")
            out[8] = self._encoded_intensity()
        return bytes(out)

    def _encoded_intensity(self):
        if getattr(self, "_layout8071", False):
            # 0x8071 profile layout (format 5 / G502 X PLUS): 1-100 brightness.
            # 0 is not a valid 0x8071 intensity (factory uses 100); treat 0 as 100
            # to read/repair old broken writes.
            v = int(self.intensity)
            return 100 if v == 0 else min(100, max(1, v))
        # 0x8070 profile layout (formats 1-4): keep the raw byte as it was read/stored
        # (0 means 100%, but some factory profiles store 100 literally).
        return int(self.intensity)

    @property
    def brightness(self):
        v = int(self.intensity)
        # 0 means 100% in both layouts (0x8070 convention; 0x8071 factory uses 100
        # but tolerate 0 from old broken writes).
        return 100 if v == 0 else min(100, max(1, v))

    def describe(self):
        name = LED_EFFECTS.get(self.effect, f"effect-0x{self.effect:02X}")
        rgb = "#" + bytes(self.color).hex()
        if self.effect == 0x01:
            return f"{name} {rgb}"
        if self.effect == 0x0A:
            return f"{name} {rgb} {self.period_ms} ms {self.brightness}%"
        if self.effect == 0x03:
            return f"{name} {self.period_ms} ms {self.brightness}%"
        return name


def _intensity(brightness):
    if not 1 <= brightness <= 100:
        raise ValueError("brightness must be 1-100")
    return 0 if brightness == 100 else brightness


# ---------------------------------------------------------------- profiles

@dataclass
class Profile:
    report_interval_ms: int
    default_dpi_index: int
    shift_dpi_index: int
    dpi: list
    color: tuple
    angle_snapping: int
    buttons: list
    gshift: list
    name: str | None  # None = the firmware's default name (all 0xFF)
    leds: list
    alt_leds: list
    raw: bytes = field(repr=False)

    @classmethod
    def decode(cls, data, layout_8071=False):
        data = bytes(data)
        binding = lambda off: Binding.decode(data[off:off + 4])
        led = lambda off: LedEffect.decode(data[off:off + LED_BLOCK], layout_8071=layout_8071)
        prof = cls(
            report_interval_ms=data[0],
            default_dpi_index=data[1],
            shift_dpi_index=data[2],
            dpi=[int.from_bytes(data[3 + 2 * i:5 + 2 * i], "little") for i in range(5)],
            color=tuple(data[13:16]),
            angle_snapping=data[17],
            buttons=[binding(32 + 4 * i) for i in range(BUTTON_SLOTS)],
            gshift=[binding(96 + 4 * i) for i in range(BUTTON_SLOTS)],
            name=_decode_name(data[160:208]),
            leds=[led(208), led(219)],
            alt_leds=[led(230), led(241)],
            raw=data,
        )
        prof._layout8071 = layout_8071
        return prof

    def encode(self):
        out = bytearray(self.raw)
        out[0] = self.report_interval_ms
        out[1] = self.default_dpi_index
        out[2] = self.shift_dpi_index
        for i, dpi in enumerate(self.dpi):
            out[3 + 2 * i:5 + 2 * i] = dpi.to_bytes(2, "little")
        out[13:16] = bytes(self.color)
        out[17] = self.angle_snapping
        for i, b in enumerate(self.buttons):
            out[32 + 4 * i:36 + 4 * i] = b.encode()
        for i, b in enumerate(self.gshift):
            out[96 + 4 * i:100 + 4 * i] = b.encode()
        out[160:208] = _encode_name(self.name)
        for off, led in zip((208, 219, 230, 241), self.leds + self.alt_leds):
            out[off:off + LED_BLOCK] = led.encode()
        if getattr(self, "_layout8071", False):
            # G502 X PLUS: slot 0 is the DPI-color indicator, owned by firmware. Keep it
            # byte-for-byte as read even though its intensity byte uses the 0x8070
            # convention in some profiles.
            out[208:219] = self.raw[208:219]
            out[230:241] = self.raw[230:241]
            # Slot 1 is the user-configurable LED: always write the format-5 layout
            # (1-100 brightness), repairing old writes that stored 0 for 100%, and keep
            # the led/alt blocks identical.
            out[219:230] = LedEffect.for_8071(self.leds[1]).encode()
            out[241:252] = LedEffect.for_8071(self.alt_leds[1]).encode()
            # A stored custom animation (byte 252) overrides the LED blocks on the X PLUS,
            # producing a rapid color cycle. libratbag clears it for G502X_PLUS; do so here.
            out[252] = 0x00
        return seal(out)

    @property
    def label(self):
        """The name to show: None for an unnamed profile, including G HUB's placeholder."""
        return None if self.name in (None, "", GHUB_DEFAULT_NAME) else self.name

    @property
    def report_rate_hz(self):
        return 1000 // self.report_interval_ms if self.report_interval_ms else 0

    def dpi_levels(self):
        """(slot, dpi) for every enabled DPI slot."""
        return [(i, d) for i, d in enumerate(self.dpi) if d not in (0, 0xFFFF)]


# What G HUB writes as the name of a profile it didn't name (seen on the G502 X LIGHTSPEED)
GHUB_DEFAULT_NAME = "PROFILE_NAME_DEFAULT"


def _decode_name(raw):
    if all(b == 0xFF for b in raw):
        return None
    return raw.decode("utf-16-le", errors="replace").split("\0")[0]


def _encode_name(name):
    if name is None:
        return b"\xff" * (2 * NAME_UNITS)
    data = name.encode("utf-16-le")
    while len(data) > 2 * NAME_UNITS:
        name = name[:-1]
        data = name.encode("utf-16-le")
    return data.ljust(2 * NAME_UNITS, b"\0")


# ---------------------------------------------------------------- directory

@dataclass
class DirEntry:
    sector: int
    enabled: bool
    flag: int = 0x00  # reserved byte; 0x00 in libratbag/Solaar-written dirs, 0xFF in ROM

    def encode(self):
        return self.sector.to_bytes(2, "big") + bytes([int(self.enabled), self.flag])


@dataclass
class Directory:
    entries: list
    terminator: bytes = b"\xff\xff\x00\x00"
    raw: bytes = field(default=b"", repr=False)

    @classmethod
    def decode(cls, data):
        """Return the directory, or None when the sector was never written."""
        data = bytes(data)
        if all(b == 0 for b in data[:-2]) or all(b == 0xFF for b in data[:-2]):
            return None
        entries = []
        for off in range(0, len(data) - 6, 4):
            sector = int.from_bytes(data[off:off + 2], "big")
            if sector == 0xFFFF:
                return cls(entries, data[off:off + 4], data)
            entries.append(DirEntry(sector, bool(data[off + 2]), data[off + 3]))
        raise ValueError("profile directory has no terminator")

    def encode(self, size):
        out = bytearray(self.raw or b"\xff" * size)
        old_end = 4 * (len(Directory.decode(out).entries) + 1) if self.raw else 0
        block = b"".join(e.encode() for e in self.entries) + self.terminator
        out[:len(block)] = block
        if len(block) < old_end:
            out[len(block):old_end] = b"\xff" * (old_end - len(block))
        return seal(out)
