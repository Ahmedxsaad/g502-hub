"""Profiles kept on the computer: as many as you like, played by G502 Hub while it runs.

The mouse holds 3 or 5 profiles. These live in ~/.config/g502-hub/profiles instead, one file each,
in the same format as a shared profile (sharing.py). While one is on, the mouse is in host mode
(hostmode.py): it keeps the plain clicks, and the app plays every other button. Nothing is ever
written to the mouse's memory for them.
"""

import json
import os
import re
import uuid
from dataclasses import dataclass

from . import onboard, settings, sharing
from .effects.macroplayer import can_play
from .onboard import SPECIAL_CODES, Consumer, Disabled, Key, MouseButton, Special, Unassigned

ID = re.compile(r"c[0-9a-f]{7}")  # never all digits, so it can't pass for a slot number
MAX_BYTES = 64 * 1024  # a profile's file is about 3 KB
SECTOR_SIZES = (255, 256)
CLICKS = (1, 2)  # left and right click: the mouse keeps the buttons set to them, so clicking never needs the app

GSHIFT = SPECIAL_CODES["gshift"]
SCROLL = {SPECIAL_CODES["scroll-up"]: ("wheel", 1), SPECIAL_CODES["scroll-down"]: ("wheel", -1),
          SPECIAL_CODES["tilt-right"]: ("hwheel", 1), SPECIAL_CODES["tilt-left"]: ("hwheel", -1)}
DPI = {SPECIAL_CODES[f"dpi-{op}"]: op for op in ("up", "down", "cycle", "default", "shift")}
BACK_TO_THE_MOUSE = {SPECIAL_CODES[f"profile-{op}"] for op in ("next", "prev", "cycle")}


# ---------------------------------------------------------------- the files

@dataclass
class ComputerProfile:
    id: str
    device: str  # the mouse it was made for (device.Model.device_id): buttons sit elsewhere on others
    profile: onboard.Profile


def new_id():
    return "c" + uuid.uuid4().hex[:7]


def folder():
    return settings.PATH.parent / "profiles"


class Store:
    """The profiles on this computer. Read once, when first asked for; every change is written at once."""

    def __init__(self):
        self._items = None

    @property
    def items(self):
        """id -> ComputerProfile, for every mouse."""
        if self._items is None:
            self._items = {}
            for path in sorted(folder().glob(f"*{sharing.SUFFIX}")):
                try:
                    item = _read(path)
                except Exception:  # noqa: BLE001 - whatever is in there, the app still starts
                    continue  # damaged, or not one of ours: left alone
                self._items[item.id] = item
        return self._items

    def get(self, key):
        return self.items.get(key)

    def for_mouse(self, device, sector_size=None):
        """The ones made for this mouse, by name."""
        found = [i for i in self.items.values() if i.device == device
                 and sector_size in (None, len(i.profile.raw))]
        return sorted(found, key=lambda i: ((i.profile.label or "").casefold(), i.id))

    def add(self, profile, device, key=None):
        """Keep a copy of a profile and write its file; returns it."""
        copy = onboard.Profile.decode(profile.encode())
        for bindings in (copy.buttons, copy.gshift):
            for i, b in enumerate(bindings):
                if isinstance(b, onboard.Macro):  # points into the mouse's memory: means nothing here
                    bindings[i] = Disabled()
        item = ComputerProfile(key or new_id(), device, copy)
        self._write(item)
        self.items[item.id] = item
        return item

    def save(self, key):
        self._write(self.items[key])

    def remove(self, key):
        """Forget a profile and delete its file; returns it, so add() can bring it back."""
        item = self.items[key]
        _path(key).unlink(missing_ok=True)
        del self.items[key]
        return item

    @staticmethod
    def _write(item):
        path = _path(item.id)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        with open(tmp, "w") as f:  # a crash or a full disk never leaves half a profile
            f.write(sharing.export(item.profile, item.device))
            f.flush()
            os.fsync(f.fileno())
        tmp.replace(path)


def _path(key):
    if not ID.fullmatch(key):
        raise ValueError(f"not a profile id: {key!r}")
    return folder() / f"{key}{sharing.SUFFIX}"


