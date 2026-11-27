"""Compact standalone window for double-click ``--install-apk`` deployment."""

from __future__ import annotations

import queue
import threading
from pathlib import Path
from tkinter import messagebox

import customtkinter as ctk

from tinae.core.adb_manager import (
    connect_wsa,
    ensure_platform_tools,
    install_apk,
)
from tinae.core.i18n import I18nManager
from tinae.core.logger import DualLogger
from tinae.core.paths import resource_path
from tinae.core.runner import CommandRunner

POLL_INTERVAL_MS = 80


class ApkInstallerWindow(ctk.CTk):
    """Lightweight progress window for installing a single ``.apk`` via ADB."""

    def __init__(self, apk_path: Path) -> None:
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self._apk_path = apk_path
        self._i18n = I18nManager()
        self._logger = DualLogger()
        self._runner = CommandRunner(self._logger)
        self._queue: queue.Queue[tuple[str, object]] = queue.Queue()

        self.title(self._i18n.t("apk_installer.title"))
        self.geometry("460x190")
        self.resizable(False, False)

        icon_path = resource_path("assets/icons/tinae.ico")
        if icon_path.is_file():
            try:
                self.iconbitmap(str(icon_path))
            except Exception:
                pass

        self.grid_columnconfigure(0, weight=1)

        self._status_label = ctk.CTkLabel(
            self,
            text=self._i18n.t("apk_installer.preparing", name=apk_path.name),
            wraplength=410,
            justify="left",
            font=ctk.CTkFont(size=13),
        )
        self._status_label.grid(row=0, column=0, sticky="w", padx=24, pady=(24, 14))

        self._progress_bar = ctk.CTkProgressBar(self)
        self._progress_bar.grid(row=1, column=0, sticky="ew", padx=24, pady=(0, 18))
        self._progress_bar.set(0.15)

        self._close_button = ctk.CTkButton(
            self,
            text=self._i18n.t("apk_installer.close_button"),
            width=110,
            command=self._on_close,
            state="disabled",
        )
        self._close_button.grid(row=2, column=0, sticky="e", padx=24, pady=(0, 18))

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(POLL_INTERVAL_MS, self._poll_queue)
        self._start_worker()

    def _start_worker(self) -> None:
        def worker() -> None:
            try:
                self._queue.put(
                    ("progress", (self._i18n.t("apk_installer.connecting"), 0.35))
                )
                adb_path = ensure_platform_tools(self._logger)
                connect_wsa(adb_path, self._runner, self._logger, launch_wsa=True)

                self._queue.put(
                    (
                        "progress",
                        (
                            self._i18n.t(
                                "apk_installer.installing", name=self._apk_path.name
                            ),
                            0.75,
                        ),
                    )
                )
                install_apk(adb_path, self._apk_path, self._runner, self._logger)
                self._queue.put(("done", (True, "")))
            except Exception as exc:
                self._logger.error(f"APK install failed: {exc}", source="apk_installer")
                self._queue.put(("done", (False, str(exc))))

        threading.Thread(target=worker, name="tinae-apk-install", daemon=True).start()

    def _poll_queue(self) -> None:
        while not self._queue.empty():
            try:
                kind, payload = self._queue.get_nowait()
            except queue.Empty:
                break

            if kind == "progress":
                msg, val = payload  # type: ignore[misc]
                self._status_label.configure(text=str(msg))
                self._progress_bar.set(float(val))
            elif kind == "done":
                ok, err = payload  # type: ignore[misc]
                self._close_button.configure(state="normal")
                if ok:
                    self._progress_bar.set(1.0)
                    msg = self._i18n.t(
                        "apk_installer.success", name=self._apk_path.name
                    )
                    self._status_label.configure(text=msg)
                    messagebox.showinfo(self._i18n.t("apk_installer.title"), msg)
                else:
                    msg = self._i18n.t(
                        "apk_installer.failed",
                        name=self._apk_path.name,
                        error=err,
                    )
                    self._status_label.configure(text=msg)
                    messagebox.showerror(self._i18n.t("apk_installer.title"), msg)
                return

        self.after(POLL_INTERVAL_MS, self._poll_queue)

    def _on_close(self) -> None:
        self._logger.close()
        self.destroy()
