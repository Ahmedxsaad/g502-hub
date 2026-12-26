"""Key and mouse-button naming for G HUB-compatible Lua scripts.

Bridges G HUB / LGS Lua names (e.g. "lshift", "pageup", "a", "KEY_F13", and
mouse button numbers) to Linux evdev key codes (input-event-codes.h) without
requiring python-evdev at import time.

Adapted from pxmouse (MIT license, https://github.com/Gianlz/pxmouse) and
extended for the 11-button Logitech G502 HERO.
"""

from . import keys

# Linux input-event-codes.h constants (ABI-stable kernel numbers).
EVDEV_CODES = {
    "BTN_LEFT": 0x110, "BTN_RIGHT": 0x111, "BTN_MIDDLE": 0x112, "BTN_SIDE": 0x113,
    "BTN_EXTRA": 0x114, "BTN_FORWARD": 0x115, "BTN_BACK": 0x116, "BTN_TASK": 0x117,
    "KEY_ESC": 1, "KEY_1": 2, "KEY_2": 3, "KEY_3": 4, "KEY_4": 5, "KEY_5": 6,
    "KEY_6": 7, "KEY_7": 8, "KEY_8": 9, "KEY_9": 10, "KEY_0": 11,
    "KEY_MINUS": 12, "KEY_EQUAL": 13, "KEY_BACKSPACE": 14, "KEY_TAB": 15,
    "KEY_Q": 16, "KEY_W": 17, "KEY_E": 18, "KEY_R": 19, "KEY_T": 20,
    "KEY_Y": 21, "KEY_U": 22, "KEY_I": 23, "KEY_O": 24, "KEY_P": 25,
    "KEY_LEFTBRACE": 26, "KEY_RIGHTBRACE": 27, "KEY_ENTER": 28, "KEY_LEFTCTRL": 29,
    "KEY_A": 30, "KEY_S": 31, "KEY_D": 32, "KEY_F": 33, "KEY_G": 34,
    "KEY_H": 35, "KEY_J": 36, "KEY_K": 37, "KEY_L": 38, "KEY_SEMICOLON": 39,
    "KEY_APOSTROPHE": 40, "KEY_GRAVE": 41, "KEY_LEFTSHIFT": 42, "KEY_BACKSLASH": 43,
    "KEY_Z": 44, "KEY_X": 45, "KEY_C": 46, "KEY_V": 47, "KEY_B": 48,
    "KEY_N": 49, "KEY_M": 50, "KEY_COMMA": 51, "KEY_DOT": 52, "KEY_SLASH": 53,
    "KEY_RIGHTSHIFT": 54, "KEY_KPASTERISK": 55, "KEY_LEFTALT": 56, "KEY_SPACE": 57,
    "KEY_CAPSLOCK": 58,
    "KEY_F1": 59, "KEY_F2": 60, "KEY_F3": 61, "KEY_F4": 62, "KEY_F5": 63,
    "KEY_F6": 64, "KEY_F7": 65, "KEY_F8": 66, "KEY_F9": 67, "KEY_F10": 68,
    "KEY_NUMLOCK": 69, "KEY_SCROLLLOCK": 70,
    "KEY_KP7": 71, "KEY_KP8": 72, "KEY_KP9": 73, "KEY_KPMINUS": 74,
    "KEY_KP4": 75, "KEY_KP5": 76, "KEY_KP6": 77, "KEY_KPPLUS": 78,
    "KEY_KP1": 79, "KEY_KP2": 80, "KEY_KP3": 81, "KEY_KP0": 82, "KEY_KPDOT": 83,
    "KEY_102ND": 86, "KEY_F11": 87, "KEY_F12": 88,
    "KEY_KPENTER": 96, "KEY_RIGHTCTRL": 97, "KEY_KPSLASH": 98, "KEY_SYSRQ": 99,
    "KEY_RIGHTALT": 100, "KEY_HOME": 102, "KEY_UP": 103, "KEY_PAGEUP": 104,
    "KEY_LEFT": 105, "KEY_RIGHT": 106, "KEY_END": 107, "KEY_DOWN": 108,
    "KEY_PAGEDOWN": 109, "KEY_INSERT": 110, "KEY_DELETE": 111,
    "KEY_MUTE": 113, "KEY_VOLUMEDOWN": 114, "KEY_VOLUMEUP": 115, "KEY_PAUSE": 119,
    "KEY_LEFTMETA": 125, "KEY_RIGHTMETA": 126, "KEY_COMPOSE": 127,
    "KEY_NEXTSONG": 163, "KEY_PLAYPAUSE": 164, "KEY_PREVIOUSSONG": 165, "KEY_STOPCD": 166,
    "KEY_F13": 183, "KEY_F14": 184, "KEY_F15": 185, "KEY_F16": 186,
    "KEY_F17": 187, "KEY_F18": 188, "KEY_F19": 189, "KEY_F20": 190,
    "KEY_F21": 191, "KEY_F22": 192, "KEY_F23": 193, "KEY_F24": 194,
}

