"""Unit tests for core.status_inspector real system status evaluation."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from tinae.core import status_inspector
from tinae.core.logger import DualLogger
from tinae.core.models import DismFeatureStatus
from tinae.core.status_inspector import InstallationState, inspect_installation_status


def test_inspect_installation_status_not_installed(
    monkeypatch, tmp_path: Path
) -> None:
    """Returns NOT_INSTALLED when DISM, WSA, and associations are all absent."""
    monkeypatch.setattr(
        status_inspector,
        "check_dism_features",
        lambda _r: [
            DismFeatureStatus("VirtualMachinePlatform", enabled=False),
            DismFeatureStatus("HypervisorPlatform", enabled=False),
        ],
    )
    monkeypatch.setattr(status_inspector, "is_reboot_pending", lambda: False)
    monkeypatch.setattr(status_inspector, "is_sideloading_enabled", lambda: False)
    monkeypatch.setattr(status_inspector, "is_wsa_installed", lambda _r, _l: False)
    monkeypatch.setattr(status_inspector, "is_apk_association_registered", lambda: False)

    logger = DualLogger(log_file=tmp_path / "status_none.log")
    report = inspect_installation_status(
        logger, runner=MagicMock(), app_data_dir=tmp_path / "TINAE"
    )
    logger.close()

    assert report.state == InstallationState.NOT_INSTALLED
    assert report.wsa_installed is False


def test_inspect_installation_status_not_installed_even_if_dism_enabled(
    monkeypatch, tmp_path: Path
) -> None:
    """Returns NOT_INSTALLED after uninstall even if DISM/Sideloading remain ON."""
    monkeypatch.setattr(
        status_inspector,
        "check_dism_features",
        lambda _r: [
            DismFeatureStatus("VirtualMachinePlatform", enabled=True),
            DismFeatureStatus("HypervisorPlatform", enabled=True),
        ],
    )
    monkeypatch.setattr(status_inspector, "is_reboot_pending", lambda: False)
    monkeypatch.setattr(status_inspector, "is_sideloading_enabled", lambda: True)
    monkeypatch.setattr(status_inspector, "is_wsa_installed", lambda _r, _l: False)
    monkeypatch.setattr(status_inspector, "is_apk_association_registered", lambda: False)

    logger = DualLogger(log_file=tmp_path / "status_after_uninstall.log")
    report = inspect_installation_status(
        logger, runner=MagicMock(), app_data_dir=tmp_path / "TINAE"
    )
    logger.close()

    assert report.state == InstallationState.NOT_INSTALLED
    assert report.wsa_installed is False


def test_inspect_installation_status_partially_installed_on_reboot_pending(
    monkeypatch, tmp_path: Path
) -> None:
    """Returns PARTIALLY_INSTALLED with missing_summary when reboot is pending."""
    monkeypatch.setattr(
        status_inspector,
        "check_dism_features",
        lambda _r: [
            DismFeatureStatus("VirtualMachinePlatform", enabled=True),
            DismFeatureStatus("HypervisorPlatform", enabled=True),
        ],
    )
    monkeypatch.setattr(status_inspector, "is_reboot_pending", lambda: True)
    monkeypatch.setattr(status_inspector, "is_sideloading_enabled", lambda: False)
    monkeypatch.setattr(status_inspector, "is_wsa_installed", lambda _r, _l: False)
    monkeypatch.setattr(status_inspector, "is_apk_association_registered", lambda: False)

    logger = DualLogger(log_file=tmp_path / "status_partial.log")
    report = inspect_installation_status(
        logger, runner=MagicMock(), app_data_dir=tmp_path / "TINAE"
    )
    logger.close()

    assert report.state == InstallationState.PARTIALLY_INSTALLED
    assert report.reboot_pending is True
    assert "Reboot required" in report.missing_summary


def test_inspect_installation_status_installed_ok(
    monkeypatch, tmp_path: Path
) -> None:
    """Returns INSTALLED_OK when all DISM, sideloading, WSA, and .apk checks pass."""
    app_data = tmp_path / "TINAE"
    wsa_dir = app_data / "WSA"
    wsa_dir.mkdir(parents=True)
    (wsa_dir / "AppxManifest.xml").write_text("<Package/>", encoding="utf-8")

    monkeypatch.setattr(
        status_inspector,
        "check_dism_features",
        lambda _r: [
            DismFeatureStatus("VirtualMachinePlatform", enabled=True),
            DismFeatureStatus("HypervisorPlatform", enabled=True),
        ],
    )
    monkeypatch.setattr(status_inspector, "is_reboot_pending", lambda: False)
    monkeypatch.setattr(status_inspector, "is_sideloading_enabled", lambda: True)
    monkeypatch.setattr(status_inspector, "is_wsa_installed", lambda _r, _l: True)
    monkeypatch.setattr(status_inspector, "is_apk_association_registered", lambda: True)
    monkeypatch.setattr(status_inspector, "is_wsa_adb_port_open", lambda: True)

    start_menu = tmp_path / "StartMenu" / "Programs"
    start_menu.mkdir(parents=True)

    logger = DualLogger(log_file=tmp_path / "status_ok.log")
    # Missing Play Store.lnk while GApps is enabled -> PARTIALLY_INSTALLED
    partial_report = inspect_installation_status(
        logger,
        runner=MagicMock(),
        app_data_dir=app_data,
        include_gapps=True,
        start_menu_dir=start_menu,
    )
    assert partial_report.state == InstallationState.PARTIALLY_INSTALLED

    # Once Play Store.lnk appears -> INSTALLED_OK
    (start_menu / "Play\u00a0Store.lnk").write_bytes(b"lnk")
    report = inspect_installation_status(
        logger,
        runner=MagicMock(),
        app_data_dir=app_data,
        include_gapps=True,
        start_menu_dir=start_menu,
    )
    logger.close()

    assert report.state == InstallationState.INSTALLED_OK
    assert report.missing_summary == []
    assert report.wsa_installed is True
