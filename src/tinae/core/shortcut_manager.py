"""Desktop and Taskbar .lnk shortcut copying from WSA Start Menu entries."""

from __future__ import annotations

import json
import os
import shutil
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .downloader import DownloadCancelledError
from .logger import DualLogger
from .models import InstallConfig
from .paths import get_app_data_dir
from .runner import CommandExecutionError, CommandRunner

SHORTCUTS_MANIFEST_FILENAME = "shortcuts.json"
KNOWN_CLEANUP_NAMES = (
    "Play Store.lnk",
    "Play\u00a0Store.lnk",
    "Google Play Store.lnk",
    "Google.lnk",
    "Magisk.lnk",
    "F-Droid.lnk",
    "Aurora Store.lnk",
)
EXCLUDED_SHORTCUT_STEMS = {
    "google",
    "magisk",
    "windows subsystem for android",
    "windows subsystem for android™",
}


@dataclass(frozen=True)
class AppShortcutTarget:
    """Represents an Android app to locate in WSA's Start Menu shortcuts."""

    display_name: str
    package_name: str


def normalize_shortcut_name(name: str) -> str:
    """Normalize non-breaking spaces (``\\u00a0``) and casing for matching."""
    return " ".join(name.replace("\u00a0", " ").lower().split())


def get_desktop_dir() -> Path:
    """Return the current user's Desktop directory."""
    user_profile = os.environ.get("USERPROFILE")
    if user_profile:
        return Path(user_profile) / "Desktop"
    return Path.home() / "Desktop"


def get_start_menu_programs_dir() -> Path:
    """Return the user's Start Menu Programs directory where WSA places .lnk files."""
    app_data = os.environ.get("APPDATA")
    base = Path(app_data) if app_data else (Path.home() / "AppData" / "Roaming")
    return base / "Microsoft" / "Windows" / "Start Menu" / "Programs"


def get_taskbar_pinned_dir() -> Path:
    """Return the Windows Taskbar User Pinned folder."""
    app_data = os.environ.get("APPDATA")
    base = Path(app_data) if app_data else (Path.home() / "AppData" / "Roaming")
    return (
        base
        / "Microsoft"
        / "Internet Explorer"
        / "Quick Launch"
        / "User Pinned"
        / "TaskBar"
    )


def snapshot_start_menu_shortcuts(
    start_menu_dir: Optional[Path] = None,
) -> set[Path]:
    """Return the current set of ``.lnk`` files under ``Start Menu\\Programs``."""
    smenu = (
        start_menu_dir
        if start_menu_dir is not None
        else get_start_menu_programs_dir()
    )
    if not smenu.is_dir():
        return set()
    return {p.resolve() for p in smenu.rglob("*.lnk")}


def build_shortcut_targets(
    config: InstallConfig,
    *,
    discovered_custom_packages: Optional[list[AppShortcutTarget]] = None,
) -> list[AppShortcutTarget]:
    """Build the list of Android apps to look up in Start Menu."""
    targets: list[AppShortcutTarget] = []
    if config.include_gapps:
        targets.append(
            AppShortcutTarget(
                display_name="Play Store",
                package_name="com.android.vending",
            )
        )
    if config.install_fdroid:
        targets.append(
            AppShortcutTarget(
                display_name="F-Droid",
                package_name="org.fdroid.fdroid",
            )
        )
    if config.install_aurora:
        targets.append(
            AppShortcutTarget(
                display_name="Aurora Store",
                package_name="com.aurora.store",
            )
        )
    if discovered_custom_packages:
        targets.extend(discovered_custom_packages)
    return targets


