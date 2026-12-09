"""Shortcuts that keep the app light must not change what it shows or finds."""

import numpy as np
import pytest

pytest.importorskip("PySide6")
from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication, QWidget

from g502hub.gui import mouse_view, photo, system, widgets
from g502hub.onboard import LedEffect


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def full_image_prepare(image):
    """photo.PhotoSkin._prepare as it was: every pixel of the photo worked on."""
    w, h = image.width(), image.height()
    px = np.frombuffer(image.constBits(), np.uint8).reshape(h, image.bytesPerLine() // 4, 4)[:, :w]
    bgr = px[..., :3].astype(np.float32) / 255
    mx, mn = bgr.max(-1), bgr.min(-1)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1e-6), 0)
    blue = bgr[..., 0] - np.maximum(bgr[..., 1], bgr[..., 2]) * 0.55
    strength = np.clip((sat - 0.18) / 0.35, 0, 1) * np.clip((mx - 0.08) / 0.3, 0, 1) * (blue > 0.05)
    base, alphas = px.copy(), {}
    for zone, (rect, _, _) in photo.HERO_PHOTO.leds.items():
        sl = (slice(rect.top(), rect.bottom() + 1), slice(rect.left(), rect.right() + 1))
        s = strength[sl]
        off = (mx[sl] * 0.28 + 0.05)[..., None] * np.array([1.0, 0.98, 0.94], np.float32)
        base[sl][..., :3] = ((bgr[sl] * (1 - s[..., None]) + off * s[..., None]) * 255).astype(np.uint8)
        shade = 0.55 + 0.45 * mx[sl] / max(float(mx[sl].max()), 1e-6)
        alphas[zone] = (np.clip(s * shade, 0, 1) * 255).astype(np.uint8)
    return base, alphas


def test_the_photo_is_prepared_only_where_the_lights_are(app):
    rng = np.random.default_rng(502)
    w, h = photo.HERO_PHOTO.size
    px = rng.integers(0, 256, (h, w, 4), np.uint8)
    px[..., 3] = 255
    px[500:820, 100:320, 0] = 250  # bright saturated blue around both LED areas, like lit LEDs
    image = QImage(px.tobytes(), w, h, w * 4, QImage.Format.Format_ARGB32).copy()
    base, masks = photo.PhotoSkin()._prepare(image)
    want_base, want_alphas = full_image_prepare(image)
    got = np.frombuffer(base.constBits(), np.uint8).reshape(h, w, 4)
    assert np.array_equal(got, want_base)
    for zone, mask in masks.items():
        a = np.frombuffer(mask.constBits(), np.uint8).reshape(mask.height(), mask.bytesPerLine() // 4, 4)
        assert np.array_equal(a[:, :mask.width(), 3], want_alphas[zone])
    assert any(alpha.any() for alpha in want_alphas.values())  # the test image did light some up


def test_color_pickers_share_one_drawn_wheel(app):
    a, b = widgets._HueSatWheel(), widgets._HueSatWheel()
    assert a._image.cacheKey() == b._image.cacheKey()


def test_process_running_reads_proc(tmp_path):
    for pid, comm in ((1, "systemd"), (40, "ratbagd"), (41, "a-very-long-process-name")):
        (tmp_path / str(pid)).mkdir()
        (tmp_path / str(pid) / "comm").write_text(comm[:15] + "\n")
    (tmp_path / "self").mkdir()
    assert system.process_running("ratbagd", proc=str(tmp_path))
    assert system.process_running("a-very-long-process-name", proc=str(tmp_path))  # comm keeps 15 chars
    assert not system.process_running("piper", proc=str(tmp_path))
    assert not system.process_running("ratbagd", proc=str(tmp_path / "missing"))


def test_led_animation_repaints_only_the_lights(app, monkeypatch):
    monkeypatch.setattr(mouse_view, "load_image", lambda *a: QImage(618, 1110, QImage.Format.Format_ARGB32))
    parent = QWidget()
    view = mouse_view.MouseView(parent)
    view.resize(780, 736)
    try:
        parent.show()
        view.set_leds({0: LedEffect(0x03, period_ms=4000), 1: LedEffect(0x0A, (255, 0, 80), 3000)})
        app.processEvents()
        updated = []
        monkeypatch.setattr(view, "update", lambda *a: updated.append(a))
        view._timer.timeout.emit()
        assert len(updated) == 2 and all(len(a) == 1 and isinstance(a[0], QRect) for a in updated)
        area = sum(r.width() * r.height() for (r,) in updated)
        assert 0 < area < view.width() * view.height() / 10
        view.set_live({0: Qt.GlobalColor.red})  # live colors too
        assert len(updated) == 4
    finally:
        parent.close()


def test_the_backdrop_is_drawn_once_per_size(app, monkeypatch):
    monkeypatch.setattr(mouse_view, "load_image", lambda *a: QImage(618, 1110, QImage.Format.Format_ARGB32))
    view = mouse_view.MouseView()
    view.resize(780, 736)
    first = view._backdrop_pixmap()
    view.grab()
    assert view._backdrop_pixmap() is first
    view.resize(500, 640)
    resized = view._backdrop_pixmap()
    assert resized is not first and resized.width() == round(500 * view.devicePixelRatioF())
    view.skin.message = "Getting the picture…"
    view.skin.base = None  # not downloaded yet: the message is part of the backdrop
    assert view._backdrop_pixmap() is not resized
