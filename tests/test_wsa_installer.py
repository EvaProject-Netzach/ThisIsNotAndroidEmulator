"""Unit tests for core.wsa_installer DISM enablement, staging, and registration."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from tinae.core import wsa_installer
from tinae.core.logger import DualLogger
from tinae.core.models import DismFeatureStatus
from tinae.core.runner import CommandResult
from tinae.core.wsa_installer import (
    APP_MODEL_UNLOCK_KEY,
    WSA_APP_USER_MODEL_ID,
    WsaInstallError,
    enable_developer_mode_via_ui,
    ensure_dism_features,
    ensure_sideloading_enabled,
    is_wsa_installed,
    launch_wsa,
    register_wsa_package,
    stage_wsa_files,
    strip_apk_file_association_from_manifest,
    verify_wsa_registered,
)


def test_ensure_dism_features_detects_reboot_required(tmp_path: Path) -> None:
    """DISM exit code 3010 triggers reboot_required=True."""
    logger = DualLogger(log_file=tmp_path / "dism.log")
    runner = MagicMock()
    runner.run.return_value = CommandResult(
        command=["dism"], returncode=3010, stdout="Restart Windows", stderr=""
    )

    features = [
        DismFeatureStatus("VirtualMachinePlatform", enabled=False),
        DismFeatureStatus("HypervisorPlatform", enabled=True),
    ]
    reboot = ensure_dism_features(features, runner, logger)
    logger.close()

    assert reboot is True
    runner.run.assert_called_once()
    assert "/FeatureName:VirtualMachinePlatform" in runner.run.call_args.args[0]


def test_ensure_dism_features_raises_on_error_exit(tmp_path: Path) -> None:
    """Non-zero DISM exit codes other than 3010 raise WsaInstallError."""
    logger = DualLogger(log_file=tmp_path / "dism_err.log")
    runner = MagicMock()
    runner.run.return_value = CommandResult(
        command=["dism"], returncode=740, stdout="", stderr="Elevation required"
    )

    with pytest.raises(WsaInstallError):
        ensure_dism_features(
            [DismFeatureStatus("VirtualMachinePlatform", enabled=False)],
            runner,
            logger,
        )
    logger.close()


def test_ensure_sideloading_enabled_writes_registry_dwords(
    monkeypatch, tmp_path: Path
) -> None:
    """ensure_sideloading_enabled sets both AppModelUnlock DWORDs to 1."""
    fake_key = MagicMock()
    fake_key.__enter__ = MagicMock(return_value=fake_key)
    fake_key.__exit__ = MagicMock(return_value=False)

    set_calls: list[tuple[str, int, int]] = []
    fake_winreg = SimpleNamespace(
        HKEY_LOCAL_MACHINE="HKLM",
        KEY_SET_VALUE=2,
        REG_DWORD=4,
        CreateKeyEx=MagicMock(return_value=fake_key),
        SetValueEx=lambda _k, name, _res, reg_type, val: set_calls.append(
            (name, reg_type, val)
        ),
    )
    monkeypatch.setattr(wsa_installer, "winreg", fake_winreg)

    logger = DualLogger(log_file=tmp_path / "sideload.log")
    ensure_sideloading_enabled(logger)
    logger.close()

    fake_winreg.CreateKeyEx.assert_called_once_with(
        "HKLM", APP_MODEL_UNLOCK_KEY, 0, 2
    )
    assert set_calls == [
        ("AllowAllTrustedApps", 4, 1),
        ("AllowDevelopmentWithoutDevLicense", 4, 1),
    ]


def test_stage_and_register_wsa_package(monkeypatch, tmp_path: Path) -> None:
    """stage_wsa_files copies nested WSA build persistently and registers manifest."""
    sideload_spy = MagicMock()
    monkeypatch.setattr(wsa_installer, "ensure_sideloading_enabled", sideload_spy)
    extracted = tmp_path / "staging"
    nested = extracted / "WSA_2407_x64"
    nested.mkdir(parents=True)
    (nested / "AppxManifest.xml").write_text("<Package/>", encoding="utf-8")
    (nested / "WsaClient.exe").write_bytes(b"stub")

    persistent_dir = tmp_path / "persistent" / "WSA"
    logger = DualLogger(log_file=tmp_path / "wsa.log")

    staged = stage_wsa_files(extracted, logger, install_dir=persistent_dir)
    assert staged == persistent_dir
    assert (persistent_dir / "AppxManifest.xml").is_file()
    assert (persistent_dir / "WsaClient.exe").is_file()

    runner = MagicMock()
    runner.run.side_effect = [
        CommandResult(command=["powershell"], returncode=0, stdout="", stderr=""),
        CommandResult(
            command=["powershell"],
            returncode=0,
            stdout="MicrosoftCorporationII.WindowsSubsystemForAndroid_2407.40000.4.0_x64__8wekyb3d8bbwe\n",
            stderr="",
        ),
    ]
    register_wsa_package(staged, runner, logger)
    logger.close()

    sideload_spy.assert_called_once_with(logger)
    assert runner.run.call_count == 2
    ps_cmd = runner.run.call_args_list[0].args[0]
    assert ps_cmd[0] == "powershell"
    assert "Add-AppxPackage -Register" in ps_cmd[-1]
    assert str(persistent_dir / "AppxManifest.xml") in ps_cmd[-1]


def test_verify_wsa_registered_raises_when_missing(tmp_path: Path) -> None:
    """verify_wsa_registered raises WsaInstallError if AppX package is absent."""
    logger = DualLogger(log_file=tmp_path / "verify_fail.log")
    runner = MagicMock()
    runner.run.return_value = CommandResult(
        command=["powershell"], returncode=0, stdout="\n", stderr=""
    )

    with pytest.raises(WsaInstallError):
        verify_wsa_registered(runner, logger)
    logger.close()


def test_launch_wsa_invokes_explorer_uwp(monkeypatch, tmp_path: Path) -> None:
    """launch_wsa launches WSA via explorer.exe shell:AppsFolder!SettingsApp."""
    wsa_dir = tmp_path / "WSA"
    wsa_dir.mkdir()
    (wsa_dir / "AppxManifest.xml").write_text(
        '<Package><Applications><Application Id="SettingsApp"/></Applications></Package>',
        encoding="utf-8",
    )

    started: list[str] = []
    monkeypatch.setattr(
        wsa_installer.os,
        "startfile",
        lambda target: started.append(target),
        raising=False,
    )

    logger = DualLogger(log_file=tmp_path / "launch.log")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(wsa_installer.subprocess, "run", lambda *_a, **_kw: None)
    monkeypatch.setattr(wsa_installer.time, "sleep", lambda _s: None)
    assert launch_wsa(logger, wsa_dir=wsa_dir) is True
    logger.close()
    assert started == ["wsa://com.android.settings"]


def test_enable_developer_mode_via_ui_toggles_and_connects_adb(
    monkeypatch, tmp_path: Path
) -> None:
    """enable_developer_mode_via_ui runs UIAutomation script and adb connect."""
    monkeypatch.setattr(
        "tinae.core.wsa_installer.launch_wsa", lambda *_a, **_kw: True
    )
    port_states = iter([False, False, True, True])
    monkeypatch.setattr(
        "tinae.core.wsa_installer.is_wsa_adb_port_open",
        lambda *_a, **_kw: next(port_states, True),
    )
    adb_exe = tmp_path / "wsa-pacman" / "embedded-tools" / "adb.exe"
    adb_exe.parent.mkdir(parents=True)
    adb_exe.write_bytes(b"adb")

    runner = MagicMock()
    runner.run.return_value = CommandResult(
        command=["powershell"], returncode=0, stdout="", stderr=""
    )

    logger = DualLogger(log_file=tmp_path / "ui_devmode.log")
    ok = enable_developer_mode_via_ui(
        runner,
        logger,
        app_data_dir=tmp_path,
        window_wait_seconds=0.0,
        retry_interval=0.0,
        port_wait_seconds=0.0,
    )
    logger.close()

    assert ok is True
    cmds = [call.args[0] for call in runner.run.call_args_list]
    assert any("UIAutomationClient" in c[-1] for c in cmds)
    assert cmds[-1] == [str(adb_exe), "connect", "127.0.0.1:58526"]


def test_enable_developer_mode_via_ui_is_non_blocking_on_failure(
    monkeypatch, tmp_path: Path
) -> None:
    """enable_developer_mode_via_ui returns False without raising on UI failure."""
    monkeypatch.setattr(
        "tinae.core.wsa_installer.launch_wsa", lambda *_a, **_kw: True
    )
    monkeypatch.setattr(
        "tinae.core.wsa_installer.is_wsa_adb_port_open", lambda *_a, **_kw: False
    )
    runner = MagicMock()
    runner.run.return_value = CommandResult(
        command=["powershell"], returncode=1, stdout="", stderr="not found"
    )

    logger = DualLogger(log_file=tmp_path / "ui_devmode_fail.log")
    ok = enable_developer_mode_via_ui(
        runner,
        logger,
        app_data_dir=tmp_path,
        window_wait_seconds=0.0,
        retry_interval=0.0,
        port_wait_seconds=0.0,
    )
    logger.close()
    assert ok is False


def test_is_wsa_installed_checks_package_presence(tmp_path: Path) -> None:
    """is_wsa_installed returns True when PackageFullName is non-empty."""
    logger = DualLogger(log_file=tmp_path / "check_wsa.log")
    runner = MagicMock()
    runner.run.side_effect = [
        CommandResult(
            command=["powershell"],
            returncode=0,
            stdout="MicrosoftCorporationII.WindowsSubsystemForAndroid_2407_x64\n",
            stderr="",
        ),
        CommandResult(command=["powershell"], returncode=0, stdout="\n", stderr=""),
    ]

    assert is_wsa_installed(runner, logger) is True
    assert is_wsa_installed(runner, logger) is False
    logger.close()


def test_strip_apk_file_association_preserves_protocols(tmp_path: Path) -> None:
    """strip_apk_file_association_from_manifest removes .apk but keeps wsa://."""
    manifest = tmp_path / "AppxManifest.xml"
    manifest.write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10" '
        'xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10">\n'
        "  <Applications>\n"
        '    <Application Id="App">\n'
        "      <Extensions>\n"
        '        <uap:Extension Category="windows.fileTypeAssociation">\n'
        '          <uap:FileTypeAssociation Name="apk">\n'
        "            <uap:SupportedFileTypes>\n"
        "              <uap:FileType>.apk</uap:FileType>\n"
        "            </uap:SupportedFileTypes>\n"
        "          </uap:FileTypeAssociation>\n"
        "        </uap:Extension>\n"
        '        <uap:Extension Category="windows.protocol">\n'
        '          <uap:Protocol Name="wsa" />\n'
        "        </uap:Extension>\n"
        "      </Extensions>\n"
        "    </Application>\n"
        "  </Applications>\n"
        "</Package>\n",
        encoding="utf-8",
    )

    logger = DualLogger(log_file=tmp_path / "manifest.log")
    removed = strip_apk_file_association_from_manifest(manifest, logger)
    logger.close()

    updated = manifest.read_text(encoding="utf-8")
    assert removed is True
    assert "windows.fileTypeAssociation" not in updated
    assert ".apk" not in updated
    assert 'Name="wsa"' in updated
