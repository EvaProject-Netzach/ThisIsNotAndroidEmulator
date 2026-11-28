"""Smoke tests for GUI imports and strict core/GUI decoupling."""

from __future__ import annotations

import ast
from pathlib import Path

from tinae.core.paths import resource_path


def test_gui_modules_import_cleanly() -> None:
    """All GUI modules and main entrypoint import without syntax or import errors."""
    import tinae.gui.app  # noqa: F401
    import tinae.gui.console_panel  # noqa: F401
    import tinae.gui.env_panel  # noqa: F401
    import tinae.gui.options_panel  # noqa: F401
    import tinae.gui.reboot_dialog  # noqa: F401
    import tinae.gui.top_bar  # noqa: F401
    import tinae.gui.uninstall_dialog  # noqa: F401
    import tinae.main  # noqa: F401


def test_core_never_imports_gui_toolkits() -> None:
    """Verify no module in src/tinae/core imports tkinter or customtkinter."""
    core_dir = resource_path("src/tinae/core")
    forbidden = {"tkinter", "customtkinter"}

    for py_file in core_dir.glob("*.py"):
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert alias.name.split(".")[0] not in forbidden, py_file
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert node.module.split(".")[0] not in forbidden, py_file


def test_required_assets_exist() -> None:
    """Verify bundled flag PNGs and ICO icon exist in assets/."""
    assert resource_path("assets/flags/en.png").is_file()
    assert resource_path("assets/flags/es.png").is_file()
    assert resource_path("assets/icons/tinae.ico").is_file()


def test_windows_10_gui_blocks_install_and_override_while_win11_enables() -> None:
    """EnvPanel and ConsolePanel disable Install & override on Win10 and enable on Win11."""
    import customtkinter as ctk
    from tinae.core.i18n import I18nManager
    from tinae.gui.console_panel import ConsolePanel
    from tinae.gui.env_panel import EnvPanel

    root = ctk.CTk()
    root.withdraw()
    try:
        i18n = I18nManager(locales_dir=Path("locales"), default_language="en")
        env_panel = EnvPanel(root, i18n)
        console_panel = ConsolePanel(
            root,
            i18n,
            on_install=lambda: None,
            on_continue=lambda: None,
            on_cancel=lambda: None,
            on_uninstall=lambda: None,
            on_verify=lambda: None,
            on_open_logs=lambda: None,
            on_launch_wsa=lambda: None,
        )

        # Windows 10 (unsupported)
        env_panel.set_os_supported(False)
        env_panel.set_controls_enabled(True)
        console_panel.set_os_supported(False)
        assert console_panel._primary_button.cget("state") == "disabled"
        assert env_panel._override_menu.cget("state") == "disabled"
        assert console_panel._os_banner.winfo_manager() == "grid"
        assert "Windows 11" in console_panel._os_banner_label.cget("text")

        # Windows 11 (supported)
        env_panel.set_os_supported(True)
        env_panel.set_controls_enabled(True)
        console_panel.set_os_supported(True)
        assert console_panel._primary_button.cget("state") == "normal"
        assert env_panel._override_menu.cget("state") == "normal"
        assert console_panel._os_banner.winfo_manager() == ""
    finally:
        root.destroy()


def test_virtualization_disabled_blocks_install_and_opens_board_tutorial(
    monkeypatch,
) -> None:
    """Virtualization=False shows BIOS banner, disables Install, and opens board URL."""
    import customtkinter as ctk
    from tinae.core.i18n import I18nManager
    from tinae.gui.console_panel import ConsolePanel

    opened_urls: list[str] = []
    monkeypatch.setattr("tinae.gui.console_panel.webbrowser.open", opened_urls.append)

    root = ctk.CTk()
    root.withdraw()
    try:
        i18n = I18nManager(locales_dir=Path("locales"), default_language="en")
        panel = ConsolePanel(
            root,
            i18n,
            on_install=lambda: None,
            on_continue=lambda: None,
            on_cancel=lambda: None,
            on_uninstall=lambda: None,
            on_verify=lambda: None,
            on_open_logs=lambda: None,
            on_launch_wsa=lambda: None,
        )

        panel.set_virtualization_status(False, "ASUS", "ROG STRIX B550")
        assert panel._primary_button.cget("state") == "disabled"
        assert panel._virt_banner.winfo_manager() == "grid"
        assert "BIOS" in panel._virt_banner_label.cget("text")

        panel._open_virt_tutorial()
        assert len(opened_urls) == 1
        assert "ASUS" in opened_urls[0] and "B550" in opened_urls[0]

        panel.set_virtualization_status(True, "ASUS", "ROG STRIX B550")
        assert panel._primary_button.cget("state") == "normal"
        assert panel._virt_banner.winfo_manager() == ""
    finally:
        root.destroy()


def test_final_step_dialog_auto_apply_and_fallback(monkeypatch) -> None:
    """FinalStepDialog applies natively and reveals PowerShell fallback on PermissionError."""
    import customtkinter as ctk
    from tinae.core.i18n import I18nManager
    from tinae.gui.final_step_dialog import FinalStepDialog

    verified_calls: list[bool] = []
    root = ctk.CTk()
    root.withdraw()
    try:
        i18n = I18nManager(locales_dir=Path("locales"), default_language="en")
        dlg = FinalStepDialog(
            root, i18n, on_verified=lambda: verified_calls.append(True)
        )
        assert dlg._fallback_frame.winfo_manager() == ""

        after_calls: list[int] = []
        orig_after = dlg.after
        monkeypatch.setattr(
            dlg,
            "after",
            lambda ms, fn, *a: after_calls.append(ms) or orig_after(ms, fn, *a),
        )

        monkeypatch.setattr(
            "tinae.gui.final_step_dialog.apply_apk_association_native",
            lambda _l: False,
        )
        dlg._auto_apply()
        assert len(verified_calls) == 1
        assert dlg._fallback_frame.winfo_manager() == "grid"
        assert after_calls == []

        monkeypatch.setattr(
            "tinae.gui.final_step_dialog.apply_apk_association_native",
            lambda _l: True,
        )
        dlg._auto_apply()
        assert len(verified_calls) == 2
        assert dlg._fallback_frame.winfo_manager() == ""
        assert 900 in after_calls
        dlg.destroy()
    finally:
        root.destroy()


def test_app_auto_fit_geometry_respects_reqheight_and_screen_cap() -> None:
    """_auto_fit_geometry computes max(reqheight+16, 720) capped at 90% screen height."""
    from types import SimpleNamespace
    from tinae.gui.app import TinaeApp

    calls: dict[str, object] = {}
    fake = SimpleNamespace(
        update_idletasks=lambda: calls.setdefault("idletasks", True),
        winfo_screenheight=lambda: 864,
        winfo_reqheight=lambda: 740,
        geometry=lambda g: calls.__setitem__("geometry", g),
        minsize=lambda w, h: calls.__setitem__("minsize", (w, h)),
    )
    w, h = TinaeApp._auto_fit_geometry(fake)  # type: ignore[arg-type]
    assert (w, h) == (980, 756)
    assert calls["geometry"] == "980x756"
    assert calls["minsize"] == (920, 680)
