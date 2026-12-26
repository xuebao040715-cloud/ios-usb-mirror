"""Apple iPhone-Mirroring inspired display bezel with Dynamic Island & minimal empty overlay."""

from __future__ import annotations

import math
import time
from typing import Optional

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QImage,
    QKeyEvent,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPen,
    QWheelEvent,
)
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ui.icons import make_svg_pixmap


def classify_iphone_cutout(product_type: str) -> str:
    """Classify iPhone display top cutout style: 'island', 'notch', or 'none'."""
    pt = (product_type or "").strip()
    if not pt.startswith("iPhone"):
        return "island"
    # Home-button iPhones (SE 2/3, iPhone 8 and older)
    if pt in ("iPhone12,8", "iPhone14,6"):
        return "none"
    try:
        major_s, minor_s = pt[len("iPhone") :].split(",", 1)
        major, minor = int(major_s), int(minor_s)
    except Exception:
        return "island"
    if major <= 9 or (major == 10 and minor in (1, 2, 4, 5)):
        return "none"
    # iPhone X / XS / XR / 11 / 12 / 13 / 14 (non-Pro) -> Notch
    if major <= 14:
        return "notch"
    # iPhone 14 Pro (15,2 / 15,3) and iPhone 15 / 16 / 17+ -> Dynamic Island
    return "island"


