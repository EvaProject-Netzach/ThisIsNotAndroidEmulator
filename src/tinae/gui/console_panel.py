"""Progress bar, action buttons, and live read-only execution console."""

from __future__ import annotations

from typing import Callable, Literal, Optional
import urllib.parse
import webbrowser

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
        on_fix: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(master, corner_radius=10)
        self._i18n = i18n
        self._on_install = on_install
        self._on_continue = on_continue
        self._is_running = False
        self._is_uninstalling = False
        self._is_indeterminate = False
        self._os_blocked = False
        self._virt_blocked = False
        self._board_mfg: Optional[str] = None
        self._board_prod: Optional[str] = None
        self._install_state: InstallButtonState = "ready"
        self._last_report: Optional[InstallationStatusReport] = None
        self._transient_state: Optional[InstallationState] = InstallationState.CALCULATING

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(4, weight=1, minsize=130)

        self._os_banner = ctk.CTkFrame(
            self,
            fg_color=("#FDE8E8", "#4A1818"),
            border_color=("#D93838", "#D93838"),
            border_width=1,
            corner_radius=8,
        )
        self._os_banner.grid(row=0, column=0, sticky="ew", padx=16, pady=(6, 2))
        self._os_banner.grid_columnconfigure(0, weight=1)
        self._os_banner_label = ctk.CTkLabel(
            self._os_banner,
            text="",
            text_color=("#9B1C1C", "#FCA5A5"),
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
            justify="left",
            wraplength=820,
        )
        self._os_banner_label.grid(row=0, column=0, sticky="ew", padx=12, pady=5)
        self._os_banner.grid_remove()

        self._virt_banner = ctk.CTkFrame(
            self,
            fg_color=("#FEF3C7", "#451A03"),
            border_color=("#D97706", "#D97706"),
            border_width=1,
            corner_radius=8,
        )
        self._virt_banner.grid(row=1, column=0, sticky="ew", padx=16, pady=(6, 2))
        self._virt_banner.grid_columnconfigure(0, weight=1)
        self._virt_banner_label = ctk.CTkLabel(
            self._virt_banner,
            text="",
            text_color=("#92400E", "#FCD34D"),
            font=ctk.CTkFont(size=12, weight="bold"),
            anchor="w",
            justify="left",
            wraplength=600,
        )
        self._virt_banner_label.grid(row=0, column=0, sticky="ew", padx=(12, 8), pady=5)
        self._virt_tutorial_btn = ctk.CTkButton(
            self._virt_banner,
            text="",
            width=190,
            height=28,
            fg_color=("#D97706", "#B45309"),
            hover_color=("#B45309", "#92400E"),
            command=self._open_virt_tutorial,
        )
        self._virt_tutorial_btn.grid(row=0, column=1, sticky="e", padx=(0, 10), pady=5)
        self._virt_banner.grid_remove()

        controls_row = ctk.CTkFrame(self, fg_color="transparent")
        controls_row.grid(row=2, column=0, sticky="ew", padx=16, pady=(6, 4))
        controls_row.grid_columnconfigure(1, weight=1)

        self._primary_button = ctk.CTkButton(
            controls_row,
            text="",
            width=165,
            height=34,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._handle_primary_click,
        )
        self._primary_button.grid(row=0, column=0, padx=(0, 6))

        self._cancel_button = ctk.CTkButton(
            controls_row,
            text="",
            width=85,
            height=34,
            fg_color=("gray60", "gray30"),
            hover_color=("#DC2626", "#991B1B"),
            command=on_cancel,
            state="disabled",
        )
        self._cancel_button.grid(row=0, column=1, sticky="w", padx=(0, 6))

        self._uninstall_button = ctk.CTkButton(
            controls_row,
            text="",
            width=115,
            height=32,
            fg_color=("#7F1D1D", "#6B1D1D"),
            hover_color=("#991B1B", "#991B1B"),
            command=on_uninstall,
        )
        self._uninstall_button.grid(row=0, column=2, padx=(0, 6))

        self._open_logs_button = ctk.CTkButton(
            controls_row,
            text="",
            width=130,
            height=32,
            fg_color=("gray70", "gray28"),
            command=on_open_logs,
        )
        self._open_logs_button.grid(row=0, column=3, padx=(0, 6))

        self._clear_button = ctk.CTkButton(
            controls_row,
            text="",
            width=70,
            height=32,
            fg_color=("gray70", "gray28"),
            command=self.clear,
        )
        self._clear_button.grid(row=0, column=4)

        progress_row = ctk.CTkFrame(self, fg_color="transparent")
        progress_row.grid(row=3, column=0, sticky="ew", padx=16, pady=(0, 4))
        progress_row.grid_columnconfigure(0, weight=1)

        self._status_label = ctk.CTkLabel(
            progress_row,
            text="",
            anchor="w",
            font=ctk.CTkFont(size=12),
        )
        self._status_label.grid(row=0, column=0, sticky="ew", pady=(0, 2))

        self._progress_bar = ctk.CTkProgressBar(progress_row)
        self._progress_bar.grid(row=1, column=0, sticky="ew")
        self._progress_bar.set(0.0)

        self._textbox = ctk.CTkTextbox(
            self,
            wrap="none",
            height=135,
            font=ctk.CTkFont(family="Consolas", size=12),
            fg_color=("#111827", "#0B0F19"),
            text_color=("#E5E7EB", "#E5E7EB"),
            state="disabled",
        )
        self._textbox.grid(row=4, column=0, sticky="nsew", padx=16, pady=(0, 4))

        status_row = ctk.CTkFrame(self, fg_color="transparent")
        status_row.grid(row=5, column=0, sticky="ew", padx=16, pady=(0, 6))
        status_row.grid_columnconfigure(0, weight=1)

        self._banner_frame = ctk.CTkFrame(
            status_row,
            corner_radius=8,
            fg_color=_STATUS_COLORS[InstallationState.CALCULATING],
        )
        self._banner_frame.grid(row=0, column=0, sticky="ew", padx=(0, 8))
        self._banner_frame.grid_columnconfigure(1, weight=1)

        self._banner_title = ctk.CTkLabel(
            self._banner_frame,
            text="",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#FFFFFF",
            anchor="w",
        )
        self._banner_title.grid(row=0, column=0, sticky="w", padx=(12, 8), pady=6)

        self._banner_detail = ctk.CTkLabel(
            self._banner_frame,
            text="",
            font=ctk.CTkFont(size=12),
            text_color="#F3F4F6",
            anchor="w",
        )
        self._banner_detail.grid(row=0, column=1, sticky="ew", padx=(0, 12), pady=6)

        self._verify_button = ctk.CTkButton(
            status_row,
            text="",
            width=140,
            height=34,
            fg_color=("gray65", "gray28"),
            command=on_verify,
        )
        self._verify_button.grid(row=0, column=1, sticky="e")

        self._fix_button = ctk.CTkButton(
            status_row,
            text="",
            width=110,
            height=34,
            fg_color=("#D97706", "#B45309"),
            hover_color=("#B45309", "#92400E"),
            command=on_fix if on_fix is not None else (lambda: None),
        )
        self._fix_button.grid(row=0, column=2, sticky="e", padx=(6, 0))
        self._fix_button.grid_remove()

        self.refresh_texts()

    def _handle_primary_click(self) -> None:
        if self._install_state == "resume_pending":
            self._on_continue()
        else:
            self._on_install()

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
            if self._is_indeterminate:
                self._progress_bar.stop()
                self._progress_bar.configure(mode="determinate")
                self._is_indeterminate = False
            self._progress_bar.set(max(0.0, min(1.0, progress.percent / 100.0)))
        elif not self._is_indeterminate:
            self._progress_bar.configure(mode="indeterminate")
            self._progress_bar.start()
            self._is_indeterminate = True

    def set_os_supported(self, supported: bool) -> None:
        """Show/hide Windows 11 requirement banner and disable Install on Windows 10."""
        self._os_blocked = not supported
        if self._os_blocked:
            self._os_banner.grid()
        else:
            self._os_banner.grid_remove()
        self.refresh_texts()

    def set_virtualization_status(
        self,
        enabled: Optional[bool],
        board_mfg: Optional[str] = None,
        board_prod: Optional[str] = None,
    ) -> None:
        """Show/hide BIOS virtualization block banner and disable Install if False."""
        self._virt_blocked = enabled is False
        self._board_mfg = board_mfg
        self._board_prod = board_prod
        if self._virt_blocked:
            self._virt_banner.grid()
        else:
            self._virt_banner.grid_remove()
        self.refresh_texts()

    def _open_virt_tutorial(self) -> None:
        """Open a browser search for BIOS virtualization instructions matching the board."""
        parts = ["how to enable virtualization in BIOS"]
        if self._board_mfg:
            parts.append(self._board_mfg)
        if self._board_prod:
            parts.append(self._board_prod)
        query = urllib.parse.quote_plus(" ".join(parts))
        webbrowser.open(f"https://www.google.com/search?q={query}")

    def set_install_state(self, state: InstallButtonState) -> None:
        """Apply one of the 3 install button states: ready, resume_pending, already_installed."""
        self._install_state = state
        self.refresh_texts()

    def set_running(self, running: bool, *, uninstalling: bool = False) -> None:
        """Toggle install/cancel/uninstall button states during operations."""
        self._is_running = running
        self._is_uninstalling = running and uninstalling
        if not running and self._is_indeterminate:
            self._progress_bar.stop()
            self._progress_bar.configure(mode="determinate")
            self._is_indeterminate = False
        self._cancel_button.configure(
            state="normal" if (running and not uninstalling) else "disabled"
        )
        self.refresh_texts()

    def set_wsa_ready(self, ready: bool) -> None:
        """No-op kept for backward compatibility (Launch WSA button removed)."""
        del ready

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
        """Update bottom banner colors, localized status title, and fix button visibility."""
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

        if (
            self._transient_state is None
            and state == InstallationState.PARTIALLY_INSTALLED
        ):
            self._fix_button.grid()
        else:
            self._fix_button.grid_remove()

    def clear(self) -> None:
        """Clear all text from the console view."""
        self._textbox.configure(state="normal")
        self._textbox.delete("1.0", "end")
        self._textbox.configure(state="disabled")

    def refresh_texts(self) -> None:
        """Refresh all localized button labels and state styling."""
        if self._is_running:
            self._primary_button.configure(
                text=self._i18n.t(
                    "actions.uninstalling_button"
                    if self._is_uninstalling
                    else "actions.installing_button"
                ),
                state="disabled",
            )
            self._uninstall_button.configure(state="disabled")
        elif self._install_state == "already_installed":
            self._primary_button.configure(
                text=self._i18n.t("actions.already_installed_button"),
                state="disabled",
                fg_color=("gray65", "gray30"),
            )
            self._uninstall_button.configure(state="normal")
        elif self._install_state == "resume_pending":
            blocked = self._os_blocked or self._virt_blocked
            self._primary_button.configure(
                text=self._i18n.t("actions.continue_finish_button"),
                state="disabled" if blocked else "normal",
                fg_color=("gray65", "gray30") if blocked else ("#2563EB", "#2563EB"),
                hover_color=("#1D4ED8", "#1D4ED8"),
            )
            self._uninstall_button.configure(state="normal")
        else:
            blocked = self._os_blocked or self._virt_blocked
            self._primary_button.configure(
                text=self._i18n.t("actions.install_button"),
                state="disabled" if blocked else "normal",
                fg_color=("gray65", "gray30") if blocked else ("#1F6AA5", "#1F6AA5"),
            )
            self._uninstall_button.configure(state="normal")

        self._os_banner_label.configure(text=self._i18n.t("os.unsupported_banner"))
        self._virt_banner_label.configure(text=self._i18n.t("virt.blocked_banner"))
        self._virt_tutorial_btn.configure(text=self._i18n.t("virt.tutorial_btn"))

        self._verify_button.configure(
            text=self._i18n.t("actions.verify_button"),
            state="disabled" if self._is_running else "normal",
        )
        self._fix_button.configure(
            text=self._i18n.t("btn.final_step"),
            state="disabled" if self._is_running else "normal",
        )
        self._uninstall_button.configure(text=self._i18n.t("actions.uninstall_button"))
        self._cancel_button.configure(text=self._i18n.t("actions.cancel_button"))
        self._open_logs_button.configure(text=self._i18n.t("actions.open_logs_button"))
        self._clear_button.configure(text=self._i18n.t("console.clear_button"))
        self._render_status_banner()
