"""CustomTkinter modal dialog for DISM reboot confirmation and auto-resume."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import customtkinter as ctk

from tinae.core.i18n import I18nManager


@dataclass(frozen=True)
class RebootDecision:
    """User choice from the reboot confirmation dialog."""

    restart_now: bool
    auto_resume: bool


class RebootDialog(ctk.CTkToplevel):
    """Modal dialog asking whether to restart now or later with auto-resume."""

    def __init__(self, parent: ctk.CTk, i18n: I18nManager) -> None:
        super().__init__(parent)
        self._i18n = i18n
        self.result: RebootDecision = RebootDecision(
            restart_now=False,
            auto_resume=False,
        )

        self.title(i18n.t("reboot_dialog.title"))
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()

        self.grid_columnconfigure(0, weight=1)

        msg_label = ctk.CTkLabel(
            self,
            text=i18n.t("reboot_dialog.message"),
            wraplength=420,
            justify="left",
            font=ctk.CTkFont(size=13),
        )
        msg_label.grid(row=0, column=0, sticky="ew", padx=22, pady=(20, 12))

        self._auto_resume_var = ctk.BooleanVar(value=True)
        resume_cb = ctk.CTkCheckBox(
            self,
            text=i18n.t("reboot_dialog.auto_resume_checkbox"),
            variable=self._auto_resume_var,
        )
        resume_cb.grid(row=1, column=0, sticky="w", padx=22, pady=(0, 18))

        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.grid(row=2, column=0, sticky="e", padx=22, pady=(0, 18))

        later_btn = ctk.CTkButton(
            btn_row,
            text=i18n.t("reboot_dialog.later"),
            width=120,
            fg_color=("gray65", "gray30"),
            command=self._on_later,
        )
        later_btn.pack(side="left", padx=(0, 10))

        restart_btn = ctk.CTkButton(
            btn_row,
            text=i18n.t("reboot_dialog.restart_now"),
            width=140,
            fg_color=("#D97706", "#D97706"),
            hover_color=("#B45309", "#B45309"),
            font=ctk.CTkFont(weight="bold"),
            command=self._on_restart_now,
        )
        restart_btn.pack(side="left")

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._center_over_parent(parent)

    def _center_over_parent(self, parent: ctk.CTk) -> None:
        """Position the modal near the center of the parent window."""
        self.update_idletasks()
        width = self.winfo_reqwidth()
        height = self.winfo_reqheight()
        x = parent.winfo_rootx() + max(0, (parent.winfo_width() - width) // 2)
        y = parent.winfo_rooty() + max(0, (parent.winfo_height() - height) // 2)
        self.geometry(f"+{x}+{y}")

    def _on_restart_now(self) -> None:
        self.result = RebootDecision(
            restart_now=True,
            auto_resume=self._auto_resume_var.get(),
        )
        self.destroy()

    def _on_later(self) -> None:
        self.result = RebootDecision(
            restart_now=False,
            auto_resume=self._auto_resume_var.get(),
        )
        self.destroy()

    def _on_close(self) -> None:
        self.result = RebootDecision(
            restart_now=False,
            auto_resume=self._auto_resume_var.get(),
        )
        self.destroy()
