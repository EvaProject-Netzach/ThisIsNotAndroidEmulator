"""End-to-end installation pipeline orchestrator with worker thread and cancellation."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Callable, Optional

import requests

from .adb_manager import connect_wsa, ensure_platform_tools
from .downloader import DownloadCancelledError, DownloadProgress, download_file
from .extractor import ExtractionCancelledError, extract_archive
from .github_client import fetch_latest_lts_asset
from .logger import DualLogger
from .models import InstallConfig
from .paths import get_app_data_dir, get_downloads_dir
from .runner import CommandRunner
from .shortcut_manager import (
    AppShortcutTarget,
    create_app_shortcuts,
    list_third_party_packages,
)
from .store_manager import deploy_post_install_apps, install_wsa_pacman_portable
from .system_check import inspect_system
from .wsa_installer import (
    ensure_dism_features,
    get_wsa_install_dir,
    launch_wsa,
    register_wsa_package,
    stage_wsa_files,
)


class InstallStage(str, Enum):
    """Sequential stages of the TINAE installation pipeline."""

    IDLE = "idle"
    SYSTEM_CHECK = "system_check"
    DISM_FEATURES = "dism_features"
    REBOOT_REQUIRED = "reboot_required"
    FETCH_RELEASE = "fetch_release"
    DOWNLOAD_WSA = "download_wsa"
    EXTRACT_WSA = "extract_wsa"
    STAGE_WSA = "stage_wsa"
    REGISTER_WSA = "register_wsa"
    SETUP_ADB = "setup_adb"
    CONNECT_WSA = "connect_wsa"
    INSTALL_APPS = "install_apps"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    FAILED = "failed"


@dataclass(frozen=True)
class InstallProgress:
    """Immutable progress update emitted to GUI subscribers."""

    stage: InstallStage
    message: str
    percent: Optional[float] = None
    detail: Optional[str] = None


@dataclass(frozen=True)
class OrchestratorResult:
    """Final outcome of an installation pipeline run."""

    success: bool
    stage: InstallStage
    reboot_required: bool = False
    cancelled: bool = False
    wsa_install_dir: Optional[Path] = None
    installed_apks: list[Path] = field(default_factory=list)
    error: Optional[str] = None


ProgressListener = Callable[[InstallProgress], None]
CompletionListener = Callable[[OrchestratorResult], None]


class PipelineCancelledError(RuntimeError):
    """Internal sentinel raised when cancellation is requested between stages."""


class InstallOrchestrator:
    """Coordinates all TINAE installation steps in a decoupled worker thread."""

    def __init__(
        self,
        logger: DualLogger,
        *,
        runner: Optional[CommandRunner] = None,
        session: Optional[requests.Session] = None,
    ) -> None:
        self._logger = logger
        self._runner = runner or CommandRunner(logger)
        self._session = session
        self._cancel_event = threading.Event()
        self._worker_thread: Optional[threading.Thread] = None

    def cancel(self) -> None:
        """Request cooperative cancellation of the active installation run."""
        self._logger.warning("Cancellation requested by user.", source="orchestrator")
        self._cancel_event.set()

    @property
    def is_running(self) -> bool:
        """Return True while a background worker thread is alive."""
        return self._worker_thread is not None and self._worker_thread.is_alive()

    def _check_cancelled(self) -> None:
        """Raise ``PipelineCancelledError`` if cancellation was requested."""
        if self._cancel_event.is_set():
            raise PipelineCancelledError("Installation cancelled by user.")

    def start(
        self,
        config: InstallConfig,
        *,
        on_progress: Optional[ProgressListener] = None,
        on_complete: Optional[CompletionListener] = None,
    ) -> threading.Thread:
        """Launch ``run`` on a background daemon thread and return the thread."""
        self._cancel_event.clear()
        thread = threading.Thread(
            target=self.run,
            args=(config,),
            kwargs={"on_progress": on_progress, "on_complete": on_complete},
            name="tinae-install-worker",
            daemon=True,
        )
        self._worker_thread = thread
        thread.start()
        return thread

    def run(
        self,
        config: InstallConfig,
        *,
        on_progress: Optional[ProgressListener] = None,
        on_complete: Optional[CompletionListener] = None,
    ) -> OrchestratorResult:
        """Execute the full installation pipeline synchronously."""
        self._cancel_event.clear()

        def emit(
            stage: InstallStage,
            message: str,
            percent: Optional[float] = None,
            detail: Optional[str] = None,
        ) -> None:
            if on_progress is not None:
                on_progress(
                    InstallProgress(
                        stage=stage,
                        message=message,
                        percent=percent,
                        detail=detail,
                    )
                )

        base_work_dir = config.work_dir or get_app_data_dir()
        downloads_dir = (
            base_work_dir / "downloads"
            if config.work_dir is not None
            else get_downloads_dir()
        )
        extract_dir = base_work_dir / "staging"
        wsa_install_dir = get_wsa_install_dir(base_work_dir)

        try:
            self._check_cancelled()
            emit(InstallStage.SYSTEM_CHECK, "Inspecting Windows environment...")
            sys_info = inspect_system(self._logger, runner=self._runner)

            self._check_cancelled()
            emit(InstallStage.DISM_FEATURES, "Checking Windows optional features...")
            reboot_required = ensure_dism_features(
                sys_info.dism_features,
                self._runner,
                self._logger,
            )
            if reboot_required:
                emit(
                    InstallStage.REBOOT_REQUIRED,
                    "Reboot required to finish enabling Windows features.",
                )
                result = OrchestratorResult(
                    success=False,
                    stage=InstallStage.REBOOT_REQUIRED,
                    reboot_required=True,
                )
                if on_complete is not None:
                    on_complete(result)
                return result

            self._check_cancelled()
            emit(InstallStage.FETCH_RELEASE, "Resolving latest WSABuilds LTS release...")
            asset = fetch_latest_lts_asset(
                config.target,
                config.include_gapps,
                self._logger,
                session=self._session,
            )

            self._check_cancelled()
            archive_path = downloads_dir / asset.asset_name
            emit(
                InstallStage.DOWNLOAD_WSA,
                f"Downloading {asset.asset_name}...",
                percent=0.0,
            )

            def handle_dl_progress(dl: DownloadProgress) -> None:
                emit(
                    InstallStage.DOWNLOAD_WSA,
                    f"Downloading {asset.asset_name}...",
                    percent=dl.percent,
                    detail=f"{dl.bytes_downloaded}/{dl.total_bytes or '?'} bytes",
                )

            download_file(
                asset.download_url,
                archive_path,
                self._logger,
                expected_size=asset.size_bytes,
                session=self._session,
                cancel_event=self._cancel_event,
                on_progress=handle_dl_progress,
            )

            self._check_cancelled()
            emit(InstallStage.EXTRACT_WSA, f"Extracting {asset.asset_name}...")
            extract_archive(
                archive_path,
                extract_dir,
                self._logger,
                runner=self._runner,
                tools_dir=base_work_dir / "tools" if config.work_dir else None,
                session=self._session,
                cancel_event=self._cancel_event,
            )

            self._check_cancelled()
            emit(InstallStage.STAGE_WSA, "Copying WSA files to persistent folder...")
            staged_dir = stage_wsa_files(
                extract_dir,
                self._logger,
                install_dir=wsa_install_dir,
            )

            self._check_cancelled()
            emit(InstallStage.REGISTER_WSA, "Registering WSA package...")
            register_wsa_package(staged_dir, self._runner, self._logger)

            if config.associate_apk_files:
                self._check_cancelled()
                emit(InstallStage.INSTALL_APPS, "Installing portable WSA PacMan...")
                install_wsa_pacman_portable(
                    self._logger,
                    app_data_dir=base_work_dir,
                    downloads_dir=downloads_dir,
                    session=self._session,
                    cancel_event=self._cancel_event,
                )

            installed_apks: list[Path] = []
            discovered_custom_targets: list[AppShortcutTarget] = []
            if config.requires_adb:
                self._check_cancelled()
                emit(InstallStage.SETUP_ADB, "Setting up Android Platform Tools...")
                adb_path = ensure_platform_tools(
                    self._logger,
                    tools_dir=base_work_dir / "tools" if config.work_dir else None,
                    downloads_dir=downloads_dir,
                    session=self._session,
                    cancel_event=self._cancel_event,
                )

                self._check_cancelled()
                emit(InstallStage.CONNECT_WSA, "Connecting ADB to WSA...")
                connect_wsa(
                    adb_path,
                    self._runner,
                    self._logger,
                    cancel_event=self._cancel_event,
                    wsa_dir=staged_dir,
                )

                before_pkgs = (
                    list_third_party_packages(adb_path, self._runner)
                    if config.custom_apk_paths
                    else set()
                )

                self._check_cancelled()
                emit(InstallStage.INSTALL_APPS, "Installing selected Android apps...")
                installed_apks = deploy_post_install_apps(
                    config,
                    adb_path,
                    self._runner,
                    self._logger,
                    downloads_dir=downloads_dir,
                    session=self._session,
                    cancel_event=self._cancel_event,
                )

                if config.custom_apk_paths:
                    after_pkgs = list_third_party_packages(adb_path, self._runner)
                    new_pkgs = sorted(
                        after_pkgs
                        - before_pkgs
                        - {"org.fdroid.fdroid", "com.aurora.store"}
                    )
                    for idx, pkg in enumerate(new_pkgs):
                        label = (
                            config.custom_apk_paths[idx].stem
                            if idx < len(config.custom_apk_paths)
                            else pkg
                        )
                        discovered_custom_targets.append(
                            AppShortcutTarget(display_name=label, package_name=pkg)
                        )

            launch_wsa(self._logger)

            if config.add_shortcuts_desktop or config.add_shortcuts_taskbar:
                self._check_cancelled()
                emit(InstallStage.INSTALL_APPS, "Creating Desktop/Taskbar shortcuts...")
                create_app_shortcuts(
                    config,
                    self._runner,
                    self._logger,
                    wsa_dir=staged_dir,
                    app_data_dir=base_work_dir,
                    discovered_custom_packages=discovered_custom_targets,
                )

            emit(InstallStage.COMPLETED, "WSA installation completed.", percent=100.0)
            result = OrchestratorResult(
                success=True,
                stage=InstallStage.COMPLETED,
                wsa_install_dir=staged_dir,
                installed_apks=installed_apks,
            )
            if on_complete is not None:
                on_complete(result)
            return result

        except (
            PipelineCancelledError,
            DownloadCancelledError,
            ExtractionCancelledError,
        ) as exc:
            self._logger.warning(str(exc), source="orchestrator")
            emit(InstallStage.CANCELLED, str(exc))
            result = OrchestratorResult(
                success=False,
                stage=InstallStage.CANCELLED,
                cancelled=True,
                error=str(exc),
            )
            if on_complete is not None:
                on_complete(result)
            return result

        except Exception as exc:
            self._logger.error(f"Installation failed: {exc}", source="orchestrator")
            emit(InstallStage.FAILED, str(exc))
            result = OrchestratorResult(
                success=False,
                stage=InstallStage.FAILED,
                error=str(exc),
            )
            if on_complete is not None:
                on_complete(result)
            return result
