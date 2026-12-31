# G502 Hub: notes for Claude

An unofficial G HUB replacement for Logitech G502 mice on Linux: the G502 HERO (046d:c08b), the
Proteus Spectrum (c332), the first G502 or Proteus Core (c07d), the G502 LIGHTSPEED (c08d on its
cable, 407f behind a receiver), the G502 X LIGHTSPEED (c098 on its
cable, 409f behind a receiver), the wired G502 X (c099) and the G502 X PLUS (c095 on its cable,
4099 behind a receiver).
Python ≥ 3.11 (developed on 3.14) and PySide6. It talks HID++ 2.0 straight over `/dev/hidraw*`
and edits the mouse's onboard memory, so most settings work on any computer, even without the app.
Repo: github.com/Ahmedxsaad/g502-hub. Site: g502hub.ahmedxsaad.me. Licence: GPL-3.0-or-later.

## Rules

**The mouse**
- **Back up before writing.** Every write path goes through `MouseState.flush()` (GUI) or
  `cli.Session` (CLI), which save a full `backup.dump()` once per session before the first
  write. Write sectors only with `G502.write_sector()`. It refuses ROM sectors, out-of-range
  sectors and bad CRCs, retries on BUSY and checks by reading back.
- **The profile directory is written last** (`init_user_profiles`, `backup.restore`), so an
  interrupted copy leaves the factory profiles in use.
- **Never call hidden engineering features**: 0x1801, 0x1802, 0x1806, 0x180B, 0x18A1, 0x18B1,
  0x1E00, 0x1E22, 0x1EB0. The probe lists them and must never call them (a test checks 0x1E00).
- **Host mode** (a computer profile is on) changes only the mouse's RAM. Enter and leave it only
  through `hostmode.enter()`/`leave()`, never leave it on when the app quits, and wrap any job that
  reads or writes the mouse's memory in `MouseState._on_memory()`. Left and right click always stay
  with the mouse, except while G-Shift is held.
- **Don't use Piper/ratbagd**: it overwrites the G-Shift layer. The app warns when ratbagd runs.
- **Unknown bytes must survive**: decoders keep `raw` and encoders write over it (`onboard.py`).
  Never rebuild a sector from scratch.
