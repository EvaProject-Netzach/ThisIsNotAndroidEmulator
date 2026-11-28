"""Top bar widget with TINAE branding and compact language dropdown."""

from __future__ import annotations

from typing import Callable

import customtkinter as ctk

from tinae.core.i18n import I18nManager, SUPPORTED_LANGUAGES


class TopBar(ctk.CTkFrame):
    """Header bar containing app title, subtitle, and language selector."""

    def __init__(
        self,
        master: ctk.CTkBaseClass,
        i18n: I18nManager,
        on_language_change: Callable[[str], None],
    ) -> None:
        super().__init__(master, corner_radius=10)
        self._i18n = i18n
        self._on_language_change = on_language_change
        self._name_to_code: dict[str, str] = {
            name: code for code, name in SUPPORTED_LANGUAGES.items()
        }
        self._code_to_name: dict[str, str] = dict(SUPPORTED_LANGUAGES)

        self.grid_columnconfigure(0, weight=1)

        title_frame = ctk.CTkFrame(self, fg_color="transparent")
        title_frame.grid(row=0, column=0, sticky="w", padx=16, pady=12)

        self._title_label = ctk.CTkLabel(
            title_frame,
            text="",
            font=ctk.CTkFont(size=22, weight="bold"),
        )
        self._title_label.pack(side="left")

        self._subtitle_label = ctk.CTkLabel(
            title_frame,
            text="",
            font=ctk.CTkFont(size=13),
            text_color=("gray40", "gray70"),
        )
        self._subtitle_label.pack(side="left", padx=(10, 0), pady=(4, 0))

        lang_frame = ctk.CTkFrame(self, fg_color="transparent")
        lang_frame.grid(row=0, column=1, sticky="e", padx=16, pady=12)

        self._lang_label = ctk.CTkLabel(
            lang_frame,
            text="",
            font=ctk.CTkFont(size=12),
        )
        self._lang_label.pack(side="left", padx=(0, 8))

        names = list(SUPPORTED_LANGUAGES.values())
        initial_name = self._code_to_name.get(self._i18n.active_language, names[0])
        self._lang_var = ctk.StringVar(value=initial_name)
        self._lang_menu = ctk.CTkOptionMenu(
            lang_frame,
            variable=self._lang_var,
            values=names,
            command=self._on_menu_selected,
            width=140,
            height=30,
        )
        self._lang_menu.pack(side="left")

        self.refresh_texts()

    def _on_menu_selected(self, selected_name: str) -> None:
        """Switch active language from dropdown and notify parent window."""
        code = self._name_to_code.get(selected_name)
        if code:
            self._i18n.set_language(code)
            self._on_language_change(code)

    def refresh_texts(self) -> None:
        """Update all localized labels and sync the dropdown selection."""
        self._title_label.configure(text=self._i18n.t("app.title"))
        self._subtitle_label.configure(text=self._i18n.t("app.subtitle"))
        self._lang_label.configure(text=f"🌐 {self._i18n.t('app.language_label')}:")
        active_name = self._code_to_name.get(self._i18n.active_language)
        if active_name:
            self._lang_var.set(active_name)
