"""Device access off the UI thread, and the editable state of the mouse."""

import time
from dataclasses import replace

from PySide6.QtCore import QCoreApplication, QEventLoop, QObject, QThread, QTimer, Signal, Slot

from .. import backup, computer, hostmode, onboard, settings
from ..device import (HERO_POSITIONS, MODE_HOST, MODE_ONBOARD, ROM, DeviceAsleep, DeviceNotFound, G502,
                      NoPermission, dpi_range_summary, is_rgb, led_block, saved_leds, snap_dpi)
from ..hidpp import ERR_NOT_ALLOWED, HidppError

SAVE_DELAY_MS = 700
POLL_MS = 250
WIRELESS_POLL_MS = 1000  # each poll is two requests over the radio
RECONNECT_MS = 2000
BATTERY_MS = 60_000
# Another program may put the mouse back on its own profiles. The app takes it back, but gives up
# after this many times in this long rather than fight over it.
TAKE_BACK_TIMES, TAKE_BACK_S = 3, 30.0


class _Worker(QObject):
    finished = Signal(object, object, object)  # callback, result, error
    dropped = Signal(object)  # the error that ended the connection

    def __init__(self):
        super().__init__()
        self.dev = None
        self.before_drop = lambda: None  # called on this thread

    @Slot(object, object)
    def run(self, fn, callback):
        result = error = None
        try:
            if self.dev is None:
                self.dev = G502()
            result = fn(self.dev)
        except (OSError, DeviceNotFound) as e:
            # Unplugged, or never there: reopen on the next call
            self._drop(e)
            error = e
        except HidppError as e:
            # Through a receiver, look for the mouse again next time: it may be on its cable now,
            # and the receiver says it doesn't know it (#21). An error from the mouse itself
            # means it's there: keep it open, or every refused request reconnects (#29).
            if self.dev is not None and self.dev.wireless and e.receiver:
                self._drop(e)
            error = ConnectionError(str(e)) if e.unreachable else e
        except Exception as e:  # bad values
            error = e
        self.finished.emit(callback, result, error)

    def _drop(self, error):
        if self.dev is not None:
            self.before_drop()
            self.dev.close()
            self.dropped.emit(error)
        self.dev = None


