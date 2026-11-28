"""Full WSA, WSA PacMan, and TINAE cleanup / revert uninstaller."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from .logger import DualLogger
from .paths import get_app_data_dir
from .resume_manager import clear_resume_state
from .runner import CommandExecutionError, CommandRunner
from .shortcut_manager import remove_created_shortcuts
from .store_manager import unregister_apk_association
from .wsa_installer import APP_MODEL_UNLOCK_KEY, DISM_EXIT_REBOOT_REQUIRED

try:
    import winreg  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - non-Windows platforms
    winreg = None  # type: ignore[assignment]

UninstallProgressCallback = Callable[[str, Optional[float]], None]

UNINSTALL_REGISTRY_PATHS = (
    r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
    r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
)
DISM_FEATURES_TO_REVERT = ("VirtualMachinePlatform", "HypervisorPlatform")


@dataclass(frozen=True)
class UninstallResult:
    """Structured outcome of a TINAE uninstall/revert run."""

    success: bool
    reboot_required: bool = False
    error: Optional[str] = None


def _stop_active_processes(runner: CommandRunner, logger: DualLogger) -> None:
    """Terminate running WSA, VM, ADB, and WSA PacMan processes if active."""
    for image_name in (
        "WsaClient.exe",
        "vmmemWSA.exe",
        "adb.exe",
        "WSA-pacman.exe",
        "wsa_pacman.exe",
    ):
        try:
            subprocess.run(
                ["taskkill", "/F", "/IM", image_name, "/T"],
                check=False,
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError:
            pass
    time.sleep(0.5)

    for image_name in ("WsaClient.exe", "WSA-pacman.exe"):
        logger.info(f"Stopping process {image_name} if running...", source="uninstaller")
        try:
            runner.run(
                ["taskkill", "/F", "/IM", image_name],
                timeout=15.0,
                source="uninstaller",
            )
        except CommandExecutionError:
            pass


def _uninstall_wsa_appx(runner: CommandRunner, logger: DualLogger) -> None:
    """Remove the registered WSA AppX package via PowerShell."""
    logger.info("Removing WSA AppX package...", source="uninstaller")
    runner.run(
        [
            "powershell",
            "-NoProfile",
            "-Command",
            "Get-AppxPackage *WindowsSubsystemForAndroid* | Remove-AppxPackage",
        ],
        timeout=120.0,
        source="uninstaller",
        check=True,
    )


def _extract_uninstaller_exe(raw_cmd: str) -> Optional[Path]:
    """Extract the executable path from a Windows UninstallString value."""
    text = raw_cmd.strip()
    if not text:
        return None
    quoted = re.match(r'^"([^"]+)"', text)
    if quoted:
        candidate = Path(quoted.group(1))
        return candidate if candidate.is_file() else None
    exe_match = re.match(r'^(.+?\.exe)(?:\s|$)', text, re.IGNORECASE)
    if exe_match:
        candidate = Path(exe_match.group(1).strip())
        return candidate if candidate.is_file() else None
    candidate = Path(text.strip('"'))
    return candidate if candidate.is_file() else None


def find_wsa_pacman_uninstaller() -> Optional[Path]:
    """Locate WSA PacMan's uninstaller in Program Files, LocalAppData, or Registry."""
    candidates: list[Path] = [
        Path(r"C:\Program Files\WSA-pacman\unins000.exe"),
        Path(r"C:\Program Files (x86)\WSA-pacman\unins000.exe"),
    ]
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        candidates.insert(
            0, Path(local_app_data) / "Programs" / "WSA-pacman" / "unins000.exe"
        )

    for candidate in candidates:
        if candidate.is_file():
            return candidate

    if winreg is None:
        return None

    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for subkey_path in UNINSTALL_REGISTRY_PATHS:
            try:
                with winreg.OpenKey(hive, subkey_path) as root_key:
                    index = 0
                    while True:
                        try:
                            sub_name = winreg.EnumKey(root_key, index)
                            index += 1
                        except OSError:
                            break
                        try:
                            with winreg.OpenKey(root_key, sub_name) as item_key:
                                display_name, _ = winreg.QueryValueEx(
                                    item_key, "DisplayName"
                                )
                                name_lower = str(display_name).lower()
                                if "wsa pacman" in name_lower or "wsa-pacman" in name_lower:
                                    for value_name in (
                                        "QuietUninstallString",
                                        "UninstallString",
                                    ):
                                        try:
                                            raw_cmd, _ = winreg.QueryValueEx(
                                                item_key, value_name
                                            )
                                            exe = _extract_uninstaller_exe(str(raw_cmd))
                                            if exe is not None:
                                                return exe
                                        except OSError:
                                            continue
                        except OSError:
                            continue
            except OSError:
                continue
    return None


