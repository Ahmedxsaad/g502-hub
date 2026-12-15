# Adding a mouse

How a new Logitech mouse goes from an issue to a release, based on what the G502 Proteus
Spectrum (#7) and the G502 X LIGHTSPEED (#6, #14) took. You can't test on the mouse
yourself, so the order is: ask for exactly what's needed, triage it with a tool, add the
model with tests built from the owner's data, then have the owner try a test branch.

## 1. Is it a candidate?

G502 Hub edits the mouse's onboard memory, so the mouse must speak HID++ 2.0 and have
**0x8100 Onboard Profiles** in a layout `onboard.Profile` knows (formats 1 to 5 today: the
Proteus Core uses 1, the HERO and Proteus Spectrum 2, the G502 LIGHTSPEED and X LIGHTSPEED 3,
the wired X and the G203 LIGHTSYNC 4, and the X PLUS 5, same byte layout). Everything else is optional and
the app adapts:

| Feature | Without it |
|---|---|
| 0x2201 Adjustable DPI | no DPI range or live DPI |
| 0x8060 Report rate | report rate buttons do nothing |
| 0x8110 Mouse Button Spy | no macros run by the app, no toggles, no `--buttons` test |
| 0x8070 RGB effects | Lighting page and live lighting hidden (the X) |
| 0x1004 Unified Battery | no battery pill, unless it has 0x1001 Battery Voltage and the kernel's hid-logitech-hidpp reads that (the app shows the kernel's level) |

A mouse with another profile format, more or fewer than 11 buttons, or no onboard memory is
real work (codec, pictures, pages), not just a new `Model`.

## 2. What to ask the owner

The **Another mouse** issue template asks for both of these, and
[get-your-mouse-supported.md](get-your-mouse-supported.md) walks owners through them. If
someone writes in a plain issue, send them that page or the same commands:

```
git clone https://github.com/Ahmedxsaad/g502-hub && cd g502-hub
sudo python3 tools/hidpp_probe.py --report     # saves g502-hub-report.md (reads only)
sudo python3 tools/hidpp_probe.py --buttons    # saves g502-hub-buttons.md
```

- **G502 Hub must be closed** (tray icon > Quit). `--buttons` refuses to run next to it: both
  use the Button Spy.
- **Wireless mice: two reports**, one on the cable and one through the receiver, and the mouse
  must be awake (move it first). The cable gives the id profile files are named after; the
  receiver run gives the receiver's id and the id of the node the kernel makes for the mouse
  behind it. Each is a separate line in the permission rule.
