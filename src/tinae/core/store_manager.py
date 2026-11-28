"""Post-installation APK deployment via portable WSA PacMan."""

from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Optional

import requests

from .downloader import download_file
from .extractor import extract_zip
from .logger import DualLogger
from .models import InstallConfig
from .paths import get_app_data_dir, get_downloads_dir

try:
    import winreg  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - non-Windows platforms
    winreg = None  # type: ignore[assignment]

FDROID_APK_URL = "https://f-droid.org/F-Droid.apk"
AURORA_RELEASES_API_URL = (
    "https://gitlab.com/api/v4/projects/AuroraOSS%2FAuroraStore/releases"
)
WSA_PACMAN_RELEASES_API_URL = (
    "https://api.github.com/repos/alesimula/wsa_pacman/releases"
)
APK_PROGID = "TINAE.apk"
APK_EXTENSIONS = (".apk", ".xapk")
EXPLORER_FILE_EXTS_BASE = r"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts"
SHCNE_ASSOCCHANGED = 0x08000000
SHCNF_IDLIST = 0x0000


class StoreManagerError(RuntimeError):
    """Raised when fetching official store APKs, WSA PacMan, or deploying fails."""


def _notify_shell_assoc_changed() -> None:
    """Notify Windows Explorer to refresh file associations and icons immediately."""
    if os.name != "nt":
        return
    try:
        ctypes.windll.shell32.SHChangeNotify(
            SHCNE_ASSOCCHANGED, SHCNF_IDLIST, None, None
        )
    except (AttributeError, OSError):
        pass


def _delete_registry_tree(hive: object, subkey: str) -> None:
    """Recursively delete a registry key and its subkeys if present."""
    if winreg is None:
        return
    try:
        with winreg.OpenKey(hive, subkey, 0, winreg.KEY_READ) as key:
            while True:
                try:
                    child = winreg.EnumKey(key, 0)
                    _delete_registry_tree(hive, f"{subkey}\\{child}")
                except OSError:
                    break
    except OSError:
        return
    try:
        winreg.DeleteKey(hive, subkey)
    except OSError:
        pass


def _clear_competing_file_exts(ext: str) -> None:
    """Remove OpenWithProgids, OpenWithList, and UserChoice for ``ext``."""
    if winreg is None:
        return
    base = rf"{EXPLORER_FILE_EXTS_BASE}\{ext}"
    for sub in ("OpenWithProgids", "OpenWithList", "UserChoice"):
        _delete_registry_tree(winreg.HKEY_CURRENT_USER, rf"{base}\{sub}")


