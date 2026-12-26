"""Apple Dark Mode styled setup guide sheet for Windows + iPhone WDA."""

from __future__ import annotations

import ctypes
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QPushButton, QTextBrowser, QVBoxLayout


GUIDE_HTML = """
<style>
  body { font-family: "Segoe UI Variable", "Segoe UI", "Microsoft YaHei UI", sans-serif; color: #F5F5F7; background: #1C1C1E; line-height: 1.7; font-size: 13px; }
  h2 { color: #F5F5F7; margin-top: 16px; margin-bottom: 8px; font-size: 15px; font-weight: 600; }
  code { background: #2C2C2E; color: #0A84FF; padding: 2px 6px; border-radius: 5px; font-family: Consolas, monospace; font-size: 12px; }
  .card { background: #2C2C2E; padding: 12px 14px; border-radius: 10px; margin: 8px 0 12px 0; }
  .muted { color: #98989D; font-size: 12px; }
  ol, ul { padding-left: 18px; margin: 6px 0; }
  li { margin-bottom: 5px; }
</style>

<h2>1. 安装 Apple USB 驱动（仅首次）</h2>
<div class="card">
  <ul>
    <li>从苹果官网安装 <b>Apple Mobile Device Support</b>（或微软商店安装 <b>Apple Devices</b>），并确保 Windows Update 已安装最新 <code>Apple Mobile Device USB Driver</code>。</li>
    <li>用数据线连接 iPhone 后解锁屏幕，轻点 <b>“信任此电脑”</b>。</li>
  </ul>
</div>

<h2>2. 在 iPhone 上安装 WDA 并开启开发者模式</h2>
<div class="card">
  <ol>
    <li>使用免费签名工具 <b>Sideloadly</b> 将 <code>wda_files/WebDriverAgentRunner-17.7.1.ipa</code> 签装到 iPhone。</li>
    <li>打开手机 <b>设置 → 通用 → VPN 与设备管理</b>，信任你的 Apple ID 开发者证书。</li>
    <li>打开手机 <b>设置 → 隐私与安全性 → 开发者模式</b> 并重启开启。</li>
  </ol>
  <p class="muted">个人免费 Apple ID 签名的 WDA 有效期为 7 天，到期后在 Sideloadly 重新点击 Start 即可一键续签。</p>
</div>

<h2>3. 一键投屏与手势快捷键</h2>
<div class="card">
  <ul>
    <li><b>左键单击 / 长按 / 拖拽</b>：点击、长按菜单、自由滑屏</li>
    <li><b>鼠标右键</b>：iOS 左边缘右滑返回上一页</li>
    <li><b>鼠标滚轮</b>：上下平滑滚动页面</li>
    <li><b>顶部键盘图标</b>：按需展开中文输入框，或在画面上直接键盘输入与 <code>Ctrl+V</code> 粘贴</li>
    <li><b>右上角 ⓘ 图标</b>：展开或收起右侧检查器（画质预设、设备选择与高级日志）</li>
  </ul>
</div>
"""


class SetupGuideDialog(QDialog):
    """Modal Apple-styled guide dialog."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("配置指南")
        self.resize(560, 540)
        self.setStyleSheet(
            """
            QDialog { background-color: #1C1C1E; color: #F5F5F7; }
            QTextBrowser { background-color: #1C1C1E; border: none; padding: 4px; }
            QPushButton {
                background-color: #0A84FF; color: #FFFFFF; border: none;
                border-radius: 8px; padding: 8px 24px; font-weight: 600;
            }
            QPushButton:hover { background-color: #2997FF; }
            """
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        browser = QTextBrowser(self)
        browser.setOpenExternalLinks(True)
        browser.setHtml(GUIDE_HTML)
        layout.addWidget(browser)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        close_btn = QPushButton("完成", self)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if sys.platform == "win32":
            try:
                hwnd = int(self.winId())
                dwmapi = ctypes.windll.dwmapi
                dark = ctypes.c_int(1)
                dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark), ctypes.sizeof(dark))
                cap = ctypes.c_int(0x001E1C1C)
                dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(cap), ctypes.sizeof(cap))
            except Exception:
                pass
