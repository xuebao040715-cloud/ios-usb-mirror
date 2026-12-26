"""Crisp Lucide-style linear SVG icons rendered at high DPI for PySide6."""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer


_SVG_PATHS: dict[str, str] = {
    "home": (
        '<path d="M3 10.5L12 3l9 7.5"/>'
        '<path d="M5 9.5V19a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V9.5"/>'
    ),
    "switcher": (
        '<rect x="6" y="4" width="12" height="16" rx="2.5"/>'
        '<path d="M3 7v10"/>'
        '<path d="M21 7v10"/>'
    ),
    "camera": (
        '<path d="M4 8a2 2 0 0 1 2-2h2.2l1.3-2h5l1.3 2H18a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8z"/>'
        '<circle cx="12" cy="13" r="3.5"/>'
    ),
    "keyboard": (
        '<rect x="2.5" y="5.5" width="19" height="13" rx="2.5"/>'
        '<path d="M6.5 9.5h.01M10 9.5h.01M13.5 9.5h.01M17 9.5h.01"/>'
        '<path d="M7.5 13h.01M11 13h.01M14.5 13h.01"/>'
        '<path d="M8 16h8"/>'
    ),
    "more": (
        '<circle cx="6" cy="12" r="1.4" fill="currentColor" stroke="none"/>'
        '<circle cx="12" cy="12" r="1.4" fill="currentColor" stroke="none"/>'
        '<circle cx="18" cy="12" r="1.4" fill="currentColor" stroke="none"/>'
    ),
    "inspector": (
        '<rect x="3" y="4" width="18" height="16" rx="2.5"/>'
        '<path d="M15 4v16"/>'
    ),
    "info": (
        '<circle cx="12" cy="12" r="9"/>'
        '<path d="M12 16v-4.2"/>'
        '<circle cx="12" cy="8.2" r="0.8" fill="currentColor" stroke="none"/>'
    ),
    "smartphone": (
        '<rect x="6" y="2.5" width="12" height="19" rx="3"/>'
        '<path d="M10.5 5.5h3"/>'
        '<path d="M11 18.5h2"/>'
    ),
    "refresh": (
        '<path d="M20 12a8 8 0 1 1-2.34-5.66L20 8.5"/>'
        '<path d="M20 3.5v5h-5"/>'
    ),
    "clipboard": (
        '<rect x="8" y="3" width="8" height="3.5" rx="1"/>'
        '<path d="M16 4.75h2a2 2 0 0 1 2 2V19a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6.75a2 2 0 0 1 2-2h2"/>'
    ),
    "send": (
        '<path d="M21 3L10 14"/>'
        '<path d="M21 3l-6.5 18-3.8-7.7L3 9.5 21 3z"/>'
    ),
    "chevron-right": '<path d="M9 6l6 6-6 6"/>',
    "chevron-down": '<path d="M6 9l6 6 6-6"/>',
    "lock": (
        '<rect x="5" y="11" width="14" height="10" rx="2"/>'
        '<path d="M8 11V7.5a4 4 0 0 1 8 0V11"/>'
    ),
    "volume-up": (
        '<path d="M11 5L6 9H3v6h3l5 4V5z"/>'
        '<path d="M15.5 9.5a3.5 3.5 0 0 1 0 5"/>'
        '<path d="M18.2 7a7 7 0 0 1 0 10"/>'
    ),
    "volume-down": (
        '<path d="M11 5L6 9H3v6h3l5 4V5z"/>'
        '<path d="M15.5 9.5a3.5 3.5 0 0 1 0 5"/>'
    ),
    "arrow-left": (
        '<path d="M15 18l-6-6 6-6"/>'
    ),
    "power": (
        '<path d="M12 3v8"/>'
        '<path d="M17.66 6.34a8 8 0 1 1-11.32 0"/>'
    ),
}


def make_svg_pixmap(
    name: str,
    color: str = "#F5F5F7",
    size: int = 18,
    stroke_width: float = 1.7,
    dpr: float = 2.0,
) -> QPixmap:
    """Render a crisp Lucide-style linear SVG icon into a high-DPI QPixmap."""
    body = _SVG_PATHS.get(name, "")
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" '
        f'fill="none" stroke="{color}" stroke-width="{stroke_width}" '
        f'stroke-linecap="round" stroke-linejoin="round" color="{color}">'
        f"{body}</svg>"
    )
    px_size = int(round(size * dpr))
    pixmap = QPixmap(QSize(px_size, px_size))
    pixmap.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(dpr)
    return pixmap


def make_icon(
    name: str,
    color: str = "#E5E5EA",
    active_color: str = "#0A84FF",
    disabled_color: str = "#48484A",
    size: int = 18,
    stroke_width: float = 1.7,
) -> QIcon:
    """Build a multi-state QIcon (normal, active/checked, disabled)."""
    icon = QIcon()
    icon.addPixmap(make_svg_pixmap(name, color, size, stroke_width), QIcon.Mode.Normal, QIcon.State.Off)
    icon.addPixmap(make_svg_pixmap(name, active_color, size, stroke_width), QIcon.Mode.Normal, QIcon.State.On)
    icon.addPixmap(make_svg_pixmap(name, active_color, size, stroke_width), QIcon.Mode.Active, QIcon.State.On)
    icon.addPixmap(make_svg_pixmap(name, disabled_color, size, stroke_width), QIcon.Mode.Disabled, QIcon.State.Off)
    return icon


def make_app_icon() -> QIcon:
    """Build a minimalist dark Apple-style monochrome app icon (replaces default Qt icon)."""
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
        '<rect x="4" y="4" width="56" height="56" rx="15" fill="#2C2C2E" stroke="#3A3A3C" stroke-width="2"/>'
        '<rect x="20" y="13" width="24" height="38" rx="5.5" fill="none" stroke="#F5F5F7" stroke-width="2.6"/>'
        '<line x1="28" y1="18.5" x2="36" y2="18.5" stroke="#98989D" stroke-width="2.2" stroke-linecap="round"/>'
        '<line x1="28.5" y1="45.5" x2="35.5" y2="45.5" stroke="#98989D" stroke-width="2" stroke-linecap="round"/>'
        "</svg>"
    )
    icon = QIcon()
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    for sz in (16, 24, 32, 48, 64):
        pm = QPixmap(QSize(sz, sz))
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        renderer.render(p)
        p.end()
        icon.addPixmap(pm)
    return icon