def register_apk_association(
    logger: DualLogger,
    *,
    exe_path: Path,
    command: Optional[str] = None,
) -> None:
    """Associate ``.apk`` and ``.xapk`` with ``WSA-pacman.exe`` via ``winreg``."""
    if winreg is None:
        logger.warning(
            "winreg unavailable; skipping .apk/.xapk file association.",
            source="store_manager",
        )
        return

    open_cmd = command if command is not None else f'"{exe_path}" "%1"'
    icon_value = f"{exe_path},0"

    logger.info(
        "Registering .apk and .xapk file associations in HKCU\\Software\\Classes...",
        source="store_manager",
    )
    try:
        for ext in APK_EXTENSIONS:
            with winreg.CreateKeyEx(
                winreg.HKEY_CURRENT_USER,
                rf"Software\Classes\{ext}",
                0,
                winreg.KEY_SET_VALUE,
            ) as ext_key:
                winreg.SetValueEx(ext_key, "", 0, winreg.REG_SZ, APK_PROGID)
            _clear_competing_file_exts(ext)

        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER,
            rf"Software\Classes\{APK_PROGID}",
            0,
            winreg.KEY_SET_VALUE,
        ) as prog_key:
            winreg.SetValueEx(
                prog_key, "", 0, winreg.REG_SZ, "Android Application Package"
            )

        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER,
            rf"Software\Classes\{APK_PROGID}\DefaultIcon",
            0,
            winreg.KEY_SET_VALUE,
        ) as icon_key:
            winreg.SetValueEx(icon_key, "", 0, winreg.REG_SZ, icon_value)

        real_bin = Path(
            os.environ.get("NUITKA_ONEFILE_BINARY") or os.path.abspath(sys.argv[0])
        )
        if real_bin.suffix.lower() == ".exe" and real_bin.is_file():
            persistent_exe = get_app_data_dir() / "TINAE.exe"
            persistent_exe.parent.mkdir(parents=True, exist_ok=True)
            if real_bin.resolve() != persistent_exe.resolve():
                shutil.copy2(real_bin, persistent_exe)
            open_cmd = f'"{persistent_exe}" --open-apk "%1"'
        else:
            open_cmd = f'"{sys.executable}" -m tinae.main --open-apk "%1"'

        with winreg.CreateKeyEx(
            winreg.HKEY_CURRENT_USER,
            rf"Software\Classes\{APK_PROGID}\shell\open\command",
            0,
            winreg.KEY_SET_VALUE,
        ) as cmd_key:
            winreg.SetValueEx(cmd_key, "", 0, winreg.REG_SZ, open_cmd)
    except OSError as exc:
        raise StoreManagerError(
            f"Failed to register .apk/.xapk file association: {exc}"
        ) from exc

    _notify_shell_assoc_changed()
    logger.info(
        f"Registered .apk and .xapk double-click associations -> {exe_path}.",
        source="store_manager",
    )


def unregister_apk_association(logger: DualLogger) -> None:
    """Remove ``.apk``, ``.xapk``, and WSA PacMan keys from HKCU registry."""
    if winreg is None:
        return

    for progid in (APK_PROGID, "WSA-pacman", "WSA-pacman.apk"):
        _delete_registry_tree(winreg.HKEY_CURRENT_USER, rf"Software\Classes\{progid}")

    for ext in APK_EXTENSIONS:
        _delete_registry_tree(winreg.HKEY_CURRENT_USER, rf"Software\Classes\{ext}")
        _delete_registry_tree(
            winreg.HKEY_CURRENT_USER, rf"{EXPLORER_FILE_EXTS_BASE}\{ext}"
        )

    _notify_shell_assoc_changed()
    logger.info(
        "Removed .apk, .xapk, and WSA PacMan registry associations.",
        source="store_manager",
    )


def apply_apk_association_native(logger: Optional[DualLogger] = None) -> bool:
    """Clear ``.apk``/``.xapk`` UserChoice via ``winreg`` and notify Explorer via ``SHChangeNotify``.

    Returns ``True`` if cleared (ignoring missing keys) and Explorer notified,
    or ``False`` if Windows raised ``PermissionError`` (UserChoice locked).
    """
    if winreg is None:
        return False

    for ext in APK_EXTENSIONS:
        subkey = rf"{EXPLORER_FILE_EXTS_BASE}\{ext}\UserChoice"
        try:
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, subkey)
            if logger is not None:
                logger.info(f"Deleted UserChoice key: {subkey}", source="store_manager")
        except FileNotFoundError:
            continue
        except PermissionError as exc:
            if logger is not None:
                logger.warning(
                    f"Cannot remove {subkey} natively ({exc}); PowerShell fallback required.",
                    source="store_manager",
                )
            return False
        except OSError as exc:
            if getattr(exc, "winerror", None) == 2:
                continue
            if logger is not None:
                logger.warning(
                    f"Failed deleting {subkey}: {exc}", source="store_manager"
                )
            return False

    _notify_shell_assoc_changed()
    if logger is not None:
        logger.info(
            "Applied native .apk/.xapk file association and notified Shell (SHCNE_ASSOCCHANGED).",
            source="store_manager",
        )
    return True


