"""Desktop and Taskbar .lnk shortcut creation for WSA stores and APKs."""

from __future__ import annotations

import json
import os
import shutil
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from .adb_manager import DEFAULT_WSA_ADB_ADDRESS
from .logger import DualLogger
from .models import InstallConfig
from .paths import get_app_data_dir, resource_path
from .runner import CommandExecutionError, CommandRunner

SHORTCUTS_MANIFEST_FILENAME = "shortcuts.json"


@dataclass(frozen=True)
class AppShortcutTarget:
    """Represents an Android app to expose as a Windows ``.lnk`` shortcut."""

    display_name: str
    package_name: str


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


def find_wsa_client_exe(wsa_dir: Optional[Path] = None) -> Path:
    """Locate ``WsaClient.exe`` inside the staged WSA directory."""
    root = wsa_dir if wsa_dir is not None else (get_app_data_dir() / "WSA")
    for candidate in (
        root / "WsaClient" / "WsaClient.exe",
        root / "WsaClient.exe",
    ):
        if candidate.is_file():
            return candidate
    return root / "WsaClient" / "WsaClient.exe"


def list_third_party_packages(
    adb_path: Path,
    runner: CommandRunner,
    *,
    address: str = DEFAULT_WSA_ADB_ADDRESS,
) -> set[str]:
    """Query installed third-party Android package names via ``adb shell pm``."""
    try:
        res = runner.run(
            [str(adb_path), "-s", address, "shell", "pm", "list", "packages", "-3"],
            timeout=15.0,
            source="shortcut_manager",
        )
    except CommandExecutionError:
        return set()

    if not res.succeeded:
        return set()

    packages: set[str] = set()
    for line in res.stdout.splitlines():
        cleaned = line.strip()
        if cleaned.startswith("package:"):
            pkg = cleaned[len("package:") :].strip()
            if pkg:
                packages.add(pkg)
    return packages


