"""Tests for Lua 5.3 scripting sandbox, key mapping, storage, LuaEngine and ScriptsPage."""

import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from g502hub import lua_keys, scripts, settings
from g502hub.effects import kbdmon, luaenv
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
        self.key_state = set()    # modifier evdev keycodes
        self.primary = None
        self.profile = None

    def log(self, msg): self.logs.append(msg)
    def clear_log(self): self.logs.clear()
    def mouse_pressed(self, n): return n in self.mouse_state
    def key_pressed(self, c): return c in self.key_state
    def lock_on(self, n): return n == "capslock"
    def cursor_pos(self): return (1000, 2000)
    def play_macro(self, name, abort): self.macros.append(name)
    def press_macro(self, name): self.macros.append(f"press {name}")
    def release_macro(self, name): self.macros.append(f"release {name}")
    def abort_macros(self): self.aborted += 1
    def set_primary_events(self, on): self.primary = on
    def dpi_op(self, op, value=None): self.dpi.append((op, value))
    def get_dpi(self): return 800
    def set_profile(self, target): self.profile = target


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


# ------------------------------------------------------------ storage, keys & optional deps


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


def test_lua_keys_mapping_and_modifiers_only():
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
    assert lua_keys.key_code("f13") == lua_keys.key_code("KEY_F13")
    with pytest.raises(lua_keys.LuaKeyError):
        lua_keys.key_code("definitely_not_a_key")

    # modifier_codes accepts only modifiers, never typing keys
    assert lua_keys.modifier_codes("shift") == (
        lua_keys.EVDEV_CODES["KEY_LEFTSHIFT"],
        lua_keys.EVDEV_CODES["KEY_RIGHTSHIFT"],
    )
    assert lua_keys.modifier_codes("LCTRL") == (lua_keys.EVDEV_CODES["KEY_LEFTCTRL"],)
    for non_mod in ("a", "1", "space", "enter", "f1", "capslock"):
        with pytest.raises(lua_keys.LuaKeyError, match="unknown modifier"):
            lua_keys.modifier_codes(non_mod)


# G HUB Lua API, Appendix A (docs/ghub-features.md §7.5): every row of the key table, name=scancode
GHUB_KEYS = """
escape=1 f1=3b f2=3c f3=3d f4=3e f5=3f f6=40 f7=41 f8=42 f9=43 f10=44 f11=57 f12=58
f13=64 f14=65 f15=66 f16=67 f17=68 f18=69 f19=6a f20=6b f21=6c f22=6d f23=6e f24=76
printscreen=137 scrolllock=46 pause=146 tilde=29 1=2 2=3 3=4 4=5 5=6 6=7 7=8 8=9 9=a 0=b
minus=c equal=d backspace=e tab=f q=10 w=11 e=12 r=13 t=14 y=15 u=16 i=17 o=18 p=19 lbracket=1a rbracket=1b
backslash=2b capslock=3a a=1e s=1f d=20 f=21 g=22 h=23 j=24 k=25 l=26 semicolon=27 quote=28 enter=1c
lshift=2a non_us_slash=56 z=2c x=2d c=2e v=2f b=30 n=31 m=32 comma=33 period=34 slash=35 rshift=36
lctrl=1d lgui=15b lalt=38 spacebar=39 ralt=138 rgui=15c appkey=15d rctrl=11d
insert=152 home=147 pageup=149 delete=153 end=14f pagedown=151 up=148 left=14b down=150 right=14d
numlock=45 numslash=135 numminus=4a num7=47 num8=48 num9=49 numplus=4e num4=4b num5=4c num6=4d
num1=4f num2=50 num3=51 numenter=11c num0=52 numperiod=53 numstar=37
"""


def test_every_ghub_key_name_and_scancode():
    table = dict(row.split("=") for row in GHUB_KEYS.split())
    assert len(table) == 117  # the table's 116 names, and numstar
    for name, code in table.items():
        assert lua_keys.key_code(name) == lua_keys.key_code(int(code, 16)), name
    assert lua_keys.key_code("5") == lua_keys.EVDEV_CODES["KEY_5"]  # a name in quotes, not a scancode
    assert lua_keys.key_code(30.0) == lua_keys.EVDEV_CODES["KEY_A"]
    for bad in (0, 0x54, 0x200, -1, 1.5, True, float("inf"), float("nan")):
        with pytest.raises(lua_keys.LuaKeyError):
            lua_keys.key_code(bad)