# G HUB / LGS synthetic mouse buttons for PressMouseButton / ReleaseMouseButton:
# 1 left, 2 middle, 3 right, 4 back (X1), 5 forward (X2).
MOUSE_BUTTONS = [
    ("BTN_LEFT", "Left click", 1),
    ("BTN_MIDDLE", "Middle click", 2),
    ("BTN_RIGHT", "Right click", 3),
    ("BTN_SIDE", "Back", 4),
    ("BTN_EXTRA", "Forward", 5),
]
BTN_BY_LGS = {n: name for name, _l, n in MOUSE_BUTTONS}
LGS_BY_BTN = {name: n for name, _l, n in MOUSE_BUTTONS}
BTN_CODE = {name: EVDEV_CODES[name] for name, _l, _n in MOUSE_BUTTONS}
BTN_NAME_BY_CODE = {c: n for n, c in BTN_CODE.items()}

# Mapping from IsMouseButtonPressed(n) argument to G502 ButtonSpy physical bit (0..10).
# In official Logitech G HUB / LGS Lua API:
#   IsMouseButtonPressed(1)=Left (G1/bit 0), (2)=Middle (G3/bit 2), (3)=Right (G2/bit 1),
#   (4)=Back (G4/bit 3), (5)=Forward (G5/bit 4).
# As a G502 extension, 6..11 also query G6..G11 directly (bits 5..10).
IS_PRESSED_SPY_BIT = {
    1: 0,   # G1 Left
    2: 2,   # G3 Middle (wheel click)
    3: 1,   # G2 Right
    4: 3,   # G4 Back
    5: 4,   # G5 Forward
    6: 5,   # G6 Sniper
    7: 6,   # G7 Front left
    8: 7,   # G8 Behind G7
    9: 8,   # G9 Behind wheel
    10: 9,  # Wheel tilt right
    11: 10, # Wheel tilt left
}

# Mapping from ButtonSpy physical bit (0..10) to OnEvent MOUSE_BUTTON_PRESSED/RELEASED arg (1..11).
# Matches G502 physical G-button numbering:
#   1=G1 Left, 2=G2 Right, 3=G3 Middle, 4=G4 Back, 5=G5 Forward,
#   6=G6 Sniper, 7=G7, 8=G8, 9=G9, 10=Tilt right, 11=Tilt left.
SPY_BIT_TO_EVENT_ARG = {bit: bit + 1 for bit in range(11)}

