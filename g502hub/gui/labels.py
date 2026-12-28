"""Human-readable names for buttons, actions and effects."""

from PySide6.QtCore import QCoreApplication, QT_TRANSLATE_NOOP

from .. import keys, onboard

BUTTON_NAMES = [
    QT_TRANSLATE_NOOP("Labels", "G1 · Left click"),
    QT_TRANSLATE_NOOP("Labels", "G2 · Right click"),
    QT_TRANSLATE_NOOP("Labels", "G3 · Wheel click"),
    QT_TRANSLATE_NOOP("Labels", "G4 · Back"),
    QT_TRANSLATE_NOOP("Labels", "G5 · Forward"),
    QT_TRANSLATE_NOOP("Labels", "G6 · Sniper"),
    QT_TRANSLATE_NOOP("Labels", "G7 · Behind G8"),
    QT_TRANSLATE_NOOP("Labels", "G8 · Front left"),
    QT_TRANSLATE_NOOP("Labels", "G9 · Behind wheel"),
    QT_TRANSLATE_NOOP("Labels", "Wheel tilt right"),
    QT_TRANSLATE_NOOP("Labels", "Wheel tilt left"),
]

MOUSE_LABELS = {
    0x0001: QT_TRANSLATE_NOOP("Labels", "Left click"),
    0x0002: QT_TRANSLATE_NOOP("Labels", "Right click"),
    0x0004: QT_TRANSLATE_NOOP("Labels", "Middle click"),
    0x0008: QT_TRANSLATE_NOOP("Labels", "Back"),
    0x0010: QT_TRANSLATE_NOOP("Labels", "Forward"),
}

SPECIAL_LABELS = {
    "noop": QT_TRANSLATE_NOOP("Labels", "Nothing"),
    "tilt-left": QT_TRANSLATE_NOOP("Labels", "Scroll left"),
    "tilt-right": QT_TRANSLATE_NOOP("Labels", "Scroll right"),
    "dpi-up": QT_TRANSLATE_NOOP("Labels", "DPI up"),
    "dpi-down": QT_TRANSLATE_NOOP("Labels", "DPI down"),
    "dpi-cycle": QT_TRANSLATE_NOOP("Labels", "DPI cycle"),
    "dpi-default": QT_TRANSLATE_NOOP("Labels", "DPI default"),
    "dpi-shift": QT_TRANSLATE_NOOP("Labels", "DPI shift (sniper)"),
    "profile-next": QT_TRANSLATE_NOOP("Labels", "Next profile"),
    "profile-prev": QT_TRANSLATE_NOOP("Labels", "Previous profile"),
    "profile-cycle": QT_TRANSLATE_NOOP("Labels", "Cycle profiles"),
    "gshift": QT_TRANSLATE_NOOP("Labels", "G-Shift"),
    "scroll-up": QT_TRANSLATE_NOOP("Labels", "Scroll up"),
    "scroll-down": QT_TRANSLATE_NOOP("Labels", "Scroll down"),
    "battery": QT_TRANSLATE_NOOP("Labels", "Battery status"),
    "mode-switch": QT_TRANSLATE_NOOP("Labels", "Mode switch"),
    "host": QT_TRANSLATE_NOOP("Labels", "Host button"),
}

CONSUMER_LABELS = {
    "play-pause": QT_TRANSLATE_NOOP("Labels", "Play / Pause"),
    "next-track": QT_TRANSLATE_NOOP("Labels", "Next track"),
    "prev-track": QT_TRANSLATE_NOOP("Labels", "Previous track"),
    "stop": QT_TRANSLATE_NOOP("Labels", "Stop"),
    "mute": QT_TRANSLATE_NOOP("Labels", "Mute"),
    "volume-up": QT_TRANSLATE_NOOP("Labels", "Volume up"),
    "volume-down": QT_TRANSLATE_NOOP("Labels", "Volume down"),
    "brightness-up": QT_TRANSLATE_NOOP("Labels", "Brightness up"),
    "brightness-down": QT_TRANSLATE_NOOP("Labels", "Brightness down"),
    "calculator": QT_TRANSLATE_NOOP("Labels", "Calculator"),
    "file-browser": QT_TRANSLATE_NOOP("Labels", "File manager"),
    "mail": QT_TRANSLATE_NOOP("Labels", "Mail"),
    "browser-home": QT_TRANSLATE_NOOP("Labels", "Browser home"),
    "browser-back": QT_TRANSLATE_NOOP("Labels", "Browser back"),
    "browser-forward": QT_TRANSLATE_NOOP("Labels", "Browser forward"),
    "browser-refresh": QT_TRANSLATE_NOOP("Labels", "Browser refresh"),
    "browser-search": QT_TRANSLATE_NOOP("Labels", "Search"),
}