def test_hid_key_codes():
    for usage, name in ((0x04, "a"), (0x27, "0"), (0x28, "enter"), (0x62, "num0"), (0x73, "f24"), (0xE0, "lctrl"),
                        (0xE1, "lshift"), (0xE2, "lalt"), (0xE3, "lgui"), (0xE4, "rctrl"), (0xE7, "rgui")):
        assert lua_keys.hid_key_code(usage) == lua_keys.key_code(name), name
    assert lua_keys.hid_key_code("lshift") == lua_keys.key_code("lshift")
    with pytest.raises(lua_keys.LuaKeyError, match="unknown HID key"):
        lua_keys.hid_key_code(0x01)


def test_the_reference_covers_every_highlighted_function():
    pytest.importorskip("PySide6")
    from g502hub.gui.pages.scripts import LuaHighlighter, _api_reference_text
    text = _api_reference_text()
    assert [name for name in LuaHighlighter._API if name not in text] == []


def test_a_script_holds_a_macro_like_its_button(monkeypatch):
    """PressMacro and ReleaseMacro on a real MacroEngine and MacroPlayer, with a pretend input device."""
    pytest.importorskip("PySide6")
    from g502hub.effects.macroplayer import MacroPlayer
    from g502hub.gui import macro_engine
    from g502hub.macros import Macro, Step

    class Device:
        def __init__(self): self.keys = []
        def write(self, type_, code, value): self.keys.append((code, value))
        def syn(self): pass
        def close(self): pass

    def key(name):
        return Step("key", {"combo": name})

    a, b, c = (lua_keys.key_code(n) for n in "abc")
    engine = SimpleNamespace(player=MacroPlayer(Device()), keylabels=SimpleNamespace(typing=None), macros=[
        Macro("Repeat", [key("a")], mode="while-held"),
        Macro("Parts", [key("a")], mode="sequence", hold_steps=[key("b")], release_steps=[key("c")])])
    for name in ("find_macro", "press_macro", "release_macro", "abort_lua_macros"):
        setattr(engine, name, getattr(macro_engine.MacroEngine, name).__get__(engine))
    keys = engine.player._backend.keys
    try:
        assert engine.press_macro("nope") is False
        engine.release_macro("nope")

        assert engine.press_macro("repeat")
        assert wait_for(lambda: keys.count((a, 1)) >= 3)
        engine.release_macro("Repeat")
        assert wait_for(lambda: not engine.player.running())
        assert keys.count((a, 1)) == keys.count((a, 0))

        keys.clear()
        assert engine.press_macro("Parts")
        assert wait_for(lambda: keys.count((b, 1)) >= 2)
        assert (c, 1) not in keys
        engine.release_macro("Parts")
        assert wait_for(lambda: (c, 0) in keys and not engine.player.running())

        keys.clear()  # stopping the script cuts it off: no release part, nothing left held
        assert engine.press_macro("Parts")
        assert wait_for(lambda: (b, 1) in keys)
        engine.abort_lua_macros()
        assert wait_for(lambda: not engine.player.running())
        assert (c, 1) not in keys and all(keys.count((k, 1)) == keys.count((k, 0)) for k in (a, b))

        engine.player.close()
        monkeypatch.setattr(engine.player, "_device", lambda: setattr(engine.player, "state", "error"))
        engine.player.error = "no device"
        with pytest.raises(ValueError, match="no device"):
            engine.press_macro("Repeat")
    finally:
        engine.player.stop_all()


def test_evdev_codes_match_python_evdev():
    ecodes = pytest.importorskip("evdev").ecodes
    for name, code in lua_keys.EVDEV_CODES.items():
        assert getattr(ecodes, name) == code


