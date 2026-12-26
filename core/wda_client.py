"""WebDriverAgent (WDA) HTTP client for controlling iOS devices over USB."""

from __future__ import annotations

import base64
import threading
import time
from dataclasses import dataclass
from typing import Any, Optional

import requests
from requests.adapters import HTTPAdapter


@dataclass
class ScreenInfo:
    """Logical screen dimensions (in iOS points) and scale."""

    width: int = 390
    height: int = 844
    scale: float = 3.0
    orientation: str = "PORTRAIT"


class WDAClientError(RuntimeError):
    """Raised when a WebDriverAgent HTTP call fails."""


class WDAClient:
    """Thread-safe HTTP client for Appium WebDriverAgent over localhost/USB."""

    def __init__(self, host: str = "127.0.0.1", port: int = 8100, timeout: float = 5.0) -> None:
        self.base_url = f"http://{host}:{port}"
        self.timeout = timeout
        self._lock = threading.RLock()
        self._session_id: Optional[str] = None
        self.screen = ScreenInfo()
        self.last_rtt_ms: float = 0.0

        self._http = requests.Session()
        adapter = HTTPAdapter(pool_connections=6, pool_maxsize=12, max_retries=0)
        self._http.mount("http://", adapter)
        self._http.mount("https://", adapter)
        # Never route localhost USB WDA traffic through any system or env proxy
        self._http.trust_env = False
        self._http.proxies = {"http": None, "https": None}

    def close(self) -> None:
        try:
            self._http.close()
        except Exception:
            pass

    @property
    def session_id(self) -> Optional[str]:
        return self._session_id

    def _request(
        self,
        method: str,
        path: str,
        payload: Optional[dict[str, Any]] = None,
        timeout: Optional[float] = None,
    ) -> dict[str, Any]:
        url = f"{self.base_url}{path}"
        start = time.perf_counter()
        try:
            resp = self._http.request(
                method,
                url,
                json=payload,
                timeout=timeout or self.timeout,
            )
        except requests.RequestException as exc:
            raise WDAClientError(f"无法连接 WDA ({url}): {exc}") from exc
        finally:
            self.last_rtt_ms = (time.perf_counter() - start) * 1000.0

        try:
            data = resp.json()
        except ValueError:
            data = {"raw": resp.text}

        if resp.status_code >= 400:
            err_msg = ""
            if isinstance(data, dict):
                val = data.get("value")
                if isinstance(val, dict):
                    err_msg = val.get("message") or val.get("error") or str(val)
                else:
                    err_msg = str(val or data)
            raise WDAClientError(f"WDA HTTP {resp.status_code}: {err_msg}")
        return data

    def check_status(self, timeout: float = 2.0) -> dict[str, Any]:
        """Check if WDA is responsive and return its status payload."""
        data = self._request("GET", "/status", timeout=timeout)
        sid = data.get("sessionId")
        if sid:
            with self._lock:
                self._session_id = sid
        return data

    def ensure_session(self, force_new: bool = False) -> str:
        """Return an active WDA session ID, creating one if necessary."""
        with self._lock:
            if self._session_id and not force_new:
                return self._session_id

            if not force_new:
                try:
                    status = self.check_status(timeout=2.5)
                    sid = status.get("sessionId")
                    if sid:
                        self._session_id = sid
                        return sid
                except WDAClientError:
                    pass

            data = self._request(
                "POST",
                "/session",
                payload={
                    "capabilities": {
                        "alwaysMatch": {
                            "shouldWaitForQuiescence": False,
                            "waitForIdleTimeout": 0,
                            "animationCoolOffTimeout": 0,
                            "defaultActiveApplication": "com.apple.springboard",
                        }
                    }
                },
                timeout=8.0,
            )
            sid = data.get("sessionId") or (
                data.get("value", {}).get("sessionId")
                if isinstance(data.get("value"), dict)
                else None
            )
            if not sid:
                raise WDAClientError(f"创建 WDA 会话失败，返回内容: {data}")
            self._session_id = sid
            return sid

    def _session_request(
        self,
        method: str,
        suffix: str,
        payload: Optional[dict[str, Any]] = None,
        timeout: Optional[float] = None,
    ) -> dict[str, Any]:
        """Execute a session-scoped WDA call with 1 automatic session recovery retry."""
        sid = self.ensure_session()
        try:
            return self._request(method, f"/session/{sid}{suffix}", payload=payload, timeout=timeout)
        except WDAClientError as exc:
            msg = str(exc).lower()
            if "404" in msg or "invalid session" in msg or "session does not exist" in msg:
                sid = self.ensure_session(force_new=True)
                return self._request(
                    method, f"/session/{sid}{suffix}", payload=payload, timeout=timeout
                )
            raise

    def refresh_screen_info(self) -> ScreenInfo:
        """Query logical screen size (points), scale factor, and orientation."""
        size_resp = self._session_request("GET", "/window/size", timeout=3.0)
        val = size_resp.get("value", {})
        width = int(val.get("width", self.screen.width))
        height = int(val.get("height", self.screen.height))

        scale = self.screen.scale
        try:
            scr_resp = self._session_request("GET", "/wda/screen", timeout=2.0)
            sval = scr_resp.get("value", {})
            if isinstance(sval, dict) and "scale" in sval:
                scale = float(sval["scale"])
        except WDAClientError:
            pass

        orientation = "LANDSCAPE" if width > height else "PORTRAIT"
        try:
            ori_resp = self._session_request("GET", "/orientation", timeout=2.0)
            oval = ori_resp.get("value")
            if isinstance(oval, str) and oval:
                orientation = oval.upper()
        except WDAClientError:
            pass

        self.screen = ScreenInfo(width=width, height=height, scale=scale, orientation=orientation)
        return self.screen

    def map_normalized_point(
        self, nx: float, ny: float, frame_w: int, frame_h: int
    ) -> tuple[int, int]:
        """Map normalized (0..1) image coords to iOS logical point coords, handling rotation."""
        nx = max(0.0, min(1.0, nx))
        ny = max(0.0, min(1.0, ny))

        lw, lh = self.screen.width, self.screen.height
        # Ensure logical dimensions align with actual displayed video orientation
        if frame_w > 0 and frame_h > 0:
            frame_landscape = frame_w > frame_h
            logical_landscape = lw > lh
            if frame_landscape != logical_landscape:
                lw, lh = lh, lw

        x = int(round(nx * lw))
        y = int(round(ny * lh))
        x = max(0, min(lw - 1, x))
        y = max(0, min(lh - 1, y))
        return x, y

    # ------------------------------------------------------------------
    # Touch & Gesture Actions (W3C Actions API with legacy WDA fallback)
    # ------------------------------------------------------------------

    def _perform_pointer_actions(self, actions: list[dict[str, Any]], timeout: float = 6.0) -> None:
        payload = {
            "actions": [
                {
                    "type": "pointer",
                    "id": "finger1",
                    "parameters": {"pointerType": "touch"},
                    "actions": actions,
                }
            ]
        }
        self._session_request("POST", "/actions", payload=payload, timeout=timeout)

    def apply_low_latency_settings(self) -> None:
        """Disable WDA quiescence / animation waiting & active-app scan (cuts tap RTT by ~3x)."""
        self._session_request(
            "POST",
            "/appium/settings",
            payload={
                "settings": {
                    "defaultActiveApplication": "com.apple.springboard",
                    "waitForIdleTimeout": 0,
                    "animationCoolOffTimeout": 0,
                    "keyboardWaitTimeout": 0,
                    "snapshotMaxDepth": 1,
                    "shouldUseCompactResponses": True,
                    "maxTypingFrequency": 60,
                }
            },
            timeout=3.0,
        )

    def tap(self, x: int, y: int) -> None:
        try:
            self._perform_pointer_actions(
                [
                    {"type": "pointerMove", "duration": 0, "x": int(x), "y": int(y)},
                    {"type": "pointerDown", "button": 0},
                    {"type": "pause", "duration": 10},
                    {"type": "pointerUp", "button": 0},
                ]
            )
        except WDAClientError:
            # Fallback for older WDA builds
            self._session_request("POST", "/wda/tap/0", payload={"x": int(x), "y": int(y)})

    def double_tap(self, x: int, y: int) -> None:
        self._perform_pointer_actions(
            [
                {"type": "pointerMove", "duration": 0, "x": int(x), "y": int(y)},
                {"type": "pointerDown", "button": 0},
                {"type": "pause", "duration": 20},
                {"type": "pointerUp", "button": 0},
                {"type": "pause", "duration": 60},
                {"type": "pointerDown", "button": 0},
                {"type": "pause", "duration": 20},
                {"type": "pointerUp", "button": 0},
            ]
        )

    def long_press(self, x: int, y: int, duration_ms: int = 750) -> None:
        dur = max(350, min(5000, int(duration_ms)))
        try:
            self._perform_pointer_actions(
                [
                    {"type": "pointerMove", "duration": 0, "x": int(x), "y": int(y)},
                    {"type": "pointerDown", "button": 0},
                    {"type": "pause", "duration": dur},
                    {"type": "pointerUp", "button": 0},
                ],
                timeout=max(6.0, dur / 1000.0 + 3.0),
            )
        except WDAClientError:
            self._session_request(
                "POST",
                "/wda/touchAndHold",
                payload={"x": int(x), "y": int(y), "duration": dur / 1000.0},
            )

    def swipe(
        self,
        x1: int,
        y1: int,
        x2: int,
        y2: int,
        duration_ms: int = 200,
        hold_end_ms: int = 0,
    ) -> None:
        dur = max(50, min(3000, int(duration_ms)))
        actions: list[dict[str, Any]] = [
            {"type": "pointerMove", "duration": 0, "x": int(x1), "y": int(y1)},
            {"type": "pointerDown", "button": 0},
            {"type": "pause", "duration": 5},
            {"type": "pointerMove", "duration": dur, "x": int(x2), "y": int(y2)},
        ]
        if hold_end_ms > 0:
            actions.append({"type": "pause", "duration": int(hold_end_ms)})
        actions.append({"type": "pointerUp", "button": 0})

        try:
            self._perform_pointer_actions(
                actions, timeout=max(6.0, (dur + hold_end_ms) / 1000.0 + 3.0)
            )
        except WDAClientError:
            self._session_request(
                "POST",
                "/wda/dragfromtoforduration",
                payload={
                    "fromX": int(x1),
                    "fromY": int(y1),
                    "toX": int(x2),
                    "toY": int(y2),
                    "duration": dur / 1000.0,
                },
            )

    def scroll_at(self, x: int, y: int, delta_y: int, frame_w: int = 0, frame_h: int = 0) -> None:
        """Translate mouse wheel scroll into a natural vertical swipe."""
        lw, lh = self.screen.width, self.screen.height
        if frame_w > 0 and frame_h > 0 and (frame_w > frame_h) != (lw > lh):
            lw, lh = lh, lw
        y2 = max(12, min(lh - 12, int(y + delta_y)))
        if abs(y2 - y) < 8:
            return
        self.swipe(x, y, x, y2, duration_ms=170)

    def swipe_back(self, frame_w: int = 0, frame_h: int = 0) -> None:
        """Perform iOS left-edge swipe-to-go-back gesture."""
        lw, lh = self.screen.width, self.screen.height
        if frame_w > 0 and frame_h > 0 and (frame_w > frame_h) != (lw > lh):
            lw, lh = lh, lw
        self.swipe(4, int(lh * 0.5), int(lw * 0.65), int(lh * 0.5), duration_ms=220)

    def open_app_switcher(self, frame_w: int = 0, frame_h: int = 0) -> None:
        """Swipe up from bottom edge and pause briefly to open iOS App Switcher."""
        lw, lh = self.screen.width, self.screen.height
        if frame_w > 0 and frame_h > 0 and (frame_w > frame_h) != (lw > lh):
            lw, lh = lh, lw
        self.swipe(
            int(lw * 0.5),
            max(10, lh - 4),
            int(lw * 0.5),
            int(lh * 0.58),
            duration_ms=280,
            hold_end_ms=350,
        )

    # ------------------------------------------------------------------
    # Keyboard, Clipboard, Hardware Buttons & Settings
    # ------------------------------------------------------------------

    def send_keys(self, text: str) -> None:
        """Type text (supports ASCII, UTF-8 Chinese, \\n for Return, \\b for Backspace)."""
        if not text:
            return
        self._session_request("POST", "/wda/keys", payload={"value": list(text)}, timeout=8.0)

    def set_pasteboard(self, text: str) -> None:
        """Sync text from PC clipboard into iPhone pasteboard."""
        encoded = base64.b64encode(text.encode("utf-8")).decode("ascii")
        self._session_request(
            "POST",
            "/wda/setPasteboard",
            payload={"content": encoded, "contentType": "plaintext"},
        )

    def get_pasteboard(self) -> str:
        """Read plaintext from iPhone pasteboard."""
        resp = self._session_request(
            "POST",
            "/wda/getPasteboard",
            payload={"contentType": "plaintext"},
        )
        b64 = resp.get("value", "")
        if not b64:
            return ""
        try:
            return base64.b64decode(b64).decode("utf-8", errors="replace")
        except Exception:
            return str(b64)

    def press_home(self) -> None:
        try:
            self._request("POST", "/wda/homescreen", payload={})
        except WDAClientError:
            self.press_button("home")

    def press_button(self, button_name: str) -> None:
        """Press hardware button: home, volumeUp, volumeDown."""
        self._session_request("POST", "/wda/pressButton", payload={"name": button_name})

    def toggle_lock(self) -> bool:
        """Lock screen if unlocked, or unlock if locked. Returns new locked state."""
        locked = False
        try:
            resp = self._request("GET", "/wda/locked", timeout=2.5)
            locked = bool(resp.get("value", False))
        except WDAClientError:
            pass

        if locked:
            self._request("POST", "/wda/unlock", payload={})
            return False
        self._request("POST", "/wda/lock", payload={})
        return True

    def take_screenshot(self, timeout: float = 4.0) -> bytes:
        """Capture PNG screenshot bytes via WDA /screenshot."""
        resp = self._request("GET", "/screenshot", timeout=timeout)
        b64 = resp.get("value")
        if not b64 or not isinstance(b64, str):
            raise WDAClientError("WDA 未返回有效的截图数据")
        return base64.b64decode(b64)

    def update_mjpeg_settings(self, fps: int = 45, quality: int = 35, scale: int = 50) -> None:
        """Configure WDA MJPEG server streaming quality, framerate, scale, and ultra-low latency."""
        self._session_request(
            "POST",
            "/appium/settings",
            payload={
                "settings": {
                    "defaultActiveApplication": "com.apple.springboard",
                    "waitForIdleTimeout": 0,
                    "animationCoolOffTimeout": 0,
                    "keyboardWaitTimeout": 0,
                    "snapshotMaxDepth": 1,
                    "shouldUseCompactResponses": True,
                    "mjpegServerFramerate": max(5, min(60, int(fps))),
                    "mjpegServerScreenshotQuality": max(10, min(100, int(quality))),
                    "mjpegScalingFactor": max(20, min(100, int(scale))),
                }
            },
        )
