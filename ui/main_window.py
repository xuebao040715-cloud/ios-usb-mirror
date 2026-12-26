"""Apple iPhone-Mirroring inspired main window with minimal toolbar and collapsible Inspector."""

from __future__ import annotations

import ctypes
import datetime
import os
import queue
import sys
import threading
from typing import Callable, Optional

from PySide6.QtCore import QSize, Qt, QThread, Signal
from PySide6.QtGui import QAction, QGuiApplication, QImage
from PySide6.QtWidgets import (
    QAbstractSpinBox,
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from core.device_manager import (
    IosDeviceInfo,
    UsbPortForwarder,
    WdaProcessManager,
    find_wda_bundle_ids,
    is_usb_port_open,
    is_usbmuxd_running,
    list_usb_devices,
)
from core.stream_worker import DemoPhoneState, StreamWorker
from core.wda_client import WDAClient, WDAClientError
from ui.icons import make_app_icon, make_icon
from ui.screen_widget import ScreenWidget
from ui.setup_guide_dialog import SetupGuideDialog


APPLE_DARK_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #1C1C1E;
    color: #F5F5F7;
    font-family: "Segoe UI Variable", "Segoe UI", "Microsoft YaHei UI", sans-serif;
    font-size: 13px;
}

/* Apple-style dark tooltips on icon hover */
QToolTip {
    background-color: #2C2C2E;
    color: #F5F5F7;
    border: 1px solid #3A3A3C;
    border-radius: 6px;
    padding: 4px 8px;
    font-size: 12px;
}

/* Top toolbar icon buttons */
QToolButton#toolbarBtn {
    background-color: transparent;
    border: none;
    border-radius: 8px;
    padding: 6px;
}
QToolButton#toolbarBtn:hover {
    background-color: #323236;
}
QToolButton#toolbarBtn:pressed {
    background-color: #3A3A3C;
}
QToolButton#toolbarBtn:checked {
    background-color: rgba(10, 132, 255, 0.18);
}

/* Floating popover menu */
QMenu {
    background-color: #2C2C2E;
    color: #F5F5F7;
    border: 1px solid #3A3A3C;
    border-radius: 10px;
    padding: 6px;
}
QMenu::item {
    padding: 7px 14px;
    border-radius: 6px;
}
QMenu::item:selected {
    background-color: #0A84FF;
    color: #FFFFFF;
}
QMenu::item:disabled {
    color: #636366;
}
QMenu::separator {
    height: 1px;
    background: #3A3A3C;
    margin: 5px 8px;
}

/* Inspector sidebar */
QFrame#inspectorRoot {
    background-color: #1C1C1E;
    border-left: 1px solid #2C2C2E;
}
QScrollArea#inspectorScroll, QWidget#inspectorContent {
    background-color: #1C1C1E;
    border: none;
}

/* Apple System Settings grouped card */
QFrame#settingsCard {
    background-color: #2C2C2E;
    border: none;
    border-radius: 10px;
}
QFrame#hairline {
    background-color: #3A3A3C;
    max-height: 1px;
    min-height: 1px;
    border: none;
}
QLabel#sectionHeader {
    color: #98989D;
    font-size: 12px;
    font-weight: 600;
    padding-left: 4px;
    background: transparent;
}
QLabel#cardLabel {
    color: #F5F5F7;
    font-size: 13px;
    background: transparent;
}
QLabel#mutedLabel {
    color: #98989D;
    font-size: 12px;
    background: transparent;
}

/* Segmented Control (macOS style) */
QFrame#segmentedTrack {
    background-color: #1C1C1E;
    border-radius: 8px;
    border: none;
}
QPushButton#segmentBtn {
    background-color: transparent;
    color: #98989D;
    border: none;
    border-radius: 6px;
    padding: 6px 0px;
    font-size: 12px;
    font-weight: 500;
}
QPushButton#segmentBtn:hover {
    color: #F5F5F7;
}
QPushButton#segmentBtn:checked {
    background-color: #3A3A3C;
    color: #FFFFFF;
    font-weight: 600;
}

/* Primary & Secondary Buttons (single #0A84FF accent) */
QPushButton#primaryBtn {
    background-color: #0A84FF;
    color: #FFFFFF;
    border: none;
    border-radius: 8px;
    padding: 8px 14px;
    font-weight: 600;
}
QPushButton#primaryBtn:hover {
    background-color: #2997FF;
}
QPushButton#primaryBtn:pressed {
    background-color: #0071E3;
}
QPushButton#secondaryBtn {
    background-color: #3A3A3C;
    color: #F5F5F7;
    border: none;
    border-radius: 8px;
    padding: 7px 12px;
    font-weight: 500;
}
QPushButton#secondaryBtn:hover {
    background-color: #48484A;
}
QPushButton#dangerSubtleBtn {
    background-color: rgba(255, 69, 58, 0.16);
    color: #FF453A;
    border: none;
    border-radius: 8px;
    padding: 8px 14px;
    font-weight: 600;
}
QPushButton#dangerSubtleBtn:hover {
    background-color: rgba(255, 69, 58, 0.25);
}
QPushButton#disclosureBtn {
    background-color: #2C2C2E;
    color: #F5F5F7;
    border: none;
    border-radius: 10px;
    padding: 10px 12px;
    text-align: left;
    font-weight: 500;
}
QPushButton#disclosureBtn:hover {
    background-color: #343437;
}
QPushButton#linkBtn {
    background: transparent;
    color: #98989D;
    border: none;
    padding: 4px 6px;
    font-size: 12px;
}
QPushButton#linkBtn:hover {
    color: #0A84FF;
}

/* Inputs */
QLineEdit, QComboBox, QSpinBox {
    background-color: #1C1C1E;
    color: #F5F5F7;
    border: 1px solid #3A3A3C;
    border-radius: 7px;
    padding: 6px 8px;
}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {
    border: 1px solid #0A84FF;
}
QComboBox::drop-down {
    border: none;
    width: 22px;
}
QComboBox QAbstractItemView {
    background-color: #2C2C2E;
    color: #F5F5F7;
    border: 1px solid #3A3A3C;
    selection-background-color: #0A84FF;
}
QLineEdit#floatingInput {
    background-color: #2C2C2E;
    border: 1px solid #3A3A3C;
    border-radius: 16px;
    padding: 7px 14px;
    color: #F5F5F7;
}
QLineEdit#floatingInput:focus {
    border: 1px solid #0A84FF;
}

/* Sliders */
QSlider::groove:horizontal {
    height: 4px;
    background: #3A3A3C;
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: #0A84FF;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    background: #FFFFFF;
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 7px;
}