def build_shortcut_targets(
    config: InstallConfig,
    *,
    discovered_custom_packages: Optional[list[AppShortcutTarget]] = None,
) -> list[AppShortcutTarget]:
    """Build the list of Android apps that should receive Windows shortcuts."""
    targets: list[AppShortcutTarget] = []
    if config.include_gapps:
        targets.append(
            AppShortcutTarget(
                display_name="Google Play Store",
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

    search_terms = [target.display_name.lower()]
    if target.package_name == "com.android.vending":
        search_terms.extend(["play store", "google play"])

    for lnk in sorted(start_menu_dir.rglob("*.lnk")):
        stem_lower = lnk.stem.lower()
        if any(term in stem_lower for term in search_terms):
            return lnk
    return None


def _wait_for_start_menu_shortcuts(
    targets: list[AppShortcutTarget],
    start_menu_dir: Path,
    logger: DualLogger,
    *,
    wait_seconds: float = 8.0,
    poll_interval: float = 1.0,
) -> dict[str, Path]:
    """Wait briefly for ``WsaClient.exe`` to sync Start Menu ``.lnk`` icons."""
    found: dict[str, Path] = {}
    deadline = time.monotonic() + max(0.0, wait_seconds)

    while True:
        for target in targets:
            if target.package_name not in found:
                match = find_start_menu_shortcut(target, start_menu_dir)
                if match is not None:
                    found[target.package_name] = match

        if len(found) == len(targets) or time.monotonic() >= deadline:
            break

        logger.info(
            "Waiting for WSA Start Menu shortcuts/icons to sync...",
            source="shortcut_manager",
        )
        time.sleep(poll_interval)

    return found


def _create_windows_shortcut(
    lnk_path: Path,
    target_exe: Path,
    arguments: str,
    icon_path: Path,
    runner: CommandRunner,
) -> None:
    """Create a fallback ``.lnk`` file via WScript.Shell COM in PowerShell."""
    lnk_path.parent.mkdir(parents=True, exist_ok=True)
    esc_lnk = str(lnk_path).replace("'", "''")
    esc_tgt = str(target_exe).replace("'", "''")
    esc_arg = arguments.replace("'", "''")
    esc_ico = str(icon_path).replace("'", "''")

    ps_script = (
        "$ws = New-Object -ComObject WScript.Shell; "
        f"$s = $ws.CreateShortcut('{esc_lnk}'); "
        f"$s.TargetPath = '{esc_tgt}'; "
        f"$s.Arguments = '{esc_arg}'; "
        f"$s.WorkingDirectory = '{str(target_exe.parent).replace(chr(39), chr(39)*2)}'; "
        f"$s.IconLocation = '{esc_ico},0'; "
        "$s.Save()"
    )
    runner.run(
        ["powershell", "-NoProfile", "-Command", ps_script],
        timeout=20.0,
        source="shortcut_manager",
        check=True,
    )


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


def _place_shortcut(
    dest_lnk: Path,
    start_menu_lnk: Optional[Path],
    wsa_client: Path,
    args: str,
    icon_path: Path,
    runner: CommandRunner,
) -> None:
    """Copy Start Menu ``.lnk`` (with native Android icon) or create fallback."""
    dest_lnk.parent.mkdir(parents=True, exist_ok=True)
    if start_menu_lnk is not None and start_menu_lnk.is_file():
        shutil.copy2(start_menu_lnk, dest_lnk)
    else:
        _create_windows_shortcut(dest_lnk, wsa_client, args, icon_path, runner)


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
    discovered_custom_packages: Optional[list[AppShortcutTarget]] = None,
    wait_seconds: float = 8.0,
) -> list[Path]:
    """Create Desktop and/or Taskbar ``.lnk`` shortcuts using WSA Start Menu icons."""
    if not config.add_shortcuts_desktop and not config.add_shortcuts_taskbar:
        return []

    targets = build_shortcut_targets(
        config, discovered_custom_packages=discovered_custom_packages
    )
    if not targets:
        return []

    wsa_client = find_wsa_client_exe(wsa_dir)
    icon_path = resource_path("assets/icons/tinae.ico")
    if not icon_path.is_file():
        icon_path = wsa_client

    desk = desktop_dir if desktop_dir is not None else get_desktop_dir()
    tbar = taskbar_dir if taskbar_dir is not None else get_taskbar_pinned_dir()
    smenu = (
        start_menu_dir
        if start_menu_dir is not None
        else get_start_menu_programs_dir()
    )
    data_root = app_data_dir if app_data_dir is not None else get_app_data_dir()

    start_menu_links = _wait_for_start_menu_shortcuts(
        targets, smenu, logger, wait_seconds=wait_seconds
    )

    created: list[Path] = []
    for target in targets:
        args = f"/launch wsa://{target.package_name}"
        native_lnk = start_menu_links.get(target.package_name)

        if config.add_shortcuts_desktop:
            desk_lnk = desk / f"{target.display_name}.lnk"
            try:
                _place_shortcut(
                    desk_lnk, native_lnk, wsa_client, args, icon_path, runner
                )
                created.append(desk_lnk)
                logger.info(
                    f"Created Desktop shortcut: {desk_lnk.name}",
                    source="shortcut_manager",
                )
            except (OSError, CommandExecutionError) as exc:
                logger.warning(
                    f"Failed creating Desktop shortcut for {target.display_name}: {exc}",
                    source="shortcut_manager",
                )

        if config.add_shortcuts_taskbar:
            tbar_lnk = tbar / f"{target.display_name}.lnk"
            try:
                _place_shortcut(
                    tbar_lnk, native_lnk, wsa_client, args, icon_path, runner
                )
                _try_shell_pin_to_taskbar(tbar_lnk, runner)
                created.append(tbar_lnk)
                logger.info(
                    f"Created Taskbar shortcut: {tbar_lnk.name}",
                    source="shortcut_manager",
                )
            except (OSError, CommandExecutionError) as exc:
                logger.warning(
                    f"Failed creating Taskbar shortcut for {target.display_name}: {exc}",
                    source="shortcut_manager",
                )

    manifest_path = data_root / SHORTCUTS_MANIFEST_FILENAME
    manifest_path.write_text(
        json.dumps([str(p) for p in created], indent=2),
        encoding="utf-8",
    )
    return created


def remove_created_shortcuts(
    logger: DualLogger,
    *,
    app_data_dir: Optional[Path] = None,
) -> None:
    """Remove any ``.lnk`` shortcuts recorded in ``shortcuts.json``."""
    data_root = app_data_dir if app_data_dir is not None else get_app_data_dir()
    manifest_path = data_root / SHORTCUTS_MANIFEST_FILENAME
    if not manifest_path.is_file():
        return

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