def find_wsa_pacman_executable(
    app_data_dir: Optional[Path] = None,
) -> Optional[Path]:
    """Locate ``WSA-pacman.exe`` inside ``%LOCALAPPDATA%\\TINAE\\wsa-pacman``."""
    data_root = app_data_dir if app_data_dir is not None else get_app_data_dir()
    pacman_dir = data_root / "wsa-pacman"
    if not pacman_dir.is_dir():
        return None
    return next(
        (p for p in sorted(pacman_dir.rglob("*.exe")) if "pacman" in p.name.lower()),
        None,
    )


def resolve_wsa_pacman_portable_url(
    logger: DualLogger,
    *,
    session: Optional[requests.Session] = None,
    api_url: str = WSA_PACMAN_RELEASES_API_URL,
    timeout: float = 15.0,
) -> tuple[str, str]:
    """Resolve the latest official ``WSA-pacman-v*-portable.zip`` from GitHub."""
    http = session or requests.Session()
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "TINAE-Installer",
    }
    logger.info("Resolving latest portable WSA PacMan release...", source="store_manager")

    try:
        response = http.get(
            api_url, headers=headers, params={"per_page": 10}, timeout=timeout
        )
        response.raise_for_status()
        releases = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise StoreManagerError(
            f"Failed to query WSA PacMan releases: {exc}"
        ) from exc

    if not isinstance(releases, list):
        raise StoreManagerError("Unexpected WSA PacMan releases response format.")

    for release in releases:
        if release.get("draft") or release.get("prerelease"):
            continue
        for asset in release.get("assets") or []:
            name = str(asset.get("name") or "")
            url = str(asset.get("browser_download_url") or "")
            lower = name.lower()
            if (
                url
                and lower.startswith("wsa-pacman-v")
                and lower.endswith("-portable.zip")
            ):
                logger.info(
                    f"Resolved portable WSA PacMan archive: {name}",
                    source="store_manager",
                )
                return name, url

    raise StoreManagerError(
        "No WSA-pacman-v*-portable.zip asset found in GitHub releases."
    )


