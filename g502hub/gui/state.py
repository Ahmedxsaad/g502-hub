"""Device access off the UI thread, and the editable state of the mouse."""

import time

from PySide6.QtCore import QCoreApplication, QEventLoop, QObject, QThread, QTimer, Signal, Slot

from .. import backup, onboard, settings
from ..device import (HERO_POSITIONS, MODE_ONBOARD, RGB_EFFECTS, ROM, DeviceAsleep, DeviceNotFound, G502,
                      NoPermission, dpi_range_summary)
from ..hidpp import ERR_NOT_ALLOWED, HidppError

SAVE_DELAY_MS = 700
POLL_MS = 250
WIRELESS_POLL_MS = 1000  # each poll is two requests over the radio
RECONNECT_MS = 2000
BATTERY_MS = 60_000


class _Worker(QObject):
    finished = Signal(object, object, object)  # callback, result, error

    def __init__(self):
        super().__init__()
        self.dev = None

    @Slot(object, object)
    def run(self, fn, callback):
        result = error = None
        try:
            if self.dev is None:
                self.dev = G502()
            result = fn(self.dev)
        except (OSError, DeviceNotFound) as e:
            # Unplugged, or never there: reopen on the next call
            self._drop()
            error = e
        except HidppError as e:
            # Through a receiver, look for the mouse again next time: it may be on its cable now,
            # and the receiver says it doesn't know it (#21). An error from the mouse itself
            # means it's there: keep it open, or every refused request reconnects (#29).
            if self.dev is not None and self.dev.wireless and e.receiver:
                self._drop()
            error = ConnectionError(str(e)) if e.unreachable else e
        except Exception as e:  # bad values
            error = e
        self.finished.emit(callback, result, error)

    def _drop(self):
        if self.dev is not None:
            self.dev.close()
        self.dev = None


class Bridge(QObject):
    """Runs callables against the G502 on one worker thread, in order."""

    _submit = Signal(object, object)

    def __init__(self):
        super().__init__()
        self.pending = 0
        self._thread = QThread()
        self._worker = _Worker()
        self._worker.moveToThread(self._thread)
        self._submit.connect(self._worker.run)
        self._worker.finished.connect(self._finished)
        self._thread.start()

    def call(self, fn, done=None):
        """fn(dev) runs on the worker; done(result, error) runs on the UI thread."""
        self.pending += 1
        self._submit.emit(fn, done)

    @Slot(object, object, object)
    def _finished(self, callback, result, error):
        self.pending -= 1
        if callback:
            callback(result, error)

    def wait_idle(self, timeout=5.0):
        deadline = time.monotonic() + timeout
        while self.pending and time.monotonic() < deadline:
            QCoreApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 50)

    def stop(self):
        self._thread.quit()
        self._thread.wait(2000)


