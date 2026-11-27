"""Windows prerequisite enablement, persistent WSA staging, and Appx registration."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Optional

from .logger import DualLogger
from .models import DismFeatureStatus
from .paths import get_app_data_dir
from .runner import CommandExecutionError, CommandRunner

try:
    import winreg  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - non-Windows platforms
    winreg = None  # type: ignore[assignment]

DISM_EXIT_REBOOT_REQUIRED = 3010
DEFAULT_FEATURES = ("VirtualMachinePlatform", "HypervisorPlatform")
APP_MODEL_UNLOCK_KEY = r"SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock"


class WsaInstallError(RuntimeError):
    """Raised when DISM feature enablement, staging, or WSA registration fails."""


def get_wsa_install_dir(base_dir: Optional[Path] = None) -> Path:
    """Return the persistent directory where WSA files live after registration."""
    root = base_dir if base_dir is not None else get_app_data_dir()
    wsa_dir = root / "WSA"
    wsa_dir.mkdir(parents=True, exist_ok=True)
    return wsa_dir


def ensure_dism_features(
    features: list[DismFeatureStatus],
    runner: CommandRunner,
    logger: DualLogger,
) -> bool:
    """Enable missing DISM optional features required for WSA.

    Args:
        features: Detected feature statuses from ``system_check``.
        runner: CommandRunner instance for live command logging.
        logger: DualLogger instance.

    Returns:
        ``True`` if Windows requires a reboot to complete feature activation,
        ``False`` otherwise.

    Raises:
        WsaInstallError: If DISM fails with an unexpected error code.
    """
    missing = [f.name for f in features if f.enabled is False]
    if not features:
        missing = list(DEFAULT_FEATURES)

    if not missing:
        logger.info("All required DISM features are already enabled.", source="wsa_installer")
        return False

    reboot_required = False
    for feature_name in missing:
        logger.info(
            f"Enabling Windows optional feature '{feature_name}' via DISM...",
            source="wsa_installer",
        )
        try:
            result = runner.run(
                [
                    "dism",
                    "/Online",
                    "/Enable-Feature",
                    f"/FeatureName:{feature_name}",
                    "/All",
                    "/NoRestart",
                    "/English",
                ],
                timeout=300.0,
                source="wsa_installer",
            )
        except CommandExecutionError as exc:
            raise WsaInstallError(
                f"Failed to execute DISM for '{feature_name}': {exc}"
            ) from exc

        if result.returncode == DISM_EXIT_REBOOT_REQUIRED:
            reboot_required = True
            logger.warning(
                f"DISM enabled '{feature_name}' (exit 3010: reboot required).",
                source="wsa_installer",
            )
        elif result.returncode == 0:
            if "restart windows" in result.stdout.lower():
                reboot_required = True
                logger.warning(
                    f"DISM enabled '{feature_name}' and requested a Windows restart.",
                    source="wsa_installer",
                )
            else:
                logger.info(
                    f"DISM enabled '{feature_name}' without requiring a reboot.",
                    source="wsa_installer",
                )
        else:
            raise WsaInstallError(
                f"DISM failed enabling '{feature_name}' with exit code {result.returncode}."
            )

    if reboot_required:
        logger.warning(
            "A system reboot is required before WSA can be registered. "
            "Please restart Windows and run TINAE again.",
            source="wsa_installer",
        )

    return reboot_required


def find_wsa_manifest_dir(extracted_dir: Path) -> Path:
    """Locate the directory containing ``AppxManifest.xml`` inside ``extracted_dir``."""
    direct = extracted_dir / "AppxManifest.xml"
    if direct.is_file():
        return extracted_dir

    matches = sorted(extracted_dir.rglob("AppxManifest.xml"))
    if not matches:
        raise WsaInstallError(
            f"Could not find AppxManifest.xml inside extracted directory: {extracted_dir}"
        )
    return matches[0].parent


def stage_wsa_files(
    extracted_dir: Path,
    logger: DualLogger,
    *,
    install_dir: Optional[Path] = None,
) -> Path:
    """Copy extracted WSA files to a persistent directory that is never deleted.

    WSA runs directly from the registered folder, so files must reside in a
    persistent location such as ``%LOCALAPPDATA%\\TINAE\\WSA``.
    """
    source_dir = find_wsa_manifest_dir(extracted_dir)
    target_dir = install_dir if install_dir is not None else get_wsa_install_dir()

    if source_dir.resolve() == target_dir.resolve():
        logger.info(
            f"WSA files already staged in persistent directory: {target_dir}",
            source="wsa_installer",
        )
        return target_dir

    logger.info(
        f"Copying WSA files to persistent directory {target_dir}...",
        source="wsa_installer",
    )

    if target_dir.exists():
        shutil.rmtree(target_dir)
    shutil.copytree(source_dir, target_dir)

    manifest = target_dir / "AppxManifest.xml"
    if not manifest.is_file():
        raise WsaInstallError(
            f"Staging incomplete: AppxManifest.xml missing at {manifest}"
        )

    logger.info("WSA files staged persistently.", source="wsa_installer")
    return target_dir


def ensure_sideloading_enabled(logger: DualLogger) -> None:
    """Enable AppX sideloading and developer unlock in the Windows registry.

    Sets ``AllowAllTrustedApps = 1`` and ``AllowDevelopmentWithoutDevLicense = 1``
    under ``HKLM\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\AppModelUnlock``
    to prevent ``0x80073CFF`` errors on LTSC/Enterprise editions.
    """
    if winreg is None:
        logger.warning(
            "winreg unavailable; skipping AppModelUnlock registry configuration.",
            source="wsa_installer",
        )
        return

    logger.info(
        "Ensuring AppX sideloading and developer mode are enabled in registry...",
        source="wsa_installer",
    )
    try:
        with winreg.CreateKeyEx(
            winreg.HKEY_LOCAL_MACHINE,
            APP_MODEL_UNLOCK_KEY,
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            winreg.SetValueEx(key, "AllowAllTrustedApps", 0, winreg.REG_DWORD, 1)
            winreg.SetValueEx(
                key, "AllowDevelopmentWithoutDevLicense", 0, winreg.REG_DWORD, 1
            )
    except OSError as exc:
        raise WsaInstallError(
            f"Failed to enable AppModelUnlock sideloading keys in registry: {exc}"
        ) from exc

    logger.info(
        "Enabled AllowAllTrustedApps=1 and AllowDevelopmentWithoutDevLicense=1.",
        source="wsa_installer",
    )


def register_wsa_package(
    wsa_dir: Path,
    runner: CommandRunner,
    logger: DualLogger,
) -> None:
    """Register the staged WSA package via PowerShell ``Add-AppxPackage``."""
    manifest_path = wsa_dir / "AppxManifest.xml"
    if not manifest_path.is_file():
        raise WsaInstallError(f"AppxManifest.xml not found at {manifest_path}")

    ensure_sideloading_enabled(logger)

    logger.info(
        f"Registering WSA package from {manifest_path}...",
        source="wsa_installer",
    )
    escaped_manifest = str(manifest_path).replace("'", "''")
    ps_command = (
        f"Add-AppxPackage -Register '{escaped_manifest}' -ForceApplicationShutdown"
    )

    try:
        runner.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                ps_command,
            ],
            cwd=wsa_dir,
            timeout=300.0,
            source="wsa_installer",
            check=True,
        )
    except CommandExecutionError as exc:
        raise WsaInstallError(f"Failed to register WSA package: {exc}") from exc

    logger.info("WSA package registered successfully.", source="wsa_installer")
