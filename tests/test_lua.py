"""Tests for Lua 5.3 scripting sandbox, key mapping, storage, LuaEngine and ScriptsPage."""

import threading
import time
from types import SimpleNamespace

import pytest

from g502hub import lua_keys, scripts, settings
from g502hub.effects import luaenv
from g502hub.effects.luaenv import LuaScript, ScriptError, ScriptHost, check_syntax
from g502hub.effects.sink import RecordingSink, TrackedSink


def wait_for(cond, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if cond():
            return True
        time.sleep(0.01)
    return False


class FakeHost(ScriptHost):
    def __init__(self):
        self.sink = RecordingSink()
        self.logs = []
        self.dpi = []
        self.macros = []
        self.aborted = 0
        self.mouse_state = set()  # button numbers (1..11)
        self.key_state = set()    # evdev keycodes
        self.primary = None
        self.profile = None

    def log(self, msg): self.logs.append(msg)
    def clear_log(self): self.logs.clear()
    def mouse_pressed(self, n): return n in self.mouse_state
    def key_pressed(self, c): return c in self.key_state
    def lock_on(self, n): return n == "capslock"
    def cursor_pos(self): return (1000, 2000)
    def play_macro(self, name, abort): self.macros.append(name)
    def abort_macros(self): self.aborted += 1
    def set_primary_events(self, on): self.primary = on
    def dpi_op(self, op, value=None): self.dpi.append((op, value))
    def get_dpi(self): return 800
    def set_profile(self, target): self.profile = target
    def spawn(self, cmd): self.sink.spawn(cmd)


@pytest.fixture
def host():
    return FakeHost()


@pytest.fixture
def runner(host):
    created = []

    def load(src):
        s = LuaScript(src, host)
        created.append(s)
        return s

    yield load
    for s in created:
        s.stop()


# ------------------------------------------------------------ storage & keys


def test_scripts_storage_roundtrip_and_tolerance():
    loaded = scripts.load(None)
    assert list(loaded.keys()) == [1, 2, 3, 4, 5]
    assert all(not sc.enabled and sc.source == "" for sc in loaded.values())

    loaded[2] = scripts.ProfileScript(enabled=True, source="function OnEvent() end")
    loaded[4] = scripts.ProfileScript(enabled=False, source="-- draft")
    raw = scripts.dump(loaded)
    assert set(raw.keys()) == {"2", "4"}

    reloaded = scripts.load({**raw, "3": "garbage", "99": {"enabled": True, "source": "x"}})
    assert reloaded[2].enabled is True and reloaded[2].source == "function OnEvent() end"
    assert reloaded[4].enabled is False and reloaded[4].source == "-- draft"
    assert reloaded[3].enabled is False and reloaded[3].source == ""


def test_import_lua_and_lgs_xml(tmp_path):
    lua_file = tmp_path / "demo.lua"
    lua_file.write_bytes(b"function OnEvent(e, a)\r\n  if a < 5 then end\r\nend\r\n")
    assert scripts.import_file(lua_file) == "function OnEvent(e, a)\n  if a < 5 then end\nend\n"

    xml_file = tmp_path / "profile.xml"
    xml_file.write_text(
        '<?xml version="1.0" encoding="utf-8"?>\r\n'
        '<profiles xmlns="http://www.logitech.com/Cassandra/2010.7/Profile">\r\n'
        '  <profile name="demo">\r\n'
        '    <script>function OnEvent(e, a)\r\n'
        '  if a &gt; 0 and a &lt; 10 then OutputLogMessage(&quot;ok &amp; go&quot;) end\r\n'
        'end</script>\r\n'
        '  </profile>\r\n'
        '</profiles>\r\n',
        encoding="utf-8",
    )
    imported = scripts.import_file(xml_file)
    assert 'if a > 0 and a < 10 then OutputLogMessage("ok & go") end' in imported
    assert "\r" not in imported
    if luaenv.lua_available():
        assert check_syntax(imported) is None

    empty_xml = tmp_path / "empty.xml"
    empty_xml.write_text("<profiles><profile><script>   </script></profile></profiles>", encoding="utf-8")
    with pytest.raises(scripts.ScriptImportError, match="no <script>"):
        scripts.import_file(empty_xml)

    bad_xml = tmp_path / "broken.xml"
    bad_xml.write_text("<profiles><script>", encoding="utf-8")
    with pytest.raises(scripts.ScriptImportError, match="invalid XML"):
        scripts.import_file(bad_xml)


def test_lua_keys_mapping():
    assert lua_keys.lgs_button(1) == "BTN_LEFT"
    assert lua_keys.lgs_button(2) == "BTN_MIDDLE"
    assert lua_keys.lgs_button(3) == "BTN_RIGHT"
    assert lua_keys.lgs_button(4) == "BTN_SIDE"
    assert lua_keys.lgs_button(5) == "BTN_EXTRA"
    with pytest.raises(lua_keys.LuaKeyError):
        lua_keys.lgs_button(9)

    # IsMouseButtonPressed maps 1=G1(0), 2=G3(2), 3=G2(1), 4=G4(3), 5=G5(4), 6..11=G6..G11(5..10)
    assert lua_keys.spy_bit_for_query(1) == 0
    assert lua_keys.spy_bit_for_query(2) == 2
    assert lua_keys.spy_bit_for_query(3) == 1
    assert lua_keys.spy_bit_for_query(6) == 5
    assert lua_keys.spy_bit_for_query(11) == 10
    with pytest.raises(lua_keys.LuaKeyError):
        lua_keys.spy_bit_for_query(12)

    assert lua_keys.key_code("lctrl") == lua_keys.key_code("ctrl")
    assert lua_keys.key_code("a") == lua_keys.key_code("KEY_A")
    assert lua_keys.key_code("f12") == lua_keys.key_code("KEY_F12")
    with pytest.raises(lua_keys.LuaKeyError):
        lua_keys.key_code("definitely_not_a_key")


def test_tracked_sink_refcounts_and_releases_all():
    rec = RecordingSink()
    ts = TrackedSink(rec)
    ts.key(30, True)
    ts.key(30, True)
    ts.button(272, True)
    assert rec.ops() == [("key", 30, True), ("btn", 272, True)]
    ts.key(30, False)  # still ref-counted at 1
    assert rec.down_set() == {("key", 30), ("btn", 272)}
    ts.release_all()
    assert rec.down_set() == set()


# ------------------------------------------------------------ Lua 5.3 runtime


pytestmark_lua = pytest.mark.skipif(not luaenv.lua_available(), reason="lupa not installed")


@pytestmark_lua
def test_onevent_args_and_order(host, runner):
    s = runner('function OnEvent(event, arg, family) OutputLogMessage("%s %d %s\\n", event, arg, family) end')
    s.fire("MOUSE_BUTTON_PRESSED", 6, "mouse")
    s.fire("MOUSE_BUTTON_RELEASED", 6, "mouse")
    assert wait_for(lambda: len(host.logs) == 2)
    assert host.logs == ["MOUSE_BUTTON_PRESSED 6 mouse", "MOUSE_BUTTON_RELEASED 6 mouse"]


@pytestmark_lua
def test_press_and_release_key_combo_and_mouse(host, runner):
    ctrl = lua_keys.key_code("ctrl")
    a = lua_keys.key_code("a")
    s = runner('''function OnEvent()
        PressAndReleaseKey("ctrl", "a")
        PressAndReleaseMouseButton(1)
        PressAndReleaseMouseButton(4)
      end''')
    s.fire("E")
    assert wait_for(lambda: len(host.sink.ops()) == 8)
    assert host.sink.ops()[:4] == [("key", ctrl, True), ("key", a, True), ("key", a, False), ("key", ctrl, False)]
    btn_downs = [o[1] for o in host.sink.ops()[4:] if o[2]]
    assert btn_downs == [lua_keys.BTN_CODE["BTN_LEFT"], lua_keys.BTN_CODE["BTN_SIDE"]]


@pytestmark_lua
def test_state_queries_and_mkey_and_extensions(host, runner):
    host.mouse_state.update({4, 6})
    host.key_state.add(lua_keys.key_code("lshift"))
    s = runner('''EnablePrimaryMouseButtonEvents(true)
      function OnEvent()
        SetMKeyState(2)
        local x, y = GetMousePosition()
        OutputLogMessage("%s %s %s %s %s %d %d %d %d",
          tostring(IsMouseButtonPressed(4)), tostring(IsMouseButtonPressed(6)),
          tostring(IsMouseButtonPressed(5)), tostring(IsModifierPressed("shift")),
          tostring(IsKeyLockOn("capslock")), x, y, GetDPI(), GetMKeyState())
        MoveMouseRelative(3, -4)
        MoveMouseWheel(-1)
        MoveMouseTo(100, 200)
        PlayMacro("spam")
        NextDPI()
        SetDPI(1600)
        SetProfile(2)
        RunCommand("echo ok")
      end''')
    assert host.primary is True
    s.fire("E")
    assert wait_for(lambda: host.profile == 2 and len(host.sink.ops()) == 4)
    assert host.logs[0] == "true true false true true 1000 2000 800 2"
    assert host.sink.ops() == [("rel", 3, -4), ("wheel", -1), ("abs", 100, 200), ("spawn", "echo ok")]
    assert host.macros == ["spam"]
    assert host.dpi == [("next", None), ("set", 1600)]


@pytestmark_lua
def test_syntax_and_runtime_errors(host, runner):
    assert check_syntax("function OnEvent() end") is None
    assert "script:" in check_syntax("local = 3")
    with pytest.raises(ScriptError):
        LuaScript("function OnEvent(\n x = ", host)

    s = runner('''function OnEvent(e, a)
        if a == 1 then error("boom") end
        OutputLogMessage("ok %d", a)
      end''')
    s.fire("E", 1)
    s.fire("E", 2)
    assert wait_for(lambda: "ok 2" in host.logs)
    assert any("boom" in line for line in host.logs)


@pytestmark_lua
def test_sandbox_and_abort_safety(host, runner):
    s = runner('''function OnEvent()
        OutputLogMessage("%s %s %s %s %s %s", tostring(io), tostring(require), tostring(package),
                         tostring(os.execute), tostring(os.remove), tostring(debug))
        local f = string.dump(function() end)
        local fn = load(f)
        OutputLogMessage("%s %s", type(os.time()), tostring(fn))
      end''')
    s.fire("E")
    assert wait_for(lambda: len(host.logs) == 2)
    assert host.logs == ["nil nil nil nil nil nil", "number nil"]

    # Runaway loop inside pcall must still terminate cleanly on stop()
    looper = runner('function OnEvent() while true do pcall(function() while true do end end) end end')
    looper.fire("E")
    time.sleep(0.15)
    t0 = time.monotonic()
    looper.stop(wait=3.0)
    assert time.monotonic() - t0 < 2.0
    assert not looper.thread.is_alive()

    # Held keys/buttons are released on stop()
    holder = runner('function OnEvent() PressKey("ctrl", "a") PressMouseButton(1) end')
    holder.fire("E")
    assert wait_for(lambda: len(host.sink.ops()) == 3)
    holder.stop()
    assert host.sink.down_set() == set()
    assert host.aborted >= 1


@pytestmark_lua
def test_top_level_infinite_loop_times_out(host, monkeypatch):
    monkeypatch.setattr(luaenv, "LOAD_TIMEOUT", 0.35)
    before = {t for t in threading.enumerate() if t.name.startswith("lua-")}
    with pytest.raises(ScriptError, match="did not finish loading"):
        LuaScript("while true do end", host, name="timeout-test")
    time.sleep(0.35)
    leaked = {t for t in threading.enumerate() if t.name.startswith("lua-")} - before
    assert [t for t in leaked if t.is_alive()] == []


# ------------------------------------------------------------ LuaEngine & GUI


@pytestmark_lua
def test_lua_engine_lifecycle_and_spy_dispatch(monkeypatch, tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QObject, Signal
    from PySide6.QtWidgets import QApplication
    from g502hub.gui.lua_engine import LuaEngine
    from g502hub.gui.pages.scripts import ScriptsPage

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(settings, "PATH", tmp_path / "settings.json")

    class FakeState(QObject):
        loaded = Signal()
        activeChanged = Signal()
        connectedChanged = Signal(bool)

        def __init__(self):
            super().__init__()
            self.connected = True
            self.active_slot = 1
            self.dpi_index = 1
            self.dpi_range = (100, 25600, 50)
            self.profiles = [
                SimpleNamespace(name="Desktop", dpi=[800, 1600, 3200, 0, 0],
                                dpi_levels=lambda: [(0, 800), (1, 1600), (2, 3200)]),
                SimpleNamespace(name="Gaming", dpi=[400, 800, 1600, 0, 0],
                                dpi_levels=lambda: [(0, 400), (1, 800), (2, 1600)]),
            ]
            self.previewed_dpi = []
            self.activated_slots = []
            self.bridge = SimpleNamespace(call=lambda fn, done=None: None)

        def profile(self, slot=None):
            s = slot or self.active_slot
            return self.profiles[s - 1] if 1 <= s <= len(self.profiles) else None

        def preview_dpi(self, val):
            self.previewed_dpi.append(val)

        def activate(self, slot):
            self.activated_slots.append(slot)
            self.active_slot = slot
            self.activeChanged.emit()

    class FakeMacroEngine:
        def __init__(self):
            self.listeners = []
            self.spy_mask = 0
            self.aborted = 0

        def add_spy_listener(self, fn):
            if fn not in self.listeners:
                self.listeners.append(fn)

        def remove_spy_listener(self, fn):
            if fn in self.listeners:
                self.listeners.remove(fn)

        def play_macro_sync(self, name, abort):
            return False

        def abort_lua_macros(self):
            self.aborted += 1

    state = FakeState()
    macros = FakeMacroEngine()
    rec_sink = RecordingSink()
    engine = LuaEngine(state, macros, sink=rec_sink, enable_kbdmon=False)
    try:
        # Initially idle: no spy listener registered
        engine.sync()
        assert macros.listeners == []
        assert not engine.running

        # Enable script on slot 1
        src = '''function OnEvent(event, arg)
            OutputLogMessage("%s:%d", event, arg)
            if event == "MOUSE_BUTTON_PRESSED" and arg == 6 then
                SetDPI(400)
            end
        end'''
        engine.set_script(1, enabled=True, source=src)
        assert engine.running and engine.running_slot == 1
        assert len(macros.listeners) == 1
        assert wait_for(lambda: any("PROFILE_ACTIVATED:0" in l for l in engine.log_tail()))

        # Primary button (bit 0 = G1) ignored until EnablePrimaryMouseButtonEvents(true)
        macros.spy_mask = 1 << 0
        macros.listeners[0](0, 1 << 0)
        # G6 (bit 5 -> arg 6) delivered
        macros.spy_mask = 1 << 5
        macros.listeners[0](1 << 0, 1 << 5)
        assert wait_for(lambda: any("MOUSE_BUTTON_PRESSED:6" in l for l in engine.log_tail()))
        assert not any("MOUSE_BUTTON_PRESSED:1" in l for l in engine.log_tail())
        # Process queued Qt signal for SetDPI(400)
        assert wait_for(lambda: (app.processEvents(), 400 in state.previewed_dpi)[1])

        # Verify ScriptsPage mounts cleanly and reflects active slot & editor
        page = ScriptsPage(state, SimpleNamespace(), SimpleNamespace(), engine)
        assert page.editor.toPlainText() == src
        assert page.enable_chk.isChecked()
        assert page.syntax_label.text() != ""

        # Switch to slot 2 (no script enabled) -> PROFILE_DEACTIVATED fires and spy detaches
        state.activate(2)
        app.processEvents()
        assert wait_for(lambda: any("PROFILE_DEACTIVATED:0" in l for l in engine.log_tail()))
        assert not engine.running
        assert macros.listeners == []
    finally:
        engine.shutdown()
