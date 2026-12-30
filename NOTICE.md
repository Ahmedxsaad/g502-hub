# Notices

## License

G502 Hub is free software: you can redistribute it and/or modify it under the
terms of the GNU General Public License as published by the Free Software
Foundation, either version 3 of the License, or (at your option) any later
version. See [LICENSE](LICENSE).

## Not affiliated with Logitech

G502 Hub is an unofficial, independent project. It is not affiliated with,
endorsed, sponsored or supported by Logitech. Logitech, Logitech G, G HUB,
LIGHTSYNC, HERO and G502 are trademarks of Logitech Europe S.A., used here only
to say which mouse this software works with.

Counter-Strike 2, Dota 2 and Steam are trademarks of Valve Corporation.
All other trademarks are the property of their respective owners.

## The mouse photo

The picture of the mouse in the app is Logitech's product photo. The photo file
is not part of this project's code or packages: each installation downloads it
once, directly from Logitech's website (logitechg.com), the first time the app
starts, and keeps it in `~/.local/share/g502-hub/` for that user. The project
website shows the G502 X with its photo, loaded the same way, from Logitech's
server. Screenshots of the app, in this repository and on the website, show the
app as it looks, with that photo in it.

## The 3D mouse on the website and in the README

The G502 in 3D on the website (`website/3d/`) and in the README's banner (`docs/images/`) is made from a model of the mouse by
heraSK, published on Blend Swap under CC0 1.0 (public domain):
https://blendswap.com/blend/16092. We used the copy on Printables, uploaded there by
Books: https://www.printables.com/model/816364-logitech-g502-gaming-mouse-model. We
split it into its parts, simplified it, replaced its materials and drew the current
logo.

## How the mouse is supported

G502 Hub talks to the mouse over Logitech's HID++ protocol, learned from the
public source code and notes of other open-source projects (see
[docs/protocol.md](docs/protocol.md) for every reference) and from talking to
the mouse itself. It contains no code from Logitech, and no Logitech software
was decompiled to write it.

The LIGHTSYNC bridge (`bridge/logitechled/`) is an independent implementation
of the function names of Logitech's LED SDK, written so that games can talk to
G502 Hub for interoperability. It contains no Logitech code or headers.

CS2 and Dota 2 lighting uses Valve's Game State Integration, a feature Valve
provides for exactly this purpose.

## Third-party software

G502 Hub uses these libraries at run time. They are installed separately by
your package manager and are not included in this repository.

| Component | License |
|---|---|
| Qt 6 and PySide6 | LGPL-3.0 |
| NumPy | BSD-3-Clause |
| PyGObject and GStreamer | LGPL-2.1-or-later |
| dbus-fast | MIT |
| libxkbcommon | MIT |
| PipeWire / libpulse (`parec`) | MIT / LGPL-2.1-or-later |
| lupa (optional, for Lua scripts) | MIT |

The app's icons are from [Lucide](https://lucide.dev) (ISC license, with parts from
Feather under MIT). They are included in `g502hub/gui/assets/lucide/` with their license.

The website serves its own copies of the Instrument Sans
and JetBrains Mono fonts, all under the SIL Open Font License (the license
files are in `website/fonts/`).

Parts of the Lua scripting runtime (`g502hub/effects/luaenv.py`,
`g502hub/effects/kbdmon.py`, `g502hub/effects/sink.py` and `g502hub/lua_keys.py`)
are adapted from [pxmouse](https://github.com/Gianlz/pxmouse) under the MIT
License:

```text
MIT License

Copyright (c) 2026 Gianlz

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

## Privacy

Everything runs on your computer. Screen and audio are analysed locally for
the live effects and are never stored or sent anywhere. The app goes online
for two things only: the one-time download of the mouse photo from Logitech's
website, and a check for a newer release on GitHub once a day, which Settings
can turn off. That check sends nothing but the request itself.
