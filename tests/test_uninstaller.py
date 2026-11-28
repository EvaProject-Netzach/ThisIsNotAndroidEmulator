"""Unit tests for core.uninstaller cleanup and system feature reversion."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

from tinae.core import uninstaller
from tinae.core.logger import DualLogger
from tinae.core.runner import CommandExecutionError, CommandResult
from tinae.core.uninstaller import run_uninstall
from tinae.core.wsa_installer import APP_MODEL_UNLOCK_KEY


def test_run_uninstall_cleans_processes_appx_pacman_and_artifacts(
    monkeypatch, tmp_path: Path
) -> None:
    """run_uninstall stops processes, removes WSA & PacMan, and cleans app data."""
    local_app_data = tmp_path / "LocalAppData"
    pacman_uninst = local_app_data / "Programs" / "WSA-pacman" / "unins000.exe"
    pacman_uninst.parent.mkdir(parents=True)
    pacman_uninst.write_bytes(b"uninst")
    monkeypatch.setenv("LOCALAPPDATA", str(local_app_data))

    unassoc_spy = MagicMock()
    monkeypatch.setattr(uninstaller, "unregister_apk_association", unassoc_spy)

    app_data = local_app_data / "TINAE"
    for folder in ("WSA", "wsa-pacman", "tools", "cache", "staging", "logs"):
        (app_data / folder).mkdir(parents=True)
        (app_data / folder / "file.txt").write_text("data", encoding="utf-8")
    (app_data / "resume_state.json").write_text("{}", encoding="utf-8")

    runner = MagicMock()
    runner.run.return_value = CommandResult(
        command=["cmd"], returncode=0, stdout="", stderr=""
    )

    progress: list[tuple[str, float | None]] = []
    logger = DualLogger(log_file=app_data / "logs" / "uninstall.log")
    result = run_uninstall(
        logger,
        revert_system_features=False,
        runner=runner,
        app_data_dir=app_data,
        on_progress=lambda msg, pct: progress.append((msg, pct)),
    )
    logger.close()

    assert result.success is True
    assert result.reboot_required is False
    unassoc_spy.assert_called_once_with(logger)
    assert not (app_data / "WSA").exists()
    assert not (app_data / "wsa-pacman").exists()
    assert not (app_data / "tools").exists()
    assert not (app_data / "cache").exists()
    assert not (app_data / "staging").exists()
    assert not (app_data / "resume_state.json").exists()
    assert (app_data / "logs" / "uninstall.log").is_file()
    assert progress[-1][1] == 100.0

    cmds = [call.args[0] for call in runner.run.call_args_list]
    assert ["taskkill", "/F", "/IM", "WsaClient.exe"] in cmds
    assert ["taskkill", "/F", "/IM", "WSA-pacman.exe"] in cmds
    assert [
        str(pacman_uninst),
        "/VERYSILENT",
        "/SUPPRESSMSGBOXES",
        "/NORESTART",
    ] in cmds


def test_find_wsa_pacman_uninstaller_via_registry_uninstall_string(
    monkeypatch, tmp_path: Path
) -> None:
    """find_wsa_pacman_uninstaller reads QuietUninstallString/UninstallString via winreg."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "EmptyLocal"))
    reg_exe = tmp_path / "CustomDir" / "unins000.exe"
    reg_exe.parent.mkdir(parents=True)
    reg_exe.write_bytes(b"uninst")

    root_key = MagicMock()
    root_key.__enter__ = MagicMock(return_value=root_key)
    root_key.__exit__ = MagicMock(return_value=False)

    item_key = MagicMock()
    item_key.__enter__ = MagicMock(return_value=item_key)
    item_key.__exit__ = MagicMock(return_value=False)

    def fake_open_key(_hive, subkey):
        if subkey == uninstaller.UNINSTALL_REGISTRY_PATHS[0]:
            return root_key
        if subkey == "WSA-pacman_is1":
            return item_key
        raise OSError("missing")

    def fake_enum_key(_key, idx):
        if idx == 0:
            return "WSA-pacman_is1"
        raise OSError("end")

    def fake_query(_key, name):
        if name == "DisplayName":
            return "WSA PacMan 1.4.0", 1
        if name == "QuietUninstallString":
            return f'"{reg_exe}" /SILENT', 1
        raise OSError("missing")

    fake_winreg = SimpleNamespace(
        HKEY_LOCAL_MACHINE="HKLM",
        HKEY_CURRENT_USER="HKCU",
        OpenKey=fake_open_key,
        EnumKey=fake_enum_key,
        QueryValueEx=fake_query,
    )
    monkeypatch.setattr(uninstaller, "winreg", fake_winreg)

    found = uninstaller.find_wsa_pacman_uninstaller()
    assert found == reg_exe