def terminate_pacman_processes() -> None:
    """Silently terminate ``adb.exe`` and ``WSA-pacman.exe`` to release file locks."""
    for image_name in ("adb.exe", "WSA-pacman.exe"):
        try:
            subprocess.run(
                ["taskkill", "/F", "/IM", image_name, "/T"],
                check=False,
                capture_output=True,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except OSError:
            pass
    time.sleep(0.5)


def install_wsa_pacman_portable(
    logger: DualLogger,
    *,
    app_data_dir: Optional[Path] = None,
    downloads_dir: Optional[Path] = None,
    session: Optional[requests.Session] = None,
    cancel_event: Optional[threading.Event] = None,
) -> Path:
    """Download, extract portable WSA PacMan, and register .apk/.xapk associations."""
    data_root = app_data_dir if app_data_dir is not None else get_app_data_dir()
    dl_dir = downloads_dir if downloads_dir is not None else get_downloads_dir()
    pacman_dir = data_root / "wsa-pacman"

    asset_name, zip_url = resolve_wsa_pacman_portable_url(logger, session=session)
    zip_path = dl_dir / asset_name

    download_file(
        zip_url,
        zip_path,
        logger,
        session=session,
        cancel_event=cancel_event,
        source="store_manager",
    )

    terminate_pacman_processes()
    if pacman_dir.exists():
        shutil.rmtree(pacman_dir, ignore_errors=True)
    extract_zip(zip_path, pacman_dir, logger, cancel_event=cancel_event)

    wsa_pacman_exe = find_wsa_pacman_executable(data_root)
    if wsa_pacman_exe is None:
        raise StoreManagerError(
            f"WSA PacMan executable (*pacman*.exe) not found inside: {pacman_dir}"
        )

    register_apk_association(logger, exe_path=wsa_pacman_exe)
    return wsa_pacman_exe


def ensure_wsa_pacman_portable(
    logger: DualLogger,
    *,
    app_data_dir: Optional[Path] = None,
    downloads_dir: Optional[Path] = None,
    session: Optional[requests.Session] = None,
    cancel_event: Optional[threading.Event] = None,
) -> Path:
    """Return existing ``WSA-pacman.exe`` or download/extract portable release."""
    existing = find_wsa_pacman_executable(app_data_dir)
    if existing is not None:
        return existing
    return install_wsa_pacman_portable(
        logger,
        app_data_dir=app_data_dir,
        downloads_dir=downloads_dir,
        session=session,
        cancel_event=cancel_event,
    )


def resolve_aurora_apk_url(
    logger: DualLogger,
    *,
    session: Optional[requests.Session] = None,
    api_url: str = AURORA_RELEASES_API_URL,
    timeout: float = 15.0,
) -> str:
    """Resolve the latest official Aurora Store APK URL from AuroraOSS GitLab."""
    http = session or requests.Session()
    logger.info("Resolving latest official Aurora Store release...", source="store_manager")

    try:
        response = http.get(api_url, params={"per_page": 10}, timeout=timeout)
        response.raise_for_status()
        releases = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise StoreManagerError(
            f"Failed to query Aurora Store releases: {exc}"
        ) from exc

    if not isinstance(releases, list):
        raise StoreManagerError("Unexpected Aurora Store releases response format.")

    for release in releases:
        assets = release.get("assets") or {}
        links = assets.get("links") or []
        for link in links:
            url = str(link.get("direct_asset_url") or link.get("url") or "")
            name = str(link.get("name") or "")
            if url.lower().endswith(".apk") or name.lower().endswith(".apk"):
                logger.info(f"Resolved Aurora Store APK: {url}", source="store_manager")
                return url

    raise StoreManagerError("No .apk asset found in Aurora Store GitLab releases.")


def deploy_post_install_apps(
    config: InstallConfig,
    logger: DualLogger,
    *,
    app_data_dir: Optional[Path] = None,
    downloads_dir: Optional[Path] = None,
    session: Optional[requests.Session] = None,
    cancel_event: Optional[threading.Event] = None,
) -> list[Path]:
    """Download selected APKs to ``cache/apks`` and open each in ``WSA-pacman.exe``."""
    data_root = app_data_dir if app_data_dir is not None else get_app_data_dir()
    apks_dir = data_root / "cache" / "apks"
    apks_dir.mkdir(parents=True, exist_ok=True)

    wsa_pacman_exe = ensure_wsa_pacman_portable(
        logger,
        app_data_dir=data_root,
        downloads_dir=downloads_dir,
        session=session,
        cancel_event=cancel_event,
    )

    apk_queue: list[Path] = []
    if config.install_fdroid:
        fdroid_apk = apks_dir / "F-Droid.apk"
        download_file(
            FDROID_APK_URL,
            fdroid_apk,
            logger,
            session=session,
            cancel_event=cancel_event,
            source="store_manager",
        )
        apk_queue.append(fdroid_apk)

    if config.install_aurora:
        aurora_url = resolve_aurora_apk_url(logger, session=session)
        aurora_apk = apks_dir / "AuroraStore.apk"
        download_file(
            aurora_url,
            aurora_apk,
            logger,
            session=session,
            cancel_event=cancel_event,
            source="store_manager",
        )
        apk_queue.append(aurora_apk)

    for custom_apk in config.custom_apk_paths:
        if not custom_apk.is_file():
            raise StoreManagerError(f"Custom APK not found: {custom_apk}")
        apk_queue.append(custom_apk)

    opened: list[Path] = []
    for apk_path in apk_queue:
        if cancel_event is not None and cancel_event.is_set():
            raise StoreManagerError("Post-install APK deployment cancelled by user.")
        logger.info(
            f"Opening {apk_path.name} in WSA PacMan...",
            source="store_manager",
        )
        subprocess.run(
            [str(wsa_pacman_exe), str(apk_path)],
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        opened.append(apk_path)

    return opened
