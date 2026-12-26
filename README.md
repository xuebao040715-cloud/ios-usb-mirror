# iPhone 投屏 — Windows USB Screen Mirroring & Control

一款基于 **Python + PySide6 + pymobiledevice3 + WebDriverAgent (WDA)** 的 Windows 桌面工具，仅需一根 USB 数据线即可在 PC 屏幕上实时投影未越狱的 iPhone 画面，并用电脑鼠标、滚轮与键盘流畅操控 iPhone。

界面参考 macOS 原生「iPhone 镜像（iPhone Mirroring）」设计语言：深色融合标题栏、大圆角真机边框、按机型自动适配刘海/灵动岛、极简顶部线性图标栏与可收起的系统设置风检查器。

---

## 核心特性

- **纯软件 + USB 有线直连**：内置多线程 `usbmuxd` 端口转发器（本地 `8100 -> 8100` 控制通道、`9100 -> 9100` MJPEG 视频流通道），支持 iOS 16 / 17 / 18 / 27+（基于 `pymobiledevice3 --userspace` 免管理员隧道自动挂载开发者镜像并一键拉起 WDA）。
- **低延迟流畅体验**：自动关闭 WDA 的 `waitForIdleTimeout` / `animationCoolOffTimeout` / 无障碍全屏扫描，配合 Qt 零积压最新帧渲染队列，USB 实测稳定 **30+ FPS**。
- **完整鼠标与键盘反控**：
  - **左键单击 / 长按 / 拖拽**：绝对坐标点击、长按菜单、自由滑屏（自动适配横竖屏旋转）
  - **鼠标右键**：iOS 左边缘右滑返回上一页
  - **鼠标滚轮**：平滑上下滚动页面
  - **键盘与中文输入**：点击画面可直接键盘输入与 `Ctrl+V` 粘贴；点击顶部键盘图标按需展开底部中文输入栏与剪贴板同步
- **macOS 风格极简界面**：
  - 顶部线性图标栏：主屏幕 / 多任务切换 / 截图保存到 PC / 键盘输入 / 更多操作（音量、锁屏、返回、剪贴板）/ 检查器开关
  - 可收起右侧「检查器」：设备选择、macOS 分段画质预设（`流畅 | 均衡 | 清晰`）、折叠式「高级 ›」调试区（WDA 包名、端口、自定义画质滑块、实时日志）
  - 按 `ProductType` 自动适配真机顶部刘海（iPhone X–14）、灵动岛（iPhone 14 Pro / 15 / 16+）或无挖孔直屏（Home 键机型）
- **内置演示模式**：未连接真机时可直接点击「演示模式」体验全部 UI 与交互。

---

## 快速开始

### 1. 安装 Python 依赖（Windows 10/11, Python 3.10+）

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
```

双击 `启动投屏工具.bat` 或运行：

```powershell
.\.venv\Scripts\python main.py
```

### 2. 首次连接真机的一次性准备

1. **安装 Windows 苹果 USB 驱动**：
   - 安装苹果官方桌面版 `Apple Mobile Device Support`（或微软商店 **Apple Devices**），并确保 Windows Update 已安装最新的 `Apple Mobile Device USB Driver`。
   - 数据线连接 iPhone，解锁手机并轻点 **「信任此电脑」**。
2. **给 iPhone 安装 WebDriverAgent (WDA)**：
   - 从 Appium 官方 Releases（[`appium/appium-ios`](https://github.com/appium/appium-ios/releases)）获取真机 `WebDriverAgentRunner-Runner.zip` 并打包为 `.ipa`（`Payload/WebDriverAgentRunner-Runner.app/...`）。
   - 使用免费签名工具 [Sideloadly](https://sideloadly.io/) 登录个人 Apple ID 安装到手机。
   - 在手机上开启：**设置 → 通用 → VPN 与设备管理**（信任证书）以及 **设置 → 隐私与安全性 → 开发者模式**（重启生效）。
3. **一键连接**：打开软件点击手机中央的蓝色 **「连接」** 按钮，程序将自动挂载开发者镜像、拉起 WDA 并建立 USB 投屏与操控通道。

---

## 项目结构

```text
ios-usb-mirror/
├── main.py                  # 应用入口
├── requirements.txt         # Python 依赖列表
├── 启动投屏工具.bat           # Windows 一键无黑框启动脚本
├── core/
│   ├── device_manager.py    # usbmuxd 检测、USB 设备枚举、端口转发与 WDA/DDI 自动启动
│   ├── wda_client.py        # 低延迟 WebDriverAgent HTTP 客户端（W3C 触控/键盘/剪贴板/画质）
│   └── stream_worker.py     # 零积压 MJPEG 视频流解码线程、截图兜底与演示模式
└── ui/
    ├── icons.py             # Lucide 风格线性矢量图标与深色应用图标
    ├── screen_widget.py     # 大圆角真机画布、机型自适应刘海/灵动岛与极简空状态
    ├── main_window.py       # 主窗口、顶部线性图标栏、DWM 融合标题栏与可收起检查器
    └── setup_guide_dialog.py# 内置中文配置向导
```