class ScreenWidget(QWidget):
    """Renders live iPhone frames in a realistic Apple bezel, plus minimal empty-state overlay."""

    tap_requested = Signal(float, float, int, int)
    long_press_requested = Signal(float, float, int, int, int)
    swipe_requested = Signal(float, float, float, float, int, int, int)
    scroll_requested = Signal(float, float, int, int, int)
    back_requested = Signal(int, int)
    key_text_requested = Signal(str)
    paste_requested = Signal(str)

    # Empty-state overlay user actions
    connect_clicked = Signal()
    demo_clicked = Signal()
    guide_clicked = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.setMinimumSize(280, 520)

        self._frame: Optional[QImage] = None
        self._display_rect = QRect()
        self._cutout_style: str = "island"  # "island" | "notch" | "none"

        # Mouse gesture tracking
        self._pressing = False
        self._press_pos = QPointF()
        self._curr_pos = QPointF()
        self._press_time = 0.0
        self._drag_points: list[QPointF] = []

        # Visual feedback (subtle Apple-blue touch ripples)
        self._ripples: list[tuple[QPointF, float]] = []
        self._anim_timer = QTimer(self)
        self._anim_timer.setInterval(18)
        self._anim_timer.timeout.connect(self._tick_animations)

        self._last_scroll_ts = 0.0

        # Minimal centered empty-state overlay widget inside the phone bezel
        self._build_empty_overlay()

    def _build_empty_overlay(self) -> None:
        self._overlay = QWidget(self)
        self._overlay.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._overlay.setStyleSheet("background: transparent;")

        lay = QVBoxLayout(self._overlay)
        lay.setContentsMargins(24, 56, 24, 24)
        lay.setSpacing(12)
        lay.addStretch(2)

        # Clean linear iPhone icon inside subtle circular badge
        self._empty_icon = QLabel(self._overlay)
        self._empty_icon.setFixedSize(64, 64)
        self._empty_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_icon.setStyleSheet(
            "background-color: rgba(255, 255, 255, 0.07); border-radius: 32px;"
        )
        self._empty_icon.setPixmap(make_svg_pixmap("smartphone", color="#F5F5F7", size=30, stroke_width=1.5))
        lay.addWidget(self._empty_icon, alignment=Qt.AlignmentFlag.AlignCenter)

        lay.addSpacing(4)

        self._empty_title = QLabel("连接你的 iPhone", self._overlay)
        self._empty_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_title.setStyleSheet(
            "color: #F5F5F7; font-size: 18px; font-weight: 600; background: transparent;"
        )
        lay.addWidget(self._empty_title)

        self._empty_subtitle = QLabel("用数据线连接，然后在手机上轻点“信任”", self._overlay)
        self._empty_subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_subtitle.setWordWrap(True)
        self._empty_subtitle.setStyleSheet(
            "color: #98989D; font-size: 13px; line-height: 1.5; background: transparent;"
        )
        lay.addWidget(self._empty_subtitle)

        lay.addSpacing(12)

        self._empty_connect_btn = QPushButton("连接", self._overlay)
        self._empty_connect_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._empty_connect_btn.setFixedHeight(38)
        self._empty_connect_btn.setMinimumWidth(148)
        self._empty_connect_btn.setStyleSheet(
            """
            QPushButton {
                background-color: #0A84FF;
                color: #FFFFFF;
                border: none;
                border-radius: 19px;
                padding: 0 28px;
                font-size: 14px;
                font-weight: 600;
            }
            QPushButton:hover { background-color: #2997FF; }
            QPushButton:pressed { background-color: #0071E3; }
            QPushButton:disabled {
                background-color: #2C2C2E;
                color: #8E8E93;
            }
            """
        )
        self._empty_connect_btn.clicked.connect(self.connect_clicked.emit)
        lay.addWidget(self._empty_connect_btn, alignment=Qt.AlignmentFlag.AlignCenter)

        lay.addStretch(2)

        # Subtle bottom links: 演示模式 · 配置指南
        links_row = QHBoxLayout()
        links_row.setSpacing(6)
        links_row.setAlignment(Qt.AlignmentFlag.AlignCenter)

        link_style = """
            QPushButton {
                background: transparent;
                color: #98989D;
                border: none;
                padding: 4px 6px;
                font-size: 12px;
                font-weight: 500;
            }
            QPushButton:hover { color: #0A84FF; }
        """
        self._demo_link = QPushButton("演示模式", self._overlay)
        self._demo_link.setCursor(Qt.CursorShape.PointingHandCursor)
        self._demo_link.setStyleSheet(link_style)
        self._demo_link.clicked.connect(self.demo_clicked.emit)

        sep = QLabel("·", self._overlay)
        sep.setStyleSheet("color: #48484A; font-size: 12px; background: transparent;")

        self._guide_link = QPushButton("配置指南", self._overlay)
        self._guide_link.setCursor(Qt.CursorShape.PointingHandCursor)
        self._guide_link.setStyleSheet(link_style)
        self._guide_link.clicked.connect(self.guide_clicked.emit)

        links_row.addWidget(self._demo_link)
        links_row.addWidget(sep)
        links_row.addWidget(self._guide_link)
        lay.addLayout(links_row)

    def set_device_product_type(self, product_type: str) -> None:
        """Adapt screen corner radius & top cutout (notch / Dynamic Island / none) to real iPhone model."""
        self._cutout_style = classify_iphone_cutout(product_type)
        self.update()

    def set_empty_state(
        self,
        title: str = "连接你的 iPhone",
        subtitle: str = "用数据线连接，然后在手机上轻点“信任”",
        button_text: str = "连接",
        button_enabled: bool = True,
    ) -> None:
        self._empty_title.setText(title)
        self._empty_subtitle.setText(subtitle)
        self._empty_connect_btn.setText(button_text)
        self._empty_connect_btn.setEnabled(button_enabled)

    @property
    def current_frame(self) -> Optional[QImage]:
        return self._frame

    @property
    def frame_size(self) -> tuple[int, int]:
        if self._frame is None or self._frame.isNull():
            return (0, 0)
        return (self._frame.width(), self._frame.height())

    def set_frame(self, image: QImage) -> None:
        self._frame = image
        if self._overlay.isVisible():
            self._overlay.hide()
        self.update()

    def clear_frame(self) -> None:
        self._frame = None
        self._overlay.show()
        self._sync_overlay_geometry()
        self.update()

    def _compute_display_rect(self) -> QRect:
        # Tight, equal visual margins around outer phone bezel (left = right = bottom)
        pad = 10
        avail_w = max(1, self.width() - pad * 2)
        avail_h = max(1, self.height() - pad * 2)

        if self._frame is not None and not self._frame.isNull():
            fw, fh = self._frame.width(), self._frame.height()
        else:
            fw, fh = 390, 844

        scale = min(avail_w / fw, avail_h / fh)
        dw = max(1, int(round(fw * scale)))
        dh = max(1, int(round(fh * scale)))
        dx = (self.width() - dw) // 2
        dy = (self.height() - dh) // 2
        return QRect(dx, dy, dw, dh)

    def _sync_overlay_geometry(self) -> None:
        self._display_rect = self._compute_display_rect()
        self._overlay.setGeometry(self._display_rect)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._sync_overlay_geometry()

    def _widget_to_normalized(self, pos: QPointF) -> Optional[tuple[float, float]]:
        rect = self._display_rect
        if rect.width() <= 0 or rect.height() <= 0:
            return None
        if not rect.contains(int(pos.x()), int(pos.y())):
            return None
        nx = (pos.x() - rect.x()) / rect.width()
        ny = (pos.y() - rect.y()) / rect.height()
        return (max(0.0, min(1.0, nx)), max(0.0, min(1.0, ny)))

    def _widget_to_normalized_clamped(self, pos: QPointF) -> tuple[float, float]:
        rect = self._display_rect
        if rect.width() <= 0 or rect.height() <= 0:
            return (0.5, 0.5)
        nx = (pos.x() - rect.x()) / rect.width()
        ny = (pos.y() - rect.y()) / rect.height()
        return (max(0.0, min(1.0, nx)), max(0.0, min(1.0, ny)))

    def _add_ripple(self, pos: QPointF) -> None:
        self._ripples.append((pos, time.monotonic()))
        if not self._anim_timer.isActive():
            self._anim_timer.start()
        self.update()

    def _tick_animations(self) -> None:
        now = time.monotonic()
        self._ripples = [(pt, ts) for pt, ts in self._ripples if now - ts < 0.34]
        if not self._ripples and not self._pressing:
            self._anim_timer.stop()
        self.update()

    # ------------------------------------------------------------------
    # Paint realistic Apple titanium-dark bezel + Dynamic Island
    # ------------------------------------------------------------------

    def paintEvent(self, event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        # Apple Dark Mode stage background
        p.fillRect(self.rect(), QColor("#1C1C1E"))
        self._display_rect = self._compute_display_rect()
        if self._overlay.isVisible():
            self._overlay.setGeometry(self._display_rect)

        short_side = min(self._display_rect.width(), self._display_rect.height())
        if self._cutout_style == "none":
            screen_radius = 6.0
        else:
            screen_radius = max(24.0, min(46.0, short_side * 0.132))
        bezel_pad = max(6.0, min(9.5, short_side * 0.024))
        outer_radius = screen_radius + bezel_pad * 0.72

        # Soft ambient drop shadow behind phone
        shadow_rect = QRectF(self._display_rect).adjusted(
            -bezel_pad - 2, -bezel_pad - 1, bezel_pad + 2, bezel_pad + 4
        )
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(0, 0, 0, 85))
        p.drawRoundedRect(shadow_rect, outer_radius + 2, outer_radius + 2)

        # Outer titanium-style chassis ring
        bezel_rect = QRectF(self._display_rect).adjusted(
            -bezel_pad, -bezel_pad, bezel_pad, bezel_pad
        )
        frame_grad = QLinearGradient(
            bezel_rect.topLeft(), bezel_rect.bottomRight()
        )
        frame_grad.setColorAt(0.0, QColor("#3E3E42"))
        frame_grad.setColorAt(0.5, QColor("#2A2A2D"))
        frame_grad.setColorAt(1.0, QColor("#38383C"))
        p.setBrush(QColor("#09090B"))
        p.setPen(QPen(frame_grad, 2.0))
        p.drawRoundedRect(bezel_rect, outer_radius, outer_radius)

        # Clip screen surface with true iPhone super-rounded corners
        screen_path = QPainterPath()
        screen_path.addRoundedRect(QRectF(self._display_rect), screen_radius, screen_radius)
        p.save()
        p.setClipPath(screen_path)

        has_live_frame = self._frame is not None and not self._frame.isNull()
        is_portrait = self._display_rect.height() >= self._display_rect.width()

        if has_live_frame:
            p.drawImage(self._display_rect, self._frame)
        else:
            # Subtle OLED dark gradient inside disconnected iPhone screen
            bg = QLinearGradient(
                self._display_rect.topLeft(), self._display_rect.bottomRight()
            )
            bg.setColorAt(0.0, QColor("#18181B"))
            bg.setColorAt(1.0, QColor("#101013"))
            p.fillRect(self._display_rect, bg)

            # Bottom Home Indicator pill (empty state only)
            if self._cutout_style != "none":
                bar_w = max(84.0, self._display_rect.width() * 0.35)
                bar_h = 4.5
                bar_x = self._display_rect.center().x() - bar_w / 2.0
                bar_y = self._display_rect.bottom() - 12.0
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(255, 255, 255, 65))
                p.drawRoundedRect(QRectF(bar_x, bar_y, bar_w, bar_h), bar_h / 2.0, bar_h / 2.0)

        # Authentic model-aware top cutout in portrait mode (fills the empty status bar center!)
        if is_portrait and self._cutout_style == "island":
            island_w = max(72.0, self._display_rect.width() * 0.305)
            island_h = max(19.0, island_w * 0.275)
            island_x = self._display_rect.center().x() - island_w / 2.0
            island_y = self._display_rect.top() + max(9.0, self._display_rect.height() * 0.014)
            island_rect = QRectF(island_x, island_y, island_w, island_h)
            p.setPen(QPen(QColor(255, 255, 255, 14), 0.8))
            p.setBrush(QColor("#000000"))
            p.drawRoundedRect(island_rect, island_h / 2.0, island_h / 2.0)

            # Subtle camera lens dot
            cam_r = island_h * 0.21
            cam_cx = island_rect.right() - island_h * 0.52
            cam_cy = island_rect.center().y()
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#141926"))
            p.drawEllipse(QPointF(cam_cx, cam_cy), cam_r, cam_r)
            p.setBrush(QColor(56, 128, 255, 85))
            p.drawEllipse(
                QPointF(cam_cx - cam_r * 0.25, cam_cy - cam_r * 0.25),
                cam_r * 0.35,
                cam_r * 0.35,
            )
        elif is_portrait and self._cutout_style == "notch":
            # Authentic iPhone 13/14 narrow notch fused cleanly into top bezel
            notch_w = max(104.0, self._display_rect.width() * 0.405)
            notch_h = max(21.0, self._display_rect.height() * 0.032)
            notch_r = max(10.0, notch_h * 0.52)
            notch_x = self._display_rect.center().x() - notch_w / 2.0
            notch_y = float(self._display_rect.top())
            # Draw top-attached rounded notch (extends slightly above top to clip flat at top)
            notch_rect = QRectF(notch_x, notch_y - notch_r, notch_w, notch_h + notch_r)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#09090B"))
            p.drawRoundedRect(notch_rect, notch_r, notch_r)

            # Subtle earpiece slit + front camera dot
            ear_w = notch_w * 0.26
            ear_h = 2.6
            p.setBrush(QColor("#1F1F23"))
            p.drawRoundedRect(
                QRectF(
                    self._display_rect.center().x() - ear_w / 2.0,
                    notch_y + 3.5,
                    ear_w,
                    ear_h,
                ),
                1.3,
                1.3,
            )
            cam_r = 3.2
            cam_cx = notch_x + notch_w * 0.24
            cam_cy = notch_y + notch_h * 0.52
            p.setBrush(QColor("#141926"))
            p.drawEllipse(QPointF(cam_cx, cam_cy), cam_r, cam_r)
            p.setBrush(QColor(56, 128, 255, 75))
            p.drawEllipse(QPointF(cam_cx - 0.8, cam_cy - 0.8), 1.1, 1.1)

        # Drag swipe trail overlay
        if self._pressing and len(self._drag_points) >= 2:
            pen = QPen(QColor(10, 132, 255, 200), 3.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
            p.setPen(pen)
            for i in range(1, len(self._drag_points)):
                p.drawLine(self._drag_points[i - 1], self._drag_points[i])
            p.setBrush(QColor(10, 132, 255, 110))
            p.drawEllipse(self._curr_pos, 9, 9)

        # Touch ripple overlay (Apple System Blue #0A84FF)
        now = time.monotonic()
        for pt, ts in self._ripples:
            progress = min(1.0, (now - ts) / 0.34)
            radius = 7.0 + progress * 22.0
            alpha = int(200 * (1.0 - progress))
            p.setPen(QPen(QColor(10, 132, 255, alpha), 2.2))
            p.setBrush(QColor(10, 132, 255, alpha // 4))
            p.drawEllipse(pt, radius, radius)

        p.restore()
        p.end()

    # ------------------------------------------------------------------
    # Mouse & Keyboard Events
    # ------------------------------------------------------------------

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        self.setFocus()
        if self._frame is None or self._frame.isNull():
            return

        pos = event.position()
        if event.button() == Qt.MouseButton.RightButton:
            if self._widget_to_normalized(pos) is not None:
                self._add_ripple(pos)
                fw, fh = self.frame_size
                self.back_requested.emit(fw, fh)
            return

        if event.button() == Qt.MouseButton.LeftButton:
            if self._widget_to_normalized(pos) is None:
                return
            self._pressing = True
            self._press_pos = pos
            self._curr_pos = pos
            self._press_time = time.monotonic()
            self._drag_points = [pos]
            self.update()

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if not self._pressing:
            return
        self._curr_pos = event.position()
        if len(self._drag_points) == 0 or (
            math.hypot(
                self._curr_pos.x() - self._drag_points[-1].x(),
                self._curr_pos.y() - self._drag_points[-1].y(),
            )
            >= 4.0
        ):
            self._drag_points.append(self._curr_pos)
            if len(self._drag_points) > 40:
                self._drag_points.pop(0)
        self.update()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() != Qt.MouseButton.LeftButton or not self._pressing:
            return
        self._pressing = False
        release_pos = event.position()
        elapsed_ms = int((time.monotonic() - self._press_time) * 1000)
        dist = math.hypot(
            release_pos.x() - self._press_pos.x(),
            release_pos.y() - self._press_pos.y(),
        )
        fw, fh = self.frame_size
        nx1, ny1 = self._widget_to_normalized_clamped(self._press_pos)
        nx2, ny2 = self._widget_to_normalized_clamped(release_pos)

        self._drag_points.clear()
        self._add_ripple(release_pos)

        if dist < 10.0:
            if elapsed_ms >= 450:
                self.long_press_requested.emit(nx1, ny1, elapsed_ms, fw, fh)
            else:
                self.tap_requested.emit(nx1, ny1, fw, fh)
        else:
            dur = max(100, min(1500, elapsed_ms))
            self.swipe_requested.emit(nx1, ny1, nx2, ny2, dur, fw, fh)

        self.update()

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802
        if self._frame is None or self._frame.isNull():
            return
        now = time.monotonic()
        if now - self._last_scroll_ts < 0.14:
            return
        pos = event.position()
        norm = self._widget_to_normalized(pos)
        if norm is None:
            return
        angle_y = event.angleDelta().y()
        if angle_y == 0:
            return
        self._last_scroll_ts = now
        delta_px = int((angle_y / 120.0) * 190)
        fw, fh = self.frame_size
        self.scroll_requested.emit(norm[0], norm[1], delta_px, fw, fh)

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if self._frame is None or self._frame.isNull():
            super().keyPressEvent(event)
            return

        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            if event.key() == Qt.Key.Key_V:
                clip = QGuiApplication.clipboard().text()
                if clip:
                    self.paste_requested.emit(clip)
                return

        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.key_text_requested.emit("\n")
            return
        if key == Qt.Key.Key_Backspace:
            self.key_text_requested.emit("\b")
            return

        text = event.text()
        if text and text.isprintable():
            self.key_text_requested.emit(text)
            return

        super().keyPressEvent(event)
