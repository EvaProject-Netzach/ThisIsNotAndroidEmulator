"""WSA variant (GApps/NoGApps) and post-install ADB app selection panel."""

from __future__ import annotations

from pathlib import Path
from tkinter import filedialog
from typing import Optional

import customtkinter as ctk

from tinae.core.i18n import I18nManager
from tinae.core.models import InstallConfig, TargetPlatform


class OptionsPanel(ctk.CTkFrame):
    """Allows selecting GApps vs NoGApps and optional post-install APKs."""

    def __init__(self, master: ctk.CTkBaseClass, i18n: I18nManager) -> None:
        super().__init__(master, corner_radius=10)
        self._i18n = i18n
        self._custom_apk_path: Optional[Path] = None

        self._gapps_var = ctk.BooleanVar(value=True)
        self._dev_mode_var = ctk.BooleanVar(value=True)
        self._assoc_apk_var = ctk.BooleanVar(value=True)
        self._shortcuts_desktop_var = ctk.BooleanVar(value=True)
        self._shortcuts_taskbar_var = ctk.BooleanVar(value=True)
        self._fdroid_var = ctk.BooleanVar(value=False)
        self._aurora_var = ctk.BooleanVar(value=False)
        self._custom_apk_var = ctk.BooleanVar(value=False)

        self.grid_columnconfigure(0, weight=1)

        self._section_label = ctk.CTkLabel(
            self,
            text="",
            font=ctk.CTkFont(size=15, weight="bold"),
        )
        self._section_label.grid(row=0, column=0, sticky="w", padx=16, pady=(12, 6))

        self._gapps_checkbox = ctk.CTkCheckBox(
            self,
            text="",
            variable=self._gapps_var,
            font=ctk.CTkFont(weight="bold"),
        )
        self._gapps_checkbox.grid(row=1, column=0, sticky="w", padx=16, pady=(4, 2))

        self._gapps_hint = ctk.CTkLabel(
            self,
            text="",
            font=ctk.CTkFont(size=12),
            text_color=("gray40", "gray70"),
        )
        self._gapps_hint.grid(row=2, column=0, sticky="w", padx=42, pady=(0, 4))

        self._dev_mode_checkbox = ctk.CTkCheckBox(
            self,
            text="",
            variable=self._dev_mode_var,
            font=ctk.CTkFont(weight="bold"),
        )
        self._dev_mode_checkbox.grid(row=3, column=0, sticky="w", padx=16, pady=(2, 2))

        self._dev_mode_hint = ctk.CTkLabel(
            self,
            text="",
            font=ctk.CTkFont(size=12),
            text_color=("gray40", "gray70"),
        )
        self._dev_mode_hint.grid(row=4, column=0, sticky="w", padx=42, pady=(0, 6))

        self._post_title = ctk.CTkLabel(
            self,
            text="",
            font=ctk.CTkFont(size=13, weight="bold"),
        )
        self._post_title.grid(row=5, column=0, sticky="w", padx=16, pady=(2, 4))

        post_grid = ctk.CTkFrame(self, fg_color="transparent")
        post_grid.grid(row=6, column=0, sticky="ew", padx=16, pady=(2, 4))
        post_grid.grid_columnconfigure((0, 1), weight=1)

        self._assoc_apk_checkbox = ctk.CTkCheckBox(
            post_grid, text="", variable=self._assoc_apk_var
        )
        self._assoc_apk_checkbox.grid(row=0, column=0, sticky="w", padx=(0, 16), pady=2)

        self._desktop_checkbox = ctk.CTkCheckBox(
            post_grid, text="", variable=self._shortcuts_desktop_var
        )
        self._desktop_checkbox.grid(row=0, column=1, sticky="w", pady=2)

        self._fdroid_checkbox = ctk.CTkCheckBox(
            post_grid, text="", variable=self._fdroid_var
        )
        self._fdroid_checkbox.grid(row=1, column=0, sticky="w", padx=(0, 16), pady=2)

        self._taskbar_checkbox = ctk.CTkCheckBox(
            post_grid, text="", variable=self._shortcuts_taskbar_var
        )
        self._taskbar_checkbox.grid(row=1, column=1, sticky="w", pady=2)

        self._aurora_checkbox = ctk.CTkCheckBox(
            post_grid, text="", variable=self._aurora_var
        )
        self._aurora_checkbox.grid(row=2, column=0, sticky="w", padx=(0, 16), pady=2)

        apk_row = ctk.CTkFrame(self, fg_color="transparent")
        apk_row.grid(row=7, column=0, sticky="ew", padx=16, pady=(4, 2))
        apk_row.grid_columnconfigure(2, weight=1)

        self._custom_checkbox = ctk.CTkCheckBox(
            apk_row,
            text="",
            variable=self._custom_apk_var,
            command=self._on_custom_toggle,
        )
        self._custom_checkbox.grid(row=0, column=0, sticky="w", padx=(0, 12))

        self._browse_button = ctk.CTkButton(
            apk_row,
            text="",
            width=120,
            height=28,
            command=self._browse_apk,
            state="disabled",
        )
        self._browse_button.grid(row=0, column=1, sticky="w", padx=(0, 10))

        self._apk_path_label = ctk.CTkLabel(
            apk_row,
            text="",
            anchor="w",
            text_color=("gray40", "gray70"),
        )
        self._apk_path_label.grid(row=0, column=2, sticky="ew")

        self._disclaimer_label = ctk.CTkLabel(
            self,
            text="",
            font=ctk.CTkFont(size=11),
            text_color=("gray45", "gray65"),
        )
        self._disclaimer_label.grid(row=8, column=0, sticky="w", padx=42, pady=(0, 8))

        self.refresh_texts()

    def _on_custom_toggle(self) -> None:
        """Enable or disable the browse button when the custom APK box toggles."""
        if self._custom_apk_var.get():
            self._browse_button.configure(state="normal")
            if self._custom_apk_path is None:
                self._browse_apk()
        else:
            self._browse_button.configure(state="disabled")

    def _browse_apk(self) -> None:
        """Open a file dialog filtered to ``*.apk`` files."""
        selected = filedialog.askopenfilename(
            title=self._i18n.t("options.select_apk_button"),
            filetypes=[("Android Package", "*.apk")],
        )
        if selected:
            self._custom_apk_path = Path(selected)
            self._custom_apk_var.set(True)
            self._browse_button.configure(state="normal")
        elif self._custom_apk_path is None:
            self._custom_apk_var.set(False)
            self._browse_button.configure(state="disabled")
        self._update_apk_label()

    def _update_apk_label(self) -> None:
        if self._custom_apk_path is not None:
            self._apk_path_label.configure(text=str(self._custom_apk_path))
        else:
            self._apk_path_label.configure(text=self._i18n.t("options.no_apk_selected"))

    def build_install_config(self, target: TargetPlatform) -> InstallConfig:
        """Create an ``InstallConfig`` from the current UI selections."""
        custom_paths: list[Path] = []
        if self._custom_apk_var.get() and self._custom_apk_path is not None:
            custom_paths.append(self._custom_apk_path)

        return InstallConfig(
            target=target,
            include_gapps=self._gapps_var.get(),
            associate_apk_files=self._assoc_apk_var.get(),
            add_shortcuts_desktop=self._shortcuts_desktop_var.get(),
            add_shortcuts_taskbar=self._shortcuts_taskbar_var.get(),
            install_fdroid=self._fdroid_var.get(),
            install_aurora=self._aurora_var.get(),
            custom_apk_paths=custom_paths,
        )

    def apply_install_config(self, config: InstallConfig) -> None:
        """Populate UI checkboxes and custom APK path from a saved ``InstallConfig``."""
        self._gapps_var.set(config.include_gapps)
        self._dev_mode_var.set(config.enable_developer_mode)
        self._assoc_apk_var.set(config.associate_apk_files)
        self._shortcuts_desktop_var.set(config.add_shortcuts_desktop)
        self._shortcuts_taskbar_var.set(config.add_shortcuts_taskbar)
        self._fdroid_var.set(config.install_fdroid)
        self._aurora_var.set(config.install_aurora)
        if config.custom_apk_paths:
            self._custom_apk_path = config.custom_apk_paths[0]
            self._custom_apk_var.set(True)
            self._browse_button.configure(state="normal")
        else:
            self._custom_apk_path = None
            self._custom_apk_var.set(False)
            self._browse_button.configure(state="disabled")
        self._update_apk_label()

    def set_controls_enabled(self, enabled: bool) -> None:
        """Enable or disable option controls while installation runs."""
        state = "normal" if enabled else "disabled"
        self._gapps_checkbox.configure(state=state)
        self._assoc_apk_checkbox.configure(state=state)
        self._desktop_checkbox.configure(state=state)
        self._taskbar_checkbox.configure(state=state)
        self._fdroid_checkbox.configure(state=state)
        self._aurora_checkbox.configure(state=state)
        self._custom_checkbox.configure(state=state)
        browse_state = (
            "normal" if (enabled and self._custom_apk_var.get()) else "disabled"
        )
        self._browse_button.configure(state=browse_state)

    def refresh_texts(self) -> None:
        """Refresh all localized labels."""
        self._section_label.configure(text=self._i18n.t("options.section_title"))
        self._gapps_checkbox.configure(text=self._i18n.t("options.include_gapps"))
        self._gapps_hint.configure(text=self._i18n.t("options.include_gapps_hint"))
        self._dev_mode_checkbox.configure(text=self._i18n.t("options.enable_developer_mode"))
        self._dev_mode_hint.configure(text=self._i18n.t("options.enable_developer_mode_hint"))
        self._post_title.configure(text=self._i18n.t("options.post_install_title"))
        self._assoc_apk_checkbox.configure(text=self._i18n.t("options.associate_apk_files"))
        self._desktop_checkbox.configure(text=self._i18n.t("options.add_shortcuts_desktop"))
        self._taskbar_checkbox.configure(text=self._i18n.t("options.add_shortcuts_taskbar"))
        self._fdroid_checkbox.configure(text=self._i18n.t("options.install_fdroid"))
        self._aurora_checkbox.configure(text=self._i18n.t("options.install_aurora"))
        self._custom_checkbox.configure(text=self._i18n.t("options.install_custom_apk"))
        self._browse_button.configure(text=self._i18n.t("options.select_apk_button"))
        self._disclaimer_label.configure(
            text=self._i18n.t("options.custom_apk_disclaimer")
        )
        self._update_apk_label()
