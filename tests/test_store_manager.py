"""Unit tests for core.store_manager official store resolution and APK queuing."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

from tinae.core.logger import DualLogger
from tinae.core.models import InstallConfig, TargetPlatform
from tinae.core.runner import CommandResult
from tinae.core.store_manager import deploy_post_install_apps, resolve_aurora_apk_url


def test_resolve_aurora_apk_url_parses_gitlab_releases(tmp_path: Path) -> None:
    """resolve_aurora_apk_url extracts the first .apk asset URL from GitLab JSON."""
    logger = DualLogger(log_file=tmp_path / "store.log")
    resp = MagicMock()
    resp.json.return_value = [
        {
            "tag_name": "4.6.2",
            "assets": {
                "links": [
                    {
                        "name": "AuroraStore-4.6.2.apk",
                        "direct_asset_url": "https://gitlab.example/AuroraStore-4.6.2.apk",
                    }
                ]
            },
        }
    ]
    session = MagicMock()
    session.get.return_value = resp

    url = resolve_aurora_apk_url(logger, session=session)
    logger.close()
    assert url == "https://gitlab.example/AuroraStore-4.6.2.apk"


def test_deploy_post_install_apps_queues_stores_and_custom_apk(tmp_path: Path) -> None:
    """deploy_post_install_apps downloads selected stores and installs all APKs."""
    logger = DualLogger(log_file=tmp_path / "deploy.log")
    adb = tmp_path / "adb.exe"
    adb.write_bytes(b"stub")
    custom_apk = tmp_path / "custom.apk"
    custom_apk.write_bytes(b"custom-apk-bytes")

    dl_resp = MagicMock()
    dl_resp.headers = {"Content-Length": "4"}
    dl_resp.iter_content.side_effect = [iter([b"fdro"]), iter([b"auro"])]
    dl_resp.__enter__ = MagicMock(return_value=dl_resp)
    dl_resp.__exit__ = MagicMock(return_value=False)

    api_resp = MagicMock()
    api_resp.json.return_value = [
        {
            "assets": {
                "links": [
                    {
                        "name": "AuroraStore.apk",
                        "direct_asset_url": "https://gitlab.example/AuroraStore.apk",
                    }
                ]
            }
        }
    ]

    session = MagicMock()
    session.get.side_effect = [dl_resp, api_resp, dl_resp]

    runner = MagicMock()
    runner.run.return_value = CommandResult(
        command=["adb"], returncode=0, stdout="Success", stderr=""
    )

    config = InstallConfig(
        target=TargetPlatform.WIN11_X64,
        install_fdroid=True,
        install_aurora=True,
        custom_apk_paths=[custom_apk],
    )
    installed = deploy_post_install_apps(
        config,
        adb,
        runner,
        logger,
        downloads_dir=tmp_path / "downloads",
        session=session,
    )
    logger.close()

    assert [p.name for p in installed] == [
        "F-Droid.apk",
        "AuroraStore.apk",
        "custom.apk",
    ]
    assert runner.run.call_count == 3
