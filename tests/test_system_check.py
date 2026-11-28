"""Unit tests for core.system_check Windows environment inspection."""

from __future__ import annotations

import types
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from tinae.core import system_check
from tinae.core.logger import DualLogger
from tinae.core.models import Architecture, TargetPlatform, WindowsFamily
from tinae.core.runner import CommandExecutionError, CommandResult


def _make_fake_winreg(values: dict[str, object]):
    """Build a minimal winreg stub returning ``values`` from QueryValueEx."""
    fake_key = MagicMock()
    fake_key.__enter__ = MagicMock(return_value=fake_key)
    fake_key.__exit__ = MagicMock(return_value=False)

    def query_value_ex(_key, name: str):
        if name not in values:
            raise FileNotFoundError(name)
        return values[name], 1

    return SimpleNamespace(
        HKEY_LOCAL_MACHINE="HKLM",
        OpenKey=MagicMock(return_value=fake_key),
        QueryValueEx=query_value_ex,
    )


def test_classify_windows_family_handles_ltsc_and_custom_builds() -> None:
    """Build numbers < 22000 map to Win10 and >= 22000 map to Win11."""
    assert system_check.classify_windows_family(17763) == WindowsFamily.WIN10
    assert system_check.classify_windows_family(19044) == WindowsFamily.WIN10
    assert system_check.classify_windows_family(21999) == WindowsFamily.WIN10
    assert system_check.classify_windows_family(22000) == WindowsFamily.WIN11
    assert system_check.classify_windows_family(26100) == WindowsFamily.WIN11
    assert system_check.classify_windows_family(9600) == WindowsFamily.UNSUPPORTED


def test_read_windows_version_registry_ltsc(monkeypatch) -> None:
    """Registry reader extracts CurrentBuildNumber, UBR, and EditionID."""
    fake_winreg = _make_fake_winreg(
        {
            "CurrentBuildNumber": "19044",
            "UBR": 4651,
            "EditionID": "IoTEnterpriseS",
        }
    )
    monkeypatch.setattr(system_check, "winreg", fake_winreg)

    build, ubr, edition = system_check.read_windows_version_registry()
    assert build == 19044
    assert ubr == 4651
    assert edition == "IoTEnterpriseS"


def test_detect_architecture_prefers_wow64_native_env(monkeypatch) -> None:
    """PROCESSOR_ARCHITEW6432 reveals real ARM64 host under x64 emulation."""
    monkeypatch.setenv("PROCESSOR_ARCHITEW6432", "ARM64")
    monkeypatch.setenv("PROCESSOR_ARCHITECTURE", "AMD64")
    assert system_check.detect_architecture() == Architecture.ARM64

    monkeypatch.delenv("PROCESSOR_ARCHITEW6432", raising=False)
    monkeypatch.setenv("PROCESSOR_ARCHITECTURE", "AMD64")
    assert system_check.detect_architecture() == Architecture.X64


def test_parse_dism_feature_state() -> None:
    """DISM feature parser handles Enabled, Disabled, and unknown outputs."""
    enabled_out = "Feature Name : VirtualMachinePlatform\nState : Enabled\n"
    disabled_out = "Feature Name : HypervisorPlatform\nState : Disabled\n"
    pending_out = "Feature Name : VirtualMachinePlatform\nState : Enable Pending\n"

    assert system_check.parse_dism_feature_state(enabled_out) is True
    assert system_check.parse_dism_feature_state(disabled_out) is False
    assert system_check.parse_dism_feature_state(pending_out) is True
    assert system_check.parse_dism_feature_state("unrelated output") is None


