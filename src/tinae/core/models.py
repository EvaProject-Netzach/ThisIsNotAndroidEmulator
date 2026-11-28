"""Domain models and enums for TINAE core logic."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Optional


class WindowsFamily(str, Enum):
    """Supported Windows operating system families."""

    WIN10 = "Windows 10"
    WIN11 = "Windows 11"
    UNSUPPORTED = "Unsupported"


class Architecture(str, Enum):
    """Supported CPU architectures for WSABuilds."""

    X64 = "x64"
    ARM64 = "ARM64"
    UNSUPPORTED = "Unsupported"


class TargetPlatform(str, Enum):
    """Selectable target OS + architecture combinations."""

    WIN11_X64 = "win11_x64"
    WIN11_ARM64 = "win11_arm64"
    WIN10_X64 = "win10_x64"
    WIN10_ARM64 = "win10_arm64"

    @property
    def os_family(self) -> WindowsFamily:
        """Return the WindowsFamily associated with this target."""
        if self in (TargetPlatform.WIN11_X64, TargetPlatform.WIN11_ARM64):
            return WindowsFamily.WIN11
        return WindowsFamily.WIN10

    @property
    def arch(self) -> Architecture:
        """Return the Architecture associated with this target."""
        if self in (TargetPlatform.WIN11_ARM64, TargetPlatform.WIN10_ARM64):
            return Architecture.ARM64
        return Architecture.X64

    @property
    def display_name(self) -> str:
        """Return a human-readable label for this target."""
        return f"{self.os_family.value} ({self.arch.value})"


class LogLevel(str, Enum):
    """Severity levels for TINAE's dual logging system."""

    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    COMMAND = "COMMAND"
    OUTPUT = "OUTPUT"


@dataclass(frozen=True)
class LogRecord:
    """Single log entry emitted by DualLogger."""

    timestamp: datetime
    level: LogLevel
    message: str
    source: str = "core"

    def format_line(self) -> str:
        """Format the record as a single human-readable log line."""
        ts = self.timestamp.strftime("%Y-%m-%d %H:%M:%S")
        return f"[{ts}] [{self.level.value}] [{self.source}] {self.message}"


@dataclass(frozen=True)
class DismFeatureStatus:
    """Represents the state of a Windows optional feature."""

    name: str
    enabled: Optional[bool]


@dataclass(frozen=True)
class SystemInfo:
    """Result of automatic Windows environment detection."""

    os_family: WindowsFamily
    build_number: int
    ubr: Optional[int]
    edition_id: str
    arch: Architecture
    virtualization_enabled: Optional[bool]
    dism_features: list[DismFeatureStatus] = field(default_factory=list)
    detected_target: Optional[TargetPlatform] = None
    total_ram_gb: Optional[float] = None
    free_disk_gb: Optional[float] = None
    os_supported: bool = True
    board_manufacturer: Optional[str] = None
    board_product: Optional[str] = None


@dataclass(frozen=True)
class ReleaseAsset:
    """Metadata for a downloadable WSABuilds LTS release asset."""

    tag_name: str
    asset_name: str
    download_url: str
    size_bytes: int
    is_gapps: bool


@dataclass
class InstallConfig:
    """User-confirmed configuration for an installation run."""

    target: TargetPlatform
    include_gapps: bool = True
    enable_developer_mode: bool = True
    associate_apk_files: bool = True
    add_shortcuts_desktop: bool = True
    add_shortcuts_taskbar: bool = True
    install_fdroid: bool = False
    install_aurora: bool = False
    custom_apk_paths: list[Path] = field(default_factory=list)
    work_dir: Optional[Path] = None

    @property
    def has_post_install_apks(self) -> bool:
        """Return True if any post-install APK/store option is enabled."""
        return (
            self.install_fdroid
            or self.install_aurora
            or len(self.custom_apk_paths) > 0
        )
