"""Environment inspection display and manual target OS/architecture override."""

from __future__ import annotations

from typing import Optional

import customtkinter as ctk

from tinae.core.i18n import I18nManager
from tinae.core.models import SystemInfo, TargetPlatform


class EnvPanel(ctk.CTkFrame):
    """Displays detected Windows info and allows manual TargetPlatform override."""

    def __init__(self, master: ctk.CTkBaseClass, i18n: I18nManager) -> None:
        super().__init__(master, corner_radius=10)
        self._i18n = i18n
        self._system_info: Optional[SystemInfo] = None
        self._manual_override: Optional[TargetPlatform] = None
        self._os_supported: bool = True

        self.grid_columnconfigure(1, weight=1)
        self.grid_columnconfigure(3, weight=1)

        self._section_label = ctk.CTkLabel(
            self,
            text="",
            font=ctk.CTkFont(size=15, weight="bold"),
        )
        self._section_label.grid(
            row=0, column=0, columnspan=4, sticky="w", padx=16, pady=(8, 4)
        )

        self._os_title = ctk.CTkLabel(self, text="", anchor="w")
        self._os_value = ctk.CTkLabel(self, text="...", anchor="w", font=ctk.CTkFont(weight="bold"))
        self._arch_title = ctk.CTkLabel(self, text="", anchor="w")
        self._arch_value = ctk.CTkLabel(self, text="...", anchor="w", font=ctk.CTkFont(weight="bold"))

        self._build_title = ctk.CTkLabel(self, text="", anchor="w")
        self._build_value = ctk.CTkLabel(self, text="...", anchor="w")
        self._virt_title = ctk.CTkLabel(self, text="", anchor="w")
        self._virt_value = ctk.CTkLabel(self, text="...", anchor="w")

        self._dism_title = ctk.CTkLabel(self, text="", anchor="w")
        self._dism_value = ctk.CTkLabel(self, text="...", anchor="w")
        self._target_title = ctk.CTkLabel(self, text="", anchor="w")
        self._target_value = ctk.CTkLabel(
            self,
            text="...",
            anchor="w",
            font=ctk.CTkFont(weight="bold"),
            text_color=("#1D4ED8", "#60A5FA"),
        )

        self._os_title.grid(row=1, column=0, sticky="w", padx=(16, 8), pady=1)
        self._os_value.grid(row=1, column=1, sticky="w", padx=(0, 16), pady=1)
        self._arch_title.grid(row=1, column=2, sticky="w", padx=(8, 8), pady=1)
        self._arch_value.grid(row=1, column=3, sticky="w", padx=(0, 16), pady=1)

        self._build_title.grid(row=2, column=0, sticky="w", padx=(16, 8), pady=1)
        self._build_value.grid(row=2, column=1, sticky="w", padx=(0, 16), pady=1)
        self._virt_title.grid(row=2, column=2, sticky="w", padx=(8, 8), pady=1)
        self._virt_value.grid(row=2, column=3, sticky="w", padx=(0, 16), pady=1)

        self._dism_title.grid(row=3, column=0, sticky="w", padx=(16, 8), pady=1)
        self._dism_value.grid(row=3, column=1, sticky="w", padx=(0, 16), pady=1)
        self._target_title.grid(row=3, column=2, sticky="w", padx=(8, 8), pady=1)
        self._target_value.grid(row=3, column=3, sticky="w", padx=(0, 16), pady=1)

        bottom_bar = ctk.CTkFrame(self, fg_color="transparent")
        bottom_bar.grid(
            row=4, column=0, columnspan=4, sticky="ew", padx=16, pady=(2, 4)
        )
        bottom_bar.grid_columnconfigure(0, weight=1)

        self._status_label = ctk.CTkLabel(
            bottom_bar,
            text="",
            anchor="w",
            text_color=("gray35", "gray75"),
        )
        self._status_label.grid(row=0, column=0, sticky="w")

        self._override_menu_var = ctk.StringVar(value="")
        self._override_menu = ctk.CTkOptionMenu(
            bottom_bar,
            variable=self._override_menu_var,
            values=[
                t.display_name
                for t in TargetPlatform
                if t in (TargetPlatform.WIN11_X64, TargetPlatform.WIN11_ARM64)
            ],
            command=self._on_override_selected,
            width=210,
            height=26,
        )
        self._override_menu.grid(row=0, column=1, sticky="e", padx=(12, 0))

        self._ram_warning_label = ctk.CTkLabel(
            self,
            text="",
            anchor="w",
            justify="left",
            wraplength=820,
            text_color="#e04f5f",
            font=ctk.CTkFont(size=12, weight="bold"),
        )
        self._ram_warning_label.grid(
            row=5, column=0, columnspan=4, sticky="w", padx=16, pady=(0, 6)
        )
        self._ram_warning_label.grid_remove()

        self.refresh_texts()

    def _on_override_selected(self, choice: str) -> None:
        """Apply manual target selection from the dropdown."""
        for target in TargetPlatform:
            if target.display_name == choice:
                self._manual_override = target
                self._render_values()
                return
        self._manual_override = None
        self._render_values()

    def set_system_info(self, info: SystemInfo) -> None:
        """Populate panel with results from ``inspect_system``."""
        self._system_info = info
        self._render_values()

    def set_selected_target(self, target: TargetPlatform) -> None:
        """Apply a target platform programmatically (e.g. during auto-resume)."""
        self._manual_override = target
        self._override_menu_var.set(target.display_name)
        self._render_values()

    def get_selected_target(self) -> TargetPlatform:
        """Return manual override target if set, else auto-detected, else Win11 x64."""
        if self._manual_override is not None:
            return self._manual_override
        if self._system_info is not None and self._system_info.detected_target is not None:
            return self._system_info.detected_target
        return TargetPlatform.WIN11_X64

    def set_os_supported(self, supported: bool) -> None:
        """Disable manual version selector permanently on unsupported OS (< Windows 11)."""
        self._os_supported = supported
        self._override_menu.configure(state="normal" if supported else "disabled")

    def set_controls_enabled(self, enabled: bool) -> None:
        """Enable or disable manual target selection during installation."""
        effective = enabled and self._os_supported
        self._override_menu.configure(state="normal" if effective else "disabled")

    def _format_bool(self, val: Optional[bool]) -> str:
        if val is True:
            return self._i18n.t("env.enabled")
        if val is False:
            return self._i18n.t("env.disabled")
        return self._i18n.t("env.unknown")

    def _render_values(self) -> None:
        info = self._system_info
        if info is None:
            return

        self._os_value.configure(text=f"{info.os_family.value} ({info.edition_id})")
        ram_str = f" / {info.total_ram_gb} GiB RAM" if info.total_ram_gb else ""
        self._arch_value.configure(text=f"{info.arch.value}{ram_str}")

        ubr_str = f".{info.ubr}" if info.ubr is not None else ""
        self._build_value.configure(text=f"{info.build_number}{ubr_str}")
        self._virt_value.configure(text=self._format_bool(info.virtualization_enabled))

        dism_summary = ", ".join(
            f"{f.name}: {self._format_bool(f.enabled)}" for f in info.dism_features
        ) or self._i18n.t("env.unknown")
        self._dism_value.configure(text=dism_summary)

        selected = self.get_selected_target()
        if self._manual_override is not None:
            badge = self._i18n.t("env.manual_override_badge")
            self._target_value.configure(text=f"{selected.display_name} [{badge}]")
        else:
            self._target_value.configure(text=selected.display_name)

        if not info.os_supported:
            self._status_label.configure(text=self._i18n.t("os.unsupported_banner"))
        elif info.detected_target is None and self._manual_override is None:
            self._status_label.configure(text=self._i18n.t("env.status_unsupported"))
        elif any(f.enabled is False for f in info.dism_features):
            self._status_label.configure(text=self._i18n.t("env.status_missing_features"))
        else:
            self._status_label.configure(text=self._i18n.t("env.status_ready"))

        if info.total_ram_gb is not None and info.total_ram_gb < 7.5:
            self._ram_warning_label.configure(text=self._i18n.t("env.low_ram_warning"))
            self._ram_warning_label.grid()
        else:
            self._ram_warning_label.grid_remove()

    def refresh_texts(self) -> None:
        """Refresh all localized labels and dropdown options."""
        self._section_label.configure(text=self._i18n.t("env.section_title"))
        self._os_title.configure(text=self._i18n.t("env.os_label") + ":")
        self._arch_title.configure(text=self._i18n.t("env.arch_label") + ":")
        self._build_title.configure(text=self._i18n.t("env.build_label") + ":")
        self._virt_title.configure(text=self._i18n.t("env.virtualization_label") + ":")
        self._dism_title.configure(text=self._i18n.t("env.dism_label") + ":")
        self._target_title.configure(text=self._i18n.t("env.target_label") + ":")
        self._ram_warning_label.configure(text=self._i18n.t("env.low_ram_warning"))

        reset_label = self._i18n.t("env.override_reset")
        options = [reset_label] + [
            t.display_name
            for t in TargetPlatform
            if t in (TargetPlatform.WIN11_X64, TargetPlatform.WIN11_ARM64)
        ]
        self._override_menu.configure(values=options)
        if self._manual_override is not None:
            self._override_menu_var.set(self._manual_override.display_name)
        else:
            self._override_menu_var.set(self._i18n.t("env.override_button"))

        self._render_values()