def find_start_menu_shortcut(
    target: AppShortcutTarget,
    start_menu_dir: Path,
) -> Optional[Path]:
    """Find a WSA-generated Start Menu ``.lnk`` matching ``target``."""
    if not start_menu_dir.is_dir():
        return None

    search_terms = [normalize_shortcut_name(target.display_name)]
    if target.package_name == "com.android.vending":
        search_terms = ["play store"]
    elif target.package_name == "org.fdroid.fdroid":
        search_terms.append("fdroid")

    for lnk in sorted(start_menu_dir.rglob("*.lnk")):
        stem_norm = normalize_shortcut_name(lnk.stem)
        if stem_norm in EXCLUDED_SHORTCUT_STEMS:
            continue
        if any(term in stem_norm for term in search_terms):
            return lnk
    return None


def _collect_start_menu_shortcuts(
    targets: list[AppShortcutTarget],
    start_menu_dir: Path,
    initial_snapshot: Optional[set[Path]],
    logger: DualLogger,
    *,
    wait_seconds: float = 45.0,
    poll_interval: float = 1.0,
    cancel_event: Optional[threading.Event] = None,
) -> list[Path]:
    """Wait up to ``wait_seconds`` for WSA to generate real Start Menu ``.lnk`` files."""
    deadline = time.monotonic() + max(0.0, wait_seconds)
    baseline = initial_snapshot or set()

    while True:
        matched_by_path: dict[Path, Path] = {}
        for target in targets:
            found = find_start_menu_shortcut(target, start_menu_dir)
            if found is not None:
                matched_by_path[found.resolve()] = found

        all_targets_found = all(
            find_start_menu_shortcut(t, start_menu_dir) is not None for t in targets
        )
        if (all_targets_found and (targets or matched_by_path)) or time.monotonic() >= deadline:
            return list(matched_by_path.values())

        logger.info(
            "Waiting for WSA Start Menu shortcuts/icons to appear...",
            source="shortcut_manager",
        )
        if cancel_event is not None:
            if cancel_event.wait(poll_interval):
                raise DownloadCancelledError("Cancelled by user")
        else:
            time.sleep(poll_interval)


def _try_shell_pin_to_taskbar(lnk_path: Path, runner: CommandRunner) -> None:
    """Invoke standard 'Pin to Taskbar' shell verb if available on Windows."""
    esc_dir = str(lnk_path.parent).replace("'", "''")
    esc_name = lnk_path.name.replace("'", "''")
    ps_script = (
        "$shell = New-Object -ComObject Shell.Application; "
        f"$folder = $shell.Namespace('{esc_dir}'); "
        f"$item = $folder.ParseName('{esc_name}'); "
        "if ($item) { "
        "$verb = $item.Verbs() | Where-Object { $_.Name.Replace('&','') -match 'Pin to taskbar|Anclar a la barra de tareas' }; "
        "if ($verb) { $verb.DoIt() } }"
    )
    try:
        runner.run(
            ["powershell", "-NoProfile", "-Command", ps_script],
            timeout=15.0,
            source="shortcut_manager",
        )
    except CommandExecutionError:
        pass


