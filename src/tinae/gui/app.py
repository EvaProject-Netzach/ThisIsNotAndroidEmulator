"""Main CustomTkinter application window wiring GUI panels to core orchestrator."""

from __future__ import annotations

import os
import queue
import threading
from dataclasses import dataclass
from tkinter import messagebox
from typing import Optional

import customtkinter as ctk

from tinae.core.i18n import I18nManager
from tinae.core.logger import DualLogger
from tinae.core.models import InstallConfig, LogRecord, SystemInfo
from tinae.core.orchestrator import (
    InstallOrchestrator,
    InstallProgress,
    InstallStage,
    OrchestratorResult,
)
from tinae.core.paths import get_logs_dir, resource_path
from tinae.core.resume_manager import (
    ResumeManagerError,
    clear_resume_state,
    load_resume_state,
    save_resume_state,
    trigger_system_reboot,
)
from tinae.core.runner import CommandRunner
from tinae.core.status_inspector import (
    InstallationState,
    InstallationStatusReport,
    inspect_installation_status,
)
from tinae.core.system_check import inspect_system
from tinae.core.uninstaller import UninstallResult, run_uninstall
from tinae.core.window_cleanup import close_auxiliary_settings_windows
from tinae.core.wsa_installer import is_wsa_adb_port_open, launch_wsa
from tinae.gui.console_panel import ConsolePanel
from tinae.gui.dev_mode_dialog import DevModeDialog
from tinae.gui.final_step_dialog import FinalStepDialog
from tinae.gui.env_panel import EnvPanel
from tinae.gui.options_panel import OptionsPanel
from tinae.gui.reboot_dialog import RebootDialog
from tinae.gui.top_bar import TopBar
from tinae.gui.uninstall_dialog import UninstallDialog

POLL_INTERVAL_MS = 80


