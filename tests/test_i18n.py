"""Tests for internationalization (i18n) and translations."""

from unittest.mock import MagicMock
from PySide6.QtWidgets import QApplication

from g502hub import settings
from g502hub.gui import i18n, labels
from g502hub.gui.i18n import AVAILABLE_LANGUAGES, reset_translation, setup_translation
from g502hub.gui.pages import settings as settings_page
from g502hub.gui.pages.about import AboutPage
from g502hub.gui.pages.scripts import ScriptsPage
from g502hub.gui.pages.settings import SettingsPage
from g502hub.onboard import MouseButton


def test_available_languages():
    assert "auto" in AVAILABLE_LANGUAGES
    assert "zh_CN" in AVAILABLE_LANGUAGES
    assert "en_US" in AVAILABLE_LANGUAGES


def test_chinese_translation_loading():
    app = QApplication.instance() or QApplication([])
    try:
        effective = setup_translation(app, "zh_CN")
        assert effective == "zh_CN"

        # Test labels and bindings
        assert labels.button_name(0) == "G1 · 左键单击"
        assert labels.binding(MouseButton(0x0001), None) == "左键单击"
        assert labels.effect_label(0x01) == "常亮"

        # Test sample widget/page translation
        args = (MagicMock(), MagicMock(), MagicMock())
        about = AboutPage(*args)
        assert about.title == "关于"
        settings_page = SettingsPage(*args)
        assert settings_page.title == "系统设置"
        lua_mock = MagicMock(available=True, running=False, error=None, keyboard_error=None)
        lua_mock.get.return_value = MagicMock(enabled=False, source="")
        lua_mock.log_tail.return_value = []
        scripts_page = ScriptsPage(*args, lua_mock)
        assert scripts_page.title == "Lua 脚本"
        assert scripts_page.enable_chk.text() == "为此配置槽位启用 Lua 脚本"
        assert scripts_page.import_btn.text() == "导入脚本（.lua / .xml）…"

        from g502hub.gui.app import Placeholder
        placeholder = Placeholder()
        assert placeholder.title.text() == "请连接你的 G502 鼠标"
        assert placeholder.detail.text() == "正在寻找鼠标设备…"
    finally:
        reset_translation(app)


def test_english_fallback():
    app = QApplication.instance() or QApplication([])
    try:
        effective = setup_translation(app, "en_US")
        assert effective == "en_US"

        assert labels.button_name(0) == "G1 · Left click"
        assert labels.binding(MouseButton(0x0001), None) == "Left click"
        assert labels.effect_label(0x01) == "Fixed"

        args = (MagicMock(), MagicMock(), MagicMock())
        about = AboutPage(*args)
        assert about.title == "ABOUT"
        lua_mock = MagicMock(available=True, running=False, error=None, keyboard_error=None)
        lua_mock.get.return_value = MagicMock(enabled=False, source="")
        lua_mock.log_tail.return_value = []
        scripts_page = ScriptsPage(*args, lua_mock)
        assert scripts_page.title == "SCRIPTS"
        assert scripts_page.enable_chk.text() == "Enable Lua script for this profile"
        assert scripts_page.import_btn.text() == "Import from .lua / .xml…"

        from g502hub.gui.app import Placeholder
        placeholder = Placeholder()
        assert placeholder.title.text() == "Connect your G502"
        assert placeholder.detail.text() == "Looking for the mouse…"
    finally:
        reset_translation(app)


def test_picking_another_language_offers_a_restart(monkeypatch, tmp_path):
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(settings, "PATH", tmp_path / "settings.json")
    monkeypatch.setattr(i18n, "detect_system_language", lambda: "en_US")
    box = MagicMock(StandardButton=settings_page.QMessageBox.StandardButton)
    monkeypatch.setattr(settings_page, "QMessageBox", box)
    page = SettingsPage(MagicMock(), MagicMock(), MagicMock())
    page.restart_app = MagicMock()

    def pick(code, answer=None):
        box.question.reset_mock()
        box.question.return_value = answer
        page.lang_box.setCurrentIndex(page.lang_box.findData(code))
        return box.question.called

    assert page.lang_hint.isHidden()
    assert not pick("en_US")  # what "System Default" already shows here
    assert page.lang_hint.isHidden()
    assert pick("zh_CN", box.StandardButton.No)
    assert not page.lang_hint.isHidden() and not page.restart_app.called
    assert not pick("auto")
    assert page.lang_hint.isHidden()
    assert pick("zh_CN", box.StandardButton.Yes)
    page.restart_app.assert_called_once()
    assert settings.load()["language"] == "zh_CN"


def _messages(ts):
    import xml.etree.ElementTree as ET
    for ctx in ET.parse(ts).getroot().iter("context"):
        for m in ctx.iter("message"):
            yield ctx.find("name").text, m.find("source").text, m.find("translation")


def test_every_language_is_complete_and_keeps_placeholders():
    import re
    for code in AVAILABLE_LANGUAGES:
        if code in ("auto", "en_US"):
            continue
        ts = i18n.TRANSLATIONS_DIR / f"{code}.ts"
        assert ts.exists() and ts.with_suffix(".qm").exists(), f"{code}: run tools/update-translations.sh"
        for context, source, tr in _messages(ts):
            assert tr.get("type") != "unfinished" and (tr.text or "").strip(), f"{code}: {context}: {source!r}"
            assert sorted(re.findall(r"\{[a-z_]*\}", source)) == sorted(re.findall(r"\{[a-z_]*\}", tr.text)), \
                f"{code}: {context}: placeholders changed in {tr.text!r}"


def test_arabic_is_laid_out_right_to_left():
    from PySide6.QtCore import Qt
    app = QApplication.instance() or QApplication([])
    try:
        setup_translation(app, "ar")
        assert app.layoutDirection() == Qt.LayoutDirection.RightToLeft
        setup_translation(app, "fr")
        assert app.layoutDirection() == Qt.LayoutDirection.LeftToRight
        assert labels.button_name(0).startswith("G1 · ")
    finally:
        reset_translation(app)
        setup_translation(app, "en_US")


def test_system_default_says_which_language_it_is(monkeypatch, tmp_path):
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(settings, "PATH", tmp_path / "settings.json")
    monkeypatch.setattr(settings_page, "detect_system_language", lambda: "fr")
    page = SettingsPage(MagicMock(), MagicMock(), MagicMock())
    assert page.lang_box.itemText(page.lang_box.findData("auto")) == "System default (Français)"
    assert page.lang_box.itemText(page.lang_box.findData("de")) == "Deutsch"
