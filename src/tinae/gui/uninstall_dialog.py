"""CustomTkinter confirmation modal for uninstalling WSA and reverting features."""

from __future__ import annotations

from dataclasses import dataclass

import customtkinter as ctk

from tinae.core.i18n import I18nManager


@dataclass(frozen=True)
class UninstallDecision:
    """User choice from the uninstall confirmation dialog."""

    confirmed: bool
    revert_system_features: bool


class UninstallDialog(ctk.CTkToplevel):
    """Modal dialog confirming WSA uninstallation and optional DISM revert."""

    def __init__(self, parent: ctk.CTk, i18n: I18nManager) -> None:
        super().__init__(parent)
        self.result = UninstallDecision(confirmed=False, revert_system_features=False)

        self.title(i18n.t("uninstall_dialog.title"))
        self.resizable(False, False)
        self.transient(parent)
        self.grab_set()
        self.grid_columnconfigure(0, weight=1)

        msg_label = ctk.CTkLabel(
            self,
            text=i18n.t("uninstall_dialog.message"),
            wraplength=440,
            justify="left",
            font=ctk.CTkFont(size=13, weight="bold"),
        )
        msg_label.grid(row=0, column=0, sticky="ew", padx=22, pady=(20, 12))

        self._revert_var = ctk.BooleanVar(value=False)
        revert_cb = ctk.CTkCheckBox(
            self,
            text=i18n.t("uninstall_dialog.revert_features_checkbox"),
            variable=self._revert_var,
        )
        revert_cb.grid(row=1, column=0, sticky="w", padx=22, pady=(0, 6))

        wsl_note = ctk.CTkLabel(
            self,
            text=i18n.t("uninstall_dialog.wsl_warning"),
            wraplength=420,
            justify="left",
            font=ctk.CTkFont(size=11),
            text_color=("gray40", "gray70"),
        )
        wsl_note.grid(row=2, column=0, sticky="w", padx=48, pady=(0, 18))

        btn_row = ctk.CTkFrame(self, fg_color="transparent")
        btn_row.grid(row=3, column=0, sticky="e", padx=22, pady=(0, 18))

        cancel_btn = ctk.CTkButton(
            btn_row,
            text=i18n.t("uninstall_dialog.cancel_button"),
            width=110,
            fg_color=("gray65", "gray30"),
            command=self._on_cancel,
        )
        cancel_btn.pack(side="left", padx=(0, 10))

        confirm_btn = ctk.CTkButton(
            btn_row,
            text=i18n.t("uninstall_dialog.confirm_button"),
            width=130,
            fg_color=("#991B1B", "#7F1D1D"),
            hover_color=("#B91C1C", "#991B1B"),
            font=ctk.CTkFont(weight="bold"),
            command=self._on_confirm,
        )
        confirm_btn.pack(side="left")

        self.protocol("WM_DELETE_WINDOW", self._on_cancel)
        self._center_over_parent(parent)

    def _center_over_parent(self, parent: ctk.CTk) -> None:
        self.update_idletasks()
        width = self.winfo_reqwidth()
        height = self.winfo_reqheight()
        x = parent.winfo_rootx() + max(0, (parent.winfo_width() - width) // 2)
        y = parent.winfo_rooty() + max(0, (parent.winfo_height() - height) // 2)
        self.geometry(f"+{x}+{y}")

    def _on_confirm(self) -> None:
        self.result = UninstallDecision(
            confirmed=True,
            revert_system_features=self._revert_var.get(),
        )
        self.destroy()

    def _on_cancel(self) -> None:
        self.result = UninstallDecision(confirmed=False, revert_system_features=False)
        self.destroy()