class Bridge(QObject):
    """Runs callables against the G502 on one worker thread, in order.

    When a request fails in a way that ends the connection, before_drop() is called on that thread,
    and `dropped` emitted for the window's. The next call opens the mouse again."""

    _submit = Signal(object, object)
    dropped = Signal(object)

    def __init__(self, before_drop=lambda: None):
        super().__init__()
        self.pending = 0
        self._thread = QThread()
        self._worker = _Worker()
        self._worker.before_drop = before_drop
        self._worker.dropped.connect(self.dropped)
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
    """What the UI edits: the onboard profiles (5 on most G502s), the ones kept on the computer, plus
    live device state.

    A profile's key says which it is: a slot number, or a computer profile's id. `active_key` is the
    one in use. While that's a computer profile, the mouse is in host mode and `active_slot` is None."""

    connectedChanged = Signal(bool)
    loaded = Signal()
    profileEdited = Signal(object)  # its key
    computerChanged = Signal()  # a computer profile was added or deleted
    activeChanged = Signal()
    batteryChanged = Signal()
    status = Signal(str, str)  # kind (busy, ok, error, info), text
    ledsSynced = Signal()  # an animated effect on the mouse restarted: led_epoch says when
    lightsReset = Signal()  # the mouse just showed its saved lighting again (a profile (re)loaded)

    def __init__(self):
        super().__init__()
        self.bridge = Bridge(before_drop=lambda: setattr(self, "playing", None))
        self.bridge.dropped.connect(self._dropped)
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
        self.host_buttons = 0  # how many buttons host mode can hand to the app; 0: no computer profiles
        self.computer = computer.Store()
        self.computer_id = None  # the computer profile in use
        self.sniping = False  # the DPI shift button of a computer profile is held
        # Set by MacroEngine: gets it ready to play buttons, or says why it can't; and the app macro or
        # toggle on a button (key, layer, button), as a computer.action()
        self.ready_to_play = lambda: None
        self.app_action = lambda key, layer, button: None
        self.held = lambda: 0  # and the buttons down right now, as a mask
        # (computer.Plan, button mapping) while the mouse leaves buttons to the app, else None: what they do,
        # and the mapping the mouse really has. A switch changes the plan at once, but the mapping only when
        # no button is held that this would end. Set on the device thread, and read on the Button Spy's.
        self.playing = None
        self._heading = None  # the key activate() was last asked for, until the mouse is on it
        self._switch = 0  # counts the switches asked for: only the last one's answer matters
        self._host = None  # the hostmode.HostSetup the mouse has, once the jobs on their way are done
        self._plan = None  # what its buttons do (computer.Plan)
        self._taken_back = []  # when the mouse had to be put back in host mode
        self._resumed = False  # whether the computer profile of last time has been looked at
        self._closing = False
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
        self._host = None  # the job below puts the mouse on its own profile

        def job(dev):
            self.playing = None
            hostmode.leave(dev)  # after a crash, or another program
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
                "host_buttons": dev.spy_button_count() if dev.has_button_spy else 0,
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
                    "photo", "wireless", "connection", "battery", "host_buttons"):
            setattr(self, key, data[key])
        self.active_slot = self.slot_of(data["active"])
        resume, self.computer_id = self.active_key_wanted(), None  # the mouse is on its own profile now
        self._heading = None
        self.empty = {n for n, p in enumerate(self.profiles, 1) if not onboard.crc_ok(p.raw)}
        self.set_poll_ms(POLL_MS)
        self._dirty = {k: v for k, v in self._dirty.items() if isinstance(k, str)}  # those are still to be saved
        self._backed_up |= data["copied"]  # the copy was backed up first
        self._dpi_live = True
        self.asleep = self.asleep_since = None
        self._set_connected(True)
        self.batteryChanged.emit()
        self.loaded.emit()
        self._lights_reset()
        self.status.emit("ok", self.tr("Copied the factory profiles to the mouse's memory, so they can be edited")
                         if data["copied"] else self.tr("Ready"))
        if resume is not None and self.computer_profile(resume) is not None:
            self.activate(resume, remember=False)

    def active_key_wanted(self):
        """The computer profile to go back to after a (re)connection, or None: the one that was on,
        or on the app's first connection the one it was closed with."""
        first, self._resumed = not self._resumed, True
        key = self._heading or self.computer_id
        if first and key is None:
            key = settings.load().get("computer_profile")
        return key if isinstance(key, str) else None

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
        if self._host is not None:
            self.bridge.call(lambda dev: (dev.get_mode(), tuple(dev.spy_mapping())), self._polled_host)
            return
        self.bridge.call(lambda dev: (dev.get_current_profile(), dev.get_current_dpi_index()),
                         self._polled)

    def _polled_host(self, result, error):
        """A computer profile is on: see that the mouse still is as the app set it."""
        if error:
            self._polled(None, error)
            return
        host, playing = self._host, self.playing
        if host is None or self.bridge.pending:
            return
        # Only the buttons the profiles have: a model may have more
        if playing is not None and (result[0], result[1][:len(playing[1])]) == (MODE_HOST, playing[1]):
            if playing[0].wanted(self.held()) != playing[1]:
                self.hand_over(playing[0])  # what it waited for ended unseen: the Button Spy started over
            return
        if self.held():
            # Setting it up again would end what that button does: at the next look. But if the mouse started
            # over by itself, it reports no button any more, and the end of this one would never be seen
            self.bridge.call(lambda dev: dev.spy_start())
            return
        if self._too_often():
            self.leave_computer(self.tr("Another program keeps taking the mouse back, so the profile was turned off. "
                                        "Close Piper, Solaar or anything else that sets up the mouse."))
            return
        self._set_up_host(replace(host, leds=self._host_leds()), self._plan)

    def _too_often(self):
        """Whether the mouse had to be set up again too many times lately; counts this one."""
        now = time.monotonic()
        self._taken_back = [t for t in self._taken_back if now - t < TAKE_BACK_S] + [now]
        if len(self._taken_back) <= TAKE_BACK_TIMES:
            return False
        self._taken_back = []
        return True

    def lost(self, error):
        """The connection ended during a request: read the mouse again when it's back."""
        if self.connected:
            self._polled(None, error)

    def _dropped(self, error):
        """Whatever request it was. With a computer profile on, the mouse may be back on its own profile
        by now, or be another node (it was put on its cable): start over, or its buttons stay dead."""
        if self._host is None or not self.connected:
            return
        self.lost(error)

        def job(dev):
            self.playing = None
            hostmode.leave(dev)
        self.bridge.call(job)  # what was already on its way may take it over again, with nobody watching the buttons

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

    @property
    def active_key(self):
        """The profile in use: its slot, or a computer profile's id."""
        return self.computer_id or self.active_slot

    @property
    def heading_key(self):
        """The profile in use, or the one the mouse is being switched to: what to compare a switch with."""
        return self._heading or self.active_key

    def computer_profile(self, key):
        """A computer profile made for this mouse, or None."""
        item = self.computer.get(key)
        if item is None or item.device != self.device_id or \
                (self.info is not None and len(item.profile.raw) != self.info.sector_size):
            return None
        return item

    def computer_profiles(self):
        """This mouse's computer profiles, by name."""
        return self.computer.for_mouse(self.device_id, self.info.sector_size if self.info else None)

    def profile(self, slot=None):
        """The profile with this key (a slot, or a computer profile's id); the active one without."""
        key = slot or self.active_key
        if isinstance(key, str):
            item = self.computer_profile(key)
            return item.profile if item else None
        return self.profiles[key - 1] if key else None

    def edit(self, mutate, slot=None, reload=True, dpi_index=None):
        """Change a profile in memory and save it to the mouse shortly after.

        `dpi_index`: the DPI level the active profile should be on once reloaded,
        for edits that move levels around.
        """
        slot = slot or self.active_key
        if isinstance(slot, str):
            self._edit_computer(slot, mutate, dpi_index)
            return
        self.fill_empty(slot)  # an edit to an empty slot starts from its factory profile
        mutate(self.profiles[slot - 1])
        if dpi_index is not None and slot == self.active_slot:
            self.dpi_index = self._dpi_target = dpi_index
        self._dirty[slot] = self._dirty.get(slot, False) or reload
        self.profileEdited.emit(slot)
        self.status.emit("busy", self.tr("Unsaved changes…"))
        self._save_timer.start()

    def _edit_computer(self, key, mutate, dpi_index):
        if self.computer_profile(key) is None:
            return  # deleted, or made for another mouse
        mutate(self.profile(key))
        if key == self.computer_id:
            self.dpi_index = self._level(self.profile(), self.dpi_index if dpi_index is None else dpi_index)
        self._dirty[key] = True
        self.profileEdited.emit(key)
        self.status.emit("busy", self.tr("Unsaved changes…"))
        self._save_timer.start()

    def _save_computer(self):
        """Write the edited computer profiles to their files, and show the active one's on the mouse."""
        keys = [k for k in self._dirty if isinstance(k, str)]
        for key in keys:
            del self._dirty[key]
            if self.computer.get(key) is None:
                continue
            try:
                self.computer.save(key)
            except OSError as e:
                self.status.emit("error", self.tr("Saving failed: {error}").format(error=e))
            else:
                self.status.emit("ok", self.tr("Saved"))
        if self.heading_key == self.computer_id in keys and self._host is not None and self.connected:
            self._set_up_host(*self._host_setup(self.computer_id), before=self._host)

    def flush(self):
        self._save_timer.stop()
        self._save_computer()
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
        self.bridge.call(self._on_memory(job), done)

    def _on_memory(self, job):
        """A job that reads or writes the mouse's memory, which belongs to its own profiles: if a
        computer profile is on, the mouse leaves it for the job and comes back right after."""
        host = self._host
        if host is None:
            return job
        host, plan = replace(host, leds=self._host_leds()), self._plan

        def around(dev):
            self.playing = None  # its own profile's buttons work meanwhile
            hostmode.leave(dev)
            try:
                return job(dev)
            finally:
                self._enter(dev, host, plan)
        return around

    def _enter(self, dev, setup, plan, before=None):
        """On the device thread: put the mouse in host mode, or change how it's set there."""
        def mapped(mapping):
            self.playing = plan, mapping
        try:
            hostmode.enter(dev, setup, before, mapped, self.held)
        except BaseException:
            self.playing = None
            raise

    def fill_empty(self, slot):
        """Put the factory profile into an empty slot before it's used, so the mouse never runs garbage."""
        if slot in self.empty and self.factory:
            self.reset_slot(slot)

    def activate(self, slot, remember=True):
        """Switch to a profile: a slot, or a computer profile's id. remember: a choice of the user's
        (rather than a rule's), so a computer profile comes back the next time the app starts."""
        if isinstance(slot, str):
            self._activate_computer(slot, remember)
            return
        if not 1 <= slot <= len(self.directory.entries):
            return  # a rule made for a mouse with more slots
        self.fill_empty(slot)
        self.flush()
        if not self.directory.entries[slot - 1].enabled:
            self.set_slot_enabled(slot, True)  # the mouse won't switch to a disabled slot
        sector = self.sector_of(slot)
        switch = self._new_switch(slot)
        if remember:
            self._remember_computer(None)
        host, self._host = self._host, None

        def job(dev):
            self.playing = None
            if host is not None:
                hostmode.leave(dev)
            dev.set_current_profile(sector)
            return dev.get_current_dpi_index() if host is not None else None

        def done(dpi_index, error):
            if error:
                if switch == self._switch:
                    self._heading = None
                    self.sync_leds()
                self.status.emit("error", self.tr("Could not switch profile: {error}").format(error=error))
                if host is not None:
                    self._start_over()
                return
            if switch != self._switch:
                return  # switched again meanwhile: what came after decides
            self._heading = None
            self.computer_id, self.active_slot, self.sniping = None, slot, False
            self.dpi_index = self.profile(slot).default_dpi_index if dpi_index is None else dpi_index
            self.activeChanged.emit()
            self._lights_reset(show=host is not None)

        self.bridge.call(job, done)

    def _new_switch(self, key):
        """The mouse is being switched to this profile, or None for back to its own."""
        self._heading = key
        self._switch += 1
        self._led_pending.clear()  # those lights were for the profile being left
        return self._switch

    # ------------------------------------------------------------ computer profiles

    def _activate_computer(self, key, remember):
        item = self.computer_profile(key)
        if item is None or not self.connected or self._closing:
            return
        self.flush()
        heading, self._heading = self._heading, key  # so that the Button Spy starts
        problem = self.ready_to_play() if self.host_buttons else self.tr("this mouse can't do that")
        if problem:  # its buttons would do nothing at all
            self._heading = heading
            self.status.emit("error", self.tr("Can't turn on “{name}”: {error}").format(
                name=self.name_of(key), error=problem))
            return
        if remember:
            self._remember_computer(key)
        self.sniping = False
        index, before, switch = self._level(item.profile), self._host, self._new_switch(key)

        def done():
            if switch != self._switch:
                return  # switched again meanwhile, or turned off: what came after decides
            self._heading = None
            self.computer_id, self.active_slot, self.dpi_index = key, None, self._level(item.profile, index)
            self.activeChanged.emit()
            self.lightsReset.emit()
            self._lights_started()
            now = self._host_setup(key)
            if self.connected and self._host and now != (self._host, self._plan):  # edited while the mouse was switching
                self._set_up_host(*now, before=self._host)
        self._set_up_host(*self._host_setup(key, index), before=before, done=done)

    @staticmethod
    def _level(profile, index=None):
        """The DPI level to be on: this one if the profile has it, else its default, else its first."""
        levels = [i for i, _ in profile.dpi_levels()] or [0]
        return next((i for i in (index, profile.default_dpi_index) if i in levels), levels[0])

    def _host_setup(self, key, dpi_index=None):
        """(HostSetup, Plan) of a computer profile."""
        profile = self.profile(key)
        rate = profile.report_interval_ms
        plan = computer.make_plan(key, profile, self.button_count,
                                  lambda layer, button: self.app_action(key, layer, button))
        index = self.dpi_index if dpi_index is None else dpi_index
        return hostmode.HostSetup(
            mapping=plan.base, dpi=self._host_dpi(profile, index), level=self._level_number(profile, index),
            interval_ms=rate if rate in self.intervals else None, leds=self._host_leds(profile)), plan

    @staticmethod
    def _level_number(profile, index):
        """The level's place among the profile's levels, from 1, as the mouse's DPI lights count them."""
        levels = [i for i, _ in profile.dpi_levels()]
        return levels.index(index) + 1 if index in levels else None

    def _host_dpi(self, profile, index):
        dpi = profile.dpi[index]
        return snap_dpi(dpi, self.dpi_ranges) if dpi not in (0, 0xFFFF) else None

    def _host_leds(self, profile=None):
        """The lights host mode should show: the profile's, or none of them while something live has them."""
        profile = profile or self.profile(self.heading_key)
        if self.live_leds or profile is None:
            return ()
        return tuple((z, e) for z, e in saved_leds(profile, self.zones).items() if e is not None)

    @property
    def button_count(self):
        """How many of the mouse's buttons a computer profile decides about."""
        return min(self.info.button_count, self.host_buttons)

    def _set_up_host(self, setup, plan, before=None, done=None):
        """Put the mouse in host mode as `setup` says. `before`: how it's set up now, if it's in it."""
        self._host, self._plan = setup, plan

        def job(dev):
            has = self.playing  # the mapping may be the one for G-Shift, or from before the last switch
            if has:
                # From here on nothing of the last profile is played, whatever the mouse still sends. Done
                # before enter() looks at the held buttons: any release after that asks for the mapping
                self.playing = plan, has[1]
            self._enter(dev, setup, plan, before and replace(before, mapping=has and has[1]))

        def finished(_, error):
            if isinstance(error, (OSError, DeviceNotFound)) and not self._too_often():
                self.lost(error)  # unplugged or asleep: this profile comes back with the mouse
                return
            if error:
                self.leave_computer(self.tr("Could not switch profile: {error}").format(error=error))
                return
            if done:
                done()
        self.bridge.call(job, finished)

    def _start_over(self):
        """The mouse isn't as it should be: read it again, which puts it on its own profile first."""
        self.computer_id = self._host = None
        self._new_switch(None)
        self._set_connected(False)
        self.load()

    def leave_computer(self, why=None):
        """Turn the computer profile off, back to the profile the mouse was on. why: an error to show."""
        if self._host is None:
            return
        self._remember_computer(None)
        self._host = None
        self._new_switch(None)

        def job(dev):
            self.playing = None
            hostmode.leave(dev)
            return dev.get_current_profile(), dev.get_current_dpi_index()

        def done(result, error):
            if error:
                self._start_over()
                return
            self.computer_id, self.sniping = None, False
            self.active_slot, self.dpi_index = self.slot_of(result[0]), result[1]
            self.activeChanged.emit()
            self._lights_reset(show=True)
            if why:
                self.status.emit("error", why)
        self.bridge.call(job, done)

    def _remember_computer(self, key):
        try:
            if settings.load().get("computer_profile") != key:
                settings.update(computer_profile=key)
        except OSError as e:  # a full disk: the switch itself still works
            self.status.emit("error", self.tr("Saving failed: {error}").format(error=e))

    def hand_over(self, plan):
        """Give the mouse the button mapping it should have by now: G-Shift went down on a computer profile
        that gives left or right click another action, or came up, or a button held during a switch was let
        go. It goes by the buttons down right then, which may not be the ones from when this was asked. Never
        while one is down that the change would end; the Button Spy asks again when it's over."""
        def job(dev):
            while True:
                playing, mask = self.playing, self.held()
                if playing is None or playing[0] is not plan:
                    return
                has, wanted = playing[1], plan.wanted(mask)
                if has == wanted or mask & hostmode.busy_buttons(has, wanted):
                    return
                before = dev.set_button_mapping(wanted)
                # One that changes hands went down just before: whoever has it keeps it. A click that stays the
                # mouse's gains nothing from changing back: if the mouse lets go of it, it already has
                if before and any(before >> i & 1 and a != b for i, (a, b) in enumerate(zip(has, wanted))):
                    dev.set_button_mapping(has)
                    return
                self.playing = plan, wanted  # and look again: what changed until now went by the old one
        if self._host is not None:
            self.bridge.call(job)  # if it fails, the next poll notices

    def dpi_button(self, op, down=True):
        """A DPI button of a computer profile: in host mode the mouse leaves them to the app."""
        profile = self.profile()
        levels = [i for i, _ in profile.dpi_levels()] if profile else []
        if self._host is None or not levels or self.heading_key != self.computer_id:
            return
        at = levels.index(self.dpi_index) if self.dpi_index in levels else 0
        if op == "shift":
            if down == self.sniping:
                return
            if down:
                self._before_sniping = levels[at]
                target = profile.shift_dpi_index if profile.shift_dpi_index in levels else levels[at]
            else:
                target = self._before_sniping if self._before_sniping in levels else levels[0]
            self.sniping = down
        elif not down or self.sniping:
            return  # the sniper level holds until its button is let go
        elif op == "default":
            target = profile.default_dpi_index if profile.default_dpi_index in levels else levels[0]
        elif op == "cycle":
            target = levels[(at + 1) % len(levels)]
        else:
            target = levels[min(at + 1, len(levels) - 1) if op == "up" else max(at - 1, 0)]
        if target == self.dpi_index:
            return
        self.dpi_index = target
        dpi, level = self._host_dpi(profile, target), self._level_number(profile, target)
        self._host = replace(self._host, dpi=dpi, level=level)

        def job(dev):
            if self.playing:  # not if it's on its own profile
                dev.set_dpi(dpi)
                hostmode.show_level(dev, level)
        self.bridge.call(job)
        self.activeChanged.emit()

    def name_of(self, key):
        """What to call a profile: its name, or "Profile 2" for a slot without one."""
        profile = self.profile(key)
        if profile is not None and profile.label:
            return profile.label
        return self.tr("Unnamed profile") if isinstance(key, str) else self.tr("Profile {n}").format(n=key)

    def add_computer_profile(self, profile, name=None, key=None):
        """Keep a copy of `profile` on the computer; returns its key, or None if it can't be saved."""
        profile = onboard.Profile.decode(profile.encode())
        if is_rgb(self.zones):  # one shared from another G502 stores its lighting a little differently
            block = led_block(0, self.zones)
            profile.set_led(block, profile.leds[block], rgb=True)
        if name is not None:
            profile.name = name
        try:
            item = self.computer.add(profile, self.device_id, key)
        except OSError as e:
            self.status.emit("error", self.tr("Saving failed: {error}").format(error=e))
            return None
        self.computerChanged.emit()
        return item.id

    def remove_computer_profile(self, key):
        """Delete a computer profile. Returns it, for add_computer_profile to undo that."""
        if key == self.heading_key:
            self.leave_computer()
        self._dirty.pop(key, None)
        if settings.load().get("computer_profile") == key:
            self._remember_computer(None)
        try:
            item = self.computer.remove(key)
        except OSError as e:
            self.status.emit("error", self.tr("Couldn't delete it: {error}").format(error=e))
            return None
        self.computerChanged.emit()
        return item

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

        self.bridge.call(self._on_memory(job), lambda _, e: self.status.emit(
            "error" if e else "ok", f"Saving failed: {e}" if e else "Saved to mouse"))

    def reset_slot(self, slot):
        """Replace a slot with its factory profile."""
        factory = self.factory[(slot - 1) % len(self.factory)]
        self.profiles[slot - 1] = onboard.Profile.decode(onboard.seal(factory.raw))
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
        self.bridge.call(self._on_memory(job), finished)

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
        self.bridge.call(self._on_memory(job), finished)

    def replace_slot(self, slot, profile):
        """Put an imported profile into a slot."""
        profile = onboard.Profile.decode(profile.encode())
        if is_rgb(self.zones):  # one shared from another G502 stores its lighting a little differently
            block = led_block(0, self.zones)
            profile.set_led(block, profile.leds[block], rgb=True)
        self.profiles[slot - 1] = profile
        self.empty.discard(slot)
        self.edit(lambda p: None, slot)

    def copy_slot(self, source, target):
        copy = onboard.Profile.decode(self.profiles[source - 1].encode())
        self.profiles[target - 1] = copy
        self.empty.discard(target)
        self.edit(lambda p: None, target)

    # ------------------------------------------------------------ live previews

    def preview_led(self, zone, effect):
        """Show lighting on the mouse right away, throttled, without saving. Not on 0x8071 lights:
        showing anything there takes them from the firmware, so an edit shows once it's saved."""
        if is_rgb(self.zones) and self._host is None:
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

    def _lights_reset(self, show=False):
        """The mouse is showing its saved lighting again: a live effect or a rule takes it back right
        away, otherwise the picture gets in step with it. show: it may still be showing a computer
        profile's, so send the saved one."""
        self.lightsReset.emit()
        profile = self.profile()
        if show and profile is not None and not self.live_leds:
            for zone, effect in saved_leds(profile, self.zones).items():
                if effect is not None:
                    self.preview_led(zone, effect)
        self.sync_leds()

    def sync_leds(self, older_than=None):
        """Start the active profile's color cycle or breathing over (in RAM: nothing is saved) and
        note when, so the picture can run in step with the mouse. older_than: only if the last
        start is at least that many seconds ago (clocks drift a little)."""
        if self._heading is not None:
            return  # the profile being left: these would reach the mouse after the switch
        profile = self.profile()
        if not (self.connected and profile is not None and self.zones) or self.live_leds:
            return
        animated = {z: e for z, e in saved_leds(profile, self.zones).items() if e is not None
                    and e.effect in (0x03, 0x0A)}
        if is_rgb(self.zones):  # it can't be restarted by itself: it did when the profile loaded
            if older_than is None:
                self.led_epoch.update({z: time.monotonic() for z in animated})
                self.ledsSynced.emit()
            return
        if older_than is not None:
            now = time.monotonic()
            animated = {z: e for z, e in animated.items() if now - self.led_epoch.get(z, 0) >= older_than}
        for zone, effect in animated.items():
            if zone not in self._led_pending:  # a color being picked right now wins
                self.preview_led(zone, effect)

    def _lights_started(self):
        """The computer profile's lights were just set: note when, so the picture keeps in step."""
        if not self.live_leds:
            now = time.monotonic()
            self.led_epoch.update({zone: now for zone, _ in self._host.leds} if self._host else {})
            self.ledsSynced.emit()

    def release_lighting(self):
        """Give 0x8071 lights back to the firmware, which shows the profile's lighting again."""
        if self._host is not None:  # no profile of the mouse's is on: show the computer profile's
            for zone, effect in self._host_leds():
                self.preview_led(zone, effect)
        elif self.connected:
            self.bridge.call(lambda dev: dev.set_led_software_control(False), lambda _, error: error or self._lights_reset())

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
        self.bridge.call(self._on_memory(lambda dev: str(backup.save(backup.dump(dev)))), done)

    def restore(self, path, done):
        def job(dev):
            backup.save(backup.dump(dev))
            return backup.restore(dev, backup.load(path), log=lambda _: None)

        def finished(result, error):
            done(result, error)
            if not error:
                self.load()

        self.flush()
        self.bridge.call(self._on_memory(job), finished)

    def shutdown(self):
        self._closing = True  # the first read may still end: no computer profile any more
        self._poll_timer.stop()
        self.flush()
        if self._host is not None:
            self._host = self.playing = None
            self.bridge.call(hostmode.leave)  # its own profile and buttons, for when the app isn't there
        self.bridge.wait_idle()
        self.bridge.stop()