def test_run_uninstall_with_revert_system_features(
    monkeypatch, tmp_path: Path
) -> None:
    """revert_system_features=True resets AppModelUnlock and disables DISM features."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "NoLocal"))

    fake_key = MagicMock()
    fake_key.__enter__ = MagicMock(return_value=fake_key)
    fake_key.__exit__ = MagicMock(return_value=False)

    set_calls: list[tuple[str, int, int]] = []
    fake_winreg = SimpleNamespace(
        HKEY_LOCAL_MACHINE="HKLM",
        HKEY_CURRENT_USER="HKCU",
        KEY_SET_VALUE=2,
        REG_DWORD=4,
        OpenKey=MagicMock(side_effect=OSError("no uninstall key")),
        CreateKeyEx=MagicMock(return_value=fake_key),
        SetValueEx=lambda _k, name, _res, reg_type, val: set_calls.append(
            (name, reg_type, val)
        ),
    )
    monkeypatch.setattr(uninstaller, "winreg", fake_winreg)

    runner = MagicMock()
    runner.run.return_value = CommandResult(
        command=["dism"], returncode=3010, stdout="", stderr=""
    )

    logger = DualLogger(log_file=tmp_path / "revert.log")
    result = run_uninstall(
        logger,
        revert_system_features=True,
        runner=runner,
        app_data_dir=tmp_path / "TINAE",
    )
    logger.close()

    assert result.success is True
    assert result.reboot_required is True
    fake_winreg.CreateKeyEx.assert_called_once_with(
        "HKLM", APP_MODEL_UNLOCK_KEY, 0, 2
    )
    assert set_calls == [
        ("AllowAllTrustedApps", 4, 0),
        ("AllowDevelopmentWithoutDevLicense", 4, 0),
    ]

    dism_cmds = [
        call.args[0]
        for call in runner.run.call_args_list
        if call.args[0][0] == "dism"
    ]
    assert len(dism_cmds) == 2
    assert "/Disable-Feature" in dism_cmds[0]


def test_run_uninstall_handles_command_failure(tmp_path: Path) -> None:
    """run_uninstall captures exceptions and returns UninstallResult(success=False)."""
    runner = MagicMock()
    runner.run.side_effect = [
        CommandResult(command=["taskkill"], returncode=0, stdout="", stderr=""),
        CommandResult(command=["taskkill"], returncode=0, stdout="", stderr=""),
        CommandExecutionError("Remove-AppxPackage failed"),
    ]

    logger = DualLogger(log_file=tmp_path / "fail.log")
    result = run_uninstall(logger, runner=runner, app_data_dir=tmp_path / "TINAE")
    logger.close()

    assert result.success is False
    assert "Remove-AppxPackage failed" in (result.error or "")


def test_uninstall_kills_all_wsa_processes_and_cleans_desktop_shortcuts(
    monkeypatch, tmp_path: Path
) -> None:
    """Uninstall terminates WsaClient/vmmemWSA/adb/wsa_pacman and removes Desktop .lnk."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "LocalApp"))
    monkeypatch.setattr(uninstaller, "unregister_apk_association", lambda _l: None)

    killed_cmds: list[list[str]] = []
    monkeypatch.setattr(
        uninstaller.subprocess,
        "run",
        lambda cmd, **_kw: killed_cmds.append(list(cmd)),
    )

    desktop = tmp_path / "Desktop"
    desktop.mkdir()
    for lnk in ("Google Play Store.lnk", "F-Droid.lnk", "Aurora Store.lnk"):
        (desktop / lnk).write_bytes(b"lnk")

    runner = MagicMock()
    runner.run.return_value = CommandResult(command=["cmd"], returncode=0, stdout="", stderr="")
    logger = DualLogger(log_file=tmp_path / "uninstall_full.log")
    result = run_uninstall(
        logger,
        runner=runner,
        app_data_dir=tmp_path / "TINAE",
        desktop_dir=desktop,
    )
    logger.close()

    assert result.success is True
    for proc_name in ("WsaClient.exe", "vmmemWSA.exe", "adb.exe", "wsa_pacman.exe", "WSA-pacman.exe"):
        assert ["taskkill", "/F", "/IM", proc_name, "/T"] in killed_cmds
    for lnk in ("Google Play Store.lnk", "F-Droid.lnk", "Aurora Store.lnk"):
        assert not (desktop / lnk).exists()
