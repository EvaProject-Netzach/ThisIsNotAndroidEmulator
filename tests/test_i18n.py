"""Unit tests for core.i18n modular JSON localization."""

from __future__ import annotations

import json
from pathlib import Path

from tinae.core.i18n import I18nManager, SUPPORTED_LANGUAGES, normalize_locale_code


def test_normalize_locale_code_maps_variants_and_fallbacks() -> None:
    """normalize_locale_code maps pt-BR/zh variants and falls back to en."""
    assert normalize_locale_code("pt_BR") == "pt"
    assert normalize_locale_code("pt-PT") == "pt"
    assert normalize_locale_code("zh_CN") == "zh-CN"
    assert normalize_locale_code("zh-SG") == "zh-CN"
    assert normalize_locale_code("zh_TW") == "zh-TW"
    assert normalize_locale_code("zh-HK") == "zh-TW"
    assert normalize_locale_code("xx_YY") == "en"
    assert normalize_locale_code(None) == "en"


def test_all_13_locales_have_all_en_keys() -> None:
    """Every supported locale JSON must contain all keys present in en.json."""
    locales_dir = Path("locales")
    en_data = json.loads((locales_dir / "en.json").read_text(encoding="utf-8"))

    def _collect_keys(d: dict, prefix: str = "") -> set[str]:
        keys: set[str] = set()
        for k, v in d.items():
            full = f"{prefix}.{k}" if prefix else k
            if isinstance(v, dict):
                keys |= _collect_keys(v, full)
            else:
                keys.add(full)
        return keys

    en_keys = _collect_keys(en_data)
    for code in SUPPORTED_LANGUAGES:
        data = json.loads((locales_dir / f"{code}.json").read_text(encoding="utf-8"))
        assert en_keys <= _collect_keys(data), f"Missing keys in {code}.json"


def test_i18n_switches_all_13_languages() -> None:
    """I18nManager switches cleanly across all 13 supported languages."""
    mgr = I18nManager(locales_dir=Path("locales"), default_language="en")
    for code in SUPPORTED_LANGUAGES:
        mgr.set_language(code)
        assert mgr.active_language == code
        assert mgr.t("app.title") == "TINAE"
        assert mgr.t("os.unsupported_banner") != "os.unsupported_banner"
        assert mgr.t("virt.blocked_banner") != "virt.blocked_banner"
        assert mgr.t("virt.tutorial_btn") != "virt.tutorial_btn"
        assert mgr.t("final_step.auto_apply_btn") != "final_step.auto_apply_btn"
        assert mgr.t("final_step.auto_applied") != "final_step.auto_applied"
        assert mgr.t("final_step.fallback_needed") != "final_step.fallback_needed"
        lang_lbl = mgr.t("app.language_label")
        env_title = mgr.t("env.section_title")
        assert "." not in lang_lbl and "." not in env_title
        if code != "en":
            assert lang_lbl != "Language"
            assert env_title != "Detected Environment"


def test_top_bar_refresh_texts_all_13_languages() -> None:
    """TopBar instantiates and refreshes across all 13 languages without errors."""
    import customtkinter as ctk
    from tinae.gui.top_bar import TopBar

    root = ctk.CTk()
    root.withdraw()
    try:
        mgr = I18nManager(locales_dir=Path("locales"), default_language="en")
        bar = TopBar(root, mgr, on_language_change=lambda _c: None)
        for code in SUPPORTED_LANGUAGES:
            mgr.set_language(code)
            bar.refresh_texts()
            assert bar._lang_var.get() == SUPPORTED_LANGUAGES[code]
    finally:
        root.destroy()


def test_11_new_locales_have_less_than_5_percent_english_overlap() -> None:
    """Ensure the 11 new locales have <=5% keys identical to English."""
    locales_dir = Path("locales")
    en_data = json.loads((locales_dir / "en.json").read_text(encoding="utf-8"))

    def _flatten(d: dict, prefix: str = "") -> dict[str, str]:
        out: dict[str, str] = {}
        for k, v in d.items():
            full = f"{prefix}.{k}" if prefix else k
            if isinstance(v, dict):
                out.update(_flatten(v, full))
            else:
                out[full] = str(v)
        return out

    en_flat = _flatten(en_data)
    for code in SUPPORTED_LANGUAGES:
        if code in {"en", "es"}:
            continue
        loc_flat = _flatten(
            json.loads((locales_dir / f"{code}.json").read_text(encoding="utf-8"))
        )
        same = sum(1 for k, v in en_flat.items() if loc_flat.get(k) == v)
        ratio = same / len(en_flat)
        assert ratio <= 0.05, f"{code}.json has {ratio:.1%} keys identical to English"
from tinae.core.paths import resource_path


def test_i18n_loads_repo_locales() -> None:
    """I18nManager discovers bundled en and es locales and translates keys."""
    i18n = I18nManager(default_language="en")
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
