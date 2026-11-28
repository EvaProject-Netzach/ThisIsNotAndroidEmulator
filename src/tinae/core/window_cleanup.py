"""Win32 WM_CLOSE cleanup for auxiliary WSA and Android Settings windows."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import os
from typing import Optional

from .logger import DualLogger

WM_CLOSE = 0x0010
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

_WSA_SETTINGS_PREFIXES = (
    "windows subsystem for android",
    "subsistema de windows para android",
)
_ANDROID_SETTINGS_TITLES = {"settings", "configuración"}


def _get_process_image_name(pid: int) -> str:
    """Return lowercase process executable path for ``pid`` on Windows."""
    if os.name != "nt" or not pid:
        return ""
    try:
        handle = ctypes.windll.kernel32.OpenProcess(
            PROCESS_QUERY_LIMITED_INFORMATION, False, pid
        )
        if not handle:
            return ""
        try:
            buf_len = wintypes.DWORD(512)
            buf = ctypes.create_unicode_buffer(512)
            ok = ctypes.windll.kernel32.QueryFullProcessImageNameW(
                handle, 0, buf, ctypes.byref(buf_len)
            )
            return buf.value.lower() if ok else ""
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    except (AttributeError, OSError):
        return ""


def close_auxiliary_settings_windows(
    logger: Optional[DualLogger] = None,
) -> int:
    """Send ``WM_CLOSE`` to auxiliary WSA/Android Settings UI windows.

    Closes only visible Settings UI windows (never killing ``vmmemWSA`` or the
    underlying Android VM).
    """
    if os.name != "nt":
        return 0

    user32 = getattr(ctypes, "windll", None)
    if user32 is None:
        return 0
    u32 = user32.user32

    closed = 0
    enum_proc_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def _callback(hwnd: int, _lparam: int) -> bool:
        nonlocal closed
        if not u32.IsWindowVisible(hwnd):
            return True
        length = u32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        u32.GetWindowTextW(hwnd, buf, length + 1)
        title_lower = buf.value.strip().lower()
        if not title_lower:
            return True

        should_close = title_lower.startswith(_WSA_SETTINGS_PREFIXES)
        if not should_close and title_lower in _ANDROID_SETTINGS_TITLES:
            pid = wintypes.DWORD(0)
            u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            proc_name = _get_process_image_name(pid.value)
            if proc_name.endswith("wsaclient.exe"):
                should_close = True

        if should_close:
            u32.PostMessageW(hwnd, WM_CLOSE, 0, 0)
            closed += 1
        return True

    try:
        u32.EnumWindows(enum_proc_type(_callback), 0)
    except (AttributeError, OSError):
        return closed

    if closed and logger is not None:
        logger.info(
            f"Closed {closed} auxiliary WSA/Android settings window(s).",
            source="window_cleanup",
        )
    return closed
