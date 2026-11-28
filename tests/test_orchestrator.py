"""Unit tests for core.orchestrator end-to-end pipeline coordination."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from tinae.core import orchestrator as orch_mod
from tinae.core.logger import DualLogger
from tinae.core.models import (
    Architecture,
    DismFeatureStatus,
    InstallConfig,
    ReleaseAsset,
    SystemInfo,
    TargetPlatform,
    WindowsFamily,
)
from tinae.core.orchestrator import (
    InstallOrchestrator,
    InstallProgress,
    InstallStage,
    OrchestratorResult,
)


def _healthy_system_info() -> SystemInfo:
    return SystemInfo(
        os_family=WindowsFamily.WIN11,
        build_number=22631,
        ubr=3880,
        edition_id="Professional",
        arch=Architecture.X64,
        virtualization_enabled=True,
        dism_features=[
            DismFeatureStatus("VirtualMachinePlatform", enabled=True),
            DismFeatureStatus("HypervisorPlatform", enabled=True),
        ],
        detected_target=TargetPlatform.WIN11_X64,
    )


def test_orchestrator_stops_when_dism_requires_reboot(
    monkeypatch, tmp_path: Path
) -> None:
    """Pipeline stops at REBOOT_REQUIRED without downloading WSA."""
    monkeypatch.setattr(
        orch_mod, "inspect_system", lambda *_a, **_kw: _healthy_system_info()
    )
    monkeypatch.setattr(orch_mod, "ensure_dism_features", lambda *_a, **_kw: True)
    fetch_spy = MagicMock()
    monkeypatch.setattr(orch_mod, "fetch_latest_lts_asset", fetch_spy)

    logger = DualLogger(log_file=tmp_path / "orch_reboot.log")
    orchestrator = InstallOrchestrator(logger)
    result = orchestrator.run(
        InstallConfig(target=TargetPlatform.WIN11_X64, work_dir=tmp_path)
    )
    logger.close()

    assert result.success is False
    assert result.reboot_required is True
    assert result.stage == InstallStage.REBOOT_REQUIRED
    fetch_spy.assert_not_called()


def test_orchestrator_runs_full_pipeline_in_worker_thread(
    monkeypatch, tmp_path: Path
) -> None:
    """Orchestrator executes all stages in a background thread and skips ADB if unused."""
    monkeypatch.setattr(
        orch_mod, "inspect_system", lambda *_a, **_kw: _healthy_system_info()
    )
    monkeypatch.setattr(orch_mod, "ensure_dism_features", lambda *_a, **_kw: False)
    monkeypatch.setattr(
        orch_mod,
        "fetch_latest_lts_asset",
        lambda *_a, **_kw: ReleaseAsset(
            tag_name="Windows_11_2407_LTS_2",
            asset_name="wsa.7z",
            download_url="https://example.invalid/wsa.7z",
            size_bytes=10,
            is_gapps=True,
        ),
    )
    monkeypatch.setattr(
        orch_mod,
        "download_file",
        lambda _url, dest, *_a, **_kw: dest,
    )
    monkeypatch.setattr(
        orch_mod,
        "extract_archive",
        lambda _arc, dest, *_a, **_kw: dest,
    )
    staged_path = tmp_path / "WSA"
    monkeypatch.setattr(
        orch_mod,
        "stage_wsa_files",
        lambda *_a, **_kw: staged_path,
    )
    register_spy = MagicMock()
    monkeypatch.setattr(orch_mod, "register_wsa_package", register_spy)
    assoc_spy = MagicMock()
    monkeypatch.setattr(orch_mod, "install_wsa_pacman_portable", assoc_spy)
    shortcut_spy = MagicMock(return_value=[])
    monkeypatch.setattr(orch_mod, "create_app_shortcuts", shortcut_spy)
    launch_spy = MagicMock(return_value=True)
    monkeypatch.setattr(orch_mod, "launch_wsa", launch_spy)
    devmode_ui_spy = MagicMock(return_value=True)
    monkeypatch.setattr(orch_mod, "enable_developer_mode_via_ui", devmode_ui_spy)
    deploy_spy = MagicMock()
    monkeypatch.setattr(orch_mod, "deploy_post_install_apps", deploy_spy)

    progress_updates: list[InstallProgress] = []
    completed: list[OrchestratorResult] = []

    logger = DualLogger(log_file=tmp_path / "orch_full.log")
    orchestrator = InstallOrchestrator(logger)
    thread = orchestrator.start(
        InstallConfig(target=TargetPlatform.WIN11_X64, work_dir=tmp_path),
        on_progress=progress_updates.append,
        on_complete=completed.append,
    )
    thread.join(timeout=10.0)
    logger.close()

    assert len(completed) == 1
    assert completed[0].success is True
    assert completed[0].stage == InstallStage.COMPLETED
    assert completed[0].wsa_install_dir == staged_path
    register_spy.assert_called_once()
    assoc_spy.assert_called_once()
    shortcut_spy.assert_called_once()
    launch_spy.assert_called_once()
    deploy_spy.assert_not_called()
    assert InstallStage.COMPLETED in [p.stage for p in progress_updates]


def test_orchestrator_cancellation_aborts_cleanly(
    monkeypatch, tmp_path: Path
) -> None:
    """Calling cancel() during a stage stops the pipeline with CANCELLED."""
    logger = DualLogger(log_file=tmp_path / "orch_cancel.log")
    orchestrator = InstallOrchestrator(logger)

    def cancel_during_inspect(*_args, **_kwargs):
        orchestrator.cancel()
        return _healthy_system_info()

    monkeypatch.setattr(orch_mod, "inspect_system", cancel_during_inspect)

    result = orchestrator.run(
        InstallConfig(target=TargetPlatform.WIN11_X64, work_dir=tmp_path)
    )
    logger.close()

    assert result.success is False
    assert result.cancelled is True
    assert result.stage == InstallStage.CANCELLED