/* Compact log box inside Advanced */
QPlainTextEdit#logBox {
    background-color: #1C1C1E;
    color: #98989D;
    border: 1px solid #3A3A3C;
    border-radius: 7px;
    font-family: Consolas, "Microsoft YaHei UI", monospace;
    font-size: 11px;
    padding: 4px;
}

/* Sleek macOS-style thin dark scrollbars */
QScrollBar:vertical {
    background: transparent;
    width: 6px;
    margin: 4px 1px 4px 1px;
}
QScrollBar::handle:vertical {
    background: #48484A;
    border-radius: 3px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover {
    background: #636366;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: transparent;
    height: 0px;
}
"""


QUALITY_PRESETS: dict[str, tuple[int, int, int]] = {
    "smooth": (60, 28, 38),    # 流畅
    "balanced": (45, 38, 50),  # 均衡
    "sharp": (30, 65, 72),     # 清晰
}


def apply_windows_dark_titlebar(hwnd: int) -> None:
    """Blend native Windows 11 title bar seamlessly into #1C1C1E background."""
    if sys.platform != "win32" or not hwnd:
        return
    try:
        dwmapi = ctypes.windll.dwmapi
        # DWMWA_USE_IMMERSIVE_DARK_MODE = 20
        dark = ctypes.c_int(1)
        dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark))
        # DWMWA_CAPTION_COLOR = 35 -> COLORREF 0x00BBGGRR for #1C1C1E
        caption_bgr = ctypes.c_int(0x001E1C1C)
        dwmapi.DwmSetWindowAttribute(
            hwnd, 35, ctypes.byref(caption_bgr), ctypes.sizeof(caption_bgr)
        )
        # DWMWA_TEXT_COLOR = 36 -> #F5F5F7
        text_bgr = ctypes.c_int(0x00F7F5F5)
        dwmapi.DwmSetWindowAttribute(hwnd, 36, ctypes.byref(text_bgr), ctypes.sizeof(text_bgr))
        # DWMWA_BORDER_COLOR = 34 -> subtle #2C2C2E
        border_bgr = ctypes.c_int(0x002E2C2C)
        dwmapi.DwmSetWindowAttribute(
            hwnd, 34, ctypes.byref(border_bgr), ctypes.sizeof(border_bgr)
        )
    except Exception:
        pass


class ActionExecutor(QThread):
    """Background serialized action worker so touch/key HTTP calls never freeze Qt UI."""

    log_signal = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._queue: queue.Queue[Optional[tuple[str, Callable[[], None]]]] = queue.Queue()
        self._running = True

    def enqueue(self, label: str, fn: Callable[[], None]) -> None:
        if self._queue.qsize() > 8:
            try:
                self._queue.get_nowait()
            except queue.Empty:
                pass
        self._queue.put((label, fn))

    def stop(self) -> None:
        self._running = False
        self._queue.put(None)

    def run(self) -> None:
        while self._running:
            item = self._queue.get()
            if item is None:
                break
            label, fn = item
            try:
                fn()
            except WDAClientError as exc:
                self.log_signal.emit(f"[操控] {label}: {exc}")
            except Exception as exc:
                self.log_signal.emit(f"[异常] {label}: {exc}")


