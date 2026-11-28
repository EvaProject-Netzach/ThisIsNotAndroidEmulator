"""GitHub Releases API client for resolving MustardChef/WSABuilds LTS assets."""

from __future__ import annotations

from html.parser import HTMLParser
import re
from typing import Any, Optional
from urllib.parse import unquote, urljoin, urlparse

import requests

from .logger import DualLogger
from .models import Architecture, ReleaseAsset, TargetPlatform, WindowsFamily

WSABUILDS_RELEASES_URL = (
    "https://api.github.com/repos/MustardChef/WSABuilds/releases"
)
WSABUILDS_WEB_RELEASES_URL = "https://github.com/MustardChef/WSABuilds/releases"
DEFAULT_TIMEOUT_SECONDS = 15.0

_DOWNLOAD_PATH_RE = re.compile(
    r"/MustardChef/WSABuilds/releases/download/([^/]+)/([^/?#]+\.7z)$",
    re.IGNORECASE,
)
_TAG_PATH_RE = re.compile(
    r"/MustardChef/WSABuilds/releases/(?:tag|expanded_assets)/([^/?#]+)$",
    re.IGNORECASE,
)


class _AnchorHrefParser(HTMLParser):
    """Collect ``href`` values from ``<a>`` and ``<include-fragment>`` tags."""

    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        tag_lower = tag.lower()
        if tag_lower not in {"a", "include-fragment"}:
            return
        attr_name = "href" if tag_lower == "a" else "src"
        for k, v in attrs:
            if k.lower() == attr_name and v:
                self.hrefs.append(v.strip())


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


def _extract_links_from_html(html_text: str) -> tuple[list[dict[str, Any]], list[str]]:
    """Parse ``.7z`` download links and release tags from GitHub Releases HTML."""
    parser = _AnchorHrefParser()
    parser.feed(html_text)
    parser.close()

    by_tag: dict[str, list[dict[str, Any]]] = {}
    ordered_tags: list[str] = []
    seen_urls: set[str] = set()

    for raw_href in parser.hrefs:
        abs_url = urljoin("https://github.com", raw_href)
        path = urlparse(abs_url).path

        dl_match = _DOWNLOAD_PATH_RE.search(path)
        if dl_match:
            tag_name = unquote(dl_match.group(1))
            asset_name = unquote(dl_match.group(2))
            if abs_url not in seen_urls:
                seen_urls.add(abs_url)
                if tag_name not in by_tag:
                    by_tag[tag_name] = []
                    ordered_tags.append(tag_name)
                by_tag[tag_name].append(
                    {
                        "name": asset_name,
                        "browser_download_url": abs_url,
                        "size": 0,
                    }
                )
            continue

        tag_match = _TAG_PATH_RE.search(path)
        if tag_match:
            tag_name = unquote(tag_match.group(1))
            if tag_name not in ordered_tags:
                ordered_tags.append(tag_name)

    releases = [
        {
            "tag_name": tag_name,
            "name": tag_name,
            "draft": False,
            "prerelease": False,
            "assets": by_tag[tag_name],
        }
        for tag_name in ordered_tags
        if tag_name in by_tag
    ]
    return releases, ordered_tags


def _fetch_releases_via_html(
    http: requests.Session,
    target: TargetPlatform,
    timeout: float,
    logger: DualLogger,
    web_url: str = WSABUILDS_WEB_RELEASES_URL,
) -> list[dict[str, Any]]:
    """Scrape WSABuilds public HTML releases (and expanded assets if needed)."""
    headers = {
        "Accept": "text/html,application/xhtml+xml",
        "User-Agent": "TINAE-Installer",
    }
    response = http.get(web_url, headers=headers, timeout=timeout)
    response.raise_for_status()

    releases, tags = _extract_links_from_html(response.text)
    if releases:
        return releases

    # GitHub's live /releases page lazy-loads asset files via /expanded_assets/<tag>.
    candidate_tags = [
        t
        for t in tags
        if "lts" in t.lower() and _matches_target_os(t, target.os_family)
    ][:6]
    if not candidate_tags:
        candidate_tags = [t for t in tags if "lts" in t.lower()][:6]

    if not candidate_tags:
        try:
            latest_resp = http.get(
                f"{web_url}/latest", headers=headers, timeout=timeout
            )
            latest_resp.raise_for_status()
            latest_releases, latest_tags = _extract_links_from_html(latest_resp.text)
            if latest_releases:
                return latest_releases
            latest_path_tag = unquote(urlparse(getattr(latest_resp, "url", "")).path.rstrip("/").split("/")[-1])
            if latest_path_tag and latest_path_tag.lower() != "latest":
                latest_tags.insert(0, latest_path_tag)
            candidate_tags = [t for t in latest_tags if "lts" in t.lower()][:4]
        except requests.RequestException:
            pass

    scraped: list[dict[str, Any]] = []
    for tag in candidate_tags:
        exp_url = f"{web_url}/expanded_assets/{tag}"
        try:
            exp_resp = http.get(exp_url, headers=headers, timeout=timeout)
            exp_resp.raise_for_status()
            tag_releases, _ = _extract_links_from_html(exp_resp.text)
            scraped.extend(tag_releases)
        except requests.RequestException as exc:
            logger.warning(
                f"Failed scraping expanded assets for {tag}: {exc}",
                source="github_client",
            )
    return scraped


def fetch_latest_lts_asset(
    target: TargetPlatform,
    include_gapps: bool,
    logger: DualLogger,
    *,
    session: Optional[requests.Session] = None,
    api_url: str = WSABUILDS_RELEASES_URL,
    web_url: str = WSABUILDS_WEB_RELEASES_URL,
    timeout: float = DEFAULT_TIMEOUT_SECONDS,
) -> ReleaseAsset:
    """Query GitHub Releases for MustardChef/WSABuilds and return the latest LTS asset.

    Falls back automatically to scraping public GitHub HTML releases when the
    REST API returns HTTP 403/429 (e.g. CGNAT shared IP rate limit) or fails.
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

    payload: Optional[list[dict[str, Any]]] = None
    api_error: Optional[Exception] = None

    try:
        response = http.get(
            api_url,
            headers=headers,
            params={"per_page": 50},
            timeout=timeout,
        )
        response.raise_for_status()
        raw_payload = response.json()
        if not isinstance(raw_payload, list):
            raise ValueError("Unexpected GitHub Releases API payload format (expected list).")
        payload = raw_payload
    except (requests.RequestException, ValueError) as exc:
        api_error = exc
        status_code = getattr(getattr(exc, "response", None), "status_code", None)
        if status_code in (403, 429):
            logger.warning(
                f"GitHub API rate limit (HTTP {status_code}); falling back to public HTML releases...",
                source="github_client",
            )
        else:
            logger.warning(
                f"GitHub API query failed ({exc}); falling back to public HTML releases...",
                source="github_client",
            )

    if payload is None:
        try:
            payload = _fetch_releases_via_html(
                http, target, timeout, logger, web_url=web_url
            )
        except requests.RequestException as html_exc:
            msg = f"Failed to fetch WSABuilds releases from GitHub API ({api_error}) and HTML fallback ({html_exc})"
            logger.error(msg, source="github_client")
            raise GitHubReleaseError(msg) from html_exc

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