- **Other tools share the mouse**: the HID++ software id is picked from `hidpp.FREE_SW_IDS`
  (not the kernel's, OpenRGB's, libratbag's, Solaar's or G HUB's), and `G502.exclusive()` locks
  across processes.

**Tests**
- Tests never open `/dev/hidraw*` or `/dev/uinput`, never emit real input events, and never use
  the network. Use the fakes: `MemoryG502` (tests/test_device.py), `FakeHidpp` (test_models),
  `FakeNode` (test_probe), and the fake portal in test_effects.
- Run them with `QT_QPA_PLATFORM=offscreen python3 -m pytest -q`. They must stay green, and
  every change gets a test.

**Git and GitHub**
- **Commit only when asked.** No `Co-Authored-By` or any AI attribution in commits or PRs.
- Commit as `163880552+Ahmedxsaad@users.noreply.github.com`. Never publish any other address.
- **The owner posts GitHub comments.** Write each reply to a file, with a small `post.sh` that runs
  `gh issue comment N --body-file …`, and let the owner run it.
- **Don't run code from outside PRs locally.** Read it.
- **Downloads need the owner's OK first**, including Logitech's mouse photos.

**On the owner's machine**
- Don't run `hidpp_probe.py --buttons` while G502 Hub runs: it stops the app's Button Spy.
- Don't start the screen-capture portal (it pops a share dialog) without saying so.
- Never close, kill or ask to close the owner's desktop apps. For benchmarks, measure several
  times and use the median.
- Look at the GUI with an offscreen render and a fake mouse, not the real one.

**Text and translations**
- Every user-visible string goes through `self.tr()` or `QCoreApplication.translate(ctx, …)`.
  `QT_TRANSLATE_NOOP` marks tables.
- 13 languages: English plus de, es, fr, it, pl, pt_BR, tr, ru, ar (laid out right to left),
  ja, ko and zh_CN (`gui/i18n.py` `AVAILABLE_LANGUAGES`, each under its own name).
- After changing strings, run `tools/update-translations.sh`, which updates every `.ts` and
  compiles the `.qm` files. Then translate the new `type="unfinished"` entries in **every**
  language and run the script again. The `.qm` files are committed and ship. `tests/test_i18n.py`
  fails while any language is incomplete or a translation drops a `{placeholder}`.
- Long translations must never widen the side panel (440 px). Titles and headings wrap; use
  `widgets.Switch` in a row with a wrapping label rather than `QCheckBox`, `widgets.ElideButton`
  for buttons in rows and grids and `widgets.ElideLabel` for one-line text (both end with "…" and
  show the full text in a tooltip). Rail labels stay at about 11 characters (they shrink to fit).
  Check German, Russian, Spanish and Arabic renders after layout changes.
- UI copy is short and plain: sentence case, says what happens to the mouse, no jargon.

**Must stay in sync**
- `udev/70-g502-hub.rules` is generated from `device.ALL_MODELS` by `python3 -m g502hub.udev`
  (the app installs the same text). Regenerate it after touching a model; tests check it.
- `tools/hidpp_probe.py` must not import `g502hub`: it runs under sudo from a fresh clone.
  `BUTTON_GUIDE` and `GUIDE_HERO_SLOTS` there stay aligned.
- The version appears in `pyproject.toml`, `g502hub/__init__.py`, `packaging/aur/PKGBUILD` and
  `.SRCINFO`, and `packaging/local/PKGBUILD` (the same package, built from a checkout).
- `website/mouse.js` places the 3D mouse, its logo and its buttons in the coordinates of the app's
  pictures (`gui/photo.py`). `website/3d/` is packed from heraSK's CC0 model (see NOTICE.md).
- `g502hub/gui/assets/logo.svg` (the app's logo and icon, installed as `g502-hub.svg` by every package)
  and `website/logo.svg` are the same file (a test checks). `chrome.paint_logo()` reads its shapes.
- Every model in `device.ALL_MODELS` has a row in the README's "Supported mice" table, linking its
  picture (`docs/screenshots/models/<slug>.webp`), and a card in the website's mice section (a test checks).
- `effects/lightsync.py` constants mirror `bridge/logitechled/protocol.h` (a test checks them).

## Commands

```sh
python3 -m g502hub.gui                          # the app (one instance; a second one raises the window)
G502HUB_TRACE=1 python3 -m g502hub.gui          # same, printing every HID++ report on stderr
python3 -m g502hub info                         # the CLI (g502hub --help)
QT_QPA_PLATFORM=offscreen python3 -m pytest -q  # tests
tools/update-translations.sh                    # lupdate + lrelease for every language
sudo python3 tools/hidpp_probe.py --report      # what a user runs for a new mouse or a bug
tools/new_mouse.py report.md --buttons b.md     # triage a new mouse from what they sent
QT_QPA_PLATFORM=offscreen tools/screenshots.py  # README/site screenshots (a simulated HERO, no mouse needed)
QT_QPA_PLATFORM=offscreen tools/screenshots.py --models  # one picture per model, simulated from tests/fixtures
sh bridge/logitechled/build.sh                  # LogitechLed.dll (clang, llvm, lld)
sh tools/deploy-site.sh                         # publish website/ + install.sh + docs/screenshots (Cloudflare)
sh tools/source-archive.sh                      # dist/g502-hub-<version>.tar.gz for a release, and its checksum
sh packaging/deb/build.sh                       # dist/g502-hub_<version>-1_all.deb (on Ubuntu 26.04+; CI does it)
```

**Release X.Y.Z**
1. Bump the five version spots, then run `makepkg --printsrcinfo > .SRCINFO` in `packaging/aur`.
2. Run the tests.
3. Commit "Release X.Y.Z". Run `sh tools/source-archive.sh`: it makes `dist/g502-hub-X.Y.Z.tar.gz`
   from that commit and puts its checksum in `packaging/aur`. Amend the commit with it (the file
   leaves `packaging/aur` out, so it stays the same) and tag `vX.Y.Z` ("G502 Hub X.Y.Z").
4. Check that the AUR package builds cleanly (in an archlinux container, with the file next to
   the PKGBUILD so it isn't downloaded).
5. Push main and the tag, and right after that
   `gh release create vX.Y.Z dist/g502-hub-X.Y.Z.tar.gz --verify-tag --title "G502 Hub X.Y.Z" --notes-file …`:
   the AUR package needs the attached file. The "AUR package" workflow checks it.
6. `sh tools/deploy-site.sh`.
7. Publishing the release starts the "Debian package" workflow, which builds the `.deb` on
   Ubuntu 26.04, installs and tests it, and attaches it to the release. Check it's there.

The app's update check reads GitHub's `releases/latest`. The AUR package is maintained by
someone else, who syncs `packaging/aur` from release tags. `tools/check-aur.sh` (CI every 15
minutes) checks that every AUR commit matches the tag byte for byte. The package builds from the
source file attached to the release, not a git clone, so that GitHub counts installs and updates.

## How it works

1. **Finding the mouse.** `device.find_mouse()` scans `hidpp.hidpp_nodes()` (hidraw nodes
   with HID++ long reports):
   - first a node whose pid is in `MODELS` (cables first, then the node the kernel makes for a
     mouse behind a receiver: its HID_PHYS ends in `:<device index>`);
   - otherwise a receiver in `RECEIVERS`, where `paired_index()` pings indexes 1–6 by name.

   `G502()` pings a wireless mouse first and raises `DeviceAsleep`. A `PermissionError`
   becomes `NoPermission`: the window offers "Allow access", which installs the udev rule
   through pkexec (`system.PermissionFix`).
2. **One thread talks to the mouse.** `gui/state.py` `Bridge`/`_Worker`: every device call is
   `bridge.call(fn(dev), done(result, error))`. It runs in order on one QThread, and `done`
   comes back on the UI thread. The worker opens `G502()` lazily and drops it on
   `OSError`/`DeviceNotFound`.
3. **Loading.** `MouseState.load()` reads everything once (directory, profiles, ROM
   profiles, other sectors, active slot, DPI index, model data) and emits `loaded`.
   - A mouse G HUB never set up gets its factory profiles copied first (#12), after a backup.
   - Polling: the active slot and DPI every 250 ms on a cable, 1 s wireless, 2 s while
     reconnecting; the battery every 60 s.
4. **Editing.** Pages call `state.edit(mutate)`: the profile changes in memory, and 700 ms
   later `flush()` backs up (once a session), writes and reloads the active profile. LED/DPI
   previews are RAM-only and never saved.
   - The Sensitivity page edits a draft: nothing reaches the mouse (no live DPI) until Apply,
     which replays the draft's changes in one `state.edit`.
   - The picture's color cycle and breathing count from `MouseState.led_epoch`: `sync_leds()`
     restarts the saved effect in RAM (on connect, a profile switch, a reload, a preview, or the
     window shown again after 15 min) and notes when; it leaves the lights alone during live effects.
5. **Engines** (all optional, all from the tray):
   - `LiveLighting`: a 30 fps timer, RAM-only `set_led`, sources started lazily (screen
     portal, audio via `parec`, CS2/Dota GSI on :41502, the LIGHTSYNC UDP bridge on :41503).
   - `MacroEngine`: app macros disable the button on the mouse. The Button Spy (0x8110,
     its own hidraw fd and thread) then tells `MacroPlayer` (evdev uinput) to play.
   - Computer profiles (#24): with one on, `state.active_key` is its id (`c` + 7 hex digits) and
     `active_slot` is None. The mouse is in host mode: it sends only the buttons `button_mapping()`
     leaves it, and `MacroEngine._play` plays the rest on the Button Spy's own thread, reading
     `state.playing` (the `computer.Plan` and mapping the mouse really has, set on the device thread).
     A switch changes the plan at once, but the mapping only while no button the mouse sends is held
     (`hostmode.busy_buttons`): the mouse lets go of it, which ends a drag.
     DPI buttons, G-Shift clicks and profile buttons go to the window's thread. The poll puts the
     mouse back in host mode if another program took it out, and gives up after 3 times in 30 s.
     `hostguard.py`, a small process holding the mouse open, restores it if the app dies.
     The mouse doesn't show the DPI level by itself then: `hostmode.show_level()` does (0x1300).
     Any request that ends the connection starts it over (`Bridge.dropped`): the mouse may be on its
     own profile by then, or on its cable.
   - `LuaEngine` (#27): the active profile's G HUB-style script, sandboxed Lua 5.3 (optional lupa,
     `effects/luaenv.py`) on its own thread, fed by the Button Spy. The page saves and runs a script
     only on Apply. `KeyboardMonitor` reads modifiers only, and only once a script asks.
   - `RulesEngine`: a 300 ms tick over `ContextWatcher` (KWin script and MPRIS over D-Bus,
     a Steam /proc scan) switches profile and/or lighting.
6. **Window** (`gui/app.py`, painted parts in `gui/chrome.py`):
   - a full-height rail of pages (the mark at its top), each a `Page` with a side `panel` and an
     optional `center` (otherwise the `MouseView` photo); a `full` page hides the panel. Pages are
     built the first time they open (`MainWindow.page_at`, wired in `_wire`); until then
     `self.pages[i]` is None, so read per-page facts from the classes in `RAIL`;
   - beside it, the top bar: the device chip (its menu: backups, details), the profile pill, the
     status, the DPI readout, the battery pill, an update pill and the ? menu (tour, bug, About);
   - the `Backdrop` paints the room light (the logo's color) behind everything;
   - with no mouse, or a wireless one asleep, `Placeholder` fills the middle;
   - `gui/tour.py`: the first-run tour (`settings["tour_done"]`);
   - single instance through `QLocalServer`;
   - close-to-tray.

## Files

```
g502hub/hidpp.py         HID++ 2.0 transport: framing, replies by feature/function/sw id, node scan
g502hub/device.py        Model/ALL_MODELS (everything per mouse), find_mouse, G502 (onboard, DPI, rate, LEDs, battery, spy); kernel_battery (0x1001 mice: the level in /sys/class/power_supply)
g502hub/udev.py          the permission rule, made from ALL_MODELS
g502hub/onboard.py       codecs: Profile (formats 2 and 3), Directory, Binding, LedEffect, CRC
g502hub/macro.py         onboard macro codec (format 1); macros.py: the user's macros, app playback
g502hub/backup.py        dump/save/restore (~/.local/share/g502-hub/backups)
g502hub/cli.py           command line (info, show, bind, set, led, backup, restore, spy, …)
g502hub/buttons.py       the G502's buttons in HERO-slot order: CLI names, badges, short names
g502hub/sharing.py       .g502profile files; settings.py: ~/.config/g502-hub/settings.json
g502hub/computer.py      profiles kept on the computer: the Store (~/.config/g502-hub/profiles), button_mapping, Plan
g502hub/hostmode.py      host mode for them: enter, leave, Guard; hostguard.py: the process that undoes it after a crash
g502hub/rules.py         Games & apps rules; context.py: what's in front (KWin, MPRIS, Steam)
g502hub/keys.py          HID usages ↔ names ↔ evdev; keylabels.py: layout-aware key labels
g502hub/lightfx.py       live effect color maths; lightsync_bridge.py: the DLL into Proton prefixes
g502hub/scripts.py       the Lua scripts, one per slot, and importing them; lua_keys.py: G HUB's key names
g502hub/effects/         screen.py, audio.py, gsi.py, lightsync.py, macroplayer.py, spy.py; for Lua scripts: luaenv.py
                         (the sandbox and the API), sink.py (what they press), kbdmon.py (modifiers held)
g502hub/gui/app.py       MainWindow, top bar, rail, tray, single instance; chrome.py: the painted parts
g502hub/gui/state.py     MouseState and the device thread (Bridge)
g502hub/gui/tour.py      the guided tour overlay
g502hub/gui/mouse_view.py, photo.py, shapes.py   the mouse picture: a Photo per model (download/crop,
                         button spots, light areas), the LED glow
g502hub/gui/live.py, macro_engine.py, rules_engine.py, lua_engine.py   the engines above
g502hub/gui/pages/       lighting, assignments, sensitivity, profiles, computer_profiles (its lower part), macros,
                         scripts, games, settings, about
g502hub/gui/theme.py     colors, stylesheet, painted icons; widgets.py: shared widgets
g502hub/gui/labels.py    translated names (buttons in HERO-slot order); i18n.py: languages
g502hub/gui/system.py    autostart, OSD, udev rule + PermissionFix; updates.py: update check
tools/                   hidpp_probe.py, new_mouse.py, screenshots.py, update-translations.sh,
                         deploy-site.sh, install-desktop.sh, check-aur.sh, source-archive.sh
bridge/logitechled/      LogitechLed.dll stand-in (freestanding C) for Proton games
docs/                    protocol.md (wire reference), hardware-notes.md, adding-a-mouse.md,
                         get-your-mouse-supported.md (for owners), ghub-features.md
website/                 the site (static); install.sh is served from it too
packaging/               aur/PKGBUILD + .SRCINFO, deb/ (the .deb: build.sh, control, test.sh), the .desktop file; udev/: the permission rule
tests/fixtures/          real onboard dumps: HERO (full, blank), Proteus, X
```

**Buttons by HERO slot.** `buttons.HERO_BUTTONS`, the translated `gui/labels.BUTTON_NAMES` and
the photo's hotspots are all in the HERO's slot order (G1 left … G9, tilt right, tilt left). Every model maps its own slots onto
them with `Model.positions`. Adding a mouse: `docs/adding-a-mouse.md`.
