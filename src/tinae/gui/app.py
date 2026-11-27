"""Main CustomTkinter application window wiring GUI panels to core orchestrator."""

from __future__ import annotations

import os
import queue
import threading
from tkinter import messagebox
from typing import Optional

import customtkinter as ctk

from tinae.core.i18n import I18nManager
from tinae.core.logger import DualLogger
from tinae.core.models import InstallConfig, LogRecord, SystemInfo
from tinae.core.orchestrator import (
    InstallOrchestrator,
    InstallProgress,
    OrchestratorResult,
)
from tinae.core.paths import get_logs_dir, resource_path
from tinae.core.resume_manager import (
    ResumeManagerError,
    consume_resume_state,
    schedule_auto_resume,
    trigger_system_reboot,
)
from tinae.core.runner import CommandRunner
from tinae.core.system_check import inspect_system
from tinae.gui.console_panel import ConsolePanel
from tinae.gui.env_panel import EnvPanel
from tinae.gui.options_panel import OptionsPanel
from tinae.gui.reboot_dialog import RebootDialog
from tinae.gui.top_bar import TopBar

POLL_INTERVAL_MS = 80


class TinaeApp(ctk.CTk):
    """Root application window for TINAE."""

    def __init__(self, *, resume: bool = False) -> None:
        super().__init__()
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self._i18n = I18nManager()
        self._logger = DualLogger()
        self._runner = CommandRunner(self._logger)
        self._orchestrator = InstallOrchestrator(self._logger, runner=self._runner)
        self._last_install_config: Optional[InstallConfig] = None

        self._log_queue: queue.Queue[LogRecord] = queue.Queue()
        self._event_queue: queue.Queue[object] = queue.Queue()
        self._logger.attach_queue(self._log_queue)

        self.title(f"{self._i18n.t('app.title')} — {self._i18n.t('app.subtitle')}")
        self.geometry("900x760")
        self.minsize(780, 660)

        icon_path = resource_path("assets/icons/tinae.ico")
        if icon_path.is_file():
            try:
                self.iconbitmap(str(icon_path))
            except Exception:
                pass

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        self._top_bar = TopBar(
            self,
            self._i18n,
            on_language_change=self._on_language_changed,
        )
        self._top_bar.grid(row=0, column=0, sticky="ew", padx=16, pady=(14, 8))

        self._env_panel = EnvPanel(self, self._i18n)
        self._env_panel.grid(row=1, column=0, sticky="ew", padx=16, pady=6)

        self._options_panel = OptionsPanel(self, self._i18n)
        self._options_panel.grid(row=2, column=0, sticky="ew", padx=16, pady=6)

        self._console_panel = ConsolePanel(
            self,
            self._i18n,
            on_install=self._start_install,
            on_cancel=self._cancel_install,
            on_open_logs=self._open_logs_folder,
        )
        self._console_panel.grid(row=3, column=0, sticky="nsew", padx=16, pady=(6, 14))

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(POLL_INTERVAL_MS, self._poll_queues)
        self._run_initial_system_check()
        if resume:
            self._handle_auto_resume()

    def _handle_auto_resume(self) -> None:
        """Consume saved resume state and auto-start installation if present."""
        saved_config = consume_resume_state(self._runner, self._logger)
        if saved_config is None:
            return
        self._env_panel.set_selected_target(saved_config.target)
        self._options_panel.apply_install_config(saved_config)
        self._logger.info(
            "Resuming WSA installation automatically after system restart...",
            source="gui",
        )
        self.after(250, self._start_install)

    def _run_initial_system_check(self) -> None:
        """Run ``inspect_system`` off the UI thread at startup."""
        def worker() -> None:
            info = inspect_system(self._logger)
            self._event_queue.put(info)

        threading.Thread(target=worker, name="tinae-sys-check", daemon=True).start()

    def _on_language_changed(self, _code: str) -> None:
        """Propagate language changes across every GUI panel."""
        self.title(f"{self._i18n.t('app.title')} — {self._i18n.t('app.subtitle')}")
        self._top_bar.refresh_texts()
        self._env_panel.refresh_texts()
        self._options_panel.refresh_texts()
        self._console_panel.refresh_texts()

    def _start_install(self) -> None:
        """Lock controls and launch the installation pipeline in a worker thread."""
        if self._orchestrator.is_running:
            return

        target = self._env_panel.get_selected_target()
        config = self._options_panel.build_install_config(target)
        self._last_install_config = config

        self._env_panel.set_controls_enabled(False)
        self._options_panel.set_controls_enabled(False)
        self._console_panel.set_running(True)

        self._orchestrator.start(
            config,
            on_progress=self._event_queue.put,
            on_complete=self._event_queue.put,
        )

    def _cancel_install(self) -> None:
        """Signal cooperative cancellation to the active orchestrator."""
        self._orchestrator.cancel()

    def _open_logs_folder(self) -> None:
        """Open ``%LOCALAPPDATA%\\TINAE\\logs`` in Windows Explorer."""
        logs_dir = get_logs_dir()
        if hasattr(os, "startfile"):
            os.startfile(str(logs_dir))  # type: ignore[attr-defined]

    def _poll_queues(self) -> None:
        """Drain log and orchestrator event queues on the main Tk thread."""
        while not self._log_queue.empty():
            try:
                record = self._log_queue.get_nowait()
            except queue.Empty:
                break
            self._console_panel.append_record(record)

        while not self._event_queue.empty():
            try:
                event = self._event_queue.get_nowait()
            except queue.Empty:
                break

            if isinstance(event, SystemInfo):
                self._env_panel.set_system_info(event)
            elif isinstance(event, InstallProgress):
                self._console_panel.set_progress(event)
            elif isinstance(event, OrchestratorResult):
                self._handle_completion(event)

        self.after(POLL_INTERVAL_MS, self._poll_queues)

    def _handle_completion(self, result: OrchestratorResult) -> None:
        """Re-enable controls and display final installation outcome."""
        self._env_panel.set_controls_enabled(True)
        self._options_panel.set_controls_enabled(True)
        self._console_panel.set_running(False)

        if result.reboot_required:
            dialog = RebootDialog(self, self._i18n)
            self.wait_window(dialog)
            decision = dialog.result

            if (
                decision.auto_resume or decision.restart_now
            ) and self._last_install_config is not None:
                try:
                    schedule_auto_resume(
                        self._last_install_config,
                        self._runner,
                        self._logger,
                    )
                except ResumeManagerError as exc:
                    messagebox.showerror(self._i18n.t("app.title"), str(exc))

            if decision.restart_now:
                try:
                    trigger_system_reboot(self._runner, self._logger)
                except ResumeManagerError as exc:
                    messagebox.showerror(self._i18n.t("app.title"), str(exc))
        elif result.success:
            messagebox.showinfo(
                self._i18n.t("app.title"),
                self._i18n.t("messages.install_success"),
            )
        elif not result.cancelled:
            messagebox.showerror(
                self._i18n.t("app.title"),
                self._i18n.t("messages.install_failed", error=result.error or "Unknown"),
            )

    def _on_close(self) -> None:
        """Cancel any active work, close DualLogger, and exit cleanly."""
        if self._orchestrator.is_running:
            self._orchestrator.cancel()
        self._logger.detach_queue(self._log_queue)
        self._logger.close()
        self.destroy()
