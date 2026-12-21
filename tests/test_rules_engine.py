"""Rules don't flicker: a moment without a match keeps the rule on, the lights and the profile with it."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

pytest.importorskip("PySide6")

from g502hub import context  # noqa: E402
from g502hub.gui import rules_engine  # noqa: E402
from g502hub.gui.rules_engine import RulesEngine  # noqa: E402
from g502hub.rules import Rule  # noqa: E402


def playing(title):
    return context.Context(app="spotify", title=title, pid=None, game=None, media=(context.Media(
        player="spotify", identity="Spotify", title=title, artist="", album="", url="", status="Playing"),))


IDLE = context.Context(app="plasmashell", title="", pid=None, game=None, media=())


@pytest.fixture
def engine(monkeypatch):
    clock = SimpleNamespace(now=100.0)
    monkeypatch.setattr(rules_engine.time, "monotonic", lambda: clock.now)
    monkeypatch.setattr(rules_engine.settings, "load", lambda: {})
    state = MagicMock(connected=True, active_slot=1)
    live = SimpleNamespace(override=None)
    live.set_override = lambda spec: setattr(live, "override", spec)
    e = RulesEngine(state, live)
    e.rules = [Rule("Spotify", "media", "spotify", lighting="audio", slot=2)]
    e.watcher = SimpleNamespace(current=lambda: e._ctx)
    e.clock = clock
    return e


def tick(e, ctx, seconds=0.3):
    e._ctx = ctx
    e.clock.now += seconds
    e._tick()


def test_a_short_gap_keeps_the_rule_on(engine):
    tick(engine, playing("Song A"))
    assert engine.active.name == "Spotify" and engine.live.override["lighting"] == "audio"
    engine.state.activate.assert_called_once_with(2)
    for _ in range(5):  # 1.5 s between tracks: nothing playing
        tick(engine, IDLE)
    assert engine.active.name == "Spotify" and engine.live.override["lighting"] == "audio"
    tick(engine, playing("Song B"))
    assert engine.state.activate.call_count == 1  # never switched back and forth


def test_the_rule_ends_once_the_gap_lasts(engine):
    tick(engine, playing("Song A"))
    engine.state.active_slot = 2
    for _ in range(12):  # 3.6 s
        tick(engine, IDLE)
    assert engine.active is None and engine.live.override is None
    engine.state.activate.assert_called_with(1)  # back to the profile from before


def test_turning_a_rule_off_ends_it_at_once(engine):
    tick(engine, playing("Song A"))
    engine.rules[0].enabled = False
    tick(engine, playing("Song A"))
    assert engine.active is None and engine.live.override is None


def test_another_rule_takes_over_at_once(engine):
    engine.rules.append(Rule("YouTube", "title", "youtube", lighting="color", color="#ff0000"))
    tick(engine, playing("Song A"))
    tick(engine, context.Context(app="firefox", title="x - YouTube", pid=None, game=None, media=()))
    assert engine.active.name == "YouTube" and engine.live.override["color"] == "#ff0000"
