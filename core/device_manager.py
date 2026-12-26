"""USB device discovery, Apple usbmuxd check, USB TCP port forwarding, and WDA launcher."""

from __future__ import annotations

import asyncio
import ctypes
import inspect
import os
import socket
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional


def _get_cli_python() -> str:
    """Return python.exe path even when the GUI itself runs under pythonw.exe."""
    exe = sys.executable
    if sys.platform == "win32" and exe.lower().endswith("pythonw.exe"):
        candidate = exe[:-11] + "python.exe"
        if os.path.exists(candidate):
            return candidate
    return exe


def is_usb_port_open(udid: str, remote_port: int = 8100) -> bool:
    """Quickly test whether a TCP port (e.g. WDA 8100) is currently accepting connections on the iPhone."""
    try:
        sock = asyncio.run(_connect_usb_port_async(udid, remote_port))
        try:
            sock.close()
        except OSError:
            pass
        return True
    except Exception:
        return False


@dataclass
class IosDeviceInfo:
    """Metadata for a USB-connected iOS device."""

    udid: str
    name: str = "iPhone"
    ios_version: str = "Unknown"
    product_type: str = "iPhone"
    paired: bool = True
    note: str = ""

    @property
    def ios_major(self) -> int:
        try:
            return int(self.ios_version.split(".")[0])
        except Exception:
            return 0

    @property
    def display_label(self) -> str:
        clean_name = self.name.strip() or "iPhone"
        ver = f"iOS {self.ios_version}" if self.ios_version != "Unknown" else "未配对"
        return f"{clean_name} ({ver})"


def _run_maybe_async(result: Any) -> Any:
    """Execute awaitable return values transparently (supports pymobiledevice3 v11+ async APIs)."""
    if inspect.isawaitable(result):
        return asyncio.run(result)
    return result


def is_windows_admin() -> bool:
    """Return True if the current process runs with Windows Administrator privileges."""
    if sys.platform != "win32":
        return True
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def is_usbmuxd_running(timeout: float = 0.5) -> bool:
    """Check whether Apple Mobile Device Service (usbmuxd on 127.0.0.1:27015) is reachable."""
    try:
        with socket.create_connection(("127.0.0.1", 27015), timeout=timeout):
            return True
    except OSError:
        return False


async def _list_usb_devices_async() -> list[IosDeviceInfo]:
    from pymobiledevice3 import usbmux
    from pymobiledevice3.lockdown import create_using_usbmux

    mux_devices = usbmux.list_devices()
    if inspect.isawaitable(mux_devices):
        mux_devices = await mux_devices

    results: list[IosDeviceInfo] = []
    for dev in mux_devices:
        conn_type = getattr(dev, "connection_type", "USB")
        if isinstance(conn_type, str) and conn_type.upper() != "USB":
            continue
        udid = getattr(dev, "serial", "")
        if not udid:
            continue

        info = IosDeviceInfo(udid=udid)
        try:
            lockdown = create_using_usbmux(serial=udid, autopair=False)
            if inspect.isawaitable(lockdown):
                lockdown = await lockdown
            all_vals = getattr(lockdown, "all_values", None) or {}
            info.name = str(all_vals.get("DeviceName") or "iPhone")
            info.ios_version = str(all_vals.get("ProductVersion") or "Unknown")
            info.product_type = str(all_vals.get("ProductType") or "iPhone")
            info.paired = True
            close_fn = getattr(lockdown, "close", None)
            if callable(close_fn):
                closed = close_fn()
                if inspect.isawaitable(closed):
                    await closed
        except Exception as exc:
            info.paired = False
            info.name = "未信任的 iPhone"
            info.note = f"请在手机上点「信任此电脑」 ({exc})"
        results.append(info)
    return results


def list_usb_devices() -> tuple[list[IosDeviceInfo], Optional[str]]:
    """Enumerate USB-connected iPhones via pymobiledevice3 usbmux."""
    if not is_usbmuxd_running():
        return [], "未检测到 Apple Mobile Device Service（请先安装微软商店 Apple Devices 或 iTunes）"

    try:
        devices = asyncio.run(_list_usb_devices_async())
        return devices, None
    except Exception as exc:
        return [], f"读取 USB 设备列表失败: {exc}"


async def _find_wda_bundle_ids_async(udid: str) -> list[str]:
    from pymobiledevice3.lockdown import create_using_usbmux
    from pymobiledevice3.services.installation_proxy import InstallationProxyService

    lockdown = create_using_usbmux(serial=udid)
    if inspect.isawaitable(lockdown):
        lockdown = await lockdown

    try:
        svc = InstallationProxyService(lockdown=lockdown)
        apps = svc.get_apps(application_type="User")
        if inspect.isawaitable(apps):
            apps = await apps
        matches: list[str] = []
        for bundle_id in apps.keys():
            low = bundle_id.lower()
            if "webdriveragent" in low or low.endswith(".xctrunner"):
                matches.append(bundle_id)
        matches.sort(key=lambda b: (0 if "webdriveragentrunner" in b.lower() else 1, len(b)))
        return matches
    finally:
        close_fn = getattr(lockdown, "close", None)
        if callable(close_fn):
            closed = close_fn()
            if inspect.isawaitable(closed):
                await closed


