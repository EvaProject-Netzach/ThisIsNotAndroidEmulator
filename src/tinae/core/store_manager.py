"""Post-installation APK queue management for F-Droid, Aurora Store, and custom APKs."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Optional

import requests

from .adb_manager import DEFAULT_WSA_ADB_ADDRESS, install_apk
from .downloader import download_file
from .logger import DualLogger
from .models import InstallConfig
from .paths import get_downloads_dir
from .runner import CommandRunner

FDROID_APK_URL = "https://f-droid.org/F-Droid.apk"
AURORA_RELEASES_API_URL = (
    "https://gitlab.com/api/v4/projects/AuroraOSS%2FAuroraStore/releases"
)


class StoreManagerError(RuntimeError):
    """Raised when fetching official store APKs or deploying them fails."""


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
    adb_path: Path,
    runner: CommandRunner,
    logger: DualLogger,
    *,
    address: str = DEFAULT_WSA_ADB_ADDRESS,
    downloads_dir: Optional[Path] = None,
    session: Optional[requests.Session] = None,
    cancel_event: Optional[threading.Event] = None,
) -> list[Path]:
    """Download selected official stores and install all queued APKs sequentially."""
    dl_dir = downloads_dir if downloads_dir is not None else get_downloads_dir()
    apk_queue: list[Path] = []

    if config.install_fdroid:
        fdroid_apk = dl_dir / "F-Droid.apk"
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
        aurora_apk = dl_dir / "AuroraStore.apk"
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

    installed: list[Path] = []
    for apk_path in apk_queue:
        if cancel_event is not None and cancel_event.is_set():
            raise StoreManagerError("Post-install APK deployment cancelled by user.")
        install_apk(adb_path, apk_path, runner, logger, address=address)
        installed.append(apk_path)

    return installed
