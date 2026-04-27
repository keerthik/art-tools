"""Verify the application icon is wired up and loadable as a QIcon."""

from main import ICON_PATH, _load_app_icon


def test_icon_path_exists():
    assert ICON_PATH.is_file(), f"missing app icon: {ICON_PATH}"


def test_load_app_icon_returns_non_null(qapp):
    icon = _load_app_icon()
    assert not icon.isNull()
    # SVG is scalable; QIcon should produce a non-empty pixmap at a typical
    # taskbar/dock size.
    pixmap = icon.pixmap(64, 64)
    assert not pixmap.isNull()
    assert pixmap.width() > 0 and pixmap.height() > 0
