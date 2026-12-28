"""Background work must sleep without losing input or visible animations."""

import os
import threading
import time
from types import SimpleNamespace

import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication, QWidget

from g502hub import macros
from g502hub.effects import macroplayer, spy
from g502hub.gui import macro_engine
from g502hub.gui import mouse_view
from g502hub import keys
from g502hub.onboard import Consumer, Disabled, Key, LedEffect, MouseButton


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def wait_for(app, predicate):
    deadline = time.monotonic() + 2
    while not predicate() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.001)
    assert predicate()


@pytest.mark.parametrize("mode", ["once", "while-held", "toggle", "sequence"])
def test_button_events_reach_macro_player_on_gui_thread(app, monkeypatch, mode):
    """A press and release arriving together survive the reader/Qt handoff."""
    monkeypatch.setattr(macro_engine.settings, "load", lambda: {})
    calls = []

    class State(QObject):
        connectedChanged = Signal(bool)
        activeChanged = Signal()
        active_slot = heading_key = 1
        playing = None
        profile = lambda self: None

    class Player:
        def press(self, *args):
            calls.append(("press", args, QThread.currentThread()))

        def let_go(self, match):
            matched = [key for key in ((1, 0, 0), (1, 1, 0), ("c0000001", 0, 0), (1, 0, 1), ("lua", "id")) if match(key)]
            calls.append(("let_go", matched, QThread.currentThread()))

        def unlatch(self, match):
            return False

        def stop_all(self):
            pass

        def close(self):
            pass

    monkeypatch.setattr(macroplayer, "MacroPlayer", Player)
    monkeypatch.setattr(macros, "play_events", lambda macro, typing: ["events"])
    r, w = os.pipe()
    real_spy = spy.ButtonSpy
    monkeypatch.setattr(spy, "ButtonSpy", lambda *args, **kw: real_spy(*args, fd=r, **kw))
    state = State()
    state.bridge = SimpleNamespace(dropped=SimpleNamespace(connect=lambda slot: None),
                                   call=lambda job, done=None: done((None, 9), None) if done else None)
    state.connected = True
    engine = macro_engine.MacroEngine(state, SimpleNamespace(typing=None))
    engine.macros = [SimpleNamespace(id="test", mode=mode)]
    engine.app_buttons = {"1:0:0": "test"}
    try:
        engine._start()
        # Idle must not dispatch repeated button checks.
        notifications = []
        engine._buttons_changed.connect(lambda: notifications.append(True))
        app.processEvents()
        assert calls == [] and notifications == []
        frame = lambda mask: bytes([0x10, 0xFF, 9, 0]) + mask.to_bytes(2, "big") + b"\0"
        os.write(w, frame(1) + frame(1) + frame(0))
        wait_for(app, lambda: len(calls) == 2)
        assert [(name, args) for name, args, _ in calls] == [
            ("press", ((1, 0, 0), ["events"], mode)),
            # Whatever the button started ends, on either layer and in a profile left meanwhile
            ("let_go", [(1, 0, 0), (1, 1, 0), ("c0000001", 0, 0)]),
        ]
        assert all(thread == app.thread() for _, _, thread in calls)
        engine._stop()
        engine._buttons_changed.emit()  # late notification after disconnect
        app.processEvents()
        assert len(calls) == 2
    finally:
        engine.shutdown()
        os.close(r)
        os.close(w)