def find_wda_bundle_ids(udid: str) -> list[str]:
    """Auto-discover installed WebDriverAgent runner bundle IDs on the connected iPhone."""
    try:
        return asyncio.run(_find_wda_bundle_ids_async(udid))
    except Exception:
        return []


async def _connect_usb_port_async(udid: str, remote_port: int) -> socket.socket:
    from pymobiledevice3 import usbmux

    mux_dev = usbmux.select_device(udid, connection_type="USB")
    if inspect.isawaitable(mux_dev):
        mux_dev = await mux_dev
    if mux_dev is None:
        mux_dev = usbmux.select_device(udid)
        if inspect.isawaitable(mux_dev):
            mux_dev = await mux_dev
    if mux_dev is None:
        raise RuntimeError(f"USB 设备已断开: {udid}")

    sock = mux_dev.connect(remote_port)
    if inspect.isawaitable(sock):
        sock = await sock
    # pymobiledevice3 v11+ returns a non-blocking socket; switch to blocking for threaded relay
    sock.setblocking(True)
    return sock


class UsbPortForwarder:
    """Pure-Python multithreaded USB TCP port forwarder (localhost:local_port -> iPhone:remote_port)."""

    def __init__(self, udid: str, local_port: int, remote_port: int) -> None:
        self.udid = udid
        self.local_port = local_port
        self.remote_port = remote_port
        self._stop_event = threading.Event()
        self._server_sock: Optional[socket.socket] = None
        self._accept_thread: Optional[threading.Thread] = None
        self._active_sockets: list[socket.socket] = []
        self._lock = threading.Lock()

    def start(self) -> None:
        if self._accept_thread and self._accept_thread.is_alive():
            return
        self._stop_event.clear()

        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind(("127.0.0.1", self.local_port))
        srv.listen(16)
        srv.settimeout(0.5)
        self._server_sock = srv

        self._accept_thread = threading.Thread(
            target=self._accept_loop,
            name=f"usb-fwd-{self.local_port}->{self.remote_port}",
            daemon=True,
        )
        self._accept_thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._server_sock:
            try:
                self._server_sock.close()
            except OSError:
                pass
            self._server_sock = None

        with self._lock:
            for s in self._active_sockets:
                try:
                    s.close()
                except OSError:
                    pass
            self._active_sockets.clear()

        if self._accept_thread and self._accept_thread.is_alive():
            self._accept_thread.join(timeout=1.5)

    def _register_sock(self, sock: socket.socket) -> None:
        with self._lock:
            self._active_sockets.append(sock)

    def _unregister_sock(self, sock: socket.socket) -> None:
        with self._lock:
            if sock in self._active_sockets:
                self._active_sockets.remove(sock)

    def _open_usb_socket(self) -> socket.socket:
        return asyncio.run(_connect_usb_port_async(self.udid, self.remote_port))

    def _accept_loop(self) -> None:
        assert self._server_sock is not None
        while not self._stop_event.is_set():
            try:
                client_sock, _ = self._server_sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break

            t = threading.Thread(
                target=self._handle_connection,
                args=(client_sock,),
                daemon=True,
            )
            t.start()

    def _handle_connection(self, client_sock: socket.socket) -> None:
        usb_sock: Optional[socket.socket] = None
        try:
            client_sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            usb_sock = self._open_usb_socket()
            try:
                usb_sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass

            self._register_sock(client_sock)
            self._register_sock(usb_sock)

            t1 = threading.Thread(
                target=self._pipe, args=(client_sock, usb_sock), daemon=True
            )
            t2 = threading.Thread(
                target=self._pipe, args=(usb_sock, client_sock), daemon=True
            )
            t1.start()
            t2.start()
            t1.join()
            t2.join()
        except Exception:
            pass
        finally:
            for s in (client_sock, usb_sock):
                if s is not None:
                    self._unregister_sock(s)
                    try:
                        s.close()
                    except OSError:
                        pass

    def _pipe(self, src: socket.socket, dst: socket.socket) -> None:
        try:
            while not self._stop_event.is_set():
                data = src.recv(32768)
                if not data:
                    break
                dst.sendall(data)
        except OSError:
            pass
        finally:
            try:
                dst.shutdown(socket.SHUT_WR)
            except OSError:
                pass


