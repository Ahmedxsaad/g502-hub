"""Key and mouse-button naming for G HUB-compatible Lua scripts.

Bridges G HUB / LGS Lua names (e.g. "lshift", "pageup", "a", "KEY_F13", and
mouse button numbers) to Linux evdev key codes.

Adapted from pxmouse (MIT license, https://github.com/Gianlz/pxmouse) and
extended for the 11-button Logitech G502 HERO.
"""

from evdev import ecodes as e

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
BTN_CODE = {name: getattr(e, name) for name, _l, _n in MOUSE_BUTTONS}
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
    "rgui": "KEY_RIGHTMETA", "cmd": "KEY_LEFTMETA",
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
    "volumeup": "KEY_VOLUMEUP", "volumedown": "KEY_VOLUMEDOWN", "mute": "KEY_MUTE",
    "playpause": "KEY_PLAYPAUSE", "nexttrack": "KEY_NEXTSONG", "prevtrack": "KEY_PREVIOUSSONG",
}
for _i in range(10):
    _ALIASES[f"numpad{_i}"] = f"KEY_KP{_i}"
    _ALIASES[str(_i)] = f"KEY_{_i}"

MODIFIER_CODES = {
    "ctrl": (e.KEY_LEFTCTRL, e.KEY_RIGHTCTRL),
    "lctrl": (e.KEY_LEFTCTRL,),
    "rctrl": (e.KEY_RIGHTCTRL,),
    "shift": (e.KEY_LEFTSHIFT, e.KEY_RIGHTSHIFT),
    "lshift": (e.KEY_LEFTSHIFT,),
    "rshift": (e.KEY_RIGHTSHIFT,),
    "alt": (e.KEY_LEFTALT, e.KEY_RIGHTALT),
    "lalt": (e.KEY_LEFTALT,),
    "ralt": (e.KEY_RIGHTALT,),
    "gui": (e.KEY_LEFTMETA, e.KEY_RIGHTMETA),
    "lgui": (e.KEY_LEFTMETA,),
    "rgui": (e.KEY_RIGHTMETA,),
}


class LuaKeyError(ValueError):
    """Raised when a Lua script passes an unknown key or mouse button."""


def key_code(name: str) -> int:
    """Resolve a G HUB key name (e.g. 'a', 'lctrl', 'f5', 'pageup', 'KEY_F13') to an evdev code."""
    n = str(name).strip()
    low = n.lower()
    if low in _ALIASES:
        return getattr(e, _ALIASES[low])
    if n.upper().startswith(("KEY_", "BTN_")) and hasattr(e, n.upper()):
        return getattr(e, n.upper())
    if len(low) == 1 and low.isalpha():
        return getattr(e, f"KEY_{low.upper()}")
    if low.startswith("f") and low[1:].isdigit() and hasattr(e, f"KEY_{low.upper()}"):
        return getattr(e, f"KEY_{low.upper()}")
    raise LuaKeyError(f"unknown key: {name!r}")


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
