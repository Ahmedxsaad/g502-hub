"""The Games & apps page: what's happening now, rule cards, the editor."""

from unittest.mock import MagicMock

import pytest

pytest.importorskip("PySide6")
import shiboken6  # noqa: E402
from PySide6.QtCore import QEvent  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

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


# ------------------------------------------------------------ lists that are filled again and again

def left_over(layout, fill, times=5):
    """Fill a layout again and again. What's still there of what it held before each time: the layout's
    own item for each widget, and the widgets."""
    items, rows = [], []
    for _ in range(times):
        here = [layout.itemAt(i) for i in range(layout.count())]
        assert here
        items += here
        rows += [item.widget() for item in here]
        fill()
        assert all(shiboken6.isValid(row) for row in rows[-len(here):])  # not under a click it's still handling
        QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    return sum(map(shiboken6.isValid, items)), sum(map(shiboken6.isValid, rows))


def test_the_rules_shown_again_leave_nothing_of_the_old_ones(app):
    """The cards are made again whenever another window comes to the front, for as long as the app runs."""
    page, engine = page_with([Rule(f"Rule {n}", "app", f"app{n}", slot=1) for n in range(10)])
    assert left_over(page.rule_list, page._show_rules) == (0, 0)
    assert page.rule_list.count() == len(page.panel.findChildren(RuleCard)) == 10
    engine.rules = []
    page._show_rules()
    assert left_over(page.rule_list, page._show_rules) == (0, 0)  # the line that says there are none


def test_the_other_pages_lists_leave_nothing_either(app, monkeypatch, tmp_path):
    from types import SimpleNamespace
    from g502hub import lightsync_bridge
    from g502hub.gui.pages import computer_profiles
    from g502hub.gui.pages.about import AboutPage
    from g502hub.gui.pages.assignments import AssignmentsPage
    from g502hub.gui.pages.macros import MacrosPage
    from g502hub.gui.pages.settings import SettingsPage
    from g502hub.gui.updates import Release, Updates
    from g502hub.keylabels import KeyLabels
    from g502hub.macros import Macro
    from g502hub.onboard import Key, Unassigned
    monkeypatch.setattr(lightsync_bridge, "steam_prefixes", lambda: [("570", "Dota 2", tmp_path)])
    state = MagicMock(positions=tuple(range(11)), firmware=[], active_key=1)
    state.profile.return_value = SimpleNamespace(buttons=[Key(0x01, 0x06)] * 11, gshift=[Unassigned()] * 11)
    engine = MagicMock(macros=[Macro("Copy", []), Macro("Paste", [])], toggle_on=lambda *a: None,
                       macro_on=lambda *a: None)
    list_of = MacrosPage(state, MagicMock(), KeyLabels(), engine)
    list_of.refresh()
    assert left_over(list_of.list_col, list_of.refresh) == (0, 0) and list_of.list_col.count() == 2
    buttons = AssignmentsPage(state, MagicMock(), KeyLabels(), engine)
    buttons.refresh()  # Ctrl+C: "Copy", and its keys under it
    keys = buttons.detail_keys.layout()
    assert left_over(keys, buttons.refresh) == (0, 0) and keys.count() == 1
    updates = Updates()
    updates.latest = Release("99.0.0", "https://example.invalid/release", ("Faster", "Quieter"))
    about = AboutPage(state, MagicMock(), MagicMock(), updates)
    about.refresh()
    facts = about.info.count()
    assert left_over(about.info, about.refresh) == (0, 0) and about.info.count() == facts > 2
    assert left_over(about.notes, about._show_updates) == (0, 0) and about.notes.count() == 2
    prefs = SettingsPage(state, MagicMock(), MagicMock())
    prefs._show_bridge()
    assert left_over(prefs.bridge_col, prefs._show_bridge) == (0, 0) and prefs.bridge_col.count() >= 1
    grid = computer_profiles.CardGrid()  # the cards stay, and move to other columns
    cards = [QLabel(str(n)) for n in range(6)]
    grid.resize(600, 400)
    grid.show_cards(cards)
    places = [grid.grid.itemAt(i) for i in range(6)]
    grid.resize(900, 400)
    grid._place()
    assert grid.columns == 3 and not any(map(shiboken6.isValid, places)) and all(map(shiboken6.isValid, cards))
    assert [grid.grid.itemAtPosition(n // 3, n % 3).widget() for n in range(6)] == cards


def test_emptying_a_layout_leaves_its_stretch(app):
    from PySide6.QtWidgets import QHBoxLayout, QWidget
    from g502hub.gui.widgets import clear_layout
    host = QWidget()
    row = QHBoxLayout(host)
    for n in range(3):
        row.addWidget(QLabel(str(n)))
        row.addStretch()
    clear_layout(row)
    QApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    assert row.count() == 3 and not host.findChildren(QLabel)
    clear_layout(row)  # with nothing in it
