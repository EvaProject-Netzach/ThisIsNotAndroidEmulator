"""Smoke tests for GUI imports and strict core/GUI decoupling."""

from __future__ import annotations

import ast
from pathlib import Path

from tinae.core.paths import resource_path


def test_gui_modules_import_cleanly() -> None:
    """All GUI modules and main entrypoint import without syntax or import errors."""
    import tinae.gui.apk_installer_window  # noqa: F401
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
