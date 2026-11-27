"""Unit tests for core.wsa_installer DISM enablement, staging, and registration."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from tinae.core.logger import DualLogger
from tinae.core.models import DismFeatureStatus
from tinae.core.runner import CommandResult
from tinae.core.wsa_installer import (
    WsaInstallError,
    ensure_dism_features,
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


def test_stage_and_register_wsa_package(tmp_path: Path) -> None:
    """stage_wsa_files copies nested WSA build persistently and registers manifest."""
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

    ps_cmd = runner.run.call_args.args[0]
    assert ps_cmd[0] == "powershell"
    assert "Add-AppxPackage -Register" in ps_cmd[-1]
    assert str(persistent_dir / "AppxManifest.xml") in ps_cmd[-1]
