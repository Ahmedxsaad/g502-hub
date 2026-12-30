#!/bin/sh
# After `apt install ./dist/g502-hub_*.deb`: check that the installed copy is complete and its
# dependencies are all there. Run from anywhere; it never touches a mouse.
set -eu
cd /
python3 - <<'PY'
import importlib, pkgutil
import g502hub
assert g502hub.__file__.startswith("/usr/lib/python3/dist-packages/g502hub/"), g502hub.__file__
names = [m.name for m in pkgutil.walk_packages(g502hub.__path__, "g502hub.") if not m.name.endswith("__main__")]
for name in names:
    importlib.import_module(name)
print(f"{len(names)} modules import from {g502hub.__path__[0]}")
import gi
for lib in ("Gst", "GstApp", "GstVideo"):
    gi.require_version(lib, "1.0")
from gi.repository import Gst, GstApp, GstVideo  # noqa: F401  the screen and music effects
Gst.init(None)
assert Gst.ElementFactory.find("pipewiresrc") and Gst.ElementFactory.find("appsink"), "GStreamer plugins"
import dbus_fast, evdev  # noqa: F401  the portal, and macros the app plays
from importlib import resources
assert resources.files("g502hub.gui").joinpath("translations/de.qm").is_file(), "translations"
PY
g502hub --help >/dev/null
command -v g502hub-gui parec >/dev/null
test -f /usr/lib/udev/rules.d/70-g502-hub.rules
test -f /usr/share/applications/g502-hub.desktop
test -f /usr/share/icons/hicolor/scalable/apps/g502-hub.svg
echo "the installed package is complete"
