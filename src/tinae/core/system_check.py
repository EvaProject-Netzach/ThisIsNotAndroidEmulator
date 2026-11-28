"""Windows environment inspection for TINAE pre-flight checks."""

from __future__ import annotations

import ctypes
import os
import platform
import re
import shutil
from pathlib import Path
from typing import Optional

from .logger import DualLogger
from .models import (
    Architecture,
    DismFeatureStatus,
    SystemInfo,
    TargetPlatform,
    WindowsFamily,
)
from .paths import get_app_data_dir
from .runner import CommandExecutionError, CommandRunner

try:
    import winreg  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - non-Windows platforms
    winreg = None  # type: ignore[assignment]

WINDOWS_NT_CURRENT_VERSION_KEY = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
WIN11_MIN_BUILD = 22000
WIN10_MIN_BUILD = 10240
REQUIRED_DISM_FEATURES = ("VirtualMachinePlatform", "HypervisorPlatform")

_DISM_STATE_RE = re.compile(r"^\s*State\s*:\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE)


class _MemoryStatusEx(ctypes.Structure):
    """Win32 MEMORYSTATUSEX structure for GlobalMemoryStatusEx."""

    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


def classify_windows_family(build_number: int) -> WindowsFamily:
    """Classify Windows 10 vs Windows 11 solely from CurrentBuildNumber."""
    if build_number >= WIN11_MIN_BUILD:
        return WindowsFamily.WIN11
    if build_number >= WIN10_MIN_BUILD:
        return WindowsFamily.WIN10
    return WindowsFamily.UNSUPPORTED


def read_windows_version_registry() -> tuple[int, Optional[int], str]:
    """Read CurrentBuildNumber, UBR, and EditionID from the Windows registry.

    Returns:
        Tuple of ``(build_number, ubr, edition_id)``.
    """
    if winreg is None:
        return 0, None, "Unknown"

    try:
        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            WINDOWS_NT_CURRENT_VERSION_KEY,
        ) as key:
            raw_build, _ = winreg.QueryValueEx(key, "CurrentBuildNumber")
            build_number = int(str(raw_build).strip())

            ubr: Optional[int] = None
            try:
                raw_ubr, _ = winreg.QueryValueEx(key, "UBR")
                ubr = int(raw_ubr)
            except (FileNotFoundError, OSError, ValueError):
                ubr = None

            edition_id = "Unknown"
            try:
                raw_edition, _ = winreg.QueryValueEx(key, "EditionID")
                edition_id = str(raw_edition).strip() or "Unknown"
            except (FileNotFoundError, OSError):
                edition_id = "Unknown"

            return build_number, ubr, edition_id
    except (OSError, ValueError):
        return 0, None, "Unknown"


def _normalize_arch_string(raw: str) -> Architecture:
    """Map raw CPU architecture strings to Architecture enum values."""
    normalized = raw.strip().upper()
    if normalized in {"AMD64", "X86_64", "X64"}:
        return Architecture.X64
    if normalized in {"ARM64", "AARCH64"}:
        return Architecture.ARM64
    return Architecture.UNSUPPORTED


def detect_architecture() -> Architecture:
    """Detect the real host CPU architecture (x64 or ARM64).

    Checks WOW64/native environment variables first so emulated x64 processes
    running on Windows ARM64 are still identified as ARM64 when possible.
    """
    for env_var in ("PROCESSOR_ARCHITEW6432", "PROCESSOR_ARCHITECTURE"):
        val = os.environ.get(env_var, "")
        if val:
            arch = _normalize_arch_string(val)
            if arch != Architecture.UNSUPPORTED:
                return arch

    return _normalize_arch_string(platform.machine())


def detect_total_ram_gb() -> Optional[float]:
    """Return total physical RAM in GiB rounded to 2 decimal places."""
    if os.name != "nt":
        return None
    try:
        status = _MemoryStatusEx()
        status.dwLength = ctypes.sizeof(_MemoryStatusEx)
        if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return None
        gib = status.ullTotalPhys / (1024**3)
        return round(gib, 2)
    except (AttributeError, OSError):
        return None


def detect_free_disk_gb(target_path: Optional[Path] = None) -> Optional[float]:
    """Return free disk space in GiB for the target path's volume."""
    path = target_path or get_app_data_dir()
    try:
        usage = shutil.disk_usage(path)
        return round(usage.free / (1024**3), 2)
    except OSError:
        return None


def read_motherboard_info(
    runner: Optional[CommandRunner] = None,
) -> tuple[Optional[str], Optional[str]]:
    """Query Win32_BaseBoard manufacturer and product name via PowerShell CIM."""
    if os.name != "nt" or runner is None:
        return None, None
    ps_script = (
        "$b = Get-CimInstance -ClassName Win32_BaseBoard -ErrorAction SilentlyContinue | "
        "Select-Object -First 1; "
        "if ($b) { Write-Output ($b.Manufacturer + '|' + $b.Product) }"
    )
    try:
        result = runner.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            timeout=10.0,
            source="system_check",
        )
    except CommandExecutionError:
        return None, None

    if not result.succeeded:
        return None, None

    line = (result.stdout or "").strip().splitlines()[0] if (result.stdout or "").strip() else ""
    if "|" not in line:
        return None, None
    mfg, prod = (part.strip() or None for part in line.split("|", 1))
    return mfg, prod


