"""Unit tests for core.shortcut_manager Desktop/Taskbar .lnk creation and cleanup."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from tinae.core.logger import DualLogger
from tinae.core.models import InstallConfig, TargetPlatform
from tinae.core.runner import CommandResult
from tinae.core.shortcut_manager import (
    AppShortcutTarget,
    build_shortcut_targets,
    create_app_shortcuts,
    list_third_party_packages,
    remove_created_shortcuts,
)


def test_build_shortcut_targets_includes_selected_stores_and_custom_apks() -> None:
    """build_shortcut_targets maps GApps, F-Droid, Aurora, and custom APKs."""
    config = InstallConfig(
        target=TargetPlatform.WIN11_X64,
        include_gapps=True,
        install_fdroid=True,
        install_aurora=True,
    )
    custom = [AppShortcutTarget(display_name="MyApp", package_name="com.example.app")]
    targets = build_shortcut_targets(config, discovered_custom_packages=custom)

    assert [(t.display_name, t.package_name) for t in targets] == [
        ("Google Play Store", "com.android.vending"),
        ("F-Droid", "org.fdroid.fdroid"),
        ("Aurora Store", "com.aurora.store"),
        ("MyApp", "com.example.app"),
    ]


def test_list_third_party_packages_parses_adb_pm_output(tmp_path: Path) -> None:
    """list_third_party_packages extracts package names from pm list packages -3."""
    runner = MagicMock()
    runner.run.return_value = CommandResult(
        command=["adb"],
        returncode=0,
        stdout="package:org.fdroid.fdroid\npackage:com.example.game\n",
        stderr="",
    )
    pkgs = list_third_party_packages(tmp_path / "adb.exe", runner)
    assert pkgs == {"org.fdroid.fdroid", "com.example.game"}


def test_create_and_remove_app_shortcuts_copies_start_menu_icons(
    tmp_path: Path,
) -> None:
    """create_app_shortcuts copies native WSA Start Menu .lnk files when available."""
    wsa_dir = tmp_path / "WSA" / "WsaClient"
    wsa_dir.mkdir(parents=True)
    (wsa_dir / "WsaClient.exe").write_bytes(b"stub")

    start_menu_dir = tmp_path / "StartMenu" / "Programs"
    start_menu_dir.mkdir(parents=True)
    native_play_lnk = start_menu_dir / "Google Play Store.lnk"
    native_play_lnk.write_bytes(b"native-lnk-with-android-icon")

    desk_dir = tmp_path / "Desktop"
    tbar_dir = tmp_path / "Taskbar"
    app_data = tmp_path / "AppData"
    app_data.mkdir()

    runner = MagicMock()
    runner.run.return_value = CommandResult(
        command=["powershell"], returncode=0, stdout="", stderr=""
    )

    logger = DualLogger(log_file=tmp_path / "shortcuts.log")
    config = InstallConfig(
        target=TargetPlatform.WIN11_X64,
        include_gapps=True,
        add_shortcuts_desktop=True,
        add_shortcuts_taskbar=True,
    )
    created = create_app_shortcuts(
        config,
        runner,
        logger,
        wsa_dir=tmp_path / "WSA",
        app_data_dir=app_data,
        desktop_dir=desk_dir,
        taskbar_dir=tbar_dir,
        start_menu_dir=start_menu_dir,
        wait_seconds=0.0,
    )

    assert len(created) == 2
    assert (desk_dir / "Google Play Store.lnk").read_bytes() == b"native-lnk-with-android-icon"
    assert (tbar_dir / "Google Play Store.lnk").read_bytes() == b"native-lnk-with-android-icon"
    assert (app_data / "shortcuts.json").is_file()

    remove_created_shortcuts(logger, app_data_dir=app_data)
    logger.close()

    assert not (desk_dir / "Google Play Store.lnk").exists()
    assert not (tbar_dir / "Google Play Store.lnk").exists()
    assert not (app_data / "shortcuts.json").exists()
