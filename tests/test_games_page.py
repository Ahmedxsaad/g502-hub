"""The Games & apps page: what's happening now, rule cards, the editor."""

from unittest.mock import MagicMock

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication  # noqa: E402

from g502hub import context  # noqa: E402
from g502hub.gui.pages.games import GamesPage, RuleCard  # noqa: E402
from g502hub.rules import Rule  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def page_with(rules, ctx=None, active=None):
    engine = MagicMock(seen_media=[], seen_apps=[], rules=rules, error=None, context=ctx, active=active)
    engine.watcher.errors = {}
    state = MagicMock(connected=True, zones=[1, 2], profiles=[MagicMock()] * 5)
    page = GamesPage(state, MagicMock(), MagicMock(), engine)
    page.refresh()
    return page, engine


def test_right_now_names_whats_playing_once(app):
    youtube = Rule("YouTube", "media", "youtube", lighting="color", color="#ff1e1e")
    ctx = context.Context(app="firefox", title="Song - YouTube", pid=None, game=None, media=(context.Media(
        player="x", identity="Firefox", title="Song", artist="", album="", url="", status="Playing"),))
    page, _ = page_with([youtube], ctx, youtube)
    assert page.now_title.text() == "Song"
    assert page.now.text().splitlines() == ["Playing in Firefox · YouTube"]  # where, then the rule on it


def test_a_rule_card_opens_its_rule_and_the_editor_can_delete_it(app):
    rule = Rule("Anime", "media", "one piece", lighting="breathing", color="#ff8a00")
    page, engine = page_with([rule])
    card = next(page.rule_list.itemAt(i).widget() for i in range(page.rule_list.count())
                if isinstance(page.rule_list.itemAt(i).widget(), RuleCard))
    from PySide6.QtCore import QPointF, Qt, QEvent
    from PySide6.QtGui import QMouseEvent
    card.mouseReleaseEvent(QMouseEvent(QEvent.Type.MouseButtonRelease, QPointF(5, 5), QPointF(5, 5),
                                       Qt.MouseButton.LeftButton, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
    assert page.pages.currentIndex() == 1 and page.name.text() == "Anime" and not page.delete_btn.isHidden()
    page.delete_btn.click()
    engine.remove.assert_called_once_with(rule.id)
    assert page.pages.currentIndex() == 0


def test_a_new_rule_has_nothing_to_delete(app):
    page, _ = page_with([])
    page.edit(Rule("New rule", "media", ""), new=True)
    assert page.delete_btn.isHidden()


def test_rules_are_described_in_the_window_language(app):
    from g502hub.gui import labels
    from g502hub.rules import ANY_GAME, Rule
    assert labels.rule_trigger(Rule("a", "game", ANY_GAME)) == "While any game is running"
    assert labels.rule_trigger(Rule("a", "game", "570"), {"570": "Dota 2"}) == "While Dota 2 is running"
    assert labels.rule_trigger(Rule("a", "game", "42")) == "While Steam app 42 is running"
    assert labels.rule_trigger(Rule("a", "media", "youtube")) == "While playing media contains “youtube”"
    assert labels.rule_action(Rule("a", "media", "x", lighting="color", color="#ff0000", slot=2)) == \
        "Color #ff0000, profile slot 2"
    assert labels.rule_action(Rule("a", "media", "x", slot=3)) == "Profile slot 3"
    assert labels.rule_action(Rule("a", "media", "x", lighting="audio")) == "Audio visualizer"
    assert labels.rule_action(Rule("a", "media", "x")) == "Nothing yet"
