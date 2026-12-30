<p align="center">
  <a href="https://g502hub.ahmedxsaad.me">
    <picture>
      <source media="(prefers-reduced-motion: reduce) and (prefers-color-scheme: dark)" srcset="docs/images/banner-dark-still.webp">
      <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/banner-light-still.webp">
      <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-dark.webp">
      <img src="docs/images/banner-light.webp" width="100%" alt="G502 Hub: the G502 app Linux never got. DPI, buttons, macros, lights, and a profile for every game.">
    </picture>
  </a>
</p>

<p align="center">
  <a href="https://github.com/Ahmedxsaad/g502-hub/releases"><img src="https://img.shields.io/badge/downloads-2%2C100%2B-0b7fb8?style=flat-square" alt="2,100+ downloads"></a>
  <a href="https://github.com/Ahmedxsaad/g502-hub/releases/latest"><img src="https://img.shields.io/github/v/release/Ahmedxsaad/g502-hub?style=flat-square&label=version&color=0b7fb8" alt="Latest version"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-GPL--3.0-0b7fb8?style=flat-square" alt="License: GPL 3.0"></a>
</p>

<p align="center">
  <b><a href="https://g502hub.ahmedxsaad.me">Website</a></b> ·
  <b><a href="#install">Install</a></b> ·
  <b><a href="#what-it-does">Features</a></b> ·
  <b><a href="#supported-mice">Supported mice</a></b> ·
  <b><a href="#faq">Questions</a></b> ·
  <b><a href="#development">Development</a></b>
</p>

**G502 Hub is an unofficial G HUB alternative for Logitech G502 mice on Linux.** Set up your DPI,
buttons, macros and lights, and give every game its own profile. Most of it is saved in the mouse,
so it works on any computer, even without the app. No Windows, no Wine, no root, no account.

```sh
curl -fsSL https://g502hub.ahmedxsaad.me/install.sh | sh
```

![G502 Hub: live lighting following the screen, per-game rules and onboard profiles](docs/screenshots/hero.webp)

## What it does

<table>
  <tr>
    <td width="50%" valign="top">
      <a href="docs/screenshots/games.webp"><img src="docs/screenshots/games.webp" alt="The Games &amp; apps page, with a rule that turned the mouse red for YouTube"></a>
      <h3>A profile for every game</h3>
      Start a game, open an app or play a video, and your buttons, DPI and lights change by
      themselves. Yours come back when you leave.
    </td>
    <td width="50%" valign="top">
      <a href="docs/screenshots/assignments.webp"><img src="docs/screenshots/assignments.webp" alt="The Buttons page, with the sniper button picked on the mouse"></a>
      <h3>All 11 buttons, twice</h3>
      Click a button on the mouse and choose what it does: keys, shortcuts, media, macros. Hold
      G-Shift and each one does something else.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <a href="docs/screenshots/lighting-live.webp"><img src="docs/screenshots/lighting-live.webp" alt="The Lighting page, with the lights following the screen"></a>
      <h3>Lights that follow your screen</h3>
      Or your music, your DPI level, the album cover on Spotify, or your health in Counter-Strike 2.
    </td>
    <td valign="top">
      <a href="docs/screenshots/sensitivity.webp"><img src="docs/screenshots/sensitivity.webp" alt="The Sensitivity page, with four DPI levels"></a>
      <h3>DPI and sniper</h3>
      Up to 5 levels from 100 to 25,600 DPI, a sniper level, and up to 1000 reports a second.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <a href="docs/screenshots/macros.webp"><img src="docs/screenshots/macros.webp" alt="The Macros page, with the steps of a macro"></a>
      <h3>Macros</h3>
      Record them or build them step by step: keys, text, clicks, scrolling, waits. Save them in the
      mouse, or let the app repeat and toggle them.
    </td>
    <td valign="top">
      <a href="docs/screenshots/profiles.webp"><img src="docs/screenshots/profiles.webp" alt="The Profiles page: five in the mouse, more on the computer"></a>
      <h3>As many profiles as you like</h3>
      Up to 5 live in the mouse. Keep any number of others on your computer, and share them as files.
    </td>
  </tr>
  <tr>
    <td valign="top">
      <a href="docs/screenshots/scripts.webp"><img src="docs/screenshots/scripts.webp" alt="The Scripts page, with a Lua script in the editor"></a>
      <h3>Your G HUB scripts</h3>
      Lua scripts work like they do in G HUB, one per profile. Bring yours, or start from an example.
    </td>
    <td valign="top">
      <a href="docs/screenshots/lighting.webp"><img src="docs/screenshots/lighting.webp" alt="The Lighting page, with a color cycle saved in the mouse"></a>
      <h3>Colors saved in the mouse</h3>
      Fixed, breathing or color cycle, for the logo and the DPI lights. They stay on any computer.
    </td>
  </tr>
