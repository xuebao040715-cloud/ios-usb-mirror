"""Background video stream worker (WDA MJPEG over USB + screenshot fallback + demo mode)."""

from __future__ import annotations

import base64
import datetime
import threading
import time
from typing import Optional

import requests
from PySide6.QtCore import QPointF, QRectF, Qt, QThread, Signal
from PySide6.QtGui import QColor, QFont, QImage, QLinearGradient, QPainter, QPen


class DemoPhoneState:
    """Interactive virtual iPhone state for offline testing without hardware."""

    def __init__(self) -> None:
        self.width = 393
        self.height = 852
        self.screen_page = "home"  # "home" | "notes" | "settings"
        self.scroll_offset = 0.0
        self.typed_text = "在这里测试 PC 键盘输入和剪贴板同步..."
        self.last_event = "演示模式就绪：支持鼠标点击、滑动、滚轮与打字"
        self.volume = 65
        self.locked = False
        self.last_touch: Optional[tuple[int, int, float]] = None

    def handle_tap(self, x: int, y: int) -> None:
        self.last_touch = (x, y, time.monotonic())
        if self.locked:
            self.locked = False
            self.last_event = "已解锁演示屏幕"
            return
        if self.screen_page == "home":
            # App grid hit testing
            if 36 <= x <= 185 and 160 <= y <= 275:
                self.screen_page = "notes"
                self.last_event = "打开：备忘录（可直接打字测试）"
            elif 208 <= x <= 357 and 160 <= y <= 275:
                self.screen_page = "settings"
                self.last_event = "打开：滑动列表测试"
            else:
                self.last_event = f"点击坐标 ({x}, {y})"
        else:
            if y < 105 and x < 110:
                self.screen_page = "home"
                self.last_event = "返回主屏幕"
            else:
                self.last_event = f"[{self.screen_page}] 点击 ({x}, {y})"

    def handle_swipe(self, x1: int, y1: int, x2: int, y2: int) -> None:
        self.last_touch = (x2, y2, time.monotonic())
        dy = y2 - y1
        dx = x2 - x1
        if x1 < 28 and dx > 90 and self.screen_page != "home":
            self.screen_page = "home"
            self.last_event = "左边缘右滑返回主屏幕"
            return
        self.scroll_offset = max(-360.0, min(0.0, self.scroll_offset + dy))
        self.last_event = f"滑动 ({x1},{y1}) -> ({x2},{y2})"

    def handle_text(self, text: str) -> None:
        if self.screen_page != "notes":
            self.screen_page = "notes"
        for ch in text:
            if ch == "\b":
                self.typed_text = self.typed_text[:-1]
            else:
                self.typed_text += ch
        self.last_event = f"键盘输入: {text!r}"

    def render(self) -> QImage:
        img = QImage(self.width, self.height, QImage.Format.Format_RGB32)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Wallpaper gradient
        grad = QLinearGradient(0, 0, self.width, self.height)
        if self.locked:
            grad.setColorAt(0.0, QColor("#0d1b2a"))
            grad.setColorAt(1.0, QColor("#1b263b"))
        elif self.screen_page == "home":
            grad.setColorAt(0.0, QColor("#132a46"))
            grad.setColorAt(0.5, QColor("#1e4e79"))
            grad.setColorAt(1.0, QColor("#2a1f4b"))
        else:
            grad.setColorAt(0.0, QColor("#12141a"))
            grad.setColorAt(1.0, QColor("#181b24"))
        p.fillRect(0, 0, self.width, self.height, grad)

        # Dynamic Island
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#000000"))
        p.drawRoundedRect(QRectF(134, 14, 125, 34), 17, 17)

        # Status bar time & battery
        now_str = datetime.datetime.now().strftime("%H:%M")
        p.setPen(QColor("#f5f7fa"))
        p.setFont(QFont("Segoe UI", 13, QFont.Weight.DemiBold))
        p.drawText(QRectF(26, 16, 80, 28), Qt.AlignmentFlag.AlignVCenter, now_str)
        p.drawText(
            QRectF(290, 16, 80, 28),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            f"USB  {self.volume}%",
        )

        if self.locked:
            p.setFont(QFont("Segoe UI", 56, QFont.Weight.Light))
            p.drawText(
                QRectF(0, 140, self.width, 90),
                Qt.AlignmentFlag.AlignCenter,
                datetime.datetime.now().strftime("%H:%M:%S"),
            )
            p.setFont(QFont("Microsoft YaHei UI", 13))
            p.setPen(QColor("#a5b8d0"))
            p.drawText(
                QRectF(24, 240, self.width - 48, 40),
                Qt.AlignmentFlag.AlignCenter,
                "演示模式已锁屏 · 点击画面或解锁按钮唤醒",
            )
        elif self.screen_page == "home":
            # Banner
            p.setBrush(QColor(255, 255, 255, 24))
            p.setPen(QPen(QColor(255, 255, 255, 45), 1))
            p.drawRoundedRect(QRectF(24, 72, self.width - 48, 66), 18, 18)
            p.setPen(QColor("#ffffff"))
            p.setFont(QFont("Microsoft YaHei UI", 12, QFont.Weight.Bold))
            p.drawText(QRectF(40, 80, self.width - 80, 24), "iPhone USB 模拟演示屏")
            p.setPen(QColor("#cbd8e6"))
            p.setFont(QFont("Microsoft YaHei UI", 10))
            p.drawText(QRectF(40, 105, self.width - 80, 24), "连接真实 iPhone + WDA 后将实时显示真机画面")

            # Two interactive cards
            cards = [
                (QRectF(36, 160, 149, 115), "#f59e0b", "备忘录", "点击测试打字"),
                (QRectF(208, 160, 149, 115), "#3b82f6", "滚动列表", "点击测试滑屏"),
            ]
            for rect, col, title, sub in cards:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor(col))
                p.drawRoundedRect(rect, 22, 22)
                p.setPen(QColor("#ffffff"))
                p.setFont(QFont("Microsoft YaHei UI", 15, QFont.Weight.Bold))
                p.drawText(rect.adjusted(14, 22, -14, -40), title)
                p.setFont(QFont("Microsoft YaHei UI", 10))
                p.setPen(QColor(255, 255, 255, 220))
                p.drawText(rect.adjusted(14, 62, -14, -14), sub)

            # Event log card
            p.setBrush(QColor(0, 0, 0, 95))
            p.setPen(QPen(QColor(255, 255, 255, 40), 1))
            p.drawRoundedRect(QRectF(24, 310, self.width - 48, 130), 18, 18)
            p.setPen(QColor("#7dd3fc"))
            p.setFont(QFont("Microsoft YaHei UI", 11, QFont.Weight.Bold))
            p.drawText(QRectF(40, 324, self.width - 80, 24), "最近收到的 PC 控制事件")
            p.setPen(QColor("#f1f5f9"))
            p.setFont(QFont("Microsoft YaHei UI", 11))
            p.drawText(
                QRectF(40, 354, self.width - 80, 74),
                Qt.TextFlag.TextWordWrap,
                self.last_event,
            )

            # Dock
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255, 255, 255, 36))
            p.drawRoundedRect(QRectF(22, 742, self.width - 44, 78), 28, 28)
            dock_colors = ["#22c55e", "#0ea5e9", "#ec4899", "#8b5cf6"]
            for idx, dc in enumerate(dock_colors):
                p.setBrush(QColor(dc))
                p.drawRoundedRect(QRectF(44 + idx * 82, 756, 54, 50), 14, 14)

        elif self.screen_page == "notes":
            p.setPen(QColor("#38bdf8"))
            p.setFont(QFont("Microsoft YaHei UI", 12))
            p.drawText(QRectF(22, 66, 90, 30), "< 返回")
            p.setPen(QColor("#ffffff"))
            p.setFont(QFont("Microsoft YaHei UI", 15, QFont.Weight.Bold))
            p.drawText(QRectF(24, 108, self.width - 48, 34), "备忘录（PC 输入测试）")

            p.setBrush(QColor("#1f2430"))
            p.setPen(QPen(QColor("#334155"), 1))
            p.drawRoundedRect(QRectF(24, 152, self.width - 48, 420), 16, 16)
            p.setPen(QColor("#e2e8f0"))
            p.setFont(QFont("Microsoft YaHei UI", 12))
            p.drawText(
                QRectF(38, 168, self.width - 76, 388),
                Qt.TextFlag.TextWordWrap,
                self.typed_text,
            )

        elif self.screen_page == "settings":
            p.setPen(QColor("#38bdf8"))
            p.setFont(QFont("Microsoft YaHei UI", 12))
            p.drawText(QRectF(22, 66, 90, 30), "< 返回")
            p.setPen(QColor("#ffffff"))
            p.setFont(QFont("Microsoft YaHei UI", 15, QFont.Weight.Bold))
            p.drawText(QRectF(24, 104, self.width - 48, 32), "拖动或滚轮滚动测试")

            p.save()
            p.setClipRect(QRectF(20, 144, self.width - 40, 640))
            for i in range(1, 16):
                top = 152 + (i - 1) * 62 + self.scroll_offset
                p.setBrush(QColor("#1e2330"))
                p.setPen(QPen(QColor("#2e374d"), 1))
                p.drawRoundedRect(QRectF(24, top, self.width - 48, 52), 12, 12)
                p.setPen(QColor("#e2e8f0"))
                p.setFont(QFont("Microsoft YaHei UI", 12))
                p.drawText(QRectF(42, top + 14, 280, 26), f"测试条目 #{i:02d}  (偏移 {int(self.scroll_offset)}px)")
            p.restore()

        # Home indicator bar
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(255, 255, 255, 210))
        p.drawRoundedRect(QRectF(128, self.height - 16, 137, 5), 2.5, 2.5)

        # Recent touch marker
        if self.last_touch and (time.monotonic() - self.last_touch[2]) < 0.45:
            tx, ty, ts = self.last_touch
            alpha = int(220 * (1.0 - (time.monotonic() - ts) / 0.45))
            p.setPen(QPen(QColor(56, 189, 248, alpha), 3))
            p.setBrush(QColor(56, 189, 248, alpha // 3))
            p.drawEllipse(QPointF(tx, ty), 18, 18)

        p.end()
        return img


class StreamWorker(QThread):
    """Receives live JPEG frames from WDA MJPEG server (with zero-backlog coalescing)."""

    frame_ready = Signal()  # Signal UI to pull the latest frame (prevents Qt queue buildup)
    stats_updated = Signal(float, int, int, str)  # fps, width, height, mode
    status_changed = Signal(str)
    error_occurred = Signal(str)

    def __init__(
        self,
        host: str = "127.0.0.1",
        mjpeg_port: int = 9100,
        wda_port: int = 8100,
        demo_state: Optional[DemoPhoneState] = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.host = host
        self.mjpeg_port = mjpeg_port
        self.wda_port = wda_port
        self.demo_state = demo_state
        self._running = True
        self._frame_lock = threading.Lock()
        self._latest_frame: Optional[QImage] = None
        self._pending_notify = False

    def _publish_frame(self, img: QImage) -> None:
        """Store latest decoded frame and emit at most one pending UI notification."""
        should_emit = False
        with self._frame_lock:
            self._latest_frame = img
            if not self._pending_notify:
                self._pending_notify = True
                should_emit = True
        if should_emit:
            self.frame_ready.emit()

    def pop_latest_frame(self) -> Optional[QImage]:
        """Called on the GUI thread to grab the newest frame without backlog."""
        with self._frame_lock:
            self._pending_notify = False
            return self._latest_frame

    def stop(self) -> None:
        self._running = False

    def run(self) -> None:
        if self.demo_state is not None:
            self._run_demo_loop()
            return
        self._run_live_loop()

    def _run_demo_loop(self) -> None:
        self.status_changed.emit("演示模式运行中（未连接真实 iPhone）")
        frame_count = 0
        t0 = time.monotonic()
        while self._running:
            assert self.demo_state is not None
            img = self.demo_state.render()
            self._publish_frame(img)
            frame_count += 1
            now = time.monotonic()
            if now - t0 >= 0.8:
                fps = frame_count / (now - t0)
                self.stats_updated.emit(fps, img.width(), img.height(), "Demo 演示")
                frame_count = 0
                t0 = now
            self.msleep(33)

    def _run_live_loop(self) -> None:
        mjpeg_url = f"http://{self.host}:{self.mjpeg_port}"
        screenshot_url = f"http://{self.host}:{self.wda_port}/screenshot"

        session = requests.Session()
        session.trust_env = False
        session.proxies = {"http": None, "https": None}

        last_mjpeg_attempt = 0.0

        while self._running:
            now = time.monotonic()
            # Prefer MJPEG high-FPS stream; retry every 4 seconds if previously unavailable
            if now - last_mjpeg_attempt >= 4.0:
                last_mjpeg_attempt = now
                if self._stream_mjpeg(session, mjpeg_url):
                    continue

            # Fallback to polling /screenshot so user still sees screen if port 9100 is not forwarded
            if self._running:
                self._poll_screenshots(session, screenshot_url, duration_sec=4.0)

        try:
            session.close()
        except Exception:
            pass

    def _stream_mjpeg(self, session: requests.Session, url: str) -> bool:
        try:
            self.status_changed.emit(f"正在连接 MJPEG 视频流 ({url})...")
            with session.get(url, stream=True, timeout=(3.0, 5.0)) as resp:
                if resp.status_code != 200:
                    return False
                self.status_changed.emit("USB 实时投屏中（MJPEG 流）")

                buf = bytearray()
                frame_count = 0
                t0 = time.monotonic()

                for chunk in resp.iter_content(chunk_size=65536):
                    if not self._running:
                        return True
                    if not chunk:
                        continue
                    buf.extend(chunk)

                    # Extract the LATEST complete JPEG frame in buffer to avoid latency buildup
                    latest_jpeg: Optional[bytes] = None
                    while True:
                        soi = buf.find(b"\xff\xd8")
                        if soi == -1:
                            if len(buf) > 2:
                                del buf[:-2]
                            break
                        eoi = buf.find(b"\xff\xd9", soi + 2)
                        if eoi == -1:
                            if soi > 0:
                                del buf[:soi]
                            # Guard against unbounded growth on corrupt stream
                            if len(buf) > 8 * 1024 * 1024:
                                buf.clear()
                            break
                        latest_jpeg = bytes(buf[soi : eoi + 2])
                        del buf[: eoi + 2]

                    if latest_jpeg:
                        img = QImage.fromData(latest_jpeg, "JPEG")
                        if not img.isNull():
                            self._publish_frame(img)
                            frame_count += 1
                            now = time.monotonic()
                            if now - t0 >= 0.8:
                                fps = frame_count / (now - t0)
                                self.stats_updated.emit(fps, img.width(), img.height(), "USB MJPEG")
                                frame_count = 0
                                t0 = now
            return True
        except requests.RequestException:
            return False

    def _poll_screenshots(
        self, session: requests.Session, url: str, duration_sec: float = 4.0
    ) -> None:
        end_at = time.monotonic() + duration_sec
        frame_count = 0
        t0 = time.monotonic()
        notified = False

        while self._running and time.monotonic() < end_at:
            try:
                resp = session.get(url, timeout=2.5)
                if resp.status_code == 200:
                    b64 = resp.json().get("value")
                    if b64:
                        raw = base64.b64decode(b64)
                        img = QImage.fromData(raw)
                        if not img.isNull():
                            if not notified:
                                self.status_changed.emit("USB 投屏中（截图兼容模式，正在尝试恢复 MJPEG）")
                                notified = True
                            self._publish_frame(img)
                            frame_count += 1
                            now = time.monotonic()
                            if now - t0 >= 1.0:
                                fps = frame_count / (now - t0)
                                self.stats_updated.emit(
                                    fps, img.width(), img.height(), "截图兼容模式"
                                )
                                frame_count = 0
                                t0 = now
            except Exception as exc:
                if not notified:
                    self.error_occurred.emit(f"等待 WDA 画面连接... ({exc})")
                    notified = True
                self.msleep(400)
                continue
            self.msleep(80)