class MainWindow(QMainWindow):
    """Minimal Apple-styled iPhone USB mirroring & control window."""

    log_bridge = Signal(str)
    wda_bundle_found = Signal(str)
    connection_state_hint = Signal(str, str, str, bool)  # title, subtitle, btn_text, enabled

    INSPECTOR_WIDTH = 304

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("iPhone 投屏")
        self.setWindowIcon(make_app_icon())
        # Tightly matched to iPhone 19.5:9 ratio so left, right, and bottom gaps stay equal
        self.resize(404, 836)
        self.setMinimumSize(320, 620)
        self.setStyleSheet(APPLE_DARK_STYLESHEET)

        # Runtime state
        self._devices: list[IosDeviceInfo] = []
        self._wda_client: Optional[WDAClient] = None
        self._wda_fwd: Optional[UsbPortForwarder] = None
        self._mjpeg_fwd: Optional[UsbPortForwarder] = None
        self._stream_worker: Optional[StreamWorker] = None
        self._demo_state: Optional[DemoPhoneState] = None
        self._connected = False
        self._is_demo = False
        self._inspector_open = False
        self._advanced_open = False

        self.log_bridge.connect(self._append_log)
        self.wda_bundle_found.connect(self._on_wda_bundle_found)
        self.connection_state_hint.connect(self.screen_widget_apply_hint)

        self._wda_proc_mgr = WdaProcessManager(log_callback=self.log_bridge.emit)

        self._executor = ActionExecutor(self)
        self._executor.log_signal.connect(self._append_log)
        self._executor.start()

        self._build_ui()
        self._bind_signals()
        self._refresh_devices()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        apply_windows_dark_titlebar(int(self.winId()))

    def screen_widget_apply_hint(
        self, title: str, subtitle: str, btn_text: str, enabled: bool
    ) -> None:
        self.screen_widget.set_empty_state(title, subtitle, btn_text, enabled)

    # ------------------------------------------------------------------
    # UI Construction (8px spacing grid, phone-first layout)
    # ------------------------------------------------------------------

    def _build_ui(self) -> None:
        root = QWidget(self)
        self.setCentralWidget(root)
        outer = QHBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Left primary stage: minimal icon bar + iPhone bezel + hidden keyboard input bar
        stage = QWidget(self)
        stage_layout = QVBoxLayout(stage)
        stage_layout.setContentsMargins(10, 4, 10, 10)
        stage_layout.setSpacing(6)

        # 1. Top Apple-style linear icon bar
        bar = QHBoxLayout()
        bar.setContentsMargins(4, 0, 4, 0)
        bar.setSpacing(6)

        # Left placeholder balances right inspector toggle; shows warning badge ONLY on driver error
        self.top_warn_badge = QLabel("● 缺少驱动", self)
        self.top_warn_badge.setStyleSheet(
            "color: #FF453A; font-size: 11px; font-weight: 500; background: transparent;"
        )
        self.top_warn_badge.setToolTip("未检测到 Apple USB 驱动，点右上角检查器或配置指南查看")
        self.top_warn_badge.hide()

        self._left_spacer = QWidget(self)
        self._left_spacer.setFixedSize(32, 32)
        self._left_spacer.setStyleSheet("background: transparent;")
        bar.addWidget(self._left_spacer)
        bar.addWidget(self.top_warn_badge)

        bar.addStretch(1)

        self.home_tool = self._make_tool_btn("home", "主屏幕")
        self.switcher_tool = self._make_tool_btn("switcher", "多任务切换")
        self.screenshot_tool = self._make_tool_btn("camera", "截图保存到电脑")
        self.keyboard_tool = self._make_tool_btn("keyboard", "文字输入（展开键盘输入栏）", checkable=True)
        self.more_tool = self._make_tool_btn("more", "更多操作（音量、锁屏、返回、剪贴板）")

        bar.addWidget(self.home_tool)
        bar.addWidget(self.switcher_tool)
        bar.addWidget(self.screenshot_tool)
        bar.addWidget(self.keyboard_tool)
        bar.addWidget(self.more_tool)

        bar.addStretch(1)

        self.inspector_tool = self._make_tool_btn("info", "检查器（设备、画质与高级设置）", checkable=True)
        bar.addWidget(self.inspector_tool)

        stage_layout.addLayout(bar)

        # Build "More" popover menu
        self._more_menu = QMenu(self)
        self.act_back = QAction(make_icon("arrow-left", size=15), "返回上一页（边缘右滑）", self)
        self.act_vol_up = QAction(make_icon("volume-up", size=15), "音量 +", self)
        self.act_vol_down = QAction(make_icon("volume-down", size=15), "音量 -", self)
        self.act_lock = QAction(make_icon("lock", size=15), "锁屏 / 解锁", self)
        self.act_clipboard = QAction(make_icon("clipboard", size=15), "同步电脑剪贴板", self)
        self.act_resync = QAction(make_icon("refresh", size=15), "同步屏幕尺寸", self)
        self.act_disconnect = QAction(make_icon("power", color="#FF453A", size=15), "断开连接", self)

        self._more_menu.addAction(self.act_back)
        self._more_menu.addSeparator()
        self._more_menu.addAction(self.act_vol_up)
        self._more_menu.addAction(self.act_vol_down)
        self._more_menu.addAction(self.act_lock)
        self._more_menu.addSeparator()
        self._more_menu.addAction(self.act_clipboard)
        self._more_menu.addAction(self.act_resync)
        self._more_menu.addSeparator()
        self._more_menu.addAction(self.act_disconnect)
        self.act_disconnect.setEnabled(False)

        # 2. Main iPhone display bezel
        self.screen_widget = ScreenWidget(self)
        stage_layout.addWidget(self.screen_widget, stretch=1)

        # 3. Collapsible keyboard input bar (hidden by default until user clicks keyboard icon)
        self.input_bar_widget = QWidget(self)
        input_lay = QHBoxLayout(self.input_bar_widget)
        input_lay.setContentsMargins(8, 4, 8, 0)
        input_lay.setSpacing(8)

        self.text_input = QLineEdit(self.input_bar_widget)
        self.text_input.setObjectName("floatingInput")
        self.text_input.setPlaceholderText("输入中文或英文，按回车发送到 iPhone…")
        self.send_text_btn = self._make_tool_btn("send", "发送文字")
        self.clip_text_btn = self._make_tool_btn("clipboard", "同步电脑剪贴板")

        input_lay.addWidget(self.text_input, stretch=1)
        input_lay.addWidget(self.send_text_btn)
        input_lay.addWidget(self.clip_text_btn)
        self.input_bar_widget.hide()
        stage_layout.addWidget(self.input_bar_widget)

        outer.addWidget(stage, stretch=1)

        # Right collapsible Inspector sidebar (hidden by default so phone is the star)
        self.inspector_panel = self._build_inspector()
        self.inspector_panel.setFixedWidth(self.INSPECTOR_WIDTH)
        self.inspector_panel.hide()
        outer.addWidget(self.inspector_panel)

    def _make_tool_btn(
        self, icon_name: str, tooltip: str, checkable: bool = False
    ) -> QToolButton:
        btn = QToolButton(self)
        btn.setObjectName("toolbarBtn")
        btn.setIcon(make_icon(icon_name, size=18))
        btn.setIconSize(QSize(18, 18))
        btn.setFixedSize(32, 32)
        btn.setToolTip(tooltip)
        btn.setCheckable(checkable)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        return btn

    def _make_hairline(self, parent: QWidget) -> QFrame:
        line = QFrame(parent)
        line.setObjectName("hairline")
        line.setFrameShape(QFrame.Shape.HLine)
        return line

    def _build_inspector(self) -> QFrame:
        panel = QFrame(self)
        panel.setObjectName("inspectorRoot")
        panel_lay = QVBoxLayout(panel)
        panel_lay.setContentsMargins(0, 0, 0, 0)
        panel_lay.setSpacing(0)

        scroll = QScrollArea(panel)
        scroll.setObjectName("inspectorScroll")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        content = QWidget(scroll)
        content.setObjectName("inspectorContent")
        content.setMaximumWidth(self.INSPECTOR_WIDTH - 2)
        lay = QVBoxLayout(content)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(16)

        # Inspector title
        header_row = QHBoxLayout()
        title = QLabel("检查器", content)
        title.setStyleSheet("color: #F5F5F7; font-size: 15px; font-weight: 600;")
        self.telemetry_pill = QLabel("未连接", content)
        self.telemetry_pill.setObjectName("mutedLabel")
        header_row.addWidget(title)
        header_row.addStretch(1)
        header_row.addWidget(self.telemetry_pill)
        lay.addLayout(header_row)

        # --- Card 1: 设备 ---
        dev_sec = QVBoxLayout()
        dev_sec.setSpacing(8)
        dev_hdr = QLabel("设备", content)
        dev_hdr.setObjectName("sectionHeader")
        dev_sec.addWidget(dev_hdr)

        dev_card = QFrame(content)
        dev_card.setObjectName("settingsCard")
        dc_lay = QVBoxLayout(dev_card)
        dc_lay.setContentsMargins(12, 12, 12, 12)
        dc_lay.setSpacing(10)

        dev_row = QHBoxLayout()
        dev_row.setSpacing(8)
        self.driver_dot = QLabel("●", dev_card)
        self.driver_dot.setStyleSheet("color: #30D158; font-size: 11px; background: transparent;")
        self.device_combo = QComboBox(dev_card)
        self.device_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
        )
        self.device_combo.setMinimumContentsLength(8)
        self.device_combo.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self.refresh_btn = self._make_tool_btn("refresh", "刷新 USB 设备")
        self.refresh_btn.setFixedSize(28, 28)
        dev_row.addWidget(self.driver_dot)
        dev_row.addWidget(self.device_combo, stretch=1)
        dev_row.addWidget(self.refresh_btn)
        dc_lay.addLayout(dev_row)

        # Only shown when Apple USB driver has a problem
        self.driver_warn_lbl = QLabel("", dev_card)
        self.driver_warn_lbl.setWordWrap(True)
        self.driver_warn_lbl.setStyleSheet(
            "color: #FF453A; font-size: 12px; background: transparent;"
        )
        self.driver_warn_lbl.hide()
        dc_lay.addWidget(self.driver_warn_lbl)

        dc_lay.addWidget(self._make_hairline(dev_card))

        self.connect_btn = QPushButton("连接", dev_card)
        self.connect_btn.setObjectName("secondaryBtn")
        self.connect_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        dc_lay.addWidget(self.connect_btn)

        dev_sec.addWidget(dev_card)
        lay.addLayout(dev_sec)

        # --- Card 2: 画质 (macOS Segmented Control) ---
        qual_sec = QVBoxLayout()
        qual_sec.setSpacing(8)
        qual_hdr = QLabel("画质", content)
        qual_hdr.setObjectName("sectionHeader")
        qual_sec.addWidget(qual_hdr)

        qual_card = QFrame(content)
        qual_card.setObjectName("settingsCard")
        qc_lay = QVBoxLayout(qual_card)
        qc_lay.setContentsMargins(12, 12, 12, 12)
        qc_lay.setSpacing(8)

        seg_track = QFrame(qual_card)
        seg_track.setObjectName("segmentedTrack")
        seg_lay = QHBoxLayout(seg_track)
        seg_lay.setContentsMargins(3, 3, 3, 3)
        seg_lay.setSpacing(2)

        self.seg_group = QButtonGroup(self)
        self.seg_group.setExclusive(True)
        self.seg_smooth = QPushButton("流畅", seg_track)
        self.seg_balanced = QPushButton("均衡", seg_track)
        self.seg_sharp = QPushButton("清晰", seg_track)
        for idx, btn in enumerate((self.seg_smooth, self.seg_balanced, self.seg_sharp)):
            btn.setObjectName("segmentBtn")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.seg_group.addButton(btn, idx)
            seg_lay.addWidget(btn, stretch=1)
        self.seg_balanced.setChecked(True)
        qc_lay.addWidget(seg_track)

        self.stats_lbl = QLabel("等待连接…", qual_card)
        self.stats_lbl.setObjectName("mutedLabel")
        self.stats_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.stats_lbl.setWordWrap(True)
        qc_lay.addWidget(self.stats_lbl)

        qual_sec.addWidget(qual_card)
        lay.addLayout(qual_sec)

        # --- Section 3: 高级 › (Disclosure, collapsed by default) ---
        adv_sec = QVBoxLayout()
        adv_sec.setSpacing(8)

        self.adv_toggle_btn = QPushButton("", content)
        self.adv_toggle_btn.setObjectName("disclosureBtn")
        self.adv_toggle_btn.setFixedHeight(40)
        self.adv_toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        adv_btn_lay = QHBoxLayout(self.adv_toggle_btn)
        adv_btn_lay.setContentsMargins(12, 0, 12, 0)
        adv_btn_txt = QLabel("高级", self.adv_toggle_btn)
        adv_btn_txt.setStyleSheet("color: #F5F5F7; font-size: 13px; font-weight: 500; background: transparent;")
        adv_btn_txt.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._adv_chevron = QLabel(self.adv_toggle_btn)
        self._adv_chevron.setStyleSheet("background: transparent;")
        self._adv_chevron.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        from ui.icons import make_svg_pixmap
        self._adv_chevron.setPixmap(make_svg_pixmap("chevron-right", color="#98989D", size=15))
        adv_btn_lay.addWidget(adv_btn_txt)
        adv_btn_lay.addStretch(1)
        adv_btn_lay.addWidget(self._adv_chevron)
        adv_sec.addWidget(self.adv_toggle_btn)

        self.adv_card = QFrame(content)
        self.adv_card.setObjectName("settingsCard")
        ac_lay = QVBoxLayout(self.adv_card)
        ac_lay.setContentsMargins(12, 12, 12, 12)
        ac_lay.setSpacing(10)

        # Bundle ID
        b_lbl = QLabel("WDA 包名", self.adv_card)
        b_lbl.setObjectName("mutedLabel")
        self.bundle_edit = QLineEdit(self.adv_card)
        self.bundle_edit.setPlaceholderText("自动识别 .xctrunner")
        ac_lay.addWidget(b_lbl)
        ac_lay.addWidget(self.bundle_edit)

        # Ports
        p_row = QHBoxLayout()
        p_row.setSpacing(8)
        p1_lbl = QLabel("控制", self.adv_card)
        p1_lbl.setObjectName("mutedLabel")
        self.wda_port_spin = QSpinBox(self.adv_card)
        self.wda_port_spin.setRange(1024, 65535)
        self.wda_port_spin.setValue(8100)
        self.wda_port_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)

        p2_lbl = QLabel("视频", self.adv_card)
        p2_lbl.setObjectName("mutedLabel")
        self.mjpeg_port_spin = QSpinBox(self.adv_card)
        self.mjpeg_port_spin.setRange(1024, 65535)
        self.mjpeg_port_spin.setValue(9100)
        self.mjpeg_port_spin.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)

        p_row.addWidget(p1_lbl)
        p_row.addWidget(self.wda_port_spin, stretch=1)
        p_row.addWidget(p2_lbl)
        p_row.addWidget(self.mjpeg_port_spin, stretch=1)
        ac_lay.addLayout(p_row)

        self.launch_wda_btn = QPushButton("单独拉起 WDA", self.adv_card)
        self.launch_wda_btn.setObjectName("secondaryBtn")
        self.launch_wda_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        ac_lay.addWidget(self.launch_wda_btn)

        ac_lay.addWidget(self._make_hairline(self.adv_card))

        # Fine-grained quality sliders tucked inside Advanced
        sl_grid = QGridLayout()
        sl_grid.setSpacing(6)

        self.fps_slider = QSlider(Qt.Orientation.Horizontal, self.adv_card)
        self.fps_slider.setRange(10, 60)
        self.fps_slider.setValue(45)
        self.fps_val_lbl = QLabel("45", self.adv_card)
        self.fps_val_lbl.setObjectName("mutedLabel")
        self.fps_val_lbl.setFixedWidth(34)

        self.qual_slider = QSlider(Qt.Orientation.Horizontal, self.adv_card)
        self.qual_slider.setRange(15, 90)
        self.qual_slider.setValue(38)
        self.qual_val_lbl = QLabel("38%", self.adv_card)
        self.qual_val_lbl.setObjectName("mutedLabel")
        self.qual_val_lbl.setFixedWidth(34)

        self.scale_slider = QSlider(Qt.Orientation.Horizontal, self.adv_card)
        self.scale_slider.setRange(25, 100)
        self.scale_slider.setValue(50)
        self.scale_val_lbl = QLabel("50%", self.adv_card)
        self.scale_val_lbl.setObjectName("mutedLabel")
        self.scale_val_lbl.setFixedWidth(34)

        for row_i, (lbl_txt, slider, val_lbl) in enumerate(
            [
                ("帧率", self.fps_slider, self.fps_val_lbl),
                ("画质", self.qual_slider, self.qual_val_lbl),
                ("缩放", self.scale_slider, self.scale_val_lbl),
            ]
        ):
            l = QLabel(lbl_txt, self.adv_card)
            l.setObjectName("mutedLabel")
            sl_grid.addWidget(l, row_i, 0)
            sl_grid.addWidget(slider, row_i, 1)
            sl_grid.addWidget(val_lbl, row_i, 2)
        ac_lay.addLayout(sl_grid)

        self.apply_quality_btn = QPushButton("应用自定义画质", self.adv_card)
        self.apply_quality_btn.setObjectName("secondaryBtn")
        self.apply_quality_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        ac_lay.addWidget(self.apply_quality_btn)

        ac_lay.addWidget(self._make_hairline(self.adv_card))

        log_lbl = QLabel("运行日志", self.adv_card)
        log_lbl.setObjectName("mutedLabel")
        ac_lay.addWidget(log_lbl)

        self.log_view = QPlainTextEdit(self.adv_card)
        self.log_view.setObjectName("logBox")
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(300)
        self.log_view.setFixedHeight(128)
        ac_lay.addWidget(self.log_view)

        self.adv_card.hide()
        adv_sec.addWidget(self.adv_card)
        lay.addLayout(adv_sec)

        lay.addStretch(1)

        # Quiet bottom links inside Inspector
        footer = QHBoxLayout()
        footer.setAlignment(Qt.AlignmentFlag.AlignCenter)
        footer.setSpacing(6)
        self.demo_link_btn = QPushButton("演示模式", content)
        self.demo_link_btn.setObjectName("linkBtn")
        self.demo_link_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        f_sep = QLabel("·", content)
        f_sep.setStyleSheet("color: #48484A; background: transparent;")
        self.guide_link_btn = QPushButton("配置指南", content)
        self.guide_link_btn.setObjectName("linkBtn")
        self.guide_link_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        footer.addWidget(self.demo_link_btn)
        footer.addWidget(f_sep)
        footer.addWidget(self.guide_link_btn)
        lay.addLayout(footer)

        scroll.setWidget(content)
        panel_lay.addWidget(scroll)
        return panel

    def _bind_signals(self) -> None:
        # Top toolbar
        self.home_tool.clicked.connect(self._on_home)
        self.switcher_tool.clicked.connect(self._on_switcher)
        self.screenshot_tool.clicked.connect(self._on_save_screenshot)
        self.keyboard_tool.toggled.connect(self._toggle_keyboard_bar)
        self.more_tool.clicked.connect(self._show_more_menu)
        self.inspector_tool.toggled.connect(self._toggle_inspector)

        # More menu actions
        self.act_back.triggered.connect(lambda: self._on_back(*self.screen_widget.frame_size))
        self.act_vol_up.triggered.connect(lambda: self._on_volume("volumeUp"))
        self.act_vol_down.triggered.connect(lambda: self._on_volume("volumeDown"))
        self.act_lock.triggered.connect(self._on_lock_toggle)
        self.act_clipboard.triggered.connect(self._sync_clipboard_to_phone)
        self.act_resync.triggered.connect(self._on_resync_screen)
        self.act_disconnect.triggered.connect(self._disconnect)

        # Screen empty-state actions & live gestures
        self.screen_widget.connect_clicked.connect(self._toggle_connect)
        self.screen_widget.demo_clicked.connect(self._toggle_demo_mode)
        self.screen_widget.guide_clicked.connect(self._show_setup_guide)

        self.screen_widget.tap_requested.connect(self._on_tap)
        self.screen_widget.long_press_requested.connect(self._on_long_press)
        self.screen_widget.swipe_requested.connect(self._on_swipe)
        self.screen_widget.scroll_requested.connect(self._on_scroll)
        self.screen_widget.back_requested.connect(self._on_back)
        self.screen_widget.key_text_requested.connect(self._on_direct_keys)
        self.screen_widget.paste_requested.connect(self._on_paste_text)

        # Floating text input bar
        self.send_text_btn.clicked.connect(self._send_text_from_bar)
        self.text_input.returnPressed.connect(self._send_text_from_bar)
        self.clip_text_btn.clicked.connect(self._sync_clipboard_to_phone)

        # Inspector controls
        self.refresh_btn.clicked.connect(self._refresh_devices)
        self.device_combo.currentIndexChanged.connect(self._on_device_changed)
        self.connect_btn.clicked.connect(self._toggle_connect)
        self.launch_wda_btn.clicked.connect(self._on_launch_wda)
        self.demo_link_btn.clicked.connect(self._toggle_demo_mode)
        self.guide_link_btn.clicked.connect(self._show_setup_guide)
        self.adv_toggle_btn.clicked.connect(self._toggle_advanced)

        # Segmented quality presets
        self.seg_smooth.clicked.connect(lambda: self._apply_preset("smooth"))
        self.seg_balanced.clicked.connect(lambda: self._apply_preset("balanced"))
        self.seg_sharp.clicked.connect(lambda: self._apply_preset("sharp"))

        # Advanced sliders
        self.fps_slider.valueChanged.connect(lambda v: self.fps_val_lbl.setText(f"{v}"))
        self.qual_slider.valueChanged.connect(lambda v: self.qual_val_lbl.setText(f"{v}%"))
        self.scale_slider.valueChanged.connect(lambda v: self.scale_val_lbl.setText(f"{v}%"))
        self.apply_quality_btn.clicked.connect(self._on_apply_quality)

    # ------------------------------------------------------------------
    # Panel & Bar Toggles
    # ------------------------------------------------------------------

    def _toggle_inspector(self, checked: bool) -> None:
        if checked == self._inspector_open:
            return
        self._inspector_open = checked
        if checked:
            self.inspector_panel.show()
            if not self.isMaximized():
                self.resize(self.width() + self.INSPECTOR_WIDTH, self.height())
        else:
            self.inspector_panel.hide()
            if not self.isMaximized():
                self.resize(max(380, self.width() - self.INSPECTOR_WIDTH), self.height())

    def _toggle_advanced(self) -> None:
        self._advanced_open = not self._advanced_open
        self.adv_card.setVisible(self._advanced_open)
        from ui.icons import make_svg_pixmap
        icon_name = "chevron-down" if self._advanced_open else "chevron-right"
        self._adv_chevron.setPixmap(make_svg_pixmap(icon_name, color="#98989D", size=15))

    def _toggle_keyboard_bar(self, checked: bool) -> None:
        self.input_bar_widget.setVisible(checked)
        if checked:
            self.text_input.setFocus()
        else:
            self.screen_widget.setFocus()

    def _show_more_menu(self) -> None:
        pos = self.more_tool.mapToGlobal(self.more_tool.rect().bottomLeft())
        self._more_menu.exec(pos)

    def _apply_preset(self, preset_key: str) -> None:
        fps, qual, scale = QUALITY_PRESETS[preset_key]
        self.fps_slider.setValue(fps)
        self.qual_slider.setValue(qual)
        self.scale_slider.setValue(scale)
        self._on_apply_quality()

    # ------------------------------------------------------------------
    # Logging & Helpers
    # ------------------------------------------------------------------

    def _append_log(self, msg: str) -> None:
        ts = datetime.datetime.now().strftime("%H:%M:%S")
        self.log_view.appendPlainText(f"[{ts}] {msg}")

    def _show_setup_guide(self) -> None:
        dlg = SetupGuideDialog(self)
        dlg.exec()

    def _selected_device(self) -> Optional[IosDeviceInfo]:
        idx = self.device_combo.currentIndex()
        if 0 <= idx < len(self._devices):
            return self._devices[idx]
        return None

    def _refresh_empty_prompt(self) -> None:
        if self._connected:
            return
        dev = self._selected_device()
        if dev is not None:
            clean_name = dev.name.strip() or "iPhone"
            self.screen_widget.set_empty_state(
                title=clean_name,
                subtitle=f"iOS {dev.ios_version} · USB 已就绪",
                button_text="连接",
                button_enabled=True,
            )
        else:
            self.screen_widget.set_empty_state(
                title="连接你的 iPhone",
                subtitle="用数据线连接，然后在手机上轻点“信任”",
                button_text="连接",
                button_enabled=True,
            )

    def _set_connect_button_style(self, connected: bool) -> None:
        if connected:
            self.connect_btn.setText("断开连接")
            self.connect_btn.setObjectName("dangerSubtleBtn")
            self.act_disconnect.setEnabled(True)
        else:
            self.connect_btn.setText("连接")
            self.connect_btn.setObjectName("secondaryBtn")
            self.act_disconnect.setEnabled(False)
        self.connect_btn.style().unpolish(self.connect_btn)
        self.connect_btn.style().polish(self.connect_btn)

    # ------------------------------------------------------------------
    # Device Discovery & USB Forwarding
    # ------------------------------------------------------------------

    def _on_device_changed(self, _idx: int) -> None:
        dev = self._selected_device()
        if dev is not None:
            self.screen_widget.set_device_product_type(dev.product_type)
        self._refresh_empty_prompt()

    def _refresh_devices(self) -> None:
        usbmux_ok = is_usbmuxd_running()
        if usbmux_ok:
            self.driver_dot.setStyleSheet("color: #30D158; font-size: 11px; background: transparent;")
            self.driver_dot.setToolTip("Apple USB 驱动正常")
            self.top_warn_badge.hide()
            self._left_spacer.show()
            self.driver_warn_lbl.hide()
        else:
            self.driver_dot.setStyleSheet("color: #FF453A; font-size: 11px; background: transparent;")
            self.driver_dot.setToolTip("未检测到 Apple USB 驱动")
            self._left_spacer.hide()
            self.top_warn_badge.show()
            self.driver_warn_lbl.setText("未检测到 Apple USB 驱动，请安装 Apple Devices 或 iTunes。")
            self.driver_warn_lbl.show()

        devices, err = list_usb_devices()
        self._devices = devices
        self.device_combo.clear()

        if err:
            self.device_combo.addItem("未检测到设备")
            self._append_log(f"[检测] {err}")
            self._refresh_empty_prompt()
            return

        if not devices:
            self.device_combo.addItem("未插入 iPhone")
            self._append_log("[检测] Apple USB 驱动正常，等待连接 iPhone。")
            self._refresh_empty_prompt()
            return

        for d in devices:
            self.device_combo.addItem(d.display_label)
            if d.note:
                self._append_log(f"[提示] {d.display_label}: {d.note}")

        self.screen_widget.set_device_product_type(devices[0].product_type)
        self._append_log(f"[检测] 发现 {len(devices)} 台设备: {devices[0].display_label}")
        self._refresh_empty_prompt()

        first = devices[0]
        if first.paired and not self.bundle_edit.text().strip():
            def _scan_wda(udid: str) -> None:
                ids = find_wda_bundle_ids(udid)
                if ids:
                    self.wda_bundle_found.emit(ids[0])
                    self.log_bridge.emit(f"[WDA] 自动识别包名: {ids[0]}")

            threading.Thread(target=_scan_wda, args=(first.udid,), daemon=True).start()

    def _on_wda_bundle_found(self, bundle_id: str) -> None:
        if not self.bundle_edit.text().strip():
            self.bundle_edit.setText(bundle_id)

    def _on_launch_wda(self) -> None:
        dev = self._selected_device()
        if not dev:
            self._refresh_devices()
            dev = self._selected_device()
        if not dev:
            QMessageBox.warning(self, "未检测到 iPhone", "请先通过 USB 数据线连接 iPhone 并轻点“信任”。")
            return

        bundle_id = self.bundle_edit.text().strip()
        if not bundle_id:
            ids = find_wda_bundle_ids(dev.udid)
            bundle_id = ids[0] if ids else "com.facebook.WebDriverAgentRunner.xctrunner"
            self.bundle_edit.setText(bundle_id)

        ok, msg = self._wda_proc_mgr.launch_wda(dev.udid, bundle_id, ios_major=dev.ios_major)
        self._append_log(msg)
        if not ok:
            QMessageBox.information(self, "提示", msg)

    def _toggle_connect(self) -> None:
        if self._connected:
            self._disconnect()
            return
        self._connect_live_iphone()

    def _connect_live_iphone(self) -> None:
        # Refresh device list automatically in case user just plugged in
        if self._selected_device() is None:
            self._refresh_devices()

        self._stop_stream_and_forwarders()
        self._is_demo = False
        self._demo_state = None

        wda_port = self.wda_port_spin.value()
        mjpeg_port = self.mjpeg_port_spin.value()
        dev = self._selected_device()

        if dev is not None:
            try:
                self._wda_fwd = UsbPortForwarder(dev.udid, wda_port, 8100)
                self._wda_fwd.start()
                self._mjpeg_fwd = UsbPortForwarder(dev.udid, mjpeg_port, 9100)
                self._mjpeg_fwd.start()
                self._append_log(f"[USB] 已转发本地端口 {wda_port}->8100, {mjpeg_port}->9100")
            except OSError as exc:
                self._append_log(f"[提示] 端口可能已转发 ({exc})，直接尝试连接。")
        else:
            self._append_log(f"[提示] 未检测到 USB 设备，尝试连接本机端口 {wda_port}/{mjpeg_port}。")

        self._wda_client = WDAClient(host="127.0.0.1", port=wda_port)
        self._connected = True
        self._set_connect_button_style(True)
        self.demo_link_btn.setText("演示模式")
        self.telemetry_pill.setText("连接中…")
        self.stats_lbl.setText("正在连接 iPhone…")
        self.screen_widget.set_empty_state(
            title=(dev.name.strip() if dev else "正在连接 iPhone"),
            subtitle="正在启动服务并建立 USB 投屏通道…",
            button_text="取消",
            button_enabled=True,
        )

        selected_dev = dev
        bundle_id_snapshot = self.bundle_edit.text().strip()

        def _init_wda() -> None:
            import time as _time

            assert self._wda_client is not None

            if selected_dev is not None and not is_usb_port_open(selected_dev.udid, 8100):
                bid = bundle_id_snapshot
                if not bid:
                    found = find_wda_bundle_ids(selected_dev.udid)
                    if found:
                        bid = found[0]
                        self.wda_bundle_found.emit(bid)
                if bid:
                    self.log_bridge.emit(f"[自动启动] 后台拉起 WDA ({bid})…")
                    self._wda_proc_mgr.launch_wda(
                        selected_dev.udid, bid, ios_major=selected_dev.ios_major
                    )

            last_err: Optional[Exception] = None
            for attempt in range(25):
                if not self._connected or self._wda_client is None:
                    return
                try:
                    status = self._wda_client.check_status(timeout=2.5)
                    os_info = status.get("value", {}).get("os", {})
                    self.log_bridge.emit(
                        f"[WDA] 已连接 {os_info.get('name', 'iOS')} {os_info.get('version', '')}"
                    )
                    scr = self._wda_client.refresh_screen_info()
                    self.log_bridge.emit(
                        f"[屏幕] {scr.width}x{scr.height} (scale={scr.scale}x, {scr.orientation})"
                    )
                    self._wda_client.update_mjpeg_settings(
                        fps=self.fps_slider.value(),
                        quality=self.qual_slider.value(),
                        scale=self.scale_slider.value(),
                    )
                    return
                except WDAClientError as exc:
                    last_err = exc
                    if attempt == 0:
                        self.log_bridge.emit("[等待] 正在等待 WDA 就绪…")
                    _time.sleep(1.2)
            if last_err is not None:
                self.log_bridge.emit(f"[超时] 暂未连上 WDA ({last_err})")
                self.connection_state_hint.emit(
                    "连接超时",
                    "请解锁 iPhone 并确认已安装且信任 WDA，或打开“检查器 › 高级”查看日志",
                    "重试连接",
                    True,
                )

        self._executor.enqueue("初始化连接", _init_wda)

        self._stream_worker = StreamWorker(
            host="127.0.0.1",
            mjpeg_port=mjpeg_port,
            wda_port=wda_port,
            demo_state=None,
            parent=self,
        )
        self._stream_worker.frame_ready.connect(self._on_frame_ready)
        self._stream_worker.stats_updated.connect(self._on_stats_updated)
        self._stream_worker.status_changed.connect(self._append_log)
        self._stream_worker.error_occurred.connect(self._append_log)
        self._stream_worker.start()

    def _on_frame_ready(self) -> None:
        if self._stream_worker is None:
            return
        img = self._stream_worker.pop_latest_frame()
        if img is not None and not img.isNull():
            self.screen_widget.set_frame(img)

    def _toggle_demo_mode(self) -> None:
        if self._is_demo:
            self._disconnect()
            return

        self._stop_stream_and_forwarders()
        self._demo_state = DemoPhoneState()
        self._is_demo = True
        self._connected = True
        self._set_connect_button_style(True)
        self.demo_link_btn.setText("退出演示")

        self._stream_worker = StreamWorker(demo_state=self._demo_state, parent=self)
        self._stream_worker.frame_ready.connect(self._on_frame_ready)
        self._stream_worker.stats_updated.connect(self._on_stats_updated)
        self._stream_worker.status_changed.connect(self._append_log)
        self._stream_worker.start()

    def _stop_stream_and_forwarders(self) -> None:
        if self._stream_worker is not None:
            self._stream_worker.stop()
            self._stream_worker.wait(2000)
            self._stream_worker = None
        if self._wda_fwd is not None:
            self._wda_fwd.stop()
            self._wda_fwd = None
        if self._mjpeg_fwd is not None:
            self._mjpeg_fwd.stop()
            self._mjpeg_fwd = None
        if self._wda_client is not None:
            self._wda_client.close()
            self._wda_client = None

    def _disconnect(self) -> None:
        self._stop_stream_and_forwarders()
        self._connected = False
        self._is_demo = False
        self._demo_state = None
        self.screen_widget.clear_frame()
        self._refresh_empty_prompt()
        self._set_connect_button_style(False)
        self.demo_link_btn.setText("演示模式")
        self.telemetry_pill.setText("未连接")
        self.stats_lbl.setText("等待连接…")
        self._append_log("[连接] 已断开。")

    def _on_stats_updated(self, fps: float, w: int, h: int, mode: str) -> None:
        rtt_txt = ""
        if self._wda_client and self._wda_client.last_rtt_ms > 0:
            rtt_txt = f" · {self._wda_client.last_rtt_ms:.0f} ms"
        self.telemetry_pill.setText(f"{fps:.0f} FPS{rtt_txt}")
        self.stats_lbl.setText(f"{fps:.1f} FPS · {w}×{h}{rtt_txt}")

    # ------------------------------------------------------------------
    # Touch, Gesture & Keyboard Handlers
    # ------------------------------------------------------------------

    def _on_tap(self, nx: float, ny: float, fw: int, fh: int) -> None:
        if self._is_demo and self._demo_state:
            x = int(round(nx * self._demo_state.width))
            y = int(round(ny * self._demo_state.height))
            self._demo_state.handle_tap(x, y)
            return
        if not self._wda_client:
            return
        client = self._wda_client
        x, y = client.map_normalized_point(nx, ny, fw, fh)
        self._executor.enqueue(f"点击({x},{y})", lambda: client.tap(x, y))

    def _on_long_press(self, nx: float, ny: float, hold_ms: int, fw: int, fh: int) -> None:
        if self._is_demo and self._demo_state:
            x = int(round(nx * self._demo_state.width))
            y = int(round(ny * self._demo_state.height))
            self._demo_state.last_event = f"长按 ({x}, {y}) {hold_ms}ms"
            return
        if not self._wda_client:
            return
        client = self._wda_client
        x, y = client.map_normalized_point(nx, ny, fw, fh)
        self._executor.enqueue(f"长按({x},{y})", lambda: client.long_press(x, y, hold_ms))

    def _on_swipe(
        self, nx1: float, ny1: float, nx2: float, ny2: float, dur_ms: int, fw: int, fh: int
    ) -> None:
        if self._is_demo and self._demo_state:
            x1 = int(round(nx1 * self._demo_state.width))
            y1 = int(round(ny1 * self._demo_state.height))
            x2 = int(round(nx2 * self._demo_state.width))
            y2 = int(round(ny2 * self._demo_state.height))
            self._demo_state.handle_swipe(x1, y1, x2, y2)
            return
        if not self._wda_client:
            return
        client = self._wda_client
        x1, y1 = client.map_normalized_point(nx1, ny1, fw, fh)
        x2, y2 = client.map_normalized_point(nx2, ny2, fw, fh)
        self._executor.enqueue(
            f"滑动({x1},{y1})->({x2},{y2})", lambda: client.swipe(x1, y1, x2, y2, dur_ms)
        )

    def _on_scroll(self, nx: float, ny: float, delta_y: int, fw: int, fh: int) -> None:
        if self._is_demo and self._demo_state:
            x = int(round(nx * self._demo_state.width))
            y = int(round(ny * self._demo_state.height))
            self._demo_state.handle_swipe(x, y, x, y + delta_y)
            return
        if not self._wda_client:
            return
        client = self._wda_client
        x, y = client.map_normalized_point(nx, ny, fw, fh)
        self._executor.enqueue(f"滚轮({delta_y})", lambda: client.scroll_at(x, y, delta_y, fw, fh))

    def _on_back(self, fw: int, fh: int) -> None:
        if self._is_demo and self._demo_state:
            self._demo_state.screen_page = "home"
            self._demo_state.last_event = "边缘返回"
            return
        if not self._wda_client:
            return
        client = self._wda_client
        self._executor.enqueue("边缘返回", lambda: client.swipe_back(fw, fh))

    def _on_direct_keys(self, text: str) -> None:
        if self._is_demo and self._demo_state:
            self._demo_state.handle_text(text)
            return
        if not self._wda_client:
            return
        client = self._wda_client
        self._executor.enqueue("键盘输入", lambda: client.send_keys(text))

    def _on_paste_text(self, text: str) -> None:
        if self._is_demo and self._demo_state:
            self._demo_state.handle_text(text)
            return
        if not self._wda_client:
            return
        client = self._wda_client

        def _do_paste() -> None:
            client.set_pasteboard(text)
            client.send_keys(text)

        self._executor.enqueue("粘贴文本", _do_paste)

    def _send_text_from_bar(self) -> None:
        text = self.text_input.text()
        if not text:
            return
        self.text_input.clear()
        if self._is_demo and self._demo_state:
            self._demo_state.handle_text(text)
            return
        if not self._wda_client:
            self._append_log("[提示] 请先连接 iPhone。")
            return
        client = self._wda_client
        self._executor.enqueue("发送文本", lambda: client.send_keys(text))

    def _sync_clipboard_to_phone(self) -> None:
        clip = QGuiApplication.clipboard().text()
        if not clip:
            self._append_log("[剪贴板] 电脑剪贴板为空。")
            return
        if self._is_demo and self._demo_state:
            self._demo_state.handle_text(clip)
            return
        if not self._wda_client:
            self._append_log("[提示] 请先连接 iPhone。")
            return
        client = self._wda_client

        def _sync() -> None:
            client.set_pasteboard(clip)
            self.log_bridge.emit(f"[剪贴板] 已同步 {len(clip)} 字到 iPhone 剪贴板。")

        self._executor.enqueue("同步剪贴板", _sync)

    # ------------------------------------------------------------------
    # Hardware Buttons & Quality Tuning
    # ------------------------------------------------------------------

    def _on_home(self) -> None:
        if self._is_demo and self._demo_state:
            self._demo_state.screen_page = "home"
            self._demo_state.last_event = "按下主屏幕键"
            return
        if self._wda_client:
            client = self._wda_client
            self._executor.enqueue("主屏幕", client.press_home)

    def _on_switcher(self) -> None:
        if self._is_demo and self._demo_state:
            self._demo_state.last_event = "多任务切换"
            return
        if self._wda_client:
            client = self._wda_client
            fw, fh = self.screen_widget.frame_size
            self._executor.enqueue("多任务", lambda: client.open_app_switcher(fw, fh))

    def _on_lock_toggle(self) -> None:
        if self._is_demo and self._demo_state:
            self._demo_state.locked = not self._demo_state.locked
            return
        if self._wda_client:
            client = self._wda_client

            def _toggle() -> None:
                locked = client.toggle_lock()
                self.log_bridge.emit("[按键] " + ("已锁屏" if locked else "已解锁"))

            self._executor.enqueue("锁屏/解锁", _toggle)

    def _on_volume(self, name: str) -> None:
        if self._is_demo and self._demo_state:
            delta = 10 if name == "volumeUp" else -10
            self._demo_state.volume = max(0, min(100, self._demo_state.volume + delta))
            return
        if self._wda_client:
            client = self._wda_client
            self._executor.enqueue(name, lambda: client.press_button(name))

    def _on_save_screenshot(self) -> None:
        frame: Optional[QImage] = self.screen_widget.current_frame
        if frame is None or frame.isNull():
            self._append_log("[截图] 暂无可保存画面。")
            return
        default_name = f"iPhone_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.png"
        path, _ = QFileDialog.getSaveFileName(
            self, "保存截图", os.path.join(os.getcwd(), default_name), "PNG 图片 (*.png)"
        )
        if not path:
            return
        if frame.save(path, "PNG"):
            self._append_log(f"[截图] 已保存: {path}")

    def _on_resync_screen(self) -> None:
        if not self._wda_client:
            return
        client = self._wda_client

        def _sync() -> None:
            scr = client.refresh_screen_info()
            self.log_bridge.emit(f"[屏幕] 已校准: {scr.width}×{scr.height} ({scr.orientation})")

        self._executor.enqueue("校准屏幕", _sync)

    def _on_apply_quality(self) -> None:
        fps = self.fps_slider.value()
        qual = self.qual_slider.value()
        scale = self.scale_slider.value()
        if not self._wda_client:
            self._append_log(f"[画质] 已设定 ({fps}fps · {qual}% · {scale}%)")
            return
        client = self._wda_client

        def _apply() -> None:
            client.update_mjpeg_settings(fps=fps, quality=qual, scale=scale)
            self.log_bridge.emit(f"[画质] 已应用 ({fps}fps · {qual}% · {scale}%)")

        self._executor.enqueue("应用画质", _apply)

    def keyPressEvent(self, event) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_Escape and self.input_bar_widget.isVisible():
            self.keyboard_tool.setChecked(False)
            return
        super().keyPressEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802
        self._stop_stream_and_forwarders()
        self._wda_proc_mgr.stop_all()
        self._executor.stop()
        self._executor.wait(1500)
        super().closeEvent(event)
