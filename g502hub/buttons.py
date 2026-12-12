"""The G502's buttons, in the G502 HERO's onboard slot order (= its Button Spy bit order).

Every model maps its own slots onto these with device.Model.positions, so a button's names,
its badge on the picture and its spot on the photo are shared by every G502. A mouse with a
button the HERO lacks needs a row here, a translated name in gui/labels.py (BUTTON_NAMES,
same order) and a spot in gui/photo.py. See docs/adding-a-mouse.md.
"""

from typing import NamedTuple


class Button(NamedTuple):
    key: str    # what the CLI calls it (g502hub bind g6 …)
    badge: str  # on the picture
    short: str  # in a macro's list of buttons it's on
    label: str  # the CLI's description


HERO_BUTTONS = [
    Button("g1", "G1", "G1", "G1 left click"),
    Button("g2", "G2", "G2", "G2 right click"),
    Button("g3", "G3", "G3", "G3 middle click"),
    Button("g4", "G4", "G4", "G4 back"),
    Button("g5", "G5", "G5", "G5 forward"),
    Button("g6", "G6", "G6", "G6 sniper"),
    Button("g7", "G7", "G7", "G7 behind G8"),
    Button("g8", "G8", "G8", "G8 front of left"),
    Button("g9", "G9", "G9", "G9 behind wheel"),
    Button("tilt-right", "›", "tilt right", "wheel tilt right"),
    Button("tilt-left", "‹", "tilt left", "wheel tilt left"),
    # Buttons the HERO lacks, after its 11
    Button("dpi", "G6", "G6", "G6 behind the wheel (the G203's DPI button)"),
]
