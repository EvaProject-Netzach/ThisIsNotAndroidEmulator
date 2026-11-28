"""Unit tests for Win32 auxiliary Settings window cleanup."""

from __future__ import annotations

import ctypes
from pathlib import Path
from unittest.mock import MagicMock

from tinae.core import window_cleanup
from tinae.core.logger import DualLogger


def test_close_auxiliary_settings_windows_posts_wm_close_to_wsa_only(
    monkeypatch, tmp_path: Path
) -> None:
    """Only WSA Settings and WsaClient Settings receive WM_CLOSE; system Settings stays open."""
    fake_windows = {
        101: ("Windows Subsystem for Android™ Settings", "wsaclient.exe", True),
        102: ("Settings", r"c:\windowsapps\microsoft\wsaclient.exe", True),
        103: ("Settings", r"c:\windows\immersivecontrolpanel\systemsettings.exe", True),
        104: ("TINAE — This Is Not Android Emulator", "tinae.exe", True),
    }
    posted: list[tuple[int, int]] = []

    class FakeUser32:
        def IsWindowVisible(self, hwnd: int) -> bool:
            return fake_windows[hwnd][2]

        def GetWindowTextLengthW(self, hwnd: int) -> int:
            return len(fake_windows[hwnd][0])

        def GetWindowTextW(self, hwnd: int, buf, _size: int) -> int:
            buf.value = fake_windows[hwnd][0]
            return len(buf.value)

        def GetWindowThreadProcessId(self, hwnd: int, pid_ptr) -> int:
            ctypes.cast(pid_ptr, ctypes.POINTER(ctypes.c_ulong))[0] = hwnd
            return 1

        def PostMessageW(self, hwnd: int, msg: int, _w: int, _l: int) -> bool:
            posted.append((hwnd, msg))
            return True

        def EnumWindows(self, cb, lparam: int) -> bool:
            for hwnd in fake_windows:
                cb(hwnd, lparam)
            return True

    fake_windll = MagicMock()
    fake_windll.user32 = FakeUser32()
    monkeypatch.setattr(window_cleanup.os, "name", "nt", raising=False)
    monkeypatch.setattr(window_cleanup.ctypes, "windll", fake_windll, raising=False)
    monkeypatch.setattr(
        window_cleanup,
        "_get_process_image_name",
        lambda pid: fake_windows[pid][1],
    )

    logger = DualLogger(log_file=tmp_path / "win_close.log")
    closed = window_cleanup.close_auxiliary_settings_windows(logger)
    logger.close()

    assert closed == 2
    assert posted == [
        (101, window_cleanup.WM_CLOSE),
        (102, window_cleanup.WM_CLOSE),
    ]