class MouseState(QObject):
    """What the UI edits: the onboard profiles (5 on most G502s), plus live device state."""

    connectedChanged = Signal(bool)
    loaded = Signal()
    profileEdited = Signal(int)  # slot
    activeChanged = Signal()
    batteryChanged = Signal()
    status = Signal(str, str)  # kind (busy, ok, error, info), text
    ledsSynced = Signal()  # an animated effect on the mouse restarted: led_epoch says when
    lightsReset = Signal()  # the mouse just showed its saved lighting again (a profile (re)loaded)

    def __init__(self):
        super().__init__()
        self.bridge = Bridge()
        self.connected = False
        self.no_permission = False
        self.name = ""
        self.model, self.device_id = "G502 HERO", "046d:c08b"  # until a mouse is read
        self.positions = HERO_POSITIONS  # where each button slot is (device.Model.positions)
        self.photo = "hero"  # which picture of the mouse (gui/photo.py PHOTOS)
        self.wireless = False
        self.connection = "cable"  # "receiver", "powerplay" or "wireless" (device.G502.connection)
        self.battery = None  # (percent, charging) on a mouse with a battery
        self.asleep = None  # the model of a wireless mouse that's asleep or out of range
        self.asleep_since = None
        self.firmware = []
        self.info = None
        self.zones = []
        self.dpi_range = (100, 25600, 50)
        self.dpi_ranges = [(100, 25600, 50)]
        self.intervals = [1, 2, 4, 8]
        self.directory = None
        self.profiles = []  # slot n is profiles[n - 1]
        self.empty = set()  # slots whose sector holds no valid profile (erased, or a bad CRC)
        self.factory = []
        self.pages = {}  # sector -> bytes, for sectors that aren't profiles (onboard macros)
        self.active_slot = None
        self.dpi_index = None
        self._dirty = {}  # slot -> needs a firmware reload to apply
        self._dpi_target = None  # DPI index to land on after the next reload
        self._backed_up = False
        self._loading = False
        self._led_pending = {}
        # zone -> time.monotonic() when the mouse's effect on it last started, so the picture's
        # color cycle and breathing run in step with the real lights
        self.led_epoch = {}
        self.live_leds = False  # a live effect drives the lights: leave them alone
        self._dpi_pending = None  # the DPI the slider is on, until it's sent
        self._dpi_sending = False
        self._dpi_live = True  # False once the mouse refuses live DPI on this connection

        self._save_timer = QTimer(self, singleShot=True, interval=SAVE_DELAY_MS)
        self._save_timer.timeout.connect(self.flush)
        self.poll_ms = POLL_MS
        self._poll_timer = QTimer(self, interval=POLL_MS)
        self._poll_timer.timeout.connect(self._poll)
        self._led_timer = QTimer(self, singleShot=True, interval=40)
        self._led_timer.timeout.connect(self._send_led_preview)
        self._dpi_timer = QTimer(self, singleShot=True, interval=40)
        self._dpi_timer.timeout.connect(self._send_dpi_preview)
        self._battery_timer = QTimer(self, interval=BATTERY_MS)
        self._battery_timer.timeout.connect(self._read_battery)

    # ------------------------------------------------------------ loading

    def start(self):
        self.load()
        self._poll_timer.start()

    def load(self):
        if self._loading:
            return
        self._loading = True

        def job(dev):
            if dev.get_mode() != MODE_ONBOARD:
                dev.set_mode(MODE_ONBOARD)
            # A mouse G HUB never set up runs its factory profiles, which can't be written (#12)
            copied = dev.user_directory() is None
            if copied:
                backup.save(backup.dump(dev))
                dev.init_user_profiles()
            directory = dev.read_directory()
            rom = onboard.Directory.decode(dev.read_sector(ROM))
            dpi_ranges = dev.dpi_ranges()
            return {
                "name": dev.name(), "model": dev.model, "device_id": dev.device_id,
                "positions": dev.info.positions, "photo": dev.info.photo, "wireless": dev.wireless,
                "connection": dev.connection,
                "battery": dev.battery(),
                "firmware": dev.firmware(), "info": dev.onboard_info(),
                "zones": dev.led_zones(), "dpi_range": dpi_range_summary(dpi_ranges),
                "dpi_ranges": dpi_ranges,
                "intervals": dev.report_intervals(), "directory": directory,
                "profiles": [dev.read_profile(e.sector) for e in directory.entries],
                "factory": [dev.read_profile(e.sector) for e in rom.entries],
                # Sectors that aren't profiles hold onboard macros (or nothing)
                "pages": {n: dev.read_sector(n) for n in range(1, dev.onboard_info().sector_count)
                          if n not in {e.sector for e in directory.entries}},
                "active": dev.get_current_profile(), "dpi_index": dev.get_current_dpi_index(),
                "copied": copied,
            }

        if not self.connected:
            self.status.emit("busy", self.tr("Looking for the mouse…"))
        self.bridge.call(job, self._loaded)

    def _loaded(self, data, error):
        self._loading = False
        self.no_permission = isinstance(error, NoPermission)
        if self.no_permission:
            self._set_connected(False)
            self.status.emit("error", self.tr("The mouse is plugged in, but this user isn't allowed to open it yet."))
            return
        if error:
            self._set_connected(False)
            if not isinstance(error, (OSError, DeviceNotFound)):
                self.status.emit("error", self.tr("Could not read the mouse: {error}").format(error=error))
            elif isinstance(error, DeviceAsleep):
                self._fell_asleep(error.model)
                self.status.emit("info", self._asleep_text(error.model))
            else:
                self.asleep = self.asleep_since = None  # its receiver is gone too: not just asleep
                self.status.emit("info", self.tr("No supported G502 found (is it plugged in?)")
                                 if isinstance(error, DeviceNotFound) else self.tr("Mouse disconnected"))
            return
        for key in ("name", "model", "device_id", "firmware", "info", "zones", "dpi_range", "dpi_ranges",
                    "intervals", "directory", "profiles", "factory", "dpi_index", "pages", "positions",
                    "photo", "wireless", "connection", "battery"):
            setattr(self, key, data[key])
        self.active_slot = self.slot_of(data["active"])
        self.empty = {n for n, p in enumerate(self.profiles, 1) if not onboard.crc_ok(p.raw)}
        self.set_poll_ms(POLL_MS)
        self._dirty.clear()
        self._backed_up |= data["copied"]  # the copy was backed up first
        self._dpi_live = True
        self.asleep = self.asleep_since = None
        self._set_connected(True)
        self.batteryChanged.emit()
        self.loaded.emit()
        self._lights_reset()
        self.status.emit("ok", self.tr("Copied the factory profiles to the mouse's memory, so they can be edited")
                         if data["copied"] else self.tr("Ready"))

    def _fell_asleep(self, model):
        if self.asleep is None:
            self.asleep, self.asleep_since = model, time.time()

    def _asleep_text(self, model):
        return self.tr("The {model} is asleep or out of range. Move it to wake it up.").format(model=model)

    def _set_connected(self, connected):
        if connected != self.connected:
            self.connected = connected
            self._poll_timer.setInterval(self.poll_ms if connected else RECONNECT_MS)
            if connected and self.battery is not None:
                self._battery_timer.start()
            else:
                self._battery_timer.stop()
            self.connectedChanged.emit(connected)

    def _read_battery(self):
        if self.connected and not self.bridge.pending:
            self.bridge.call(lambda dev: dev.battery(), self._battery_read)

    def _battery_read(self, battery, error):
        if not error and battery != self.battery:
            self.battery = battery
            self.batteryChanged.emit()

    def set_poll_ms(self, ms):
        """How often to read the active profile and DPI level (faster for DPI-linked effects)."""
        self.poll_ms = max(ms, WIRELESS_POLL_MS) if self.wireless else ms
        if self.connected:
            self._poll_timer.setInterval(self.poll_ms)

    def slot_of(self, sector):
        for n, entry in enumerate(self.directory.entries, 1):
            if entry.sector == sector:
                return n
        return None

    def sector_of(self, slot):
        return self.directory.entries[slot - 1].sector

    def _poll(self):
        if not self.connected:
            self.load()
            return
        if self.bridge.pending:
            return
        self.bridge.call(lambda dev: (dev.get_current_profile(), dev.get_current_dpi_index()),
                         self._polled)

    def _polled(self, result, error):
        if error:
            if self.wireless:
                self._fell_asleep(self.model)
            self._set_connected(False)
            self.status.emit("info", self._asleep_text(self.model) if self.wireless
                             else self.tr("Mouse disconnected"))
            return
        slot, dpi_index = self.slot_of(result[0]), result[1]
        if (slot, dpi_index) != (self.active_slot, self.dpi_index):
            switched = slot != self.active_slot
            self.active_slot, self.dpi_index = slot, dpi_index
            self.activeChanged.emit()
            if switched:  # G9 on the mouse: its new profile's lights started at some point we missed
                self._lights_reset()

    # ------------------------------------------------------------ editing

    def profile(self, slot=None):
        slot = slot or self.active_slot
        return self.profiles[slot - 1] if slot else None

    def edit(self, mutate, slot=None, reload=True, dpi_index=None):
        """Change a profile in memory and save it to the mouse shortly after.

        `dpi_index`: the DPI level the active profile should be on once reloaded,
        for edits that move levels around.
        """
        slot = slot or self.active_slot
        self.fill_empty(slot)  # an edit to an empty slot starts from its factory profile
        mutate(self.profiles[slot - 1])
        if dpi_index is not None and slot == self.active_slot:
            self.dpi_index = self._dpi_target = dpi_index
        self._dirty[slot] = self._dirty.get(slot, False) or reload
        self.profileEdited.emit(slot)
        self.status.emit("busy", self.tr("Unsaved changes…"))
        self._save_timer.start()

    def flush(self):
        self._save_timer.stop()
        if not self._dirty or not self.connected:
            return
        jobs = []
        for slot, reload in sorted(self._dirty.items()):
            data = self.profiles[slot - 1].encode()
            self.profiles[slot - 1].raw = data
            jobs.append((self.sector_of(slot), data, reload))
        self._dirty.clear()
        need_backup = not self._backed_up
        dpi_target, self._dpi_target = self._dpi_target, None

        def job(dev):
            if need_backup:
                backup.save(backup.dump(dev))
            for sector, data, _ in jobs:
                dev.write_sector(sector, data)
            current = dev.get_current_profile()
            if any(sector == current and reload for sector, _, reload in jobs):
                dev.reload_current_profile(dpi_target)
            return len(jobs)

        def done(count, error):
            if error:
                self.status.emit("error", self.tr("Saving failed: {error}").format(error=error))
                return
            self._backed_up = True
            self.status.emit("ok", self.tr("Saved to mouse"))
            if any(reload for _, _, reload in jobs):
                self._lights_reset()  # reloading the profile restarted its lights

        self.status.emit("busy", self.tr("Saving to mouse…"))
        self.bridge.call(job, done)

    def fill_empty(self, slot):
        """Put the factory profile into an empty slot before it's used, so the mouse never runs garbage."""
        if slot in self.empty and self.factory:
            self.reset_slot(slot)

    def activate(self, slot):
        if not 1 <= slot <= len(self.directory.entries):
            return  # a rule made for a mouse with more slots
        self.fill_empty(slot)
        self.flush()
        if not self.directory.entries[slot - 1].enabled:
            self.set_slot_enabled(slot, True)  # the mouse won't switch to a disabled slot
        sector = self.sector_of(slot)

        def done(_, error):
            if error:
                self.status.emit("error", self.tr("Could not switch profile: {error}").format(error=error))
                return
            self.active_slot, self.dpi_index = slot, self.profile(slot).default_dpi_index
            self.activeChanged.emit()
            self._lights_reset()

        self.bridge.call(lambda dev: dev.set_current_profile(sector), done)

    def set_slot_enabled(self, slot, enabled):
        if enabled:
            self.fill_empty(slot)
        entries = self.directory.entries
        if not enabled and not any(e.enabled for e in entries[:slot - 1] + entries[slot:]):
            self.status.emit("error", self.tr("At least one profile has to stay included"))
            self.profileEdited.emit(slot)  # puts the checkbox back
            return
        entries[slot - 1].enabled = enabled
        data = self.directory.encode(self.info.sector_size)
        self.directory.raw = data
        sectors = {e.sector for e in entries if e.enabled}

        def job(dev):
            current = dev.get_current_profile()
            dev.write_sector(0, data)
            # Directory writes can shift it. Disabling the active slot moves the mouse on to
            # the next enabled one, and the next poll shows that.
            if current in sectors:
                dev.set_current_profile(current)

        self.bridge.call(job, lambda _, e: self.status.emit(
            "error" if e else "ok", f"Saving failed: {e}" if e else "Saved to mouse"))

    def _layout_8071(self):
        return bool(self.info and getattr(self.info, "profile_format", None) == 5)

    def reset_slot(self, slot):
        """Replace a slot with its factory profile."""
        factory = self.factory[(slot - 1) % len(self.factory)]
        self.profiles[slot - 1] = onboard.Profile.decode(onboard.seal(factory.raw),
                                                         layout_8071=self._layout_8071())
        self.empty.discard(slot)
        self.edit(lambda p: None, slot)

    # ------------------------------------------------------------ onboard macros

    def macro_references(self, sector):
        """(slot, layer, button) of every binding that plays the macro stored in `sector`."""
        out = []
        for slot, profile in enumerate(self.profiles, 1):
            for layer, bindings in enumerate((profile.buttons, profile.gshift)):
                out += [(slot, layer, i) for i, b in enumerate(bindings)
                        if isinstance(b, onboard.Macro) and b.page == sector]
        return out

    def macro_sector(self, macro_id):
        """Where a macro stored in the mouse lives, reusing its sector or taking a blank one."""
        owned = settings.load().get("macro_pages", {})
        if macro_id in owned and int(owned[macro_id]) in self.pages:
            return int(owned[macro_id])
        mine = {int(v) for v in owned.values()}
        for n, data in sorted(self.pages.items()):
            if n not in mine and data == b"\xff" * len(data) and not self.macro_references(n):
                return n
        raise IOError("the mouse's memory has no room for another macro; delete one first")

    def store_macro(self, macro_id, data, done=None):
        """Write macro bytes (format 1, ending with END) into the mouse; done(sector, error)."""
        try:
            sector = self.macro_sector(macro_id)
        except IOError as e:
            if done:
                done(None, e)
            return
        size = self.info.sector_size
        if len(data) > size - 2:
            if done:
                done(None, ValueError("macro too long for one sector"))
            return
        page = onboard.seal(data + b"\xff" * (size - 2 - len(data)) + b"\0\0")
        need_backup = not self._backed_up

        def job(dev):
            if need_backup:
                backup.save(backup.dump(dev))
            dev.write_sector(sector, page)
            return sector

        def finished(result, error):
            if not error:
                self._backed_up = True
                self.pages[sector] = page
                owned = settings.load().get("macro_pages", {})
                owned[macro_id] = sector
                settings.update(macro_pages=owned)
            if done:
                done(result, error)
        self.bridge.call(job, finished)

    def free_macro_pages(self, keep=()):
        """Erase sectors holding our macros that no binding plays any more (except ids in `keep`)."""
        owned = settings.load().get("macro_pages", {})
        unused = {mid: int(n) for mid, n in owned.items()
                  if mid not in keep and not self.macro_references(int(n))}
        if not unused:
            return
        size = self.info.sector_size

        def job(dev):
            for sector in unused.values():
                dev.write_sector(sector, b"\xff" * size, allow_bad_crc=True)

        def finished(_, error):
            if error:
                self.status.emit("error", self.tr("Couldn't free macro memory: {error}").format(error=error))
                return
            left = settings.load().get("macro_pages", {})
            for mid, sector in unused.items():
                left.pop(mid, None)
                self.pages[sector] = b"\xff" * size
            settings.update(macro_pages=left)
        self.bridge.call(job, finished)

    def replace_slot(self, slot, profile):
        """Put an imported profile into a slot."""
        self.profiles[slot - 1] = onboard.Profile.decode(profile.encode(),
                                                         layout_8071=self._layout_8071())
        self.empty.discard(slot)
        self.edit(lambda p: None, slot)

    def copy_slot(self, source, target):
        copy = onboard.Profile.decode(self.profiles[source - 1].encode(),
                                      layout_8071=self._layout_8071())
        self.profiles[target - 1] = copy
        self.empty.discard(target)
        self.edit(lambda p: None, target)

    # ------------------------------------------------------------ live previews

    def preview_led(self, zone, effect):
        """Show lighting on the mouse right away, throttled, without saving.

        0x8071 writes need a software claim that puts the mouse in host mode. A preview
        of *saved* lighting would have to hold that claim until the profile is reloaded,
        which breaks profile switching. For those zones the edit is saved with a reload
        instead (see LightingPage._apply), which applies the change without a claim.
        """
        z = self.zones[zone] if zone < len(self.zones) else None
        if getattr(z, "feature", None) == RGB_EFFECTS:
            return
        self._led_pending[zone] = effect
        if not self._led_timer.isActive():
            self._led_timer.start()

    def _send_led_preview(self):
        pending, self._led_pending = self._led_pending, {}

        def job(dev):
            if self.live_leds:
                return False  # a rule or a live effect took the lights meanwhile: leave them to it
            for zone, effect in pending.items():
                dev.set_led(zone, effect, persistence=0)
            return True

        def done(sent, error):
            if not error and sent:
                now = time.monotonic()
                self.led_epoch.update({zone: now for zone in pending})
                self.ledsSynced.emit()

        if self.connected:
            self.bridge.call(job, done)

    def _lights_reset(self):
        """The mouse is showing its saved lighting again: a live effect or a rule takes it back right
        away, otherwise the picture gets in step with it."""
        self.lightsReset.emit()
        self.sync_leds()

    def sync_leds(self, older_than=None):
        """Start the active profile's color cycle or breathing over (in RAM: nothing is saved) and
        note when, so the picture can run in step with the mouse. older_than: only if the last
        start is at least that many seconds ago (clocks drift a little)."""
        profile = self.profile()
        if not (self.connected and profile is not None and self.zones) or self.live_leds:
            return
        animated = {z: e for z, e in enumerate(profile.leds[:len(self.zones)]) if e is not None
                    and e.effect in (0x03, 0x0A)}
        if older_than is not None:
            now = time.monotonic()
            animated = {z: e for z, e in animated.items() if now - self.led_epoch.get(z, 0) >= older_than}
        for zone, effect in animated.items():
            if zone not in self._led_pending:  # a color being picked right now wins
                self.preview_led(zone, effect)

    def release_lighting(self):
        """Give 0x8071 LEDs back to the firmware, which restores the saved profile lighting."""
        if self.connected:
            self.bridge.call(lambda dev: dev.set_led_software_control(False))

    def preview_dpi(self, dpi):
        """Set the mouse to `dpi` right away, without saving, while a DPI level is dragged.

        Throttled, with one request on its way at a time, so a drag never queues up behind a
        save. Some firmware refuses this in onboard mode (the G502 X LIGHTSPEED's 0x2202 says
        "not allowed", #29): then it isn't asked again, and the DPI applies once it's saved.
        """
        if not (self.connected and self._dpi_live):
            return
        self._dpi_pending = dpi
        if not self._dpi_sending and not self._dpi_timer.isActive():
            self._dpi_timer.start()

    def _send_dpi_preview(self):
        dpi, self._dpi_pending = self._dpi_pending, None
        if dpi is None or not self.connected:
            return
        self._dpi_sending = True
        self.bridge.call(lambda dev: dev.set_dpi(dpi), self._dpi_previewed)

    def _dpi_previewed(self, _, error):
        self._dpi_sending = False
        if isinstance(error, HidppError) and error.means(ERR_NOT_ALLOWED):
            self._dpi_live, self._dpi_pending = False, None
        elif self._dpi_pending is not None:
            self._dpi_timer.start()

    # ------------------------------------------------------------ backups

    def backup_now(self, done):
        self.bridge.call(lambda dev: str(backup.save(backup.dump(dev))), done)

    def restore(self, path, done):
        def job(dev):
            backup.save(backup.dump(dev))
            return backup.restore(dev, backup.load(path), log=lambda _: None)

        def finished(result, error):
            done(result, error)
            if not error:
                self.load()

        self.flush()
        self.bridge.call(job, finished)

    def shutdown(self):
        self._poll_timer.stop()
        self.flush()
        self.bridge.wait_idle()
        self.bridge.stop()