def create_app_shortcuts(
    config: InstallConfig,
    runner: CommandRunner,
    logger: DualLogger,
    *,
    wsa_dir: Optional[Path] = None,
    app_data_dir: Optional[Path] = None,
    desktop_dir: Optional[Path] = None,
    taskbar_dir: Optional[Path] = None,
    start_menu_dir: Optional[Path] = None,
    initial_start_menu_snapshot: Optional[set[Path]] = None,
    discovered_custom_packages: Optional[list[AppShortcutTarget]] = None,
    wait_seconds: float = 45.0,
    poll_interval: float = 2.0,
    cancel_event: Optional[threading.Event] = None,
) -> list[Path]:
    """Copy real WSA Start Menu ``.lnk`` shortcuts to Desktop and/or Taskbar."""
    del wsa_dir  # Never create synthetic shortcuts pointing to unpacked WsaClient.exe
    if not config.add_shortcuts_desktop and not config.add_shortcuts_taskbar:
        return []

    targets = build_shortcut_targets(
        config, discovered_custom_packages=discovered_custom_packages
    )
    smenu = (
        start_menu_dir
        if start_menu_dir is not None
        else get_start_menu_programs_dir()
    )
    source_links = _collect_start_menu_shortcuts(
        targets,
        smenu,
        initial_start_menu_snapshot,
        logger,
        wait_seconds=wait_seconds,
        poll_interval=poll_interval,
        cancel_event=cancel_event,
    )
    if not source_links:
        logger.warning(
            "No WSA Start Menu .lnk shortcuts found to copy.",
            source="shortcut_manager",
        )
        return []

    desk = desktop_dir if desktop_dir is not None else get_desktop_dir()
    tbar = taskbar_dir if taskbar_dir is not None else get_taskbar_pinned_dir()
    data_root = app_data_dir if app_data_dir is not None else get_app_data_dir()

    created: list[Path] = []
    for src_lnk in source_links:
        clean_name = " ".join(src_lnk.name.replace("\u00a0", " ").split())
        if config.add_shortcuts_desktop:
            desk.mkdir(parents=True, exist_ok=True)
            desk_lnk = desk / clean_name
            try:
                shutil.copy2(src_lnk, desk_lnk)
                created.append(desk_lnk)
                logger.info(
                    f"Copied Desktop shortcut: {desk_lnk}",
                    source="shortcut_manager",
                )
            except OSError as exc:
                logger.warning(
                    f"Failed copying Desktop shortcut {src_lnk.name}: {exc}",
                    source="shortcut_manager",
                )

        if config.add_shortcuts_taskbar:
            tbar.mkdir(parents=True, exist_ok=True)
            tbar_lnk = tbar / clean_name
            try:
                shutil.copy2(src_lnk, tbar_lnk)
                _try_shell_pin_to_taskbar(tbar_lnk, runner)
                created.append(tbar_lnk)
                logger.info(
                    f"Copied Taskbar shortcut: {tbar_lnk.name}",
                    source="shortcut_manager",
                )
            except OSError as exc:
                logger.warning(
                    f"Failed copying Taskbar shortcut {src_lnk.name}: {exc}",
                    source="shortcut_manager",
                )

    manifest_path = data_root / SHORTCUTS_MANIFEST_FILENAME
    existing_entries: list[str] = []
    if manifest_path.is_file():
        try:
            existing_entries = list(json.loads(manifest_path.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            existing_entries = []
    merged = list(dict.fromkeys(existing_entries + [str(p) for p in created]))
    manifest_path.write_text(
        json.dumps(merged, indent=2),
        encoding="utf-8",
    )
    return created


def remove_created_shortcuts(
    logger: DualLogger,
    *,
    app_data_dir: Optional[Path] = None,
    desktop_dir: Optional[Path] = None,
    taskbar_dir: Optional[Path] = None,
) -> None:
    """Remove all copied ``.lnk`` shortcuts and known WSA shortcuts on Desktop/Taskbar."""
    data_root = app_data_dir if app_data_dir is not None else get_app_data_dir()
    manifest_path = data_root / SHORTCUTS_MANIFEST_FILENAME
    if manifest_path.is_file():
        try:
            paths = json.loads(manifest_path.read_text(encoding="utf-8"))
            for raw in paths:
                lnk = Path(raw)
                if lnk.is_file():
                    lnk.unlink(missing_ok=True)
                    logger.info(f"Removed shortcut: {lnk}", source="shortcut_manager")
        except (OSError, ValueError) as exc:
            logger.warning(
                f"Failed reading shortcuts manifest: {exc}", source="shortcut_manager"
            )
        finally:
            manifest_path.unlink(missing_ok=True)

    desk = desktop_dir if desktop_dir is not None else get_desktop_dir()
    tbar = taskbar_dir if taskbar_dir is not None else get_taskbar_pinned_dir()
    for folder in (desk, tbar):
        if not folder.is_dir():
            continue
        for known_name in KNOWN_CLEANUP_NAMES:
            candidate = folder / known_name
            if candidate.is_file():
                candidate.unlink(missing_ok=True)
                logger.info(f"Removed shortcut: {candidate}", source="shortcut_manager")
