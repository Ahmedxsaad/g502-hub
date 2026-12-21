"""Every icon the window asks for exists: the design's Lucide ones, or the few drawn in theme.py."""

import re
from pathlib import Path

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication  # noqa: E402

from g502hub.gui import theme  # noqa: E402

GUI = Path(theme.__file__).parent


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def names_in_code():
    found = set()
    for path in GUI.rglob("*.py"):
        if path.name == "system.py":  # its icon= is the desktop's own (the OSD), not ours
            continue
        text = path.read_text()
        found |= set(re.findall(r'(?<![_a-z])icon\("([a-z0-9-]+)"', text))
        found |= set(re.findall(r'\bicon="([a-z0-9-]+)"', text))
        found |= set(re.findall(r'paint_icon\([^,]+, "([a-z0-9-]+)"', text))
    found |= set(theme.LUCIDE)
    return found


def test_every_icon_in_the_code_exists(app):
    missing = [n for n in sorted(names_in_code())
               if theme._lucide(n) is None and theme._icon_path(n).isEmpty()]
    assert not missing


def test_the_design_icons_come_with_their_licence():
    assert all((theme.LUCIDE_DIR / f"{name}.svg").is_file() for name in theme.LUCIDE.values())
    assert "ISC" in (theme.LUCIDE_DIR / "LICENSE.txt").read_text()


def test_an_icon_is_drawn_in_the_color_asked(app):
    image = theme.icon("sensitivity", color="#ff0000", active="#ff0000", size=24).pixmap(24, 24).toImage()
    reds = [image.pixelColor(x, y) for x in range(image.width()) for y in range(image.height())
            if image.pixelColor(x, y).alpha() > 200]
    assert reds and all(c.red() > 200 and c.green() < 60 for c in reds)


def test_without_qtsvg_the_icons_are_drawn_instead(app, monkeypatch):
    """QtSvg is a separate package on Arch and Debian: missing it must not stop the app."""
    import sys
    monkeypatch.setitem(sys.modules, "PySide6.QtSvg", None)
    theme._icon.cache_clear()
    try:
        image = theme.icon("sensitivity", color="#ff0000", active="#ff0000").pixmap(24, 24).toImage()
        assert any(image.pixelColor(x, y).alpha() for x in range(image.width()) for y in range(image.height()))
        assert not theme.icon("power").isNull()  # one with no drawn shape: blank, not a crash
    finally:
        theme._icon.cache_clear()
