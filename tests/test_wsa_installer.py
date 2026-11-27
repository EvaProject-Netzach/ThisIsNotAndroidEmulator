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
    WsaInstallError,
    ensure_dism_features,
    ensure_sideloading_enabled,
    register_wsa_package,
    stage_wsa_files,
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
    runner.run.return_value = CommandResult(
        command=["powershell"], returncode=0, stdout="", stderr=""
    )
    register_wsa_package(staged, runner, logger)
    logger.close()

    sideload_spy.assert_called_once_with(logger)
    ps_cmd = runner.run.call_args.args[0]
    assert ps_cmd[0] == "powershell"
    assert "Add-AppxPackage -Register" in ps_cmd[-1]
    assert str(persistent_dir / "AppxManifest.xml") in ps_cmd[-1]