_ALIASES = {
    "ctrl": "KEY_LEFTCTRL", "control": "KEY_LEFTCTRL", "lctrl": "KEY_LEFTCTRL", "rctrl": "KEY_RIGHTCTRL",
    "shift": "KEY_LEFTSHIFT", "lshift": "KEY_LEFTSHIFT", "rshift": "KEY_RIGHTSHIFT",
    "alt": "KEY_LEFTALT", "lalt": "KEY_LEFTALT", "ralt": "KEY_RIGHTALT", "altgr": "KEY_RIGHTALT",
    "super": "KEY_LEFTMETA", "win": "KEY_LEFTMETA", "meta": "KEY_LEFTMETA", "lgui": "KEY_LEFTMETA",
    "rgui": "KEY_RIGHTMETA", "cmd": "KEY_LEFTMETA", "gui": "KEY_LEFTMETA",
    "enter": "KEY_ENTER", "return": "KEY_ENTER", "esc": "KEY_ESC", "escape": "KEY_ESC",
    "space": "KEY_SPACE", "spacebar": "KEY_SPACE", "tab": "KEY_TAB", "backspace": "KEY_BACKSPACE",
    "delete": "KEY_DELETE", "del": "KEY_DELETE", "insert": "KEY_INSERT", "ins": "KEY_INSERT",
    "up": "KEY_UP", "down": "KEY_DOWN", "left": "KEY_LEFT", "right": "KEY_RIGHT",
    "home": "KEY_HOME", "end": "KEY_END", "pageup": "KEY_PAGEUP", "pgup": "KEY_PAGEUP",
    "pagedown": "KEY_PAGEDOWN", "pgdn": "KEY_PAGEDOWN",
    "capslock": "KEY_CAPSLOCK", "numlock": "KEY_NUMLOCK", "scrolllock": "KEY_SCROLLLOCK",
    "printscreen": "KEY_SYSRQ", "print": "KEY_SYSRQ", "pause": "KEY_PAUSE", "menu": "KEY_COMPOSE",
    "minus": "KEY_MINUS", "equal": "KEY_EQUAL", "lbracket": "KEY_LEFTBRACE", "rbracket": "KEY_RIGHTBRACE",
    "backslash": "KEY_BACKSLASH", "semicolon": "KEY_SEMICOLON", "quote": "KEY_APOSTROPHE",
    "tilde": "KEY_GRAVE", "grave": "KEY_GRAVE", "comma": "KEY_COMMA", "period": "KEY_DOT",
    "dot": "KEY_DOT", "slash": "KEY_SLASH",
    "numplus": "KEY_KPPLUS", "numminus": "KEY_KPMINUS", "nummultiply": "KEY_KPASTERISK",
    "numdivide": "KEY_KPSLASH", "numenter": "KEY_KPENTER", "numperiod": "KEY_KPDOT",
    "numslash": "KEY_KPSLASH", "numstar": "KEY_KPASTERISK",
    "non_us_slash": "KEY_102ND", "appkey": "KEY_COMPOSE",
    "volumeup": "KEY_VOLUMEUP", "volumedown": "KEY_VOLUMEDOWN", "mute": "KEY_MUTE",
    "playpause": "KEY_PLAYPAUSE", "nexttrack": "KEY_NEXTSONG", "prevtrack": "KEY_PREVIOUSSONG",
}
for _i in range(10):
    _ALIASES[f"num{_i}"] = _ALIASES[f"numpad{_i}"] = f"KEY_KP{_i}"
    _ALIASES[str(_i)] = f"KEY_{_i}"

# G HUB's key numbers are PS/2 set-1 scancodes (its Lua API, Appendix A; docs/ghub-features.md §7.5).
# Up to 0x58 they equal Linux's key codes; these don't.
_SCANCODES = {
    **{0x64 + _i: 183 + _i for _i in range(11)}, 0x76: 194,       # F13 to F23, F24
    0x11C: 96, 0x11D: 97, 0x135: 98, 0x137: 99, 0x138: 100,       # num enter, rctrl, num slash, print, ralt
    0x146: 119, 0x147: 102, 0x148: 103, 0x149: 104, 0x14B: 105,   # pause, home, up, page up, left
    0x14D: 106, 0x14F: 107, 0x150: 108, 0x151: 109,               # right, end, down, page down
    0x152: 110, 0x153: 111, 0x15B: 125, 0x15C: 126, 0x15D: 127,   # insert, delete, lgui, rgui, menu
}
_SCANCODES.update({_c: _c for _c in (*range(0x01, 0x54), 0x56, 0x57, 0x58)})

# HID usages (keyboard page), for PressHidKey and friends
_HID = {**keys.HID_TO_EVDEV, 0x32: 43}  # 0x32: the ISO key next to Enter, which Linux calls backslash
_HID.update({0xE0 + _bit: keys.MODIFIER_EVDEV[1 << _bit] for _bit in range(8)})

