"""Unit tests for core.i18n modular JSON localization."""

from __future__ import annotations

import json
from pathlib import Path

from tinae.core.i18n import I18nManager
from tinae.core.paths import resource_path


def test_i18n_loads_repo_locales() -> None:
    """I18nManager discovers bundled en and es locales and translates keys."""
    i18n = I18nManager()
    codes = [lang.code for lang in i18n.available_languages()]
    assert "en" in codes
    assert "es" in codes

    assert i18n.t("actions.install_button") == "Install"
    i18n.set_language("es")
    assert i18n.t("actions.install_button") == "Instalar"


def test_i18n_fallback_to_english_on_missing_key(tmp_path: Path) -> None:
    """Missing keys in active locale fall back to en.json, then to key name."""
    locales_dir = tmp_path / "locales"
    flags_dir = tmp_path / "flags"
    locales_dir.mkdir()
    flags_dir.mkdir()

    (locales_dir / "en.json").write_text(
        json.dumps(
            {
                "meta": {"language_name": "English"},
                "greeting": "Hello {name}",
                "only_en": "English Only",
            }
        ),
        encoding="utf-8",
    )
    (locales_dir / "fr.json").write_text(
        json.dumps(
            {
                "meta": {"language_name": "Français"},
                "greeting": "Bonjour {name}",
            }
        ),
        encoding="utf-8",
    )
    (flags_dir / "fr.png").write_bytes(b"png-stub")

    i18n = I18nManager(locales_dir=locales_dir, flags_dir=flags_dir)
    langs = {lang.code: lang for lang in i18n.available_languages()}
    assert langs["fr"].flag_path == flags_dir / "fr.png"
    assert langs["en"].flag_path is None

    i18n.set_language("fr")
    assert i18n.t("greeting", name="TINAE") == "Bonjour TINAE"
    assert i18n.t("only_en") == "English Only"
    assert i18n.t("non.existent.key") == "non.existent.key"


def test_repo_es_locale_has_all_en_keys() -> None:
    """Ensure es.json covers every key present in en.json."""
    en_data = json.loads(resource_path("locales/en.json").read_text(encoding="utf-8"))
    es_data = json.loads(resource_path("locales/es.json").read_text(encoding="utf-8"))

    def collect_keys(data: dict, prefix: str = "") -> set[str]:
        keys: set[str] = set()
        for k, v in data.items():
            full = f"{prefix}.{k}" if prefix else k
            if isinstance(v, dict):
                keys.update(collect_keys(v, full))
            else:
                keys.add(full)
        return keys

    assert collect_keys(en_data) == collect_keys(es_data)
