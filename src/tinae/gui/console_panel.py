"""Progress bar, action buttons, and live read-only execution console."""

from __future__ import annotations

from typing import Callable, Literal, Optional

import customtkinter as ctk

from tinae.core.i18n import I18nManager
from tinae.core.models import LogRecord
from tinae.core.orchestrator import InstallProgress
from tinae.core.status_inspector import InstallationState, InstallationStatusReport

InstallButtonState = Literal["ready", "resume_pending", "already_installed"]

_STATUS_COLORS = {
    InstallationState.CALCULATING: "#1E3A8A",
    InstallationState.VERIFYING: "#1E3A8A",
    InstallationState.NOT_INSTALLED: "#374151",
    InstallationState.PARTIALLY_INSTALLED: "#B45309",
    InstallationState.INSTALLED_OK: "#15803D",
}


class ConsolePanel(ctk.CTkFrame):
    """Displays installation controls, progress bar, and live DualLogger stream."""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        i18n: I18nManager,
        *,
        on_install: Callable[[], None],
        on_continue: Callable[[], None],
        on_cancel: Callable[[], None],
        on_uninstall: Callable[[], None],
        on_verify: Callable[[], None],
        on_open_logs: Callable[[], None],
        on_launch_wsa: Callable[[], None],
    ) -> None:
        super().__init__(master, corner_radius=10)
        self._i18n = i18n
        self._is_running = False
        self._install_state: InstallButtonState = "ready"
        self._last_report: Optional[InstallationStatusReport] = None
        self._transient_state: Optional[InstallationState] = InstallationState.CALCULATING

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        controls_row = ctk.CTkFrame(self, fg_color="transparent")
        controls_row.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 8))
        controls_row.grid_columnconfigure(2, weight=1)

        self._install_button = ctk.CTkButton(
            controls_row,
            text="",
            width=125,
            height=36,
            font=ctk.CTkFont(size=14, weight="bold"),
            command=on_install,
        )
        self._install_button.grid(row=0, column=0, padx=(0, 6))

        self._continue_button = ctk.CTkButton(
            controls_row,
            text="",
            width=145,
            height=36,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color=("gray65", "gray30"),
            command=on_continue,
            state="disabled",
        )
        self._continue_button.grid(row=0, column=1, padx=(0, 6))

        self._cancel_button = ctk.CTkButton(
            controls_row,
            text="",
            width=85,
            height=36,
            fg_color=("gray60", "gray30"),
            hover_color=("#DC2626", "#991B1B"),
            command=on_cancel,
            state="disabled",
        )
        self._cancel_button.grid(row=0, column=2, sticky="w", padx=(0, 6))

        self._verify_button = ctk.CTkButton(
            controls_row,
            text="",
            width=130,
            height=32,
            fg_color=("gray65", "gray28"),
            command=on_verify,
        )
        self._verify_button.grid(row=0, column=3, padx=(0, 6))

        self._uninstall_button = ctk.CTkButton(
            controls_row,
            text="",
            width=115,
            height=32,
            fg_color=("#7F1D1D", "#6B1D1D"),
            hover_color=("#991B1B", "#991B1B"),
            command=on_uninstall,
        )
        self._uninstall_button.grid(row=0, column=4, padx=(0, 6))

        self._launch_wsa_button = ctk.CTkButton(
            controls_row,
            text="",
            width=100,
            height=32,
            fg_color=("#16A34A", "#15803D"),
            hover_color=("#15803D", "#166534"),
            command=on_launch_wsa,
            state="disabled",
        )
        self._launch_wsa_button.grid(row=0, column=5, padx=(0, 6))

        self._open_logs_button = ctk.CTkButton(
            controls_row,
            text="",
            width=120,
            height=32,
            fg_color=("gray70", "gray28"),
            command=on_open_logs,
        )
        self._open_logs_button.grid(row=0, column=6, padx=(0, 6))

        self._clear_button = ctk.CTkButton(
            controls_row,
            text="",
            width=70,
            height=32,
            fg_color=("gray70", "gray28"),
            command=self.clear,
        )
        self._clear_button.grid(row=0, column=7)

        progress_row = ctk.CTkFrame(self, fg_color="transparent")
        progress_row.grid(row=1, column=0, sticky="ew", padx=16, pady=(0, 8))
        progress_row.grid_columnconfigure(0, weight=1)

        self._status_label = ctk.CTkLabel(
            progress_row,
            text="",
            anchor="w",
            font=ctk.CTkFont(size=12),
        )
        self._status_label.grid(row=0, column=0, sticky="ew", pady=(0, 4))

        self._progress_bar = ctk.CTkProgressBar(progress_row)
        self._progress_bar.grid(row=1, column=0, sticky="ew")
        self._progress_bar.set(0.0)

        self._textbox = ctk.CTkTextbox(
            self,
            wrap="none",
            font=ctk.CTkFont(family="Consolas", size=12),
            fg_color=("#111827", "#0B0F19"),
            text_color=("#E5E7EB", "#E5E7EB"),
            state="disabled",
        )
        self._textbox.grid(row=2, column=0, sticky="nsew", padx=16, pady=(0, 10))

        self._banner_frame = ctk.CTkFrame(
            self, corner_radius=8, fg_color=_STATUS_COLORS[InstallationState.CALCULATING]
        )
        self._banner_frame.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 14))
        self._banner_frame.grid_columnconfigure(0, weight=1)

        self._banner_title = ctk.CTkLabel(
            self._banner_frame,
            text="",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color="#FFFFFF",
            anchor="w",
        )
        self._banner_title.grid(row=0, column=0, sticky="w", padx=16, pady=(10, 2))

        self._banner_detail = ctk.CTkLabel(
            self._banner_frame,
            text="",
            font=ctk.CTkFont(size=12),
            text_color="#F3F4F6",
            anchor="w",
        )
        self._banner_detail.grid(row=1, column=0, sticky="w", padx=16, pady=(0, 10))

        self.refresh_texts()

    def append_record(self, record: LogRecord) -> None:
        """Append a formatted ``LogRecord`` to the read-only terminal box."""
        self._textbox.configure(state="normal")
        self._textbox.insert("end", record.format_line() + "\n")
        self._textbox.see("end")
        self._textbox.configure(state="disabled")

    def set_progress(self, progress: InstallProgress) -> None:
        """Update progress bar and stage label from an ``InstallProgress`` event."""
        detail = f" ({progress.detail})" if progress.detail else ""
        self._status_label.configure(text=f"{progress.message}{detail}")
        if progress.percent is not None:
            self._progress_bar.set(max(0.0, min(1.0, progress.percent / 100.0)))

    def set_install_state(self, state: InstallButtonState) -> None:
        """Apply one of the 3 install button states: ready, resume_pending, already_installed."""
        self._install_state = state
        if state == "already_installed":
            self._launch_wsa_button.configure(state="normal")
        self.refresh_texts()

    def set_running(self, running: bool, *, uninstalling: bool = False) -> None:
        """Toggle install/cancel/uninstall button states during operations."""
        self._is_running = running
        self._cancel_button.configure(
            state="normal" if (running and not uninstalling) else "disabled"
        )
        self.refresh_texts()

    def set_wsa_ready(self, ready: bool) -> None:
        """Enable or disable the Launch WSA button."""
        self._launch_wsa_button.configure(state="normal" if ready else "disabled")

    def set_status_state(self, state: InstallationState) -> None:
        """Display a transient status state (Calculating... / Verifying...)."""
        self._transient_state = state
        self._render_status_banner()

    def set_status_report(self, report: InstallationStatusReport) -> None:
        """Display a real inspected installation status report in the bottom banner."""
        self._transient_state = None
        self._last_report = report
        self._render_status_banner()

    def _render_status_banner(self) -> None:
        state = self._transient_state or (
            self._last_report.state
            if self._last_report is not None
            else InstallationState.CALCULATING
        )
        color = _STATUS_COLORS.get(state, "#374151")
        self._banner_frame.configure(fg_color=color)
        self._banner_title.configure(text=self._i18n.t(f"status.{state.value}"))

        if (
            self._transient_state is None
            and self._last_report is not None
            and state == InstallationState.PARTIALLY_INSTALLED
            and self._last_report.missing_summary
        ):
            self._banner_detail.configure(
                text=" • ".join(self._last_report.missing_summary)
            )
        else:
            self._banner_detail.configure(text="")

    def clear(self) -> None:
        """Clear all text from the console view."""
        self._textbox.configure(state="normal")
        self._textbox.delete("1.0", "end")
        self._textbox.configure(state="disabled")

    def refresh_texts(self) -> None:
        """Refresh all localized button labels and state styling."""
        if self._is_running:
            self._install_button.configure(
                text=self._i18n.t("actions.installing_button"),
                state="disabled",
            )
            self._continue_button.configure(
                text=self._i18n.t("actions.continue_finish_button"),
                state="disabled",
                fg_color=("gray65", "gray30"),
            )
            self._uninstall_button.configure(state="disabled")
        elif self._install_state == "already_installed":
            self._install_button.configure(
                text=self._i18n.t("actions.already_installed_button"),
                state="disabled",
                fg_color=("gray65", "gray30"),
            )
            self._continue_button.configure(
                text=self._i18n.t("actions.continue_finish_button"),
                state="disabled",
                fg_color=("gray65", "gray30"),
            )
            self._uninstall_button.configure(state="normal")
        elif self._install_state == "resume_pending":
            self._install_button.configure(
                text=self._i18n.t("actions.install_button"),
                state="disabled",
                fg_color=("gray65", "gray30"),
            )
            self._continue_button.configure(
                text=self._i18n.t("actions.continue_finish_button"),
                state="normal",
                fg_color=("#2563EB", "#2563EB"),
                hover_color=("#1D4ED8", "#1D4ED8"),
            )
            self._uninstall_button.configure(state="normal")
        else:
            self._install_button.configure(
                text=self._i18n.t("actions.install_button"),
                state="normal",
                fg_color=("#1F6AA5", "#1F6AA5"),
            )
            self._continue_button.configure(
                text=self._i18n.t("actions.continue_finish_button"),
                state="disabled",
                fg_color=("gray65", "gray30"),
            )
            self._uninstall_button.configure(state="normal")

        self._verify_button.configure(
            text=self._i18n.t("actions.verify_button"),
            state="disabled" if self._is_running else "normal",
        )
        self._uninstall_button.configure(text=self._i18n.t("actions.uninstall_button"))
        self._cancel_button.configure(text=self._i18n.t("actions.cancel_button"))
        self._launch_wsa_button.configure(text=self._i18n.t("actions.launch_wsa_button"))
        self._open_logs_button.configure(text=self._i18n.t("actions.open_logs_button"))
        self._clear_button.configure(text=self._i18n.t("console.clear_button"))
        self._render_status_banner()