def test_toggles_latch_on_press_and_persist(app, monkeypatch):
    saved = {"app_toggles": {"1:0:3": "zz", "1:0:4": "90050000", "1:0:5": "80020000"}}  # all junk
    monkeypatch.setattr(macro_engine.settings, "load", lambda: dict(saved))
    monkeypatch.setattr(macro_engine.settings, "update", lambda **values: saved.update(values))
    W = keys.KEYS["w"]
    calls, edits = [], []

    class State(QObject):
        connectedChanged = Signal(bool)
        activeChanged = Signal()
        bridge = SimpleNamespace(dropped=SimpleNamespace(connect=lambda slot: None))
        active_slot = heading_key = 1
        playing = None
        connected = False
        profile = lambda self: None

        def edit(self, fn, slot=None):
            p = SimpleNamespace(buttons=[None] * 11, gshift=[None] * 11)
            fn(p)
            edits.append((slot, p.buttons, p.gshift))

    class Player:
        def __init__(self):
            self.latched = set()

        def press(self, key, events, mode):
            calls.append(("press", key, events, mode))
            if mode == "latch":
                self.latched.add(key)

        def let_go(self, match):
            pass

        def stop_all(self):
            pass

        def unlatch(self, match):
            hit = {k for k in self.latched if match(k)}
            self.latched -= hit
            calls.extend(("unlatch", k) for k in sorted(hit))
            return bool(hit)

    engine = macro_engine.MacroEngine(State(), SimpleNamespace(typing=None))
    assert engine.toggles == {}
    assert macro_engine.toggleable(Key(0x02, 0)) and macro_engine.toggleable(MouseButton(0x01))
    assert not macro_engine.toggleable(Consumer(0x00E9)) and not macro_engine.toggleable(Key(0, 0))
    with pytest.raises(ValueError):
        engine.set_toggle(1, 0, 6, Consumer(0x00E9))

    engine.set_toggle(1, 0, 6, Key(0, W))
    assert engine.toggle_on(1, 0, 6) == Key(0, W) and engine.toggle_on(1, 1, 6) is None
    assert saved["app_toggles"] == {"1:0:6": Key(0, W).encode().hex()}
    assert edits[-1][0] == 1 and isinstance(edits[-1][1][6], Disabled)  # the mouse leaves it to the app
    assert macro_engine.MacroEngine(State(), SimpleNamespace(typing=None)).toggles == {"1:0:6": Key(0, W)}

    # Press: hold W. Release: nothing. Press again (here on the G-Shift layer): let go, start nothing.
    engine.player = Player()
    gshift = [False, False, True]
    monkeypatch.setattr(engine, "_gshift_held", lambda mask: gshift.pop(0) if gshift else False)
    engine.spy = SimpleNamespace(changes=lambda: [(0, 1 << 6), (1 << 6, 0), (0, 1 << 6), (1 << 6, 0), (0, 1 << 6)],
                                 mask=1 << 6, stop=lambda: None, state="running")
    engine._tick()
    assert calls == [("press", (1, 0, 6), [("key", 0, W, True)], "latch"), ("unlatch", (1, 0, 6)),
                     ("press", (1, 0, 6), [("key", 0, W, True)], "latch")]

    engine.unassign_app(1, 0, 6)
    assert calls[-1] == ("unlatch", (1, 0, 6))
    assert engine.toggles == {} and saved["app_toggles"] == {}
    assert engine.spy is None  # nothing left for the app to watch


def test_spy_notifies_only_on_changes():
    r, w = os.pipe()
    notified = threading.Event()
    observed = []
    reader = spy.ButtonSpy(None, 9, fd=r, on_change=lambda: (observed.extend(reader.changes()), notified.set()))
    reader.start()
    frame = lambda mask: bytes([0x10, 0xFF, 9, 0]) + mask.to_bytes(2, "big") + b"\0"
    try:
        os.write(w, frame(1))
        assert notified.wait(2)
        assert observed == [(0, 1)]
        notified.clear()
        os.write(w, frame(1))
        assert not notified.wait(0.1)
        os.write(w, frame(0))
        assert notified.wait(2)
        assert observed == [(0, 1), (1, 0)]
    finally:
        reader.stop()
        os.close(r)
        os.close(w)


def test_preview_animation_follows_visibility_and_live_overrides(app, monkeypatch):
    monkeypatch.setattr(mouse_view, "load_image", lambda: QImage(618, 1110, QImage.Format.Format_ARGB32))
    parent = QWidget()
    view = mouse_view.MouseView(parent)
    try:
        view.set_leds({0: LedEffect(effect=0x03)})
        assert not view._timer.isActive()
        parent.show()
        app.processEvents()
        assert view._timer.isActive()
        parent.hide()  # exactly what closing to the tray does
        assert not view._timer.isActive()
        view.set_leds({0: LedEffect(effect=0x0A)})
        assert not view._timer.isActive()
        parent.show()
        assert view._timer.isActive()
        view.set_live({0: QColor("red")})
        assert not view._timer.isActive()
        view.set_live({})
        assert view._timer.isActive()
        view.set_leds({0: LedEffect(effect=0x01)})
        assert not view._timer.isActive()
    finally:
        parent.close()