def detect_cpu_virtualization(runner: CommandRunner) -> Optional[bool]:
    """Detect whether hardware virtualization is enabled in CPU/firmware."""
    ps_script = (
        "$cs = Get-CimInstance -ClassName Win32_ComputerSystem -ErrorAction SilentlyContinue; "
        "if ($cs -and $cs.HypervisorPresent -eq $true) { 'TRUE'; exit 0 }; "
        "$cpu = Get-CimInstance -ClassName Win32_Processor -ErrorAction SilentlyContinue | "
        "Select-Object -First 1; "
        "if ($null -eq $cpu) { 'UNKNOWN' } "
        "elseif ($cpu.VirtualizationFirmwareEnabled -eq $true) { 'TRUE' } "
        "elseif ($cpu.VirtualizationFirmwareEnabled -eq $false) { 'FALSE' } "
        "else { 'UNKNOWN' }"
    )
    try:
        result = runner.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            timeout=15.0,
            source="system_check",
        )
    except CommandExecutionError:
        return None

    if not result.succeeded:
        return None

    output = result.stdout.strip().upper()
    if "TRUE" in output:
        return True
    if "FALSE" in output:
        return False
    return None


def parse_dism_feature_state(output: str) -> Optional[bool]:
    """Parse ``dism /Get-FeatureInfo /English`` output for feature state."""
    match = _DISM_STATE_RE.search(output)
    if not match:
        return None
    state = match.group(1).strip().lower()
    if state in {"enabled", "enable pending"}:
        return True
    if state in {"disabled", "disable pending"}:
        return False
    return None


def check_dism_features(
    runner: CommandRunner,
    features: tuple[str, ...] = REQUIRED_DISM_FEATURES,
) -> list[DismFeatureStatus]:
    """Query the state of required Windows optional features via DISM."""
    statuses: list[DismFeatureStatus] = []
    for feature_name in features:
        try:
            result = runner.run(
                [
                    "dism",
                    "/Online",
                    "/Get-FeatureInfo",
                    f"/FeatureName:{feature_name}",
                    "/English",
                ],
                timeout=30.0,
                source="system_check",
            )
            enabled = (
                parse_dism_feature_state(result.stdout) if result.succeeded else None
            )
        except CommandExecutionError:
            enabled = None

        statuses.append(DismFeatureStatus(name=feature_name, enabled=enabled))
    return statuses


def resolve_target_platform(
    os_family: WindowsFamily,
    arch: Architecture,
) -> Optional[TargetPlatform]:
    """Resolve OS family and CPU architecture into a TargetPlatform enum."""
    mapping = {
        (WindowsFamily.WIN11, Architecture.X64): TargetPlatform.WIN11_X64,
        (WindowsFamily.WIN11, Architecture.ARM64): TargetPlatform.WIN11_ARM64,
        (WindowsFamily.WIN10, Architecture.X64): TargetPlatform.WIN10_X64,
        (WindowsFamily.WIN10, Architecture.ARM64): TargetPlatform.WIN10_ARM64,
    }
    return mapping.get((os_family, arch))


def inspect_system(
    logger: DualLogger,
    *,
    runner: Optional[CommandRunner] = None,
    disk_path: Optional[Path] = None,
) -> SystemInfo:
    """Run all Windows environment checks and return a structured SystemInfo."""
    cmd_runner = runner or CommandRunner(logger)
    logger.info("Starting Windows environment inspection...", source="system_check")

    build_number, ubr, edition_id = read_windows_version_registry()
    os_family = classify_windows_family(build_number)
    arch = detect_architecture()
    total_ram_gb = detect_total_ram_gb()
    free_disk_gb = detect_free_disk_gb(disk_path)
    virtualization_enabled = detect_cpu_virtualization(cmd_runner)
    board_manufacturer, board_product = read_motherboard_info(cmd_runner)
    dism_features = check_dism_features(cmd_runner)
    detected_target = resolve_target_platform(os_family, arch)

    info = SystemInfo(
        os_family=os_family,
        build_number=build_number,
        ubr=ubr,
        edition_id=edition_id,
        arch=arch,
        virtualization_enabled=virtualization_enabled,
        dism_features=dism_features,
        detected_target=detected_target,
        total_ram_gb=total_ram_gb,
        free_disk_gb=free_disk_gb,
        os_supported=build_number >= WIN11_MIN_BUILD,
        board_manufacturer=board_manufacturer,
        board_product=board_product,
    )

    logger.info(
        (
            f"Detected OS={os_family.value} (build={build_number}, ubr={ubr}, "
            f"edition={edition_id}), arch={arch.value}, RAM={total_ram_gb} GiB, "
            f"free_disk={free_disk_gb} GiB, virt={virtualization_enabled}, "
            f"target={detected_target.value if detected_target else 'None'}"
        ),
        source="system_check",
    )
    return info