EFFECT_LABELS = {
    0x00: QT_TRANSLATE_NOOP("Labels", "Off"),
    0x01: QT_TRANSLATE_NOOP("Labels", "Fixed"),
    0x0A: QT_TRANSLATE_NOOP("Labels", "Breathing"),
    0x03: QT_TRANSLATE_NOOP("Labels", "Color cycle"),
}


def button_name(idx, positions=None):
    """The name of button slot idx; positions (device.Model.positions) say where it is."""
    if positions is not None:
        idx = positions[idx] if 0 <= idx < len(positions) else -1
    if 0 <= idx < len(BUTTON_NAMES):
        return QCoreApplication.translate("Labels", BUTTON_NAMES[idx])
    return f"G{idx + 1}"


def effect_label(code):
    lbl = EFFECT_LABELS.get(code)
    return QCoreApplication.translate("Labels", lbl) if lbl else None


def binding(b, keylabels):
    if isinstance(b, onboard.MouseButton):
        lbl = MOUSE_LABELS.get(b.mask)
        return QCoreApplication.translate("Labels", lbl) if lbl else b.describe().replace("button", "Button ")
    if isinstance(b, onboard.Key):
        return keylabels.combo(b.modifiers, b.usage)
    if isinstance(b, onboard.Consumer):
        name = b.describe().removeprefix("media ")
        lbl = CONSUMER_LABELS.get(name)
        return QCoreApplication.translate("Labels", lbl) if lbl else name
    if isinstance(b, onboard.Special):
        name = onboard.SPECIAL.get(b.function, "")
        if name == "profile-select":
            return QCoreApplication.translate("Labels", "Switch to profile {slot}").format(slot=b.arg)
        lbl = SPECIAL_LABELS.get(name)
        return QCoreApplication.translate("Labels", lbl) if lbl else b.describe()
    if isinstance(b, onboard.Macro):
        return QCoreApplication.translate("Labels", "Macro")
    if isinstance(b, onboard.Disabled):
        return QCoreApplication.translate("Labels", "Disabled")
    if isinstance(b, onboard.Unassigned):
        return QCoreApplication.translate("Labels", "Not set")
    return b.describe()


# ---------------------------------------------------------------- macros, in words
# (macros.py describes them in English for the command line; the window says it here)

MACRO_MODES = {
    "once": QT_TRANSLATE_NOOP("Labels", "plays once"),
    "while-held": QT_TRANSLATE_NOOP("Labels", "repeats while held"),
    "toggle": QT_TRANSLATE_NOOP("Labels", "toggles on and off"),
    "sequence": QT_TRANSLATE_NOOP("Labels", "plays on press, while held and on release"),
}
MACRO_TARGETS = {
    "app": QT_TRANSLATE_NOOP("Labels", "run by the app"),
    "mouse": QT_TRANSLATE_NOOP("Labels", "stored in the mouse"),
}
STEP_CLICKS = {
    "left": QT_TRANSLATE_NOOP("Labels", "Left click"),
    "right": QT_TRANSLATE_NOOP("Labels", "Right click"),
    "middle": QT_TRANSLATE_NOOP("Labels", "Middle click"),
    "back": QT_TRANSLATE_NOOP("Labels", "Back click"),
    "forward": QT_TRANSLATE_NOOP("Labels", "Forward click"),
}
STEP_BUTTONS = {
    "left": QT_TRANSLATE_NOOP("Labels", "the left button"),
    "right": QT_TRANSLATE_NOOP("Labels", "the right button"),
    "middle": QT_TRANSLATE_NOOP("Labels", "the middle button"),
    "back": QT_TRANSLATE_NOOP("Labels", "the back button"),
    "forward": QT_TRANSLATE_NOOP("Labels", "the forward button"),
}


def _tr(text):
    return QCoreApplication.translate("Labels", text)


def duration(ms):
    if ms >= 1000:
        return QCoreApplication.translate("Labels", "{seconds} s").format(seconds=f"{ms / 1000:g}")
    return QCoreApplication.translate("Labels", "{ms} ms").format(ms=ms)


def macro_summary(macro, where=True):
    """"4 steps · plays once · stored in the mouse", in the window's language (where=False: without
    the last part, for a card whose tag already says it)."""
    counts = [len(p) for p in macro.parts()] if macro.mode == "sequence" else [len(macro.steps)]
    n = sum(counts)
    if len(counts) > 1:
        count = QCoreApplication.translate("Labels", "{counts} steps").format(counts=" + ".join(map(str, counts)))
    elif n == 1:
        count = QCoreApplication.translate("Labels", "1 step")
    else:
        count = QCoreApplication.translate("Labels", "{count} steps").format(count=n)
    parts = (count, _tr(MACRO_MODES[macro.mode])) + ((_tr(MACRO_TARGETS[macro.target]),) if where else ())
    return " · ".join(parts)


