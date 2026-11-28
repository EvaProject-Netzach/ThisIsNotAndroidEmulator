"""GitHub Releases API client for resolving MustardChef/WSABuilds LTS assets."""

from __future__ import annotations

from typing import Any, Optional

import requests

from .logger import DualLogger
from .models import Architecture, ReleaseAsset, TargetPlatform, WindowsFamily

WSABUILDS_RELEASES_URL = (
    "https://api.github.com/repos/MustardChef/WSABuilds/releases"
)
DEFAULT_TIMEOUT_SECONDS = 15.0


class GitHubReleaseError(RuntimeError):
    """Raised when WSABuilds releases cannot be fetched or no asset matches."""


def _matches_target_os(text: str, os_family: WindowsFamily) -> bool:
    """Return True if a release tag/name or asset name targets ``os_family``."""
    lower = text.lower()
    if os_family == WindowsFamily.WIN11:
        has_win11 = any(tok in lower for tok in ("windows_11", "windows 11", "win11"))
        has_win10 = any(tok in lower for tok in ("windows_10", "windows 10", "win10"))
        return has_win11 and not has_win10
    if os_family == WindowsFamily.WIN10:
        has_win10 = any(tok in lower for tok in ("windows_10", "windows 10", "win10"))
        has_win11 = any(tok in lower for tok in ("windows_11", "windows 11", "win11"))
        return has_win10 and not has_win11
    return False


def _matches_target_arch(asset_name: str, arch: Architecture) -> bool:
    """Return True if an asset filename matches the requested CPU architecture."""
    lower = asset_name.lower()
    if arch == Architecture.ARM64:
        return "arm64" in lower
    if arch == Architecture.X64:
        return "x64" in lower and "arm64" not in lower
    return False


def _matches_variant(asset_name: str, include_gapps: bool) -> bool:
    """Return True if an asset filename matches GApps vs NoGApps selection."""
    lower = asset_name.lower()
    is_nogapps = "nogapps" in lower
    is_gapps = ("gapps" in lower) and not is_nogapps
    return is_gapps if include_gapps else is_nogapps


def _is_lts_release(release: dict[str, Any]) -> bool:
    """Return True if the GitHub release represents a stable LTS build."""
    if release.get("draft") or release.get("prerelease"):
        return False
    tag = str(release.get("tag_name") or "")
    name = str(release.get("name") or "")
    combined = f"{tag} {name}".lower()
    return "lts" in combined


def select_matching_lts_asset(
    releases: list[dict[str, Any]],
    target: TargetPlatform,
    include_gapps: bool,
) -> Optional[ReleaseAsset]:
    """Select the newest WSABuilds LTS asset matching target and variant.

    GitHub's ``/releases`` endpoint returns releases ordered newest-first.
    """
    for release in releases:
        if not _is_lts_release(release):
            continue

        tag_name = str(release.get("tag_name") or "")
        release_name = str(release.get("name") or "")
        release_label = f"{tag_name} {release_name}"

        if not _matches_target_os(release_label, target.os_family):
            continue

        assets = release.get("assets") or []
        matching_assets: list[ReleaseAsset] = []
        for asset in assets:
            asset_name = str(asset.get("name") or "")
            download_url = str(asset.get("browser_download_url") or "")
            if not asset_name or not download_url:
                continue
            if not asset_name.lower().endswith(".7z"):
                continue
            if not _matches_target_arch(asset_name, target.arch):
                continue
            if not _matches_variant(asset_name, include_gapps):
                continue

            matching_assets.append(
                ReleaseAsset(
                    tag_name=tag_name,
                    asset_name=asset_name,
                    download_url=download_url,
                    size_bytes=int(asset.get("size") or 0),
                    is_gapps=include_gapps,
                )
            )

        if matching_assets:
            for candidate in matching_assets:
                lower_name = candidate.asset_name.lower()
                if "magisk" not in lower_name and "kernelsu" not in lower_name:
                    return candidate
            return matching_assets[0]

    return None


def fetch_latest_lts_asset(
    target: TargetPlatform,
    include_gapps: bool,
    logger: DualLogger,
    *,
    session: Optional[requests.Session] = None,
    api_url: str = WSABUILDS_RELEASES_URL,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> ReleaseAsset:
    """Query GitHub Releases for MustardChef/WSABuilds and return the latest LTS asset.

    Args:
        target: Target Windows OS family and architecture.
        include_gapps: True for GApps build, False for NoGApps build.
        logger: DualLogger instance for real-time status logging.
        session: Optional ``requests.Session`` for connection reuse or testing.
        api_url: GitHub Releases API URL.
        timeout: HTTP request timeout in seconds.

    Returns:
        The matching ``ReleaseAsset``.

    Raises:
        GitHubReleaseError: On network/HTTP failures, invalid payloads, or when
            no matching LTS asset exists.
    """
    variant_label = "GApps" if include_gapps else "NoGApps"
    logger.info(
        f"Querying WSABuilds LTS releases for {target.display_name} ({variant_label})...",
        source="github_client",
    )

    http = session or requests.Session()
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "TINAE-Installer",
    }

    try:
        response = http.get(
            api_url,
            headers=headers,
            params={"per_page": 50},
            timeout=timeout,
        )
        response.raise_for_status()
        payload = response.json()
    except requests.RequestException as exc:
        msg = f"Failed to fetch WSABuilds releases from GitHub: {exc}"
        logger.error(msg, source="github_client")
        raise GitHubReleaseError(msg) from exc
    except ValueError as exc:
        msg = f"Invalid JSON response from GitHub Releases API: {exc}"
        logger.error(msg, source="github_client")
        raise GitHubReleaseError(msg) from exc

    if not isinstance(payload, list):
        msg = "Unexpected GitHub Releases API payload format (expected list)."
        logger.error(msg, source="github_client")
        raise GitHubReleaseError(msg)

    asset = select_matching_lts_asset(payload, target, include_gapps)
    if asset is None:
        msg = (
            f"No matching LTS release asset found for {target.display_name} "
            f"({variant_label})."
        )
        logger.error(msg, source="github_client")
        raise GitHubReleaseError(msg)

    logger.info(
        f"Resolved WSABuilds asset: {asset.asset_name} (tag={asset.tag_name})",
        source="github_client",
    )
    return asset