def test_inspect_system_combines_checks_with_mocks(
    monkeypatch, tmp_path: Path
) -> None:
    """inspect_system aggregates registry, arch, RAM, disk, virt, and DISM."""
    fake_winreg = _make_fake_winreg(
        {
            "CurrentBuildNumber": "22631",
            "UBR": 3880,
            "EditionID": "Professional",
        }
    )
    monkeypatch.setattr(system_check, "winreg", fake_winreg)
    monkeypatch.delenv("PROCESSOR_ARCHITEW6432", raising=False)
    monkeypatch.setenv("PROCESSOR_ARCHITECTURE", "AMD64")
    monkeypatch.setattr(system_check, "detect_total_ram_gb", lambda: 16.0)
    monkeypatch.setattr(
        system_check.shutil,
        "disk_usage",
        lambda _p: types.SimpleNamespace(
            total=500 * 1024**3, used=200 * 1024**3, free=300 * 1024**3
        ),
    )

    mock_runner = MagicMock()

    def fake_run(cmd, **_kwargs):
        if cmd[0] == "powershell":
            return CommandResult(command=cmd, returncode=0, stdout="TRUE\n", stderr="")
        if "VirtualMachinePlatform" in " ".join(cmd):
            return CommandResult(
                command=cmd,
                returncode=0,
                stdout="State : Enabled\n",
                stderr="",
            )
        if "HypervisorPlatform" in " ".join(cmd):
            return CommandResult(
                command=cmd,
                returncode=0,
                stdout="State : Disabled\n",
                stderr="",
            )
        raise CommandExecutionError("unexpected command")

    mock_runner.run.side_effect = fake_run

    logger = DualLogger(log_file=tmp_path / "sys.log")
    info = system_check.inspect_system(logger, runner=mock_runner, disk_path=tmp_path)
    logger.close()

    assert info.os_family == WindowsFamily.WIN11
    assert info.build_number == 22631
    assert info.ubr == 3880
    assert info.edition_id == "Professional"
    assert info.arch == Architecture.X64
    assert info.total_ram_gb == 16.0
    assert info.free_disk_gb == 300.0
    assert info.virtualization_enabled is True
    assert info.detected_target == TargetPlatform.WIN11_X64
    assert [(f.name, f.enabled) for f in info.dism_features] == [
        ("VirtualMachinePlatform", True),
        ("HypervisorPlatform", False),
    ]
    assert info.os_supported is True


def test_windows_10_vs_windows_11_os_supported(monkeypatch, tmp_path: Path) -> None:
    """Build 19044 sets os_supported=False; builds 22631 and 26100 set os_supported=True."""
    monkeypatch.delenv("PROCESSOR_ARCHITEW6432", raising=False)
    monkeypatch.setenv("PROCESSOR_ARCHITECTURE", "AMD64")
    monkeypatch.setattr(system_check, "detect_total_ram_gb", lambda: 16.0)
    monkeypatch.setattr(system_check, "detect_free_disk_gb", lambda _p: 200.0)

    mock_runner = MagicMock()
    mock_runner.run.side_effect = lambda cmd, **_kw: CommandResult(
        command=cmd,
        returncode=0,
        stdout="TRUE\n" if cmd[0] == "powershell" else "State : Enabled\n",
        stderr="",
    )

    for build, edition, expected_family, expected_supported in (
        ("19044", "Professional", WindowsFamily.WIN10, False),
        ("22631", "Professional", WindowsFamily.WIN11, True),
        ("26100", "IoTEnterpriseS", WindowsFamily.WIN11, True),
    ):
        monkeypatch.setattr(
            system_check,
            "winreg",
            _make_fake_winreg(
                {"CurrentBuildNumber": build, "UBR": 1, "EditionID": edition}
            ),
        )
        logger = DualLogger(log_file=tmp_path / f"sys_{build}.log")
        info = system_check.inspect_system(logger, runner=mock_runner, disk_path=tmp_path)
        logger.close()
        assert info.os_family == expected_family
        assert info.os_supported is expected_supported


def test_read_motherboard_info_parses_baseboard_cim(monkeypatch) -> None:
    """read_motherboard_info extracts Win32_BaseBoard manufacturer and product."""
    monkeypatch.setattr(system_check.os, "name", "nt", raising=False)
    mock_runner = MagicMock()
    mock_runner.run.return_value = CommandResult(
        command=["powershell"],
        returncode=0,
        stdout="Gigabyte Technology Co., Ltd.|B650 AORUS ELITE AX\n",
        stderr="",
    )
    mfg, prod = system_check.read_motherboard_info(mock_runner)
    assert mfg == "Gigabyte Technology Co., Ltd."
    assert prod == "B650 AORUS ELITE AX"