def step_text(step, key_name):
    """One macro step in words: "Press Ctrl + S", "Wait 30 ms"."""
    a, kind = step.args, step.kind
    if kind in ("key", "key-down", "key-up"):
        from ..macros import parse_combo
        key = key_name(*parse_combo(a["combo"]))
        if kind == "key-down":
            return QCoreApplication.translate("Labels", "Hold {key}").format(key=key)
        if kind == "key-up":
            return QCoreApplication.translate("Labels", "Release {key}").format(key=key)
        if step.hold_ms:
            return QCoreApplication.translate("Labels", "Press {key} for {time}").format(key=key, time=duration(step.hold_ms))
        return QCoreApplication.translate("Labels", "Press {key}").format(key=key)
    if kind == "text":
        return QCoreApplication.translate("Labels", "Type “{text}”").format(text=a["text"])
    if kind == "delay":
        return QCoreApplication.translate("Labels", "Wait {time}").format(time=duration(a["ms"]))
    if kind == "click":
        click = _tr(STEP_CLICKS[a["button"]])
        return QCoreApplication.translate("Labels", "{action} for {time}").format(action=click, time=duration(step.hold_ms)) if step.hold_ms else click
    if kind == "button-down":
        return QCoreApplication.translate("Labels", "Hold {key}").format(key=_tr(STEP_BUTTONS[a["button"]]))
    if kind == "button-up":
        return QCoreApplication.translate("Labels", "Release {key}").format(key=_tr(STEP_BUTTONS[a["button"]]))
    if kind in ("scroll", "hscroll"):
        n = a["amount"]
        if kind == "scroll":
            text = QCoreApplication.translate("Labels", "Scroll up {amount}") if n >= 0 else QCoreApplication.translate("Labels", "Scroll down {amount}")
        else:
            text = QCoreApplication.translate("Labels", "Scroll right {amount}") if n >= 0 else QCoreApplication.translate("Labels", "Scroll left {amount}")
        return text.format(amount=abs(n))
    if kind == "move":
        return QCoreApplication.translate("Labels", "Move the pointer {dx}, {dy}").format(dx=a["dx"], dy=a["dy"])
    from ..macros import parse_media
    name = keys.consumer_name(parse_media(a["key"]))
    return _tr(CONSUMER_LABELS[name]) if name in CONSUMER_LABELS else step.describe()


# ---------------------------------------------------------------- Games & apps rules, in words

def rule_trigger(rule, game_names=None):
    """"While Dota 2 is running", in the window's language."""
    from ..rules import ANY_GAME
    if rule.trigger == "game":
        if rule.value == ANY_GAME:
            return QCoreApplication.translate("Labels", "While any game is running")
        name = (game_names or {}).get(rule.value) or QCoreApplication.translate("Labels", "Steam app {id}").format(id=rule.value)
        return QCoreApplication.translate("Labels", "While {name} is running").format(name=name)
    if rule.trigger == "app":
        return QCoreApplication.translate("Labels", "While {app} is in front").format(app=rule.value)
    if rule.trigger == "title":
        return QCoreApplication.translate("Labels", "While a window title contains “{text}”").format(text=rule.value)
    return QCoreApplication.translate("Labels", "While playing media contains “{text}”").format(text=rule.value)


def rule_action(rule, profile_name=lambda key: None):
    """"Color #ff0000, profile slot 2", in the window's language. profile_name(id): what a profile on
    the computer is called, or None if it's gone."""
    from ..rules import LIGHTING
    light = None
    if rule.lighting:
        name = QCoreApplication.translate("GamesPage", LIGHTING[rule.lighting])
        light = f"{name} {rule.color}" if rule.lighting in ("color", "breathing") else name
    if rule.profile:
        name = profile_name(rule.profile)
        profile = (QCoreApplication.translate("Labels", "Profile “{name}”").format(name=name) if name else
                   QCoreApplication.translate("Labels", "Profile deleted: pick another"))
        return f"{light} · {profile}" if light else profile
    if light and rule.slot:
        return QCoreApplication.translate("Labels", "{lighting}, profile slot {slot}").format(lighting=light, slot=rule.slot)
    if rule.slot:
        return QCoreApplication.translate("Labels", "Profile slot {slot}").format(slot=rule.slot)
    return light or QCoreApplication.translate("Labels", "Nothing yet")


TEMPLATE_NAMES = {"Any Steam game": QT_TRANSLATE_NOOP("Labels", "Any Steam game"),
                  "Spotify album colors": QT_TRANSLATE_NOOP("Labels", "Spotify album colors")}


def template_name(rule):
    """A ready-made rule's name (brands stay as they are)."""
    return _tr(TEMPLATE_NAMES[rule.name]) if rule.name in TEMPLATE_NAMES else rule.name