@dataclass(frozen=True)
class _StartupCheckResult:
    """Bundled startup environment, status report, and resume state."""

    system_info: SystemInfo
    status_report: InstallationStatusReport
    resume_config: Optional[InstallConfig]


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
        self._pending_auto_close: bool = False

        self._log_queue: queue.Queue[LogRecord] = queue.Queue()
        self._event_queue: queue.Queue[object] = queue.Queue()
        self._logger.attach_queue(self._log_queue)

        self.title(f"{self._i18n.t('app.title')} — {self._i18n.t('app.subtitle')}")
        self.geometry("940x710")
        self.minsize(880, 660)
        self._resize_after_id: Optional[str] = None
        self.bind("<Configure>", self._on_window_configure)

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
        self._top_bar.grid(row=0, column=0, sticky="ew", padx=16, pady=(8, 4))

        self._env_panel = EnvPanel(self, self._i18n)
        self._env_panel.grid(row=1, column=0, sticky="ew", padx=16, pady=3)

        self._options_panel = OptionsPanel(self, self._i18n)
        self._options_panel.grid(row=2, column=0, sticky="ew", padx=16, pady=3)

        self._console_panel = ConsolePanel(
            self,
            self._i18n,
            on_install=self._start_install,
            on_continue=self._continue_install,
            on_cancel=self._cancel_install,
            on_uninstall=self._start_uninstall,
            on_verify=self._verify_installation,
            on_open_logs=self._open_logs_folder,
            on_launch_wsa=self._launch_wsa,
            on_fix=self._fix_installation,
        )
        self._console_panel.grid(row=3, column=0, sticky="nsew", padx=16, pady=(3, 8))
        self._auto_fit_geometry()

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.after(POLL_INTERVAL_MS, self._poll_queues)
        self._run_initial_system_check()

    def _auto_fit_geometry(self) -> tuple[int, int]:
        """Size window dynamically so console (8+ lines) and bottom banner fit comfortably."""
        self.update_idletasks()
        max_h = max(680, int(self.winfo_screenheight() * 0.90))
        req_h = min(max(self.winfo_reqheight() + 16, 720), max_h)
        self.geometry(f"980x{req_h}")
        self.minsize(920, min(req_h, 680))
        return 980, req_h

    def _run_initial_system_check(self) -> None:
        """Run ``inspect_system``, status inspection, and resume check off the UI thread."""
        self._console_panel.set_status_state(InstallationState.CALCULATING)

        def worker() -> None:
            info = inspect_system(self._logger, runner=self._runner)
            report = inspect_installation_status(self._logger, runner=self._runner)
            resume_cfg = load_resume_state(logger=self._logger)
            self._event_queue.put(
                _StartupCheckResult(
                    system_info=info,
                    status_report=report,
                    resume_config=resume_cfg,
                )
            )

        threading.Thread(target=worker, name="tinae-sys-check", daemon=True).start()

    def _verify_installation(self) -> None:
        """Run real system status inspection on demand and log each check."""
        self._console_panel.set_status_state(InstallationState.VERIFYING)

        def worker() -> None:
            report = inspect_installation_status(self._logger, runner=self._runner)
            for item in report.checks:
                mark = "OK" if item.ok else "MISSING"
                self._logger.info(
                    f"[Verify] {item.name}: {mark} ({item.detail})",
                    source="status_inspector",
                )
            self._event_queue.put(report)

        threading.Thread(target=worker, name="tinae-verify", daemon=True).start()

    def _handle_startup_check(self, startup: _StartupCheckResult) -> None:
        """Apply the 3 install button states and bottom banner from startup inspection."""
        self._env_panel.set_system_info(startup.system_info)
        self._env_panel.set_os_supported(startup.system_info.os_supported)
        self._console_panel.set_os_supported(startup.system_info.os_supported)
        self._console_panel.set_virtualization_status(
            startup.system_info.virtualization_enabled,
            startup.system_info.board_manufacturer,
            startup.system_info.board_product,
        )
        self._console_panel.set_status_report(startup.status_report)
        dism_ready = startup.status_report.dism_ready

        if startup.status_report.wsa_installed:
            self._console_panel.set_install_state("already_installed")
        elif startup.resume_config is not None and dism_ready:
            self._env_panel.set_selected_target(startup.resume_config.target)
            self._options_panel.apply_install_config(startup.resume_config)
            self._console_panel.set_install_state("resume_pending")
            self._logger.info(
                "Saved post-reboot options restored. Click 'Continue and Finish' to complete installation.",
                source="gui",
            )
        else:
            self._console_panel.set_install_state("ready")

    def _continue_install(self) -> None:
        """Clear saved resume state and continue installation after reboot."""
        clear_resume_state(logger=self._logger)
        self._start_install()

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
        if (
            self._env_panel._system_info is not None
            and (
                not self._env_panel._system_info.os_supported
                or self._env_panel._system_info.virtualization_enabled is False
            )
        ):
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
            on_bring_to_front=lambda: self.after(0, self.bring_to_front),
        )

    def _on_window_configure(self, event: object) -> None:
        """Debounce window resize events to avoid layout flicker."""
        if getattr(event, "widget", None) is not self:
            return
        if self._resize_after_id is not None:
            try:
                self.after_cancel(self._resize_after_id)
            except Exception:  # noqa: BLE001
                pass
        self._resize_after_id = self.after(120, self._apply_debounced_resize)

    def _apply_debounced_resize(self) -> None:
        """Reflow warning label wrap length after window resize stops."""
        self._resize_after_id = None
        try:
            width = max(480, self.winfo_width() - 80)
            if hasattr(self._env_panel, "_ram_warning_label"):
                self._env_panel._ram_warning_label.configure(wraplength=width)
        except Exception:  # noqa: BLE001
            pass

    def _fix_installation(self) -> None:
        """Open the guided Final Step modal with native association & fallback."""
        dialog = FinalStepDialog(
            self,
            self._i18n,
            logger=self._logger,
            on_verified=self._verify_installation,
        )
        self.wait_window(dialog)

    def bring_to_front(self) -> None:
        """Raise TINAE above other windows (e.g. after WSA Settings minimizes)."""
        try:
            self.lift()
            self.attributes("-topmost", True)
            self.attributes("-topmost", False)
            self.focus_force()
        except Exception:  # noqa: BLE001 - best-effort window focus
            pass

    def _cancel_install(self) -> None:
        """Signal cooperative cancellation to the active orchestrator."""
        self._orchestrator.cancel()

    def _start_uninstall(self) -> None:
        """Confirm with the user and run uninstallation on a background thread."""
        if self._orchestrator.is_running:
            return

        dialog = UninstallDialog(self, self._i18n)
        self.wait_window(dialog)
        decision = dialog.result
        if not decision.confirmed:
            return

        self._env_panel.set_controls_enabled(False)
        self._options_panel.set_controls_enabled(False)
        self._console_panel.set_running(True, uninstalling=True)

        def on_progress(msg: str, pct: Optional[float]) -> None:
            self._event_queue.put(
                InstallProgress(stage=InstallStage.IDLE, message=msg, percent=pct)
            )

        def worker() -> None:
            res = run_uninstall(
                self._logger,
                revert_system_features=decision.revert_system_features,
                runner=self._runner,
                on_progress=on_progress,
            )
            self._event_queue.put(res)

        threading.Thread(
            target=worker, name="tinae-uninstall-worker", daemon=True
        ).start()

    def _open_logs_folder(self) -> None:
        """Open ``%LOCALAPPDATA%\\TINAE\\logs`` in Windows Explorer."""
        logs_dir = get_logs_dir()
        if hasattr(os, "startfile"):
            os.startfile(str(logs_dir))  # type: ignore[attr-defined]

    def _launch_wsa(self) -> None:
        """Launch WSA via ``wsa://`` URI."""
        launch_wsa(self._logger)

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

            if isinstance(event, _StartupCheckResult):
                self._handle_startup_check(event)
            elif isinstance(event, InstallationStatusReport):
                self._console_panel.set_status_report(event)
                if event.wsa_installed:
                    self._console_panel.set_install_state("already_installed")
                else:
                    self._console_panel.set_wsa_ready(False)
                if (
                    self._pending_auto_close
                    and event.state == InstallationState.INSTALLED_OK
                ):
                    self._pending_auto_close = False
                    close_auxiliary_settings_windows(self._logger)
                    self.bring_to_front()
            elif isinstance(event, SystemInfo):
                self._env_panel.set_system_info(event)
            elif isinstance(event, InstallProgress):
                self._console_panel.set_progress(event)
            elif isinstance(event, OrchestratorResult):
                self._handle_completion(event)
            elif isinstance(event, UninstallResult):
                self._handle_uninstall_completion(event)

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
                save_resume_state(self._last_install_config, logger=self._logger)

            if decision.restart_now:
                try:
                    trigger_system_reboot(self._runner, self._logger)
                except ResumeManagerError as exc:
                    messagebox.showerror(self._i18n.t("app.title"), str(exc))
        elif result.success:
            self._console_panel.set_install_state("already_installed")
            if (
                self._last_install_config is not None
                and self._last_install_config.enable_developer_mode
                and not is_wsa_adb_port_open()
            ):
                dialog = DevModeDialog(
                    self, self._i18n, on_verified=self._verify_installation
                )
                self.wait_window(dialog)
            self._pending_auto_close = True
            self._verify_installation()
            close_auxiliary_settings_windows(self._logger)
            self.bring_to_front()
            if (
                self._last_install_config is not None
                and self._last_install_config.associate_apk_files
            ):
                final_dialog = FinalStepDialog(
                    self,
                    self._i18n,
                    logger=self._logger,
                    on_verified=self._verify_installation,
                )
                self.wait_window(final_dialog)
            messagebox.showinfo(
                self._i18n.t("app.title"),
                self._i18n.t("messages.install_success"),
            )
        elif not result.cancelled:
            self._verify_installation()
            messagebox.showerror(
                self._i18n.t("app.title"),
                self._i18n.t("messages.install_failed", error=result.error or "Unknown"),
            )

    def _handle_uninstall_completion(self, result: UninstallResult) -> None:
        """Re-enable controls and prompt for reboot if DISM features were reverted."""
        self._env_panel.set_controls_enabled(True)
        self._options_panel.set_controls_enabled(True)
        self._console_panel.set_running(False)
        self._console_panel.set_wsa_ready(False)
        self._verify_installation()

        if result.reboot_required:
            dialog = RebootDialog(self, self._i18n)
            self.wait_window(dialog)
            if dialog.result.restart_now:
                try:
                    trigger_system_reboot(self._runner, self._logger)
                except ResumeManagerError as exc:
                    messagebox.showerror(self._i18n.t("app.title"), str(exc))
        elif result.success:
            self._console_panel.set_install_state("ready")
            messagebox.showinfo(
                self._i18n.t("app.title"),
                self._i18n.t("messages.uninstall_success"),
            )
        else:
            messagebox.showerror(
                self._i18n.t("app.title"),
                self._i18n.t(
                    "messages.uninstall_failed", error=result.error or "Unknown"
                ),
            )

    def _on_close(self) -> None:
        """Cancel any active work, close DualLogger, and exit cleanly."""
        if self._orchestrator.is_running:
            self._orchestrator.cancel()
        self._logger.detach_queue(self._log_queue)
        self._logger.close()
        self.destroy()
