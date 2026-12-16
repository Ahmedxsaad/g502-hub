# Get your mouse supported

G502 Hub adds a mouse once someone who owns it helps: I can't test mice I don't have. You
run two commands, paste what they save into an issue, and later try a test version. That's
how the G502 Proteus Spectrum (#7) and the G502 X LIGHTSPEED (#6) were added.

Check the [supported mice](../README.md#supported-mice) first. The wired G502 X
(`046d:c099`) and the G502 X LIGHTSPEED on its cable (`046d:c098`) are separate models.

Most recent Logitech G mice are candidates. The report from step 3 shows whether yours is.

## 1. Get the probe

You need `git` and Python 3, nothing else:

```
git clone https://github.com/Ahmedxsaad/g502-hub && cd g502-hub
```

If G502 Hub is running, quit it first (tray icon > Quit).

## 2. Plug in the mouse

Wired, or with its receiver plugged in. Move it so it's awake.

## 3. Run the report

```
sudo python3 tools/hidpp_probe.py --report
```

It saves `g502-hub-report.md` in that folder. It only reads from the mouse: its name,
features, DPI, lights, battery and memory layout. It needs `sudo` because the permission rule
doesn't cover a mouse G502 Hub doesn't know yet. The probe is one file, `tools/hidpp_probe.py`,
if you want to read it first.

If the report says a feature is listed at one index but Root returned another, the probe
skipped it. Unplug and reconnect the mouse, then run the report again before the button test.

**Wireless mouse?** Run it twice: once on its cable, once through its receiver. The second
run replaces the file, so rename the first one in between:

```
mv g502-hub-report.md g502-hub-report-cable.md
```

## 4. Run the button test

```
sudo python3 tools/hidpp_probe.py --buttons
```

Press each button it asks for. Enter skips one your mouse doesn't have. It saves
`g502-hub-buttons.md`. It changes nothing stored on the mouse.

## 5. Open an issue

Open an ["Another mouse" issue](https://github.com/Ahmedxsaad/g502-hub/issues/new?template=another_mouse.yml)
and paste the files: the report (both, for a wireless mouse) and the button test. If the
button test found "another button", say which one you pressed.

## 6. Try the test version

When there's something to try, I'll reply in the issue with a branch name. Then, in the
same folder:

```
git fetch && git checkout <branch>
python3 -m g502hub.gui
```

It needs G502 Hub's dependencies: installing G502 Hub once with the
[install script](https://g502hub.ahmedxsaad.me) gets them. Click **Allow access** when it
asks. It backs up the mouse's memory before it changes anything, and the Profiles page can
restore that backup.

Then say in the issue what works and what doesn't: each button, DPI, lighting and profiles.
Once it all works, it goes into the next release.
