"""Runs the rules: watches what's happening and applies the first matching rule."""

import time

from PySide6.QtCore import QObject, QTimer, Signal

from .. import rules, settings
from ..rules import Rule

TICK_MS = 300
# How long a rule stays on after what it matched goes away. A notification taking the focus for a
# moment then doesn't flip the lights (and the profile) back to the usual ones and back again, nor
# does a song changing or a pause between tracks, which take longer.
GRACE_S = 1.0
MEDIA_GRACE_S = 3.0


class RulesEngine(QObject):
    changed = Signal()  # the context, the rules or the matching rule changed

    def __init__(self, state, live):
        super().__init__()
        self.state = state
        self.live = live
        self.rules = rules.load(settings.load().get("rules"))
        self.watcher = None
        self.context = None
        self.active = None       # the matching Rule
        self.error = None
        self.seen_apps = []    # recently active window classes, newest first
        self.seen_media = []   # recently playing media titles, newest first
        self._before = None  # the profile to go back to when a rule that switched profiles ends
        self._ours = None  # the profile that rule switched to
        self._waiting = False  # there's a profile to switch to or go back to, but the mouse isn't there
        self._gone_since = None  # when the active rule stopped matching (it ends after its grace)
        self._timer = QTimer(self, interval=TICK_MS)
        self._timer.timeout.connect(self._tick)

    def start(self):
        try:
            from ..context import ContextWatcher
        except ImportError as e:
            self.error = f"Can't watch apps and games: {e}"
            return
        self.watcher = ContextWatcher()
        self.watcher.start()
        self._timer.start()

    def stop(self):
        self._timer.stop()
        if self.watcher is not None:
            self.watcher.stop()

    # ------------------------------------------------------------ editing

    def save(self):
        settings.update(rules=[r.to_dict() for r in self.rules])
        self.changed.emit()

    def add(self, rule):
        self.rules.append(rule)
        self.save()

    def update(self, rule):
        self.rules = [rule if r.id == rule.id else r for r in self.rules]
        self.save()

    def remove(self, rule_id):
        self.rules = [r for r in self.rules if r.id != rule_id]
        self.save()

    def insert(self, rule, index):
        """Put a rule back at its place in the order (undoing a delete)."""
        self.rules.insert(min(max(index, 0), len(self.rules)), rule)
        self.save()

    def move(self, rule_id, step):
        i = next(n for n, r in enumerate(self.rules) if r.id == rule_id)
        j = min(max(i + step, 0), len(self.rules) - 1)
        self.rules.insert(j, self.rules.pop(i))
        self.save()

    # ------------------------------------------------------------ running

    def _tick(self):
        ctx = self.watcher.current()
        if ctx != self.context:
            self.context = ctx
            self._remember(self.seen_apps, ctx.app)
            for m in ctx.media:
                if m.status == "Playing":
                    self._remember(self.seen_media, m.title)
            self.changed.emit()
        rule = self._settled(rules.first_match(self.rules, ctx))
        if (rule.to_dict() if rule else None) != (self.active.to_dict() if self.active else None):
            self._switch(rule)
        elif self._waiting and self.state.connected:
            self._show_profile(rule)
        # Recomputed every tick, so e.g. "any game" follows the game that's running; while a rule
        # waits out its grace, it keeps the game it had (no flash of the fallback color)
        game, art = ctx.game, rules.art_for(rule, ctx)
        if self._gone_since is not None and self.live.override:  # waiting out the grace: as it was
            game = game or self.live.override.get("game")
            art = art or self.live.override.get("art")
        self.live.set_override(None if rule is None or not rule.lighting else {
            "lighting": rule.lighting, "color": rule.color, "period_ms": rule.period_ms,
            "game": game, "art": art, "name": rule.name})

    def _settled(self, rule):
        """The rule to apply: the one that matches, but the active one for its grace when
        nothing does (another rule matching takes over at once, and so does turning a rule off)."""
        active = self.active
        if rule is not None or active is None:
            self._gone_since = None
            return rule
        still_on = any(r.id == active.id and r.enabled for r in self.rules)
        now = time.monotonic()
        if self._gone_since is None:
            self._gone_since = now
        if still_on and now - self._gone_since < (MEDIA_GRACE_S if active.trigger == "media" else GRACE_S):
            current = next(r for r in self.rules if r.id == active.id)
            return current  # as it is now, should it have been edited meanwhile
        self._gone_since = None
        return None

    @staticmethod
    def _remember(seen, value, keep=12):
        if value:
            if value in seen:
                seen.remove(value)
            seen.insert(0, value)
            del seen[keep:]

    def target(self, rule):
        """The key of the profile a rule switches to, or None (also when it was deleted)."""
        if rule is None:
            return None
        if rule.profile:
            return rule.profile if self.state.computer_profile(rule.profile) is not None else None
        return rule.slot

    def _show_profile(self, rule):
        """Switch to the profile a rule wants, or back once none does."""
        s, target = self.state, self.target(rule)
        self._waiting = not s.connected and (target or self._before) is not None
        if not s.connected:
            return
        if target:
            if self._before is None:
                self._before = s.heading_key
            self._ours = target
            if s.heading_key != target:
                s.activate(target, remember=False)
        elif self._before is not None:
            # Go back, unless the user moved to another profile meanwhile
            if s.heading_key == self._ours:
                if isinstance(self._before, str) and s.computer_profile(self._before) is None:
                    s.leave_computer()  # it was deleted meanwhile
                else:
                    s.activate(self._before, remember=False)
            self._before = None

    def _switch(self, rule):
        before, self.active = self.active, rule
        s = self.state
        self._show_profile(rule)
        if rule:
            s.status.emit("ok", self.tr("Rule “{name}” is on").format(name=rule.name))
        elif before:
            s.status.emit("info", self.tr("Rule “{name}” ended").format(name=before.name))
        self.changed.emit()
