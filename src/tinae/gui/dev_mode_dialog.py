"""Guided modal dialog when automatic Developer Mode toggle needs manual action."""

from __future__ import annotations

import os
import subprocess
from typing import Callable, Optional

import customtkinter as ctk

from ..core.i18n import I18nManager
from ..core.paths import get_app_data_dir
from ..core.wsa_installer import is_wsa_adb_port_open


class DevModeDialog(ctk.CTkToplevel):
    """Modal dialog guiding the user to enable WSA Developer Mode."""

    def __init__(
        self,
        master: ctk.CTk,
        i18n: I18nManager,
        *,
        on_verified: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(master)
        self._i18n = i18n
        self._on_verified = on_verified
        self._poll_id: Optional[str] = None
        self._closed = False

        self.title(i18n.t("dev_mode_dialog.title"))
        self.geometry("480x290")
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()
        self.protocol("WM_DELETE_WINDOW", self._on_skip)

        self.grid_columnconfigure(0, weight=1)

        body = ctk.CTkLabel(
            self,
            text=i18n.t("dev_mode_dialog.body"),
            justify="left",
            anchor="w",
            wraplength=430,
            font=ctk.CTkFont(size=13),
        )
        body.grid(row=0, column=0, sticky="ew", padx=20, pady=(18, 10))

        warn = ctk.CTkLabel(
            self,
            text=i18n.t("dev_mode_dialog.skip_warning"),
            justify="left",
            anchor="w",
            wraplength=430,
            text_color="#e04f5f",
            font=ctk.CTkFont(size=12),
        )
        warn.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 14))

        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 16))

        ctk.CTkButton(
            btn_row,
            text=i18n.t("dev_mode_dialog.open_settings"),
            command=self._open_wsa_settings,
            width=165,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btn_row,
            text=i18n.t("dev_mode_dialog.verify_now"),
            command=self._check_port_now,
            width=120,
            fg_color=("#16A34A", "#15803D"),
            hover_color=("#15803D", "#166534"),
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            btn_row,
            text=i18n.t("dev_mode_dialog.skip"),
            command=self._on_skip,
            width=80,
            fg_color=("gray60", "gray30"),
        ).pack(side="right")

        self._schedule_poll()

    def _open_wsa_settings(self) -> None:
        try:
            os.startfile("wsa-settings://")  # type: ignore[attr-defined]
        except OSError:
            pass

    def _schedule_poll(self) -> None:
        if not self._closed:
            self._poll_id = self.after(1500, self._poll_tick)

    def _poll_tick(self) -> None:
        if self._closed:
            return
        if not self._check_port_now():
            self._schedule_poll()

    def _check_port_now(self) -> bool:
        if is_wsa_adb_port_open():
            self._connect_adb_if_present()
            self._close()
            if self._on_verified is not None:
                self._on_verified()
            return True
        return False

    @staticmethod
    def _connect_adb_if_present() -> None:
        adb_exe = get_app_data_dir() / "wsa-pacman" / "embedded-tools" / "adb.exe"
        if adb_exe.is_file():
            try:
                subprocess.run(
                    [str(adb_exe), "connect", "127.0.0.1:58526"],
                    check=False,
                    capture_output=True,
                    timeout=5.0,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except (OSError, subprocess.SubprocessError):
                pass

    def _on_skip(self) -> None:
        self._close()

    def _close(self) -> None:
        self._closed = True
        if self._poll_id is not None:
            try:
                self.after_cancel(self._poll_id)
            except Exception:  # noqa: BLE001
                pass
            self._poll_id = None
        try:
            self.grab_release()
        except Exception:  # noqa: BLE001
            pass
        self.destroy()