def _read(path):
    if not ID.fullmatch(path.stem):
        raise ValueError("not a profile id")
    with open(path, "rb") as f:
        data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("too big for a profile")
    text = data.decode()
    doc = json.loads(text)
    device, sector = (doc.get("device"), doc.get("sector")) if isinstance(doc, dict) else (None, None)
    if not isinstance(device, str) or not isinstance(sector, str) or len(sector) // 2 not in SECTOR_SIZES:
        raise ValueError("not a profile")
    profile, _ = sharing.load(text, device, len(sector) // 2)
    return ComputerProfile(path.stem, device, profile)


# ---------------------------------------------------------------- what the mouse keeps doing itself

def _button(binding):
    """The HID button (1-16) a binding is, if it's one plain mouse button; 0 otherwise."""
    if isinstance(binding, MouseButton) and binding.mask and not binding.mask & (binding.mask - 1):
        return binding.mask.bit_length()
    return 0


def gshift_mask(profile, count):
    """The buttons that are G-Shift, as a Button Spy mask."""
    return sum(1 << i for i, b in enumerate(profile.buttons[:count])
               if isinstance(b, Special) and b.function == GSHIFT)


def button_mapping(profile, count, shifted=False):
    """What the mouse sends by itself for each button in host mode: a HID button (1-16), or 0 for a
    button the app plays.

    A plain mouse button stays with the mouse, unless it also has a G-Shift action: the app has to
    choose then. Left and right click stay with the mouse even so, and are only handed over while
    G-Shift is held (`shifted`): clicking works whatever happens to the app."""
    has_layer = bool(gshift_mask(profile, count))
    out = []
    for base, shift in zip(profile.buttons[:count], profile.gshift[:count]):
        button = _button(base)
        if button and has_layer and not isinstance(shift, Unassigned) and shift != base:
            if button not in CLICKS:
                button = 0
            elif shifted:
                button = _button(shift)
        out.append(button)
    return tuple(out)


# ---------------------------------------------------------------- what the app does for the others

def action(binding):
    """What the app does when a button with this binding goes down:

    ("play", events, mode) for the macro player, ("dpi", op), ("profile", slot or None for "back to
    the mouse's own"), ("unknown",) for something the app can't do, or None for nothing."""
    if isinstance(binding, MouseButton):
        return ("play", (("button", binding.mask, True),), "hold") if binding.mask else None
    if isinstance(binding, Key):
        if not binding.modifiers and not binding.usage:
            return None
        event = ("key", binding.modifiers, binding.usage, True)
        return ("play", (event,), "hold") if can_play(event) else ("unknown",)
    if isinstance(binding, Consumer):
        event = ("consumer", binding.usage, True)
        return ("play", (event,), "hold") if can_play(event) else ("unknown",)
    if isinstance(binding, Special):
        if binding.function in SCROLL:
            return ("play", (SCROLL[binding.function],), "scroll")
        if binding.function in DPI:
            return ("dpi", DPI[binding.function])
        if binding.function in BACK_TO_THE_MOUSE:
            return ("profile", None)
        if binding.function == SPECIAL_CODES["profile-select"]:
            return ("profile", binding.arg)
    return None  # disabled, not set, G-Shift itself, or something only the mouse can do


@dataclass(frozen=True)
class Plan:
    """What each button does while a computer profile is on. Never changes once made: the Button Spy's
    thread reads it while the window makes the next one."""
    key: str
    layers: tuple    # (primary, G-Shift), each with one action() per button
    gshift: int      # the buttons that are G-Shift, as a mask
    base: tuple      # button_mapping() normally, and while G-Shift is held
    shifted: tuple

    @property
    def handed_over(self):
        """The buttons whose mapping changes while G-Shift is held, as a mask."""
        return sum(1 << i for i, (a, b) in enumerate(zip(self.base, self.shifted)) if a != b)

    def wanted(self, held):
        """The mapping the mouse should have while these buttons (a mask) are down."""
        return self.shifted if held & self.gshift else self.base


def make_plan(key, profile, count, special=lambda layer, button: None):
    """The Plan for a profile. special(layer, button): the action of an app macro ("macro", id) or a
    toggle ("toggle", binding) there."""
    primary = [special(0, i) or action(b) for i, b in enumerate(profile.buttons[:count])]
    # A button with nothing set on the G-Shift layer does its usual thing
    shifted = [special(1, i) or (primary[i] if isinstance(b, Unassigned) else action(b))
               for i, b in enumerate(profile.gshift[:count])]
    return Plan(key, (tuple(primary), tuple(shifted)), gshift_mask(profile, count),
                button_mapping(profile, count), button_mapping(profile, count, shifted=True))
