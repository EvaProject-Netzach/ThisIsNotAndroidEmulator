"""Modal dialog with a one-line PowerShell command to clear Windows Explorer UserChoice."""

from __future__ import annotations

import customtkinter as ctk

from ..core.i18n import I18nManager

FIX_USERCHOICE_CMD = (
    'Remove-Item -Path '
    '"HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\FileExts\\.apk\\UserChoice",'
    '"HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\FileExts\\.xapk\\UserChoice" '
    "-Force -ErrorAction SilentlyContinue; Stop-Process -Name explorer -Force; exit"
)


class FinalStepDialog(ctk.CTkToplevel):
    """Modal dialog showing the manual PowerShell command for .apk/.xapk UserChoice."""

    def __init__(self, master: ctk.CTk, i18n: I18nManager) -> None:
        super().__init__(master)
        self._i18n = i18n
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
        ).grid(row=0, column=0, sticky="ew", padx=20, pady=(18, 12))

        cmd_box = ctk.CTkTextbox(
            self,
            height=95,
            wrap="char",
            font=ctk.CTkFont(family="Consolas", size=12),
        )
        cmd_box.grid(row=1, column=0, sticky="ew", padx=20, pady=(0, 14))
        cmd_box.insert("1.0", FIX_USERCHOICE_CMD)
        cmd_box.configure(state="disabled")

        self._copy_btn = ctk.CTkButton(
            self,
            text=i18n.t("final_step.copy_btn"),
            command=self._copy_command,
            width=180,
            height=34,
        )
        self._copy_btn.grid(row=2, column=0, pady=(0, 18))

    def _copy_command(self) -> None:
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