- `--report` reads the name, firmware, feature table, DPI, report rates, LED zones, battery,
  the Button Spy's count and mapping, and the onboard memory layout plus a hex dump of the
  profile directory and the active profile. It never writes. It prints a device reached
  through two nodes (receiver and the mouse's own node) once.
- `--buttons` starts the Button Spy (its only write, stopped on exit) and asks for each
  button in the HERO's terms: left click, wheel tilt, back, forward, sniper, the two buttons
  left of the left click. Buttons it didn't ask for come out as "another button": ask which
  one they pressed.

The probe is a single file with no dependencies on purpose: it runs under `sudo` from a fresh
clone, before anything is installed.

## 3. Triage

Save the text from the issue to files (the `<details>` and fences can stay) and run:

```
tools/new_mouse.py report.md --buttons buttons.md \
    --fixture tests/fixtures/onboard-<pid>-probe.json --source "#<issue>"
```

It prints which of the features above the mouse has, its profile format and memory layout
(known or not), its USB ids with where each goes, and from the button test the
`positions=(...)` tuple for the model. `--fixture` writes the directory and active profile
from the report as a test fixture. Check every `note:` it prints. A button it guessed (the
one left over, usually G9) should be confirmed with the owner.

Also check by eye: the Button Spy mapping should read `01 02 03 … 0b` (spy bit n = profile
button slot n, which `positions` assumes), and the active profile should decode with
`onboard.Profile.decode()` and encode back byte for byte (`tests/test_models.py` does that for
the X).

## 4. Code

For a G502-like mouse (11 buttons, known format), most of it is two entries:

1. **`g502hub/device.py`**: a `Model` in `ALL_MODELS`. It holds everything about the mouse:

   ```python
   NEW = Model("G502 LIGHTSPEED", "046d:c08d",      # its DeviceName, and its cable's id
               positions=(…),                        # from tools/new_mouse.py --buttons
               photo="lightspeed",                   # its key in gui/photo.py PHOTOS
               cable=(0xC08D,),                      # ids it shows up with on its cable,
               nodes=(0x407F,),                      # behind a receiver (the mouse's own node),
               receivers=(0xC539, 0xC53A))           # and of the receivers it pairs with
   ```

   `MODELS`, `RECEIVERS` and the permission rule are all made from `ALL_MODELS`. `name` must
   be what the mouse answers to DeviceName, since that's how it's found behind a receiver
   when the kernel gives it no node of its own.
2. **Permission rule**: regenerate it with `python3 -m g502hub.udev > udev/70-g502-hub.rules`.
   The app installs the same text. Cables and receivers get an `ATTRS{idProduct}` line; the
   mouse's own node gets a `KERNELS=="0003:046D:<PID>.*"` line, which works behind any receiver
   (its own, a POWERPLAY's, …). Users who installed an older rule get "Allow access" again
   the first time they plug the new mouse in (Settings › Device access also offers to update it).
3. **Photo** (`g502hub/gui/photo.py`): a `Photo` in `PHOTOS` with:
   - Logitech's top-view gallery PNG from `resource.logitechg.com` (2500×2160), plus the
     `crop` and `size` that cut the mouse out of it;
   - `spots`: the hotspot of every button, measured on the cropped picture (copy
     `_x_elements`);
   - `leds` and `callouts` if its lights are mapped. Without them the picture simply shows
     no lights.

   The app downloads the photo on first use and never ships it. Ask before downloading it
   yourself. Thumb buttons are hard to see from the top, so their spots are approximate until
   the owner confirms them. Draw the spots over the photo to check them: a misplaced spot is
   easy to miss otherwise (the X's tilt-right spot was 28 px off).
4. **Names**: nothing to do while `positions` maps every button to a HERO slot. Badges,
   CLI names and macro-card names come from `g502hub/buttons.py`, and translated names from
   `gui/labels.py` `BUTTON_NAMES`. Both are in HERO-slot order, and a test checks that they
   agree.
5. **Tests**: `tests/test_models.py::test_every_model_has_what_the_app_needs` runs for every
   model and says what's missing: ids, positions, photo spots, the fixture, the rule. Then add:
   - the ids to the `find_mouse` cases;
   - a decode and re-encode of the fixture's profile;
   - the names `positions` gives;
   - if it's wireless, the battery, asleep and receiver paths with `FakeHidpp`.
6. **Pictures**: `QT_QPA_PLATFORM=offscreen tools/screenshots.py --models` saves the
   Assignments page of every model to `docs/screenshots/models/<model.slug>.webp`, simulated
   from its fixture (no mouse needed). Add a column for it to the "Supported mice" table in
   `README.md` and a card to the "mice" section of `website/index.html`. The website links
   Logitech's photo on `resource.logitechg.com` (same crop as its `Photo`) and hosts none.
7. **Docs**: the slot map in `docs/protocol.md`, the supported list in `README.md`,
   `website/index.html`, `.github/ISSUE_TEMPLATE/bug_report.yml`, and the descriptions in
   `pyproject.toml`, `packaging/aur/PKGBUILD` and `.SRCINFO`, `packaging/g502-hub.desktop`
   and `about.py`.

If the mouse differs from the HERO:
- **No RGB**: nothing to do. `led_zones()` returns `[]` and every page hides its lighting.
- **Fewer profiles or sectors**: fine. `OnboardInfo` drives the slot count, and empty slots
  are filled from the factory profile on first use.
- **Another sector size**: check `write_sector`, `sharing.py` and `macros.ONBOARD_CAPACITY`.
- **Other buttons**: `positions` can only point at HERO slots 0–10. A new button needs a row
  in `buttons.py`, a translated name in `labels.py` and a spot in `photo.py`.
- **Extra bindings after the buttons** (the X keeps scroll up/down in slots 11 and 12): the
  profile codec keeps unknown bytes, so they survive as long as nothing rewrites them.

## 5. The test branch

Push the work to a branch (never straight to main for hardware you don't have) and ask the
owner to try it. The reply that worked on #6:

```
To try it, quit G502 Hub first (tray icon > Quit), then:

    cd g502-hub && git fetch && git checkout <branch>
    python3 -m g502hub.gui

If it asks for access, click "Allow access". It backs up the mouse's memory before
it changes anything. Could you check that each button on the Assignments page sits in
the right place on the picture, that a change (a DPI level, say) sticks, and paste
anything odd it prints in the terminal? `git checkout main` takes you back afterwards.
```

Merge once the owner confirms, then release as usual.

## Lessons from the G502 X

- Receivers answer HID++ 1.0 error frames (0x8F) for index 0xFF and empty slots (0x08 unknown
  device, 0x09 resource error). A receiver isn't a mouse, and "no answer" is different from
  "error".
- The kernel (hid-logitech-dj) gives each paired device its own hidraw node. Its HID_PHYS
  ends in `:<device index>`, and that index goes in every request on that node.
- A wireless mouse can be asleep. `G502()` pings it first (0.5 s, no retries) and raises
  `DeviceAsleep`, so the window says "move it to wake it up" instead of hanging.
- G HUB writes `PROFILE_NAME_DEFAULT` as the name of unnamed profiles. `Profile.label` hides
  it.
- Unused slots can be erased (bad CRC). The app fills one with the factory profile before
  activating or editing it.
- The permission rule matched only the X's own receiver at first, so the X behind a
  POWERPLAY mousepad couldn't be opened (#14). That's why the mouse's node is matched by
  its own id.

Never touch the hidden engineering features the report lists (0x1801, 0x1802, 0x1806,
0x180B, 0x18A1, 0x18B1, 0x1E00, 0x1E22, 0x1EB0): the probe only lists them.