</table>

It speaks 13 languages. In the tray it uses under 2 % of one processor core, or about 6 % while the
lights follow your screen (measured with a G502 HERO on an Intel i5-1235U).

<details>
<summary><b>Every feature in detail</b></summary>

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

**Game-driven lighting** (reports from real matches welcome)
- **CS2 and Dota 2** through Valve's official Game State Integration (one
  click in Settings): health, team colors, bomb timer, flashbangs, kills, mana.
- **LIGHTSYNC bridge for Proton games**: Windows games with built-in Logitech
  lighting talk to a small `LogitechLed.dll` that G502 Hub adds to that game's
  Proton prefix, so they light the mouse like they do with G HUB on Windows.
  Experimental; turn it on per game in Settings.

**Languages**
- In 13 languages: English, Deutsch, Español, Français, Italiano, Polski, Português (Brasil), Türkçe, Русский, العربية, 日本語, 한국어 and 简体中文. It follows your system language, or pick one in Settings.
  Fixes from native speakers are welcome (`g502hub/gui/translations/*.ts`, opened with Qt Linguist).
</details>

## Supported mice

| | Connects with | Profiles in the mouse | Battery level | Lights |
|---|---|:---:|:---:|---|
| **[G502 HERO](docs/screenshots/models/g502-hero.webp)** | cable | 5 | – | logo and DPI lights |
| **[G502 Proteus Spectrum](docs/screenshots/models/g502-proteus-spectrum.webp)** | cable | 3 | – | logo and DPI lights |
| **[G502 Proteus Core](docs/screenshots/models/g502-proteus-core.webp)** (the first G502) | cable | 3 | – | not yet: it uses an older lighting feature |
| **[G502 LIGHTSPEED](docs/screenshots/models/g502-lightspeed.webp)** | receiver or cable | 5 | ✓ | logo and DPI lights |
| **[G502 X LIGHTSPEED](docs/screenshots/models/g502-x-lightspeed.webp)** | receiver, POWERPLAY mousepad or cable | 5 | ✓ | the mouse has none |
| **[G502 X](docs/screenshots/models/g502-x.webp)** | cable | 5 | – | the mouse has none |
| **[G502 X PLUS](docs/screenshots/models/g502-x-plus.webp)** | receiver or cable | 5 | ✓ | all together, not each zone by itself yet |

Click a name to see the app with that mouse. Mice with the same shape share a photo: the HERO's, or
the X LIGHTSPEED's for the X family.

<details>
<summary><b>USB ids, to check which one you have</b></summary>

Run `lsusb | grep 046d` with the mouse on its cable:

| Id | Mouse |
|---|---|
| `046d:c08b` | G502 HERO |
| `046d:c332` | G502 Proteus Spectrum |
| `046d:c07d` | G502 Proteus Core |
| `046d:c08d` | G502 LIGHTSPEED |
| `046d:c098` | G502 X LIGHTSPEED |
| `046d:c099` | G502 X |
| `046d:c095` | G502 X PLUS |

</details>