def test_keyboard_monitor_tracks_only_modifiers(monkeypatch):
    """KeyboardMonitor must never record non-modifier keys even if the keyboard emits them."""
    mon = kbdmon.KeyboardMonitor()
    a_code = lua_keys.key_code("a")
    enter_code = lua_keys.key_code("enter")
    lshift_code = lua_keys.key_code("lshift")

    assert a_code not in lua_keys.ALL_MODIFIER_CODES
    assert enter_code not in lua_keys.ALL_MODIFIER_CODES
    assert lshift_code in lua_keys.ALL_MODIFIER_CODES

    class FakeDev:
        path = "/dev/input/fake0"
        name = "Fake Keyboard"
        fd = 999

        def capabilities(self):
            return {kbdmon.EV_KEY: [a_code, enter_code, lshift_code]}

        def active_keys(self):
            return [a_code, enter_code, lshift_code]

        def close(self):
            pass

    fake_evdev = SimpleNamespace(InputDevice=lambda _p: FakeDev(), list_devices=lambda: ["/dev/input/fake0"])
    monkeypatch.setitem(sys.modules, "evdev", fake_evdev)
    monkeypatch.setattr(kbdmon.os, "set_blocking", lambda _fd, _b: None)
    mon._scan()
    assert mon._pressed == {lshift_code}
    assert mon.is_pressed(lshift_code) is True
    assert mon.is_pressed(a_code) is False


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