class WdaProcessManager:
    """Manages pymobiledevice3 WDA xcuitest runner (uses no-admin --userspace tunnel on iOS 17+)."""

    def __init__(self, log_callback: Callable[[str], None]) -> None:
        self._log = log_callback
        self._tunnel_proc: Optional[subprocess.Popen] = None
        self._wda_proc: Optional[subprocess.Popen] = None

    def _stream_output(self, proc: subprocess.Popen, prefix: str) -> None:
        if not proc.stdout:
            return
        try:
            for line in iter(proc.stdout.readline, ""):
                if not line:
                    break
                text = line.strip()
                if text:
                    self._log(f"[{prefix}] {text}")
        except Exception:
            pass

    def is_tunneld_running(self) -> bool:
        try:
            with socket.create_connection(("127.0.0.1", 49151), timeout=0.4):
                return True
        except OSError:
            return False

    def launch_wda(self, udid: str, bundle_id: str, ios_major: int = 17) -> tuple[bool, str]:
        """Auto-mount DeveloperDiskImage (if needed) and launch WebDriverAgent via xcuitest.

        On iOS 17+/27+, pymobiledevice3 v11+ supports --userspace in-process pure-Python tunnel,
        requiring no Administrator privileges or external tunneld daemon.
        """
        self.stop_wda()

        def _worker() -> None:
            creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            py_cli = _get_cli_python()
            sub_env = os.environ.copy()
            sub_env["PYTHONUTF8"] = "1"
            sub_env["PYTHONIOENCODING"] = "utf-8"

            # Step 1: Ensure DeveloperDiskImage (personalized/cryptex) is mounted
            if (ios_major >= 17 or ios_major == 0) and self.is_tunneld_running():
                mount_cmd = [
                    py_cli,
                    "-m",
                    "pymobiledevice3",
                    "mounter",
                    "auto-mount",
                    "--tunnel",
                    udid,
                ]
            else:
                mount_cmd = [
                    py_cli,
                    "-m",
                    "pymobiledevice3",
                    "mounter",
                    "auto-mount",
                    "--udid",
                    udid,
                ]
                if ios_major >= 17 or ios_major == 0:
                    mount_cmd.append("--userspace")

            self._log("[镜像] 正在检查开发者镜像 (DeveloperDiskImage)...")
            try:
                mproc = subprocess.Popen(
                    mount_cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    env=sub_env,
                    creationflags=creationflags,
                )
                self._stream_output(mproc, "DDI")
                rc = mproc.wait()
                if rc == 0:
                    self._log("[镜像] 开发者镜像已就绪！")
                else:
                    self._log(f"[镜像] 自动挂载返回码 {rc}（若已挂载可忽略）")
            except Exception as exc:
                self._log(f"[镜像] 自动挂载跳过: {exc}")

            # Step 2: Launch WDA via xcuitest
            cmd = [
                py_cli,
                "-m",
                "pymobiledevice3",
                "developer",
                "dvt",
                "xcuitest",
                bundle_id,
                "--env",
                "USE_PORT=8100",
                "--env",
                "MJPEG_SERVER_PORT=9100",
                "--udid",
                udid,
            ]
            if ios_major >= 17 or ios_major == 0:
                if self.is_tunneld_running():
                    cmd = [
                        py_cli,
                        "-m",
                        "pymobiledevice3",
                        "developer",
                        "dvt",
                        "xcuitest",
                        bundle_id,
                        "--env",
                        "USE_PORT=8100",
                        "--env",
                        "MJPEG_SERVER_PORT=9100",
                        "--tunnel",
                        udid,
                    ]
                    self._log("[WDA] 检测到本地 tunneld，通过隧道拉起 WDA...")
                else:
                    cmd.append("--userspace")
                    self._log("[WDA] 使用免管理员 userspace 隧道拉起 WDA...")
            else:
                self._log(f"[WDA] 正在通过 USB 直接拉起 WDA: {bundle_id}")

            self._wda_proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=sub_env,
                creationflags=creationflags,
            )
            self._stream_output(self._wda_proc, "WDA")

        threading.Thread(target=_worker, name="wda-launcher", daemon=True).start()
        return True, f"已开始挂载开发者镜像并拉起 WDA ({bundle_id})，请稍候 5-15 秒..."

    def stop_wda(self) -> None:
        if self._wda_proc and self._wda_proc.poll() is None:
            try:
                self._wda_proc.terminate()
                self._wda_proc.wait(timeout=2.0)
            except Exception:
                try:
                    self._wda_proc.kill()
                except Exception:
                    pass
        self._wda_proc = None

    def stop_all(self) -> None:
        self.stop_wda()
        if self._tunnel_proc and self._tunnel_proc.poll() is None:
            try:
                self._tunnel_proc.terminate()
                self._tunnel_proc.wait(timeout=2.0)
            except Exception:
                try:
                    self._tunnel_proc.kill()
                except Exception:
                    pass
        self._tunnel_proc = None