def _uninstall_wsa_pacman(runner: CommandRunner, logger: DualLogger) -> None:
    """Silently uninstall WSA PacMan if detected on the system."""
    uninstaller = find_wsa_pacman_uninstaller()
    if uninstaller is None:
        logger.info("WSA PacMan not detected; skipping.", source="uninstaller")
        return

    logger.info(
        f"Uninstalling WSA PacMan silently via {uninstaller}...",
        source="uninstaller",
    )
    runner.run(
        [
            str(uninstaller),
            "/VERYSILENT",
            "/SUPPRESSMSGBOXES",
            "/NORESTART",
        ],
        timeout=120.0,
        source="uninstaller",
        check=True,
    )


def _cleanup_tinae_artifacts(
    logger: DualLogger,
    app_data_dir: Path,
) -> None:
    """Delete resume_state.json and runtime subdirectories."""
    clear_resume_state(
        state_path=app_data_dir / "resume_state.json",
        logger=logger,
    )

    for folder_name in ("WSA", "wsa-pacman", "tools", "cache", "staging"):
        target = app_data_dir / folder_name
        if target.exists():
            logger.info(f"Removing {target}...", source="uninstaller")
            shutil.rmtree(target, ignore_errors=True)


def _revert_sideloading_registry(logger: DualLogger) -> None:
    """Reset AppModelUnlock sideloading and developer mode DWORDs back to 0."""
    if winreg is None:
        logger.warning(
            "winreg unavailable; skipping AppModelUnlock revert.",
            source="uninstaller",
        )
        return

    logger.info(
        "Reverting AppModelUnlock sideloading registry values to 0...",
        source="uninstaller",
    )
    with winreg.CreateKeyEx(
        winreg.HKEY_LOCAL_MACHINE,
        APP_MODEL_UNLOCK_KEY,
        0,
        winreg.KEY_SET_VALUE,
    ) as key:
        winreg.SetValueEx(key, "AllowAllTrustedApps", 0, winreg.REG_DWORD, 0)
        winreg.SetValueEx(
            key, "AllowDevelopmentWithoutDevLicense", 0, winreg.REG_DWORD, 0
        )


def _disable_dism_features(runner: CommandRunner, logger: DualLogger) -> bool:
    """Disable VirtualMachinePlatform and HypervisorPlatform via DISM."""
    reboot_required = False
    for feature_name in DISM_FEATURES_TO_REVERT:
        logger.info(
            f"Disabling Windows optional feature '{feature_name}' via DISM...",
            source="uninstaller",
        )
        result = runner.run(
            [
                "dism",
                "/Online",
                "/Disable-Feature",
                f"/FeatureName:{feature_name}",
                "/NoRestart",
                "/English",
            ],
            timeout=300.0,
            source="uninstaller",
        )
        if result.returncode == DISM_EXIT_REBOOT_REQUIRED:
            reboot_required = True
        elif result.returncode != 0:
            raise CommandExecutionError(
                f"DISM failed disabling '{feature_name}' (exit {result.returncode}).",
                result=result,
            )
    return reboot_required


def run_uninstall(
    logger: DualLogger,
    *,
    revert_system_features: bool = False,
    runner: Optional[CommandRunner] = None,
    app_data_dir: Optional[Path] = None,
    desktop_dir: Optional[Path] = None,
    on_progress: Optional[UninstallProgressCallback] = None,
) -> UninstallResult:
    """Uninstall WSA, WSA PacMan, and TINAE data, optionally reverting system features."""
    cmd_runner = runner or CommandRunner(logger)
    data_dir = app_data_dir if app_data_dir is not None else get_app_data_dir()
    reboot_required = False

    def emit(msg: str, pct: float) -> None:
        if on_progress is not None:
            on_progress(msg, pct)

    try:
        emit("Stopping active WSA/ADB processes...", 15.0)
        _stop_active_processes(cmd_runner, logger)

        emit("Uninstalling WSA AppX package...", 35.0)
        _uninstall_wsa_appx(cmd_runner, logger)

        emit("Uninstalling WSA PacMan & removing .apk associations...", 55.0)
        _uninstall_wsa_pacman(cmd_runner, logger)
        unregister_apk_association(logger)

        emit("Cleaning up TINAE files and shortcuts...", 75.0)
        remove_created_shortcuts(
            logger, app_data_dir=data_dir, desktop_dir=desktop_dir
        )
        if desktop_dir is not None and desktop_dir.is_dir():
            for lnk_name in ("Google Play Store.lnk", "F-Droid.lnk", "Aurora Store.lnk"):
                (desktop_dir / lnk_name).unlink(missing_ok=True)
        _cleanup_tinae_artifacts(logger, data_dir)

        if revert_system_features:
            emit("Reverting sideloading registry & DISM features...", 90.0)
            _revert_sideloading_registry(logger)
            dism_reboot = _disable_dism_features(cmd_runner, logger)
            reboot_required = dism_reboot or True

        emit("Uninstallation completed.", 100.0)
        logger.info("Uninstallation completed successfully.", source="uninstaller")
        return UninstallResult(success=True, reboot_required=reboot_required)

    except Exception as exc:
        logger.error(f"Uninstallation failed: {exc}", source="uninstaller")
        return UninstallResult(
            success=False,
            reboot_required=reboot_required,
            error=str(exc),
        )