def test_all_modules_import_without_evdev_or_lupa():
    """G502 Hub must start cleanly when neither python-evdev nor python-lupa is installed."""
    code = """
import importlib, importlib.abc, pkgutil, sys

class BlockOptional(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        if fullname.split(".")[0] in ("evdev", "lupa"):
            raise ModuleNotFoundError(f"blocked {fullname}")
        return None

sys.meta_path.insert(0, BlockOptional())
import g502hub
names = [m.name for m in pkgutil.walk_packages(g502hub.__path__, "g502hub.") if not m.name.endswith("__main__")]
for name in names:
    importlib.import_module(name)
from g502hub.effects import luaenv
assert luaenv.lua_available() is False
assert "not installed" in luaenv.check_syntax("x = 1")
"""
    res = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        env={"PATH": "", "QT_QPA_PLATFORM": "offscreen", "PYTHONPATH": "."},
        check=False,
    )
    assert res.returncode == 0, res.stderr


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
        OutputLogMessage("%s %s %s %s %s %s %d %d %d %d",
          tostring(IsMouseButtonPressed(4)), tostring(IsMouseButtonPressed(6)),
          tostring(IsMouseButtonPressed(5)), tostring(IsModifierPressed("shift")),
          tostring(IsKeyLockOn("capslock")), tostring(RunCommand),
          x, y, GetDPI(), GetMKeyState())
        MoveMouseRelative(3, -4)
        MoveMouseWheel(-1)
        MoveMouseTo(100, 200)
        PlayMacro("spam")
        NextDPI()
        SetDPI(1600)
        SetProfile(2)
      end''')
    assert host.primary is True
    s.fire("E")
    assert wait_for(lambda: host.profile == 2 and len(host.sink.ops()) == 3)
    assert host.logs[0] == "true true false true true nil 1000 2000 800 2"
    assert host.sink.ops() == [("rel", 3, -4), ("wheel", -1), ("abs", 100, 200)]
    assert host.macros == ["spam"]
    assert host.dpi == [("next", None), ("set", 1600)]


@pytestmark_lua
def test_hid_keys_scancodes_and_held_macros(host, runner):
    a, b, shift = (lua_keys.key_code(n) for n in ("a", "b", "lshift"))
    s = runner('''function OnEvent()
        PressHidKey(0xE1, 0x04)
        ReleaseHidKey(0xE1, 0x04)
        PressAndReleaseHidKey(5)
        PressAndReleaseKey(30)
        MoveMouseToVirtual(300, 400)
        PressMacro("Burst")
        ReleaseMacro("Burst")
        PressHidKey(0x04)
        PressKey(999)
      end''')
    s.fire("E")
    assert wait_for(lambda: len(host.logs) == 1)
    assert "unknown key: 0x3e7" in host.logs[0]
    assert host.sink.ops() == [
        ("key", shift, True), ("key", a, True), ("key", a, False), ("key", shift, False),
        ("key", b, True), ("key", b, False), ("key", a, True), ("key", a, False), ("abs", 300, 400), ("key", a, True)]
    assert host.macros == ["press Burst", "release Burst"]
    s.stop()
    assert host.sink.ops()[-1] == ("key", a, False)  # PressHidKey's key isn't left held


@pytestmark_lua
def test_functions_without_effect_say_so_once(host, runner):
    s = runner('''function OnEvent()
        for i = 1, 3 do SetMouseDPITable({800, 1600}, i) end
        SetBacklightColor(255, 0, 0, "kb")
        OutputLCDMessage("hi", 1000)
        OutputLogMessage("%d", GetMouseSpeed())
      end''')
    s.fire("E")
    assert wait_for(lambda: len(host.logs) == 5)
    assert host.logs == ["SetMouseDPITable does nothing here, use SetDPI", "SetBacklightColor does nothing here",
                         "OutputLCDMessage does nothing here", "GetMouseSpeed does nothing here", "0"]
    assert host.sink.ops() == [] and host.dpi == []


@pytestmark_lua
def test_every_documented_function_exists(host, runner):
    pytest.importorskip("PySide6")
    from g502hub.gui.pages.scripts import LuaHighlighter
    names = [n for n in LuaHighlighter._API if n != "OnEvent"] + list(luaenv.NO_EFFECT)
    runner("\n".join(f'if type({n}) ~= "userdata" and type({n}) ~= "function" then OutputLogMessage("{n}") end'
                     for n in names))
    assert host.logs == []


@pytestmark_lua
def test_is_modifier_pressed_rejects_non_modifiers(host, runner):
    host.key_state.add(lua_keys.key_code("a"))
    s = runner('''function OnEvent()
        local ok, err = pcall(IsModifierPressed, "a")
        OutputLogMessage("%s %s", tostring(ok), tostring(err))
      end''')
    s.fire("E")
    assert wait_for(lambda: len(host.logs) == 1)
    assert host.logs[0].startswith("false ") and "unknown modifier" in host.logs[0]


@pytestmark_lua
def test_sleep_globals_and_dict_list_item_access_blocked(host, runner):
    """Regression test: Sleep.__globals__ and dict/list item & attribute access must fail."""
    with pytest.raises(ScriptError):
        LuaScript("local g = Sleep.__globals__", host)

    s = runner('''function OnEvent()
        local ok1 = pcall(function() return Sleep.__globals__ end)
        local ok2 = pcall(function() return Sleep["__globals__"] end)
        local ok3 = pcall(function() return ClearLog.__self__ end)
        local ok4 = pcall(function() Sleep.x = 1 end)
        OutputLogMessage("%s %s %s %s %s %s %s",
          tostring(ok1), tostring(ok2), tostring(ok3), tostring(ok4),
          tostring(python), tostring(RunCommand), tostring(getmetatable(Sleep)))
      end''')
    s.fire("E")
    assert wait_for(lambda: len(host.logs) == 1)
    assert host.logs[0] == "false false false false nil nil false"

    # Even if a host function returned a Python dict or list, attribute_handlers blocks item/attr access.
    from lupa.lua53 import LuaRuntime
    lua = LuaRuntime(
        unpack_returned_tuples=True, register_eval=False, register_builtins=False,
        attribute_handlers=luaenv._ATTR_HANDLERS,
    )
    lua.globals()["get_dict"] = lambda: {"secret": 42}
    lua.globals()["get_list"] = lambda: [10, 20, 30]
    for expr in (
        'get_dict()["secret"]',
        'get_dict().secret',
        'get_dict().__class__',
        'get_list()[0]',
        'get_list()[1]',
        'get_list().append',
    ):
        ok, _err = lua.eval(f"pcall(function() return {expr} end)")
        assert ok is False
    for stmt in ('get_dict()["secret"] = 1', 'get_list()[0] = 1'):
        ok, _err = lua.eval(f"pcall(function() {stmt} end)")
        assert ok is False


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
def test_coroutine_infinite_loop_stops_and_releases_keys(host, runner, monkeypatch):
    # Normal coroutine yield/resume works
    s = runner('''function OnEvent()
        local gen = coroutine.wrap(function(x)
          coroutine.yield(x + 1)
          return x + 2
        end)
        OutputLogMessage("%d", gen(10) + gen())
      end''')
    s.fire("E")
    assert wait_for(lambda: host.logs == ["23"])

    # Busy loop inside coroutine.wrap stops cleanly on stop() and releases held keys
    co_wrap = runner('''function OnEvent()
        PressKey("w")
        coroutine.wrap(function() while true do end end)()
      end''')
    co_wrap.fire("E")
    assert wait_for(lambda: len(host.sink.ops()) == 1)
    t0 = time.monotonic()
    co_wrap.stop(wait=3.0)
    assert time.monotonic() - t0 < 2.0
    assert not co_wrap.thread.is_alive()
    assert host.sink.down_set() == set()

    # Busy loop inside nested coroutine.create + coroutine.resume inside pcall also stops
    co_resume = runner('''function OnEvent()
        pcall(function()
          local co = coroutine.create(function()
            coroutine.wrap(function() while true do end end)()
          end)
          coroutine.resume(co)
        end)
      end''')
    co_resume.fire("E")
    time.sleep(0.1)
    co_resume.stop(wait=3.0)
    assert not co_resume.thread.is_alive()

    # Top-level coroutine infinite loop also respects LOAD_TIMEOUT
    monkeypatch.setattr(luaenv, "LOAD_TIMEOUT", 0.35)
    with pytest.raises(ScriptError, match="did not finish loading"):
        LuaScript("coroutine.wrap(function() while true do end end)()", host, name="co-timeout")


@pytestmark_lua
def test_stop_joins_worker_even_if_abort_macros_raises():
    class RaisingHost(FakeHost):
        def __init__(self):
            super().__init__()
            self.fail_abort = False

        def abort_macros(self):
            super().abort_macros()
            if self.fail_abort:
                raise RuntimeError("abort_macros boom")

    h = RaisingHost()
    s = LuaScript('function OnEvent() PressKey("a") Sleep(5000) end', h)
    s.fire("E")
    assert wait_for(lambda: len(h.sink.ops()) == 1)
    h.fail_abort = True
    with pytest.raises(RuntimeError, match="abort_macros boom"):
        s.stop(wait=2.0)
    assert not s.thread.is_alive()
    assert h.sink.down_set() == set()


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


def _make_qt_harness(monkeypatch, tmp_path):
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QObject, Signal
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(settings, "PATH", tmp_path / "settings.json")

    class FakeState(QObject):
        loaded = Signal()
        activeChanged = Signal()
        connectedChanged = Signal(bool)
        status = Signal(str, str)
        dropped = Signal(object)  # the bridge's

        def __init__(self):
            super().__init__()
            self.connected = True
            self.active_slot = 1
            self.dpi_index = 1
            self.dpi_range = (100, 25600, 50)
            self.dpi_ranges = [(100, 25600, 50)]
            self.profiles = [
                SimpleNamespace(name="Desktop", dpi=[800, 1600, 3200, 0, 0],
                                dpi_levels=lambda: [(0, 800), (1, 1600), (2, 3200)]),
                SimpleNamespace(name="Gaming", dpi=[400, 800, 1600, 0, 0],
                                dpi_levels=lambda: [(0, 400), (1, 800), (2, 1600)]),
            ]
            self.previewed_dpi = []
            self.activated_slots = []
            self.bridge = SimpleNamespace(call=lambda fn, done=None: None, dropped=self.dropped)

        computer_id = playing = None  # no computer profile
        heading_key = property(lambda self: self.active_slot)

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

    return app, FakeState(), FakeMacroEngine()


@pytestmark_lua
def test_lua_engine_lifecycle_spy_and_lazy_kbdmon(monkeypatch, tmp_path):
    from g502hub.gui.lua_engine import LuaEngine
    from g502hub.gui.pages.scripts import ScriptsPage

    app, state, macros = _make_qt_harness(monkeypatch, tmp_path)

    class FakeKbdMon:
        def __init__(self):
            self.started = False
            self.start_calls = 0
            self.error = None
            self.pressed = {lua_keys.key_code("lshift")}

        def start(self):
            self.start_calls += 1
            self.started = True

        def stop(self):
            self.started = False

        def is_pressed(self, code):
            return code in self.pressed

    rec_sink = RecordingSink()
    engine = LuaEngine(state, macros, sink=rec_sink, enable_kbdmon=False)
    fake_kbd = FakeKbdMon()
    engine._kbdmon = fake_kbd
    try:
        # Initially idle: no spy listener registered and keyboard monitor not started
        engine.sync()
        assert macros.listeners == []
        assert not engine.running
        assert fake_kbd.start_calls == 0

        # Enable script on slot 1 (does not call IsModifierPressed/IsKeyLockOn yet)
        src = '''function OnEvent(event, arg)
            OutputLogMessage("%s:%d", event, arg)
            if event == "MOUSE_BUTTON_PRESSED" and arg == 6 then
                SetDPI(400)
            elseif event == "MOUSE_BUTTON_PRESSED" and arg == 7 then
                OutputLogMessage("shift=%s", tostring(IsModifierPressed("shift")))
            end
        end'''
        engine.set_script(1, enabled=True, source=src)
        assert engine.running and engine.running_slot == 1
        assert len(macros.listeners) == 1
        assert wait_for(lambda: (app.processEvents(), any("PROFILE_ACTIVATED:0" in l for l in engine.log_tail()))[1])
        # Keyboard reader MUST NOT have started yet!
        assert fake_kbd.start_calls == 0 and not fake_kbd.started

        # Primary button (bit 0 = G1) ignored until EnablePrimaryMouseButtonEvents(true)
        macros.spy_mask = 1 << 0
        macros.listeners[0](0, 1 << 0)
        # G6 (bit 5 -> arg 6) delivered, still no keyboard query
        macros.spy_mask = 1 << 5
        macros.listeners[0](1 << 0, 1 << 5)
        assert wait_for(lambda: any("MOUSE_BUTTON_PRESSED:6" in l for l in engine.log_tail()))
        assert not any("MOUSE_BUTTON_PRESSED:1" in l for l in engine.log_tail())
        assert wait_for(lambda: (app.processEvents(), 400 in state.previewed_dpi)[1])
        assert fake_kbd.start_calls == 0

        # G7 (bit 6 -> arg 7) calls IsModifierPressed("shift") -> starts keyboard reader lazily
        macros.spy_mask = 1 << 6
        macros.listeners[0](1 << 5, 1 << 6)
        assert wait_for(lambda: any("shift=true" in l for l in engine.log_tail()))
        assert fake_kbd.start_calls == 1 and fake_kbd.started

        # Verify ScriptsPage mounts cleanly and only reloads on Apply (never while typing)
        page = ScriptsPage(state, SimpleNamespace(), SimpleNamespace(), engine)
        assert page.editor.toPlainText() == src
        assert page.enable_chk.isChecked()

        # Typing an infinite loop in the editor must NOT save or reload the running script
        page.editor.setPlainText("while true do end")
        page._on_syntax_timer()
        app.processEvents()
        assert engine.get(1).source == src
        assert page._has_unapplied()

        # Applying a new valid script saves and reloads
        src2 = 'function OnEvent(e) if e == "PROFILE_ACTIVATED" then OutputLogMessage("v2-ready") end end'
        page.editor.setPlainText(src2)
        assert engine.get(1).source == src  # still old until Apply
        page.reload_btn.click()
        assert engine.get(1).source == src2
        assert not page._has_unapplied()
        assert wait_for(lambda: (app.processEvents(), any("v2-ready" in l for l in engine.log_tail()))[1])

        # Switch to slot 2 (no script enabled) -> PROFILE_DEACTIVATED fires, spy & kbdmon stop
        state.activate(2)
        app.processEvents()
        assert not engine.running
        assert macros.listeners == []
        assert wait_for(lambda: not fake_kbd.started)

        # IsKeyLockOn reads /sys/class/leds and must NOT start the keyboard reader
        engine.set_script(
            2,
            enabled=True,
            source='function OnEvent(e) if e == "PROFILE_ACTIVATED" then OutputLogMessage("lock=%s", tostring(IsKeyLockOn("capslock"))) end end',
        )
        assert wait_for(lambda: (app.processEvents(), any("lock=" in l for l in engine.log_tail()))[1])
        assert not fake_kbd.started and fake_kbd.start_calls == 1
    finally:
        engine.shutdown()


@pytestmark_lua
def test_async_load_never_blocks_gui_thread_and_remembers_failure(monkeypatch, tmp_path):
    from g502hub.gui import lua_engine as lua_engine_mod
    from g502hub.gui.lua_engine import LuaEngine

    monkeypatch.setattr(luaenv, "LOAD_TIMEOUT", 0.35)
    app, state, macros = _make_qt_harness(monkeypatch, tmp_path)

    starts = []
    real_cls = lua_engine_mod.LuaScript

    def tracked_script(*args, **kwargs):
        starts.append(time.monotonic())
        return real_cls(*args, **kwargs)

    monkeypatch.setattr(lua_engine_mod, "LuaScript", tracked_script)
    engine = LuaEngine(state, macros, sink=RecordingSink(), enable_kbdmon=False)
    try:
        t0 = time.monotonic()
        engine.set_script(1, enabled=True, source="while true do end")
        elapsed = time.monotonic() - t0
        # sync() must return immediately on the Qt thread rather than waiting LOAD_TIMEOUT
        assert elapsed < 0.15
        assert len(starts) == 1
        assert wait_for(
            lambda: (app.processEvents(), engine.error is not None and "did not finish loading" in engine.error)[1],
            timeout=2.0,
        )
        assert not engine.running
        assert macros.listeners == []

        # Subsequent state updates (e.g. DPI changes) or slot round-trips must NOT restart the failed script
        for _ in range(5):
            state.activeChanged.emit()
            state.loaded.emit()
            app.processEvents()
        state.activate(2)
        app.processEvents()
        state.activate(1)
        app.processEvents()
        assert len(starts) == 1
        assert engine.error is not None and "did not finish loading" in engine.error

        # Changing the script clears the failure and loads the new code
        engine.set_script(1, source='function OnEvent(e) OutputLogMessage("recovered:%s", e) end')
        assert len(starts) == 2
        assert wait_for(lambda: (app.processEvents(), any("recovered:PROFILE_ACTIVATED" in l for l in engine.log_tail()))[1])
        assert engine.error is None and engine.running
    finally:
        engine.shutdown()


@pytestmark_lua
def test_piecewise_dpi_snapping_and_gui_thread_macro_player(monkeypatch, tmp_path):
    from PySide6.QtCore import QThread
    from g502hub import macros as macros_mod
    from g502hub.effects import macroplayer
    from g502hub.gui import macro_engine as macro_engine_mod
    from g502hub.gui.lua_engine import LuaEngine

    app, state, _ = _make_qt_harness(monkeypatch, tmp_path)
    # Piecewise G502 X LIGHTSPEED extended DPI segments (#29)
    state.dpi_ranges = [
        (100, 200, 1), (200, 500, 2), (500, 2500, 5),
        (2500, 10000, 10), (10000, 25600, 25), (25600, 44000, 50),
    ]

    created_threads = []
    played = []

    class FakePlayer:
        def __init__(self):
            created_threads.append(QThread.currentThread())

        def press(self, key, events, mode):
            played.append((key[0], events, mode, QThread.currentThread()))

        def running(self):
            return set()

        def stop(self, key, wait=0):
            pass

        def stop_all(self):
            pass

        def close(self):
            pass

    monkeypatch.setattr(macroplayer, "MacroPlayer", FakePlayer)
    monkeypatch.setattr(macro_engine_mod.settings, "load", lambda: {})
    monkeypatch.setattr(macros_mod, "expand", lambda m, _t: [("wheel", 1)])
    state.connected = False  # don't start real ButtonSpy over bridge
    real_macros = macro_engine_mod.MacroEngine(state, SimpleNamespace(typing=None))
    real_macros.macros = [SimpleNamespace(id="m1", name="Burst")]
    state.connected = True

    engine = LuaEngine(state, real_macros, sink=RecordingSink(), enable_kbdmon=False)
    try:
        src = '''function OnEvent(e)
          if e == "PROFILE_ACTIVATED" then
            SetDPI(203)
            SetDPI(503)
            SetDPI(25610)
            SetDPI(50000)
            PlayMacro("Burst")
          end
        end'''
        engine.set_script(1, enabled=True, source=src)
        assert created_threads == [app.thread()]
        assert wait_for(lambda: (app.processEvents(), len(state.previewed_dpi) == 4 and len(played) == 1)[1])
        assert state.previewed_dpi == [204, 505, 25600, 44000]
        assert created_threads == [app.thread()]  # never constructed on Lua worker thread
        assert played[0][3] != app.thread()
    finally:
        engine.shutdown()
        real_macros.shutdown()
