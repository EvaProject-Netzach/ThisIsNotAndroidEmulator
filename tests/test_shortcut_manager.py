"""Unit tests for core.shortcut_manager Start Menu .lnk copying and cleanup."""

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
    normalize_shortcut_name,
    remove_created_shortcuts,
    snapshot_start_menu_shortcuts,
)


def test_normalize_shortcut_name_handles_nbsp() -> None:
    """normalize_shortcut_name replaces \\u00a0 with regular spaces."""
    assert normalize_shortcut_name("Play\u00a0Store") == "play store"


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
        ("Play Store", "com.android.vending"),
        ("F-Droid", "org.fdroid.fdroid"),
        ("Aurora Store", "com.aurora.store"),
        ("MyApp", "com.example.app"),
    ]


def test_create_and_remove_app_shortcuts_copies_nbsp_and_new_links(
    tmp_path: Path,
) -> None:
    """create_app_shortcuts copies real Start Menu .lnk files including NBSP names."""
    start_menu_dir = tmp_path / "StartMenu" / "Programs"
    start_menu_dir.mkdir(parents=True)
    existing_unrelated = start_menu_dir / "Notepad.lnk"
    existing_unrelated.write_bytes(b"unrelated")

    initial_snapshot = snapshot_start_menu_shortcuts(start_menu_dir)

    # Simulate WSA creating Play\u00a0Store.lnk, excluded Google.lnk, and F-Droid.lnk
    play_lnk = start_menu_dir / "Play\u00a0Store.lnk"
    play_lnk.write_bytes(b"native-play-store-lnk")
    (start_menu_dir / "Google.lnk").write_bytes(b"excluded-google-gear")
    (start_menu_dir / "Windows Subsystem for Android.lnk").write_bytes(b"excluded-wsa")
    new_app_lnk = start_menu_dir / "F-Droid.lnk"
    new_app_lnk.write_bytes(b"native-fdroid-lnk")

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
        install_fdroid=True,
        add_shortcuts_desktop=True,
        add_shortcuts_taskbar=True,
    )
    created = create_app_shortcuts(
        config,
        runner,
        logger,
        app_data_dir=app_data,
        desktop_dir=desk_dir,
        taskbar_dir=tbar_dir,
        start_menu_dir=start_menu_dir,
        initial_start_menu_snapshot=initial_snapshot,
        wait_seconds=0.0,
    )

    assert len(created) == 4
    assert (desk_dir / "Play Store.lnk").read_bytes() == b"native-play-store-lnk"
    assert (desk_dir / "F-Droid.lnk").read_bytes() == b"native-fdroid-lnk"
    assert (tbar_dir / "Play Store.lnk").read_bytes() == b"native-play-store-lnk"
    assert not (desk_dir / "Google.lnk").exists()
    assert not (desk_dir / "Windows Subsystem for Android.lnk").exists()
    assert not (desk_dir / "Notepad.lnk").exists()

    # Also plant a legacy Google Play Store.lnk to verify cleanup removes it
    (desk_dir / "Google Play Store.lnk").write_bytes(b"legacy")

    remove_created_shortcuts(
        logger,
        app_data_dir=app_data,
        desktop_dir=desk_dir,
        taskbar_dir=tbar_dir,
    )
    logger.close()

    assert not (desk_dir / "Play Store.lnk").exists()
    assert not (desk_dir / "F-Droid.lnk").exists()
    assert not (desk_dir / "Google Play Store.lnk").exists()
    assert not (tbar_dir / "Play Store.lnk").exists()
    assert not (app_data / "shortcuts.json").exists()


def test_create_app_shortcuts_never_creates_synthetic_lnk_when_missing(
    tmp_path: Path,
) -> None:
    """When Start Menu has no .lnk, no synthetic WsaClient.exe shortcut is created."""
    start_menu_dir = tmp_path / "EmptyStartMenu"
    start_menu_dir.mkdir()
    desk_dir = tmp_path / "Desktop"
    app_data = tmp_path / "AppData"
    app_data.mkdir()

    logger = DualLogger(log_file=tmp_path / "empty_shortcuts.log")
    created = create_app_shortcuts(
        InstallConfig(
            target=TargetPlatform.WIN11_X64,
            include_gapps=True,
            add_shortcuts_desktop=True,
            add_shortcuts_taskbar=False,
        ),
        MagicMock(),
        logger,
        app_data_dir=app_data,
        desktop_dir=desk_dir,
        start_menu_dir=start_menu_dir,
        wait_seconds=0.0,
    )
    logger.close()

    assert created == []
    assert not desk_dir.exists()
