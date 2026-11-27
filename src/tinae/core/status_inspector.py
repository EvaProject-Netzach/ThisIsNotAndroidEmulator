"""Real system inspection for TINAE installation status reporting."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Optional

from .logger import DualLogger
from .paths import get_app_data_dir
from .runner import CommandRunner
from .store_manager import APK_PROGID
from .system_check import check_dism_features
from .wsa_installer import APP_MODEL_UNLOCK_KEY, is_wsa_installed

try:
    import winreg  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - non-Windows platforms
    winreg = None  # type: ignore[assignment]

REBOOT_PENDING_KEYS = (
    r"SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending",
    r"SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired",
)


class InstallationState(str, Enum):
    """Exact installation states rendered in the TINAE bottom status banner."""

    CALCULATING = "calculating"
    VERIFYING = "verifying"
    NOT_INSTALLED = "not_installed"
    PARTIALLY_INSTALLED = "partially_installed"
    INSTALLED_OK = "installed_ok"


@dataclass(frozen=True)
class StatusCheckItem:
    """Single verification item in an installation status report."""

    name: str
    ok: bool
    detail: str


@dataclass(frozen=True)
class InstallationStatusReport:
    """Comprehensive real-system status report independent of UI state."""

    state: InstallationState
    checks: list[StatusCheckItem] = field(default_factory=list)
    missing_summary: list[str] = field(default_factory=list)
    dism_ready: bool = False
    reboot_pending: bool = False
    wsa_installed: bool = False


def is_reboot_pending() -> bool:
    """Return True if Windows registry indicates a pending system reboot."""
    if winreg is None:
        return False
    for subkey in REBOOT_PENDING_KEYS:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, subkey):
                return True
        except OSError:
            continue
    return False


def is_sideloading_enabled() -> bool:
    """Return True if AppModelUnlock sideloading DWORDs are both set to 1."""
    if winreg is None:
        return False
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, APP_MODEL_UNLOCK_KEY) as key:
            trusted, _ = winreg.QueryValueEx(key, "AllowAllTrustedApps")
            dev, _ = winreg.QueryValueEx(key, "AllowDevelopmentWithoutDevLicense")
            return int(trusted) == 1 and int(dev) == 1
    except (OSError, ValueError, TypeError):
        return False


def is_apk_association_registered() -> bool:
    """Return True if ``.apk`` and ``.xapk`` point to ``TINAE.apk`` in HKCU."""
    if winreg is None:
        return False
    try:
        for ext in (".apk", ".xapk"):
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, rf"Software\Classes\{ext}"
            ) as ext_key:
                val, _ = winreg.QueryValueEx(ext_key, "")
                if str(val) != APK_PROGID:
                    return False
        return True
    except OSError:
        return False


def inspect_installation_status(
    logger: DualLogger,
    *,
    runner: Optional[CommandRunner] = None,
    app_data_dir: Optional[Path] = None,
) -> InstallationStatusReport:
    """Inspect DISM, reboot pending, sideloading, WSA AppX, and .apk association."""
    cmd_runner = runner or CommandRunner(logger)
    data_dir = app_data_dir if app_data_dir is not None else get_app_data_dir()

    checks: list[StatusCheckItem] = []
    missing: list[str] = []

    dism_features = check_dism_features(cmd_runner)
    dism_ready = bool(dism_features) and all(f.enabled is True for f in dism_features)
    checks.append(
        StatusCheckItem(
            name="DISM Virtualization",
            ok=dism_ready,
            detail=", ".join(
                f"{f.name}={'ON' if f.enabled else 'OFF'}" for f in dism_features
            ),
        )
    )
    if not dism_ready:
        missing.append("DISM features disabled")

    reboot_pending = is_reboot_pending()
    checks.append(
        StatusCheckItem(
            name="System Reboot",
            ok=not reboot_pending,
            detail="Reboot pending" if reboot_pending else "Clean",
        )
    )
    if reboot_pending:
        missing.append("Reboot required")

    sideloading_ok = is_sideloading_enabled()
    checks.append(
        StatusCheckItem(
            name="AppModelUnlock Sideloading",
            ok=sideloading_ok,
            detail="Enabled" if sideloading_ok else "Disabled",
        )
    )
    if not sideloading_ok:
        missing.append("Sideloading disabled")

    wsa_manifest_exists = (data_dir / "WSA" / "AppxManifest.xml").is_file()
    wsa_registered = is_wsa_installed(cmd_runner, logger)
    wsa_ok = wsa_registered and wsa_manifest_exists
    checks.append(
        StatusCheckItem(
            name="WSA Package & Files",
            ok=wsa_ok,
            detail="Registered" if wsa_ok else "Not registered",
        )
    )
    if not wsa_ok:
        missing.append("WSA not registered")

    apk_assoc_ok = is_apk_association_registered()
    checks.append(
        StatusCheckItem(
            name=".apk / .xapk Association",
            ok=apk_assoc_ok,
            detail="Registered (TINAE.apk)" if apk_assoc_ok else "Missing",
        )
    )
    if not apk_assoc_ok:
        missing.append(".apk association missing")

    if wsa_ok and dism_ready and not reboot_pending and sideloading_ok and apk_assoc_ok:
        state = InstallationState.INSTALLED_OK
    elif (
        not wsa_registered
        and not wsa_manifest_exists
        and not dism_ready
        and not reboot_pending
        and not apk_assoc_ok
    ):
        state = InstallationState.NOT_INSTALLED
    else:
        state = InstallationState.PARTIALLY_INSTALLED

    logger.info(
        f"Installation status: {state.value} (missing={missing or 'none'})",
        source="status_inspector",
    )
    return InstallationStatusReport(
        state=state,
        checks=checks,
        missing_summary=missing,
        dism_ready=dism_ready,
        reboot_pending=reboot_pending,
        wsa_installed=wsa_registered,
    )
