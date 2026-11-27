"""Top bar widget with TINAE branding and PNG-flag language switcher."""

from __future__ import annotations

from typing import Callable

import customtkinter as ctk
from PIL import Image

from tinae.core.i18n import I18nManager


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
        self._flag_images: list[ctk.CTkImage] = []
        self._lang_buttons: dict[str, ctk.CTkButton] = {}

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

        for lang in self._i18n.available_languages():
            ctk_img = None
            if lang.flag_path is not None and lang.flag_path.is_file():
                pil_img = Image.open(lang.flag_path)
                ctk_img = ctk.CTkImage(
                    light_image=pil_img,
                    dark_image=pil_img,
                    size=(22, 15),
                )
                self._flag_images.append(ctk_img)

            btn = ctk.CTkButton(
                lang_frame,
                text=lang.code.upper(),
                image=ctk_img,
                compound="left",
                width=68,
                height=30,
                command=lambda code=lang.code: self._select_language(code),
            )
            btn.pack(side="left", padx=3)
            self._lang_buttons[lang.code] = btn

        self.refresh_texts()

    def _select_language(self, code: str) -> None:
        """Switch active language and notify parent window."""
        self._i18n.set_language(code)
        self._on_language_change(code)

    def refresh_texts(self) -> None:
        """Update all localized labels and highlight the active language."""
        self._title_label.configure(text=self._i18n.t("app.title"))
        self._subtitle_label.configure(text=self._i18n.t("app.subtitle"))
        self._lang_label.configure(text=self._i18n.t("topbar.language_label") + ":")

        active = self._i18n.current_language
        for code, btn in self._lang_buttons.items():
            if code == active:
                btn.configure(fg_color=("#2563EB", "#2563EB"))
            else:
                btn.configure(fg_color=("gray75", "gray28"))