**Have another Logitech mouse?** [Here's how to get it supported](docs/get-your-mouse-supported.md):
two read-only commands, an issue, and trying a test version.

## Install

```sh
curl -fsSL https://g502hub.ahmedxsaad.me/install.sh | sh
```

It installs the dependencies with your package manager, puts the app in
`~/.local/share/g502-hub`, adds the permission rule that lets your user talk
to the mouse, and adds **G502 Hub** to your applications menu.

> [!WARNING]
> **Fake copies of this project exist**, with their own download buttons: don't run what they offer.
> The only official downloads are this repository, its
> [releases](https://github.com/Ahmedxsaad/g502-hub/releases) and the install script on
> [g502hub.ahmedxsaad.me](https://g502hub.ahmedxsaad.me). Packages made by other people are marked
> as such below.

> [!IMPORTANT]
> Close Piper / ratbagd while using G502 Hub: ratbagd overwrites the mouse's G-Shift layer whenever
> it saves.

<details>
<summary><b>Ubuntu 26.04 and later: a Debian package</b></summary>

Download `g502-hub_<version>-1_all.deb` from the
[latest release](https://github.com/Ahmedxsaad/g502-hub/releases/latest), then

```sh
sudo apt install ./g502-hub_*_all.deb
```

apt fetches everything it needs, the permission rule included. Earlier Ubuntu
versions don't package PySide6, so neither this nor the installer works there.

</details>

<details>
<summary><b>Arch, EndeavourOS, Manjaro and CachyOS: a pacman package</b></summary>

Build it from the PKGBUILD in [`packaging/aur`](packaging/aur):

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

</details>

<details>
<summary><b>openSUSE Tumbleweed and Fedora 45: RPM packages</b></summary>

[throttlemeister](https://github.com/throttlemeister) (not part of this project) builds RPM packages
from each release tag on the
[openSUSE Build Service](https://build.opensuse.org/package/show/home:throttlemeister/g502-hub):
download one there, or add the repository to get updates.

</details>

<details>
<summary><b>Uninstall</b></summary>

```sh
curl -fsSL https://g502hub.ahmedxsaad.me/install.sh | sh -s -- --uninstall
```

If you installed a package, remove it with your package manager instead.

</details>

Built and tested on EndeavourOS with KDE Plasma 6 (Wayland). The installer and
the Debian package are tested on Ubuntu 26.04. On the Fedora side, the installer is
reported working on Nobara ([#24](https://github.com/Ahmedxsaad/g502-hub/issues/24)).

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

**Does anything leave my computer?** No. Screen and audio are analysed
locally, and nothing is sent anywhere. The only download is the mouse photo,
once, from Logitech's website.

**Does it work on Wayland?** Yes, that's what it's built on. Screen capture goes through the
desktop's screen-sharing portal (KDE asks once which screen to share), the
active window comes from a tiny KWin script, popups use Plasma's OSD. On
other desktops everything except active-window rules works.

**Do I have to keep it running?** Not for your DPI, buttons, onboard macros and saved lights: those
live in the mouse. Live lights, Games & apps rules, scripts and the profiles kept on your computer
need the app, in the window or in the tray.

**Can you add my mouse?** Maybe, with your help: someone who has it needs to test. Follow
[docs/get-your-mouse-supported.md](docs/get-your-mouse-supported.md), two read-only commands, then an
["Another mouse" issue](https://github.com/Ahmedxsaad/g502-hub/issues/new?template=another_mouse.yml).
How the code side works is in [docs/adding-a-mouse.md](docs/adding-a-mouse.md).

**Where does the mouse photo come from?** The picture of the mouse in the app is Logitech's
product photo. It isn't part of this project: the app downloads it once from
logitechg.com the first time it starts. See [NOTICE.md](NOTICE.md).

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

<details>
<summary><b>What every file does</b></summary>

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

</details>

## Credits

Made by **Ahmed Saad**: [ahmedxsaad.me](https://ahmedxsaad.me) ·
[GitHub](https://github.com/Ahmedxsaad) · [LinkedIn](https://www.linkedin.com/in/ahmedsaad0/)

Built on the public work of [libratbag](https://github.com/libratbag/libratbag),
[Solaar](https://github.com/pwr-Solaar/Solaar),
[cvuchener/hidpp](https://github.com/cvuchener/hidpp),
[OpenRGB](https://gitlab.com/CalcProgrammer1/OpenRGB) and the Linux kernel's
`hid-logitech-hidpp` driver, whose notes on Logitech's HID++ protocol helped
map the mouse (see [docs/protocol.md](docs/protocol.md)).

The mouse at the top of this page and on the website is made from a 3D model by heraSK
([CC0](NOTICE.md)).

## License

[GNU GPL v3 or later](LICENSE). See [NOTICE.md](NOTICE.md) for trademarks,
the mouse photo, third-party components and privacy.

An unofficial, independent project. Not affiliated with, endorsed or supported
by Logitech. Logitech, Logitech G, G HUB, LIGHTSYNC, HERO and G502 are
trademarks of Logitech Europe S.A.
