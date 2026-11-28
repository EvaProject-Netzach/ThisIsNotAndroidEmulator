"""Modal dialog for clearing .apk/.xapk UserChoice natively with PowerShell fallback."""

from __future__ import annotations

from typing import Callable, Optional

import customtkinter as ctk

from ..core.i18n import I18nManager
from ..core.logger import DualLogger
from ..core.store_manager import apply_apk_association_native

FIX_USERCHOICE_CMD = (
    'Remove-Item -Path '
    '"HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\FileExts\\.apk\\UserChoice",'
    '"HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\FileExts\\.xapk\\UserChoice" '
    "-Force -ErrorAction SilentlyContinue; Stop-Process -Name explorer -Force; exit"
)


class FinalStepDialog(ctk.CTkToplevel):
    """Modal dialog applying .apk/.xapk association natively with PowerShell fallback."""

    def __init__(
        self,
        master: ctk.CTk,
        i18n: I18nManager,
        *,
        logger: Optional[DualLogger] = None,
        on_verified: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(master)
        self._i18n = i18n
        self._logger = logger
        self._on_verified = on_verified
        self.title(i18n.t("final_step.title"))
        self.geometry("660x380")
        self.resizable(False, False)
        self.transient(master)
        self.grab_set()
        self.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(
            self,
            text=i18n.t("final_step.instructions"),
            justify="left",
            anchor="w",
            wraplength=620,
            font=ctk.CTkFont(size=13),
        ).grid(row=0, column=0, sticky="ew", padx=20, pady=(16, 10))

        self._auto_btn = ctk.CTkButton(
            self,
            text=i18n.t("final_step.auto_apply_btn"),
            command=self._auto_apply,
            width=220,
            height=36,
            font=ctk.CTkFont(size=13, weight="bold"),
        )
        self._auto_btn.grid(row=1, column=0, pady=(4, 6))

        self._status_label = ctk.CTkLabel(
            self,
            text="",
            justify="left",
            anchor="w",
            wraplength=620,
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        self._status_label.grid(row=2, column=0, sticky="ew", padx=20, pady=(0, 8))

        self._fallback_frame = ctk.CTkFrame(self, fg_color="transparent")
        self._fallback_frame.grid(row=3, column=0, sticky="ew", padx=20, pady=(0, 14))
        self._fallback_frame.grid_columnconfigure(0, weight=1)

        cmd_box = ctk.CTkTextbox(
            self._fallback_frame,
            height=90,
            wrap="char",
            font=ctk.CTkFont(family="Consolas", size=12),
        )
        cmd_box.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        cmd_box.insert("1.0", FIX_USERCHOICE_CMD)
        cmd_box.configure(state="disabled")

        self._copy_btn = ctk.CTkButton(
            self._fallback_frame,
            text=i18n.t("final_step.copy_btn"),
            command=self._copy_command,
            width=180,
            height=34,
        )
        self._copy_btn.grid(row=1, column=0)
        self._fallback_frame.grid_remove()

    def _auto_apply(self) -> None:
        """Clear UserChoice natively, refresh status, and auto-close on success."""
        ok = apply_apk_association_native(self._logger)
        if self._on_verified is not None:
            self._on_verified()
        if ok:
            self._status_label.configure(
                text=self._i18n.t("final_step.auto_applied"),
                text_color=("#15803D", "#4ADE80"),
            )
            self._fallback_frame.grid_remove()
            self.after(
                900,
                lambda: self.destroy() if self.winfo_exists() else None,
            )
        else:
            self._status_label.configure(
                text=self._i18n.t("final_step.fallback_needed"),
                text_color=("#B45309", "#FCD34D"),
            )
            self._fallback_frame.grid()

    def _copy_command(self) -> None:
        """Copy the fallback PowerShell UserChoice cleanup command to the clipboard."""
        self.clipboard_clear()
        self.clipboard_append(FIX_USERCHOICE_CMD)
        self.update()
        self._copy_btn.configure(text=self._i18n.t("final_step.copied"))
        self.after(
            2000,
            lambda: self._copy_btn.configure(text=self._i18n.t("final_step.copy_btn"))
            if self.winfo_exists()
            else None,
        )
