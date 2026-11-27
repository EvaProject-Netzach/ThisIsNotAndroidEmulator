"""Auto-resume state persistence and Windows Task Scheduler integration."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Optional

from .logger import DualLogger
from .models import InstallConfig, TargetPlatform
from .paths import get_app_data_dir, is_frozen
from .runner import CommandExecutionError, CommandRunner

RESUME_STATE_FILENAME = "resume_state.json"
RESUME_TASK_NAME = "TINAE_AutoResume"
REBOOT_REASON = "TINAE: Restarting to enable Windows virtualization features"


class ResumeManagerError(RuntimeError):
    """Raised when scheduling auto-resume or triggering reboot fails."""


def get_resume_state_path(base_dir: Optional[Path] = None) -> Path:
    """Return the path to ``resume_state.json`` under ``%LOCALAPPDATA%\\TINAE``."""
    root = base_dir if base_dir is not None else get_app_data_dir()
    root.mkdir(parents=True, exist_ok=True)
    return root / RESUME_STATE_FILENAME


def save_resume_state(
    config: InstallConfig,
    *,
    state_path: Optional[Path] = None,
    logger: Optional[DualLogger] = None,
) -> Path:
    """Serialize ``InstallConfig`` to ``resume_state.json``."""
    target_path = state_path if state_path is not None else get_resume_state_path()
    target_path.parent.mkdir(parents=True, exist_ok=True)

    payload = {
        "target": config.target.value,
        "include_gapps": config.include_gapps,
        "install_fdroid": config.install_fdroid,
        "install_aurora": config.install_aurora,
        "custom_apk_paths": [str(p) for p in config.custom_apk_paths],
        "work_dir": str(config.work_dir) if config.work_dir is not None else None,
    }
    target_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    if logger is not None:
        logger.info(f"Saved auto-resume state to {target_path}.", source="resume_manager")
    return target_path


def load_resume_state(
    *,
    state_path: Optional[Path] = None,
    logger: Optional[DualLogger] = None,
) -> Optional[InstallConfig]:
    """Load and deserialize ``InstallConfig`` from ``resume_state.json`` if present."""
    target_path = state_path if state_path is not None else get_resume_state_path()
    if not target_path.is_file():
        return None

    try:
        data = json.loads(target_path.read_text(encoding="utf-8"))
        work_dir_raw = data.get("work_dir")
        return InstallConfig(
            target=TargetPlatform(data["target"]),
            include_gapps=bool(data.get("include_gapps", True)),
            install_fdroid=bool(data.get("install_fdroid", False)),
            install_aurora=bool(data.get("install_aurora", False)),
            custom_apk_paths=[Path(p) for p in data.get("custom_apk_paths", [])],
            work_dir=Path(work_dir_raw) if work_dir_raw else None,
        )
    except (OSError, ValueError, KeyError, TypeError) as exc:
        if logger is not None:
            logger.warning(
                f"Failed to parse resume state at {target_path}: {exc}",
                source="resume_manager",
            )
        return None


def clear_resume_state(
    *,
    state_path: Optional[Path] = None,
    logger: Optional[DualLogger] = None,
) -> None:
    """Delete ``resume_state.json`` if it exists."""
    target_path = state_path if state_path is not None else get_resume_state_path()
    target_path.unlink(missing_ok=True)
    if logger is not None:
        logger.info(f"Cleared resume state {target_path}.", source="resume_manager")


def build_resume_command() -> str:
    """Build the command string used by Task Scheduler to relaunch TINAE."""
    if is_frozen():
        return f'"{sys.executable}" --resume'
    return f'"{sys.executable}" -m tinae.main --resume'


def register_resume_task(
    runner: CommandRunner,
    logger: DualLogger,
    *,
    task_name: str = RESUME_TASK_NAME,
    command: Optional[str] = None,
) -> None:
    """Register a one-time ONLOGON Task Scheduler job with highest privileges."""
    task_cmd = command if command is not None else build_resume_command()
    logger.info(
        f"Registering Windows Task Scheduler job '{task_name}'...",
        source="resume_manager",
    )
    try:
        runner.run(
            [
                "schtasks",
                "/Create",
                "/TN",
                task_name,
                "/TR",
                task_cmd,
                "/SC",
                "ONLOGON",
                "/RL",
                "HIGHEST",
                "/F",
            ],
            timeout=20.0,
            source="resume_manager",
            check=True,
        )
    except CommandExecutionError as exc:
        raise ResumeManagerError(
            f"Failed to register auto-resume scheduled task: {exc}"
        ) from exc


def delete_resume_task(
    runner: CommandRunner,
    logger: DualLogger,
    *,
    task_name: str = RESUME_TASK_NAME,
) -> None:
    """Delete the auto-resume Task Scheduler job if it exists."""
    try:
        result = runner.run(
            ["schtasks", "/Delete", "/TN", task_name, "/F"],
            timeout=20.0,
            source="resume_manager",
        )
        if result.succeeded:
            logger.info(
                f"Removed scheduled task '{task_name}'.",
                source="resume_manager",
            )
    except CommandExecutionError as exc:
        logger.warning(
            f"Could not delete scheduled task '{task_name}': {exc}",
            source="resume_manager",
        )


def trigger_system_reboot(
    runner: CommandRunner,
    logger: DualLogger,
    *,
    delay_seconds: int = 5,
) -> None:
    """Initiate a Windows reboot using ``shutdown /r``."""
    logger.warning(
        f"Initiating Windows restart in {delay_seconds} seconds...",
        source="resume_manager",
    )
    try:
        runner.run(
            [
                "shutdown",
                "/r",
                "/t",
                str(delay_seconds),
                "/c",
                REBOOT_REASON,
            ],
            timeout=15.0,
            source="resume_manager",
            check=True,
        )
    except CommandExecutionError as exc:
        raise ResumeManagerError(f"Failed to trigger system reboot: {exc}") from exc


def schedule_auto_resume(
    config: InstallConfig,
    runner: CommandRunner,
    logger: DualLogger,
    *,
    state_path: Optional[Path] = None,
    task_name: str = RESUME_TASK_NAME,
) -> Path:
    """Persist ``InstallConfig`` and register the ONLOGON resume task."""
    saved_path = save_resume_state(config, state_path=state_path, logger=logger)
    register_resume_task(runner, logger, task_name=task_name)
    return saved_path


def consume_resume_state(
    runner: CommandRunner,
    logger: DualLogger,
    *,
    state_path: Optional[Path] = None,
    task_name: str = RESUME_TASK_NAME,
) -> Optional[InstallConfig]:
    """Load saved resume state and immediately clean up task and state file."""
    config = load_resume_state(state_path=state_path, logger=logger)
    delete_resume_task(runner, logger, task_name=task_name)
    clear_resume_state(state_path=state_path, logger=logger)
    return config