MODIFIER_CODES = {
    "ctrl": (EVDEV_CODES["KEY_LEFTCTRL"], EVDEV_CODES["KEY_RIGHTCTRL"]),
    "lctrl": (EVDEV_CODES["KEY_LEFTCTRL"],),
    "rctrl": (EVDEV_CODES["KEY_RIGHTCTRL"],),
    "shift": (EVDEV_CODES["KEY_LEFTSHIFT"], EVDEV_CODES["KEY_RIGHTSHIFT"]),
    "lshift": (EVDEV_CODES["KEY_LEFTSHIFT"],),
    "rshift": (EVDEV_CODES["KEY_RIGHTSHIFT"],),
    "alt": (EVDEV_CODES["KEY_LEFTALT"], EVDEV_CODES["KEY_RIGHTALT"]),
    "lalt": (EVDEV_CODES["KEY_LEFTALT"],),
    "ralt": (EVDEV_CODES["KEY_RIGHTALT"],),
    "gui": (EVDEV_CODES["KEY_LEFTMETA"], EVDEV_CODES["KEY_RIGHTMETA"]),
    "lgui": (EVDEV_CODES["KEY_LEFTMETA"],),
    "rgui": (EVDEV_CODES["KEY_RIGHTMETA"],),
}
ALL_MODIFIER_CODES = frozenset(c for codes in MODIFIER_CODES.values() for c in codes)


class LuaKeyError(ValueError):
    """Raised when a Lua script passes an unknown key, modifier, or mouse button."""


def _lookup_evdev_name(ev_name: str):
    if ev_name in EVDEV_CODES:
        return EVDEV_CODES[ev_name]
    try:
        from evdev import ecodes
    except ImportError:
        return None
    return getattr(ecodes, ev_name, None)


def _number(value):
    """The whole number a script passed, or None for a name."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def hid_key_code(key) -> int:
    """Resolve a HID usage (0x04 is A, 0xE1 is left shift) or a key name to an evdev code."""
    n = _number(key)
    if n is None:
        return key_code(key)
    if n in _HID:
        return _HID[n]
    raise LuaKeyError(f"unknown HID key: 0x{n:02x}")


def key_code(name) -> int:
    """Resolve a G HUB key name ('a', 'lctrl', 'num5', 'KEY_F13') or scancode (30 is A) to an evdev code."""
    number = _number(name)
    if number is not None:
        if number in _SCANCODES:
            return _SCANCODES[number]
        raise LuaKeyError(f"unknown key: 0x{number:02x}")
    n = str(name).strip()
    low = n.lower()
    if low in _ALIASES:
        return EVDEV_CODES[_ALIASES[low]]
    up = n.upper()
    if up.startswith(("KEY_", "BTN_")):
        code = _lookup_evdev_name(up)
        if code is not None:
            return code
    if len(low) == 1 and low.isalpha():
        return EVDEV_CODES[f"KEY_{low.upper()}"]
    if low.startswith("f") and low[1:].isdigit():
        code = _lookup_evdev_name(f"KEY_{low.upper()}")
        if code is not None:
            return code
    raise LuaKeyError(f"unknown key: {name!r}")


def modifier_codes(name: str) -> tuple[int, ...]:
    """Resolve a G HUB modifier name ('shift', 'lctrl', 'alt', 'gui', ...) to evdev codes.

    Only modifier keys are accepted (matching G HUB's IsModifierPressed).
    """
    n = str(name).strip().lower()
    if n in MODIFIER_CODES:
        return MODIFIER_CODES[n]
    raise LuaKeyError(
        f"unknown modifier {name!r} (expected shift, lshift, rshift, ctrl, lctrl, rctrl, alt, lalt, ralt, gui, lgui, rgui)"
    )


def lgs_button(n) -> str:
    """G HUB button number (1..5) -> evdev BTN name (for PressMouseButton/ReleaseMouseButton)."""
    try:
        return BTN_BY_LGS[int(n)]
    except (KeyError, ValueError, TypeError):
        raise LuaKeyError(
            f"unknown mouse button {n!r} (expected 1 left, 2 middle, 3 right, 4 back, 5 forward)"
        ) from None


def spy_bit_for_query(n) -> int:
    """IsMouseButtonPressed(n) button number (1..11) -> G502 physical ButtonSpy bit (0..10)."""
    try:
        return IS_PRESSED_SPY_BIT[int(n)]
    except (KeyError, ValueError, TypeError):
        raise LuaKeyError(
            f"unknown mouse button {n!r} (expected 1..5 for standard G HUB buttons or 6..11 for G6..G11)"
        ) from None
