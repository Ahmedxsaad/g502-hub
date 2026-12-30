<img src="g502hub/gui/assets/logo.svg" width="96" alt="">

# G502 Hub

[![2,100+ downloads](https://img.shields.io/badge/downloads-2%2C100%2B-0b7fb8)](https://github.com/Ahmedxsaad/g502-hub/releases)

**An unofficial G HUB alternative for Logitech G502 mice, on Linux:** the G502 HERO,
G502 Proteus Spectrum, G502 Proteus Core, G502 LIGHTSPEED, G502 X LIGHTSPEED, G502 X and
G502 X PLUS.
[g502hub.ahmedxsaad.me](https://g502hub.ahmedxsaad.me)

DPI levels and sniper, lighting with live screen, audio and game effects,
button remapping with G-Shift, onboard profiles, macros, and rules that change
everything when you start a game or a YouTube video. No Windows, no Wine,
no root.

**Official downloads:** only this repository, its
[releases](https://github.com/Ahmedxsaad/g502-hub/releases) and the install script on
[g502hub.ahmedxsaad.me](https://g502hub.ahmedxsaad.me). Fake copies of this project exist, with
their own download buttons: don't run what they offer. Packages made by other people are
marked as such under [Install](#install).

![G502 Hub: live lighting following the screen, per-game rules and onboard profiles](docs/screenshots/hero.webp)

## Supported mice

| | |
|---|---|
| <a href="docs/screenshots/models/g502-hero.webp"><img src="docs/screenshots/models/g502-hero.webp" width="320" alt="G502 Hub with a G502 HERO"></a> | **G502 HERO**<br>Wired (`046d:c08b`). 5 profiles, DPI lights and logo. |
| <a href="docs/screenshots/models/g502-proteus-spectrum.webp"><img src="docs/screenshots/models/g502-proteus-spectrum.webp" width="320" alt="G502 Hub with a G502 Proteus Spectrum"></a> | **G502 Proteus Spectrum**<br>Wired (`046d:c332`). 3 profiles, DPI lights and logo. It has the HERO's shape, so the app shows the HERO's photo. |
| <a href="docs/screenshots/models/g502-proteus-core.webp"><img src="docs/screenshots/models/g502-proteus-core.webp" width="320" alt="G502 Hub with a G502 Proteus Core"></a> | **G502 Proteus Core**<br>The first G502, wired (`046d:c07d`). 3 profiles. Its lights aren't supported yet (it uses an older lighting feature). The app shows the HERO's photo, which has the same shape. |
| <a href="docs/screenshots/models/g502-lightspeed.webp"><img src="docs/screenshots/models/g502-lightspeed.webp" width="320" alt="G502 Hub with a G502 LIGHTSPEED"></a> | **G502 LIGHTSPEED**<br>On its cable (`046d:c08d`) or its LIGHTSPEED receiver. 5 profiles, the battery level, DPI lights and logo. The app shows the HERO's photo, which has the same shape. |
| <a href="docs/screenshots/models/g502-x-lightspeed.webp"><img src="docs/screenshots/models/g502-x-lightspeed.webp" width="320" alt="G502 Hub with a G502 X LIGHTSPEED"></a> | **G502 X LIGHTSPEED**<br>On its cable (`046d:c098`), its LIGHTSPEED receiver or a POWERPLAY mousepad. 5 profiles and the battery level; it has no lights. |
| <a href="docs/screenshots/models/g502-x.webp"><img src="docs/screenshots/models/g502-x.webp" width="320" alt="G502 Hub with a G502 X"></a> | **G502 X**<br>Wired (`046d:c099`). 5 profiles; it has no lights. The app shows the X LIGHTSPEED's photo, which has the same shape. |
| <a href="docs/screenshots/models/g502-x-plus.webp"><img src="docs/screenshots/models/g502-x-plus.webp" width="320" alt="G502 Hub with a G502 X PLUS"></a> | **G502 X PLUS**<br>On its cable (`046d:c095`) or its LIGHTSPEED receiver. 5 profiles, the battery level and its lights, all together (each zone by itself isn't supported yet). The app shows the X LIGHTSPEED's photo, which has the same shape. |

Want another Logitech mouse supported? [Here's how to help](docs/get-your-mouse-supported.md):
two read-only commands, an issue, and trying a test version.

## Install

```sh
curl -fsSL https://g502hub.ahmedxsaad.me/install.sh | sh
```

It installs the dependencies with your package manager, puts the app in
`~/.local/share/g502-hub`, adds the permission rule that lets your user talk
to the mouse, and adds **G502 Hub** to your applications menu. Uninstall with
`curl -fsSL https://g502hub.ahmedxsaad.me/install.sh | sh -s -- --uninstall`.

On Ubuntu 26.04 and later, you can install a real Debian package instead:
download `g502-hub_<version>-1_all.deb` from the
[latest release](https://github.com/Ahmedxsaad/g502-hub/releases/latest), then

```sh
sudo apt install ./g502-hub_*_all.deb
```

apt fetches everything it needs, the permission rule included. Earlier Ubuntu
versions don't package PySide6, so neither this nor the installer works there.

On Arch, EndeavourOS, Manjaro and CachyOS you can build a real pacman
package instead, from the PKGBUILD in [`packaging/aur`](packaging/aur):

```sh
mkdir g502-hub && cd g502-hub && curl -LO https://raw.githubusercontent.com/Ahmedxsaad/g502-hub/main/packaging/aur/PKGBUILD
makepkg -si
```

To build it from a checkout instead, with your own changes in it, use the one in
[`packaging/local`](packaging/local):

```sh
git clone https://github.com/Ahmedxsaad/g502-hub && cd g502-hub/packaging/local
makepkg -si
```

There is also a community package on the AUR,
[`g502-hub`](https://aur.archlinux.org/packages/g502-hub) (`yay -S g502-hub`). It is maintained by
[ilovesusu](https://github.com/ilovesusu), not by this project. It uses that same PKGBUILD, and an
[automatic check](.github/workflows/aur.yml) compares the two several times a day. As with any AUR
package, read the PKGBUILD before you install it.

On openSUSE Tumbleweed and Fedora 45, [throttlemeister](https://github.com/throttlemeister)
(also not part of this project) builds RPM packages from each release tag on the
[openSUSE Build Service](https://build.opensuse.org/package/show/home:throttlemeister/g502-hub):
download one there, or add the repository to get updates.

Built and tested on EndeavourOS with KDE Plasma 6 (Wayland). The installer and
the Debian package are tested on Ubuntu 26.04. On the Fedora side, the installer is
reported working on Nobara (#24).

Close Piper / ratbagd while using G502 Hub: ratbagd overwrites the mouse's
G-Shift layer whenever it saves.

## What it does

**Lighting**
- *On the mouse*: Fixed, Breathing, Color cycle or Off for the DPI lights and
  the logo, together or separately. Saved in the mouse, so it works without
  the app and on any computer.
- *Live effects*, made by the app while it runs (it stays in the tray):
  - **Screen sampler**: the mouse glows with the film, video or game on your
    screen. Each zone follows the whole screen, the center or an edge.
  - **Audio visualizer**: pulse, spectrum or rainbow beats, from whatever is playing.
  - **Color wave** from the DPI lights to the logo.
  - **DPI colors**: the lights show which DPI level you're on.
- A color wheel with hex/RGB fields and your own saved colors.

**Sensitivity**: up to 5 DPI levels from 100 to 25,600 on a draggable track,
default and sniper level, report rate up to 1000 Hz. Try values freely: nothing
changes on the mouse until you click Apply. An on-screen popup shows the new
DPI when you switch levels.

**Buttons**: all 11 buttons, on the primary layer and the G-Shift layer:
mouse buttons, scrolling, DPI and profile controls, any key combination
(labelled for your keyboard layout), F13 to F24, media keys. A key or mouse
button can also be a toggle: press once to hold it down, again to let go (the
app does this one, so it needs G502 Hub running).

**Macros**: record them by typing or build them step by step (keys, text,
waits, clicks, scrolling, media keys), with how long each key or click is
held. Saved on the mouse they play on any
computer; run by the app they can also type text in your layout, repeat while
you hold the button, toggle on and off, or play different steps on press,
while held and on release.

**Scripts**: G HUB-style Lua, one script per profile, with an editor, examples and
import from `.lua` files and Logitech XML profiles. They run in the app (sandboxed,
no files or network), so they need G502 Hub running. They need `lupa` with Lua 5.3: `python-lupa` on Arch;
on Ubuntu, whose package only has Lua 5.1, `pip install --user --break-system-packages lupa`.

**Profiles**: the 5 onboard slots: rename, activate, include in the G9 cycle,
reset to factory, copy, **export to a file and import** (share your setup),
plus full backups and restore.

**Profiles on this computer**: as many more as you like, each with its own DPI
levels, buttons, G-Shift layer, macros and lighting. Switch to them by hand or
let a Games & apps rule do it. G502 Hub plays their buttons, so they need it
running; left and right click always stay with the mouse. When you quit, the
mouse goes back to its own profile, and nothing about them is written to its
memory.

**Games & apps**: rules like

| When | Then |
|---|---|
| YouTube is playing | red |
| an anime with "One Piece" in the title is playing | orange breathing, profile slot 3 |
| Spotify is playing | colors from the album's cover, changing with each song |
| any Steam game is running | colors from the game's cover art, profile slot 1 |
| Counter-Strike 2 is running | game-driven: health, bomb, flashbangs |

Triggers: a game is running (Steam and Proton games are found automatically),
an app is in front, a window title contains something, or the media that's
playing contains something (browsers, mpv, VLC, Spotify, anime apps…). Rules for
apps and window titles only work on KDE Plasma for now.

**In the tray**: G502 Hub keeps your rules, macros and live effects going from
there. With a wireless mouse, its icon can show the battery level (in Settings).

**Game-driven lighting** (new in 0.2; reports from real matches welcome)
- **CS2 and Dota 2** through Valve's official Game State Integration (one
  click in Settings): health, team colors, bomb timer, flashbangs, kills, mana.
- **LIGHTSYNC bridge for Proton games**: Windows games with built-in Logitech
  lighting talk to a small `LogitechLed.dll` that G502 Hub adds to that game's
  Proton prefix, so they light the mouse like they do with G HUB on Windows.
  Experimental; turn it on per game in Settings.

**Internationalization (i18n)**
- In 13 languages: English, Deutsch, Español, Français, Italiano, Polski, Português (Brasil), Türkçe, Русский, العربية, 日本語, 한국어 and 简体中文. It follows your system language, or pick one in Settings.
  Fixes from native speakers are welcome (`g502hub/gui/translations/*.ts`, opened with Qt Linguist).

## Screenshots

| | |
|---|---|
| ![Games & apps rules](docs/screenshots/games.webp) | ![Lighting saved on the mouse](docs/screenshots/lighting.webp) |
| ![Sensitivity](docs/screenshots/sensitivity.webp) | ![Buttons](docs/screenshots/assignments.webp) |
| ![Onboard profiles](docs/screenshots/profiles.webp) | ![Macros](docs/screenshots/macros.webp) |
| ![Lua scripts](docs/screenshots/scripts.webp) | ![Live lighting](docs/screenshots/lighting-live.webp) |

The mouse in the app is Logitech's product photo, which the app downloads from
logitechg.com the first time it starts ([NOTICE.md](NOTICE.md)).

## Safety

G502 Hub talks to the mouse directly over HID++ 2.0 (`/dev/hidraw`), the same
protocol G HUB uses.

- Before its first change each session it saves a full backup of the mouse's
  memory to `~/.local/share/g502-hub/backups/`; any backup can be restored
  from the Profiles page.
- It writes only the user profile area, never the factory profiles, and reads
  every write back to check it.
- Bytes it doesn't understand are kept as they are; byte-exact round trips of
  real memory dumps are part of the tests.
- It never uses the hidden factory/engineering features of the firmware.
- Live effects only change the lights' RAM: quitting brings the saved
  lighting straight back.
- A profile kept on the computer only changes the mouse's RAM too. If the app
  crashes while one is on, a small helper gives the mouse back its own profile.

## FAQ

**Which G502 models?** The wired G502 HERO (USB `046d:c08b`), the G502
Proteus Spectrum (`046d:c332`), the first G502 (Proteus Core, `046d:c07d`), the wireless G502
LIGHTSPEED, on its cable (`046d:c08d`) or through its receiver, the G502 X LIGHTSPEED, on its cable
(`046d:c098`), through its receiver or through a POWERPLAY mousepad, the
wired-only G502 X (`046d:c099`) and the G502 X PLUS, on its cable (`046d:c095`) or
through its receiver. For
another model, follow [docs/get-your-mouse-supported.md](docs/get-your-mouse-supported.md):
two read-only commands, then an ["Another mouse" issue](https://github.com/Ahmedxsaad/g502-hub/issues/new?template=another_mouse.yml).
Adding a model needs someone with it to help test; how the code side works is in
[docs/adding-a-mouse.md](docs/adding-a-mouse.md).

**Wayland?** Yes, that's what it's built on. Screen capture goes through the
desktop's screen-sharing portal (KDE asks once which screen to share), the
active window comes from a tiny KWin script, popups use Plasma's OSD. On
other desktops everything except active-window rules works.

**The mouse photo?** The picture of the mouse in the app is Logitech's
product photo. It isn't part of this project: the app downloads it once from
logitechg.com the first time it starts. See [NOTICE.md](NOTICE.md).

**Does anything leave my computer?** No. Screen and audio are analysed
locally, and nothing is sent anywhere. The only download is the mouse photo,
once, from Logitech's website.

## Command line

```sh
g502hub info            # device, firmware, live DPI/rate, LED zones
g502hub profiles        # all 5 onboard slots at a glance
g502hub show 2          # one slot: DPI, buttons + G-Shift layer, lighting
g502hub backup          # full onboard memory dump
g502hub restore FILE --yes

g502hub activate 3
g502hub set 2 --dpi 400,800,1600,3200 --default 3 --shift 1 --rate 1000 --name "Desktop"
g502hub bind 2 g7 key:ctrl+c
g502hub bind 2 g8 media:volume-up --gshift
g502hub led 2 all breathing 00dcff --period 4000 --brightness 80
g502hub disable 5       # skip slot 5 when cycling profiles with G9
g502hub spy             # print raw button presses (Mouse Button Spy)
```

From a source checkout use `python3 -m g502hub` instead of `g502hub`.

## Development

```sh
git clone https://github.com/Ahmedxsaad/g502-hub && cd g502-hub
sudo install -m644 udev/70-g502-hub.rules /etc/udev/rules.d/
sudo udevadm control --reload && sudo udevadm trigger --action=change --subsystem-match=hidraw
sudo udevadm trigger --action=change --sysname-match=uinput
python3 -m g502hub.gui                     # the app
QT_QPA_PLATFORM=offscreen python3 -m pytest
tools/update-translations.sh               # extract & compile GUI translations (.ts / .qm)
tools/new_mouse.py report.md               # triage a new mouse from its owner's probe report
sh bridge/logitechled/build.sh             # LogitechLed.dll (needs clang, llvm, lld)
QT_QPA_PLATFORM=offscreen tools/screenshots.py   # README / website screenshots
tools/deploy-site.sh                       # publish the website (Cloudflare)
```

The packages it needs are the ones [install.sh](install.sh) installs. On Arch:
`python pyside6 qt6-svg python-numpy python-gobject python-dbus-fast python-evdev gst-plugins-base gst-plugin-pipewire libpulse`.

### Where to start

| You want to | Open first |
|---|---|
| change a page of the app | its file in `g502hub/gui/pages/` |
| change the window, the top bar or the tray | `g502hub/gui/app.py`, then `chrome.py` next to it |
| change what is sent to the mouse | `g502hub/device.py`, with `docs/protocol.md` beside it |
| change what is saved in the mouse | `g502hub/onboard.py` |
| add a mouse | `docs/adding-a-mouse.md` |
| work on it with an AI assistant | `CLAUDE.md`: the rules, how it all works and a code map |

### Code map

```
g502hub/                  everything that works without a window
  hidpp.py                HID++ 2.0 transport over hidraw
  device.py               the mouse models and their features: DPI, report rate, LEDs, battery, button spy
  onboard.py              reads and writes the profiles saved in the mouse
  backup.py               dump/restore of the mouse's memory
  sharing.py              profile files (.g502profile)
  computer.py             the profiles kept on the computer: their files, and what the app does for each button
  hostmode.py, hostguard.py   the mouse under the app's control for them, and what puts it back after a crash
  cli.py                  the g502hub command
  macros.py               your macros: their steps, and turning them into key presses or the mouse's format
  macro.py                the format the mouse itself stores a macro in
  scripts.py, lua_keys.py   your Lua scripts, one per profile; the key names they use
  buttons.py              the G502's buttons, in the same order for every model
  keys.py, keylabels.py   key names, and how your keyboard layout prints them
  rules.py                Games & apps rules
  context.py              what's happening: active window (KWin), media (MPRIS), Steam games
  lightfx.py              color maths for the live effects
  lightsync_bridge.py     installs the bridge into Proton prefixes
  settings.py, udev.py, about.py   saved settings, the permission rule, project links

g502hub/effects/          what runs beside the mouse
  screen.py, audio.py     colors from the screen (portal + PipeWire) and from sound (parec)
  gsi.py, lightsync.py    colors from CS2 and Dota 2, and from games under Proton
  spy.py, macroplayer.py  hears button presses, plays macros
  luaenv.py               runs a Lua script in a sandbox, with G HUB's functions
  sink.py, kbdmon.py      a script's key presses and clicks; which modifier keys are held

g502hub/gui/              the app (PySide6)
  app.py, chrome.py       the main window and tray; its rail and top bar
  state.py                talks to the mouse on its own thread, holds its settings and saves your changes
  live.py                 runs the live lighting effects
  macro_engine.py, rules_engine.py, lua_engine.py   run the macros, the Games & apps rules and the Lua scripts
  mouse_view.py, photo.py, shapes.py   the mouse picture and its clickable buttons
  theme.py, widgets.py    colors, icons and stylesheet; shared widgets
  labels.py, i18n.py      translated names; languages
  system.py, updates.py, tour.py   autostart and permissions, updates, the first-run tour
  translations/           translation files (.ts source and .qm binary)

g502hub/gui/pages/        one file per page
  assignments.py          the Buttons page
  computer_profiles.py    the "On this computer" part of the Profiles page
  lighting.py, sensitivity.py, profiles.py, macros.py, scripts.py, games.py, settings.py, about.py

bridge/logitechled/       the LogitechLed.dll stand-in (freestanding C)
tests/                    pytest, with a simulated mouse
docs/protocol.md          wire protocol reference with sources
docs/hardware-notes.md    behaviour verified on the real mouse
docs/get-your-mouse-supported.md   what a mouse owner does to get it added
docs/adding-a-mouse.md    how a new model gets supported
```

## Credits

Made by **Ahmed Saad**: [ahmedxsaad.me](https://ahmedxsaad.me) ·
[GitHub](https://github.com/Ahmedxsaad) · [LinkedIn](https://www.linkedin.com/in/ahmedsaad0/)

Built on the public work of [libratbag](https://github.com/libratbag/libratbag),
[Solaar](https://github.com/pwr-Solaar/Solaar),
[cvuchener/hidpp](https://github.com/cvuchener/hidpp),
[OpenRGB](https://gitlab.com/CalcProgrammer1/OpenRGB) and the Linux kernel's
`hid-logitech-hidpp` driver, whose notes on Logitech's HID++ protocol helped
map the mouse (see [docs/protocol.md](docs/protocol.md)).

## License

[GNU GPL v3 or later](LICENSE). See [NOTICE.md](NOTICE.md) for trademarks,
the mouse photo, third-party components and privacy.

An unofficial, independent project. Not affiliated with, endorsed or supported
by Logitech. Logitech, Logitech G, G HUB, LIGHTSYNC, HERO and G502 are
trademarks of Logitech Europe S.A.
