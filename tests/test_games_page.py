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
    engine.watcher.errors, engine.watcher.only_on_plasma, engine.watcher.no_dbus_fast = {}, False, False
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


def test_it_says_when_this_desktop_hides_its_windows(app):
    page, engine = page_with([], context.Context(app="", title="", pid=None, game=None, media=()))
    engine.watcher.errors = {"kwin": "RuntimeError: org.freedesktop.DBus.Error.ServiceUnknown: no org.kde.KWin"}
    engine.watcher.only_on_plasma = True
    page.refresh()
    assert "KDE Plasma" in page.now.text() and "ServiceUnknown" not in page.now.text()
    for trigger in ("app", "title", "media", "game"):
        page.edit(Rule("New", trigger, "any"), new=True)
        assert ("KDE Plasma" in page.value_hint.text()) == (trigger in ("app", "title"))
    engine.watcher.errors, engine.watcher.only_on_plasma = {"kwin": "RuntimeError: KWin refused"}, False
    page.refresh()
    assert "KWin refused" in page.now.text()  # on Plasma, what really went wrong


def test_it_says_how_to_get_dbus_fast(app):
    page, engine = page_with([], context.Context(app="", title="", pid=None, game=None, media=()))
    engine.watcher.errors = {"dbus": "ModuleNotFoundError: No module named 'dbus_fast'"}
    engine.watcher.no_dbus_fast = True
    page.refresh()
    package = "python-dbus-fast".replace("-", "\u2011")  # hyphens that don't break the name over two lines
    assert package in page.now.text() and "ModuleNotFoundError" not in page.now.text()
    for trigger in ("app", "title", "media", "game"):
        page.edit(Rule("New", trigger, "any"), new=True)
        assert (package in page.value_hint.text()) == (trigger != "game")  # Steam's are found without
    engine.watcher.errors, engine.watcher.no_dbus_fast = {"dbus": "ConnectionRefusedError: no bus"}, False
    page.refresh()
    assert "no bus" in page.now.text()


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


def test_right_now_shows_the_picture_of_what_plays(app, tmp_path):
    from PySide6.QtGui import QColor, QIcon, QImage
    from g502hub.gui.pages.games import Cover, app_icon
    art = QImage(120, 90, QImage.Format.Format_RGB32)
    art.fill(QColor("#22aa66"))
    path = tmp_path / "artwork.png"
    art.save(str(path))
    cover = Cover()
    cover.show_art(f"file://{path}")
    assert cover.image is not None and not cover.grab().isNull()
    cover.show_art(str(path))  # a plain path works too
    assert cover.image is not None
    icon = QIcon(str(path))
    cover.show_art("", icon)  # no picture: the player's icon on a tile
    assert cover.image is None and cover.icon is icon
    cover.show_art(f"file://{tmp_path}/gone.png", icon)  # a picture that's gone: the icon still
    assert cover.image is None and cover.icon is icon
    cover.show_icon(None)  # nothing at all: the colored tile
    assert cover.image is None and cover.icon is None and not cover.grab().isNull()
    assert app_icon("") is None


def test_right_now_takes_the_cover_of_whats_playing(app, tmp_path):
    from PySide6.QtGui import QColor, QImage
    art = QImage(64, 64, QImage.Format.Format_RGB32)
    art.fill(QColor("#ff0000"))
    art.save(str(tmp_path / "a.png"))
    ctx = context.Context(app="firefox", title="Song - YouTube", pid=None, game=None, media=(context.Media(
        player="x", identity="Firefox", title="Song", artist="", album="", url="", status="Playing",
        art=f"file://{tmp_path}/a.png"),))
    page, _ = page_with([], ctx, None)
    assert page.cover.image is not None and not page.cover.isHidden()
