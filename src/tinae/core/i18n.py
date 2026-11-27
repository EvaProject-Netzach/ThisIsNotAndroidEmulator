"""Modular JSON internationalization (i18n) manager with English fallback."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from .paths import resource_path

DEFAULT_LANGUAGE = "en"


@dataclass(frozen=True)
class LanguageInfo:
    """Metadata for an available locale discovered on disk."""

    code: str
    name: str
    locale_path: Path
    flag_path: Optional[Path]


def _load_json_dict(path: Path) -> dict[str, Any]:
    """Load a JSON file and ensure its top-level value is a dictionary."""
    if not path.is_file():
        return {}
    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    return data if isinstance(data, dict) else {}


def _lookup_nested(mapping: dict[str, Any], dotted_key: str) -> Optional[str]:
    """Resolve a dot-separated key inside a nested dictionary."""
    current: Any = mapping
    for part in dotted_key.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current if isinstance(current, str) else None


class I18nManager:
    """Loads JSON locales from ``locales/`` with automatic ``en.json`` fallback."""

    def __init__(
        self,
        locales_dir: Optional[Path] = None,
        flags_dir: Optional[Path] = None,
        default_language: str = DEFAULT_LANGUAGE,
    ) -> None:
        self.locales_dir = locales_dir or resource_path("locales")
        self.flags_dir = flags_dir or resource_path("assets/flags")
        self.default_language = default_language

        self._fallback_data: dict[str, Any] = _load_json_dict(
            self.locales_dir / f"{self.default_language}.json"
        )
        self._active_language: str = self.default_language
        self._active_data: dict[str, Any] = self._fallback_data

    @property
    def current_language(self) -> str:
        """Return the currently active language code."""
        return self._active_language

    def available_languages(self) -> list[LanguageInfo]:
        """Discover all ``*.json`` locale files and pair them with PNG flags."""
        if not self.locales_dir.is_dir():
            return []

        languages: list[LanguageInfo] = []
        for locale_file in sorted(self.locales_dir.glob("*.json")):
            code = locale_file.stem
            data = _load_json_dict(locale_file)
            name = _lookup_nested(data, "meta.language_name") or code.upper()
            flag_candidate = self.flags_dir / f"{code}.png"
            flag_path = flag_candidate if flag_candidate.is_file() else None
            languages.append(
                LanguageInfo(
                    code=code,
                    name=name,
                    locale_path=locale_file,
                    flag_path=flag_path,
                )
            )

        languages.sort(key=lambda item: (item.code != self.default_language, item.code))
        return languages

    def set_language(self, language_code: str) -> str:
        """Switch active language, falling back to default if unavailable."""
        target_file = self.locales_dir / f"{language_code}.json"
        if language_code == self.default_language or not target_file.is_file():
            self._active_language = self.default_language
            self._active_data = self._fallback_data
            return self._active_language

        self._active_language = language_code
        self._active_data = _load_json_dict(target_file)
        return self._active_language

    def t(self, key: str, **kwargs: Any) -> str:
        """Translate a dotted key with fallback to English and safe formatting."""
        template = _lookup_nested(self._active_data, key)
        if template is None:
            template = _lookup_nested(self._fallback_data, key)
        if template is None:
            return key

        if kwargs:
            try:
                return template.format(**kwargs)
            except (KeyError, ValueError):
                return template
        return template
