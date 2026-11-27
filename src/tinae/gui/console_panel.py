"""Progress bar, action buttons, and live read-only execution console."""

from __future__ import annotations

from typing import Callable

import customtkinter as ctk

from tinae.core.i18n import I18nManager
from tinae.core.models import LogRecord
from tinae.core.orchestrator import InstallProgress


class ConsolePanel(ctk.CTkFrame):
    """Displays installation controls, progress bar, and live DualLogger stream."""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        i18n: I18nManager,
        *,
        on_install: Callable[[], None],
        on_cancel: Callable[[], None],
        on_open_logs: Callable[[], None],
    ) -> None:
        super().__init__(master, corner_radius=10)
        self._i18n = i18n
        self._is_running = False

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        controls_row = ctk.CTkFrame(self, fg_color="transparent")
        controls_row.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 8))
        controls_row.grid_columnconfigure(1, weight=1)

        self._install_button = ctk.CTkButton(
            controls_row,
            text="",
            width=150,
            height=36,
            font=ctk.CTkFont(size=14, weight="bold"),
            command=on_install,
        )
        self._install_button.grid(row=0, column=0, padx=(0, 8))

        self._cancel_button = ctk.CTkButton(
            controls_row,
            text="",
            width=110,
            height=36,
            fg_color=("gray60", "gray30"),
            hover_color=("#DC2626", "#991B1B"),
            command=on_cancel,
            state="disabled",
        )
        self._cancel_button.grid(row=0, column=1, sticky="w")

        self._open_logs_button = ctk.CTkButton(
            controls_row,
            text="",
            width=150,
            height=32,
            fg_color=("gray70", "gray28"),
            command=on_open_logs,
        )
        self._open_logs_button.grid(row=0, column=2, padx=(8, 6))

        self._clear_button = ctk.CTkButton(
            controls_row,
            text="",
            width=90,
            height=32,
            fg_color=("gray70", "gray28"),
            command=self.clear,
        )
        self._clear_button.grid(row=0, column=3)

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
        self._textbox.grid(row=2, column=0, sticky="nsew", padx=16, pady=(0, 14))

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

    def set_running(self, running: bool) -> None:
        """Toggle install/cancel button states when pipeline starts or stops."""
        self._is_running = running
        self._install_button.configure(state="disabled" if running else "normal")
        self._cancel_button.configure(state="normal" if running else "disabled")
        self.refresh_texts()

    def clear(self) -> None:
        """Clear all text from the console view."""
        self._textbox.configure(state="normal")
        self._textbox.delete("1.0", "end")
        self._textbox.configure(state="disabled")

    def refresh_texts(self) -> None:
        """Refresh all localized button labels."""
        install_key = (
            "actions.installing_button" if self._is_running else "actions.install_button"
        )
        self._install_button.configure(text=self._i18n.t(install_key))
        self._cancel_button.configure(text=self._i18n.t("actions.cancel_button"))
        self._open_logs_button.configure(text=self._i18n.t("actions.open_logs_button"))
        self._clear_button.configure(text=self._i18n.t("console.clear_button"))
